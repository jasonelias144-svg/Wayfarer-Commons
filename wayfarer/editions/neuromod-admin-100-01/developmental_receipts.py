"""Observe the SQLite database and the models it restores at a single committed boundary."""

from contextlib import closing
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct
import tempfile

from development import compare_models, model_inventory
from settings import ID, ROOT
import torch


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def ident(name):
    return '"' + name.replace('"', '""') + '"'


def field(value):
    if value is None:
        return b"n", b""
    if isinstance(value, bytes):
        return b"b", value
    if isinstance(value, str):
        return b"t", value.encode()
    if isinstance(value, int):
        return b"i", struct.pack(">q", value)
    return b"f", struct.pack(">d", value)


def database_inventory(db):
    schema = db.execute("""SELECT type,name,sql FROM sqlite_schema
                           WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name""").fetchall()
    tables = {}
    for kind, name, _ in schema:
        if kind != "table":
            continue
        table = ident(name)
        keys = sorted(
            (r[5], r[1]) for r in db.execute(f"PRAGMA table_info({table})") if r[5]
        )
        order = ", ".join(ident(k) for _, k in keys) or "rowid"
        checksum = hashlib.sha256()
        count = payload = 0
        for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
            count += 1
            for value in row:
                marker, data = field(value)
                checksum.update(marker + len(data).to_bytes(8, "big"))
                checksum.update(data)
                payload += len(data)
        tables[name] = dict(rows=count, valueBytes=payload, sha256=checksum.hexdigest())
    return dict(
        tables=tables,
        schemaSha256=hashlib.sha256(
            json.dumps([tuple(item) for item in schema]).encode()
        ).hexdigest(),
        pageSize=db.execute("PRAGMA page_size").fetchone()[0],
        pages=db.execute("PRAGMA page_count").fetchone()[0],
        freePages=db.execute("PRAGMA freelist_count").fetchone()[0],
    )


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=20)


def sizes(path):
    paths = {
        "main": path,
        "wal": Path(str(path) + "-wal"),
        "shm": Path(str(path) + "-shm"),
    }
    return {name: p.stat().st_size if p.exists() else 0 for name, p in paths.items()}


def directory(path):
    return path.parent / (path.name + ".measurements")


def receipt(path, phase):
    folder = directory(path) / phase
    record = json.loads((folder / "receipt.json").read_text())
    if record["databaseSHA256"] != file_hash(folder / "memory.sqlite"):
        raise ValueError(f"{phase} checkpoint hash mismatch")
    return record


def capture(path, phase):
    """Rename a complete directory at once. Never replace the opening on reconnect."""
    if phase not in ("preflight", "opening", "closing"):
        raise ValueError("Unknown measurement phase")
    path = Path(path)
    root = directory(path)
    root.mkdir(mode=0o700, exist_ok=True)
    target = root / phase
    with (root / "capture.lock").open("a+") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if target.exists():
            return receipt(path, phase)
        started = utc()
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            staging = Path(tmp) / "stage"
            staging.mkdir(mode=0o700)
            copy = staging / "memory.sqlite"
            with (
                closing(readonly(path)) as source,
                closing(sqlite3.connect(copy)) as dest,
            ):
                source.execute("BEGIN")
                turns = source.execute("SELECT count(*) FROM turns").fetchone()[0]
                config = {
                    k: json.loads(v)
                    for k, v in source.execute("SELECT key,value FROM config")
                }
                activity = source.execute(
                    "SELECT 1 FROM turns WHERE kind NOT IN ('handover','participation','course-withdrawal') LIMIT 1"
                ).fetchone()
                if phase in ("opening", "preflight") and (activity or config["closed"]):
                    raise ValueError(
                        "An opening baseline cannot be reconstructed after activity"
                    )
                if phase == "closing" and not config["closed"]:
                    raise ValueError("Closing snapshot requires a committed close")
                observed_sizes = sizes(path)
                source.backup(dest)
                source.rollback()
            os.chmod(copy, 0o600)
            # Normalize the independent copy to a standalone database for offline replay.
            with closing(sqlite3.connect(copy)) as db:
                db.execute("PRAGMA journal_mode=DELETE")
                if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError("SQLite backup integrity failure")
                inv = database_inventory(db)
                with torch.random.fork_rng(devices=[]):
                    models = model_inventory(db)
            result = dict(
                format=1,
                edition=ID,
                database=path.name,
                boundary=phase,
                observedFromUTC=started,
                measuredThroughUTC=utc(),
                window=[config["start"], config["end"]],
                turnCount=turns,
                editionWeights=json.loads((ROOT / "pins.json").read_text()),
                releaseManifestSHA256=file_hash(ROOT / "release.json"),
                sourceFileBytes=observed_sizes,
                backupBytes=copy.stat().st_size,
                databaseSHA256=file_hash(copy),
                sqlite=inv,
                models=models,
            )
            (staging / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
            staging.rename(target)
        return result


def compare(before, after):
    if (before["edition"], before["window"], before["database"]) != (
        after["edition"],
        after["window"],
        after["database"],
    ):
        raise ValueError("Cannot compare different edition databases")
    a, b = before["sqlite"], after["sqlite"]
    tables = {}
    for name in sorted(a["tables"].keys() | b["tables"].keys()):
        x, y = a["tables"].get(name, {}), b["tables"].get(name, {})
        tables[name] = dict(
            before=x.get("rows", 0),
            after=y.get("rows", 0),
            rowDelta=y.get("rows", 0) - x.get("rows", 0),
            valueByteDelta=y.get("valueBytes", 0) - x.get("valueBytes", 0),
            contentChanged=x.get("sha256") != y.get("sha256"),
        )
    return dict(
        before=before["boundary"],
        after=after["boundary"],
        startObservedUTC=before["observedFromUTC"],
        endObservedUTC=after["observedFromUTC"],
        model=compare_models(before["models"], after["models"]),
        tables=tables,
        schemaChanged=a["schemaSha256"] != b["schemaSha256"],
        sourceFileBytesBefore=before["sourceFileBytes"],
        sourceFileBytesAfter=after["sourceFileBytes"],
        consistentBackupBytesBefore=before["backupBytes"],
        consistentBackupBytesAfter=after["backupBytes"],
        databaseSHA256Before=before["databaseSHA256"],
        databaseSHA256After=after["databaseSHA256"],
    )


def replay(path, phase):
    recorded = receipt(path, phase)
    backup = directory(path) / phase / "memory.sqlite"
    with closing(readonly(backup)) as db, torch.random.fork_rng(devices=[]):
        if (
            database_inventory(db) != recorded["sqlite"]
            or model_inventory(db) != recorded["models"]
        ):
            raise ValueError(f"{phase} replay did not reproduce the receipt")
    return recorded


def close_report(path):
    capture(path, "closing")
    end = replay(path, "closing")
    if not (directory(path) / "opening").is_dir():
        return {"status": "missing opening", "closingSHA256": end["databaseSHA256"]}
    return {
        "status": "measured",
        "replayedOpeningAndClosing": True,
        **compare(replay(path, "opening"), end),
    }
