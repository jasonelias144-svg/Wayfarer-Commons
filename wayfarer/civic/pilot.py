"""A private, replayable pilot for the next edition. No writes to earlier editions."""

from contextlib import closing
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets
import sqlite3
import sys
from threading import RLock

from . import cycles, names

# The archived cabin imports its siblings by package name, as in integration/smoke.py.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
try:
    from admin_cabin import office
finally:
    sys.path.pop(0)

HOME = "OW_001_01"
LOBBY = HOME + "_0000"
BELLS = HOME + "_0007"
ADMIN = "ADMIN"
FORMS = ("sphere", "egret", "sea turtle", "butterfly", "dolphin", "manta",
         "leopard", "human", "fox", "owl", "orchid", "comet")
DEFAULT = {"residents": {"Reed": HOME, "Moss": HOME}, "visitors": ["Finch"]}
ROOMS = ("hub", "poetry", "garden", "shadow", "post", "foley", "charge")
TITLES = ("Commons Lobby", "The Poetry Rooms", "Fractal Garden", "Shadow Foundry",
          "The Folded Post", "The Foley House", "Charge Walk")
BASE = {names.ROOT: "Ur-World", HOME: "Wayfarer Commons",
        **{f"{HOME}_{i:04}": title for i, title in enumerate(TITLES)}}


class Conflict(ValueError):
    """Refresh before a new attempt."""


def digest(value):
    return sha256(office.encode(value).encode()).hexdigest()


def directory(book):
    return [{"id": k, "title": title, "address": names.address(book, k)}
            for k, title in book["labels"].items() if k.count("_") == 3]


def website():
    """Frozen editorial input only. Never accept a ledger, live name or user text."""
    return {"schema": "wayfarer-directory/1", "status": "preview",
            "rooms": directory(names.fresh(BASE))}


def setup(roster):
    if (not isinstance(roster, dict) or roster.keys() != {"residents", "visitors"}
            or type(roster["residents"]) is not dict or type(roster["visitors"]) is not list):
        raise ValueError("Supply resident aliases with home IDs, and a list of guest aliases.")
    members = roster["residents"]
    labels = BASE.copy()
    for home in members.values():
        if not isinstance(home, str) or not re.fullmatch(r"OW_001_(0[1-9]|1[0-2])", home):
            raise ValueError("Unknown home subworld.")
        labels.setdefault(home, "Subworld " + home[-2:])
    seen = {"admin", "visitor", "codex", "system"}
    for alias in [*members, *roster["visitors"]]:
        if (not isinstance(alias, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,31}", alias)
                or alias.casefold() in seen):
            raise ValueError("Use distinct short aliases. ADMIN and system names are reserved.")
        seen.add(alias.casefold())
    cabin = office.initial()
    # Promote only the six starting rooms into playable trials in this fresh copy.
    for kind in ROOMS[1:]:
        cabin["worlds"][kind]["template"] = kind + "@1"
    cabin["worlds"]["hub"] = dict(kind="hub", template="lobby@1", title=TITLES[0],
                                   rule="open", parent=None, state={}, last="", steps=0, paused=False)
    return {"book": names.fresh(labels), "work": cycles.fresh(), "cabin": cabin,
            "arrivals": {},
            "links": {f"{HOME}_{i:04}": kind for i, kind in enumerate(ROOMS)}}


def role_of(roster, alias):
    if alias == ADMIN:
        return "operator"
    if alias in roster["residents"]:
        return "resident"
    if alias in roster["visitors"]:
        return "visitor"
    raise ValueError("Unknown pilot seat.")


def fields(cmd, *keys):
    if cmd.keys() != {"op", *keys}:
        raise ValueError("Unexpected command fields.")


def _avatar(state, alias):
    """A private fallback, never an inferred choice or a public attendance record."""
    saved = state.get("avatars", {}).get(alias)
    return saved.copy() if saved else dict(current="sphere", main="sphere", visible=False)


def _change_form(state, alias, cmd):
    avatar = _avatar(state, alias)
    if cmd["op"] == "hide-form":
        fields(cmd)
        avatar["visible"] = False
    else:
        fields(cmd, "form")
        if type(cmd["form"]) is not str or cmd["form"] not in FORMS:
            raise ValueError("Choose an available form.")
        if cmd["op"] == "favorite":
            avatar["main"] = cmd["form"]
        else:
            avatar.update(current=cmd["form"], visible=alias != ADMIN)
    # Old receipts and anyone who skips forms need no avatar entry.
    state.setdefault("avatars", {})[alias] = avatar


