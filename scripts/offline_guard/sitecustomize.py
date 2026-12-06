"""Opt-in egress check for the Phase 07 API, worker and Python parser children."""
import ipaddress
import json
import os
from pathlib import Path
import sys


def install(logfile):
    log = Path(logfile)

    def record(event):
        with log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "event": event}) + "\n")

    def audit(event, args):
        if event == "socket.getaddrinfo":
            host = args[0]
        elif event in {"socket.connect", "socket.sendto"}:
            address = args[1]
            if not isinstance(address, tuple):
                return
            host = address[0]
        else:
            return
        if host is None or host in ("localhost", b"localhost"):
            return
        try:
            address = ipaddress.ip_address(host.decode() if isinstance(host, bytes) else host)
            if address.is_loopback:
                return
        except ValueError:
            pass
        record("denied")
        raise PermissionError("Offline verification permits loopback only")

    record("guard_started")
    sys.addaudithook(audit)


if os.environ.get("PG_NETWORK_LOG"):
    install(os.environ["PG_NETWORK_LOG"])
