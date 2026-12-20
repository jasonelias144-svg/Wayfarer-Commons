from settings import *
import argparse, fcntl, json, os, sqlite3, subprocess, sys, time
from pathlib import Path


def lock(path):
    f = open(path, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    return f


def spawn():
    # Atomic guard inside worker. The launcher never displaces an existing worker.
    with (ROOT / "supervisor.log").open("ab") as out:
        p = subprocess.Popen(
            [sys.executable, str(ROOT / "run.py"), "supervise"],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
        )
    print("Supervisor requested", p.pid)


def supervise():
    guard = lock(ROOT / "supervisor.lock")
    if guard is None:
        return
    (ROOT / "supervisor.pid").write_text(str(os.getpid()))
    while time.time() < START:
        time.sleep(min(60, max(0.01, START - time.time())))
    while True:
        p = subprocess.run([sys.executable, str(ROOT / "run.py"), "work"], cwd=ROOT)
        if p.returncode == 0:
            return
        time.sleep(15)


def status(path):
    from world import World

    w = World(path)
    db = w.db
    groups = lambda sql: dict(db.execute(sql).fetchall())
    return dict(
        id=ID,
        start=w.start,
        end=w.end,
        observedAt=time.time(),
        closed=w.get("closed"),
        pilot=w.get("operator"),
        registered=db.execute("select count(*) from residents").fetchone()[0],
        participation=groups(
            "select participation,count(*) from residents group by participation"
        ),
        outcomes=groups("select kind,count(*) from turns group by kind"),
        rooms={w["title"]: w["steps"] for w in w.rooms(w.state()).values()},
        actorsWithDecisions=db.execute(
            "select count(distinct name) from turns where kind in ('resident','technical','executive')"
        ).fetchone()[0],
        observedBins=db.execute("select count(*) from pulse").fetchone()[0],
        composition=__import__("edition_studios").counts(w),
        firstHeartbeat=db.execute("select min(first) from pulse").fetchone()[0],
        lastHeartbeat=db.execute("select max(last) from pulse").fetchone()[0],
        lastReceipt=db.execute("select max(at) from turns").fetchone()[0],
    )


def executive(w, suit, key):
    import voices

    v = w.view()
    pilot = v["operator"]
    keys = list(v["menu"])
    remember = False
    if pilot not in ("Hermes", "local"):
        return
    if pilot == "Hermes":
        prompt = (
            "You are the executive inside NeuroMod v144. The suit holds ADMIN in this private edition. Select a useful operation, or pass. Yield explicitly hands future decisions to the local policy. "
            "Returning executive memory contains the last three actual choices and their results. No resident private text enters it. "
            "Study tests scores for a new specialist; success requires at least three demonstrations. If there is evidence it can be worth revisiting. "
            + json.dumps(v, ensure_ascii=False)
        )
        notes = [
            json.loads(r[0])
            for r in w.db.execute(
                "select data from pilot_notes where owner=? order by rowid desc limit 6",
                (pilot,),
            )
        ]
        prompt += " Your own previously bookmarked operations: " + json.dumps(notes)
        with voices.server("hermes") as (url, alias):
            reply = voices.hermes(url, prompt, keys, bookmark=True)
        pick = reply["choice"]
        remember = reply["remember"] == "keep"
    else:
        # Native original + rebuilt confidence and trained director, rather than borrowing Hermes's name.
        from neuromod2.director import Offer

        offers = []
        for k in keys:
            if k in ("yield", "pass"):
                continue
            need = (
                v["signals"]
                if k == "respond"
                else v["scores"] / 12
                if k == "study"
                else 0.1
                if k == "observe"
                else 0.6
            )
            recent = sum(row["choice"] == k for row in v["previous"])
            offers.append(Offer(k, "steward", min(2, need) / (1 + recent)))
        pick, _ = suit.director.choose(offers, "steward", 1, suit.office)
        pick = pick or "pass"
    return w.operate(suit, pilot, v["epoch"], pick, key, v["revision"], remember)


def work(path=None):
    from world import World, js
    from models import Suit
    from residents import action, technical

    w = World(path or ROOT / "edition.sqlite")
    if time.time() < w.start:
        return
    if time.time() >= w.end:
        close(w)
        return
    from developmental_receipts import capture

    w.begin(before_open=capture)
    suit = Suit()
    roster = json.loads((ROOT / "roster.json").read_text())
    talk = [
        r
        for r in roster
        if r["engine"] not in ("nm", "hermes", "trinet", "involute", "neurogenic")
    ]
    labs = [
        r for r in roster if r["engine"] in ("nm", "trinet", "involute", "neurogenic")
    ]

    def attempt(key, who, fn):
        if w.has(key):
            return
        try:
            fn()
        except Exception as exc:
            if time.time() >= w.end:
                return
            with w.db:
                if not w.has(key):
                    w.record(
                        key,
                        who,
                        "failed",
                        {
                            "exception": type(exc).__name__,
                            "reason": str(exc)[:150]
                            if type(exc)
                            not in (
                                subprocess.CalledProcessError,
                                subprocess.TimeoutExpired,
                            )
                            else "backend request failed or timed out",
                        },
                    )

    while time.time() < w.end:
        t = time.time()
        if w.office.path.resolve() == (ROOT / "edition.sqlite").resolve():
            from native_companions import ensure_companion
            ensure_companion()
        step = int((t - w.start) // 120)
        hour = int((t - w.start) // 1800)
        slot = int((t - w.start) // 300)
        with w.db:
            w.db.execute(
                "insert into pulse values(?,?,?) on conflict(bin) do update set last=excluded.last",
                (slot, t, t),
            )
        if not (w.office.path.parent / "pause").exists():
            # A resident missing their slot is never simulated retroactively. Both cohorts rotate fairly.
            if not w.has(f"exec-{hour}") and w.get("operator") in ("Hermes", "local"):
                attempt(
                    f"exec-{hour}",
                    w.get("operator"),
                    lambda: executive(w, suit, f"exec-{hour}"),
                )
            if int((time.time() - w.start) // 120) == step:
                for label, group, fn in [
                    ("lab", labs, technical),
                    ("voice", talk, action),
                ]:
                    r = group[step % len(group)]
                    if (
                        w.db.execute(
                            "select participation from residents where name=?",
                            (r["name"],),
                        ).fetchone()[0]
                        == "withdrawn"
                    ):
                        continue
                    key = f"{label}-{step}"
                    attempt(key, r["name"], lambda: fn(w, r, key, step))
        if time.time() < w.end:
            time.sleep(
                max(
                    0.05,
                    min(
                        20,
                        w.start + (step + 1) * 120 - time.time(),
                        w.end - time.time(),
                    ),
                )
            )
    close(w)


def close(w):
    from world import js

    # The unmodified cabin independently reproduces every world action and verifies its hash.
    import edition_studios as composition
    composition.deliver(w)
    state = w.office.read()
    with w.db:
        w.db.execute("begin immediate")
        if not w.get("closed"):
            w.set("closed", True)
            w.record(
                "close",
                "edition steward",
                "close",
                {"replayedHead": state["head"], "events": state["rev"]},
            )
    summary = status(w.office.path)
    from math import ceil

    expected_bins = ceil((w.end - w.start) / 300)
    observed = {r[0] for r in w.db.execute("select bin from pulse")}
    rows = list(w.db.execute("select at,name,kind,data from turns order by at"))
    hours = [dict(voice=0, technical=0, executive=0, failed=0) for _ in range(36)]
    growth = []
    repeat_hits = 0
    code_trials = []
    code_practice = []
    code_uses = code_flags = 0
    for at, actor, kind, raw in rows:
        if (
            kind in ("resident", "technical", "executive", "failed")
            and w.start <= at < w.end
        ):
            hours[int((at - w.start) // 3600)][
                "voice" if kind == "resident" else kind
            ] += 1
        data = json.loads(raw)
        if "coderPractice" in data:
            code_practice.append(dict(at=at, operator=actor, **data["coderPractice"]))
        if "codeTrial" in data:
            code_trials.append(dict(at=at, operator=actor, **data["codeTrial"]))
        if "coderEarComparison" in data:
            code_uses += 1
            code_flags += int(data["coderEarComparison"]["flagged"])
        change = data.get("growth") or data.get("suitGrowth")
        if change:
            growth.append(dict(at=at, actor=actor, **change))
        repeat_hits += sum(
            label.startswith("resident_")
            for label in data.get("priorSuitRecognitions", [])
        )
    summary.update(
        hours=hours,
        missedFiveMinuteBins=sorted(set(range(expected_bins)) - observed),
        growth=growth,
        optionalCoderExperiment=dict(
            trials=code_trials,
            practice=code_practice,
            subsequentUses=code_uses,
            disagreements=code_flags,
        ),
        laterRecognitionsOfLearnedSubjects=repeat_hits,
        validatedPrivateBookmarkCount=w.db.execute(
            "select count(*) from pilot_notes"
        ).fetchone()[0],
        distinctLanguageResidents=w.db.execute(
            "select count(distinct name) from turns where kind='resident'"
        ).fetchone()[0],
        distinctTechnicalParticipants=w.db.execute(
            "select count(distinct name) from turns where kind='technical'"
        ).fetchone()[0],
        mostRecentExecutive=[
            {
                k: v
                for k, v in json.loads(r[3]).items()
                if k in ("pilot", "choice", "effect", "route")
            }
            for r in rows
            if r[2] == "executive"
        ][-1:],
    )
    summary.update(
        composition={**composition.counts(w), "export": composition.final_collection(w)},
        cabinHead=state["head"],
        cabinReceipts=state["rev"],
        expectedFiveMinuteBins=expected_bins,
        observedFiveMinuteBins=w.db.execute("select count(*) from pulse").fetchone()[0],
    )
    from course_feed import course_summary
    if w.office.path.resolve() == (ROOT / "edition.sqlite").resolve():
        summary["nativeCourseGuests"] = course_summary(w.office.path)
    from developmental_receipts import close_report

    summary["development"] = close_report(w.office.path)
    dest = w.office.path.parent / "final.json"
    tmp = dest.with_suffix(".part")
    tmp.write_text(json.dumps(summary, indent=2))
    tmp.replace(dest)


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "library":
        from edition_studios import library_call
        for line in sys.stdin:
            try:
                print(json.dumps(library_call(json.loads(line)), ensure_ascii=False), flush=True)
            except (ValueError, KeyError, TypeError) as exc:
                print(json.dumps({"error":str(exc)}), flush=True)
    elif c == "launch":
        spawn()
    elif c == "supervise":
        supervise()
    elif c == "work":
        work()
    elif c == "status":
        print(json.dumps(status(ROOT / "edition.sqlite"), indent=2))
    else:
        raise SystemExit("Use launch, status, supervise, or library.")
