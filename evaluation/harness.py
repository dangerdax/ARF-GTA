"""Evaluation-only process and independently controlled gateway."""
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from .wire import request, TransportFault
from .oracle import verify, FidelityError

class Worker:
    def __init__(self, backend, db, timing_log, token=None, prefix="cell-"):
        self.backend, self.db, self.log, self.prefix=backend, Path(db), Path(timing_log),prefix
        self.token=token or secrets.token_hex(24)
        self.proc=None
        self.consumer_tokens={secrets.token_hex(24):prefix for _ in range(32)} if backend.startswith("shared_") or backend=="direct_bypass" else {}
        if self.consumer_tokens:
            self.restricted_token=secrets.token_hex(24)
            self.consumer_tokens[self.restricted_token]="cell-restricted-"
    def __enter__(self):
        self.proc=subprocess.Popen([sys.executable,"-m","evaluation.worker",
                "--backend",self.backend,"--db",str(self.db),"--timings",str(self.log)],
                stdout=subprocess.PIPE, text=True, env=dict(os.environ,EVAL_TOKEN=self.token,EVAL_SCOPE_PREFIX=self.prefix,EVAL_FANOUT_TOKENS=json.dumps(self.consumer_tokens)))
        try:
            line=self.proc.stdout.readline()
            if not line: raise RuntimeError("worker failed to start")
            ready=json.loads(line)
            if ready["backend"]!=self.backend or ready["pid"]!=self.proc.pid:
                raise RuntimeError("incorrect worker")
            self.port=ready["port"]
            return self
        except BaseException:
            self.stop()
            raise
    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill(); self.proc.wait(timeout=5)
        if self.proc is not None and self.proc.stdout: self.proc.stdout.close()
    def __exit__(self,*_):
        self.stop()
    def call(self,scope,op,**fields):
        return request(self.port,self.token,scope,op,**fields)
    def times(self, expected=None):
        deadline=time.monotonic()+3
        while True:
            values=[int(x) for x in self.log.read_text().splitlines() if x.strip()]
            if expected is None or len(values)==expected: return values
            if len(values)>expected or time.monotonic()>deadline:
                raise RuntimeError(f"{self.backend} CPU samples {len(values)} != {expected}")
            time.sleep(.005)

class Gateway:
    """Test-only control plane. Source is separately provisioned and authoritative.

    A trusted snapshot oracle (evaluation fixture) is mandatory here. Transport
    loss alone permits optional fallback. Application denial, protocol error,
    stale or corrupt evidence never triggers fallback. No live/production use.
    """
    def __init__(self, source, candidate=None):
        self.source,self.candidate=source,candidate
    def execute(self, scope, ids, target, *, route="source", allow_transport_fallback=False):
        if target.scope != scope:
            raise FidelityError("snapshot scope does not match requested scope")
        if route=="source":
            chosen=self.source.call(scope,"query",mode="direct" if target.requires_full else "auto",ids=ids)
            verify(chosen.result,target)
            return "source",chosen
        if route!="arf" or self.candidate is None:
            raise FidelityError("candidate not configured")
        try:
            chosen=self.candidate.call(scope,"query",mode="auto",ids=ids)
        except TransportFault:
            if not allow_transport_fallback: raise
            return self.execute(scope,ids,target,route="source")
        verify(chosen.result,target)
        return "arf",chosen
