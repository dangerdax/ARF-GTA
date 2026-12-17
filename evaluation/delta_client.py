"""Bounded broker cache of canonical immutable bytes, never trusted for freshness.

The source verifies all raw bytes in the current transaction and returns refs.
A hit can omit transport/DB retrieval of required records, not verification
of current source state. Cache does not answer while source unavailable.
"""
import hashlib
import json
from collections import OrderedDict
from .wire import encode
from .union_client import expand_union

class DeltaCache:
    def __init__(self,max_scopes=8,max_bytes=8*1024*1024):
        self.scopes=OrderedDict()
        self.max_scopes=max_scopes;self.max_bytes=max_bytes
    def hints(self,scope):
        return [[key,digest] for key,(digest,_) in sorted(self.scopes.get(scope,{}).items())]
    def remember_union(self,scope,records):
        # Called only after successful union expansion from the current source.
        # Hashes will be checked against current source refs before future reuse.
        entries={}
        for obj in records:
            if type(obj) is not dict or obj.get("scope")!=scope or type(obj.get("id")) is not str or obj["id"] in entries:
                raise ValueError("union cache scope/id")
            raw=encode(obj);entries[obj["id"]]=(hashlib.sha256(raw).hexdigest(),raw)
        self._remember(scope,entries)
    def _remember(self,scope,new):
        merged=dict(self.scopes.get(scope,{}));merged.update(new)
        if len(merged)>512:merged=dict(new)
        self.scopes[scope]=merged;self.scopes.move_to_end(scope)
        while len(self.scopes)>self.max_scopes or sum(len(v[1]) for m in self.scopes.values() for v in m.values())>self.max_bytes:
            self.scopes.popitem(last=False)
    def expand(self,scope,response,count):
        if type(response) is not dict or set(response)!={"ok","version","format","summary","refs","records","selections"} or response["ok"] is not True or response["version"]!="arf/1" or response["format"]!="delta.v1":
            raise ValueError("delta envelope")
        if type(response["summary"]) is not dict or response["summary"].get("scope")!=scope or type(response["refs"]) is not list or type(response["records"]) is not list or len(response["refs"])>512:
            raise ValueError("delta scope/bounds")
        refs={}
        for pair in response["refs"]:
            if type(pair) is not list or len(pair)!=2 or type(pair[0]) is not str or type(pair[1]) is not str or len(pair[1])!=64 or any(c not in "0123456789abcdef" for c in pair[1]) or pair[0] in refs:
                raise ValueError("delta ref")
            refs[pair[0]]=pair[1]
        if list(refs)!=sorted(refs):raise ValueError("delta ref order")
        new={}
        for record in response["records"]:
            if type(record) is not dict or type(record.get("id")) is not str or record.get("scope")!=scope or record["id"] in new:raise ValueError("delta record")
            raw=encode(record);digest=hashlib.sha256(raw).hexdigest()
            if refs.get(record["id"])!=digest:raise ValueError("record digest mismatch")
            new[record["id"]]=(digest,raw)
        old=self.scopes.get(scope,{})
        found=[];hits=0
        for key,digest in refs.items():
            entry=new.get(key) or old.get(key)
            if entry is None or entry[0]!=digest or hashlib.sha256(entry[1]).hexdigest()!=digest:
                raise ValueError("missing or corrupt cached evidence")
            obj=json.loads(entry[1])
            if obj.get("id")!=key or obj.get("scope")!=scope:raise ValueError("cached scope/id")
            found.append(obj);hits+=key not in new
        # Independent union decoder checks exact ordered, non-extra references.
        expanded=expand_union(dict(ok=True,version="arf/1",format="union.v1",summary=response["summary"],records=found,selections=response["selections"]),count)
        # Cache only after complete structural/digest validation. Records are
        # canonical bytes, independent of mutable consumer response objects.
        self._remember(scope,new)
        return expanded,hits,len(refs)
