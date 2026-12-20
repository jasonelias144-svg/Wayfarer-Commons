"""Integration, interruption, invitation and clock checks on disposable local editions."""

from contextlib import closing
from pathlib import Path
import json
import os
import signal
import tempfile
import unittest
from unittest.mock import patch

from . import host, ledger, ocean, recovery, report, voyage
from ..civic import pilot

BASE = 1900000000


class EditionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dir, self.dest = self.root / "host", self.root / "copies"
        self.dest.mkdir(mode=0o700)
        self.path = self.dir / ledger.DB
        self.plan = recovery.initialize(self.dir, pilot.DEFAULT, BASE, mode="rehearsal")
        self.now = BASE
        self.open()

    def open(self):
        self.j = ledger.Journal(self.path, rehearsal_clock=lambda: self.now)

    def do(self, alias, op, **fields):
        return self.j.act(alias, self.j.rev, f"k{self.j.rev}", dict(op=op, **fields))

    def enable_retreat(self):
        self.dir = self.root / "scoped"
        self.path = self.dir / ledger.DB
        roster = dict(pilot.DEFAULT, visitors=["Finch", "Silver-Tide"], retreat="Finch")
        self.plan = recovery.initialize(self.dir, roster, BASE, mode="rehearsal")
        self.open()

    def test_retreat_needs_one_assigned_visitor_and_cannot_be_claimed(self):
        for assignment in (None, [], ["Finch"], "Reed", pilot.ADMIN, "Unknown", "finch"):
            with self.assertRaises(ValueError):
                voyage.fresh(dict(pilot.DEFAULT, retreat=assignment), 17)
        self.do("Finch", "join")
        ordinary = self.do("Finch", "visit", room=voyage.N3)
        self.assertNotIn("retreat", ordinary["voyage"])
        with self.assertRaises(ValueError):
            self.do("Finch", "walk", to="home")
        self.enable_retreat()
        for alias in ("Silver-Tide", "Reed", pilot.ADMIN):
            if alias != pilot.ADMIN:
                self.do(alias, "join")
                self.do(alias, "visit", room=voyage.N3)
            view = self.do(alias, "shift", form="dolphin")
            self.assertNotIn("retreat", view["voyage"])
            for cmd in (dict(op="walk", to="home"), dict(op="walk", to="passage"),
                        dict(op="walk", to="home", retreat="Finch"),
                        dict(op="visit", room=voyage.N3 + "/Silver-Tide/1")):
                with self.assertRaises(ValueError):
                    self.j.act(alias, self.j.rev, "bad", cmd)

    def test_private_walk_replays_without_public_activity(self):
        self.enable_retreat()
        for alias in ("Reed", "Finch"):
            self.do(alias, "join")
            self.do(alias, "visit", room=voyage.N3)
            self.do(alias, "shift", form="dolphin")
        self.do("Reed", "say", text="At the lagoon")
        self.assertTrue(self.j.view("Reed")["place"]["forms"])
        with self.assertRaises(ValueError):
            self.do("Finch", "walk", to="passage")
        for target in ("home", "passage", "caverns"):
            view = self.do("Finch", "walk", to=target)
            retreat = view["voyage"]["retreat"]
            self.assertTrue(retreat["private"])
            self.assertEqual(retreat["place"], target)
            self.assertEqual(retreat["id"], voyage.N3 + "/Silver-Tide/1")
            for key in ("forms", "menu", "chat", "lines"):
                self.assertFalse(view["place"][key])
            for alias in ("Reed", "Silver-Tide", pilot.ADMIN):
                other = self.j.view(alias)
                for private in ("Finch", "retreat", "Silver Tide", "passage", "caverns"):
                    self.assertNotIn(private, json.dumps(other))
        for cmd in (dict(op="say", text="Outside"), dict(op="walk", to="home"),
                    dict(op="participate", choice="Survey local wildlife", text="")):
            with self.assertRaises(ValueError):
                self.j.act("Finch", self.j.rev, "bad", cmd)
        self.do("Finch", "shift", form="fox")
        self.assertFalse(self.j.view("Reed")["place"]["forms"])
        saved = recovery.snapshot(self.dir, self.dest)
        copy = ledger.Journal(saved, rehearsal_clock=lambda: self.now)
        self.assertEqual(copy.view("Finch"), self.j.view("Finch"))
        for target in ("passage", "home", "jungle", "home", "beach_lagoon"):
            after = self.do("Finch", "walk", to=target)
            self.assertEqual(after["voyage"]["zone"], target)
        self.assertFalse(after["voyage"]["retreat"]["private"])
        self.assertEqual(after["place"]["chat"][0]["text"], "At the lagoon")
        self.assertEqual(self.j.view("Reed")["place"]["forms"], [dict(alias="Finch", form="fox")])
        summary = report.verify(self.path, now=self.now)
        visitor = summary["roles"]["visitor"]
        self.assertEqual(visitor["operations"]["walk"], 8)
        self.assertEqual((visitor["actions"], visitor["island_events"]), (0, {"entry": 1}))
        for private in ("Finch", "retreat", "Silver Tide", "passage", "caverns"):
            self.assertNotIn(private, json.dumps(summary))

    def test_private_walk_requires_a_connected_shore_and_allows_leave(self):
        self.enable_retreat()
        self.do("Finch", "join")
        with self.assertRaises(ValueError):
            self.do("Finch", "walk", to="home")
        self.do("Finch", "visit", room=voyage.N3)
        reef = self.do("Finch", "participate", choice="Descend to Subtropical Coral Reef", text="")
        self.assertNotIn("retreat", reef["voyage"])
        with self.assertRaises(ValueError):
            self.do("Finch", "walk", to="home")
        self.do("Finch", "participate", choice="Ascend to Tidal Beach Lagoon", text="")
        for op in ("exit", "visit", "withdraw"):
            self.do("Finch", "walk", to="home")
            self.do("Finch", "walk", to="passage")
            fields = dict(room=pilot.LOBBY) if op == "visit" else {}
            after = self.j.act("Finch", self.j.rev if fields else 0, op, dict(op=op, **fields))
            self.assertNotIn("retreat", after["voyage"])
            if op != "withdraw":
                entry = self.do("Finch", "visit", room=voyage.N3)
                self.assertEqual(entry["voyage"]["zone"], "beach_lagoon")
        self.open()
        with self.assertRaises(ValueError):
            self.do("Finch", "walk", to="home")

    def test_forms_require_an_open_seat_and_stop_at_withdrawal(self):
        for alias in ("Moss", "Finch"):
            self.assertNotIn("avatar", self.j.view(alias))
            with self.assertRaises(ValueError):
                self.do(alias, "shift", form="dolphin")
            self.do(alias, "join")
            self.do(alias, "shift", form="dolphin")
            self.do(alias, "visit", room=voyage.N3)
        self.assertTrue(self.j.view("Moss")["place"]["forms"])
        self.assertNotIn("avatar", self.do("Finch", "withdraw"))
        self.assertFalse(self.j.view("Moss")["place"]["forms"])
        with self.assertRaises(ValueError):
            self.do("Finch", "favorite", form="orchid")
        self.assertFalse(self.do(pilot.ADMIN, "shift", form="human")["avatar"]["visible"])
        self.now += voyage.SECONDS
        for alias in (pilot.ADMIN, "Moss"):
            self.assertNotIn("avatar", self.j.view(alias))
            with self.assertRaises(ValueError):
                self.do(alias, "shift", form="butterfly")

    def test_shift_respects_zone_and_preserves_reading_on_replay(self):
        for alias in ("Moss", "Reed"):
            self.do(alias, "join")
            self.do(alias, "visit", room=voyage.N3)
        self.do("Reed", "favorite", form="manta")
        self.do("Reed", "shift", form="leopard")
        self.assertEqual(self.j.view("Moss")["place"]["forms"], [dict(alias="Reed", form="leopard")])
        reef = "Descend to Subtropical Coral Reef"
        self.do("Moss", "participate", choice=reef, text="")
        self.assertFalse(self.j.view("Moss")["place"]["forms"])
        self.do("Moss", "participate", choice="Plant a spore beacon", text="Coral arches")
        self.do("Reed", "participate", choice=reef, text="")
        before = self.do("Reed", "participate", choice="Inspect beacon #2", text="")
        after = self.do("Reed", "shift", form="sea turtle")
        self.assertIn("Coral arches", after["place"]["caption"])
        self.assertEqual(before["place"], after["place"])
        self.assertEqual(before["voyage"], after["voyage"])
        self.assertEqual(after["avatar"]["main"], "manta")
        self.open()
        self.assertEqual(self.j.view("Reed"), after)
        self.assertEqual(self.j.view("Moss")["place"]["forms"], [dict(alias="Reed", form="sea turtle")])
        self.j.act("Reed", 0, "hide", {"op": "hide-form"})
        self.assertFalse(self.j.view("Moss")["place"]["forms"])

    def test_new_seat_can_find_beacon_after_reopen(self):
        a, b = "Reed", "Moss"
        self.do(a, "join")
        self.do(a, "visit", room=voyage.N3)
        self.do(a, "participate", choice="Descend to Subtropical Coral Reef", text="")
        self.do(a, "participate", choice="Plant a spore beacon", text="Three lines of light")
        self.do(a, "exit")
        self.open()
        self.do(b, "join")
        seen = self.do(b, "visit", room=voyage.N3)
        self.assertEqual(seen["voyage"]["zone"], "beach_lagoon")
        with self.assertRaises(ValueError):
            self.do(b, "participate", choice="Inspect beacon #2", text="")
        self.do(b, "participate", choice="Descend to Subtropical Coral Reef", text="")
        self.do(a, "visit", room=voyage.N3)
        self.assertEqual(self.j.view(a)["voyage"]["zone"], "beach_lagoon")
        seen = self.do(b, "participate", choice="Inspect beacon #2", text="")
        self.assertIn("Three lines of light", seen["place"]["caption"])

    def test_membership_and_boundaries(self):
        with self.assertRaises(ValueError):
            self.do("Moss", "visit", room=voyage.N3)
        self.do("Reed", "join")
        self.do("Reed", "visit", room=pilot.LOBBY)
        self.do("Reed", "propose", target=voyage.N3, title="First Reef")
        self.do("Moss", "join")
        self.assertEqual(self.j.view("Reed")["proposals"][0]["status"], "expired")
        self.do("Finch", "join")
        self.do("Finch", "visit", room=voyage.N3)
        for action in ["take", "found", "pulse", "close-window"]:
            with self.assertRaises(ValueError):
                self.do("Finch", action)
        with self.assertRaises(ValueError):
            self.do(voyage.CLOCK, "close-window")
        self.j.act("Finch", 0, "withdraw", {"op": "withdraw"})
        self.open()
        self.assertIsNone(self.j.view("Finch")["room"])
        with self.assertRaises(ValueError):
            self.do("Finch", "join")

    def test_no_backfill_or_extension(self):
        self.now = BASE - 1
        self.assertFalse(self.j.pulse())
        with self.assertRaises(ValueError):
            self.do("Reed", "join")
        self.now += 1
        self.assertTrue(self.j.pulse())
        self.assertFalse(self.j.pulse())
        self.now += 4 * 300
        with patch("time.time", return_value=self.now):
            self.assertTrue(host.status(self.path)["overdue"])
        self.open()
        self.assertTrue(self.j.pulse())
        self.assertEqual(self.j.state["sample"]["skipped_slots"], 3)
        self.assertEqual(self.j.view("Reed")["voyage"]["gaps"], 3)
        self.now = BASE + voyage.SECONDS
        with self.assertRaises(ValueError):
            self.do("Reed", "join")
        self.assertTrue(self.j.pulse())
        self.open()
        self.assertFalse(self.j.pulse())
        self.assertEqual(self.j.view("Reed")["voyage"]["gaps"], ocean.SLOTS - 2)
        self.assertEqual(self.j.rev, 3)

    def test_one_writer_one_effect(self):
        with recovery.lease(self.dir), self.assertRaises(RuntimeError), recovery.lease(self.dir):
            self.fail()
        old = self.j
        self.open()
        self.j.act("Reed", 0, "r", {"op": "join"})
        with self.assertRaises(pilot.Conflict):
            old.pulse()
        self.open()
        self.j.act("Reed", 0, "r", {"op": "join"})
        self.assertEqual(self.j.rev, 1)
        with self.assertRaises(pilot.Conflict):
            self.j.act("Reed", 1, "r", {"op": "withdraw"})
        with self.assertRaises(pilot.Conflict):
            self.j.act("Moss", 0, "s", {"op": "join"})

    def test_snapshot_mismatch_and_corruption(self):
        self.do("Reed", "join")
        saved = recovery.snapshot(self.dir, self.dest)
        self.do("Reed", "withdraw")
        with self.assertRaises(ValueError):
            recovery.restore(saved, self.dir / recovery.INVITES, self.root / "wrong", self.j.head)
        with saved.open("ab") as f:
            f.write(b"damaged")
        with self.assertRaises(ValueError):
            recovery.restore(saved, self.dir / recovery.INVITES, self.root / "damaged", self.j.head)
        with closing(ledger.connect(self.path, "rw")) as db, db:
            db.execute("DELETE FROM receipts WHERE seq=2")
        with self.assertRaises(ValueError):
            self.open()

    def test_wrong_edition_stops_before_writing(self):
        with self.assertRaises(RuntimeError):
            host.serve(self.dir, self.dest, 0, "another")
        self.open()
        self.assertEqual(self.j.rev, 0)
        self.assertFalse(list(self.dest.iterdir()))

    def test_sightings_need_a_current_reading(self):
        self.j.pulse()
        self.do("Reed", "join")
        self.do("Reed", "visit", room=voyage.N3)
        def play(choice):
            return self.do("Reed", "participate", choice=choice, text="")["place"]["caption"]
        play("Descend to Subtropical Coral Reef")
        play("Descend to East Pacific Rise Vents")
        first = play("Sample hydrothermal plume")
        self.assertIn("Fictional sighting, slot 0", first)
        self.assertIn("Amber flecks", first)
        self.open()
        self.assertEqual(self.j.view("Reed")["place"]["caption"], first)
        self.now += ocean.SLOT_SECONDS * 75
        self.assertNotIn("sighting", play("Sample hydrothermal plume"))
        self.j.pulse()
        second = play("Sample hydrothermal plume")
        self.assertIn("slot 75", second)
        self.assertNotEqual(first.split("white fan")[1], second.split("white fan")[1])

    def test_source_and_invitation_binding(self):
        with patch.object(ledger, "sources", return_value="different"), self.assertRaises(ValueError):
            self.open()
        data = self.dir / recovery.INVITES
        data.write_text('{"edition":"wrong","tokens":{}}')
        with self.assertRaises(ValueError):
            recovery.invitations(self.dir, self.plan)

    def test_bounded_room_chat_still_replays(self):
        self.do("Moss", "join")
        self.do("Moss", "visit", room=voyage.N3)
        for i in range(36):
            self.do("Moss", "say", text=str(i))
        self.open()
        view = self.j.view("Moss")
        self.assertEqual(self.j.rev, 38)
        self.assertEqual([m["text"] for m in view["place"]["chat"]], [str(i) for i in range(6, 36)])

    def test_storage_check_is_separate_from_rehearsal(self):
        with patch("shutil.disk_usage") as capacity:
            capacity.return_value.free = 10
            with self.assertRaises(ValueError):
                recovery.capacity(Path("/"))
        self.assertEqual(self.j.plan["mode"], "rehearsal")

    def test_garden_during_backup(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        self.do("Moss", "join")
        self.do("Moss", "visit", room=pilot.HOME + "_0002")
        for _ in range(2):
            self.do("Moss", "participate", choice="leave wild", text="")
        before = self.j.view("Moss")
        garden = pilot.office.rooms.garden.Garden
        tend = garden.tend
        start, resume = Event(), Event()

        def pause(*args):
            start.set()
            resume.wait(timeout=3)
            return tend(*args)

        with ThreadPoolExecutor(2) as pool, patch.object(garden, "tend", pause):
            saving = pool.submit(recovery.snapshot, self.dir, self.dest)
            try:
                self.assertTrue(start.wait(timeout=5))
                reading = pool.submit(self.j.view, "Moss")
            finally:
                resume.set()
            saving.result()
            self.assertEqual(before, reading.result())
        self.assertEqual(before, self.j.view("Moss"))

    def test_live_mode_blocks_time_override(self):
        path = self.root / "noservice"
        ledger.make(path, pilot.DEFAULT, BASE, mode="live")
        with self.assertRaises(ValueError):
            ledger.Journal(path, rehearsal_clock=lambda: BASE)

    @unittest.skipUnless(hasattr(os, "fork"), "requires POSIX")
    def test_kill_during_transaction(self):
        # Stop a child after insertion but before the commit. Keep the parent's
        # last acknowledged action and retry the lost request exactly once.
        self.do("Reed", "join")
        key = "before-commit"
        pid = os.fork()
        if pid == 0:
            try:
                with closing(ledger.connect(self.path, "rw")) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("UPDATE plan SET head='interrupted'")
                    db.execute("INSERT INTO receipts VALUES (2,?,?,?,'{}','{}','partial')",
                               (key, BASE, "Moss"))
                    os.kill(os.getpid(), signal.SIGKILL)
            finally:
                os._exit(42)
        self.assertEqual(os.waitpid(pid, 0)[1], signal.SIGKILL)
        # A hot journal may need a writable SQLite connection to roll it back.
        host.recover_sqlite(self.path)
        self.open()
        self.assertEqual(self.j.rev, 1)
        for _ in range(2):
            self.j.act("Moss", 1, key, {"op": "join"})
        self.open()
        self.assertEqual(self.j.rev, 2)


if __name__ == "__main__":
    unittest.main()
