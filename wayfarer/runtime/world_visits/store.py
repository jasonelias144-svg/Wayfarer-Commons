"""The room and its visits share one transactional SQLite ledger."""

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import time
from uuid import uuid4
from . import table, foley

WORLDS = {w.ROOM: w for w in (table, foley)}

LEASE = 15 * 60
SCHEMA = """
CREATE TABLE IF NOT EXISTS actors (name TEXT PRIMARY KEY, key_hash TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS world (room TEXT PRIMARY KEY, revision INTEGER NOT NULL, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS visits (id TEXT PRIMARY KEY, actor TEXT NOT NULL, room TEXT NOT NULL, role TEXT NOT NULL,
 request TEXT NOT NULL, entered REAL NOT NULL, seen REAL NOT NULL, ended REAL, reason TEXT, UNIQUE(actor,request));
CREATE UNIQUE INDEX IF NOT EXISTS one_seat ON visits(room,role) WHERE ended IS NULL AND role!='observer';
CREATE UNIQUE INDEX IF NOT EXISTS one_visit ON visits(actor,room) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, at REAL NOT NULL, room TEXT NOT NULL, actor TEXT NOT NULL,
 visit TEXT NOT NULL, kind TEXT NOT NULL, revision INTEGER, action TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_move ON events(room,revision) WHERE kind='act';
"""


class RoomError(ValueError):
    pass


def hash_key(key):
    return hashlib.sha256(key.encode()).hexdigest()


