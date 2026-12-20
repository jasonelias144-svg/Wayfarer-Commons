"""Scripted load and restart exercise. No models, real residents or elapsed simulation clock."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .pilot import ADMIN, BELLS, HOME, LOBBY, Pilot, website


def exercise(path):
    people = [f"Seat{i:03}" for i in range(100)]
    roster = {"residents": {alias: HOME if i < 80 else "OW_001_02"
                             for i, alias in enumerate(people)}, "visitors": ["Guest"]}
    pilot = Pilot.create(path, roster)
    original = website()
    lobby_address = original["rooms"][0]["address"]

    def act(who, op, **body):
        return pilot.act(who, pilot.rev, f"exercise-{pilot.rev}", {"op": op, **body})

    def restart():
        reopened = Pilot(path, roster, pilot.edition)
        if (reopened.head, reopened.state) != (pilot.head, pilot.state):
            raise ValueError("Receipt replay disagrees with the prior state.")
        return reopened

    for alias in people:
        act(alias, "visit", room=LOBBY)
    act(ADMIN, "take")
    act(ADMIN, "found")
    act(ADMIN, "stand")

    a, b, outsider = people[0], people[1], people[-1]
    local = act(a, "propose", target=LOBBY, title="Quay Lantern")["rev"]
    for alias in people[:79]:
        act(alias, "vote", proposal=local, vote="yes")
    if pilot.view(a)["rooms"][0]["address"] != lobby_address:
        raise ValueError("Silence was counted as a vote.")
    act(people[79], "vote", proposal=local, vote="yes")
    global_vote = act(outsider, "propose", target="OW_001", title="Common Sky")["rev"]
    for alias in people[:-1]:
        act(alias, "vote", proposal=global_vote, vote="yes")
    act(outsider, "vote", proposal=global_vote, vote="abstain")
    arrived = act("Guest", "visit", room=lobby_address)
    if arrived["rooms"][0]["address"] != LOBBY + "_Ur-World_Wayfarer-Commons_Quay-Lantern":
        raise ValueError("A vote or an old address resolved incorrectly.")
    # Each cycle has its own block, one requested revision and an independent review.
    for scope, peer in ((HOME, b), ("OW_001", outsider)):
        cycle = act(a, "cycle", scope=scope, title="Crossing the quay")["rev"]
        block = act(peer, "block", cycle=cycle, title="Test old directions")["rev"]
        brick = act(a, "brick", block=block, title="Check arrival", evidence=lobby_address)["rev"]
        act(peer, "review", brick=brick, verdict="revise", reason="Include the arrival caption.")
        revised = act(a, "brick", block=block, title="Both maps", evidence=arrived["place"]["caption"])["rev"]
        act(peer, "review", brick=revised, verdict="accept", reason="Both names appear.")
        act(peer, "close", cycle=cycle)
    for alias in people:
        act(alias, "visit", room=BELLS)
    # 432 actions exercise a 36-hour grid of five-minute slots in accelerated order.
    for turn in range(432):
        if turn in (72, 216, 360):
            pilot = restart()
        act(people[turn % len(people)], "participate",
            choice=("Ring C", "Ring E", "Ring G", "Leave a rest")[turn % 4], text="")
    for alias in [*people, "Guest"]:
        act(alias, "exit")
    pilot = restart()
    if pilot.state["cabin"]["presence"] or website() != original:
        raise ValueError("An exit or a publication boundary failed.")
    return dict(scripted_seats=len(people), receipts=pilot.rev, bell_choices=432, replays=4,
                names=[p["status"] for p in pilot.state["book"]["proposals"]],
                cycles=[c["status"] for c in pilot.state["work"]["cycles"]])


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        print(json.dumps(exercise(Path(tmp) / "exercise.sqlite"), indent=2))
