"""Verify the public Wayfarer archive from a checkout without network access."""
from hashlib import sha256
from pathlib import Path
import re
import sys


def verify(root):
    root = root.resolve()
    entries = (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    if not entries:
        raise ValueError("Archive manifest is empty.")
    names = set()
    for line in entries:
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match:
            raise ValueError("Invalid SHA256SUMS entry.")
        expected, name = match.groups()
        relative = Path(name)
        path = (root / relative).resolve()
        if (relative.is_absolute() or '..' in relative.parts or not path.is_relative_to(root)
                or name in names or name == 'SHA256SUMS'):
            raise ValueError(f"Invalid archive path: {name!r}")
        names.add(name)
        with path.open("rb") as stream:
            digest = sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != expected:
            raise ValueError(f"Digest mismatch: {name}")
    return len(names)


if __name__ == "__main__":
    try:
        count = verify(Path(__file__).resolve().parent)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
    print(f"Verified {count} Wayfarer Commons files.")
