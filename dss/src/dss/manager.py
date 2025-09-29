import argparse
import socket
from typing import Dict, Tuple, List

from dss.common.utils import jload, jdump, trace, now_iso, is_power_of_two
from dss.common.protocol import ok, fail

UserRec = Dict[str, object]
DiskRec = Dict[str, object]
DSSRec  = Dict[str, object]

class Manager:
    """
    Manager process for the DSS.

    Responsibilities (so far):
      - track registered users and disks
      - enforce port uniqueness per IPv4
      - implement configure-dss (n=3), selecting Free disks and marking them InDSS
      - support deregistration rules (can't deregister a disk if it's InDSS)
    """

    def __init__(self, manager_port: int):
        self.manager_port = manager_port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", self.manager_port))

        # In-memory tables
        self.users: Dict[str, UserRec] = {}
        self.disks: Dict[str, DiskRec] = {}
        self.dsses: Dict[str, DSSRec]  = {}

        # Track used ports on each IPv4 so two peers can't reuse the same m/c port.
        self.used_m_ports: set[Tuple[str, int]] = set()
        self.used_c_ports: set[Tuple[str, int]] = set()

        trace("MANAGER", f"Listening on 0.0.0.0:{self.manager_port}")

    # ------------ Helpers ------------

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
            "state": "Free",  # Free or InDSS
            "dss": None,
            "ts": now_iso()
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

    # ---------- DSS configuration ----------

    def _validate_configure_args(self, msg: Dict[str, object]):
        """
        Validate: user exists, n == 3, and stripe_unit is a power-of-two in a reasonable range.
        Returns (ok_bool, failure_dict_or_None).
        """
        user = str(msg.get("name", ""))
        if user not in self.users:
            return False, fail("requesting user is not registered")

        # The milestone explicitly wants n=3.
        try:
            n = int(msg.get("n", 0))
        except Exception:
            return False, fail("n must be an integer (milestone requires n=3)")
        if n != 3:
            return False, fail("n must be exactly 3 for the milestone")

        # stripe unit sanity: 128B .. 1MB and power-of-two
        try:
            su = int(msg.get("stripe_unit", 4096))
        except Exception:
            return False, fail("stripe_unit must be an integer")
        if su < 128 or su > 1024 * 1024 or not is_power_of_two(su):
            return False, fail("stripe_unit must be power-of-two within [128, 1048576] bytes")

        # unique DSS name
        dss_name = str(msg.get("dss_name", "")).strip()
        if not dss_name:
            return False, fail("dss_name must be non-empty")
        if dss_name in self.dsses:
            return False, fail(f"dss '{dss_name}' already exists")

        return True, None

    def handle_configure_dss(self, msg: Dict[str, object]):
        """
        Success path: choose 3 'Free' disks, mark them 'InDSS', and record the DSS.
        """
        ok_args, err = self._validate_configure_args(msg)
        if not ok_args:
            return err

        dss_name = str(msg["dss_name"])
        n = int(msg["n"])
        stripe = int(msg.get("stripe_unit", 4096))

        # Find all free disks and sort by name for deterministic behavior.
        free_disks: List[str] = sorted([name for name, rec in self.disks.items() if rec["state"] == "Free"])

        if len(free_disks) >= n:
            chosen = free_disks[:n]
            for dn in chosen:
                self.disks[dn]["state"] = "InDSS"
                self.disks[dn]["dss"] = dss_name

            self.dsses[dss_name] = {
                "name": dss_name,
                "n": n,
                "stripe_unit": stripe,
                "disks": chosen,
                "created_ts": now_iso()
            }
            return ok(f"configured dss '{dss_name}'", {"dss": self.dsses[dss_name]})

        return fail("configure-dss: not enough free disks")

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
    ap.add_argument("--manager-port", type=int, required=True, help="UDP port manager listens on")
    args = ap.parse_args()
    Manager(args.manager_port).serve_forever()

if __name__ == "__main__":
    main()
