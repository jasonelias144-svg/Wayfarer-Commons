"""Run a single desk as a foreground child. Restart only that child, on this edition."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

from . import host, ledger, recovery


def stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def watch(folder, backups, port, *, poll=15, retries=3, delay=10):
    """Bound repeated failures. Never manufacture observations or move the deadline."""
    initial = host.status(folder / ledger.DB)
    if initial["mode"] == "live" and initial["pulse_at"] is None and not initial["close_recorded"]:
        recovery.capacity(folder)
        recovery.capacity(backups)
    fails = 0
    while True:
        cmd = [sys.executable, "-B", "-m", "wayfarer.archipelago.host", "serve",
               str(folder), "--edition", initial["edition"], "--backups", str(backups), "--port", str(port)]
        child = subprocess.Popen(cmd)
        started = time.monotonic()
        try:
            while child.poll() is None:
                try:
                    child.wait(timeout=poll)
                except subprocess.TimeoutExpired:
                    record = host.status(folder / ledger.DB)
                    if record["edition"] != initial["edition"]:
                        raise RuntimeError("Edition changed. Stop for inspection.")
                    age = time.monotonic() - started
                    if age >= 120 and record["overdue"]:
                        break
            if child.returncode == 0:
                final = host.status(folder / ledger.DB)
                if initial["edition"] == final["edition"] and final["close_recorded"]:
                    return
        finally:
            stop(child)
        fails = 1 if time.monotonic() - started > 600 else fails + 1
        if fails > retries:
            raise RuntimeError("Repeated interruptions. Inspect the saved edition before resuming.")
        print("Interrupted. Reopening the existing edition.", flush=True)
        time.sleep(delay)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--backups", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    folder = recovery.private(args.folder)
    backups = recovery.private(args.backups)
    # Permit hot journal recovery before the initial read-only status.
    with recovery.lease(folder):
        host.recover_sqlite(folder / ledger.DB)
    try:
        watch(folder, backups, args.port)
    except KeyboardInterrupt:
        print("Stopped. The original cutoff still applies.", flush=True)


if __name__ == "__main__":
    main()
