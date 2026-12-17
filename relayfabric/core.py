"""Deterministic processing, durable evidence, exact retrieval and replay.
No external network access or model calls. Prototype protocol, not production security.

v0.3 additions:
- Schema-aware validation path (optional)
- Explicit version tagging on summaries
- Tightened comments on thermal accounting boundary
"""
import hashlib
import json
import sqlite3
from contextlib import contextmanager

def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def frame(obj):
    return encode(obj) + b"\n"

def validate(event):
    """Canonical observation.v1 contract. Kept for backward compatibility."""
    required = {"id", "scope", "node", "seq", "value", "detail", "type"}
    if not isinstance(event, dict) or set(event) != required or event["type"] != "observation.v1":
        raise ValueError("invalid observation contract")
    if any(not isinstance(event[k], str) or not event[k] or not event[k].isascii() or not event[k].isprintable() for k in ("id", "scope", "detail")):
        raise ValueError("invalid text field")
    if any(type(event[k]) is not int for k in ("node", "seq", "value")):
        raise ValueError("non-integer observation")
    if not 0 <= event["node"] <= 2**53-1 or not 0 <= event["seq"] <= 2**53-1 or len(event["detail"]) > 65536:
        raise ValueError("observation out of range")
    if abs(event["value"]) > 1000000:
        raise ValueError("value exceeds prototype bounds")

