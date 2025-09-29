import argparse
import socket
import sys

from dss.common.utils import jdump, jload, trace, now_iso, ip_of_this_host

def send_and_recv(sock, mgr_addr, payload):
    """
    Send one JSON message to the manager and wait for one reply.
    All traffic is UDP.
    """
    trace("USER/SEND", f"-> {mgr_addr} {payload}")
    sock.sendto(jdump(payload), mgr_addr)
    buf, addr = sock.recvfrom(64 * 1024)
    resp = jload(buf)
    trace("USER/RECV", f"<- {addr} {resp}")
    return resp

def main():
    ap = argparse.ArgumentParser(description="DSS User (UDP)")
    ap.add_argument("--name", required=True, help="Unique user name")
    ap.add_argument("--manager", required=True, help="host:port of manager")
    ap.add_argument("--m-port", type=int, required=True, help="User's UDP management port (listening)")
    ap.add_argument("--c-port", type=int, required=True, help="User's UDP command port")
    args = ap.parse_args()

    mgr_host, mgr_port_s = args.manager.split(":")
    mgr_addr = (mgr_host, int(mgr_port_s))
    ipv4 = ip_of_this_host()

    # Bind management socket so replies return to the right place.
    m_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    m_sock.bind(("0.0.0.0", args.m_port))

    trace("USER", f"name={args.name} ipv4={ipv4} m_port={args.m_port} c_port={args.c_port} manager={mgr_addr}")

    print("Commands:")
    print("  register-user")
    print("  deregister-user")
    print("  configure-dss <dss-name> <n> [stripe_unit_bytes]")
    print("  state")
    print("  quit")

    for line in sys.stdin:
        parts = line.strip().split()
        if not parts:
            continue

        cmd = parts[0]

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

        elif cmd == "configure-dss":
            # Usage: configure-dss <dss-name> <n> [stripe_unit_bytes]
            if len(parts) < 3:
                print("usage: configure-dss <dss-name> <n> [stripe_unit_bytes]")
                continue
            dss_name = parts[1]
            try:
                n = int(parts[2])
            except ValueError:
                print("n must be an integer (i.e. n=3)")
                continue
            # default stripe unit = 4096 bytes unless caller specifies
            stripe = 4096
            if len(parts) >= 4:
                try:
                    stripe = int(parts[3])
                except ValueError:
                    print("stripe_unit_bytes must be an integer")
                    continue

            payload = {
                "cmd": "configure-dss", "role": "user",
                "name": args.name, "ipv4": ipv4,
                "m_port": args.m_port, "c_port": args.c_port,
                "ts": now_iso(),
                "dss_name": dss_name,
                "n": n,
                "stripe_unit": stripe
            }
            send_and_recv(m_sock, mgr_addr, payload)

        elif cmd == "state":
            payload = {
                "cmd": "dump-state", "role": "user",
                "name": args.name, "ipv4": ipv4,
                "m_port": args.m_port, "c_port": args.c_port,
                "ts": now_iso()
            }
            send_and_recv(m_sock, mgr_addr, payload)

        else:
            print("unknown command")

    trace("USER", "terminated")

if __name__ == "__main__":
    main()
