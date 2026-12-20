"""A persistent archipelago. Every accepted command changes one shared edition."""

from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import time
from . import rooms

RULES = ("open", "relay")
MAX_ROOMS = 45
ORDER = (
    "garden",
    "post",
    "foley",
    "shadow",
    "charge",
    "poetry",
)
BASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS atlas(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trail(seq INTEGER PRIMARY KEY, at REAL, actor TEXT, token TEXT, command TEXT, place TEXT, note TEXT, UNIQUE(actor,token));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def island(k, title, x, z, founder="", rule="open", seed=191):
    s = rooms.fresh(k, seed)
    return dict(
        kind=k,
        title=title,
        x=x,
        z=z,
        founder=founder,
        rule=rule,
        last="",
        rev=0,
        work=0,
        state=s,
        exhibit=rooms.exhibit(k, s),
    )


def fresh():
    nodes = {"hub": island("hub", rooms.PLACES["hub"][0], 0, 0)}
    links = []
    for i, k in enumerate(ORDER):
        theta = i * math.tau / len(ORDER)
        nodes[k] = island(
            k,
            rooms.PLACES[k][0],
            round(31 * math.sin(theta), 2),
            round(-31 * math.cos(theta), 2),
            rule="relay"
            if k in ("poetry", "foley", "post")
            else "open",
            seed=191 + i * 911,
        )
        links.extend([["hub", k], [k, ORDER[(i + 1) % len(ORDER)]]])
    return dict(nodes=nodes, links=links, people={})


def neighbors(world, place):
    return sorted(b if a == place else a for a, b in world["links"] if place in (a, b))


def plot(world, parent):
    here = world["nodes"][parent]
    for ring in range(1, 12):
        for angle in range(12):
            t = (angle + len(world["nodes"]) * 0.618) * math.tau / 12
            x = round(here["x"] + ring * 19 * math.cos(t), 2)
            z = round(here["z"] + ring * 19 * math.sin(t), 2)
            if all(
                math.hypot(x - n["x"], z - n["z"]) >= 15
                for n in world["nodes"].values()
            ):
                return x, z
    raise ValueError("No available plot nearby.")


def short(value, limit):
    if (
        not isinstance(value, str)
        or not 0 < len(value.strip()) <= limit
        or not value.isprintable()
    ):
        raise ValueError("Use a short single line of text.")
    return value.strip()


def change(world, actor, cmd):
    typ = cmd["op"]
    people = world["people"]
    nodes = world["nodes"]
    person = people.get(actor)
    here = person["place"] if person else None
    if typ == "enter":
        if here:
            raise ValueError("Already present.")
        if not person:
            person = people[actor] = dict(place=None, turn=0, visited=[], works=0)
        person["place"] = "hub"
        note = "arrived at Lantern Quay"
    else:
        if not here:
            raise ValueError("Enter the Commons first.")
        if cmd.get("from") != here or cmd.get("turn") != person["turn"]:
            raise ValueError("Your position changed. Look again.")
        n = nodes[here]
        if typ in ("work", "rule") and cmd.get("rev") != n["rev"]:
            raise ValueError("Someone changed this room. Look again.")
        if typ == "go":
            dest = cmd.get("to")
            if dest not in neighbors(world, here):
                raise ValueError("There is no direct path between those islands.")
            person["place"] = dest
            note = "walked to " + nodes[dest]["title"]
        elif typ == "work":
            if n["rule"] == "relay" and actor == n["last"]:
                raise ValueError("Pass this turn to another visitor.")
            act = short(cmd.get("choice"), 90)
            words = cmd.get("text", "")
            if not isinstance(words, str) or len(words) > 240:
                raise ValueError("Keep the text under 240 characters.")
            s = rooms.apply(n["kind"], n["state"], act, words, actor)
            n.update(
                state=s,
                exhibit=rooms.exhibit(n["kind"], s),
                last=actor,
                rev=n["rev"] + 1,
                work=n["work"] + 1,
            )
            person["works"] += 1
            note = ("wrote “" + words.strip() + "”") if n["kind"] == "poetry" else act
        elif typ == "found":
            if len(nodes) >= MAX_ROOMS:
                raise ValueError("All island plots have been taken.")
            kind = cmd.get("kind")
            rule = cmd.get("rule")
            if kind not in rooms.KINDS or rule not in RULES:
                raise ValueError("Choose an existing craft and a valid turn rule.")
            title = short(cmd.get("title"), 45)
            if any(n["title"].casefold() == title.casefold() for n in nodes.values()):
                raise ValueError("This room name is already taken.")
            key = "isle-" + str(len(nodes) + 1)
            x, z = plot(world, here)
            nodes[key] = island(
                kind, title, x, z, actor, rule, 31001 + len(nodes) * 971
            )
            world["links"].append([here, key])
            note = "founded " + title + " · " + kind + " · " + rule
        elif typ == "rule":
            rule = cmd.get("rule")
            if actor != n["founder"] or rule not in RULES or rule == n["rule"]:
                raise ValueError("Only the founder can change between open and relay.")
            n.update(rule=rule, rev=n["rev"] + 1)
            note = "changed the turn rule to " + rule
        elif typ == "link":
            dest = cmd.get("to")
            if (
                dest not in person["visited"]
                or dest == here
                or dest in neighbors(world, here)
            ):
                raise ValueError(
                    "A new path must lead to a previously visited, unconnected place."
                )
            world["links"].append([here, dest])
            note = "built a path to " + nodes[dest]["title"]
        elif typ == "leave":
            person["place"] = None
            note = "left the Commons"
        else:
            raise ValueError("Unknown action.")
    person["turn"] += 1
    dest = person["place"]
    if dest and dest not in person["visited"]:
        person["visited"].append(dest)
    return (dest if typ in ("enter", "go") else here), note


class Atlas:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript(BASE_SCHEMA)
            if not db.execute("SELECT 1 FROM atlas").fetchone():
                db.execute(
                    "INSERT OR IGNORE INTO atlas VALUES(1,?)", (json.dumps(fresh()),)
                )

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=25)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def apply(self, actor, token, cmd, at=None):
        short(actor, 64)
        short(token, 100)
        if not isinstance(cmd, dict) or not isinstance(cmd.get("op"), str):
            raise ValueError("Invalid action.")
        action = json.dumps(cmd, sort_keys=True, ensure_ascii=False)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute(
                "SELECT * FROM trail WHERE actor=? AND token=?", (actor, token)
            ).fetchone()
            if prior:
                if prior["command"] != action:
                    raise ValueError(
                        "Already used this request for a different action."
                    )
                return dict(
                    seq=prior["seq"],
                    place=prior["place"],
                    note=prior["note"],
                    duplicate=True,
                )
            world = json.loads(db.execute("SELECT body FROM atlas").fetchone()[0])
            place, note = change(world, actor, cmd)
            seq = db.execute(
                "INSERT INTO trail(at,actor,token,command,place,note) VALUES(?,?,?,?,?,?)",
                (time.time() if at is None else at, actor, token, action, place, note),
            ).lastrowid
            db.execute("UPDATE atlas SET body=? WHERE id=1", (json.dumps(world),))
            return dict(seq=seq, place=place, note=note, duplicate=False)

    def view(self, actor):
        with self.db() as db:
            db.execute("BEGIN")
            world = json.loads(db.execute("SELECT body FROM atlas").fetchone()[0])
            recent = [
                dict(r)
                for r in db.execute(
                    "SELECT seq,at,actor,place,note FROM trail ORDER BY seq DESC LIMIT 22"
                )
            ]
            settings = {
                r["key"]: json.loads(r["value"])
                for r in db.execute("SELECT * FROM settings")
            }
        person = world["people"].get(
            actor, dict(place=None, turn=0, visited=[], works=0)
        )
        place = person["place"]
        nodes = world["nodes"]
        current = {}
        work = []
        if place:
            n = nodes[place]
            if n["rule"] == "open" or n["last"] != actor:
                work = rooms.options(n["kind"], n["state"])
            current = dict(
                rev=n["rev"],
                work=work,
                paths=neighbors(world, place),
                links=[
                    p
                    for p in person["visited"]
                    if p != place and p not in neighbors(world, place)
                ],
                can_found=len(nodes) < MAX_ROOMS,
                can_rule=n["founder"] == actor,
            )
        return dict(
            you=actor,
            person=person,
            current=current,
            nodes={
                i: {
                    **{k: v for k, v in n.items() if k != "state"},
                    "about": rooms.PLACES[n["kind"]][1],
                }
                for i, n in nodes.items()
            },
            links=world["links"],
            people=world["people"],
            recent=recent,
            run=settings.get("run"),
            report=settings.get("report"),
            seq=recent[0]["seq"] if recent else 0,
        )

    def audit(self):
        with self.db() as db:
            db.execute("BEGIN")
            actual = json.loads(db.execute("SELECT body FROM atlas").fetchone()[0])
            events = db.execute("SELECT * FROM trail ORDER BY seq").fetchall()
        reconstructed = fresh()
        for i, e in enumerate(events, 1):
            result = change(reconstructed, e["actor"], json.loads(e["command"]))
            if e["seq"] != i or result != (e["place"], e["note"]):
                raise ValueError("Trail mismatch at " + str(i))
        if digest(actual) != digest(json.loads(json.dumps(reconstructed))):
            raise ValueError("Replay differs from saved world.")
        return dict(
            events=len(events),
            places=len(actual["nodes"]),
            paths=len(actual["links"]),
            sha256=digest(actual),
        )
