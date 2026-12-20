"""Exercise teaching and guest attendance in an isolated copy of the edition."""
import json
import sqlite3
import tempfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from course_feed import course_commit_guard, course_feed, course_visit, course_withdraw
from residents import action
from developmental_receipts import capture
from settings import END, ROOT, START
from world import World


def rejected(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("operation unexpectedly accepted")


def main():
    roster = json.loads((ROOT / "roster.json").read_text())
    resident = next(r for r in roster if r["engine"] == "smol")
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "practice.sqlite"
        world = World(db)
        now = [START - 5]

        def teach(key, text, choice="teach-score"):
            with (patch("voices.server", return_value=nullcontext(("fixture", "fixture"))),
                  patch("voices.decide", return_value=dict(choice=choice, text=text))):
                action(world, resident, key, 1)

        with patch("time.time", side_effect=lambda: now[0]):
            separate = World(Path(tmp) / "withdrawal.sqlite")
            course_withdraw(separate.office.path, learner="full-v144")
            now[0] = START + 1
            separate.begin(before_open=capture)
            assert course_feed(separate.office.path)["withdrawn"]
            separate.db.close()
            now[0] = START - 5
            assert course_feed(db)["state"] == "scheduled"
            rejected(lambda: course_visit(db, "attend", 0, "1" * 64))
            now[0] = START + 5
            assert not course_feed(db)["invitation"]
            world.begin()
            assert course_feed(db)["invitation"]
            teach("before", "60, 61, 62, 63")
            # Committed order is still decisive if the clock reports the same tick.
            receipt = course_visit(db, "attend", 0, "1" * 64)
            assert receipt["agency"] == "operator-assigned technical attendance"
            assert course_visit(db, "attend", 0, "1" * 64) == receipt
            rejected(lambda: course_visit(db, "attend", 0, "2" * 64))
            assert not course_feed(db)["invitation"] and course_feed(db)["participant"]
            assert course_feed(db)["events"] == []
            course_visit(db, "pass", 0, "3" * 64, learner="qwen-r6")
            teach("rest", "-", "rest")
            teach("after", "55, 66, 77, 88")
            rejected(lambda: teach("invalid", "1,2,3,128"))
            assert not world.has("invalid")
            events = course_feed(db)["events"]
            assert len(events) == 1 and events[0]["notes"] == [55, 66, 77, 88]
            assert set(events[0]) == {"id", "edition", "consent", "notes", "observed_at"}
            with course_commit_guard(db, learner="full-v144", source_event=events[0], expected_slot=0) as allowed:
                assert allowed()
                competing = sqlite3.connect(db, timeout=0)
                try:
                    competing.execute("begin immediate")
                except sqlite3.OperationalError as err:
                    assert "locked" in str(err)
                else:
                    raise AssertionError("owner and guest acquired simultaneous write locks")
                finally:
                    competing.close()
                pause = db.parent / "pause"
                pause.touch()
                assert not allowed()
                pause.unlink()
                now[0] += 1800
                assert not allowed()
                now[0] -= 1800
            with course_commit_guard(db, learner="full-v144", source_event={**events[0], "notes":[1,2,3,4]}, expected_slot=0) as allowed:
                assert not allowed()
            assert course_feed(db, events[0]["id"])["events"] == []
            assert course_feed(db, learner="qwen-r6")["events"] == []
            with world.db:
                world.set("learning", False)
            assert course_feed(db)["state"] == "paused"
            with world.db:
                world.set("learning", True)
            now[0] = START + 1802
            assert course_feed(db)["invitation"] and not course_feed(db)["participant"]
            rejected(lambda: course_visit(db, "attend", 0, "5" * 64, learner="qwen-r6"))
            course_visit(db, "attend", 1, "6" * 64, learner="qwen-r6")
            now[0] += 1
            teach("qwen", "54,58,59,61")
            assert len(course_feed(db)["events"]) == 1
            assert len(course_feed(db, learner="qwen-r6")["events"]) == 1
            course_withdraw(db, learner="qwen-r6")
            teach("withdrawn", "64,66,67,69")
            assert not course_feed(db, learner="qwen-r6")["participant"]
            assert len(course_feed(db, learner="qwen-r6")["events"]) == 1
            now[0] = END
            assert course_feed(db)["state"] == "closed"
            assert not course_feed(db)["participant"]
            rejected(lambda: course_visit(db, "attend", 71, "7" * 64))
            world.office.read()
        world.db.close()
    print("Passed isolated teaching, admission, course privacy, retry, withdrawal, timing and replay checks.")


if __name__ == "__main__":
    main()
