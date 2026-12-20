"""Replay one private Archipelago journal and count accepted receipts.

All times are Unix seconds. A gap is a completed five-minute interval with
no ocean pulse, even when someone played in that interval. A return is
another entry by the same participant to the same room. Actions count only
accepted participation choices. The desk records neither menu views nor
model attempts. Keep even aggregate exports private.
"""

import argparse
from collections import Counter
from contextlib import closing
import csv
import json
import os
from pathlib import Path
import re
import sqlite3
import time

from ..civic import names, pilot
from . import ledger, ocean, voyage


def _prefix(journal):
    """A writer may append after replay. Recheck only the exact replayed prefix."""
    head = pilot.digest(journal.plan)
    seq = 0
    with closing(ledger.connect(journal.path)) as db:
        # Fetch bounded batches so a second long read lock doesn't delay the desk.
        while seq < journal.rev:
            rows = db.execute("""SELECT * FROM receipts WHERE seq > ? AND seq <= ?
                                 ORDER BY seq LIMIT 512""", (seq, journal.rev)).fetchall()
            if not rows:
                raise ValueError("Missing verified receipts.")
            for row in rows:
                if row[0] != seq + 1 or row[-1] != pilot.digest([head, *row[:-1]]):
                    raise ValueError("Journal changed during reporting.")
                seq, _, at, actor, body, effect, head = row
                yield at, actor, json.loads(body), json.loads(effect)
    if head != journal.head:
        raise ValueError("Report and replay disagree.")


def _interval(index, start, now):
    left = start + index * ocean.SLOT_SECONDS
    right = left + ocean.SLOT_SECONDS
    status = "waiting" if now < left else "current" if now < right else "gap"
    return dict(slot=index, start=left, end=right, status=status, pulse_at=None,
                checkpoint=None, resident_receipts=0, visitor_receipts=0, operator_receipts=0,
                joins=0, withdrawals=0, visits=0, returns=0, resident_actions=0,
                visitor_actions=0, island_entries=0, island_moves=0, island_plants=0,
                island_inspections=0, island_samples=0, resident_discovery_visits=0)


class _Role:
    def __init__(self):
        self.operations = Counter()
        self.actors = set()
        self.joined = set()
        self.declined = 0
        self.rooms = set()
        self.returners = set()
        self.returns = 0
        self.island = Counter()
        self.last = None

    def record(self, at, actor, role, cmd, event, book, interval):
        op = cmd["op"]
        self.operations[op] += 1
        self.actors.add(actor)
        self.last = at
        interval[role + "_receipts"] += 1
        if op == "join":
            self.joined.add(actor)
            interval["joins"] += 1
        elif op == "withdraw":
            self.declined += actor not in self.joined
            interval["withdrawals"] += 1
        elif op == "visit":
            room = names.resolve(book, cmd["room"])
            interval["visits"] += 1
            if (actor, room) in self.rooms:
                self.returns += 1
                self.returners.add(actor)
                interval["returns"] += 1
            self.rooms.add((actor, room))
        elif op == "participate":
            interval[role + "_actions"] += 1
        if event:
            kind = event["kind"]
            self.island[kind] += 1
            column = {"entry": "island_entries", "move": "island_moves", "plant": "island_plants",
                      "inspect": "island_inspections", "sample": "island_samples"}.get(kind)
            if column:
                interval[column] += 1

    def summary(self):
        island_entrants = sum(room == voyage.N3 for _, room in self.rooms)
        withdrawals = self.operations["withdraw"]
        return dict(receipts=self.operations.total(), actors=len(self.actors), last=self.last,
                    operations=dict(self.operations), joins=len(self.joined), withdrawn=withdrawals,
                    declined_before_join=self.declined, left_after_join=withdrawals - self.declined,
                    visits=self.operations["visit"],
                    unique_entrants=len({a for a, _ in self.rooms}),
                    returned=len(self.returners), return_visits=self.returns,
                    actions=self.operations["participate"], island_events=dict(self.island),
                    island_entrants=island_entrants,
                    island_return_visits=self.island["entry"] - island_entrants)


class _Windows:
    """Count resident visits, once per outcome per entry, even with many beacons.

    An eligible ID was planted by someone else and has yet to expire by
    author re-entry or eviction. Intersect entry and action eligibility so
    neither a later planting nor a different surviving beacon gets credit.
    A plume sample identifies no beacon and implies no causal link.
    """

    def __init__(self):
        self.entries = {}
        self.inspected_this_visit = set()
        self.sampled_this_visit = set()
        self.visits = self.discoveries = self.sampled = 0
        self.inspectors = set()
        self.discovered = set()

    def record(self, actor, event, eligible):
        kind = event["kind"]
        if kind == "entry":
            self.entries[actor] = eligible
            self.inspected_this_visit.discard(actor)
            self.sampled_this_visit.discard(actor)
            self.visits += bool(eligible)
            return False
        available = self.entries[actor].intersection(eligible)
        if kind == "inspect" and event["beacon_id"] in available:
            self.discovered.add(event["beacon_id"])
            self.inspectors.add(actor)
            if actor not in self.inspected_this_visit:
                self.inspected_this_visit.add(actor)
                self.discoveries += 1
                return True
        if kind == "sample" and available and actor not in self.sampled_this_visit:
            self.sampled_this_visit.add(actor)
            self.sampled += 1
        return False

    def summary(self):
        return dict(eligible_visits=self.visits, discovery_visits=self.discoveries,
                    distinct_beacons_inspected=len(self.discovered),
                    unique_inspectors=len(self.inspectors), sample_visits=self.sampled)


