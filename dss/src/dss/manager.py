import argparse
import socket
from typing import Dict, Tuple

from dss.common.utils import jload, jdump, trace, now_iso
from dss.common.protocol import ok, fail

UserRec = Dict[str, object]
DiskRec = Dict[str, object]
DSSRec  = Dict[str, object]

class Manager:
    def __init__(self, manager_port: int):
        self.manager_port = manager_port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", self.manager_port))

        # State
        self.users: Dict[str, UserRec] = {}
        self.disks: Dict[str, DiskRec] = {}
        self.dsses: Dict[str, DSSRec]  = {}

        # Track used ports on each IPv4 to prevent duplicates
        self.used_m_ports: set[Tuple[str, int]] = set()
        self.used_c_ports: set[Tuple[str, int]] = set()

        trace("MANAGER", f"Listening on 0.0.0.0:{self.manager_port}")

    def _reply(self, addr, payload: Dict[str, object]):
        self.sock.sendto(jdump(payload), addr)

    def _ports_unique(self, ipv4: str, m_port: int, c_port: int) -> bool:
        return ((ipv4, m_port) not in self.used_m_ports) and ((ipv4, c_port) not in self.used_c_ports)

    def _reserve_ports(self, ipv4: str, m_port: int, c_port: int):
        self.used_m_ports.add((ipv4, m_port))
        self.used_c_ports.add((ipv4, c_port))

    def _release_ports(self, ipv4: str, m_port: int, c_port: int):
        self.used_m_ports.discard((ipv4, m_port))
        self.used_c_ports.discard((ipv4, c_port))

    # ---------- User handlers ----------
    def handle_register_user(self, msg: Dict[str, object]):
        name = str(msg["name"]); ipv4 = str(msg["ipv4"])
        m_port = int(msg["m_port"]); c_port = int(msg["c_port"])
        if name in self.users:
            return fail(f"user '{name}' already registered")
        if not self._ports_unique(ipv4, m_port, c_port):
            return fail("m_port or c_port already in use on this IPv4")
        self.users[name] = {"name": name, "ipv4": ipv4, "m_port": m_port, "c_port": c_port, "ts": now_iso()}
        self._reserve_ports(ipv4, m_port, c_port)
        return ok(f"registered user '{name}'")

    def handle_deregister_user(self, msg: Dict[str, object]):
        name = str(msg["name"])
        rec = self.users.get(name)
        if not rec:
            return fail(f"user '{name}' not found")
        self._release_ports(rec["ipv4"], rec["m_port"], rec["c_port"])
        del self.users[name]
        return ok(f"deregistered user '{name}'")

    # ---------- Disk handlers ----------
    def handle_register_disk(self, msg: Dict[str, object]):
        name = str(msg["name"]); ipv4 = str(msg["ipv4"])
        m_port = int(msg["m_port"]); c_port = int(msg["c_port"])
        if name in self.disks:
            return fail(f"disk '{name}' already registered")
        if not self._ports_unique(ipv4, m_port, c_port):
            return fail("m_port or c_port already in use on this IPv4")
        self.disks[name] = {
            "name": name, "ipv4": ipv4, "m_port": m_port, "c_port": c_port,
            "state": "Free", "dss": None, "ts": now_iso()
        }
        self._reserve_ports(ipv4, m_port, c_port)
        return ok(f"registered disk '{name}'")

    def handle_deregister_disk(self, msg: Dict[str, object]):
        name = str(msg["name"])
        rec = self.disks.get(name)
        if not rec:
            return fail(f"disk '{name}' not found")
        if rec["state"] != "Free":
            return fail(f"disk '{name}' is InDSS; cannot deregister")
        self._release_ports(rec["ipv4"], rec["m_port"], rec["c_port"])
        del self.disks[name]
        return ok(f"deregistered disk '{name}'")

    # ---------- DSS handler (stub) ----------
    def handle_configure_dss(self, msg: Dict[str, object]):
        # For now, just prove command routing works
        return fail("configure-dss not implemented yet")

    # ---------- Main loop ----------
    def serve_forever(self):
        while True:
            buf, addr = self.sock.recvfrom(64 * 1024)
            try:
                msg = jload(buf)
            except Exception as e:
                trace("MANAGER/RECV", f"malformed from {addr}: {e}")
                self._reply(addr, fail("malformed JSON"))
                continue
            cmd = msg.get("cmd", "")
            trace("MANAGER/RECV", f"{addr} -> {cmd} {msg}")
            if   cmd == "register-user":    resp = self.handle_register_user(msg)
            elif cmd == "deregister-user":  resp = self.handle_deregister_user(msg)
            elif cmd == "register-disk":    resp = self.handle_register_disk(msg)
            elif cmd == "deregister-disk":  resp = self.handle_deregister_disk(msg)
            elif cmd == "configure-dss":    resp = self.handle_configure_dss(msg)
            else:                           resp = fail(f"unknown cmd '{cmd}'")
            trace("MANAGER/SEND", f"{addr} <- {resp}")
            self._reply(addr, resp)

def main():
    ap = argparse.ArgumentParser(description="DSS Manager (UDP)")
    ap.add_argument("--manager-port", type=int, required=True)
    args = ap.parse_args()
    Manager(args.manager_port).serve_forever()

if __name__ == "__main__":
    main()
