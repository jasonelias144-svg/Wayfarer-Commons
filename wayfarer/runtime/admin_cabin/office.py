"""Private practice office. The ledger is the source of its state."""

import copy
import hashlib
import json
import sqlite3
import threading
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from commons import rooms

from . import archive, council, noticeboard, templates

KINDS = (
    "poetry",
    "garden",
    "shadow",
    "post",
    "foley",
    "charge",
)
LOCK = threading.RLock()  # The underlying referees have process-local caches.
SYSTEM = "@cabin"
RESIDENT = "Hermes"
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  seq INTEGER PRIMARY KEY, id TEXT UNIQUE, at TEXT, actor TEXT, body TEXT, digest TEXT
);
CREATE TABLE IF NOT EXISTS access (digest TEXT PRIMARY KEY, actor TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS resident_access (digest TEXT PRIMARY KEY, actor TEXT UNIQUE);
"""


def clean(value, limit=1000):
    if not isinstance(value, str) or not (0 < len(value.strip()) <= limit):
        raise ValueError(f"Enter 1 to {limit} characters.")
    return value.strip()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def initial():
    worlds = {}
    for i, k in enumerate(KINDS):
        worlds[k] = {
            "title": rooms.PLACES[k][0],
            "kind": k,
            "state": rooms.fresh(k, 191 + i * 911),
            "parent": None,
            "rule": "relay"
            if k in ("poetry", "post", "foley")
            else "open",
            "steps": 0,
            "last": "",
            "paused": False,
        }
    return {
        "holder": None,
        "routes": [],
        "deliveries": [],
        "reports": [],
        "lessons": [],
        "editions": {},
        "handoff": None,
        "worlds": worlds,
        "radio": [],
        "mail": [],
        "presence": {},
        "conversation": [],
        "noticeboards": {},
        "log": [],
        "rev": 0,
    }


def play(w, actor, choice, words):
    if not templates.playable(w) or w["paused"]:
        raise ValueError("Select an active trial to take a turn.")
    if w["rule"] == "relay" and w["last"] == actor:
        raise ValueError("Relay rule: another participant has the next turn.")
    w["state"] = templates.apply(w["kind"], w["state"], choice, words, actor)
    w.update(last=actor, steps=w["steps"] + 1)


def open_signals(s):
    return [m for m in s["radio"] if m["status"] == "awaiting ADMIN"]


def shift_counts(s):
    opening = next(e["seq"] for e in reversed(s["log"]) if e["op"] == "take")
    return dict(
        Counter(
            e["op"]
            for e in s["log"]
            if e["seq"] > opening and e["actor"] == s["holder"]
        )
    )


def apply(s, actor, p, seq):
    op = p.get("op")
    worlds = s["worlds"]
    wid = p.get("world", "")
    w = worlds.get(wid)
    if op == "visit":
        if w is None or not templates.playable(w):
            raise ValueError("Choose a playable world to visit.")
        if s["presence"].get(actor) == wid:
            raise ValueError("You are already in that world.")
        note = noticeboard.carry(s, actor, wid, p["carry"], seq) if "carry" in p else ""
        s["presence"][actor] = wid
        return note or f"Entered {w['title']}."
    if op == "pin":
        return noticeboard.pin(s, actor, p, seq, clean)
    if op == "observe":
        if w is None or s["presence"].get(actor) != wid:
            raise ValueError("Enter the room before observing.")
        return f"Observed {w['title']} without advancing its turn."
    if op == "say":
        if w is None or s["presence"].get(actor) != wid:
            raise ValueError("Enter this world before speaking at the table.")
        words = clean(p.get("text"), 1000)
        s["conversation"].append(
            {"id": seq, "world": wid, "speaker": actor, "text": words}
        )
        return f"{w['title']} · {words}"
    if op == "report":
        return archive.report(s, actor, p, seq, clean)
    if op == "signal":
        if "ring" in p and type(p["ring"]) is not bool:
            raise ValueError("Ring must be true or false.")
        if w is None:
            raise ValueError("Choose the originating world.")
        s["radio"].append(
            {
                "id": seq,
                "world": wid,
                "status": "awaiting ADMIN",
                **({"ring": True} if p.get("ring") else {}),
                "speaker": actor,
                "recipient": "ADMIN",
                "text": clean(p.get("text"), 1600),
            }
        )
        return f"Sent a resident signal from {w['title']}."
    if op == "respond":
        msg = next(
            (
                m
                for m in s["radio"]
                if m["id"] == p.get("call")
                and m["status"] == "awaiting resident"
                and m["recipient"] == actor
            ),
            None,
        )
        if msg is None:
            raise ValueError("No open call addressed to you has that number.")
        msg.update(answer=clean(p.get("text"), 1600), responder=actor, status="replied")
        return f"Answered {msg['speaker']} on transmission {msg['id']}."
    if op == "participate":
        if w is None:
            raise ValueError("Select a trial.")
        choice = clean(p.get("choice"), 120)
        play(w, actor, choice, p.get("text", ""))
        return f"{w['title']} · {choice}" + (
            f" · {p['text']}" if w["kind"] == "poetry" else ""
        )
    if op == "take":
        if s["holder"]:
            raise ValueError("The seat is occupied.")
        s["holder"] = actor
        return "Took the ADMIN seat."
    if op == "incoming" and actor == SYSTEM:
        speaker, message = clean(p.get("speaker"), 60), clean(p.get("text"), 5000)
        ref = clean(p.get("reference"), 120)
        s["radio"].append(
            {
                "id": seq,
                "speaker": speaker,
                "text": message,
                "status": "archived",
                "reference": ref,
                "world": wid,
            }
        )
        return f"Received an earlier council statement from {speaker}."
    if op in ("reply", "resident_reply") and actor == RESIDENT:
        q = next(
            (
                q
                for q in s["radio"]
                if q["id"] == p.get("question") and q["status"] == "queued"
            ),
            None,
        )
        if q is None:
            raise ValueError("There is no pending question with this number.")
        answer = clean(p.get("text"), 8000)
        q.update(
            status="answered",
            answer=answer,
            session=clean(p.get("session"), 120),
            responder=actor,
        )
        target = worlds[q["world"]]
        if "confirm_for" in q:
            original = next(
                item for item in s["radio"] if item["id"] == q["confirm_for"]
            )
            if answer != "ENTER":
                outcome = "Resident did not confirm entry."
            elif original["context"]["steps"] != target["steps"]:
                outcome = "The page changed after dispatch. A new invitation is needed."
            else:
                try:
                    play(target, actor, "Write a line", original["proposal"])
                    outcome = "Resident confirmed. Line entered in the trial."
                except ValueError as exc:
                    outcome = str(exc)
            original["contribution"] = q["contribution"] = outcome
        elif (
            q["invite"] and answer.startswith("LINE ") and len(answer.splitlines()) == 1
        ):
            line = answer[5:]
            if (
                op == "reply"
            ):  # Preserve the first shift under its original receipt semantics.
                try:
                    play(target, actor, "Write a line", line)
                    q["contribution"] = "Line entered in the trial."
                except ValueError as exc:
                    q["contribution"] = str(exc)
            else:
                q.update(
                    proposal=line,
                    contribution="Awaiting the resident’s explicit confirmation.",
                )
                s["radio"].append(
                    {
                        "id": seq,
                        "speaker": "Cabin",
                        "recipient": RESIDENT,
                        "world": q["world"],
                        "invite": False,
                        "status": "queued",
                        "context": dispatch_context(s, q["world"]),
                        "confirm_for": q["id"],
                        "text": f"Your proposed line is “{line}”. Reply with the single word ENTER to put that exact line on the page. You can also pass or say anything else to leave it out.",
                    }
                )
        return f"Replied to transmission {q['id']}."
    if not s["holder"] or actor != s["holder"]:
        raise ValueError("Take the vacant seat before using its controls.")
    if op == "shelve":
        return archive.shelve(s, p, clean)
    if op == "create":
        key = p.get("template")
        if key not in templates.CATALOG:
            raise ValueError("Choose a version from the template catalog.")
        spec = templates.CATALOG[key]
        title = clean(p.get("title"), 54)
        rule = p.get("rule", spec["rule"])
        if rule not in ("open", "relay") or any(
            n["title"].casefold() == title.casefold() for n in worlds.values()
        ):
            raise ValueError(
                "Choose a unique world name and an open or relay turn rule."
            )
        worlds[f"world-{seq}"] = {
            "title": title,
            "kind": spec["kind"],
            "template": key,
            "state": templates.fresh(spec["kind"], seq),
            "parent": None,
            "rule": rule,
            "steps": 0,
            "paused": False,
            "last": "",
        }
        return f"Founded {title} from {key} under the {rule} turn rule."
    if op == "answer":
        msg = next(
            (
                m
                for m in s["radio"]
                if m["id"] == p.get("signal") and m["status"] == "awaiting ADMIN"
            ),
            None,
        )
        if msg is None:
            raise ValueError("Choose an unanswered resident signal.")
        msg.update(answer=clean(p.get("text"), 1600), responder=actor, status="replied")
        return f"Answered {msg['speaker']} on transmission {msg['id']}."
    if op == "leave":
        note = clean(p.get("text"), 900)
        # Historical free-form notes continue to replay verbatim.
        s["handoff"] = None
        if "priority" in p:
            pending = open_signals(s)
            target = p["priority"]
            chosen = next(
                (m for m in pending if type(target) is int and m["id"] == target), None
            )
            if (pending and chosen is None) or (not pending and target is not None):
                raise ValueError(
                    "Choose an unanswered resident signal, or null when the inbox is empty."
                )
            s["handoff"] = {
                "seq": seq,
                "pilot": actor,
                "operations": shift_counts(s),
                "open_ids": [m["id"] for m in pending],
                "priority": {k: chosen[k] for k in ("id", "world", "speaker", "text")}
                if chosen
                else None,
                "reason": note,
            }
        s["holder"] = None
        return "Left the seat. " + note
    if w is None:
        raise ValueError("Choose a world from the chart.")
    if op == "record":
        return archive.record(s, actor, p, seq, clean)
    if op in ("connect", "share"):
        return archive.transfer(s, actor, p, seq, clean)
    if op == "fork":
        title, rule = clean(p.get("title"), 54), p.get("rule")
        if rule not in ("open", "relay"):
            raise ValueError("Choose open or relay.")
        if any(n["title"].casefold() == title.casefold() for n in worlds.values()):
            raise ValueError("That trial name is already in use.")
        new = copy.deepcopy(w)
        new.update(title=title, parent=wid, rule=rule, steps=0, paused=False, last="")
        worlds[f"trial-{seq}"] = new
        return f"Opened {title} from {w['title']} under the {rule} turn rule."
    if op == "turn":
        choice = clean(p.get("choice"), 120)
        play(w, actor, choice, p.get("text", ""))
        return f"{w['title']} · {choice}" + (
            f" · {p['text']}" if w["kind"] == "poetry" else ""
        )
    if op in ("pause", "resume"):
        if not templates.playable(w) or (op == "pause") == w["paused"]:
            raise ValueError("Choose a trial whose status can change.")
        w["paused"] = op == "pause"
        return f"{w['title']} · {'paused' if w['paused'] else 'resumed'}."
    if op == "relay":
        dest = p.get("to")
        if dest not in worlds or dest == wid:
            raise ValueError("Choose another destination.")
        s["mail"].append(
            {
                "id": seq,
                "speaker": actor,
                "source": wid,
                "to": dest,
                "text": clean(p.get("text")),
            }
        )
        return f"Sent a field note from {w['title']} to {worlds[dest]['title']}."
    if op == "call":
        recipient = clean(p.get("to"), 64)
        s["radio"].append(
            {
                "id": seq,
                "speaker": actor,
                "recipient": recipient,
                "world": wid,
                "text": clean(p.get("text"), 1600),
                "status": "awaiting resident",
            }
        )
        return f"Called {recipient} from {w['title']}."
    if op == "ask":
        invite = p.get("invite", False)
        if type(invite) is not bool or (
            invite
            and (w["kind"] != "poetry" or not templates.playable(w) or w["paused"])
        ):
            raise ValueError("A line invitation needs an active poetry trial.")
        s["radio"].append(
            {
                "id": seq,
                "speaker": actor,
                "recipient": RESIDENT,
                "world": wid,
                "text": clean(p.get("text"), 1600),
                "invite": invite,
                "status": "queued",
                "context": dispatch_context(s, wid),
            }
        )
        return f"Queued a transmission to Hermes about {w['title']}."
    raise ValueError("Unknown control.")


def dispatch_context(s, wid):
    context = summary(s["worlds"][wid])
    cards = archive.arrivals(s, wid)
    if cards:
        context.update(room_library=cards[-8:], room_library_size=len(cards))
    return context


def summary(w):
    exhibit = templates.exhibit(w["kind"], w["state"])
    public = {
        "exhibit": exhibit["caption"],
        "menu": templates.options(w["kind"], w["state"]),
        "lines": exhibit.get("lines", []),
        "poem": exhibit.get("last_poem", []),
        **({"score": exhibit["score"]} if "score" in exhibit else {}),
    }
    public.update({k: v for k, v in w.items() if k != "state"})
    return public


class Office:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.db()) as db:
            db.executescript(SCHEMA)

    def db(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        return db

    def reconstruct(self, db):
        s, prev = initial(), "0" * 64
        for r in db.execute("SELECT * FROM events ORDER BY seq"):
            seq = r["seq"]
            values = [prev, seq, r["id"], r["at"], r["actor"], r["body"]]
            if seq != s["rev"] + 1 or fingerprint(encode(values)) != r["digest"]:
                raise ValueError("Ledger verification failed.")
            p = json.loads(r["body"])
            note = council.apply(s, r["actor"], p, seq, r["at"], apply)
            s["log"].append(
                {
                    **archive.event_record(seq, r["at"], r["actor"], p, r["digest"]),
                    "note": note,
                }
            )
            s["rev"], prev = seq, r["digest"]
        return s, prev

    def read(self):
        with LOCK, closing(self.db()) as db:
            s, head = self.reconstruct(db)
            council.expire(s, datetime.now(timezone.utc).timestamp())
            s["worlds"] = {k: summary(w) for k, w in s["worlds"].items()}
            return {**s, "head": head, "catalog": templates.CATALOG}

    def command(self, actor, p, revision=None, key=None):
        key = clean(key or str(uuid4()), 120)
        if not isinstance(p, dict):
            raise TypeError("Expected a command object.")
        if p.get("op") == "reply":
            raise ValueError("This historical radio format is read-only.")
        body = encode(p)
        with LOCK, closing(self.db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT * FROM events WHERE id=?", (key,)).fetchone()
            if prior:
                if (prior["actor"], prior["body"]) != (actor, body):
                    raise ValueError("Request ID already used for a different command.")
                return {"seq": prior["seq"], "duplicate": True}
            s, prev = self.reconstruct(db)
            if revision is not None and (
                type(revision) is not int or revision != s["rev"]
            ):
                raise ValueError("The chart changed. Refresh and try again.")
            seq = s["rev"] + 1
            at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            note = council.apply(s, actor, p, seq, at, apply)
            h = fingerprint(encode([prev, seq, key, at, actor, body]))
            db.execute(
                "INSERT INTO events VALUES (?,?,?,?,?,?)",
                (seq, key, at, actor, body, h),
            )
            return {"seq": seq, "note": note, "head": h}
