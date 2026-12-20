"""Read a scoped course invitation. Only the edition referee can commit attendance."""

import argparse
import fcntl
import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from course_feed import ID, SLOT_SECONDS, course_commit_guard, course_feed, course_visit

LEARNER = "qwen-r6"
CHOICES = ["attend", "pass", "withdraw"]
ADMISSION = (
    "Choose what to do about this optional private music lesson. "
    "Attend gives you the current half hour to consider four-note phrases shared for this course. "
    "Pass skips the current half hour. Withdraw ends future invitations. All choices are valid."
)


def now():
    return datetime.now(UTC).isoformat()


def encode(record):
    return (
        json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode()


def save_once(path, record, *, allowed=None):
    """Persist exact replay evidence before handing a decision to the edition referee."""
    if path.exists():
        return path.read_bytes()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        tmp.write(encode(record))
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        if allowed is not None and not allowed():
            return None
        try:
            os.link(name, path)
        except FileExistsError:
            pass
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        name.unlink()
    return path.read_bytes()


def admission(native, executive, feed):
    from neuromod2.judan.full_parent import FULL_SHA256
    from neuromod2.judan.qwen_executive import decide, transformer_scores

    if (
        feed["edition"] != ID
        or feed["learner"] != LEARNER
        or feed["choices"] != CHOICES
    ):
        raise ValueError("unexpected edition, learner, or menu")
    context = list(f"{feed['slot']:02d} class:a/p/w?".encode("ascii"))
    channels = list(b"apw")
    scores = transformer_scores(native, context, channels)
    decision = decide(executive, ADMISSION, CHOICES, scores)
    tie = len(decision["max_indices"]) > 1
    # An exact tie supplies no affirmative consent to attendance or withdrawal.
    return {
        "schema": "private-qwen-r6/1",
        "kind": "invitation",
        "edition": ID,
        "learner": LEARNER,
        "slot": feed["slot"],
        "observed_at": feed["observed_at"],
        "computed_at": now(),
        "native_sha256": FULL_SHA256[6],
        "context_ids": context,
        "choice_token_ids": channels,
        "decision": decision,
        "tied": tie,
        "choice": "pass" if tie else decision["selected_choice"],
    }


def predict_contour(native, executive, prefix):
    """Score direction of a withheld fourth pitch. Only the first three enter either model."""
    import torch
    from neuromod2.judan.qwen_executive import decide

    if len(prefix) != 3 or any(type(p) is not int or not 0 <= p <= 127 for p in prefix):
        raise ValueError("expected three MIDI pitch integers")
    last = prefix[-1]
    groups = {"down": range(last), "same": [last], "up": range(last + 1, 128)}
    with torch.inference_mode():
        scores, _ = native(torch.tensor(prefix, dtype=torch.long))
    # Max over feasible next-pitch channels preserves the direction of the highest
    # native MIDI logit. These 128 byte-token channels are an explicit musical adapter.
    choices = [key for key, group in groups.items() if len(group)]
    native_scores = [float(scores[-1, list(groups[key])].max()) for key in choices]
    request = (
        f"First three MIDI pitches: {prefix}. Predict whether the fourth pitch goes "
        "down, stays the same, or goes up relative to the third."
    )
    return decide(executive, request, choices, native_scores)


def pending(feed, directory):
    if feed["state"] != "running" or not feed["participant"] or feed["withdrawn"]:
        return []
    start = feed["start"] + feed["slot"] * SLOT_SECONDS
    return [
        event
        for event in feed["events"]
        if start
        <= datetime.fromisoformat(event["observed_at"]).timestamp()
        < start + SLOT_SECONDS
        and not (directory / f"lesson-{event['id']}.json").exists()
    ]


def grade(decision, truth):
    """Only unique winners count as predictions for each independent readout."""
    scores = decision["native_scores"]
    native_tied = scores.count(max(scores)) > 1
    executive_tied = len(decision["max_indices"]) > 1
    return {
        "native_tied": native_tied,
        "native_correct": None
        if native_tied
        else truth == decision["choices"][decision["native_index"]],
        "executive_tied": executive_tied,
        "executive_correct": None
        if executive_tied
        else truth == decision["selected_choice"],
    }


def tick(args, native, executive):
    from neuromod2.judan.full_parent import FULL_SHA256

    feed = course_feed(args.db, learner=LEARNER)
    if feed["state"] != "running" or feed["withdrawn"]:
        return
    if feed["invitation"]:
        slot = feed["slot"]
        path = args.evidence / f"invitation-{slot}.json"
        raw = (
            path.read_bytes()
            if path.exists()
            else save_once(path, admission(native, executive, feed))
        )
        record = json.loads(raw)
        if (record["edition"], record["learner"], record["slot"]) != (
            ID,
            LEARNER,
            slot,
        ):
            raise ValueError("conflicting persisted invitation")
        digest = hashlib.sha256(raw).hexdigest()
        # The live referee checks the actual clock and withdrawal under the SQLite lock.
        committed = course_visit(
            args.db, record["choice"], slot, digest, learner=LEARNER
        )
        print(
            json.dumps(
                {
                    "event": "visit",
                    "slot": slot,
                    "choice": committed["choice"],
                    "at": now(),
                }
            ),
            flush=True,
        )
    feed = course_feed(args.db, learner=LEARNER)
    if feed["state"] != "running" or feed["withdrawn"]:
        return
    for event in pending(feed, args.evidence):
        # Recheck pause/withdrawal for each observed event. The answer target is
        # only compared after both models have returned their scores.
        current = course_feed(args.db, after_event=event["id"] - 1, learner=LEARNER)
        if (
            current["state"] != "running"
            or current["withdrawn"]
            or current["slot"] != feed["slot"]
            or not current["participant"]
        ):
            return
        item = next((e for e in current["events"] if e["id"] == event["id"]), None)
        if item is None:
            continue
        notes = item["notes"]
        decision = predict_contour(native, executive, notes[:3])
        truth = (
            "down" if notes[3] < notes[2] else "up" if notes[3] > notes[2] else "same"
        )
        row = {
            "schema": "private-qwen-r6/1",
            "kind": "held-out-note",
            "edition": ID,
            "learner": LEARNER,
            "native_sha256": FULL_SHA256[6],
            "event": item,
            "computed_at": now(),
            "decision": decision,
            "actual": truth,
            **grade(decision, truth),
        }
        with course_commit_guard(
            args.db, learner=LEARNER, source_event=item, expected_slot=feed["slot"]
        ) as allowed:
            if not allowed():
                return
            save_once(args.evidence / f"lesson-{item['id']}.json", row, allowed=allowed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["once"])
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--golden", type=Path, required=True)
    parser.add_argument("--edition-root", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    args = parser.parse_args()
    args.evidence.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (args.evidence / "decision.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        feed = course_feed(args.db, learner=LEARNER)
        if (
            feed["state"] != "running"
            or feed["withdrawn"]
            or not (feed["invitation"] or pending(feed, args.evidence))
        ):
            return
        from neuromod2.judan.full_parent import load_transformer
        from neuromod2.judan.qwen_executive import FrozenQwen

        native = load_transformer(args.golden, args.edition_root, stage=6)
        tick(args, native, FrozenQwen(args.weights))


if __name__ == "__main__":
    main()
