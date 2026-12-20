"""Office records, citation lookup, and deliberate exchange between rooms."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from . import council


def proof(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def source_rows(path):
    with closing(
        sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        return db.execute(
            "SELECT seq,id,at,actor,body,digest FROM events ORDER BY seq"
        ).fetchall()


def event_record(seq, at, actor, cmd, digest):
    # Only material spoken or acted on in the cabin enters the citation index.
    return {
        "seq": seq,
        "at": at,
        "actor": actor,
        "op": cmd["op"],
        "digest": digest,
        **{
            k: cmd[k]
            for k in (
                "world",
                "to",
                "speaker",
                "reference",
                "template",
                "status",
                "refs",
                "lesson",
                "text",
                "choice",
                "reply_to",
                "carry",
                "signal",
                "call",
                "question",
                "priority",
                "ring",
                "title",
            )
            if k in cmd
        },
    }


def shelve(s, p, clean):
    name = clean(p.get("edition"), 40)
    if (
        not re.fullmatch(r"[a-z][a-z0-9-]*", name)
        or name == "desk"
        or name in s["editions"]
    ):
        raise ValueError("Choose a new lowercase edition name.")
    label = clean(p.get("title"), 80)
    rows = p.get("rows")
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("Supply a completed ledger.")
    prev, events = "0" * 64, []
    for i, (seq, key, at, actor, body, digest) in enumerate(rows, 1):
        if seq != i or proof([prev, seq, key, at, actor, body]) != digest:
            raise ValueError(f"Invalid edition receipt at {i}.")
        events.append(event_record(seq, at, actor, json.loads(body), digest))
        prev = digest
    if prev != p.get("head") or any(e["head"] == prev for e in s["editions"].values()):
        raise ValueError("Edition checkpoint is incorrect or already on file.")
    s["editions"][name] = {"title": label, "head": prev, "events": events}
    return f"Shelved {label} with {len(events)} verified entries."


def resolve(s, ref):
    if not isinstance(ref, str) or not re.fullmatch(
        r"[a-z][a-z0-9-]*#[1-9][0-9]{0,14}", ref
    ):
        raise ValueError("Cite an edition and entry, for example desk#20.")
    name, number = ref.split("#")
    events = (
        s["log"] if name == "desk" else s["editions"].get(name, {}).get("events", [])
    )
    if int(number) > len(events):
        raise ValueError(f"Unknown evidence {ref}.")
    return events[int(number) - 1]


def find(s, world=None, query=""):
    arrivals = {d["lesson"] for d in s["deliveries"] if d["to"] == world}
    return [
        n
        for n in s["lessons"]
        if (not world or n["world"] == world or n["id"] in arrivals)
        and query.casefold()
        in " ".join(
            [n["title"], n["text"], n["actor"], n["status"], *n["refs"]]
        ).casefold()
    ]


def arrivals(s, world):
    """Residents see only lesson cards explicitly dispatched to a room."""
    supplied = {d["lesson"] for d in s["deliveries"] if d["to"] == world}
    return [n for n in s["lessons"] if n["id"] in supplied]


def report(s, actor, p, seq, clean):
    if p.get("world") not in s["worlds"]:
        raise ValueError("Choose the reporting world.")
    s["reports"].append(
        {
            "id": seq,
            "world": p["world"],
            "actor": actor,
            "text": clean(p.get("text"), 1600),
        }
    )
    return f"Filed a room report from {s['worlds'][p['world']]['title']}."


def record(s, actor, p, seq, clean):
    refs = p.get("refs")
    if not isinstance(refs, list) or not 1 <= len(refs) <= 16:
        raise ValueError("Choose one to sixteen evidence entries.")
    for ref in refs:
        resolve(s, ref)
    status = p.get("status")
    if status not in ("observation", "proposal", "question"):
        raise ValueError("Choose observation, proposal or question.")
    lesson = {
        "id": seq,
        "world": p["world"],
        "actor": actor,
        "title": clean(p.get("title"), 100),
        "status": status,
        "text": clean(p.get("text"), 1600),
        "refs": list(dict.fromkeys(refs)),
    }
    s["lessons"].append(lesson)
    return f"Filed {status} {seq}: {lesson['title']}."


def transfer(s, actor, p, seq, clean):
    src, dst = p["world"], p.get("to")
    if dst not in s["worlds"] or src == dst:
        raise ValueError("Choose a different destination world.")
    route = next((r for r in s["routes"] if (r["world"], r["to"]) == (src, dst)), None)
    if p["op"] == "connect":
        if route:
            raise ValueError("This directed route already exists.")
        s["routes"].append(
            {
                "id": seq,
                "world": src,
                "to": dst,
                "purpose": clean(p.get("text"), 300),
                "actor": actor,
            }
        )
        return f"Connected {s['worlds'][src]['title']} → {s['worlds'][dst]['title']}."
    if not route:
        raise ValueError("Connect the source to this destination first.")
    number = p.get("lesson")
    if type(number) is not int or not any(n["id"] == number for n in find(s, src)):
        raise ValueError("Choose a lesson held by the sending world.")
    if any(n["id"] == number for n in find(s, dst)):
        raise ValueError("This destination already holds that lesson.")
    s["deliveries"].append(
        {
            "id": seq,
            "world": src,
            "to": dst,
            "route": route["id"],
            "lesson": number,
            "actor": actor,
        }
    )
    return f"Delivered lesson {number} to {s['worlds'][dst]['title']}."


def briefing(s):
    cited = {r for n in s["lessons"] for r in n["refs"]}
    return {
        "holder": s["holder"],
        **({"council": council.public(s["council"])} if s.get("council") else {}),
        "head": s["head"],
        "revision": s["rev"],
        "handoff": s["handoff"],
        "written_signals": [
            m
            for m in s["radio"]
            if m["status"] == "awaiting ADMIN" and not m.get("ring")
        ],
        "intercom": [
            m for m in s["radio"] if m["status"] == "awaiting ADMIN" and m.get("ring")
        ],
        "unreviewed_reports": [
            r for r in s["reports"] if f"desk#{r['id']}" not in cited
        ],
        "lessons": [
            {k: n[k] for k in ("id", "world", "title", "status", "refs")}
            for n in s["lessons"]
        ],
        "editions": {
            k: {"title": e["title"], "head": e["head"], "entries": len(e["events"])}
            for k, e in s["editions"].items()
        },
        "routes": s["routes"],
        "deliveries": s["deliveries"],
    }
