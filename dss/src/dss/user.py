import argparse
import socket
import sys

from dss.common.utils import jdump, jload, trace, now_iso, ip_of_this_host

def send_and_recv(sock, mgr_addr, payload):
    trace("USER/SEND", f"-> {mgr_addr} {payload}")
    sock.sendto(jdump(payload), mgr_addr)
    buf, addr = sock.recvfrom(64 * 1024)
    resp = jload(buf)
    trace("USER/RECV", f"<- {addr} {resp}")
    return resp

def main():
    ap = argparse.ArgumentParser(description="DSS User (UDP)")
    ap.add_argument("--name", required=True)
    ap.add_argument("--manager", required=True, help="host:port of manager")
    ap.add_argument("--m-port", type=int, required=True)
    ap.add_argument("--c-port", type=int, required=True)
    args = ap.parse_args()

    mgr_host, mgr_port_s = args.manager.split(":")
    mgr_addr = (mgr_host, int(mgr_port_s))
    ipv4 = ip_of_this_host()

    # Bind management socket on given m-port so manager replies to the correct port.
    m_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    m_sock.bind(("0.0.0.0", args.m_port))

    trace("USER", f"name={args.name} ipv4={ipv4} m_port={args.m_port} c_port={args.c_port} manager={mgr_addr}")

    print("Commands: register-user | deregister-user | quit")
    for line in sys.stdin:
        cmd = line.strip()
        if cmd == "quit":
            break
        elif cmd == "register-user":
            payload = {
                "cmd": "register-user", "role": "user",
                "name": args.name, "ipv4": ipv4,
                "m_port": args.m_port, "c_port": args.c_port,
                "ts": now_iso()
            }
            send_and_recv(m_sock, mgr_addr, payload)
        elif cmd == "deregister-user":
            payload = {
                "cmd": "deregister-user", "role": "user",
                "name": args.name, "ipv4": ipv4,
                "m_port": args.m_port, "c_port": args.c_port,
                "ts": now_iso()
            }
            send_and_recv(m_sock, mgr_addr, payload)
            # After successful deregistration, exit.
        else:
            print("unknown command")

    trace("USER", "terminated")

if __name__ == "__main__":
    main()
