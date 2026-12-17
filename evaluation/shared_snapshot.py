"""Research-only single-snapshot fanout. Not live multiplexing or a persistent cache.

A trusted local broker submits separately authorized demands on one scope.
All results share a pinned transaction and one raw integrity pass. There is
no cached verification across transactions, and any rejected demand rejects
the entire batch. Consumer identities are synthetic per-worker credentials.
"""
import hashlib
import hmac
import json
from .direct_source import DirectSource, Denied
from .projection_ledger import Row
from .projected_source import ProjectedSQLSource
from .wire import encode

MAX_CONSUMERS=32
MAX_RESULT_RAW=12*1024*1024

class SharedSnapshot:
    def __init__(self,path,token,prefix,consumer_tokens,backend):
        self.token,self.prefix,self.consumers=token,prefix,consumer_tokens
        self.backend=backend
        if backend=="shared_arf":
            from relayfabric.core import Store
            from .projected_candidate import ProjectedDataPlane
            self.store=Store(path)
            self.engine=ProjectedDataPlane(self.store,token,prefix,path+".projection-key")
            self.db,self.ledger=self.store.db,self.engine.ledger
        elif backend=="shared_projected":
            self.engine=ProjectedSQLSource(path,token,prefix,path+".projection-key",fused=True)
            self.store=self.engine
            self.db,self.ledger=self.engine.db,self.engine.ledger
        elif backend=="shared_raw":
            self.engine=DirectSource(path,token,prefix);self.store=self.engine
            self.db,self.ledger=self.engine.db,None
        else:
            raise ValueError("backend")

    def close(self): self.store.close()

    def process(self,q):
        if type(q) is not dict or q.get("version")!="arf/1": raise ValueError("protocol")
        tok,scope=q.get("token"),q.get("scope")
        if type(tok) is not str or not tok.isascii() or not hmac.compare_digest(tok,self.token) or type(scope) is not str or not scope.isascii() or not scope.isprintable() or len(scope)>128 or not scope.startswith(self.prefix):
            raise Denied("not authorized")
        if q.get("op")=="ingest":
            result=self.engine.process(q)
            if self.backend=="shared_arf":
                import gzip
                return json.loads(gzip.decompress(result))
            return result
        if q.get("op")!="fanout" or set(q) not in ({"version","token","scope","op","demands"},{"version","token","scope","op","demands","format"},{"version","token","scope","op","demands","format","known"}):
            raise ValueError("fanout contract")
        format=q.get("format","expanded")
        if format not in ("expanded","union","delta"): raise ValueError("unknown fanout format")
        if ("known" in q) != (format=="delta"): raise ValueError("invalid cache hint")
        known={}
        if format=="delta":
            hints=q["known"]
            if type(hints) is not list or len(hints)>512: raise ValueError("hint bound")
            for pair in hints:
                if type(pair) is not list or len(pair)!=2 or type(pair[0]) is not str or type(pair[1]) is not str or len(pair[1])!=64 or any(c not in "0123456789abcdef" for c in pair[1]) or pair[0] in known:
                    raise ValueError("invalid cache hint")
                known[pair[0]]=pair[1]
        demands=q["demands"]
        if type(demands) is not list or not 1<=len(demands)<=MAX_CONSUMERS: raise ValueError("batch limit")
        # Authorize every demand before taking any evidence snapshot. Tokens and
        # demand arrays never appear in measurements or server error payloads.
        seen=set(); validated=[]
        for demand in demands:
            if type(demand) is not dict or set(demand)!={"credential","mode","ids","force_direct"}:
                raise ValueError("demand")
            cred=demand["credential"];ids=demand["ids"];mode=demand["mode"];force=demand["force_direct"]
            acl=None
            if type(cred) is str and cred.isascii():
                for candidate,allowed in self.consumers.items():
                    if hmac.compare_digest(cred,candidate): acl=allowed;break
            if acl is None or not scope.startswith(acl):
                raise Denied("not authorized")
            if cred in seen or type(force) is not bool or mode not in ("auto","direct","relay") or type(ids) is not list or len(ids)>512 or any(type(i) is not str for i in ids) or len(ids)!=len(set(ids)):
                raise ValueError("invalid demand")
            seen.add(cred);validated.append((set(ids),mode,force))
        self.db.execute("BEGIN")
        try:
            if self.ledger:
                rows,manifest=self.ledger.verify_scope(scope)
                raw_by_id=None
            else:
                # Unprojected conventional baseline: same raw hash check as
                # DirectSource, but materialize once for the entire cohort.
                rows=[];raw_by_id={}
                for identity,raw,digest,value in self.db.execute("SELECT id,raw,digest,json_extract(CAST(raw AS TEXT),'$.value') FROM evidence WHERE scope=? ORDER BY id",(scope,)):
                    if hashlib.sha256(raw).hexdigest()!=digest or type(value) is not int: raise ValueError("raw integrity")
                    rows.append(Row(identity,digest,value,len(raw),int(value>=900)))
                    raw_by_id[identity]=raw
                if not rows: raise ValueError("unavailable evidence")
                manifest=hashlib.sha256(encode([[r.id,r.digest] for r in rows])).hexdigest()
            all_ids={r.id for r in rows}
            values=[r.value for r in rows];total=sum(values)
            if abs(total)>2**53-1: raise ValueError("unsafe sum")
            summary=dict(type="summary.v1",schema="summary.v1",scope=scope,count=len(rows),sum=total,min=min(values),max=max(values),alerts=sum(r.alert for r in rows),threshold=900,manifest_sha256=manifest)
            raw_total=sum(r.size for r in rows)
            plans=[];union=set();raw_bound=0
            for ids,mode,force in validated:
                if not ids.issubset(all_ids): raise ValueError("unavailable evidence")
                selected=[r for r in rows if r.alert or r.id in ids]
                selected_size=sum(r.size for r in selected)
                full=force or mode=="direct" or len(ids)==len(rows)
                if self.backend=="shared_arf" and not full and mode=="auto":
                    from .lean_candidate import SELECTED_RAW_FRACTION, MIN_RAW_BYTES_AVOIDED
                    full=not(len(selected)<len(rows) and selected_size<=SELECTED_RAW_FRACTION*raw_total and raw_total-selected_size>=MIN_RAW_BYTES_AVOIDED)
                chosen=rows if full else selected
                raw_bound+=sum(r.size for r in chosen)+1024+len(chosen)
                if raw_bound>MAX_RESULT_RAW: raise ValueError("fanout response bound")
                wanted=[r.id for r in chosen];union.update(wanted)
                plans.append(("direct" if full else "relay",wanted))
            # Union retrieval and JSON decoding happen exactly once per record in
            # this snapshot. No result reused across authorization boundaries:
            # each consumer receives only its own chosen records.
            digests={r.id:r.digest for r in rows if r.id in union}
            missing={key for key in union if known.get(key)!=digests[key]} if format=="delta" else union
            if self.ledger:
                materialized=self.ledger.retrieve(scope,sorted(missing))
                decoded={r["id"]:r for r in materialized}
            else:
                decoded={key:json.loads(raw_by_id[key]) for key in missing}
            if format=="delta":
                # Hints are untrusted, not evidence. Entire raw scope is still
                # authenticated/hashed in the current pinned source transaction.
                return dict(ok=True,version="arf/1",format="delta.v1",summary=summary,
                            refs=[[key,digests[key]] for key in sorted(union)],
                            records=[decoded[key] for key in sorted(missing)],
                            selections=[dict(route=route,ids=keys) for route,keys in plans])
            if format=="union":
                # Lossless broker representation. The same feature is available
                # to both conventional comparators. No credentials in response.
                return dict(ok=True,version="arf/1",format="union.v1",summary=summary,
                            records=[decoded[key] for key in sorted(union)],
                            selections=[dict(route=route,ids=keys) for route,keys in plans])
            results=[dict(ok=True,version="arf/1",schema="summary.v1",summary=summary,route=route,records=[decoded[key] for key in keys]) for route,keys in plans]
            return dict(ok=True,version="arf/1",results=results)
        finally: self.db.rollback()
