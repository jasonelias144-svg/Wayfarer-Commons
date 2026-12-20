"""Check that the copied files still match their sources (PROVENANCE.json).

Each entry names a file in this repository, the repository, commit and path it
was copied from, and its SHA-256 at the copy. This check fails if a listed file
is missing or its bytes have changed. A deliberate change to a copied file
updates its entry in the same pull request, with the reason in "changed".

    python3 tools/check_provenance.py
"""

from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    record = json.loads((ROOT / "PROVENANCE.json").read_text(encoding="utf-8"))
    problems = []
    for entry in record["files"]:
        path = ROOT / entry["path"]
        if not path.is_file():
            problems.append(f"missing: {entry['path']}")
            continue
        digest = sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            problems.append(f"changed: {entry['path']}")
    for line in problems:
        print(line)
    print(f"{len(record['files']) - len(problems)} of {len(record['files'])} "
          "copied files match PROVENANCE.json")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
