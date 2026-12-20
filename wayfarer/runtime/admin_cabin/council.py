"""Unanimous, revocable cover for the standing ADMIN."""

from collections import Counter
from datetime import datetime

OWNER = "Codex"
TERM = 3
RESIDENT_OPS = {
    "signal",
    "participate",
    "visit",
    "observe",
    "say",
    "report",
    "respond",
    "pin",
}
GUEST_OPS = {
    "answer",
    "record",
    "turn",
    "relay",
    "pause",
    "resume",
    "create",
    "share",
    "connect",
}
COUNCIL_OPS = {"nominate", "ballot", "guest_action", "yield_seat"}


def new_round(seq):
    return {
        "id": seq,
        "nominations": {},
        "votes": {},
        "winner": None,
        "actions": [],
        "result": "open",
    }


def expire(s, now):
    c = s.get("council")
    if c and now >= c["until"] and c["phase"] in ("voting", "serving"):
        c["phase"] = "expired"
        if c["rounds"][-1]["result"] == "open":
            c["rounds"][-1]["result"] = "incomplete"
        s["holder"] = None


def public(c):
    if not c:
        return None
    rounds = []
    for r in c["rounds"]:
        out = {k: r[k] for k in ("id", "winner", "actions", "result")}
        out.update(nominations=r["nominations"], received=len(r["votes"]))
        if r["result"] != "open":
            out["tally"] = dict(Counter(v or "WAIT" for v in r["votes"].values()))
        rounds.append(out)
    return {
        "phase": c["phase"],
        "owner": OWNER,
        "voters": list(c["voters"]),
        "term": TERM,
        "until": c["until"],
        "rounds": rounds,
    }


def apply(s, actor, p, seq, at, normal):
    now = datetime.fromisoformat(at).timestamp()
    expire(s, now)
    c = s.get("council")
    op = p.get("op")
    if op == "open_council":
        if actor != OWNER or s["holder"] != OWNER:
            raise ValueError("Only the seated standing ADMIN may open the election.")
        names = p.get("voters")
        until = p.get("until")
        if (
            not isinstance(names, list)
            or not names
            or any(
                not isinstance(n, str)
                or n == OWNER
                or n == "WAIT"
                or n not in s["presence"]
                for n in names
            )
            or len(names) != len(set(names))
            or set(names) != set(s["presence"]) - {OWNER}
            or type(until) is not int
            or until <= now
        ):
            raise ValueError(
                "Supply a fixed, checked-in electorate and a future cutoff."
            )
        s["council"] = {
            "phase": "voting",
            "voters": list(names),
            "until": until,
            "rounds": [new_round(seq)],
        }
        s["holder"] = None
        return f"Stepped away. All {len(names)} residents must agree on the same guest."
    if not c:
        if op in COUNCIL_OPS:
            raise ValueError("There is no resident election.")
        return normal(s, actor, p, seq)
    r = c["rounds"][-1]
    if op == "take":
        if actor != OWNER:
            raise ValueError(
                "The console waits for the standing ADMIN or a unanimous election."
            )
        if c["phase"] in ("voting", "serving"):
            if r["result"] == "open":
                r["result"] = "recalled"
            s["holder"] = None
        note = normal(s, actor, p, seq)
        c["phase"] = "returned"
        return note
    if op in COUNCIL_OPS:
        if (
            actor not in c["voters"]
            or type(p.get("round")) is not int
            or p["round"] != r["id"]
        ):
            raise ValueError("Use your own credential and the current election round.")
        if op in ("nominate", "ballot"):
            if c["phase"] != "voting" or s["holder"] is not None:
                raise ValueError("Voting is closed.")
            if "candidate" not in p or (
                p["candidate"] is not None and p["candidate"] not in c["voters"]
            ):
                raise ValueError(
                    "Choose one eligible resident or explicitly choose to wait."
                )
            pick = p["candidate"]
            if op == "nominate":
                if actor in r["nominations"] or r["votes"]:
                    raise ValueError(
                        "Nominations have ended for this resident or round."
                    )
                words = p.get("text")
                if not isinstance(words, str) or not 0 < len(words.strip()) <= 240:
                    raise ValueError("Give a brief public statement.")
                r["nominations"][actor] = {"candidate": pick, "text": words.strip()}
                return "Nominated " + (pick or "a vacant console") + "."
            if actor in r["votes"]:
                raise ValueError("This resident already voted.")
            r["votes"][actor] = pick
            if len(r["votes"]) == len(c["voters"]):
                if pick is not None and all(v == pick for v in r["votes"].values()):
                    r["winner"] = s["holder"] = pick
                    r["result"] = "unanimous"
                    c["phase"] = "serving"
                    return f"Unanimous consent. {pick} has up to {TERM} ADMIN turns."
                r["result"] = "no agreement"
                c["phase"] = "waiting"
                return "All ballots received. The console waits for Codex."
            return "Cast a private ballot."
        if c["phase"] != "serving" or s["holder"] != actor or r["winner"] != actor:
            raise ValueError(
                "Only this round’s unanimously elected guest can use the console."
            )
        if op == "guest_action":
            cmd = p.get("action")
            if not isinstance(cmd, dict) or cmd.get("op") not in GUEST_OPS:
                raise ValueError("Choose an available guest control.")
            note = normal(s, actor, cmd, seq)
            r["actions"].append({"seq": seq, "op": cmd["op"], "note": note})
            if len(r["actions"]) < TERM:
                return note
        else:
            note = "Yielded the ADMIN console."
        s["holder"] = None
        c["rounds"].append(new_round(seq))
        c["phase"] = "voting"
        return note + " A new unanimous vote is required."
    if c["phase"] == "serving" and actor == r["winner"] and op not in RESIDENT_OPS:
        raise ValueError("Use an elected guest action for a console turn.")
    return normal(s, actor, p, seq)


