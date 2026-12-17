"""Offline, consent-gated evaluation of a sanitized fixture; not a live sidecar.

No external network requests occur; both servers use loopback temporary stores.
Results redact scope names; no raw observations, tokens or identifiers are saved.
The caller must independently confirm consent and sanitization, not rely on
this code to detect sensitive content. Does not send decisions into any live path.
"""
import argparse
import json
from pathlib import Path
from .benchmark import run_case
from .oracle import expected, require

def load_groups(path):
    content=json.loads(Path(path).read_text(encoding="utf-8"))
    require(type(content) is dict and set(content)=={"scopes"} and
            type(content["scopes"]) is list and 0<len(content["scopes"])<=1024,
            "fixture must contain 1–1024 scopes")
    groups=[]; seen_scopes=set(); seen_ids=set()
    for entry in content["scopes"]:
        require(type(entry) is dict and set(entry)=={"scope","observations","requested_ids"},
                "fixture scope contract")
        scope,rows,ids=entry["scope"],entry["observations"],entry["requested_ids"]
        require(type(scope) is str and scope.startswith("cell-") and scope not in seen_scopes,
                "unique cell-* scopes only")
        expected(rows,scope,ids)
        all_ids={r["id"] for r in rows}
        require(not (all_ids & seen_ids),"cross-scope duplicate IDs")
        seen_scopes.add(scope); seen_ids.update(all_ids)
        groups.append((scope,rows,ids))
    return groups

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--fixture",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--repeats",type=int,default=3)
    p.add_argument("--include-lean",action="store_true",help="include the isolated lean candidate")
    p.add_argument("--confirm-consented-and-sanitized",action="store_true")
    p.add_argument("--include-projection",action="store_true",help="include both equivalent projection arms; implies lean")
    a=p.parse_args()
    if not a.confirm_consented_and_sanitized:
        p.error("explicit operator consent and sanitization confirmation required")
    if not 1<=a.repeats<=100: p.error("repeat bounds")
    groups=load_groups(a.fixture)
    result=run_case(sum(len(g[1]) for g in groups),"consented_offline_fixture",a.repeats,2026,groups,include_lean=a.include_lean,include_projection=a.include_projection)
    # Keep aggregate measurements only; no fixture identifiers or individual samples.
    del result["samples"]
    report={"status":"offline replay, not a live shadow installation",
            "consent":"operator affirmed consent and sanitization; not automatically verified",
            "boundary":"loopback application frames and measured client+handler CPU; no external network, output decisions, power or customer billing",
            "result":result}
    with open(a.output,"w",encoding="utf-8") as out: json.dump(report,out,indent=2);out.write("\n")
if __name__=="__main__": main()
