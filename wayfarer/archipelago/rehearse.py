"""Accelerate a separate test edition. No model, remote service or live clock."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..civic.pilot import ADMIN, HOME, LOBBY
from . import ledger, ocean, recovery, voyage

START = 1893456000


def exercise(root):
    people = [f"Seat{i:03}" for i in range(144)]
    a, b = people[:2]
    roster = {"residents": {alias: HOME for alias in people}, "visitors": ["Finch"]}
    folder, dest = root / "first", root / "mirror"
    dest.mkdir(mode=0o700)
    recovery.initialize(folder, roster, START, mode="rehearsal")
    now = START
    runs = 0

    def reopen():
        return ledger.Journal(folder / ledger.DB, rehearsal_clock=lambda: now)

    journal = reopen()

    def act(who, op, **fields):
        return journal.act(who, journal.rev, f"trial-{journal.rev}", dict(op=op, **fields))

    def move(who, choice, text=""):
        return act(who, "participate", choice=choice, text=text)

    for i in range(ocean.SLOTS):
        now = START + i * ocean.SLOT_SECONDS
        if not journal.pulse() or journal.pulse():
            raise ValueError("Expected exactly one observation per slot.")
        if i == 0:
            for who in people + ["Finch"]:
                act(who, "join")
                act(who, "visit", room=LOBBY)
            act(ADMIN, "take")
            act(ADMIN, "found")
            act(ADMIN, "stand")
            act(a, "visit", room=voyage.N3)
            move(a, "Descend to Subtropical Coral Reef")
            move(a, "Plant a spore beacon", "Look for the shoal under the ledge.")
            act(a, "exit")
        if i in (1, 72, 288, 576, 863):
            original = journal
            if i == 288:
                saved = recovery.snapshot(folder, dest)
                target = root / "second"
                recovery.restore(saved, folder / recovery.INVITES, target, journal.head)
                folder = target
            journal = reopen()
            if journal.head != original.head or journal.state != original.state:
                raise ValueError("State or receipt replay mismatch.")
            runs += 1
        if i == 1:
            act(b, "visit", room=voyage.N3)
            move(b, "Descend to Subtropical Coral Reef")
            read = move(b, "Inspect beacon #2")
            if "shoal under the ledge" not in read["place"]["caption"]:
                raise ValueError("Could not read the other resident's beacon.")
            act(a, "visit", room=voyage.N3)
            if journal.view(b)["voyage"]["zone"] != "coral_reef":
                raise ValueError("Someone else's visit moved the reader.")
            cycle = act(a, "cycle", scope=HOME, title="Field observations")["rev"]
            block = act(b, "block", cycle=cycle, title="Directions")["rev"]
            brick = act(a, "brick", block=block, title="Follow the beacon",
                        evidence="The second visitor found it on the reef.")["rev"]
            act(b, "review", brick=brick, verdict="accept", reason="Read from the reef.")
            act(a, "close", cycle=cycle)
        who = people[(i + 2) % len(people)]
        if journal.view(who)["room"] != voyage.N3:
            act(who, "visit", room=voyage.N3)
        move(who, ("Survey local wildlife", "Tend habitat health")[i % 2])
    now += ocean.SLOT_SECONDS
    if not journal.pulse() or journal.pulse():
        raise ValueError("Expected a single close.")
    saved = recovery.snapshot(folder, dest)
    final = ledger.Journal(saved)
    if final.state != journal.state or final.head != journal.head or not final.state["closed"]:
        raise ValueError("Closing checkpoint mismatch.")
    return dict(scripted_resident_seats=len(people), visits_by_guest=1, reopens=runs + 1,
                observed=final.state["observed"], receipts=final.rev, closed=final.state["closed"],
                ocean_checkpoint=final.state["ocean"]["checkpoint_sha"],
                state_sha256=ledger.pilot.digest(final.state), snapshot_bytes=saved.stat().st_size)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        print(json.dumps(exercise(Path(tmp)), indent=2))
