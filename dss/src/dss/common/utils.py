import json
import socket
import sys
import time
from datetime import datetime

ISO = "%Y-%m-%dT%H:%M:%S.%fZ"

def now_iso() -> str:
    """Return current time in ISO8601 (UTC-like) for trace readability."""
    return datetime.utcnow().strftime(ISO)

def ip_of_this_host() -> str:
    """
    Best-effort local IPv4 for traces.
    Falls back to loopback if resolution fails.
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Doesn't really need to be reachable, 
        # it's just used to let the OS pick an interface
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def jdump(obj: dict) -> bytes:
    """Encode a dict as compact JSON bytes."""
    return (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")

def jload(buf: bytes) -> dict:
    """Decode JSON bytes to dict. Raises on malformed input."""
    return json.loads(buf.decode("utf-8").strip())

def trace(prefix: str, msg: str):
    """Uniform timestamped stdout tracing."""
    sys.stdout.write(f"[{now_iso()}] {prefix}: {msg}\n")
    sys.stdout.flush()

def is_power_of_two(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0

def sleep_ms(ms: int):
    time.sleep(ms / 1000.0)