def audit(folder, state, rows, config):
    """Check each accepted council receipt against the resident's saved selection."""
    import json

    c = state.get("council")
    if c is None:
        return None
    models = {e["name"]: e["model"] for e in config["engines"]}
    roster = {a["name"]: models[a["engine"]] for a in config["agents"]}
    if set(c["voters"]) != set(roster):
        raise ValueError("Council electorate differs from the watch.")
    ledger = {
        r[1]: r
        for r in rows[config["clock_rev"] :]
        if r[3] in roster and json.loads(r[4]).get("op") in COUNCIL_OPS
    }
    verified = set()
    for path in (folder / "council").glob("*/council-*.json"):
        rec = json.loads(path.read_text())
        event = ledger.get(rec["id"])
        if event is None:
            if rec["status"] == "accepted" and rec["receipt"]["seq"] <= rows[-1][0]:
                raise ValueError("Council receipt missing from ledger.")
            continue
        seq, key, _, actor, body, digest = event
        cmd = json.loads(body)
        if (
            rec["id"] in verified
            or actor != rec["actor"]
            or rec["model"] != roster[actor]
            or cmd != rec["command"]
        ):
            raise ValueError(f"Wrong council identity or command at {seq}.")
        pick, sep, remark = rec["raw"].partition(" | ")
        if pick not in rec["options"]:
            raise ValueError(f"Invalid saved selection at {seq}.")
        if rec["stage"] in ("nominate", "ballot"):
            expected = {
                "op": rec["stage"],
                "round": rec["round"],
                "candidate": None if pick == "WAIT" else pick,
            }
            if sorted(rec["options"]) != sorted([*roster, "WAIT"]):
                raise ValueError("Incomplete ballot menu.")
            if rec["stage"] == "nominate":
                expected["text"] = remark.strip()
            elif sep:
                raise ValueError("Unexpected text in final ballot.")
        else:
            chosen = dict(rec["controls"][rec["options"].index(pick)])
            expected = {"round": rec["round"], "op": "yield_seat"}
            if chosen["op"] != "yield_seat":
                chosen["text"] = remark.strip()
                expected.update(op="guest_action", action=chosen)
        receipt = rec.get("receipt", {})
        if (
            cmd != expected
            or receipt.get("seq", seq) != seq
            or receipt.get("head", digest) != digest
        ):
            raise ValueError(f"Council choice disagrees with receipt {seq}.")
        verified.add(key)
    if verified != set(ledger):
        raise ValueError("A council event lacks its saved model selection.")
    return {**public(c), "verified_selections": len(verified)}
