"""Deliver queued questions to a local Hermes participant; retain spoken replies only."""

import fcntl
import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from .office import RESIDENT


def available():
    return all(
        os.environ.get(k)
        for k in ("CABIN_HERMES_PYTHON", "CABIN_COUNCIL", "HERMES_HOME")
    )


@contextmanager
def worker_lock(path):
    with open(str(path) + ".radio.lock", "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def deliver(office):
    if not available():
        raise ValueError("Hermes is offline. The transmission remains queued.")
    with worker_lock(office.path) as locked:
        if not locked:
            return False
        radio = office.read()["radio"]
        q = next((m for m in radio if m["status"] == "queued"), None)
        if q is None:
            return False
        history = []
        for prev in radio:
            if prev["id"] >= q["id"]:
                break
            if prev["status"] == "answered" and prev["world"] == q["world"]:
                history.extend(
                    [
                        {"role": "user", "content": prev["text"]},
                        {"role": "assistant", "content": prev["answer"]},
                    ]
                )
        packet = {"question": q, "history": history[-8:]}
        runner = Path(__file__).with_name("hermes_turn.py")
        result = subprocess.run(
            [os.environ["CABIN_HERMES_PYTHON"], str(runner)],
            check=False,
            input=json.dumps(packet),
            text=True,
            capture_output=True,
            timeout=240,
        )
        if result.returncode:
            raise RuntimeError(
                "Resident runtime did not return an answer. The transmission remains queued."
            )
        reply = json.loads(result.stdout.split("CABIN_REPLY\n")[-1])
        office.command(
            RESIDENT,
            dict(op="resident_reply", question=q["id"], **reply),
            key=f"hermes-reply-{q['id']}",
        )
        return True


def listen(office):
    while True:
        try:
            sent = deliver(office)
        except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            print(f"Radio: {e}", file=sys.stderr, flush=True)
            time.sleep(30)
        else:
            if not sent:
                time.sleep(3)
