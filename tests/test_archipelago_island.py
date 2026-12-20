"""Exercise the N3 room with synthetic aliases and a JSON restart between moves."""

from copy import deepcopy
import json
from pathlib import Path
import unittest

from wayfarer.archipelago import island


REEF = "Descend to Subtropical Coral Reef"
VENTS = "Descend to East Pacific Rise Vents"
SAMPLE = "Sample hydrothermal plume"
PLANT = "Plant a spore beacon"
NOTE = "Leave a field note"
SURVEY = "Survey local wildlife"


class IslandsBiosphere(unittest.TestCase):
    def setUp(self):
        self.state = island.fresh(2)

    def play(self, actor, choice=None, words=""):
        before = deepcopy(self.state)
        if choice is None:
            after = island.on_entry(self.state, actor)
        else:
            self.assertIn(choice, island.options(self.state, actor))
            after = island.apply(self.state, choice, words, actor)
        self.assertEqual(self.state, before)
        self.assertIsNot(after, self.state)
        self.state = json.loads(json.dumps(after, sort_keys=True, allow_nan=False))
        self.assertEqual(self.state, after)
        return self.state["last_event"]

    def refuse(self, actor, choice, words=""):
        before = deepcopy(self.state)
        with self.assertRaises(ValueError):
            island.apply(self.state, choice, words, actor)
        self.assertEqual(self.state, before)

    def test_elected_center_and_one_step_vertical_travel(self):
        atlas = Path(__file__).resolve().parents[1] / "wayfarer/geography/atlas.json"
        globe = json.loads(atlas.read_text(encoding="utf-8"))
        self.assertEqual(island.PLACE, dict(networkId=globe["networkId"], node="N3",
                                            xMetres=0, zMetres=0))
        n3 = next(node for node in globe["nodes"] if node["id"] == "N3")
        self.assertEqual(n3["surface"], "ocean")
        self.assertEqual(n3["relief"]["centerElevationMetres"], -3486)
        self.refuse("Ash", VENTS)
        self.refuse("Ash", SAMPLE)
        for action, height in (
                (None, 0), ("Ascend to Volcanic Jungle", 12),
                ("Ascend to Sky Atoll Canopy", 45), ("Descend to Volcanic Jungle", 12),
                ("Descend to Tidal Beach Lagoon", 0), (REEF, -24), (VENTS, -3486),
                ("Ascend to Subtropical Coral Reef", -24), ("Ascend to Tidal Beach Lagoon", 0)):
            self.play("Ash", action)
            view = island.exhibit(self.state, "Ash")
            self.assertEqual(view["elevation_m"], height)
            self.assertIn(f"{height:+d} m", view["caption"])
            self.assertEqual(SAMPLE in island.options(self.state, "Ash"), height == -3486)

    def test_independent_visits_and_shared_game(self):
        self.assertEqual(self.state["weather"], "monsoon_squall")
        self.play("Ash")
        self.play("Ash", REEF)
        self.assertEqual(self.state["weather"], "calm_upwelling")
        self.play("Ash", PLANT, "Kelp on the ledge")
        self.assertEqual(self.state["vitality"], 94)
        self.assertEqual(self.play("Birch")["eligible_ids"], [2])
        self.assertEqual(self.state["turn"], 2)
        self.assertEqual(self.state["weather"], "trade_breeze")
        self.refuse("Birch", "Inspect beacon #2")
        self.refuse("Birch", "Inspect active beacons")
        self.refuse("Birch", VENTS)
        self.play("Birch", REEF)
        self.play("Birch", VENTS)
        sample = self.play("Birch", SAMPLE)
        self.assertEqual(sample["kind"], "sample")
        self.assertEqual(sample["eligible_ids"], [2])
        self.assertNotIn("beacon_id", sample)
        self.assertEqual(self.state["positions"], {"Ash": "coral_reef", "Birch": "abyssal_vents"})
        self.assertEqual(self.state["species_logged"], 7)
        self.assertEqual(self.state["vitality"], 96)
        self.play("Ash", SURVEY)
        self.play("Ash", "Tend habitat health")
        self.assertEqual(self.state["species_logged"], 8)
        self.assertEqual(self.state["vitality"], 100)
        self.play("Birch")
        self.assertEqual(self.state["positions"], {"Ash": "coral_reef", "Birch": "beach_lagoon"})

    def test_exact_local_inspection_and_separate_return_windows(self):
        self.play("Ash")
        self.play("Ash", PLANT, "First")
        self.play("Ash", PLANT, "Second")
        self.assertEqual(self.play("Birch")["eligible_ids"], [1, 2])
        self.play("Birch", PLANT, "Third")
        self.assertEqual(self.play("Cedar")["eligible_ids"], [1, 2, 3])
        view = island.exhibit(self.state, "Cedar")
        self.assertNotIn("First", str(view))
        self.assertEqual(view["beacons"][0], {"id": 1, "by": "Ash"})
        event = self.play("Cedar", "Inspect beacon #1")
        self.assertEqual(event["beacon_id"], 1)
        self.assertEqual(event["eligible_ids"], [1, 2, 3])
        view = island.exhibit(self.state, "Cedar")
        self.assertIn("First", view["caption"])
        self.assertNotIn("Second", str(view))
        self.assertIsNone(island.exhibit(self.state, "Birch")["inspection"])
        view["inspection"]["tag"] = "Changed"
        self.assertEqual(self.state["beacons"][0]["tag"], "First")
        self.assertEqual(self.play("Ash", "Inspect beacon #1")["eligible_ids"], [3])
        self.assertEqual(self.play("Ash")["returned_ids"], [1, 2])
        self.assertEqual(self.play("Ash")["returned_ids"], [])
        self.assertEqual(self.play("Cedar", "Inspect beacon #1")["eligible_ids"], [3])
        self.play("Ash", PLANT, "Fresh")
        self.assertEqual(self.play("Cedar")["eligible_ids"], [3, self.state["turn"]])
        self.assertEqual(self.play("Birch")["returned_ids"], [3])

    def test_only_explicit_public_writing_and_detached_notes(self):
        for choice in (REEF, SURVEY, "Tend habitat health"):
            self.refuse("Ash", choice, "Draft")
        for words in (None, [], 5, "x" * 241, "a\nb", "a\x00b", "\ud800"):
            self.refuse("Ash", NOTE, words)
            self.refuse("Ash", PLANT, words)
        for words in ("", " ", "-"):
            self.refuse("Ash", NOTE, words)
        self.play("Ash", PLANT, "-")
        self.assertEqual(self.state["notes"], [])
        self.refuse("Ash", "Inspect beacon #1", "Draft")
        self.play("Ash", REEF)
        self.play("Ash", NOTE, "  White coral  ")
        self.play("Birch")
        self.assertNotIn("White coral", str(island.exhibit(self.state, "Birch")))
        self.play("Birch", REEF)
        view = island.exhibit(self.state, "Birch")
        self.assertIn("White coral", view["caption"])
        view["notes"][0]["text"] = "New"
        self.assertEqual(self.state["notes"][0]["text"], "White coral")

    def test_inspection_survives_interleaving_until_next_own_action(self):
        self.play("Ash")
        self.play("Ash", PLANT, "Small shoal")
        self.play("Birch")
        self.play("Birch", "Inspect beacon #1")
        self.play("Ash", SURVEY)
        self.play("Cedar")
        view = island.exhibit(self.state, "Birch")
        self.assertIn("#1 Ash", view["caption"])
        self.assertEqual(view["inspection"]["tag"], "Small shoal")
        self.play("Birch", REEF)
        self.assertNotIn("Small shoal", str(island.exhibit(self.state, "Birch")))
        self.play("Birch", "Ascend to Tidal Beach Lagoon")
        self.assertIsNone(island.exhibit(self.state, "Birch")["inspection"])
        self.play("Birch", "Inspect beacon #1")
        self.play("Birch")
        self.assertIsNone(island.exhibit(self.state, "Birch")["inspection"])

    def test_replay_across_restart_and_caption_bound(self):
        actor = "A" * 32
        self.state = island.fresh(-7)
        self.state["turn"] = island.MAX_TURN - 100
        replay = deepcopy(self.state)
        commands = []
        for move in ("Ascend to Volcanic Jungle", "Ascend to Sky Atoll Canopy",
                     "Descend to Volcanic Jungle", "Descend to Tidal Beach Lagoon",
                     REEF, VENTS):
            commands.extend([(move, ""), (PLANT, "b" * 240)])
        commands.extend([(PLANT, "c" * 240)] * 5)
        commands.append((f"Inspect beacon #{self.state['turn'] + len(commands)}", ""))
        for move, text in commands:
            self.play(actor, move, text)
            replay = island.apply(replay, move, text, actor)
            self.assertEqual(self.state, replay)
            self.assertEqual(island.options(self.state, actor), island.options(replay, actor))
            view = island.exhibit(self.state, actor)
            self.assertEqual(view, island.exhibit(replay, actor))
            self.assertLess(len(view["caption"]), 850)
        self.assertIn("c" * 240, view["caption"])

    def test_retention_and_menu_never_hide_an_active_local_beacon(self):
        for zone_move in (None, REEF, VENTS):
            self.play("Ash", zone_move)
            for _ in range(7):
                self.play("Ash", PLANT, "a" * 240)
                self.play("Ash", NOTE, "b" * 240)
            menu = island.options(self.state, "Ash")
            self.assertEqual(len(menu), len(set(menu)))
            self.assertEqual(len(menu), 12)
            self.assertTrue(all("line" not in m.lower() and not m.startswith("Ring ")
                                and len(m) <= 120 for m in menu))
            local = island.exhibit(self.state, "Ash")["beacons"]
            self.assertEqual(len(local), 6)
            self.assertEqual(menu[-6:], [f"Inspect beacon #{b['id']}" for b in local])
        self.assertEqual(len(self.state["beacons"]), 12)
        self.assertEqual(len(self.state["notes"]), 12)
        self.refuse("Ash", "Inspect beacon #31")
        self.play("Ash")
        self.refuse("Ash", "Inspect beacon #1")
        self.refuse("Ash", "Inspect beacon #3")

    def test_alias_seed_and_counter_bounds(self):
        for seed in (True, None, [], 5.5, "2"):
            with self.assertRaises(ValueError):
                island.fresh(seed)
        for actor in ("", "1", "bad alias", "É", "a" * 33, None, []):
            with self.assertRaises(ValueError):
                island.on_entry(self.state, actor)
            self.refuse(actor, PLANT)
        for bad in (None, [], "Plant a spore beacon ", {}):
            self.refuse("Ash", bad)
        self.state.update(turn=island.MAX_TURN - 1, species_logged=999, vitality=100)
        self.play("Ash", SURVEY)
        self.assertEqual((self.state["species_logged"], self.state["vitality"]), (999, 100))
        self.refuse("Ash", SURVEY)
        for i in range(island.MAX_VISITORS - 1):
            self.state = island.on_entry(self.state, f"Seat-{i}")
        with self.assertRaises(ValueError):
            island.on_entry(self.state, "Fern")
        self.play("Ash")
