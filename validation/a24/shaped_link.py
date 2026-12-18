"""Matched signed transfers through a local TLS-transparent TCP relay.

This is deliberately NOT real WAN/netem or accurate RTT emulation: each
received ciphertext chunk incurs an artificial delay and rate pacing.
The relay only listens/connects on loopback and never sees plaintext.
"""
import hashlib
import json
from pathlib import Path
import random
import socket
import socketserver
import statistics
import sys
import tempfile
import threading
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fusion_release.chunks import build
from fusion_release.client import download
from fusion_release.metadata import key_id
from fusion_release.resource_guard import GuardConfig
from fusion_release.server import Server
from fusion_release.store import publish
from fusion_release.trust import issue
from test_witness_origin import WitnessFixture

RATE=2*1024*1024
DELAY=.004
CHUNK=65536

class RelayHandler(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.create_connection(('127.0.0.1',self.server.target),timeout=20) as upstream:
            self.request.settimeout(20)
            def copy(source,target):
                try:
                    while True:
                        block=source.recv(CHUNK)
                        if not block:break
                        time.sleep(DELAY+len(block)/RATE)
                        target.sendall(block)
                except OSError:pass
                finally:
                    try:target.shutdown(socket.SHUT_WR)
                    except OSError:pass
            t=threading.Thread(target=copy,args=(self.request,upstream),daemon=True)
            t.start();copy(upstream,self.request);t.join(20)

class Relay(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True

def main(output):
    build()
    with tempfile.TemporaryDirectory() as d:
        f=WitnessFixture(d,capacity=128)
        raw=random.Random(214).randbytes(2*1024*1024)+b'ARF!'*(512*1024)
        f.src.write_bytes(raw);f.rel=publish(f.store,f.src,'witness',2,f.pub,compress=True)
        f.write_acl(2,'old');f.approve()
        f.server=Server(('127.0.0.1',0),f.store,None,f.cert,f.key,max_connections=16,
            access_file=f.acl,client_ca=f.client_ca,security_state_path=f.state,audit_capacity=f.capacity,
            witness_approval=f.approval,witness_public_key=f.witness_pub,witness_origin_id='witness-lab',
            resource_config=GuardConfig(max_pending=8,response_seconds=30),pilot_monitor_pin=f.pins['new'])
        f.thread=threading.Thread(target=f.server.serve_forever,daemon=True);f.thread.start()
        relay=Relay(('127.0.0.1',0),RelayHandler);relay.target=f.server.server_address[1]
        thread=threading.Thread(target=relay.serve_forever,daemon=True);thread.start()
        root=Ed25519PrivateKey.generate();policy=issue(root,'witness',1,[key_id(f.pub.public_key())])
        origin='https://localhost:'+str(relay.server_address[1]);cert,key=f.clients['old']
        results=[]
        try:
            for trial in range(3):
                for mode in (('whole','whole-zstd') if trial%2==0 else ('whole-zstd','whole')):
                    out=f.d/f'{mode}-{trial}';state=f.d/f'state-{mode}-{trial}';started=time.monotonic()
                    row=download(origin,f.token,f.ca,f.pub.public_key(),f.rel['release_id'],f.rel['sha256'],
                        'witness',2,out,state,quota=0,strategy=mode,trust_policy=policy,
                        root_public=root.public_key(),policy_generation=1,tls_spki_pin=f.pin,
                        client_cert=cert,client_key=key,link_mbps=16,rtt_ms=20)
                    elapsed=time.monotonic()-started
                    assert out.read_bytes()==raw and row['layout']==mode
                    result=dict(trial=trial,mode=mode,seconds=elapsed,body_bytes=row['http_body_bytes'],
                        artifact_bytes=len(raw),exact=True,requests=row['requests'])
                    print(json.dumps(result),flush=True);results.append(result)
            summary={}
            for mode in ('whole','whole-zstd'):
                rows=[r for r in results if r['mode']==mode]
                summary[mode]=dict(median_seconds=statistics.median(r['seconds'] for r in rows),
                    median_body_bytes=statistics.median(r['body_bytes'] for r in rows))
            report=dict(scope='local TLS-transparent byte relay; artificial per-chunk delay/rate, not WAN',
                per_received_chunk_delay_seconds=DELAY,per_direction_bytes_per_second=RATE,
                chunk_max_bytes=CHUNK,artifact_sha256=hashlib.sha256(raw).hexdigest(),
                results=results,summary=summary)
            Path(output).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
        finally:
            relay.shutdown();relay.server_close();thread.join(5);f.stop()
if __name__=='__main__':main(sys.argv[1])
