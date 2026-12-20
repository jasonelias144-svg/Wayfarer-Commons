"""Consistent private backups. Preserve the old database and separate invitations."""

from contextlib import closing, contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
from tempfile import NamedTemporaryFile

from . import ledger, voyage
from ..civic import pilot

ROOT = Path(__file__).resolve().parents[2]
INVITES = "invitations.json"
MIN_FREE = 1024 ** 3


def private(path):
    path = path.resolve()
    if path.is_relative_to(ROOT) or not path.is_dir() or path.stat().st_mode & 0o077:
        raise ValueError("Use an owner-only directory outside the source tree.")
    return path


def capacity(path):
    if path.resolve().is_relative_to(Path("/dev/shm")):
        raise ValueError("Choose persistent storage for a live edition.")
    available = shutil.disk_usage(path).free
    if available < MIN_FREE:
        raise ValueError(f"Only {available} free bytes. Reserve at least 1 GiB for this edition.")
    return available


def initialize(folder, roster, start, *, mode, seed=17):
    if folder.resolve().is_relative_to(ROOT):
        raise ValueError("Keep the edition outside the source tree.")
    voyage.fresh(roster, seed)
    if mode == "live":
        capacity(folder.parent)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    private(folder)
    tokens = {a: secrets.token_urlsafe(32)
              for a in [*roster["residents"], *roster["visitors"], pilot.ADMIN]}
    plan = ledger.make(folder / ledger.DB, roster, start, mode=mode, seed=seed,
                       invitations_hash=pilot.digest(tokens))
    save_json(folder / INVITES, {"edition": plan["edition"], "tokens": tokens})
    return plan


def invitations(folder, plan):
    path = private(folder) / INVITES
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError("Protect the invitation file.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["edition"] != plan["edition"] or pilot.digest(data["tokens"]) != plan["invitations_hash"]:
        raise ValueError("Invitation file and ledger do not match.")
    return data["tokens"]


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save_json(path, data):
    with NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as temp:
        json.dump(data, temp, sort_keys=True)
        temp.flush()
        os.fsync(temp.fileno())
    os.replace(temp.name, path)
    sync_directory(path.parent)


@contextmanager
def lease(folder):
    with (private(folder) / "writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("This edition has an active writer.") from exc
        yield


def file_hash(path):
    total = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            total.update(chunk)
    return total.hexdigest()


def snapshot(folder, dest):
    """Take an online SQLite backup, verify replay, then publish a completion marker."""
    source = private(folder) / ledger.DB
    dest = private(dest)
    with NamedTemporaryFile(dir=dest, delete=False) as f:
        tmp = Path(f.name)
    try:
        with closing(ledger.connect(source)) as old, closing(sqlite3.connect(tmp)) as new:
            old.backup(new)
        copy = ledger.Journal(tmp)
        with tmp.open("rb") as stream:
            os.fsync(stream.fileno())
        edition = copy.plan["edition"]
        # Three rotating copies. A cut between renames is a detectable invalid pair.
        slot = copy.state["slot"] // 12
        label = "final" if copy.state["closed"] else str(slot % 3)
        target = dest / f"{edition}-{label}.sqlite"
        record = dict(edition=edition, head=copy.head, seq=copy.rev, sha256=file_hash(tmp))
        os.replace(tmp, target)
        save_json(target.with_suffix(".json"), record)
        return target
    finally:
        tmp.unlink(missing_ok=True)


def restore(backup, original_invites, target, expected_head):
    """Do not silently roll back a lost tail or discard an accepted withdrawal."""
    backup = private(backup.parent) / backup.name
    record = json.loads(backup.with_suffix(".json").read_text(encoding="utf-8"))
    if target.resolve().is_relative_to(ROOT) or backup.is_symlink():
        raise ValueError("Restore to a new private directory.")
    if file_hash(backup) != record["sha256"] or record["head"] != expected_head:
        raise ValueError("Backup or expected final head mismatch.")
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    # Stage under an unusable name. Never open a partial restore as an edition.
    staged = private(target) / "checking.sqlite"
    shutil.copyfile(backup, staged)
    if file_hash(staged) != record["sha256"]:
        raise ValueError("Backup changed during restore.")
    checked = ledger.Journal(staged)
    if (checked.head, checked.rev, checked.plan["edition"]) != (
            expected_head, record["seq"], record["edition"]):
        raise ValueError("Snapshot replay mismatch.")
    save_json(target / INVITES, json.loads(original_invites.read_text(encoding="utf-8")))
    invitations(target, checked.plan)
    with staged.open("rb") as stream:
        os.fsync(stream.fileno())
    staged.rename(target / ledger.DB)
    sync_directory(target)
    return checked.head
