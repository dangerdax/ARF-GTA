"""Loopback research CLI. Transfers files; never runs downloaded software."""
import argparse
import os
from pathlib import Path
import socket
import tempfile
from .chunker import build,chunk
from .protocol import DiskCache,Link,Published,MAX_ARTIFACT,MODES,download,sha

def credentials():
    token=os.environ.get('ARF_DOWNLOAD_TOKEN','')
    try:key=bytes.fromhex(os.environ.get('ARF_DOWNLOAD_KEY',''))
    except ValueError:raise ValueError('ARF_DOWNLOAD_KEY must be 64 hex characters') from None
    if len(key)!=32 or len(token)<16 or not token.isascii():raise ValueError('set a 32-byte hex key and >=16 character ASCII token')
    return token,key

def read_artifact(path):
    path=Path(path)
    if not 0<path.stat().st_size<=MAX_ARTIFACT:raise ValueError('artifact outside research size limit')
    return path.read_bytes()

def atomic_output(path,artifact):
    p=Path(path)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        tmp=Path(f.name);f.write(artifact);f.flush();os.fsync(f.fileno())
    try:os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('build-native')
    serve=sub.add_parser('serve');serve.add_argument('artifact');serve.add_argument('--mode',choices=MODES,default='dual_zstd');serve.add_argument('--port',type=int,default=8765);serve.add_argument('--link-mbps',type=float,default=100);serve.add_argument('--version',default='v1')
    get=sub.add_parser('get');get.add_argument('output');get.add_argument('--sha256',required=True);get.add_argument('--port',type=int,default=8765);get.add_argument('--cache',default='.arf-download-cache');get.add_argument('--previous');get.add_argument('--chunks-only',action='store_true')
    a=p.parse_args()
    if a.cmd=='build-native':build();return
    token,key=credentials()
    if a.cmd=='serve':
        data=read_artifact(a.artifact);pub=Published(data,key,a.mode,version=a.version,link_mbps=a.link_mbps)
        with socket.socket() as srv:
            srv.bind(('127.0.0.1',a.port));srv.listen(16)
            print(f'127.0.0.1:{srv.getsockname()[1]} SHA-256 {sha(data)}',flush=True)
            while True:
                sock,_=srv.accept()
                with sock:
                    sock.settimeout(10)
                    try:pub.send(Link(sock),token)
                    except (ValueError,PermissionError,EOFError,OSError):continue
    else:
        if len(a.sha256)!=64 or any(c not in '0123456789abcdef' for c in a.sha256):p.error('SHA-256 must be lowercase hex from trusted release source')
        # A user-pinned digest is an independent trust anchor. If the desired
        # output is already present, do not contact the publisher at all.
        output_path=Path(a.output)
        if output_path.is_file() and 0<output_path.stat().st_size<=MAX_ARTIFACT:
            if sha(output_path.read_bytes())==a.sha256:
                print('Verified existing artifact; no network transfer required')
                return
        cache=DiskCache(a.cache)
        previous_path=a.previous or (a.output if Path(a.output).is_file() else None)
        if previous_path:
            previous=read_artifact(previous_path)
            for method in ('fixed','cdc'):
                for part in chunk(previous,method):cache.put(sha(part),part)
        artifact,stats=download(a.port,token,key,a.sha256,cache,chunks_only=a.chunks_only)
        atomic_output(a.output,artifact)
        print(f'Verified {len(artifact)} bytes; application wire {stats["wire_bytes"]} bytes; plan {stats["plan"]}')
if __name__=='__main__':main()
