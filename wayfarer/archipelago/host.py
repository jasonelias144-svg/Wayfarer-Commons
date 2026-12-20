"""One foreground writer, independent of any language model. No remote listener."""

import argparse
from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
from threading import Thread
import time

from . import ledger, recovery, voyage
from ..civic import desk, pilot


def start_time(text):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None or value.microsecond or value.timestamp() <= time.time():
        raise argparse.ArgumentTypeError("Choose a future whole second with a UTC offset.")
    return int(value.timestamp())


def status(path):
    """Small read-only signal for an independent watch. Use report for full replay."""
    with closing(ledger.connect(path)) as db, db:
        db.execute("BEGIN")
        plan, head = ledger.read_plan(db)
        at = db.execute("SELECT max(at) FROM receipts WHERE actor=? AND request!='@slot-end'",
                        (voyage.CLOCK,)).fetchone()[0]
        closed = bool(db.execute("SELECT 1 FROM receipts WHERE request='@slot-end'").fetchone())
        last = db.execute("SELECT max(at) FROM receipts WHERE actor!=?", (voyage.CLOCK,)).fetchone()[0]
    now = int(time.time())
    start = plan["start"]
    overdue = not closed and now >= start and (
        now >= start + voyage.SECONDS + 60 or
        (now - at > 360 if at is not None else now - start > 60))
    return dict(edition=plan["edition"], mode=plan["mode"], head=head, start=start,
                end=start + voyage.SECONDS, pulse_at=at, last_nonclock_at=last,
                close_recorded=closed, overdue=overdue)


def recover_sqlite(path):
    """Allow SQLite to undo an incomplete transaction before read-only replay."""
    with closing(ledger.connect(path, "rw")) as db:
        db.execute("SELECT head FROM plan").fetchall()


def serve(folder, backups, port, expected=None):
    recovery.private(backups)
    with recovery.lease(folder):
        recover_sqlite(folder / ledger.DB)
        journal = ledger.Journal(folder / ledger.DB)
        if expected is not None and journal.plan["edition"] != expected:
            raise RuntimeError("This is a different edition. Check the working directory.")
        if journal.plan["mode"] == "live" and not journal.rev:
            recovery.capacity(folder)
            recovery.capacity(backups)
        with desk.LocalServer(("127.0.0.1", port), desk.Desk) as host:
            host.invites = recovery.invitations(folder, journal.plan)
            host.pilot = journal
            journal.pulse()
            print(f"{journal.plan['mode']} on http://127.0.0.1:{host.server_port}/", flush=True)
            server = Thread(target=host.serve_forever, daemon=True)
            server.start()
            try:
                last_hour = None
                while True:
                    if not server.is_alive():
                        raise RuntimeError("Local desk stopped.")
                    journal.pulse()
                    state = journal.state
                    hour = state["slot"] // 12
                    if state["closed"] or hour != last_hour:
                        recovery.snapshot(folder, backups)
                        last_hour = hour
                    if state["closed"]:
                        print("Verified closing snapshot.", flush=True)
                        return
                    # The next poll never invents pulses for missed time.
                    time.sleep(1)
            finally:
                host.shutdown()
                server.join()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Prepare a fixed edition. Does not run a worker.")
    init.add_argument("folder", type=Path)
    init.add_argument("--live", action="store_true")
    init.add_argument("--roster", type=Path)
    init.add_argument("--start", type=start_time)
    init.add_argument("--seed", type=int, default=17)
    run = commands.add_parser("serve")
    run.add_argument("folder", type=Path)
    run.add_argument("--backups", type=Path, required=True)
    run.add_argument("--edition")
    run.add_argument("--port", type=int, default=8765)
    preflight = commands.add_parser("preflight", help="Check live storage before creating a run.")
    preflight.add_argument("folder", type=Path, help="Existing private parent for new editions")
    preflight.add_argument("--backups", type=Path, required=True)
    check = commands.add_parser("status")
    check.add_argument("folder", type=Path)
    save = commands.add_parser("snapshot")
    save.add_argument("folder", type=Path)
    save.add_argument("--backups", type=Path, required=True)
    restore = commands.add_parser("restore")
    restore.add_argument("backup", type=Path)
    restore.add_argument("--invitations", required=True, type=Path)
    restore.add_argument("--head", required=True)
    restore.add_argument("folder", type=Path)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.command == "preflight":
        try:
            storage = [recovery.capacity(recovery.private(d)) for d in (folder, args.backups)]
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(dict(source=ledger.sources(), free_bytes=storage,
                              separate_devices=folder.stat().st_dev != args.backups.stat().st_dev)))
    elif args.command == "init":
        if args.live and (not args.roster or not args.start):
            parser.error("A live edition needs --roster and --start.")
        roster = json.loads(args.roster.read_text()) if args.roster else pilot.DEFAULT
        plan = recovery.initialize(folder, roster, args.start or int(time.time()),
                                   mode="live" if args.live else "rehearsal", seed=args.seed)
        print(plan["mode"], plan["edition"], "prepared. Keep invitations private.")
    elif args.command == "serve":
        serve(folder, args.backups, args.port, args.edition)
    elif args.command == "status":
        info = status(recovery.private(folder) / ledger.DB)
        print(json.dumps(info))
        if info["overdue"]:
            raise SystemExit(2)
    elif args.command == "snapshot":
        print(recovery.snapshot(folder, args.backups))
    else:
        print(recovery.restore(args.backup, args.invitations, folder, args.head))


if __name__ == "__main__":
    main()
