"""
Minimal JSON-over-UDP protocol helpers for the DSS.
"""

from dataclasses import dataclass, asdict
from typing import Dict, Any

@dataclass
class BaseMsg:
    cmd: str
    role: str         # "user" or "disk"
    name: str         # user or disk name
    ipv4: str
    m_port: int
    c_port: int
    ts: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

# Manager response schema
def ok(msg: str, data: Dict[str, Any] | None = None) -> Dict[str, Any]:
    return {"rc": "SUCCESS", "msg": msg, "data": data or {}}

def fail(msg: str, data: Dict[str, Any] | None = None) -> Dict[str, Any]:
    return {"rc": "FAILURE", "msg": msg, "data": data or {}}
