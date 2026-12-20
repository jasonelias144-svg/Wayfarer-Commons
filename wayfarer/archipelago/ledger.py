"""A single transactional journal. Reopen by verifying and reducing every receipt."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time

from ..civic import pilot
from . import voyage, ocean

DB = "voyage.sqlite"
encode = pilot.office.encode
SCHEMA = "wayfarer-archipelago/1"


def sources():
    root = Path(__file__).resolve().parents[1]
    paths = [p for sub in ("archipelago", "civic", "runtime")
             for p in (root / sub).rglob("*") if p.suffix in (".py", ".js", ".html", ".css")]
    return pilot.digest([(str(p.relative_to(root)), sha256(p.read_bytes()).hexdigest())
                         for p in sorted(paths)])


def connect(path, mode="ro"):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=10)


def make(path, roster, start, *, seed=17, mode="rehearsal", invitations_hash=None):
    if type(start) is not int or start < 0 or mode not in ("rehearsal", "live"):
        raise ValueError("Invalid start or mode.")
    voyage.fresh(roster, seed)
    plan = dict(schema=SCHEMA, mode=mode, edition=secrets.token_hex(16), start=start,
                seconds=voyage.SECONDS, step=ocean.SLOT_SECONDS, seed=seed, roster=roster,
                source=sources(), glion=ocean.GLION_COMMIT, invitations_hash=invitations_hash)
    path.touch(mode=0o600, exist_ok=False)
    with closing(connect(path, "rw")) as db, db:
        db.execute("CREATE TABLE plan (config TEXT, head TEXT)")
        db.execute("""CREATE TABLE receipts (
            seq INTEGER PRIMARY KEY, request TEXT UNIQUE, at INTEGER, actor TEXT,
            body TEXT, effect TEXT, head TEXT)""")
        db.execute("INSERT INTO plan VALUES (?,?)", (encode(plan), pilot.digest(plan)))
    return plan


def read_plan(db):
    rows = db.execute("SELECT config,head FROM plan").fetchall()
    if len(rows) != 1:
        raise ValueError("Expected one edition.")
    cfg, head = rows[0]
    plan = json.loads(cfg)
    if (plan["schema"] != SCHEMA or plan["source"] != sources()
            or plan["glion"] != ocean.GLION_COMMIT or plan["mode"] not in ("rehearsal", "live")
            or plan["seconds"] != voyage.SECONDS or plan["step"] != ocean.SLOT_SECONDS):
        raise ValueError("Restore the matching edition code and configuration.")
    return plan, head


class Journal:
    """One cached writer. Independent monitors may open read-only snapshots."""

    def __init__(self, path, *, rehearsal_clock=None):
        self.path, self.lock = path, threading.RLock()
        self.timer = rehearsal_clock if rehearsal_clock is not None else time.time
        self.rev = self.at = 0
        with closing(connect(path)) as db, db:
            db.execute("BEGIN")
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("Damaged SQLite journal.")
            self.plan, expected = read_plan(db)
            if self.plan["mode"] != "rehearsal" and rehearsal_clock is not None:
                raise ValueError("A live edition only uses wall time.")
            with pilot.office.LOCK:
                self.state = voyage.fresh(self.plan["roster"], self.plan["seed"])
            self.head = pilot.digest(self.plan)
            for row in db.execute("SELECT * FROM receipts ORDER BY seq"):
                seq, key, at, actor, body, effect, head = row
                if (seq != self.rev + 1 or at < self.at
                        or head != pilot.digest([self.head, *row[:-1]])):
                    raise ValueError("Receipt chain mismatch.")
                with pilot.office.LOCK:
                    event = voyage.advance(self.state, self.plan, actor, json.loads(body), seq, at)
                if encode(event) != effect:
                    raise ValueError("Replay disagrees with a recorded effect.")
                self.head, self.at, self.rev = head, at, seq
            if self.head != expected:
                raise ValueError("Truncated journal or wrong plan.")

    def view(self, alias):
        with self.lock, pilot.office.LOCK:
            return voyage.observe(self.state, self.plan, alias, self.rev, int(self.timer()))

    def pulse(self):
        with self.lock:
            now = int(self.timer())
            cmd = voyage.clock_command(self.state, self.plan["start"], now)
            if cmd is None:
                return False
            self._write(voyage.CLOCK, self.rev, "@slot-" + str(cmd.get("slot", "end")), cmd, now)
            return True

    def act(self, alias, rev, key, command):
        if (type(rev) is not int or type(key) is not str
                or not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", key)):
            raise ValueError("Expected an integer revision and unique request key.")
        pilot.role_of(self.plan["roster"], alias)
        with self.lock:
            self._write(alias, rev, key, command, int(self.timer()))
            return self.view(alias)

    def _write(self, alias, rev, key, cmd, at):
        body = encode(cmd)
        if len(body.encode()) > 8192:
            raise ValueError("Action too long.")
        with closing(connect(self.path, "rw")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT head FROM plan").fetchall() != [(self.head,)]:
                raise pilot.Conflict("Another writer advanced this edition. Reopen it.")
            previous = db.execute("SELECT actor,body FROM receipts WHERE request=?", (key,)).fetchone()
            if previous:
                if previous != (alias, body):
                    raise pilot.Conflict("Request key already used.")
                return
            if rev != self.rev and cmd not in ({"op": "exit"}, {"op": "withdraw"}, {"op": "hide-form"}):
                raise pilot.Conflict("The room changed. Refresh and decide again.")
            if at < self.at:
                raise ValueError("Host clock moved backwards.")
            seq = self.rev + 1
            # Clock events only assign top-level values. Other actions can mutate a cabin.
            new = self.state.copy() if alias == voyage.CLOCK else deepcopy(self.state)
            with pilot.office.LOCK:
                event = voyage.advance(new, self.plan, alias, cmd, seq, at)
            row = (seq, key, at, alias, body, encode(event))
            head = pilot.digest([self.head, *row])
            db.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?,?)", (*row, head))
            db.execute("UPDATE plan SET head=?", (head,))
            db.commit()
            self.state, self.head, self.at, self.rev = new, head, at, seq
