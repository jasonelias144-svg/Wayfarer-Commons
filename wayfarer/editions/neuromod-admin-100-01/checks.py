"""End-to-end disposable world. Fixed clocks and the live edition are never modified."""

from settings import *
import json, sqlite3, tempfile, time, uuid
from models import Suit, weights, learn_motif
from world import World
from control import handle
from residents import technical, action


def expect_error(f):
    try:
        f()
    except ValueError:
        return
    raise AssertionError("expected command rejection")


def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        now = time.time()
        p = Path(tmp)
        future = World(p / "future.sqlite", start=now + 400, end=now + 500)
        future.office.read()
        expect_error(future.begin)
        assert future.state()["rev"] == 0
        w = World(p / "practice.sqlite", start=now - 10, end=now + 1000)
        w.begin()
        w.begin()
        assert w.state()["rev"] == 10
        suit = Suit()
        rv = w.view()
        assert sum(p.numel() for p in suit.native.parameters()) == 3276317
        assert sum(a.size for a in suit.original.values()) == 833
        expect_error(
            lambda: w.operate(suit, "Codex", 0, "chess", "bad", rv["revision"])
        )
        handle(w, suit, {"method": "occupy", "operator": "Codex", "epoch": 0})
        req = dict(
            method="act",
            operator="Codex",
            epoch=1,
            requestId=str(uuid.uuid4()),
            revision=rv["revision"],
            choice="chess",
        )
        receipt = handle(w, suit, req)
        assert handle(w, suit, req) == receipt
        expect_error(lambda: handle(w, suit, dict(req, choice="workshop")))
        expect_error(lambda: handle(w, suit, dict(req, requestId=str(uuid.uuid4()))))
        w.change("local", 1)
        from run import executive

        assert executive(w, suit, "local-test")["pilot"] == "local"
        assert w.state()["holder"] == SUIT
        w.change("Hermes", 2)
        roster = json.loads((ROOT / "roster.json").read_text())
        nm = [r for r in roster if r["engine"] == "nm"]
        for i, r in enumerate(nm):
            technical(w, r, "test-" + str(i), i)
        for r in roster:
            if r["engine"] in ("trinet", "involute", "neurogenic"):
                technical(w, r, "native-" + r["name"], 12)
        assert (
            w.db.execute(
                "select count(*) from turns where kind='technical'"
            ).fetchone()[0]
            == 59
        )
        handle(
            w,
            suit,
            {"method": "participation", "name": nm[0]["name"], "choice": "withdrawn"},
        )
        technical(w, nm[0], "withdraw-test", 99)
        assert not w.has("withdraw-test")
        ex = [
            ("fixture-a", [60, 63, 67, 65]),
            ("fixture-b", [65, 68, 72, 70]),
            ("fixture-c", [72, 75, 79, 77]),
        ]
        old = weights(23, 7)
        assert learn_motif(ex[:2], old)[1] is None
        new, result = learn_motif(ex, old)
        assert result["oldWidth"] == 2 and result["newWidth"] == 3
        assert learn_motif(ex, new)[1] is None
        w2 = World(w.office.path)
        assert w2.view()["previous"] and w2.get("operator") == "Hermes"
        assert w.office.read()["rev"] == w2.office.read()["rev"]
        summary = {
            "registered": len(roster),
            "technicalSeatsActuallyExercised": 59,
            "fullOriginalOfficeReplay": w2.office.read()["rev"],
            "externalReceipt": receipt,
            "nativeSwap": True,
            "withdrawalEnforced": True,
            "fixtureGrowth": result,
            "priorToStartLiveActions": future.state()["rev"],
        }
        if "--voice" in sys.argv:
            r = next(r for r in roster if r["engine"] == "smol")
            action(w, r, "smol-real", 13)
            summary["realResidentChoice"] = json.loads(
                w.db.execute("select data from turns where id='smol-real'").fetchone()[
                    0
                ]
            )["choice"]
        (ROOT / "checks.json").write_text(json.dumps(summary, indent=2))
        print(json.dumps(summary))


if __name__ == "__main__":
    main()
