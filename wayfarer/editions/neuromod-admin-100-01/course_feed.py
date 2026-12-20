"""Edition-local, numeric-only course interface for the two separately measured guests."""
import json
import math
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from edition_clock import END, ID, START

SCHEMA = "commons.native-course/v1"
LEARNERS = ("full-v144", "qwen-r6")
CHOICES = ("attend", "pass", "withdraw")
SLOT_SECONDS = 1800


def pitches(raw):
    if not re.fullmatch(r"\s*\d{1,3}(?:\s*,\s*\d{1,3}){3}\s*", raw, re.ASCII):
        raise ValueError("A teaching phrase needs exactly four comma-separated MIDI pitches")
    notes = [int(x) for x in raw.split(",")]
    if max(notes) > 127:
        raise ValueError("MIDI pitches range from 0 to 127")
    return notes


def utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def connection(path, mode):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=" + mode, uri=True, timeout=15)


def state(db, path, learner, now):
    if learner not in LEARNERS:
        raise ValueError("unknown native course guest")
    cfg = dict((key, json.loads(value)) for key, value in db.execute(
        "select key,value from config where key in ('start','end','closed','learning')"
    ))
    if (cfg.get("start"), cfg.get("end")) != (START, END):
        raise ValueError("course database does not match the pinned edition window")
    opened = bool(db.execute("select 1 from turns where id='opening' and kind='opening'").fetchone())
    slot = math.floor((now - START) / SLOT_SECONDS) if START <= now < END else None
    if cfg["closed"] or now >= END:
        phase = "closed"
    elif now < START or not opened:
        phase = "scheduled"
    elif not cfg["learning"] or (Path(path).parent / "pause").exists():
        phase = "paused"
    else:
        phase = "running"
    entries = db.execute(
        "select rowid,at,data from turns where name=? and kind='course-visit' order by rowid", (learner,)
    ).fetchall()
    votes = {}
    for rowid, at, data in entries:
        decision = json.loads(data)
        votes[decision["slot"]] = (rowid, at, decision["choice"])
    withdrawal = db.execute(
        "select rowid,at from turns where name=? and kind='course-withdrawal' order by rowid limit 1", (learner,)
    ).fetchone()
    withdrawn = withdrawal is not None or any(choice == "withdraw" for _, _, choice in votes.values())
    attendance = [at for _, at, choice in votes.values() if choice == "attend"]
    invitation = phase == "running" and not withdrawn and slot not in votes
    present = phase == "running" and not withdrawn and votes.get(slot, (None, None, None))[2] == "attend"
    return dict(schema=SCHEMA, edition=ID, learner=learner, state=phase, slot=slot, opened=opened,
                observed_at=utc(now), now=now, start=START, end=END,
                withdrawn_at=withdrawal[1] if withdrawal else None,
                attended_slots=len(attendance),
                first_visit=utc(min(attendance)) if attendance else None,
                last_visit=utc(max(attendance)) if attendance else None,
                participant=present, withdrawn=withdrawn, invitation=invitation,
                choices=list(CHOICES) if invitation else []), votes, (withdrawal[0] if withdrawal else None)


def projected_events(reader, after_event, votes, withdrawal_id):
    events = []
    # A score and its author's explicit grant are committed together. Attendance
    # starts at the committed visit, even when a delayed worker misses most of a slot.
    rows = reader.execute("""
        select t.rowid,t.at,s.notes from turns t join scores s on s.id=t.id and s.actor=t.name
        join residents r on r.name=t.name
        where t.rowid>? and t.kind='resident' and json_extract(t.data,'$.choice')='teach-score'
        and json_extract(t.data,'$.nativeCourse')=? and t.at>=? and t.at<?
        order by t.rowid
        """, (after_event, SCHEMA, START, END))
    for event_id, at, raw in rows:
        slot = math.floor((at - START) / SLOT_SECONDS)
        visit_id, _, choice = votes.get(slot, (None, None, None))
        if (choice == "attend" and visit_id < event_id
                and (withdrawal_id is None or event_id < withdrawal_id)):
            notes = json.loads(raw)
            if not isinstance(notes, list) or len(notes) != 4 or any(
                type(n) is not int or not 0 <= n <= 127 for n in notes
            ):
                raise ValueError("invalid course notation in committed receipt")
            events.append(dict(id=event_id, edition=ID, consent="teach-score", notes=notes,
                               observed_at=utc(at)))
    return events


