"""Run the participant path and export checks on a disposable edition."""

import hashlib
import json
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import edition_studios as composition
import voices
from residents import action
from settings import ROOT
from world import World

GUIDE = [
    "## Observe\nStand close to the fountain and listen for the sound that arrives after the falling water. Count the seconds between the first splash and its echo against the stone wall.",
    "## Try\nAsk a partner to carry a cup of water to the far side of the garden. Drop one pebble into the empty basin and repeat the same measurement.",
    "## Check\nCompare both measurements with your partner. Walk toward the wall together and repeat the trial after sunset. Record the place where both observers agree on the length of the delay.",
]
SCORE = "C4/4 D4/4 E4/4 G4/4 | G4/2 R/4 E4/4 | F4/4 E4/4 D4/2 | C4/1"
CODE = [
    "def rain(reading):\n    return max(0, min(30, reading))",
    "def rain_total(a, b, c):\n    return rain(a) + rain(b) + rain(c)",
]


@contextmanager
def fixture_server(engine):
    yield ("fixture", "operator-authored")


def turn(w, resident, key, choice, text="-"):
    def decide(engine, url, alias, prompt, choices, seed):
        if choice not in choices:
            raise AssertionError(f"The ordinary room menu did not offer {choice}")
        return {"choice": choice, "text": text}

    with patch("voices.server", fixture_server), patch("voices.decide", decide):
        action(w, resident, key, 27)
    return json.loads(
        w.db.execute("select data from turns where id=?", (key,)).fetchone()[0]
    )


def main():
    with tempfile.TemporaryDirectory(dir="/dev/shm") as directory:
        now = time.time()
        w = World(Path(directory) / "edition.sqlite", start=now - 60, end=now + 1800)
        w.begin()
        residents = json.loads((ROOT / "roster.json").read_text())
        a = next(r for r in residents if r["engine"] == "qwen")
        b = next(r for r in residents if r["engine"] == "smol")
        rooms = {r["kind"]: key for key, r in w.rooms(w.state()).items()}
        assert len(rooms) == 9
        lookup = turn(w, a, "find", "history-search", "Bach")
        assert lookup["libraryResult"]["results"]
        first = turn(w, a, "page1", "history-open-1")["libraryResult"]
        second = turn(w, a, "page2", "history-next")["libraryResult"]
        assert (
            first["offset"] == lookup["libraryResult"]["results"][0]["excerpt_offset"]
        )
        assert first["id"] == second["id"] and first["next"] == second["offset"]
        observed = []
        model = None
        for kind, exercise, title, bodies in [
            ("music", "four-bar-theme", "Fountain variation", [SCORE, SCORE]),
            ("text", "field-guide", "A walk around the fountain", GUIDE),
            ("code", "rain-gauge", "Catch the rain", CODE),
        ]:
            wid = rooms["composition-" + kind]
            turn(w, a, kind + "-av", "go-" + wid)
            turn(w, b, kind + "-bv", "go-" + wid)
            turn(w, a, kind + "-new", "studio-new-" + exercise, title)
            st = composition.store(w.office.path)
            pid = st.list_projects(kind)[0]["id"]
            turn(w, b, kind + "-join", "studio-join-" + pid)
            for j, body in enumerate(bodies):
                turn(
                    w,
                    a if j % 2 == 0 else b,
                    kind + "-write-" + str(j),
                    "studio-write",
                    body,
                )
            if kind == "music" and "--voice" in sys.argv:
                original_decide = voices.decide

                def workshop(
                    engine,
                    url,
                    alias,
                    prompt,
                    keys,
                    seed,
                    decide=original_decide,
                    previous=bodies[-1],
                ):
                    assert "studio-write" in keys and "rest" in keys
                    task = (
                        "You are at a private music workshop rehearsal. Choose studio-write if you want "
                        "to compose an original four-bar answer, or rest to pass. For studio-write, give "
                        "eight natural pitches as half notes, two notes per bar. Use scientific pitch names "
                        "and duration /2. One half-note token looks like D4/2. Put a | between adjacent bars. "
                        "Begin and end on a note of your choosing, and write an answering phrase. "
                        "The prior shared contribution is "
                        + previous
                        + ". Return JSON with choice and text."
                    )
                    return decide(
                        engine, url, alias, task, ["studio-write", "rest"], seed
                    )

                attempts = []
                feedback = ""
                for key, seed in [
                    ("music-actual-model", 31),
                    ("music-revision-model", 32),
                ]:

                    def revise(
                        engine,
                        url,
                        alias,
                        prompt,
                        keys,
                        attempt_seed,
                        feedback=feedback,
                        decide=original_decide,
                    ):
                        assert feedback in prompt
                        return decide(
                            engine,
                            url,
                            alias,
                            "You can revise your own four-bar melody or choose rest. "
                            "One half-note token is D4/2. Two half notes per bar. The workshop says: "
                            + feedback
                            + ". To revise, return all four bars in text under studio-write; "
                            "otherwise choose rest.",
                            ["studio-write", "rest"],
                            attempt_seed,
                        )

                    with patch("voices.decide", revise if feedback else workshop):
                        action(w, a, key, seed)
                    outcome = json.loads(
                        w.db.execute(
                            "select data from turns where id=?", (key,)
                        ).fetchone()[0]
                    )
                    attempt = {"choice": outcome["choice"]}
                    attempts.append(attempt)
                    if outcome["choice"] != "studio-write":
                        break
                    got = w.db.execute(
                        "select command,outcome from composition_outbox where id=?",
                        ("composition-" + key,),
                    ).fetchone()
                    command, receipt = map(json.loads, got)
                    attempt.update(
                        notation=command["body"],
                        result=receipt["status"],
                        revision=receipt.get("revision"),
                    )
                    if receipt["status"] != "rejected":
                        break
                    attempt["reason"] = receipt["reason"]
                    feedback = composition.desk(w, a["name"], kind)["feedback"]
                model = {
                    "engine": a["engine"],
                    "offered": ["studio-write", "rest"],
                    "attempts": attempts,
                }
            turn(w, b, kind + "-finish", "studio-finish")
            p = st.project(pid)
            assert (
                p["status"] == "finished"
                and len({c["author"] for c in p["contributions"]}) == 2
            )
            for f in p["files"]:
                external = (st.exports / pid / f["name"]).read_bytes()
                assert hashlib.sha256(external).hexdigest() == f[
                    "sha256"
                ] and external == st.export(pid, f["name"])
            observed.append(
                {
                    "kind": kind,
                    "exercise": exercise,
                    "contributions": len(p["contributions"]),
                    "authors": len({c["author"] for c in p["contributions"]}),
                    "files": [
                        {k: v for k, v in f.items() if k in ("name", "sha256", "bytes")}
                        for f in p["files"]
                    ],
                }
            )
        assert composition.counts(w)["remainingDeliveries"] == 0
        assert w.office.read()["rev"] == 16
        assert w.db.execute("select count(*) from scores").fetchone()[0] == 0
        export = composition.final_collection(w)
        assert export["projects"] == 3 and export["files"] == 4
        assert composition.final_collection(w) == export
        print(
            json.dumps(
                {
                    "evidence": "Disposable operator-scripted studio coordination; only the optional separately marked musical phrase comes from actual model inference.",
                    "rooms": len(rooms),
                    "cabinReplayedEvents": w.office.read()["rev"],
                    "channel1": {
                        "opened": first["id"],
                        "secondPageOffset": second["offset"],
                    },
                    "projects": observed,
                    "volunteeredFourNoteScores": 0,
                    "musicalModelTrial": model,
                    "combinedExport": {k: export[k] for k in ("projects", "files")},
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
