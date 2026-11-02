#!/usr/bin/env python3
"""Non-invasive single-host indicator check for CVE-2011-2523.

Reads the FTP greeting and checks whether TCP/6200 accepts a connection.
It does not authenticate, send an exploit trigger, or issue shell commands.
"""

import argparse
import socket
import sys


def valid_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def read_ftp_banner(host: str, port: int, timeout: float) -> tuple[str | None, str | None]:
    try:
        with socket.create_connection((host, port), timeout=timeout) as connection:
            connection.settimeout(timeout)
            data = connection.recv(1024)
            banner = data.decode("utf-8", errors="replace").strip()
            return (banner or "<empty greeting>"), None
    except OSError as exc:
        return None, str(exc)


def port_accepts_connection(host: str, port: int, timeout: float) -> tuple[bool, str | None]:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, None
    except OSError as exc:
        return False, str(exc)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check one authorized lab host for non-conclusive CVE-2011-2523 indicators."
    )
    parser.add_argument("--host", required=True, help="one authorized lab hostname or IP")
    parser.add_argument("--ftp-port", type=valid_port, default=21)
    parser.add_argument("--backdoor-port", type=valid_port, default=6200)
    parser.add_argument("--timeout", type=float, default=2.0, help="socket timeout in seconds")
    args = parser.parse_args()

    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")

    print(f"Target: {args.host}:{args.ftp_port} (single host; authorized lab only)")
    banner, banner_error = read_ftp_banner(args.host, args.ftp_port, args.timeout)
    if banner is None:
        print(f"FTP greeting: unavailable ({banner_error})")
    else:
        print(f"FTP greeting: {banner.replace(chr(13), ' ').replace(chr(10), ' ')}")

    port_open, port_error = port_accepts_connection(
        args.host, args.backdoor_port, args.timeout
    )
    if port_open:
        print(f"TCP/{args.backdoor_port}: accepts a connection (no data sent)")
    else:
        print(f"TCP/{args.backdoor_port}: no connection ({port_error})")

    banner_suggests_version = banner is not None and "vsftpd 2.3.4" in banner.lower()
    if banner_suggests_version and port_open:
        print("Assessment: suspicious indicators; investigate and isolate the lab host.")
    elif banner_suggests_version:
        print("Assessment: suspicious version banner only; this does not confirm a backdoor.")
    elif port_open:
        print("Assessment: TCP/6200 is open; service identity is unconfirmed.")
    else:
        print("Assessment: no indicators observed; this does not prove the host is safe.")

    print("Limit: banners can be changed and the compromised build cannot be identified by version alone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
