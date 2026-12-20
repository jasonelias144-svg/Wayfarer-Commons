"""Replay a private table transcript from its first entrance through its final recorded turn."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from . import table
from .store import WORLDS


def state_hash(state):
    return hashlib.sha256(
        json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def replay(events, world=table.ROOM):
    adapter = WORLDS[world]
    state = adapter.fresh()
    active = {}
    seen = set()
    rev = 0
    by = {}
    for index, e in enumerate(events, 1):
        if e["id"] != index:
            raise ValueError("missing table event")
        vid = e["visit"]
        actor = e["actor"]
        role = e["role"]
        if role not in adapter.ROLES:
            raise ValueError("unknown seat")
        if e["kind"] == "entered":
            if vid in seen or any(
                a == actor or (r == role and role != "observer")
                for a, r in active.values()
            ):
                raise ValueError("seat already in use")
            seen.add(vid)
            active[vid] = (actor, role)
        elif active.get(vid) != (actor, role):
            raise ValueError("action outside visit")
        elif e["kind"] in ("left", "expired"):
            del active[vid]
        elif e["kind"] == "act":
            if adapter.role_due(state) != role or e["revision"] != rev + 1:
                raise ValueError("wrong turn or revision")
            state = adapter.advance(state, e["action"])
            rev += 1
            by[actor] = by.get(actor, 0) + 1
        else:
            raise ValueError("unrecognized event")
    summary = dict(
        state_sha256=state_hash(state),
        visits=len(seen),
        actions=by,
        revision=rev,
        present=sorted(a for a, _ in active.values()),
    )
    if world == table.ROOM:
        summary.update(
            letter=table.address(state["letter"]),
            bell=state["bell"],
            delivered=state["goal"] == state["letter"],
        )
    else:
        summary.update(
            pair=state["pair"], cuts=state["cuts"], sealed=state["step"] == 6
        )
    return summary


def snapshot(store, world=table.ROOM):
    with store.transaction() as db:
        items = db.execute(
            """SELECT e.id,e.at,e.kind,e.actor,e.visit,v.role,e.revision,e.action
                FROM events e JOIN visits v ON v.id=e.visit WHERE e.room=? ORDER BY e.id""",
            (world,),
        )
        events = []
        aliases = {}
        for local_id, item in enumerate(items, 1):
            e = dict(item)
            e["id"] = local_id
            vid = e["visit"]
            e["visit"] = aliases.setdefault(vid, len(aliases) + 1)
            e["at"] = datetime.fromtimestamp(e["at"], timezone.utc).isoformat(
                timespec="milliseconds"
            )
            events.append(e)
        result = replay(events, world)
        row = db.execute(
            "SELECT revision,state FROM world WHERE room=?", (world,)
        ).fetchone()
        s = json.loads(row["state"])
        if (
            row["revision"] != result["revision"]
            or state_hash(s) != result["state_sha256"]
        ):
            raise ValueError("world and transcript disagree")
        if result["present"] != sorted(v["actor"] for v in store._roster(db, world)):
            raise ValueError("room roster differs")
    return dict(world=world, events=events, verified=result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", type=Path)
    cli.add_argument("--snapshot", action="store_true")
    cli.add_argument("--world", choices=tuple(WORLDS), default=table.ROOM)
    args = cli.parse_args()
    if args.snapshot:
        from .server import state_dir
        from .store import Store

        rec = snapshot(Store(state_dir() / "room.sqlite3"), args.world)
        args.path.write_text(json.dumps(rec, indent=2) + "\n")
    else:
        rec = json.loads(args.path.read_text())
        if replay(rec["events"], rec["world"]) != rec["verified"]:
            raise ValueError("transcript does not reproduce the receipt")
    print(json.dumps(rec["verified"], indent=2))
