"""ARF v0.3 local reference data plane. Loopback only, token-authenticated.
A single server process owns the durable store. Not a production security boundary.

v0.3 additions:
- Metrics collection on every request
- Cost-aware route decision (still falls back to pure byte comparison)
- Explicit schema tag on responses
- External-bypass flag support (client can force direct)
"""
import argparse
import gzip
import hmac
import json
import os
import socket
import socketserver
import struct
import time
from .core import Store, encode, summary, validate
from .cost import CostEstimate, choose_route_cost_aware, from_byte_sizes
from .metrics import default_metrics as metrics

MAX_FRAME = 16 * 1024 * 1024
MAX_RECORDS = 512
VERSION = "arf/1"

def read_exact(sock, n):
    chunks = bytearray()
    while len(chunks) < n:
        chunk = sock.recv(n - len(chunks))
        if not chunk:
            raise EOFError("truncated frame")
        chunks.extend(chunk)
    return bytes(chunks)

def read_frame(sock):
    n = struct.unpack("!I", read_exact(sock, 4))[0]
    if not 0 < n <= MAX_FRAME:
        raise ValueError("frame size out of range")
    return read_exact(sock, n)

def framed(payload):
    if not 0 < len(payload) <= MAX_FRAME:
        raise ValueError("frame size out of range")
    return struct.pack("!I", len(payload)) + payload

def compressed(obj):
    return gzip.compress(encode(obj), compresslevel=6, mtime=0)

class DataPlane:
    def __init__(self, store, token, scope_prefix):
        if len(token) < 16 or not scope_prefix:
            raise ValueError("token length or scope prefix invalid")
        self.store = store
        self.token = token
        self.scope_prefix = scope_prefix

    def process(self, request):
        t0 = time.perf_counter()
        metrics.inc("requests_total")
        try:
            if not isinstance(request, dict) or request.get("version") != VERSION:
                raise ValueError("invalid protocol")
            token = request.get("token")
            if not isinstance(token, str) or not token.isascii() or not hmac.compare_digest(token, self.token):
                metrics.inc("auth_failures")
                raise PermissionError("not authorized")
            scope = request.get("scope")
            if (not isinstance(scope, str) or not scope.isascii() or not scope.isprintable()
                    or len(scope) > 128 or not scope.startswith(self.scope_prefix)):
                metrics.inc("auth_failures")
                raise PermissionError("not authorized")
            op = request.get("op")
            common = {"version", "token", "scope", "op"}

            if op == "ingest":
                if set(request) != common | {"events"}:
                    raise ValueError("invalid ingest contract")
                events = request["events"]
                if not isinstance(events, list) or not 0 < len(events) <= MAX_RECORDS:
                    raise ValueError("invalid batch size")
                for e in events:
                    validate(e)
                    if e["scope"] != scope:
                        raise PermissionError("not authorized")
                with self.store.transaction():
                    for e in events:
                        self.store.ingest(e)
                    count = self.store.db.execute(
                        "SELECT COUNT(*) FROM events WHERE scope=?", (scope,)
                    ).fetchone()[0]
                    if count > MAX_RECORDS:
                        raise ValueError("scope record limit exceeded")
                metrics.inc("ingest_events", len(events))
                metrics.observe("ingest_batch_size", len(events))
                result = compressed({"ok": True, "version": VERSION, "committed_count": count, "schema": "observation.v1"})
                metrics.observe("request_latency_ms", (time.perf_counter() - t0) * 1000)
                return result

            if op == "query":
                # v0.3: allow optional force_direct (external bypass)
                allowed_extra = {"ids", "mode"}
                if "force_direct" in request:
                    allowed_extra = allowed_extra | {"force_direct"}
                if set(request) - common != allowed_extra and set(request) != common | {"ids", "mode"}:
                    # tolerate exact original contract
                    if set(request) != common | {"ids", "mode"}:
                        raise ValueError("invalid query contract")
                ids = request["ids"]
                mode = request["mode"]
                force_direct = bool(request.get("force_direct", False))
                if mode not in ("auto", "direct", "relay") or not isinstance(ids, list) or len(ids) > MAX_RECORDS or any(not isinstance(i, str) for i in ids):
                    raise ValueError("invalid query")
                events = self.store.events_for_scope(scope)
                if not events:
                    raise ValueError("no observations")
                by_id = {e["id"]: e for e in events}
                if len(set(ids)) != len(ids) or not set(ids).issubset(by_id):
                    raise ValueError("duplicate or unavailable record")
                s = summary(events, scope)
                raw = {"ok": True, "version": VERSION, "summary": s, "schema": "summary.v1"}
                direct = compressed(dict(raw, route="direct", records=events))
                if force_direct or mode == "direct" or len(ids) == len(events):
                    metrics.inc("route_direct")
                    metrics.observe("request_latency_ms", (time.perf_counter() - t0) * 1000)
                    return direct
                selected_ids = set(ids)
                selected = [e for e in events if e["id"] in selected_ids or e["value"] >= s["threshold"]]
                relay = compressed(dict(raw, route="relay", records=selected))
                if mode == "relay":
                    metrics.inc("route_relay")
                    metrics.observe("request_latency_ms", (time.perf_counter() - t0) * 1000)
                    return relay
                # Cost-aware decision (byte + small compute proxy)
                d_est, r_est = from_byte_sizes(len(direct) + 4, len(relay) + 4)
                chosen = choose_route_cost_aware(d_est, r_est)
                if chosen == "relay":
                    metrics.inc("route_relay")
                    metrics.observe("request_latency_ms", (time.perf_counter() - t0) * 1000)
                    return relay
                metrics.inc("route_direct")
                metrics.observe("request_latency_ms", (time.perf_counter() - t0) * 1000)
                return direct

            if op == "metrics":
                # Lightweight introspection (still requires valid token + scope prefix)
                stats = self.store.store_stats()
                return compressed({
                    "ok": True,
                    "version": VERSION,
                    "metrics": metrics.snapshot(),
                    "store": stats,
                })

            raise ValueError("unknown operation")
        except Exception:
            metrics.inc("errors")
            raise

class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(10)
        try:
            req = json.loads(read_frame(self.request))
            result = self.server.plane.process(req)
            payload = framed(result)
        except PermissionError:
            payload = framed(compressed({"ok": False, "error": "not authorized"}))
        except (ValueError, TypeError, KeyError, UnicodeError, EOFError, RecursionError):
            payload = framed(compressed({"ok": False, "error": "invalid request or unavailable evidence"}))
        except OSError:
            return
        try:
            self.request.sendall(payload)
        except OSError:
            pass

class Server(socketserver.TCPServer):
    allow_reuse_address = True

def call(port, token, scope, op, **fields):
    """Returns result and actual framed application bytes in both directions."""
    req = framed(encode(dict(version=VERSION, token=token, scope=scope, op=op, **fields)))
    with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
        sock.sendall(req)
        body = read_frame(sock)
    return json.loads(gzip.decompress(body)), len(req) + len(body) + 4

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--scope-prefix", default="cell-")
    args = p.parse_args()
    token = os.environ.get("ARF_TOKEN", "")
    if not token.isascii():
        raise ValueError("ASCII token required")
    store = Store(args.db)
    try:
        with Server(("127.0.0.1", args.port), Handler) as server:
            server.plane = DataPlane(store, token, args.scope_prefix)
            print(json.dumps({"port": server.server_address[1], "protocol": VERSION, "version": "0.3.0"}), flush=True)
            server.serve_forever()
    finally:
        store.close()

if __name__ == "__main__":
    main()