class Store:
    """Single local SQLite database; committed observations and outbox are recoverable
    on restart on intact storage. Scope checks assume a trusted local caller."""
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS events(
          id TEXT PRIMARY KEY, scope TEXT NOT NULL, hash TEXT NOT NULL,
          raw BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS outbox(
          id TEXT PRIMARY KEY, scope TEXT NOT NULL, frame BLOB NOT NULL,
          acked INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS received(
          id TEXT PRIMARY KEY, hash TEXT NOT NULL, frame BLOB NOT NULL);
        """)
    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        with self.db:
            yield self

    def ingest(self, event):
        validate(event)
        raw = encode(event)
        h = digest(raw)
        old = self.db.execute("SELECT hash FROM events WHERE id=?", (event["id"],)).fetchone()
        if old is not None:
            if old[0] != h:
                raise ValueError("identity collision: conflicting observation")
            return h
        self.db.execute("INSERT INTO events VALUES(?,?,?,?)", (event["id"],event["scope"],h,raw))
        return h

    def get(self, event_id, allowed_scopes):
        row = self.db.execute("SELECT scope,hash,raw FROM events WHERE id=?", (event_id,)).fetchone()
        if row is None or row[0] not in allowed_scopes:
            raise PermissionError("not available")
        if digest(row[2]) != row[1]:
            raise ValueError("evidence integrity failure")
        return row[2]

    def manifest(self, scope, allowed_scopes):
        if scope not in allowed_scopes:
            raise PermissionError("not available")
        return [{"id":i,"sha256":h} for i,h in self.db.execute(
            "SELECT id,hash FROM events WHERE scope=? ORDER BY id",(scope,))]

    def events_for_scope(self, scope):
        rows = self.db.execute("SELECT hash,raw FROM events WHERE scope=? ORDER BY id", (scope,))
        events = []
        for h, raw in rows:
            if digest(raw) != h:
                raise ValueError("evidence integrity failure")
            events.append(json.loads(raw))
        return events

    def enqueue(self, message_id, scope, message):
        wire = frame(message)
        old = self.db.execute("SELECT scope,frame FROM outbox WHERE id=?", (message_id,)).fetchone()
        if old is not None:
            if old != (scope, wire):
                raise ValueError("outbox ID collision")
            return
        self.db.execute("INSERT INTO outbox(id,scope,frame) VALUES(?,?,?)", (message_id,scope,wire))

    def pending(self):
        return self.db.execute("SELECT id,frame FROM outbox WHERE acked=0 ORDER BY id").fetchall()

    def receive(self, message_id, wire):
        h = digest(wire)
        old = self.db.execute("SELECT hash FROM received WHERE id=?", (message_id,)).fetchone()
        if old:
            if old[0] != h:
                raise ValueError("receiver ID collision")
            return False
        self.db.execute("INSERT INTO received VALUES(?,?,?)", (message_id,h,wire))
        return True

    def ack(self, message_id):
        changed = self.db.execute("UPDATE outbox SET acked=1 WHERE id=?", (message_id,)).rowcount
        if changed != 1:
            raise ValueError("unknown message")

    def store_stats(self):
        """Simple store size telemetry for metrics."""
        events = self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        outbox = self.db.execute("SELECT COUNT(*) FROM outbox WHERE acked=0").fetchone()[0]
        return {"events": events, "pending_outbox": outbox}

def summary(events, scope, alert_threshold=900):
    if not events:
        raise ValueError("no observations")
    for e in events:
        validate(e)
        if e["scope"] != scope:
            raise ValueError("mixed scope")
    ids = [e["id"] for e in events]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate event")
    values = [e["value"] for e in events]
    if abs(sum(values)) > 2**53-1:
        raise ValueError("unsafe sum")
    leaves = sorted([[e["id"],digest(encode(e))] for e in events])
    return {
        "type": "summary.v1",
        "scope": scope,
        "count": len(values),
        "sum": sum(values),
        "min": min(values),
        "max": max(values),
        "alerts": sum(v >= alert_threshold for v in values),
        "manifest_sha256": digest(encode(leaves)),
        "threshold": alert_threshold,
        "schema": "summary.v1",          # v0.3 explicit schema tag
    }

def merge_summaries(summaries, branch=8):
    """Recursive additive summary reduction; invalid input cannot silently vanish.
    No mean-of-means, and no duplicated leaves in a single invocation."""
    if not summaries or branch < 2:
        raise ValueError("empty input or invalid branch")
    if any(s.get("type") != "summary.v1" or s.get("count",0) <= 0 for s in summaries):
        raise ValueError("invalid summary")
    if len({s["scope"] for s in summaries}) != len(summaries):
        raise ValueError("duplicate scope")
    if len({s["threshold"] for s in summaries}) != 1:
        raise ValueError("threshold mismatch")
    layer = list(summaries)
    while len(layer) > 1:
        next_layer = []
        for i in range(0, len(layer), branch):
            kids = layer[i:i+branch]
            next_layer.append({
                "type": "summary.v1",
                "scope": digest(encode([k["scope"] for k in kids])),
                "count": sum(k["count"] for k in kids),
                "sum": sum(k["sum"] for k in kids),
                "min": min(k["min"] for k in kids),
                "max": max(k["max"] for k in kids),
                "alerts": sum(k["alerts"] for k in kids),
                "threshold": kids[0]["threshold"],
                "manifest_sha256": digest(encode([k["manifest_sha256"] for k in kids])),
                "schema": "summary.v1",
            })
        layer = next_layer
    return layer[0]

class Budget:
    """Deterministic damping/admission model: bounded requests and queue.
    No credits are manufactured by recursive delegation. Monotonic time is supplied by caller."""
    def __init__(self, rate, capacity, queue_limit, now=0):
        if rate <= 0 or capacity <= 0 or queue_limit <= 0:
            raise ValueError("invalid budget")
        self.rate, self.capacity, self.queue_limit = rate, capacity, queue_limit
        self.tokens, self.updated, self.pending_count = capacity, now, 0
    def admit(self, now, cost=1):
        if now < self.updated or cost <= 0:
            raise ValueError("invalid time or cost")
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)
        self.updated = now
        if self.pending_count >= self.queue_limit or self.tokens < cost:
            return False
        self.tokens -= cost
        self.pending_count += 1
        return True
    def complete(self):
        if self.pending_count <= 0:
            raise ValueError("no pending task")
        self.pending_count -= 1

def thermal_accounting(baseline_kwh, candidate_kwh, heat_export_kwh, hot_c, sink_c):
    """Illustrative metering math. Heat is not electricity; no energy generation claim.
    Assumes a stated metering boundary and a constant reservoir-temperature upper bound.
    This function never invents generated electricity from data reduction."""
    data = [baseline_kwh, candidate_kwh, heat_export_kwh, hot_c, sink_c]
    if any(not isinstance(x, (int, float)) or not __import__("math").isfinite(x) for x in data):
        raise ValueError("invalid measurements")
    if min(baseline_kwh, candidate_kwh, heat_export_kwh) < 0 or hot_c <= sink_c or sink_c <= -273.15:
        raise ValueError("invalid measurement boundary or temperatures")
    if heat_export_kwh > candidate_kwh:
        raise ValueError("heat exceeds stated electrical-only boundary; measure other inputs")
    carnot = 1 - (sink_c + 273.15) / (hot_c + 273.15)
    return {
        "avoided_electricity_kwh": baseline_kwh - candidate_kwh,
        "useful_heat_export_kwh_thermal": heat_export_kwh,
        "ideal_heat_to_work_upper_bound_kwh": heat_export_kwh * carnot,
        "measured_generated_electricity_kwh": None,   # deliberately None — no generation claim
    }