def advance(state, roster, alias, cmd, seq):
    """The host authenticates alias. Role, location and electorate never come from commands."""
    role = role_of(roster, alias)
    if not isinstance(cmd, dict) or not isinstance(cmd.get("op"), str):
        raise ValueError("Expected an action.")
    op = cmd["op"]
    for key, limit in (("title", 72), ("evidence", 1000), ("reason", 500), ("text", 1000)):
        if key in cmd and (type(cmd[key]) is not str or len(cmd[key]) > limit):
            raise ValueError(f"Use at most {limit} characters for {key}.")
    cabin, book = state["cabin"], state["book"]
    members = roster["residents"]
    wid = cabin["presence"].get(alias)
    if op in ("shift", "favorite", "hide-form"):
        _change_form(state, alias, cmd)
    elif role == "operator":
        fields(cmd)
        if op == "take":
            office.apply(cabin, ADMIN, cmd, seq)
        elif op == "stand":
            office.apply(cabin, ADMIN, {"op": "leave", "text": "Pilot shift ended."}, seq)
        elif op == "found" and BELLS not in state["links"]:
            title = "Commons Carillon"
            office.apply(cabin, ADMIN, {"op": "create", "template": "carillon@1",
                                       "title": title}, seq)
            names.add_room(book, BELLS, title)
            state["links"][BELLS] = f"world-{seq}"
        else:
            raise ValueError("That control is unavailable.")
    elif op == "visit":
        fields(cmd, "room")
        rid = names.resolve(book, cmd["room"])
        office.apply(cabin, alias, {"op": "visit", "world": state["links"][rid]}, seq)
        state["arrivals"][alias] = cmd["room"]
    elif op == "exit":
        fields(cmd)
        cabin["presence"].pop(alias, None)
        state["arrivals"].pop(alias, None)
    elif not wid:
        raise ValueError("Enter a room first.")
    elif op == "say":
        fields(cmd, "text")
        office.apply(cabin, alias, {**cmd, "world": wid}, seq)
    elif op == "participate":
        fields(cmd, "choice", "text")
        if wid == "hub" or (wid != "poetry" and cmd["text"]):
            raise ValueError("Choose an activity in a room. Only poetry accepts a line.")
        office.apply(cabin, alias, {**cmd, "world": wid}, seq)
    elif op in ("propose", "vote"):
        names.change(book, alias, cmd, members, seq)
    elif op in ("cycle", "block", "brick", "review", "close"):
        cycles.change(state["work"], alias, cmd, members, seq)
    else:
        raise ValueError("Unknown or unauthorized control.")


def sign(book, room, arrival):
    """Lead with the name on the visitor's map, as the two test seats suggested."""
    current = book["labels"][room]
    old = [p["previous"] for p in reversed(book["proposals"])
           if p["target"] == room and p["status"] == "adopted" and p["previous"] != current]
    if not old:
        return ""
    if arrival != room and arrival != names.address(book, room):
        for title in old:
            if arrival.endswith("_" + title.replace(" ", "-")):
                return f"{title} on your map? Welcome to {current}. "
    return f"{current} · Marked {old[0]} on older maps. "


def observe(state, roster, alias, rev, *, summarize=office.summary, zones=None, private_caption=None):
    role = role_of(roster, alias)
    book, cabin = state["book"], state["cabin"]
    members = roster["residents"]
    wid = cabin["presence"].get(alias)
    room = next((rid for rid, w in state["links"].items() if w == wid), None)
    place = {"caption": private_caption or "", "lines": [], "chat": [], "menu": [], "forms": []}
    if wid and private_caption is None:
        place["forms"] = [
            dict(alias=other, form=avatar["current"])
            for other, avatar in state.get("avatars", {}).items()
            if other != alias and avatar["visible"] and cabin["presence"].get(other) == wid
            and (zones is None or zones[other] == zones[alias])]
        w = summarize(cabin["worlds"][wid])
        lines = w["poem"] + w["lines"] if wid == "poetry" else []
        place.update(caption=sign(book, room, state["arrivals"][alias]) + w["exhibit"],
                     lines=[f"{a} · {t}" for a, t in lines],
                     menu=[] if w["rule"] == "relay" and w["last"] == alias else w["menu"],
                     chat=[{"alias": m["speaker"], "text": m["text"]}
                           for m in cabin["conversation"] if m["world"] == wid][-30:])
    if role == "operator":
        place["caption"] = f"{len(cabin['presence'])} present · {len(cabin['worlds'])} rooms"
    scopes, targets, votes = [], [], []
    if wid and role == "resident":
        home = members[alias]
        for k, title in book["labels"].items():
            entry = {"id": k, "title": title}
            if k in (names.ROOT, home):
                scopes.append(entry)
                targets.append(entry)
            elif k.startswith(home + "_"):
                targets.append(entry)
        for p in book["proposals"]:
            if alias in p["electorate"]:
                votes.append(dict(id=p["id"], title=p["title"], target=p["target"],
                                  status=p["status"], total=len(p["electorate"]),
                                  yes=list(p["votes"].values()).count("yes"),
                                  can_vote=p["status"] == "open" and alias not in p["votes"]))
    return dict(alias=alias, role=role, rev=rev, room=room, place=place, rooms=directory(book),
                avatar=dict(_avatar(state, alias), choices=list(FORMS)),
                proposals=votes, targets=targets, scopes=scopes,
                cycles=cycles.view(state["work"], alias, members) if scopes else [],
                chair=role == "operator" and cabin["holder"] == alias)


