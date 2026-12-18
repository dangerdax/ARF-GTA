"""Research broker's independent lossless union decoder, no server imports.

Validate structure and references before delivering individual responses.
Semantic checks against the unchanged independent oracle remain mandatory in
the evaluation harness. The trusted broker, not an untrusted client, sees
the union. No tokens or user data are written to logs.
"""
def expand_union(response,expected_count):
    def reject(msg): raise ValueError(msg)
    if type(response) is not dict or set(response)!={"ok","version","format","summary","records","selections"} or response["ok"] is not True or response["version"]!="arf/1" or response["format"]!="union.v1":
        reject("union envelope")
    if type(response["summary"]) is not dict or type(response["records"]) is not list or type(response["selections"]) is not list or len(response["selections"])!=expected_count:
        reject("union types/count")
    index={};order=[]
    for record in response["records"]:
        if type(record) is not dict or type(record.get("id")) is not str or record["id"] in index: reject("union record identity")
        order.append(record["id"]);index[record["id"]]=record
    if order!=sorted(order): reject("union ordering")
    referenced=set();expanded=[]
    for plan in response["selections"]:
        if type(plan) is not dict or set(plan)!={"route","ids"} or plan["route"] not in ("direct","relay") or type(plan["ids"]) is not list or any(type(key) is not str for key in plan["ids"]):
            reject("selection")
        ids=plan["ids"]
        if ids!=sorted(set(ids)) or not set(ids).issubset(index):reject("selection references")
        referenced.update(ids)
        expanded.append(dict(ok=True,version="arf/1",schema="summary.v1",summary=response["summary"],route=plan["route"],records=[index[key] for key in ids]))
    if referenced!=set(index):reject("unused evidence in union")
    return expanded
