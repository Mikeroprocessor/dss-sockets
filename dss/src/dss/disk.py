import argparse
import socket
import sys

from dss.common.utils import jdump, jload, trace, now_iso, ip_of_this_host

def send_and_recv(sock, mgr_addr, payload):
    trace("DISK/SEND", f"-> {mgr_addr} {payload}")
    sock.sendto(jdump(payload), mgr_addr)
    buf, addr = sock.recvfrom(64 * 1024)
    resp = jload(buf)
    trace("DISK/RECV", f"<- {addr} {resp}")
    return resp

def main():
    ap = argparse.ArgumentParser(description="DSS Disk (UDP)")
    ap.add_argument("--name", required=True)
    ap.add_argument("--manager", required=True, help="host:port of manager")
    ap.add_argument("--m-port", type=int, required=True)
    ap.add_argument("--c-port", type=int, required=True)
    args = ap.parse_args()

    mgr_host, mgr_port_s = args.manager.split(":")
    mgr_addr = (mgr_host, int(mgr_port_s))
    ipv4 = ip_of_this_host()

    m_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    m_sock.bind(("0.0.0.0", args.m_port))

    trace("DISK", f"name={args.name} ipv4={ipv4} m_port={args.m_port} c_port={args.c_port} manager={mgr_addr}")

    print("Commands: register-disk | deregister-disk | quit")
    for line in sys.stdin:
        cmd = line.strip()
        if cmd == "quit":
            break
        elif cmd == "register-disk":
            payload = {
                "cmd": "register-disk", "role": "disk",
                "name": args.name, "ipv4": ipv4,
                "m_port": args.m_port, "c_port": args.c_port,
                "ts": now_iso()
            }
            send_and_recv(m_sock, mgr_addr, payload)
        elif cmd == "deregister-disk":
            payload = {
                "cmd": "deregister-disk", "role": "disk",
                "name": args.name, "ipv4": ipv4,
                "m_port": args.m_port, "c_port": args.c_port,
                "ts": now_iso()
            }
            send_and_recv(m_sock, mgr_addr, payload)
        else:
            print("unknown command")

    trace("DISK", "terminated")

if __name__ == "__main__":
    main()
