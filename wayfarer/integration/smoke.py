"""Register a sample referee in a temporary copy; exercise a real Wayfarer office."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


HERE = Path(__file__).resolve().parent


def stage(runtime, temporary):
    """Only the cabin package needs editing. The other packages come from the same runtime."""
    target = temporary / "admin_cabin"
    shutil.copytree(runtime / "admin_cabin", target, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(HERE / "rain_chain.py", target / "rain_chain.py")
    subprocess.run(
        ["git", "apply", "--no-index", str(HERE / "register-rain-chain.patch")],
        cwd=temporary, check=True,
    )
    sys.path[:0] = [str(temporary), str(runtime)]


class RainChainIntegration(unittest.TestCase):
    def test_found_visit_water_and_reopen(self):
        from admin_cabin import rain_chain
        from admin_cabin.office import Office

        with TemporaryDirectory() as directory:
            db = Path(directory) / "office.sqlite"
            cabin = Office(db)
            admin, first, second = "Demo operator", "Demo visitor A", "Demo visitor B"
            self.assertIn(rain_chain.TEMPLATE, cabin.read()["catalog"])
            cabin.command(admin, {"op": "take"}, revision=0, key="take")
            founded = cabin.command(admin, {"op": "create", "template": rain_chain.TEMPLATE,
                                            "title": "The Rain Chain"}, revision=1, key="found")
            world = f"world-{founded['seq']}"
            visit = {"op": "visit", "world": world}
            cabin.command(first, visit, revision=2, key="visit-first")
            self.assertEqual(cabin.read()["worlds"][world]["menu"], [rain_chain.CATCH])
            catch = {"op": "participate", "world": world, "choice": rain_chain.CATCH}
            water = {"op": "participate", "world": world, "choice": rain_chain.POUR}
            with self.assertRaises(ValueError):  # empty bowl rejects watering
                cabin.command(first, water, revision=3, key="empty")
            with self.assertRaises(ValueError):  # stale observations must be refreshed
                cabin.command(first, catch, revision=2, key="stale")
            cabin.command(first, catch, revision=3, key="catch")
            self.assertTrue(cabin.command(first, catch, revision=3, key="catch")["duplicate"])
            with self.assertRaises(ValueError):  # relay gives another visitor the next action
                cabin.command(first, water, revision=4, key="solo")
            cabin.command(second, visit, revision=4, key="visit-second")
            cabin.command(second, {"op": "observe", "world": world}, revision=5, key="look")
            self.assertEqual(cabin.read()["worlds"][world]["steps"], 1)
            cabin.command(second, water, revision=6, key="water")

            before = cabin.read()
            replayed = Office(db).read()
            self.assertEqual(replayed["head"], before["head"])
            self.assertEqual(replayed["rev"], 7)
            self.assertEqual(replayed["worlds"][world], before["worlds"][world])
            self.assertEqual(replayed["worlds"][world]["steps"], 2)
            self.assertEqual(replayed["worlds"][world]["exhibit"], "Bowl: 0/3 cups. Delivered to the bed: 1.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=HERE.parent / "runtime",
                        help="Directory containing admin_cabin, commons and the other runtime packages.")
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        stage(args.runtime.resolve(), Path(temporary))
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(RainChainIntegration)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
