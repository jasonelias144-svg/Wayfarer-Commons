"""Offline regression checks for the N3 runner, independent of the public library."""

import csv
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import run_kaggle_48h_wayfarer_archipelago as runner

DB = "wayfarer_48h_ledger.sqlite"
CRASH_AFTER_COMMIT = """
import json, os, sys
from pathlib import Path
import run_kaggle_48h_wayfarer_archipelago as runner

out, stop = Path(sys.argv[1]), int(sys.argv[2])
replace = os.replace

def interrupt(src, dst):
    if Path(dst).name == "checkpoint_state.json" and json.loads(Path(src).read_text())["next_bin"] == stop:
        os._exit(82)
    replace(src, dst)

os.replace = interrupt
runner.run_extended_simulation(out, profile="48h", resume=out.exists())
"""


class TestSyntheticRunner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "run"

    def test_resume_before_json_publication_and_from_sqlite_alone(self):
        ref, backup = self.root / "reference", self.root / "backup"
        summary = runner.run_extended_simulation(ref, profile="48h")
        self.assertEqual(summary["final_checkpoint_sha"], "615db8dcde590bf3")
        self.assertEqual(summary["bins_completed"], 576)
        self.assertEqual(summary["simulated_hours"], 48)
        self.assertEqual(summary["pace"], "fast")
        self.assertIsNone(summary["safety_leaks"])
        with (ref / "five-minute-bins.csv").open(newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 576)
        self.assertEqual({r["telemetry_mode"] for r in rows}, {"synthetic_n3"})
        self.assertEqual({r["safety_leaks"] for r in rows}, {""})

        for n in (6, 72, 288, 570):
            proc = subprocess.run(
                [sys.executable, "-B", "-c", CRASH_AFTER_COMMIT, str(self.out), str(n)],
                cwd=Path(runner.__file__).parent, timeout=30,
            )
            self.assertEqual(proc.returncode, 82)
            with closing(sqlite3.connect(self.out / DB)) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM bins").fetchone()[0], n)
                if n == 288:
                    backup.mkdir()
                    with closing(sqlite3.connect(backup / DB)) as copy:
                        conn.backup(copy)
        for out in (self.out, backup):
            result = runner.run_extended_simulation(out, profile="48h", resume=True)
            self.assertEqual(result, dict(summary, resumed=True))
            for name in ("five-minute-bins.csv", "checkpoint_state.json"):
                self.assertEqual((out / name).read_bytes(), (ref / name).read_bytes())

    def test_live_flags_and_missing_ledger_fail_before_creation(self):
        with self.assertRaises(ValueError):
            runner.sample_ocean_telemetry(0, 17, live_fetch=True)
        for args in ({"live_ocean": True}, {"resume": True}):
            with self.assertRaises(ValueError):
                runner.run_extended_simulation(self.out, **args)
        self.assertFalse(self.out.exists())

    def test_identity_and_ledger_head_guards(self):
        result = runner.run_extended_simulation(self.out)
        for args in ({}, {"resume": True, "seed": 99}, {"resume": True, "profile": "2h"},
                     {"resume": True, "pace": "realtime"}, {"resume": True, "live_ocean": True}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                runner.run_extended_simulation(self.out, **args)
        (self.out / "checkpoint_state.json").write_text("stale")
        self.assertEqual(runner.run_extended_simulation(self.out, resume=True), dict(result, resumed=True))
        with closing(sqlite3.connect(self.out / DB)) as conn:
            conn.execute("DELETE FROM bins WHERE bin_index=3")
            conn.commit()
        with self.assertRaisesRegex(ValueError, "Ledger head"):
            runner.run_extended_simulation(self.out, resume=True)

    def test_legacy_rounded_checkpoint_cannot_resume(self):
        runner.run_extended_simulation(self.out)
        with closing(sqlite3.connect(self.out / DB)) as conn:
            conn.execute("DELETE FROM metadata WHERE key IN ('identity','restart')")
            conn.commit()
        with self.assertRaisesRegex(ValueError, "unsupported earlier format"):
            runner.run_extended_simulation(self.out, resume=True)
