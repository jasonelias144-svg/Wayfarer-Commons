"""Stable room addresses and consent at each level of the naming council."""

from copy import deepcopy
import json
import unittest

from wayfarer.civic import names


ROOT = "OW_001"
COMMONS, OTHER = "OW_001_01", "OW_001_12"
LOBBY, HALL = COMMONS + "_0000", OTHER + "_9999"
LABELS = {
    ROOT: "Ur-World", COMMONS: "Wayfarer Commons", LOBBY: "Commons Lobby",
    OTHER: "West", HALL: "Hall",
}
ORIGINAL = "OW_001_01_0000_Ur-World_Wayfarer-Commons_Commons-Lobby"


def propose(target, title):
    return {"op": "propose", "target": target, "title": title}


def vote(number, choice="yes"):
    return {"op": "vote", "proposal": number, "vote": choice}


class CivicNames(unittest.TestCase):
    def setUp(self):
        self.state = names.fresh(LABELS)
        self.members = {"reed": COMMONS, "fern": COMMONS, "oak": OTHER}

    def act(self, actor, command, seq=None):
        if seq is None:
            seq = self.state["name_seq"] + 1
        names.change(self.state, actor, command, self.members, seq)

    def refuse(self, actor, command, seq=None):
        before = deepcopy(self.state)
        with self.assertRaises(ValueError):
            self.act(actor, command, seq)
        self.assertEqual(self.state, before)

    def test_initial_registry_and_exact_lookup(self):
        self.assertEqual(names.address(self.state, LOBBY), ORIGINAL)
        self.assertEqual(names.resolve(self.state, ORIGINAL), LOBBY)
        self.assertEqual(names.resolve(self.state, LOBBY), LOBBY)
        self.assertEqual(names.address(self.state, HALL), HALL + "_Ur-World_West_Hall")
        for bad in (ROOT, COMMONS, LOBBY + "_", ORIGINAL + " ", ORIGINAL.lower(),
                    HALL + ORIGINAL[len(LOBBY):], COMMONS + "_0001", None, []):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                names.resolve(self.state, bad)
        for bad in (COMMONS, ORIGINAL, COMMONS + "_0001", None, []):
            with self.assertRaises(ValueError):
                names.address(self.state, bad)

    def test_only_real_address_history_survives_nested_renames(self):
        # The two motions are open at the same time. Only adoption changes a link.
        self.act("reed", propose(LOBBY, "East Door"), 10)
        self.act("fern", propose(COMMONS, "New Commons"), 11)
        self.act("reed", vote(11))
        self.act("fern", vote(11))
        second = names.address(self.state, LOBBY)
        self.act("reed", vote(10))
        self.act("fern", vote(10))
        third = names.address(self.state, LOBBY)
        self.act("oak", propose(ROOT, "Shared World"), 20)
        for resident in self.members:
            self.act(resident, vote(20))
        fourth = LOBBY + "_Shared-World_New-Commons_East-Door"
        self.assertEqual(names.address(self.state, LOBBY), fourth)
        self.assertEqual(names.address(self.state, HALL), HALL + "_Shared-World_West_Hall")
        restored = json.loads(json.dumps(self.state))
        for link in (ORIGINAL, second, third, fourth):
            self.assertEqual(names.resolve(restored, link), LOBBY)
        for forged in (LOBBY + "_Ur-World_Wayfarer-Commons_East-Door",
                       LOBBY + "_Shared-World_New-Commons_Commons-Lobby"):
            with self.assertRaises(ValueError):
                names.resolve(restored, forged)
        self.assertEqual(LABELS[LOBBY], "Commons Lobby")

    def test_explicit_unanimity_includes_the_proposer(self):
        self.act("reed", propose(ROOT, "Shared World"), 1)
        motion = self.state["proposals"][0]
        self.assertEqual(motion["electorate"], ["fern", "oak", "reed"])
        self.assertEqual(motion["votes"], {})
        self.act("fern", vote(1))
        self.act("oak", vote(1))
        self.refuse("fern", vote(1, "no"))
        self.refuse("reed", propose(ROOT, "Other Name"))
        self.assertEqual(motion["status"], "open")
        self.assertEqual(names.address(self.state, LOBBY), ORIGINAL)
        self.act("reed", vote(1))
        self.assertEqual(motion["status"], "adopted")
        self.refuse("reed", vote(1))

    def test_local_voice_and_one_person_council(self):
        for actor in ("visitor", "ADMIN", "oak"):
            for target in (COMMONS, LOBBY):
                self.refuse(actor, propose(target, "East Door"))
        self.act("oak", propose(HALL, "Hall of Maps"), 3)
        motion = self.state["proposals"][0]
        self.assertEqual(motion["electorate"], ["oak"])
        self.assertEqual(motion["status"], "open")
        for actor in ("fern", "visitor", "ADMIN"):
            self.refuse(actor, vote(3))
        self.act("oak", vote(3))
        self.assertEqual(motion["status"], "adopted")

    def test_no_and_abstention_close_without_erasing_the_record(self):
        for number, choice in ((1, "no"), (10, "abstain")):
            self.act("reed", propose(LOBBY, "Side Gate"), number)
            self.act("fern", vote(number, choice))
            self.refuse("reed", vote(number))
            motion = self.state["proposals"][-1]
            self.assertEqual(motion["status"], "declined")
            self.assertEqual(motion["votes"], {"fern": choice})
        self.assertEqual(names.address(self.state, LOBBY), ORIGINAL)
        self.assertEqual(len(self.state["proposals"]), 2)

    def test_move_expires_affected_local_councils_only(self):
        self.act("reed", propose(ROOT, "First World"), 1)
        self.act("reed", propose(LOBBY, "Side Gate"), 2)
        self.act("oak", propose(OTHER, "Other Shore"), 3)
        self.act("reed", vote(2))
        self.members["fern"] = OTHER
        names.reconcile(self.state, self.members)
        self.assertEqual([p["status"] for p in self.state["proposals"]],
                         ["open", "expired", "expired"])
        self.assertEqual(names.address(self.state, LOBBY), ORIGINAL)
        self.members["fern"] = COMMONS
        names.reconcile(self.state, self.members)
        self.refuse("fern", vote(2))
        self.act("reed", propose(LOBBY, "Side Gate"))
        self.assertEqual(self.state["proposals"][-1]["votes"], {})

    def test_outside_council_cannot_probe_a_local_ballot(self):
        self.act("reed", propose(LOBBY, "Cove"), 1)
        for number in (1, 99):
            with self.assertRaisesRegex(ValueError, "No such open proposal"):
                self.act("oak", vote(number))

    def test_changed_membership_cannot_ratify_a_stale_vote(self):
        self.act("reed", propose(ROOT, "First World"), 1)
        self.act("reed", vote(1))
        self.act("fern", vote(1))
        self.members["ash"] = OTHER
        self.refuse("oak", vote(1))
        names.reconcile(self.state, self.members)
        self.assertEqual(self.state["proposals"][0]["status"], "expired")
        self.act("reed", propose(COMMONS, "Our Town"), 10)
        self.act("reed", vote(10))
        del self.members["fern"]
        names.reconcile(self.state, self.members)
        self.assertEqual(self.state["proposals"][-1]["status"], "expired")
        self.assertEqual(self.state["labels"], LABELS)

    def test_new_rooms_inherit_only_real_names(self):
        self.act("reed", propose(COMMONS, "New Commons"), 1)
        self.act("reed", vote(1))
        self.act("fern", vote(1))
        self.act("reed", propose(COMMONS, "Our Town"), 4)
        self.act("reed", vote(4))
        previous = deepcopy(self.state["proposals"])
        room = COMMONS + "_0012"
        names.add_room(self.state, room, "Carillon")
        self.assertEqual(self.state["proposals"], previous)
        before = names.address(self.state, room)
        self.assertEqual(before, room + "_Ur-World_New-Commons_Carillon")
        with self.assertRaises(ValueError):
            names.resolve(self.state, room + "_Ur-World_Wayfarer-Commons_Carillon")
        self.act("fern", vote(4))
        self.assertEqual(names.resolve(self.state, before), room)
        self.assertEqual(names.address(self.state, room), room + "_Ur-World_Our-Town_Carillon")
        saved = deepcopy(self.state)
        for bad in (room, LOBBY, ROOT, "OW_001_02_0001", "OW_001_01_12", None):
            with self.assertRaises(ValueError):
                names.add_room(self.state, bad, "Other")
        with self.assertRaises(ValueError):
            names.add_room(self.state, COMMONS + "_0123", "Bad_Title")
        self.assertEqual(self.state, saved)

    def test_bad_input_is_atomic(self):
        for bad in (None, {}, {ROOT: "Root", LOBBY: "Orphan"}, {ROOT: "R", 3: "Bad"}):
            with self.assertRaises(ValueError):
                names.fresh(bad)
        for place in ("OW_002", "OW_001_00", "OW_001_13", "OW_001_1", "OW_001_01_00000",
                      "OW_001_01_００００", "OW_001_01_0000_X"):
            with self.assertRaises(ValueError):
                names.fresh({**LABELS, place: "X"})
        for title in ("", " ", " Side", "Bad_Name", "A/B", "A\nB", "Café", [], None):
            with self.assertRaises(ValueError):
                names.fresh({**LABELS, LOBBY: title})
            self.refuse("fern", propose(LOBBY, title))
        self.act("reed", propose(ROOT, "First World"), 1)
        for bad in (None, [], {}, {"op": "unknown"}, propose([], "Name"), vote(10),
                    vote(True), vote(1.0), vote(1, True), vote(1, "YES"),
                    {**vote(1), "actor": "oak"}, {**propose(COMMONS, "Land"), "votes": {}}):
            self.refuse("fern", bad)
        for seq in (1, 0, True, "2"):
            self.refuse("fern", vote(1), seq)
        self.members["fern"] = "OW_001_13"
        self.refuse("fern", vote(1))
