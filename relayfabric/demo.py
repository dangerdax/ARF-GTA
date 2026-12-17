"""A working cross-process capability call; no externally connected service."""
import json
import subprocess
from pathlib import Path
from .core import Budget, summary
from .router import Facilitator, Capability

ROOT=Path(__file__).resolve().parents[1]
def node_summary(payload):
    request={"op":"summary.v1",**payload}
    wire=subprocess.run(["node",str(ROOT/"adapters"/"summary_worker.mjs")],
        input=json.dumps(request)+"\n",text=True,capture_output=True,check=True,timeout=10)
    result=json.loads(wire.stdout)
    if not result.get("ok"): raise ValueError("adapter rejected the task")
    return result["result"]

def main():
    scope="cell-demo"
    events=[{"id":f"{scope}:{i}","scope":scope,"node":i,"seq":0,
             "value":v,"detail":"same-schema-different-runtime","type":"observation.v1"}
            for i,v in enumerate([201,205,950])]
    payload={"scope":scope,"events":events}
    f=Facilitator(Budget(rate=2,capacity=5,queue_limit=2))
    f.register(Capability("summarize",1,"python",scope,2,lambda p:summary(p["events"],p["scope"])))
    f.register(Capability("summarize",1,"node",scope,1,node_summary))
    output=f.execute("summarize",1,scope,{scope},payload,now=0)
    expected=summary(events,scope)
    if output["result"] != expected: raise RuntimeError("cross-language verification failed")
    print(json.dumps({"chosen_worker":output["worker"],"verified_against":"python",**output["result"]},indent=2))
if __name__=="__main__":main()
