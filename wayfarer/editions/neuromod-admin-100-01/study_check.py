"""Rehearse study and return-to-work actions in a disposable nine-room edition."""

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import edition_lessons
import edition_studios
import voices
from composition_check import turn
from residents import action
from settings import ROOT
from world import World


def run():
    with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
        now = time.time()
        w = World(Path(td) / "edition.sqlite", start=now - 30, end=now + 1800)
        w.begin()
        residents = json.loads((ROOT / "roster.json").read_text())
        a = next(r for r in residents if r["engine"] == "qwen")
        b = next(r for r in residents if r["engine"] == "smol")
        store = edition_studios.store(w.office.path)
        seq = 0
        rooms = {r["kind"]: wid for wid, r in w.rooms(w.state()).items()}

        def visit(actor, key, text="-"):
            nonlocal seq
            seq += 1
            return turn(w, actor, "study-test-" + str(seq), key, text)

        def read(actor, key):
            return visit(actor, key)["compositionReading"]

        visits = []
        for kind, subject, challenge in [
            ("text", "writing", "field-guide"),
            ("music", "music", "string-quartet"),
        ]:
            visit(a, "go-" + rooms["composition-" + kind])
            visit(a, "studio-new-" + challenge, "Rehearsal " + subject)
            pid = edition_studios.desk(w, a["name"], kind)["id"]
            selected = read(a, "studio-study")
            assert selected["project"] == pid
            catalog = edition_lessons.ordered(
                subject, edition_lessons.location(w, a["name"], kind)
            )
            target = "wharton-fiction" if kind == "text" else "haydn-emperor"
            index, item = next(
                (n, i) for n, i in enumerate(catalog) if i["id"] == target
            )
            for _ in range(index // edition_studios.INDEX):
                read(a, "studio-study-more")
            pick = "studio-study-item-" + str(index % edition_studios.INDEX + 1)
            first = read(a, pick)
            second = read(a, "studio-study-next")
            assert (
                first["id"] == item["id"] == second["id"]
                and first["next"] == second["offset"]
            )
            jump = read(a, "studio-study-stop-1")
            assert jump["offset"] == item["stops"][0]["offset"] and jump["offset"] > 0
            closed = read(a, "studio-study-close")
            assert closed["returnedToProject"] == pid
            read(a, "studio-study")
            returned = read(a, pick)
            assert (
                returned["offset"] == jump["offset"]
                and returned["excerpt"] == jump["excerpt"]
            )
            example = None
            if item.get("assets"):
                material = read(a, "studio-study-asset-1")
                name, raw = edition_lessons.shelf().file(
                    item["id"], item["assets"][0]["name"]
                )
                assert name == Path(material["asset"]).name and material[
                    "bytes"
                ] == len(raw)
                example = {
                    "name": name,
                    "bytes": len(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                }
            visits.append(
                {
                    "subject": subject,
                    "resource": first["id"],
                    "landmark": jump["landmark"],
                    "resumedOffset": returned["offset"],
                    "linkedAsset": example,
                }
            )
            if kind == "text" and "--voice" in sys.argv:
                decide = voices.decide
                last_page = material.get("excerpt", jump["excerpt"])

                def choose(
                    engine,
                    url,
                    alias,
                    prompt,
                    options,
                    seed,
                    title=item["title"],
                    excerpt=last_page,
                    backend=decide,
                ):
                    keys = ["studio-study-next", "studio-study-close", "rest"]
                    assert all(k in options for k in keys)
                    task = (
                        "You are in a private writing workshop with a manuscript already on your desk. "
                        "You have read a page of " + title + ". "
                        "From that work: "
                        + excerpt[:450]
                        + " You may read the next page, close the book and return to your own manuscript, or rest. "
                        "Select one matching action: "
                        + ", ".join(keys)
                        + ". Return JSON with choice and text."
                    )
                    return backend(engine, url, alias, task, keys, seed)

                with patch("voices.decide", choose):
                    action(w, a, "study-actual-model", 53)
                result = json.loads(
                    w.db.execute(
                        "select data from turns where id='study-actual-model'"
                    ).fetchone()[0]
                )
                reported = {
                    k: v
                    for k, v in result.get("compositionReading", {}).items()
                    if k
                    in {
                        "offset",
                        "next",
                        "total",
                        "title",
                        "returnedToProject",
                        "bookmark",
                    }
                }
                visits[-1]["optionalModelTurn"] = {
                    "engine": a["engine"],
                    "offered": ["studio-study-next", "studio-study-close", "rest"],
                    "choice": result["choice"],
                    "receipt": reported,
                }
            if kind == "music":
                visit(b, "go-" + rooms["composition-music"])
                visit(b, "studio-join-" + pid)
                read(a, "studio-study-close")
                # Individual performers can enter later and revise existing measures.
                for actor, body in [
                    (a, "Violin I: G4/1 | A4/1"),
                    (b, "Violin II: D4/1 | E4/1"),
                    (a, "Viola: C4/1 | D4/1"),
                    (b, "Cello: C3/1 | D3/1"),
                    (b, "Cello @2: G2/1"),
                ]:
                    visit(actor, "studio-write", body)
                line = read(a, "studio-score-4")
                assert line["part"] == "Cello" and line["excerpt"] == "C3/1 | G2/1", (
                    line
                )
                visit(a, "studio-finish")
                p = store.project(pid)
                assert (
                    p["status"] == "finished"
                    and len({edit["author"] for edit in p["contributions"]}) == 2
                )
                quartet = {
                    "challenge": p["challenge_id"],
                    "edits": len(p["contributions"]),
                    "authors": 2,
                    "revisedCello": line["excerpt"],
                    "music_state": p["music_state"],
                    "files": [(f["name"], f["bytes"], f["sha256"]) for f in p["files"]],
                }
                read(a, "studio-study")
                location = edition_lessons.location(w, a["name"], kind)
                if location.get("offset"):
                    read(a, "studio-study-first")
                catalog = edition_lessons.ordered(subject, location)
                index, reference = next(
                    (n, r)
                    for n, r in enumerate(catalog)
                    if r["id"] == "schoenberg-harmony"
                )
                for _ in range(index // edition_studios.INDEX):
                    read(a, "studio-study-more")
                pointers = read(
                    a, "studio-study-item-" + str(index % edition_studios.INDEX + 1)
                )
                assert pointers["links"] == reference["links"] and pointers["links"]
                assert not pointers["readable"] and "excerpt" not in pointers
                visits[-1]["externalReference"] = {
                    "title": pointers["title"],
                    "source_url": pointers["source_url"],
                    "links": pointers["links"],
                    "readableOffline": False,
                }
        assert w.db.execute("select count(*) from scores").fetchone()[0] == 0
        print(
            json.dumps(
                {
                    "evidence": "Disposable edition. The optional Qwen turn is model-generated. The other test choices and musical notes are fixtures.",
                    "studyVisits": visits,
                    "quartet": quartet,
                    "volunteeredShortTrainingScores": 0,
                    "stableCabinHead": w.office.read()["head"],
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    run()
