"""Run separate disposable growth, transfer, fixed-width learning and checkpoint tests."""

from contextlib import closing
import json
from pathlib import Path
import tempfile
import time

from developmental_receipts import (
    capture,
    close_report,
    compare,
    directory,
    readonly,
    receipt,
)
from developmental_receipts import database_inventory
from development import model_inventory
from ear_patch import examine
from models import Suit
from residents import technical
from run import close
from settings import ROOT
from world import World


def run_check():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "practice.sqlite"
        w = World(p, start=time.time() - 40, end=time.time() + 700)
        w.begin(before_open=capture)
        opening = receipt(p, "opening")
        w.begin(before_open=capture)
        assert capture(p, "opening") == opening
        roster = json.loads((ROOT / "roster.json").read_text())
        ensemble = [
            r for r in roster if r["engine"] == "nm" and r["version"] in (17, 22, 23)
        ]
        residents = [
            r for r in roster if r["engine"] in ("neurogenic", "trinet", "involute")
        ]
        suit = Suit()
        w.change("Codex", 0)

        def act(pick):
            view = w.view()
            return w.operate(
                suit, "Codex", view["epoch"], pick, "test-" + pick, view["revision"]
            )

        for slot in range(54):
            technical(w, ensemble[slot % len(ensemble)], "ensemble-" + str(slot), slot)
            if slot == 4:
                assert "design-ear" in w.view()["menu"]
                trial = act("design-ear")["codeTrial"]
                if not trial["installed"]:
                    learning = act("practice-code")["coderPractice"]
        for i, r in enumerate(residents):
            technical(w, r, "study-" + str(i), i)
        assert [sum(examine(op)) for op in ("AND", "OR", "XOR")] == [1, 3, 4]
        close(w)
        first = json.loads((p.parent / "final.json").read_text())
        close(w)
        assert close_report(p) == first["development"]
        end = receipt(p, "closing")
        for label in ("opening", "closing"):
            saved = receipt(p, label)
            with closing(readonly(directory(p) / label / "memory.sqlite")) as db:
                assert database_inventory(db) == saved["sqlite"]
                assert model_inventory(db) == saved["models"]
        report = first["development"]
        changes = report["model"]["components"]
        assert changes["suitListeningCompanion"]["delta"] == 6
        assert not changes["rebuiltV144"]["changedWeightTensors"]
        assert (
            changes["Prism"]["delta"] == 0 and changes["Prism"]["changedWeightTensors"]
        )
        assert changes["Timbre"]["changedWeightTensors"]
        assert first["laterRecognitionsOfLearnedSubjects"] >= 1
        if not trial["installed"] and not learning["accepted"]:
            assert not report["model"]["effectiveWorkshopReadoutChanged"]
        assert report["model"]["afterProbes"]["unexpectedNegativeHits"] == 0
        summary = dict(
            label="Disposable offline rehearsal; 54 ensemble plus three structured learner turns. Codex explicitly requested the optional coding trial.",
            development=report,
            growth=first["growth"],
            laterRecognitions=first["laterRecognitionsOfLearnedSubjects"],
            coding=first["optionalCoderExperiment"],
            independentlyReloadedBothDatabases=True,
        )
        # Database-only update, held at exactly the same row and value byte count inside WAL.
        before = database_inventory(w.db)
        with w.db:
            w.db.execute("insert into locations values('unit','a')")
        mid = database_inventory(w.db)
        with w.db:
            w.db.execute("update locations set node='b' where name='unit'")
        after = database_inventory(w.db)
        a, b = mid["tables"]["locations"], after["tables"]["locations"]
        assert (
            a["rows"] == b["rows"]
            and a["valueBytes"] == b["valueBytes"]
            and a["sha256"] != b["sha256"]
        )
        assert model_inventory(w.db) == end["models"]
        assert (
            compare(opening, opening)["model"]["suitParametersBefore"]
            == opening["models"]["suitParameters"]
        )
        assert before["tables"]["locations"]["rows"] == a["rows"] - 1
        summary["detectedSameLengthMemoryEditWithoutWeightChange"] = True
        # Skip opening entirely to simulate missing historical evidence.
        late = World(
            Path(tmp) / "late.sqlite", start=time.time() - 5, end=time.time() + 30
        )
        late.begin()
        try:
            capture(late.office.path, "opening")
        except ValueError:
            pass
        else:
            raise AssertionError("Late baseline accepted")
        close(late)
        assert close_report(late.office.path)["status"] == "missing opening"
        # A prelaunch transfer is allowed and must appear in the actual opening baseline.
        shifted = World(
            Path(tmp) / "shifted.sqlite", start=time.time() - 50, end=time.time() + 30
        )
        shifted.change("local", 0)
        shifted.begin(before_open=capture)
        assert receipt(shifted.office.path, "opening")["turnCount"] == 1
        return summary


if __name__ == "__main__":
    result = run_check()
    (ROOT / "development-rehearsal.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    m = result["development"]["model"]
    print(
        json.dumps(
            {
                k: (a["before"], a["after"], a["changedWeightTensors"])
                for k, a in m["components"].items()
            }
        )
    )
    print(result["coding"])
