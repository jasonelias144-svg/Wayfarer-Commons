"""Test N3 offline. Invoke as a module with the pinned Glion runner for a direct comparison."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

from wayfarer.archipelago import ocean


RUNNER_SHA = "8e3bccfead13665ba9866a787943c0bc2b46bdf1b13c70d8506458d75fa9772b"
COLUMNS = (
    "bin_index", "sim_minutes", "polyrhythm_phase", "sst_c", "vent_flux_mw",
    "wave_height_m", "vitality", "regenerative_surplus", "corrective_reachability",
    "handoff_fidelity", "safety_leaks", "checkpoint_sha", "telemetry_mode",
)
# Glion SQLite rows, then current speeds (available only from Glion's sampler).
REFERENCE = {
    17: ("ffd0a025e90c832d7994bf6e147c833b1f479d5b625517f418efaea1e5d6e1aa",
         "fbfd539aa910860511067a340d20001d0a2aa3ee61eacf7c60dd7a3fb7bfaef7"),
    104: ("44f0c92a506ddf630ee39e9cfce3d15cec591c8637be174e46eefafc2c5dc5a6",
          "47b57cec34b26643c0558e80d9d3de62c7a4c1e0d9a84fd2398a6f84b98dc330"),
}


def digest(values):
    return sha256(json.dumps(values, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class Ocean(unittest.TestCase):
    def test_all_rows_match_glion(self):
        self.assertEqual((ocean.SLOTS, ocean.SLOT_SECONDS), (864, 300))
        for seed, expected in REFERENCE.items():
            state = ocean.fresh(seed)
            rows, speeds = [], []
            for index in range(864):
                state, sample = ocean.step(state, index)
                rows.append([sample[key] for key in COLUMNS])
                speeds.append(sample["current_speed_ms"])
                self.assertEqual(sample["samples"], index + 1)
                self.assertEqual(sample["skipped_slots"], 0)
                self.assertEqual((sample["node"], sample["secondary_relay_node"]), ("N3", "N4"))
                self.assertEqual(sample["telemetry_mode"], "synthetic_n3")
                self.assertIsNone(sample["safety_leaks"])
            self.assertEqual((digest(rows), digest(speeds)), expected)
            self.assertEqual(sample["sim_minutes"], 4320)
            with self.assertRaises(ValueError):
                ocean.step(state, 864)

    def test_every_restart_matches_the_uninterrupted_path(self):
        expected = saved = ocean.fresh(17)
        for index in range(864):
            expected, reading = ocean.step(expected, index)
            saved, resumed = ocean.step(json.loads(json.dumps(saved)), index)
            self.assertEqual((saved, resumed), (expected, reading))
        self.assertEqual(saved["vitality"], 0.96924705574311)
        self.assertEqual(saved["checkpoint_sha"], "414dc1067dd85952")

    def test_step_has_no_side_effects_and_public_values_are_rounded(self):
        original = ocean.fresh(17)
        state, public = ocean.step(original, 0)
        self.assertEqual(original, ocean.fresh(17))
        self.assertEqual((state, public), ocean.step(original, 0))
        self.assertEqual(state["regenerative_surplus"], 0.3433008)
        self.assertEqual(public["regenerative_surplus"], 0.343301)
        self.assertNotIn("seed", public)
        public.clear()
        self.assertEqual(state, ocean.step(original, 0)[0])

    def test_gaps_skip_samples_and_freeze_the_metrics(self):
        start = ocean.fresh(17)
        first, opening = ocean.step(start, 4)
        self.assertEqual((opening["skipped_slots"], opening["samples"]), (4, 1))
        last, sample = ocean.step(json.loads(json.dumps(first)), 863)
        self.assertEqual((sample["skipped_slots"], sample["samples"]), (858, 2))
        self.assertEqual((last["next_bin"], last["samples"]), (864, 2))
        self.assertEqual(sample["wave_height_m"], 1.683)
        self.assertEqual(sample["polyrhythm_phase"], "p1=0|p3=2|p5=3|p12=11")
        self.assertEqual(last["corrective_reachability"], (0.985 * 0.998 + 0.002) * 0.998 + 0.002)
        self.assertEqual(last["vitality"], first["vitality"] * 0.998 + 0.002)
        self.assertNotEqual(last["checkpoint_sha"], "414dc1067dd85952")
        self.assertEqual((last, sample), ocean.step(first, 863))

    def test_reject_bad_seed_slot_and_checkpoint(self):
        for seed in (True, 17.0, "17", None):
            with self.assertRaises(ValueError):
                ocean.fresh(seed)
        state, reading = ocean.step(ocean.fresh(17), 2)
        for index in (-1, 0, 2, 864, 865, 3.0, "3", None, True):
            with self.assertRaises(ValueError):
                ocean.step(state, index)
        for invalid in (
            reading, {}, None, dict(state, format="48h"), dict(state, seed=False),
            dict(state, samples=0), dict(state, samples=4), dict(state, next_bin=True),
            dict(state, vitality=float("nan")), dict(state, handoff_fidelity=1.0),
            dict(state, checkpoint_sha="invalid"), dict(ocean.fresh(17), seed=1),
        ):
            with self.assertRaises(ValueError):
                ocean.step(invalid, 3)


def compare_runner(path):
    """Use a verified copy and temporary ledgers, independent of installed packages."""
    source = Path(path).read_bytes()
    if sha256(source).hexdigest() != RUNNER_SHA:
        raise ValueError("Glion runner digest mismatch.")
    check = unittest.TestCase()
    with TemporaryDirectory() as tmp:
        script = Path(tmp) / "runner.py"
        script.write_bytes(source)
        runner = runpy.run_path(str(script))
        profiles = runner["PROFILES"]
        profiles["72h"] = dict(profiles["48h"], total_bins=864)
        check.assertEqual(tuple(runner["CSV_COLUMNS"]), COLUMNS)
        for profile, seed in (("48h", 17), ("72h", 17), ("72h", 104)):
            target = Path(tmp) / f"{profile}-{seed}"
            summary = runner["run_extended_simulation"](target, profile, seed)
            with closing(sqlite3.connect(target / "wayfarer_48h_ledger.sqlite")) as db:
                rows = db.execute("SELECT * FROM bins ORDER BY bin_index").fetchall()
                restart = json.loads(db.execute("SELECT value FROM metadata WHERE key='restart'").fetchone()[0])
            check.assertEqual(len(rows), 576 if profile == "48h" else 864)
            if profile == "48h":
                check.assertEqual(summary["final_checkpoint_sha"], "615db8dcde590bf3")
            keys = [key for key in COLUMNS if profile == "72h" or key != "checkpoint_sha"]
            state = ocean.fresh(seed)
            speeds = []
            for index, row in enumerate(rows):
                state, sample = ocean.step(state, index)
                expected = dict(zip(COLUMNS, row))
                check.assertEqual([sample[k] for k in keys], [expected[k] for k in keys], f"slot {index}")
                speeds.append(runner["sample_ocean_telemetry"](index, seed).current_speed_ms)
                check.assertEqual(sample["current_speed_ms"], speeds[-1])
            for key in COLUMNS[6:10]:
                check.assertEqual(state[key], restart[key])
            if profile == "72h":
                check.assertEqual((digest(rows), digest(speeds)), REFERENCE[seed])
            print(profile, seed, len(rows), "rows matched", summary["final_checkpoint_sha"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Pass the pinned Glion runner path for a direct comparison.")
    compare_runner(sys.argv[1])