class Pilot:
    """One writer per pilot. Recheck the complete linked history on every restart."""

    @classmethod
    def create(cls, path, roster):
        setup(roster)
        edition = secrets.token_hex(16)
        seed = digest(["wayfarer-civic/1", edition, roster])
        with Path(path).open("xb"):
            pass
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE pilot (seed TEXT NOT NULL, head TEXT NOT NULL)")
            db.execute("""CREATE TABLE receipts (
                seq INTEGER PRIMARY KEY, request TEXT UNIQUE, at TEXT, alias TEXT, body TEXT, head TEXT)""")
            db.execute("INSERT INTO pilot VALUES (?,?)", (seed, seed))
        return cls(path, roster, edition)

    def __init__(self, path, roster, edition):
        self.path, self.roster = Path(path).resolve(), deepcopy(roster)
        self.edition = edition
        self.lock = RLock()
        self.state = setup(self.roster)
        self.rev = 0
        self.seed = self.head = digest(["wayfarer-civic/1", edition, self.roster])
        with closing(self.connect("ro")) as db, db:
            db.execute("BEGIN")
            try:
                rows = db.execute("SELECT seed,head FROM pilot").fetchall()
                events = db.execute("SELECT seq,request,at,alias,body,head FROM receipts ORDER BY seq")
            except sqlite3.DatabaseError as error:
                raise ValueError("Expected an existing pilot database.") from error
            if len(rows) != 1 or rows[0][0] != self.seed:
                raise ValueError("Different edition or roster. Check the original pilot directory.")
            for seq, key, at, alias, body, head in events:
                if seq != self.rev + 1 or head != digest([self.head, seq, key, at, alias, body]):
                    raise ValueError("Pilot receipt verification failed.")
                advance(self.state, self.roster, alias, json.loads(body), seq)
                self.rev, self.head = seq, head
            if self.head != rows[0][1]:
                raise ValueError("Pilot receipt chain is incomplete.")

    def connect(self, mode):
        return sqlite3.connect(self.path.as_uri() + "?mode=" + mode, uri=True)

    def view(self, alias):
        with self.lock:
            return observe(self.state, self.roster, alias, self.rev)

    def act(self, alias, rev, key, command):
        if (type(rev) is not int or not isinstance(key, str)
                or not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", key)):
            raise ValueError("Expected an integer revision and unique request key.")
        body = office.encode(command)
        if len(body.encode()) > 8192:
            raise ValueError("Action too long.")
        with self.lock, closing(self.connect("rw")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT seed,head FROM pilot").fetchall() != [(self.seed, self.head)]:
                raise Conflict("Another writer is active. Reopen this pilot.")
            old = db.execute("SELECT alias,body FROM receipts WHERE request=?", (key,)).fetchone()
            if old:
                if old != (alias, body):
                    raise Conflict("Request key already used.")
                return self.view(alias)
            if rev != self.rev and command not in ({"op": "exit"}, {"op": "hide-form"}):
                raise Conflict("The room changed. Refresh and choose again.")
            seq = self.rev + 1
            proposed = deepcopy(self.state)
            advance(proposed, self.roster, alias, command, seq)
            result = observe(proposed, self.roster, alias, seq)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            head = digest([self.head, seq, key, now, alias, body])
            db.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?)", (seq, key, now, alias, body, head))
            db.execute("UPDATE pilot SET head=?", (head,))
            db.commit()
            self.state, self.head, self.rev = proposed, head, seq
            return result
