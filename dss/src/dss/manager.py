import argparse
import socket
from typing import Dict, Tuple

from dss.common.utils import jload, jdump, trace
from dss.common.protocol import ok, fail

class Manager:
    def __init__(self, manager_port: int):
        self.manager_port = manager_port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", self.manager_port))

        # Placeholders for later commits
        self.users: Dict[str, dict] = {}
        self.disks: Dict[str, dict] = {}
        self.dsses: Dict[str, dict] = {}

        trace("MANAGER", f"Listening on 0.0.0.0:{self.manager_port}")

    def _reply(self, addr, payload: Dict[str, object]):
        self.sock.sendto(jdump(payload), addr)

    # Main Loop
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

            # Handlers to be added in next commits
            resp = fail(f"unknown cmd '{cmd}'")

            trace("MANAGER/SEND", f"{addr} <- {resp}")
            self._reply(addr, resp)

def main():
    ap = argparse.ArgumentParser(description="DSS Manager (UDP)")
    ap.add_argument("--manager-port", type=int, required=True)
    args = ap.parse_args()
    Manager(args.manager_port).serve_forever()

if __name__ == "__main__":
    main()
