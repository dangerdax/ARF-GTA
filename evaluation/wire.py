"""Evaluation framing and transport, independent of ARF's wire helpers."""
import gzip
import json
import socket
import struct
import time
from dataclasses import dataclass

MAX_FRAME = 16 * 1024 * 1024

class TransportFault(ConnectionError):
    pass

class ProtocolFault(ValueError):
    pass

def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")

def pack(raw):
    if not 0 < len(raw) <= MAX_FRAME:
        raise ProtocolFault("frame length")
    return struct.pack(">I", len(raw)) + raw

def read_exact(sock, count):
    parts = bytearray()
    while len(parts) < count:
        part = sock.recv(count - len(parts))
        if not part:
            raise TransportFault("truncated frame")
        parts.extend(part)
    return bytes(parts)

def read_packet(sock):
    head = read_exact(sock, 4)
    n = int.from_bytes(head, "big")
    if not 0 < n <= MAX_FRAME:
        raise ProtocolFault("invalid frame length")
    return read_exact(sock, n)

def response(obj):
    return pack(gzip.compress(encode(obj), compresslevel=6, mtime=0))

@dataclass
class Sample:
    result: dict
    sent: int
    received: int
    client_cpu_ns: int
    wall_ns: int

def request(port, token, scope, op, timeout=2.0, **fields):
    """Count actual successful application bytes on TCP; failures are not samples."""
    start, cpu = time.perf_counter_ns(), time.process_time_ns()
    packet = pack(encode(dict(version="arf/1", token=token, scope=scope, op=op, **fields)))
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(packet)
            body = read_packet(sock)
    except OSError as exc:
        raise TransportFault(str(exc)) from exc
    try:
        result = json.loads(gzip.decompress(body))
    except (ValueError, OSError, EOFError) as exc:
        raise ProtocolFault("invalid gzip/JSON response") from exc
    if type(result) is not dict:
        raise ProtocolFault("invalid response object")
    return Sample(result, len(packet), len(body) + 4, time.process_time_ns()-cpu,
                  time.perf_counter_ns()-start)
