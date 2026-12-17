"""Research-only bounded concurrent broker over localhost TCP.

Consumers individually connect and receive ordinary exact response envelopes.
The broker batches compatible demands for a bounded arrival window. It always
consults its independent source for a current verified transaction, even on
cache hits. No failures are converted into successful cached responses.
"""
from dataclasses import dataclass,field
import hmac
import json
import queue
import socketserver
import threading
import time
from .wire import read_packet,response
from .union_client import expand_union
from .delta_client import DeltaCache

@dataclass
class Demand:
    scope:str
    request:dict
    ready:threading.Event=field(default_factory=threading.Event)
    result:dict=None

class Broker:
    def __init__(self,worker,cache=False,window_ms=2):
        self.worker=worker;self.cache=DeltaCache() if cache else None
        self.strategy="reference" if cache else "retransmit"
        self.learn_union=False
        self.window=window_ms/1000;self.q=queue.Queue(maxsize=128)
        self.stats=[];self.active=True
    def __enter__(self):
        broker=self
        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.settimeout(10)
                try:
                    q=json.loads(read_packet(self.request))
                    item=broker.validate(q)
                    broker.q.put_nowait(item)
                    if not item.ready.wait(10):raise TimeoutError("broker deadline")
                    result=item.result
                except Exception:result={"ok":False,"error":"request rejected or source unavailable"}
                try:self.request.sendall(response(result))
                except OSError:pass
        class Server(socketserver.ThreadingTCPServer):
            daemon_threads=False
            request_queue_size=64
        self.server=Server(("127.0.0.1",0),Handler);self.port=self.server.server_address[1]
        self.listener=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.02})
        self.coordinator=threading.Thread(target=self._run)
        self.listener.start();self.coordinator.start()
        return self
    def __exit__(self,*_):
        self.server.shutdown();self.listener.join();self.server.server_close()
        self.active=False;self.coordinator.join(timeout=10)
        if self.coordinator.is_alive():raise RuntimeError("broker shutdown timeout")
    def validate(self,q):
        if type(q) is not dict or set(q)!={"version","token","scope","op","mode","ids","force_direct"} or q["version"]!="arf/1" or q["op"]!="query":
            raise ValueError("query contract")
        scope,tok=q["scope"],q["token"]
        if type(scope) is not str or not scope.isascii() or not scope.isprintable() or len(scope)>128 or type(tok) is not str or not tok.isascii():
            raise ValueError("auth")
        allowed=next((v for k,v in self.worker.consumer_tokens.items() if hmac.compare_digest(k,tok)),None)
        if allowed is None or not scope.startswith(allowed):
            raise ValueError("auth")
        ids=q["ids"]
        if type(ids) is not list or len(ids)>512 or any(type(i) is not str for i in ids) or len(set(ids))!=len(ids) or q["mode"] not in ("auto","direct","relay") or type(q["force_direct"]) is not bool:
            raise ValueError("query")
        return Demand(scope,dict(credential=tok,ids=ids,mode=q["mode"],force_direct=q["force_direct"]))
    def _run(self):
        pending=[]
        while self.active or pending or not self.q.empty():
            try:first=pending.pop(0) if pending else self.q.get(timeout=.02)
            except queue.Empty:continue
            batch=[first];seen={first.request["credential"]};end=time.monotonic()+self.window
            while len(batch)<32:
                remain=end-time.monotonic()
                if remain<=0:break
                try:item=self.q.get(timeout=remain)
                except queue.Empty:break
                if item.scope==first.scope and item.request["credential"] not in seen:
                    batch.append(item);seen.add(item.request["credential"])
                else:pending.append(item)
            try:
                demands=[x.request for x in batch]
                if self.strategy=="reference" and self.cache is not None:
                    sample=self.worker.call(first.scope,"fanout",demands=demands,format="delta",known=self.cache.hints(first.scope))
                    results,hits,refs=self.cache.expand(first.scope,sample.result,len(batch))
                else:
                    sample=self.worker.call(first.scope,"fanout",demands=demands,format="union")
                    results=expand_union(sample.result,len(batch));hits=0;refs=len(sample.result["records"])
                    if self.learn_union and self.cache is not None:self.cache.remember_union(first.scope,sample.result["records"])
                self.stats.append(dict(consumers=len(batch),sent=sample.sent,received=sample.received,hits=hits,refs=refs))
                for item,result in zip(batch,results):item.result=result
            except Exception:
                for item in batch:item.result={"ok":False,"error":"source or cache verification failed"}
            finally:
                for item in batch:item.ready.set()
