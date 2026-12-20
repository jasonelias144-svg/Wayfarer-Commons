"""Reconstruct one expedition and collect its private trail and checkpoint decisions."""

import argparse
from collections import Counter
import json
from pathlib import Path
import time
import zipfile
from .atlas import Atlas, change, digest, fresh


def reconstruct(events):
    state = fresh()
    for index, e in enumerate(events, 1):
        if e["seq"] != index or change(state, e["actor"], e["command"]) != (
            e["place"],
            e["note"],
        ):
            raise ValueError("A crossing did not replay at " + str(index))
    return state


def record(atlas, finished=False):
    with atlas.db() as db:
        db.execute("BEGIN")
        run = json.loads(
            db.execute("SELECT value FROM settings WHERE key='run'").fetchone()[0]
        )
        if finished and run["status"] != "complete":
            return None
        cut = run.get("receipt", {}).get("events", 2**47)
        events = [
            dict(r)
            for r in db.execute(
                "SELECT seq,at,actor,command,place,note FROM trail WHERE seq<=? ORDER BY seq",
                (cut,),
            )
        ]
        for e in events:
            e["command"] = json.loads(e["command"])
        decisions = [
            dict(r) for r in db.execute("SELECT * FROM thoughts ORDER BY tick")
        ]
        for d in decisions:
            d["evidence"] = json.loads(d["evidence"])
    state = reconstruct(events)
    checksum = digest(state)
    if "receipt" in run and run["receipt"]["sha256"] != checksum:
        raise ValueError("Finished receipt differs from expedition.")
    roster = set(run["residents"])
    actors = Counter(
        e["actor"]
        for e in events
        if e["command"]["op"] == "work" and e["actor"] in roster
    )
    ops = Counter(e["command"]["op"] for e in events if e["actor"] in roster)
    returned = set()
    seen = {}
    for e in events:
        if e["actor"] not in roster or e["command"]["op"] != "go":
            continue
        places = seen.setdefault(e["actor"], set())
        if e["place"] in places:
            returned.add(e["actor"])
        places.add(e["place"])
    n = state["nodes"]
    reports = dict(
        status=run["status"],
        events=len(events),
        places=len(n),
        paths=len(state["links"]),
        model_actions=sum(
            d["seq"] is not None and bool(d["evidence"].get("model")) for d in decisions
        ),
        resident_work=dict(actors),
        resident_actions=dict(ops),
        returning_residents=len(returned),
        state_sha256=checksum,
        founders=[
            {
                "place": r["title"],
                "kind": r["kind"],
                "founder": r["founder"],
                "work": r["work"],
            }
            for r in n.values()
            if r["founder"]
        ],
        afterimage=[
            {"actor": e["actor"], "note": e["note"]}
            for e in events
            if e["actor"] != "Codex" and n[e["place"]]["title"] == "Afterimage Library"
        ][-8:],
    )
    return run, events, decisions, reports


def save(atlas, directory):
    data = record(atlas, True)
    if data is None:
        return False
    run, events, decisions, report = data
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / "Wayfarer-Expedition-1.zip"
    temp = archive.with_suffix(".tmp")
    with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, obj in (
            ("run.json", run),
            ("trail.json", events),
            ("decisions.json", decisions),
            ("report.json", report),
        ):
            z.writestr(name, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    verify(temp)
    temp.replace(archive)
    with atlas.db() as db:
        db.execute(
            "INSERT OR REPLACE INTO settings VALUES('report',?)", (json.dumps(report),)
        )
    return True


def verify(path):
    with zipfile.ZipFile(path) as z:
        events = json.loads(z.read("trail.json"))
        report = json.loads(z.read("report.json"))
        if (
            len(events) != report["events"]
            or digest(reconstruct(events)) != report["state_sha256"]
        ):
            raise ValueError("Archive replay differs.")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    p.add_argument("--watch", type=Path)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    if args.verify:
        print(json.dumps(verify(args.path), indent=2))
    else:
        atlas = Atlas(args.path)
        if args.watch:
            while not save(atlas, args.watch):
                time.sleep(20)
        else:
            print(json.dumps(record(atlas)[-1], indent=2))
