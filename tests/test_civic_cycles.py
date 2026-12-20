"""Exercise the public cycle commands and resident views without a live world."""
from copy import deepcopy
import json
import unittest

from wayfarer.civic import cycles


MEMBERS = {"Ash": "OW_001_01", "Birch": "OW_001_01", "Cedar": "OW_001_02"}
OPEN = {"op": "cycle", "scope": "OW_001_01", "title": "What moves the buoy?"}
BLOCK = {"op": "block", "cycle": 1, "title": "Observe the water"}
BRICK = {"op": "brick", "block": 2, "title": "Tide", "evidence": "Log 9, high water"}
REVIEW = {"op": "review", "brick": 3, "verdict": "revise", "reason": "Check wind too."}
CLOSE = {"op": "close", "cycle": 1}


class ResidentCycles(unittest.TestCase):
    def setUp(self):
        self.state = cycles.fresh()

    def apply(self, seq, command, actor="Ash"):
        cycles.change(self.state, actor, command, MEMBERS, seq)

    def refuse(self, seq, command, actor="Ash", members=MEMBERS):
        before = deepcopy(self.state)
        with self.assertRaises(ValueError):
            cycles.change(self.state, actor, command, members, seq)
        self.assertEqual(self.state, before)

    def proposal(self):
        self.apply(1, OPEN)
        self.apply(2, BLOCK, "Birch")
        self.apply(3, BRICK)

    def test_revision_preserves_the_first_attempt_and_replays_exactly(self):
        events = [
            (1, OPEN, "Ash"),
            (2, BLOCK, "Birch"),
            (3, BRICK, "Ash"),
            (5, REVIEW, "Birch"),
            (8, dict(BRICK, title="Wind and tide", evidence="Log 12, still air"), "Birch"),
            (9, dict(REVIEW, brick=8, verdict="accept", reason="Both readings agree."), "Ash"),
            (10, CLOSE, "Birch"),
        ]
        for event in events:
            self.apply(*event)
        snapshot = cycles.view(self.state, "Ash", MEMBERS)
        self.assertEqual(snapshot, [{
            "id": 1, "title": OPEN["title"], "scope": OPEN["scope"], "status": "closed",
            "blocks": [{"id": 2, "title": BLOCK["title"], "bricks": [
                {"id": 3, "title": "Tide", "author": "Ash", "status": "revise",
                 "evidence": "Log 9, high water", "reason": REVIEW["reason"]},
                {"id": 8, "title": "Wind and tide", "author": "Birch", "status": "accepted",
                 "evidence": "Log 12, still air", "reason": "Both readings agree."},
            ]}],
        }])
        saved = json.loads(json.dumps(self.state))
        self.state = cycles.fresh()
        for event in events:
            self.apply(*event)
        self.assertEqual(self.state, saved)
        snapshot[0]["blocks"][0]["bricks"].clear()
        self.assertEqual(self.state, saved)
        for command in (BLOCK, BRICK, REVIEW, CLOSE):
            self.refuse(11, command)

    def test_home_scope_is_private_and_common_scope_crosses_homes(self):
        self.proposal()
        self.assertEqual(cycles.view(self.state, "Cedar", MEMBERS), [])
        for command in (OPEN, BLOCK, BRICK, REVIEW, CLOSE):
            self.refuse(4, command, "Cedar")
        self.apply(4, dict(OPEN, scope="OW_001"), "Cedar")
        self.apply(5, dict(BLOCK, cycle=4))
        self.apply(6, dict(BRICK, block=5), "Birch")
        self.apply(7, dict(REVIEW, brick=6), "Cedar")
        self.apply(8, dict(CLOSE, cycle=4))
        self.assertEqual([c["id"] for c in cycles.view(self.state, "Cedar", MEMBERS)], [4])
        self.assertEqual([c["id"] for c in cycles.view(self.state, "Ash", MEMBERS)], [1, 4])
        self.assertEqual(cycles.view(self.state, "Ash", {}), [])
        self.refuse(9, BLOCK, members={})

    def test_only_a_peer_can_review_and_all_bricks_need_a_review(self):
        self.apply(1, OPEN)
        self.refuse(2, CLOSE)
        self.apply(2, BLOCK)
        self.refuse(3, CLOSE)
        self.apply(3, BRICK)
        self.refuse(4, REVIEW)
        self.refuse(4, CLOSE)
        self.apply(4, REVIEW, "Birch")
        self.refuse(5, dict(REVIEW, verdict="accept"), "Birch")
        self.apply(5, BRICK)
        self.refuse(6, CLOSE)
        self.apply(6, dict(REVIEW, brick=5), "Birch")
        self.apply(7, CLOSE)
        self.assertEqual(cycles.view(self.state, "Birch", MEMBERS)[0]["status"], "closed")

    def test_visitors_and_admin_get_no_access_even_to_the_common_scope(self):
        self.apply(1, dict(OPEN, scope="OW_001"))
        roster = dict(MEMBERS, ADMIN="OW_001_01", Visitor="OW_001_02", Wrong="OW_002_01")
        for actor in ("ADMIN", "Visitor", "Stranger", "Wrong", None, []):
            self.assertEqual(cycles.view(self.state, actor, roster), [])
            self.refuse(2, BLOCK, actor, roster)

    def test_boundary_addresses_and_zero_sequence(self):
        for home in ("OW_001", "OW_001_00", "OW_001_13", "OW_001_01_0001", []):
            self.refuse(0, dict(OPEN, scope="OW_001"), members={"Ash": home})
        roster = {"Ash": "OW_001_12"}
        cycles.change(self.state, "Ash", dict(OPEN, scope="OW_001_12"), roster, 0)
        self.assertEqual(cycles.view(self.state, "Ash", roster)[0]["id"], 0)
        self.refuse(1, dict(BLOCK, cycle=False), members=roster)

    def test_malformed_or_replayed_commands_are_atomic(self):
        self.proposal()
        for seq in (True, -1, 1, 3, 4.0, "4", None):
            self.refuse(seq, BLOCK)
        for command in (None, [], {}, {"op": []}, {"op": "publish"},
                        dict(OPEN, title=" \t"), dict(OPEN, scope="OW_001_1"),
                        dict(OPEN, title="\ud800"), dict(BRICK, evidence="\n"),
                        dict(BRICK, evidence=1), dict(REVIEW, verdict="accepted"),
                        dict(REVIEW, verdict=[]), dict(REVIEW, reason=False),
                        dict(CLOSE, cycle=True), dict(BRICK, block=1)):
            self.refuse(4, command, "Birch")
        for command in (OPEN, BLOCK, BRICK, REVIEW, CLOSE):
            self.refuse(4, dict(command, actor="Birch"), "Birch")
            for field in command:
                missing = command.copy()
                del missing[field]
                self.refuse(4, missing, "Birch")
        for key, command in (("cycle", BLOCK), ("block", BRICK), ("brick", REVIEW)):
            for bad_id in (True, -1, 1.0, "1", None, [], 99):
                self.refuse(4, dict(command, **{key: bad_id}), "Birch")

    def test_evidence_remains_text(self):
        self.apply(1, OPEN)
        self.apply(2, BLOCK)
        evidence = "raise AssertionError('evidence was executed')"
        self.apply(3, dict(BRICK, evidence=evidence))
        block = cycles.view(self.state, "Birch", MEMBERS)[0]["blocks"][0]
        self.assertEqual(block["bricks"][0]["evidence"], evidence)
        self.assertEqual(block["bricks"][0]["status"], "pending")