def _replay(path, now):
    # Anchor before replay so a long replay cannot turn a future slot into a gap.
    started = int(time.time())
    journal = ledger.Journal(Path(path))
    plan, state = journal.plan, journal.state
    clock = "provided"
    if now is None:
        # An accelerated rehearsal can have receipts ahead of wall time.
        now = max(started, journal.at)
        clock = "receipt" if now > started else "wall"
    if type(now) is not int or now < journal.at:
        raise ValueError("Use Unix seconds at or after the latest receipt.")
    if not re.fullmatch("[a-f0-9]{32}", plan["edition"]) or type(plan["start"]) is not int:
        raise ValueError("Invalid edition or clock.")
    start = plan["start"]
    end = start + voyage.SECONDS
    status = "waiting" if now < start else "open" if now < end else "closed"
    rows = [_interval(i, start, now) for i in range(ocean.SLOTS)]
    roles = {role: _Role() for role in ("resident", "visitor", "operator")}
    windows, resident_windows = _Windows(), _Windows()
    resident_plants = set()
    for at, actor, cmd, event in _prefix(journal):
        if actor == voyage.CLOCK:
            if cmd["op"] == "pulse":
                rows[cmd["slot"]].update(status="observed", pulse_at=at,
                                         checkpoint=cmd["sample"]["checkpoint_sha"])
            continue
        interval = rows[(at - start) // ocean.SLOT_SECONDS]
        role = pilot.role_of(plan["roster"], actor)
        roles[role].record(at, actor, role, cmd, event, state["book"], interval)
        if role == "resident" and event:
            if event["kind"] == "plant":
                resident_plants.add(event["beacon_id"])
            ids = set(event["eligible_ids"])
            if windows.record(actor, event, ids):
                interval["resident_discovery_visits"] += 1
            resident_windows.record(actor, event, ids & resident_plants)
    counts = Counter(row["status"] for row in rows)
    if counts["observed"] != state["observed"] or state["observed"] != state["ocean"]["samples"]:
        raise ValueError("Pulse counts disagree.")
    gap_ranges = []
    for row in rows:
        if row["status"] == "gap":
            slot = row["slot"]
            if gap_ranges and gap_ranges[-1]["last_slot"] + 1 == slot:
                gap_ranges[-1]["last_slot"] = slot
            else:
                gap_ranges.append(dict(first_slot=slot, last_slot=slot))
    by_role = {role: tally.summary() for role, tally in roles.items()}
    for role in ("resident", "visitor"):
        tally = by_role[role]
        seats = len(plan["roster"][role + "s"])
        tally.update(seats=seats, pending=seats - tally["actors"],
                     enrolled=tally["joins"] - tally["left_after_join"])
    last = state["last"]
    age = None if last is None else now - last
    # Use the host's one-minute grace for initial, recurring and closing pulses.
    stale = not state["closed"] and now >= start and (
        now >= end + 60 or (now - start > 60 if last is None else age > ocean.SLOT_SECONDS + 60))
    summary = dict(
        edition=plan["edition"], mode=plan["mode"], source=plan["source"], head=journal.head,
        receipts=journal.rev, last_receipt=journal.at if journal.rev else None, checked_at=now,
        clock=clock, start=start, end=end, status=status, closed=state["closed"],
        closed_at=journal.at if state["closed"] else None, expected=ocean.SLOTS,
        step_seconds=ocean.SLOT_SECONDS, observed=counts["observed"], gaps=counts["gap"],
        current=counts["current"], waiting=counts["waiting"], gap_ranges=gap_ranges, last=last,
        pulse_age_seconds=age, stale=stale, ocean_checkpoint=state["ocean"]["checkpoint_sha"],
        menu_views=None, roles=by_role,
        resident_visits=dict(any_other_author=windows.summary(),
                             other_resident_author=resident_windows.summary()))
    return summary, rows


def verify(path, *, now=None):
    """Return private aggregate counts for the verified prefix, without aliases or text."""
    return _replay(path, now)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--csv", type=Path, metavar="NEWFILE", help="export all 864 intervals")
    args = parser.parse_args()
    try:
        summary, rows = _replay(args.path, None)
        if args.csv:
            if args.csv.resolve() in {Path(str(args.path.resolve()) + suffix)
                                     for suffix in ("-journal", "-wal", "-shm")}:
                parser.error("Choose a filename outside the journal's SQLite files.")
            with open(args.csv, "x", newline="", encoding="utf-8",
                      opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        print(json.dumps(summary, sort_keys=True, allow_nan=False))
    except FileExistsError:
        parser.error("Choose a new file for the interval export.")
    except (OSError, sqlite3.Error, ValueError, KeyError, IndexError, TypeError):
        parser.error("Check the journal, matching edition code and output location.")


if __name__ == "__main__":
    main()
