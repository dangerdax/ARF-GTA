"""Independent, tuned reference source: SQLite SQL aggregation + selected retrieval.

Does not import ARF or the oracle. Own store, process, credentials, network listener.
Uses same durable SQLite settings and gzip level as the candidate. It compresses
only the required representation rather than building/compressing two alternatives.
"""
import hashlib
import hmac
import json
import sqlite3
from .wire import encode, response, read_packet, ProtocolFault, TransportFault

def hashbytes(b):
    return hashlib.sha256(b).hexdigest()

class Denied(ValueError):
    pass

def validated_event(event, scope):
    if type(event) is not dict or set(event) != {
        "id","scope","node","seq","value","detail","type"
    } or event["type"] != "observation.v1" or event["scope"] != scope:
        raise ValueError("observation")
    for k in ("id","scope","detail"):
        v = event[k]
        if type(v) is not str or not v or not v.isascii() or not v.isprintable():
            raise ValueError("text")
    if len(event["detail"]) > 65536 or len(scope) > 128:
        raise ValueError("text bound")
    if any(type(event[k]) is not int or not 0 <= event[k] <= 2**53-1
           for k in ("node","seq")):
        raise ValueError("sequence/node")
    if type(event["value"]) is not int or abs(event["value"]) > 1000000:
        raise ValueError("value")

class DirectSource:
    def __init__(self, path, token, prefix):
        self.token, self.prefix = token, prefix
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY, scope TEXT NOT NULL, raw BLOB NOT NULL, digest TEXT NOT NULL)")
        self.db.execute("CREATE INDEX IF NOT EXISTS evidence_scope ON evidence(scope,id)")
        self.db.commit()

    def close(self):
        self.db.close()

    def process(self, q):
        if type(q) is not dict or q.get("version") != "arf/1":
            raise ValueError("protocol")
        tok, scope = q.get("token"), q.get("scope")
        if (type(tok) is not str or not tok.isascii() or
            not hmac.compare_digest(tok, self.token) or
            type(scope) is not str or not scope.isascii() or not scope.isprintable() or
            len(scope) > 128 or not scope.startswith(self.prefix)):
            raise Denied("not authorized")
        common = {"version","token","scope","op"}
        if q.get("op") == "ingest":
            rows = q.get("events")
            if set(q) != common | {"events"} or type(rows) is not list or not 0 < len(rows) <= 512:
                raise ValueError("ingest")
            with self.db:
                for e in rows:
                    validated_event(e, scope)
                    raw = encode(e)
                    digest = hashbytes(raw)
                    old = self.db.execute("SELECT digest FROM evidence WHERE id=?", (e["id"],)).fetchone()
                    if old is None:
                        self.db.execute("INSERT INTO evidence VALUES(?,?,?,?)", (e["id"],scope,raw,digest))
                    elif old[0] != digest:
                        raise ValueError("identity collision")
                count = self.db.execute("SELECT COUNT(*) FROM evidence WHERE scope=?", (scope,)).fetchone()[0]
                if count > 512:
                    raise ValueError("scope capacity")
            return {"ok":True,"version":"arf/1","committed_count":count,"schema":"observation.v1"}
        if q.get("op") != "query" or set(q) != common | {"mode","ids"}:
            raise ValueError("query")
        ids = q["ids"]
        if q["mode"] not in ("auto","direct") or type(ids) is not list or len(ids) > 512 or any(type(i) is not str for i in ids) or len(ids)!=len(set(ids)):
            raise ValueError("invalid query")
        # Snapshot consistency: all reads occur in the same read transaction. Scan
        # and validate all stored evidence digests, not just returned records.
        self.db.execute("BEGIN")
        try:
            rows = self.db.execute("SELECT id,raw,digest FROM evidence WHERE scope=? ORDER BY id", (scope,)).fetchall()
            if not rows or not set(ids).issubset({row[0] for row in rows}):
                raise ValueError("unavailable evidence")
            leaves = []
            for key, raw, digest in rows:
                if hashbytes(raw) != digest:
                    raise ValueError("integrity")
                leaves.append([key,digest])
            # SQL is independent of the ARF and oracle Python reductions.
            count, total, minimum, maximum, alerts = self.db.execute(
                """SELECT count(*),sum(json_extract(CAST(raw AS TEXT),'$.value')),
                min(json_extract(CAST(raw AS TEXT),'$.value')),
                max(json_extract(CAST(raw AS TEXT),'$.value')),
                sum(json_extract(CAST(raw AS TEXT),'$.value')>=900)
                FROM evidence WHERE scope=?""", (scope,)).fetchone()
            full = q["mode"] == "direct" or len(ids) == count
            if full:
                selected = [json.loads(raw) for _,raw,_ in rows]
            else:
                # Filter using SQLite on the source, not client-side full retrieval.
                placeholders = ",".join("?" for _ in ids)
                predicate = "json_extract(CAST(raw AS TEXT),'$.value')>=900"
                if ids:
                    predicate += " OR id IN (" + placeholders + ")"
                selected = [json.loads(r[0]) for r in self.db.execute(
                    "SELECT raw FROM evidence WHERE scope=? AND ("+predicate+") ORDER BY id", (scope,*ids))]
            summary = dict(type="summary.v1",schema="summary.v1",scope=scope,
                           count=count,sum=total,min=minimum,max=maximum,alerts=alerts,
                           threshold=900,manifest_sha256=hashbytes(encode(leaves)))
            return dict(ok=True,version="arf/1",schema="summary.v1",summary=summary,
                        route="direct" if full else "relay",records=selected)
        finally:
            self.db.rollback()

def handle_direct(server, sock):
    sock.settimeout(2)
    try:
        obj=json.loads(read_packet(sock))
        result=server.source.process(obj)
    except Denied:
        result={"ok":False,"error":"not authorized"}
    except (ValueError, TypeError, KeyError, UnicodeError, sqlite3.Error, ProtocolFault, TransportFault):
        result={"ok":False,"error":"invalid request or unavailable evidence"}
    except OSError:
        return
    try:
        sock.sendall(response(result))
    except OSError:
        pass