class Store:
    def __init__(self, path, clock=time.time):
        self.path = Path(path)
        self.clock = clock
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript(SCHEMA)
            db.executemany(
                "INSERT OR IGNORE INTO world VALUES(?,0,?)",
                [(w.ROOM, json.dumps(w.fresh())) for w in WORLDS.values()],
            )

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            # Each command sees a swept roster. If the command is refused, keep
            # due departures and roll back just the caller's attempted change.
            self._sweep(db)
            db.execute("SAVEPOINT visitor_command")
            try:
                yield db
            except ValueError:
                db.execute("ROLLBACK TO visitor_command")
                db.commit()
                raise
            else:
                db.commit()

    def register(self, name, key):
        with self.transaction() as db:
            key_hash = hash_key(key)
            previous = db.execute(
                "SELECT key_hash FROM actors WHERE name=?", (name,)
            ).fetchone()
            if previous:
                if previous["key_hash"] != key_hash:
                    raise RoomError("Participant already has another profile.")
                return
            db.execute("INSERT INTO actors VALUES(?,?)", (name, key_hash))

    def authenticate(self, key):
        with self.connection() as db:
            row = db.execute(
                "SELECT name FROM actors WHERE key_hash=?", (hash_key(key),)
            ).fetchone()
            if not row:
                raise RoomError("Unknown connector credential.")
            return row["name"]

    def _event(self, db, v, kind, revision=None, action=None):
        db.execute(
            "INSERT INTO events(at,room,actor,visit,kind,revision,action) VALUES(?,?,?,?,?,?,?)",
            (self.clock(), v["room"], v["actor"], v["id"], kind, revision, action),
        )

    def _close(self, db, v, reason):
        db.execute(
            "UPDATE visits SET ended=?,reason=? WHERE id=?",
            (self.clock(), reason, v["id"]),
        )
        self._event(db, v, reason)

    def _sweep(self, db):
        for v in db.execute(
            "SELECT * FROM visits WHERE ended IS NULL AND seen<=?",
            (self.clock() - LEASE,),
        ).fetchall():
            self._close(db, v, "expired")

    def _own(self, db, actor, visit):
        v = db.execute(
            "SELECT * FROM visits WHERE id=? AND actor=?", (visit, actor)
        ).fetchone()
        if not v:
            raise RoomError("No such visit for this participant.")
        return v

    def _active(self, db, actor, visit):
        v = self._own(db, actor, visit)
        if v["ended"] is not None:
            raise RoomError("This visit is closed. Enter explicitly for a new visit.")
        db.execute("UPDATE visits SET seen=? WHERE id=?", (self.clock(), visit))
        return v

    def _roster(self, db, room):
        return [
            dict(row)
            for row in db.execute(
                "SELECT actor,role FROM visits WHERE room=? AND ended IS NULL ORDER BY entered,id",
                (room,),
            )
        ]

    def _view(self, db, v):
        w = db.execute("SELECT * FROM world WHERE room=?", (v["room"],)).fetchone()
        recent = [
            dict(row)
            for row in db.execute(
                "SELECT id,actor,kind,action,revision FROM events WHERE room=? ORDER BY id DESC LIMIT 12",
                (v["room"],),
            )
        ]
        return dict(
            world=v["room"],
            visit=v["id"],
            participant=v["actor"],
            role=v["role"],
            revision=w["revision"],
            present=self._roster(db, v["room"]),
            recent=list(reversed(recent)),
            **WORLDS[v["room"]].public(json.loads(w["state"]), v["role"]),
        )

    def list_worlds(self):
        with self.transaction() as db:
            entries = [
                dict(
                    world=w.ROOM,
                    title=w.TITLE,
                    rules=w.RULES,
                    roles=w.ROLES,
                    present=self._roster(db, w.ROOM),
                )
                for w in WORLDS.values()
            ]
            # Preserve the original Folded Post doorway fields for existing clients.
            return dict(**entries[0], worlds=entries)

    def enter(self, actor, world, role, request):
        if world not in WORLDS or role not in WORLDS[world].ROLES:
            raise RoomError("Unknown world or role.")
        if not 1 <= len(request) <= 96:
            raise RoomError("Use a short, nonempty request ID.")
        with self.transaction() as db:
            old = db.execute(
                "SELECT * FROM visits WHERE actor=? AND request=?", (actor, request)
            ).fetchone()
            if old:
                if (world, role) != (old["room"], old["role"]):
                    raise RoomError(
                        "Entry request was already used for a different visit."
                    )
                if old["ended"] is not None:
                    return dict(visit=old["id"], status=old["reason"], joined=False)
                return self._view(db, self._active(db, actor, old["id"]))
            if db.execute(
                "SELECT 1 FROM visits WHERE actor=? AND ended IS NULL", (actor,)
            ).fetchone():
                raise RoomError(
                    "Already visiting. Use the current visit or leave first."
                )
            if (
                role != "observer"
                and db.execute(
                    "SELECT 1 FROM visits WHERE role=? AND room=? AND ended IS NULL",
                    (role, world),
                ).fetchone()
            ):
                raise RoomError("That seat is occupied.")
            vid = uuid4().hex
            db.execute(
                "INSERT INTO visits VALUES(?,?,?,?,?,?,?,NULL,NULL)",
                (vid, actor, world, role, request, self.clock(), self.clock()),
            )
            v = self._own(db, actor, vid)
            self._event(db, v, "entered")
            return self._view(db, v)

    def observe(self, actor, vid):
        with self.transaction() as db:
            return self._view(db, self._active(db, actor, vid))

    def act(self, actor, vid, revision, action):
        with self.transaction() as db:
            v = self._active(db, actor, vid)
            w = db.execute("SELECT * FROM world WHERE room=?", (v["room"],)).fetchone()
            if revision != w["revision"]:
                prior = db.execute(
                    "SELECT visit,action FROM events WHERE room=? AND kind='act' AND revision=?",
                    (v["room"], revision + 1),
                ).fetchone()
                if prior and (prior["visit"], prior["action"]) == (vid, action):
                    return dict(
                        duplicate=True,
                        applied_revision=revision + 1,
                        **self._view(db, v),
                    )
                raise RoomError("The world changed. Observe before choosing again.")
            state = json.loads(w["state"])
            adapter = WORLDS[v["room"]]
            if v["role"] != adapter.role_due(state):
                raise RoomError("It is another seat’s turn.")
            updated = adapter.advance(state, action)
            db.execute(
                "UPDATE world SET revision=?,state=? WHERE room=?",
                (revision + 1, json.dumps(updated), v["room"]),
            )
            self._event(db, v, "act", revision + 1, action)
            return dict(
                duplicate=False, applied_revision=revision + 1, **self._view(db, v)
            )

    def leave(self, actor, vid):
        with self.transaction() as db:
            v = self._own(db, actor, vid)
            if v["ended"] is None:
                self._close(db, v, "left")
            return dict(
                visit=vid,
                participant=actor,
                status=v["reason"] or "left",
                present=self._roster(db, v["room"]),
            )