def course_feed(db, after_event=0, *, learner="full-v144"):
    if type(after_event) is not int or after_event < 0:
        raise ValueError("after_event must be a nonnegative integer turn rowid")
    with closing(connection(db, "ro")) as reader:
        reader.execute("begin")
        info, votes, withdrawal_id = state(reader, db, learner, time.time())
        return dict(info, events=projected_events(reader, after_event, votes, withdrawal_id))


@contextmanager
def course_commit_guard(db, *, learner, source_event, expected_slot):
    """Hold the source lock through a consumer commit; the final check covers the physical clock.

    A consumer calls this after inference with its own output transaction already
    open. Source writers never take a consumer checkpoint lock.
    """
    if (type(expected_slot) is not int or not isinstance(source_event, dict)
            or type(source_event.get("id")) is not int or source_event["id"] <= 0):
        raise ValueError("invalid consented event or observed slot")
    with closing(connection(db, "rw")) as source:
        source.execute("begin immediate")
        try:
            observed = time.time()
            info, votes, withdrawal_id = state(source, db, learner, observed)
            granted = (info["participant"] and info["slot"] == expected_slot
                       and any(event == source_event for event in
                               projected_events(source, source_event["id"] - 1, votes, withdrawal_id)))
            deadline = min(END, START + (expected_slot + 1) * SLOT_SECONDS)
            slot_start = START + expected_slot * SLOT_SECONDS
            def allowed():
                return (granted and slot_start <= time.time() < deadline
                        and not (Path(db).parent / "pause").exists())
            yield allowed
        finally:
            source.rollback()


def course_visit(db, choice, expected_slot, evidence_sha256, *, learner="full-v144"):
    if (type(expected_slot) is not int or choice not in CHOICES
            or not isinstance(evidence_sha256, str) or not re.fullmatch("[a-f0-9]{64}", evidence_sha256)):
        raise ValueError("invalid course decision")
    with closing(connection(db, "rw")) as writer, writer:
        writer.execute("begin immediate")
        now = time.time()
        info, _, _ = state(writer, db, learner, now)
        key = f"native-course/{learner}/{expected_slot}"
        previous = writer.execute("select data from turns where id=? and kind='course-visit'", (key,)).fetchone()
        receipt = dict(schema=SCHEMA, edition=ID, learner=learner, slot=expected_slot,
                       choice=choice, evidence_sha256=evidence_sha256,
                       agency="operator-assigned technical attendance" if learner == "full-v144" else "model choice")
        if previous:
            if json.loads(previous[0]) != receipt:
                raise ValueError("conflicting course decision for a committed slot")
            return receipt
        if not info["invitation"] or info["slot"] != expected_slot:
            raise ValueError("no current invitation for this slot")
        writer.execute("insert into turns values(?,?,?,?,?)",
                       (key, now, learner, "course-visit", json.dumps(receipt, sort_keys=True)))
        return receipt


def course_withdraw(db, *, learner):
    """The owner may withdraw either guest immediately, including between invitations."""
    with closing(connection(db, "rw")) as writer, writer:
        writer.execute("begin immediate")
        now = time.time()
        info, _, _ = state(writer, db, learner, now)
        if info["state"] == "closed":
            raise ValueError("edition closed")
        key = f"native-course/{learner}/withdrawal"
        writer.execute("insert or ignore into turns values(?,?,?,?,?)",
                       (key, now, learner, "course-withdrawal",
                        json.dumps(dict(edition=ID, learner=learner, by="owner"))))


def course_summary(db):
    guests = {}
    for learner in LEARNERS:
        info = course_feed(db, learner=learner)
        guests[learner] = {k: info[k] for k in (
            "state", "participant", "withdrawn", "attended_slots", "first_visit", "last_visit"
        )}
        guests[learner]["eligibleScoreReceipts"] = len(info["events"])
    return guests


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(__file__).with_name("edition.sqlite"))
    parser.add_argument("--learner", choices=LEARNERS, default="full-v144")
    parser.add_argument("--after-event", type=int, default=0)
    args = parser.parse_args()
    print(json.dumps(course_feed(args.db, args.after_event, learner=args.learner)))
