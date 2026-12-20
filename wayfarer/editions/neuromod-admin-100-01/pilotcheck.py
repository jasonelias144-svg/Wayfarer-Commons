"""Two real, independent returning-Hermes calls through the suit, in a disposable edition."""

from settings import *
import json, tempfile, time
from models import Suit
from world import World
from run import executive
from residents import technical


def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as d:
        w = World(
            Path(d) / "pilot.sqlite", start=time.time() - 10, end=time.time() + 1800
        )
        w.begin()
        suit = Suit()
        records = []
        for i in range(2):
            if w.get("operator") != "Hermes":
                break
            if i == 1:
                # Other residents have produced a score by the return visit. Keep their true receipts.
                roster = json.loads((ROOT / "roster.json").read_text())
                ensemble = [
                    r
                    for r in roster
                    if r["engine"] == "nm" and r["version"] in (17, 22, 23)
                ]
                for slot in range(54):
                    resident = ensemble[slot % len(ensemble)]
                    technical(w, resident, "practice-ensemble-" + str(slot), slot)
                w.db.close()
                w = World(Path(d) / "pilot.sqlite")
            before = w.view()
            bookmarks = w.db.execute(
                "select count(*) from pilot_notes where owner=?", ("Hermes",)
            ).fetchone()[0]
            r = executive(w, suit, "rehearsal-" + str(i))
            records.append(
                dict(
                    r,
                    priorReceiptsSeen=len(before["previous"]),
                    ownBookmarksAvailable=bookmarks,
                    sharedScores=before["scores"],
                    roomCount=len(w.rooms(w.state())),
                )
            )
            print("Hermes rehearsal", i, r["choice"], r["effect"], flush=True)
        s = w.office.read()
        training = [
            json.loads(row[0])
            for row in w.db.execute("select data from turns where kind='technical'")
        ]
        r = dict(
            ensembleGrowth=[x["suitGrowth"] for x in training if x.get("suitGrowth")],
            subsequentHits=sum(
                len(
                    [
                        h
                        for h in x.get("priorSuitRecognitions", [])
                        if h.startswith("resident_")
                    ]
                )
                for x in training
            ),
            rehearsal=True,
            executives=records,
            replayedCabinEvents=s["rev"],
            replayedHead=s["head"],
        )
        (ROOT / "rehearsal.json").write_text(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
