"""Offline report checks. Run with python3 -B -m wayfarer.archipelago.report_check."""

from contextlib import closing, redirect_stderr, redirect_stdout
import csv
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ..civic import names, pilot
from . import ledger, ocean, report, voyage


START = 1893456000
END = START + voyage.SECONDS
PLANT = "Plant a spore beacon"
SAMPLE = "Sample hydrothermal plume"


class Reports(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / ledger.DB
        self.plan = ledger.make(self.path, pilot.DEFAULT, START)
        self.now = START
        self.journal = ledger.Journal(self.path, rehearsal_clock=lambda: self.now)

    def act(self, actor, op, **fields):
        j = self.journal
        return j.act(actor, j.rev, f"trial-{j.rev}", dict(op=op, **fields))

    def enter(self, actor):
        self.act(actor, "visit", room=voyage.N3)

    def play(self, actor, choice, text=""):
        self.act(actor, "participate", choice=choice, text=text)

    def check(self, at=None):
        result = report.verify(self.path, now=self.now if at is None else at)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual(result["head"], self.journal.head)
        self.assertEqual(result["edition"], self.plan["edition"])
        self.assertEqual(sum(result[k] for k in ("gaps", "observed", "current", "waiting")), 864)
        receipts = sum(r["receipts"] for r in result["roles"].values())
        self.assertEqual(result["receipts"], receipts + result["observed"] + result["closed"])
        return result

    def test_empty_late_skipped_and_trailing_intervals(self):
        before = self.check(START - 1)
        self.assertEqual((before["status"], before["waiting"]), ("waiting", 864))
        self.assertIsNone(before["last_receipt"])
        self.assertIsNone(before["last"])
        self.assertFalse(before["stale"])
        self.assertEqual(self.check()["current"], 1)
        self.assertTrue(self.check(START + 61)["stale"])
        self.assertEqual(self.check(START + 299)["gaps"], 0)
        self.assertEqual(self.check(START + 300)["gaps"], 1)
        self.now += 301
        self.assertTrue(self.journal.pulse())
        self.assertFalse(self.journal.pulse())
        self.assertFalse(self.check(self.now + 360)["stale"])
        self.assertTrue(self.check(self.now + 361)["stale"])
        self.now += 900
        self.journal.pulse()
        current = self.check()
        self.assertEqual((current["observed"], current["gaps"], current["last"]), (2, 3, self.now))
        self.assertEqual(current["ocean_checkpoint"], self.journal.state["ocean"]["checkpoint_sha"])
        self.assertEqual(current["gap_ranges"], [dict(first_slot=0, last_slot=0),
                                                  dict(first_slot=2, last_slot=3)])
        overdue = self.check(END + 60)
        self.assertEqual((overdue["status"], overdue["gaps"]), ("closed", 862))
        self.assertFalse(overdue["closed"])
        self.assertTrue(overdue["stale"])
        self.now = END + 65
        self.journal.pulse()
        closed = self.check()
        self.assertTrue(closed["closed"])
        self.assertFalse(closed["stale"])
        self.assertEqual(closed["closed_at"], self.now)
        self.assertEqual(closed["last"], current["last"])
        self.assertEqual(closed["gaps"], 862)
        with self.assertRaises(ValueError):
            report.verify(self.path, now=END)

    def test_all_slots_and_reference_checkpoint(self):
        for slot in range(ocean.SLOTS):
            self.now = START + slot * ocean.SLOT_SECONDS
            self.assertTrue(self.journal.pulse())
        self.now = END
        self.journal.pulse()
        full = self.check()
        self.assertEqual((full["observed"], full["gaps"], full["closed"]), (864, 0, True))
        self.assertEqual(full["ocean_checkpoint"], "414dc1067dd85952")
        self.assertEqual(full["roles"]["resident"]["receipts"], 0)

    def test_roles_returns_and_untracked_views(self):
        self.act("Moss", "withdraw")
        self.act("Reed", "join")
        self.enter("Reed")
        self.journal.view("Reed")
        self.journal.view("Reed")
        self.act("Reed", "visit", room=pilot.LOBBY)
        address = names.address(self.journal.state["book"], voyage.N3)
        self.act("Reed", "visit", room=address)
        self.play("Reed", "Survey local wildlife")
        self.act("Reed", "withdraw")
        self.act("Finch", "join")
        self.enter("Finch")
        self.play("Finch", PLANT)
        self.act(pilot.ADMIN, "take")
        self.act(pilot.ADMIN, "stand")
        summary = self.check()
        self.assertIsNone(summary["menu_views"])
        people = summary["roles"]["resident"]
        self.assertEqual((people["joins"], people["withdrawn"]), (1, 2))
        self.assertEqual((people["seats"], people["pending"], people["enrolled"]), (2, 0, 0))
        self.assertEqual((people["declined_before_join"], people["left_after_join"]), (1, 1))
        self.assertEqual((people["unique_entrants"], people["visits"]), (1, 3))
        self.assertEqual((people["returned"], people["return_visits"]), (1, 1))
        self.assertEqual((people["actions"], people["island_return_visits"]), (1, 1))
        self.assertEqual(summary["roles"]["visitor"]["actions"], 1)
        self.assertEqual(summary["roles"]["operator"]["operations"], {"take": 1, "stand": 1})

    def test_discovery_requires_exact_id_on_entry_and_inspection(self):
        for actor in ("Reed", "Moss", "Finch"):
            self.act(actor, "join")
        self.enter("Reed")
        self.play("Reed", PLANT)
        self.play("Reed", "Inspect beacon #1")  # self
        self.enter("Moss")
        self.play("Reed", PLANT)  # #3, after Moss's entry
        self.play("Moss", "Inspect beacon #3")
        self.enter("Finch")
        self.play("Finch", "Inspect beacon #1")  # guest
        self.assertEqual(self.check()["resident_visits"]["any_other_author"]["discovery_visits"], 0)
        self.play("Moss", "Inspect beacon #1")
        self.play("Moss", "Inspect beacon #1")
        self.act("Moss", "exit")
        self.enter("Moss")
        self.play("Moss", "Inspect beacon #1")
        self.play("Moss", "Inspect beacon #3")
        self.act("Moss", "exit")
        self.enter("Moss")
        self.act("Reed", "exit")
        self.enter("Reed")  # both windows end during this visit
        self.play("Moss", "Inspect beacon #3")
        tally = self.check()["resident_visits"]["other_resident_author"]
        self.assertEqual(tally, dict(eligible_visits=3, discovery_visits=2, unique_inspectors=1,
                                     distinct_beacons_inspected=2, sample_visits=0))

    def test_forms_are_separate_receipts_without_room_activity_or_disclosure(self):
        self.act("Moss", "join")
        self.enter("Moss")
        self.act("Moss", "favorite", form="comet")
        self.act("Moss", "shift", form="owl")
        self.act("Moss", "hide-form")
        summary = self.check()
        counts = summary["roles"]["resident"]
        self.assertEqual(counts["operations"], {"join": 1, "visit": 1, "favorite": 1,
                                                "shift": 1, "hide-form": 1})
        self.assertEqual((counts["visits"], counts["actions"], counts["island_events"]), (1, 0, {"entry": 1}))
        for private in ("Moss", "comet", "owl"):
            self.assertNotIn(private, json.dumps(summary))

    def test_sampling_is_separate_and_does_not_identify_a_beacon(self):
        for actor in ("Finch", "Moss"):
            self.act(actor, "join")
        self.enter("Finch")
        self.play("Finch", PLANT)
        self.play("Finch", PLANT)
        self.enter("Moss")
        self.play("Moss", "Descend to Subtropical Coral Reef")
        self.play("Moss", "Descend to East Pacific Rise Vents")
        self.play("Moss", SAMPLE)
        self.play("Moss", SAMPLE)
        self.act("Moss", "exit")
        self.enter("Moss")
        self.play("Moss", "Inspect beacon #1")
        summary = self.check()
        visits = summary["resident_visits"]["any_other_author"]
        self.assertEqual((visits["eligible_visits"], visits["sample_visits"]), (2, 1))
        self.assertEqual(visits["discovery_visits"], 1)
        self.assertEqual(summary["resident_visits"]["other_resident_author"]["eligible_visits"], 0)
        self.assertEqual(summary["roles"]["resident"]["island_events"]["sample"], 2)

    def test_evicted_beacon_does_not_transfer_to_a_new_plant(self):
        for actor in ("Moss", "Reed"):
            self.act(actor, "join")
        self.enter("Moss")
        self.play("Moss", PLANT)
        self.enter("Reed")
        for _ in range(6):
            self.play("Moss", PLANT)  # the first beacon falls off the local list
        self.play("Reed", "Inspect beacon #7")
        self.play("Reed", "Descend to Subtropical Coral Reef")
        self.play("Reed", "Descend to East Pacific Rise Vents")
        self.play("Reed", SAMPLE)
        visits = self.check()["resident_visits"]["other_resident_author"]
        self.assertEqual(visits["eligible_visits"], 1)
        self.assertEqual((visits["discovery_visits"], visits["sample_visits"]), (0, 0))

    def test_concurrent_append_is_outside_verified_prefix(self):
        self.journal.pulse()
        first = self.check()
        original = report._prefix

        def append(journal):
            self.act("Moss", "join")  # committed between replay and reduction
            return original(journal)

        with patch.object(report, "_prefix", append):
            self.assertEqual(report.verify(str(self.path), now=self.now), first)
        self.assertEqual(self.check()["roles"]["resident"]["joins"], 1)

    def test_damaged_receipt_fails_replay_and_prefix_check(self):
        self.journal.pulse()
        with closing(ledger.connect(self.path, "rw")) as db, db:
            db.execute("UPDATE receipts SET effect='[]'")
        with self.assertRaises(ValueError):
            self.check()
        with self.assertRaises(ValueError):
            list(report._prefix(self.journal))

    def test_csv_private_exclusive_and_no_pulse_inference(self):
        self.act("Reed", "join")
        self.enter("Reed")
        self.play("Reed", PLANT, "Never include this in an export")
        self.now += 307
        self.journal.pulse()
        dest = self.path.with_suffix(".csv")
        argv = ["report", str(self.path), "--csv", str(dest)]
        stdout = io.StringIO()
        with patch("sys.argv", argv), redirect_stdout(stdout):
            report.main()
        self.assertEqual(json.loads(stdout.getvalue())["head"], self.journal.head)
        self.assertFalse(dest.stat().st_mode & 0o077)
        data = dest.read_text(encoding="utf-8")
        for private in ("Reed", "Moss", "Finch", "Never include", "trial-"):
            self.assertNotIn(private, data + stdout.getvalue())
        rows = list(csv.DictReader(io.StringIO(data)))
        self.assertEqual(len(rows), 864)
        self.assertEqual((rows[0]["status"], rows[0]["resident_actions"]), ("gap", "1"))
        self.assertEqual((rows[1]["status"], rows[1]["pulse_at"]), ("observed", str(self.now)))
        with patch("sys.argv", argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            report.main()
        self.assertEqual(dest.read_text(encoding="utf-8"), data)


if __name__ == "__main__":
    unittest.main()
