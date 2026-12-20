"""Resident cycles, blocks of work and individually reviewed bricks.

The host supplies current membership, the authenticated alias and the event
sequence. Evidence is inert text. Acceptance records a peer's judgment only.
"""
from copy import deepcopy


_COMMON = "OW_001"
_HOMES = {f"{_COMMON}_{i:02d}" for i in range(1, 13)}
_FIELDS = {
    "cycle": {"op", "scope", "title"},
    "block": {"op", "cycle", "title"},
    "brick": {"op", "block", "title", "evidence"},
    "review": {"op", "brick", "verdict", "reason"},
    "close": {"op", "cycle"},
}
_PARENT = {"block": "cycle", "brick": "block", "review": "brick", "close": "cycle"}


def fresh() -> dict:
    return {"cycles": [], "cycle_seq": -1}


def _scopes(actor, members):
    if (type(actor) is not str or not actor.strip() or actor != actor.strip()
            or actor.casefold() in ("admin", "visitor") or type(members) is not dict):
        return ()
    home = members.get(actor)
    if type(home) is not str or home not in _HOMES:
        return ()
    return _COMMON, home


def view(state: dict, actor: str, members: dict[str, str]) -> list:
    """Return a detached snapshot of the resident's local and common cycles."""
    scopes = _scopes(actor, members)
    return [deepcopy(c) for c in state["cycles"] if c["scope"] in scopes]


def _target(state, scopes, kind, target_id):
    if type(target_id) is not int or target_id < 0:
        raise ValueError("Expected a nonnegative integer ID.")
    for cycle in state["cycles"]:
        if cycle["scope"] not in scopes or cycle["status"] != "open":
            continue
        if kind == "cycle" and cycle["id"] == target_id:
            return cycle
        for block in cycle["blocks"]:
            if kind == "block" and block["id"] == target_id:
                return block
            if kind == "brick":
                for brick in block["bricks"]:
                    if brick["id"] == target_id:
                        return brick
    # An inaccessible ID must reveal no more than an unknown ID.
    raise ValueError("No matching item in an open cycle in your scope.")


def change(state: dict, actor: str, command: dict, members: dict[str, str], seq: int) -> None:
    """Apply one event in order. Any refusal leaves the state unchanged."""
    scopes = _scopes(actor, members)
    if not scopes:
        raise ValueError("Only a resident can take part.")
    if type(seq) is not int or seq <= state["cycle_seq"]:
        raise ValueError("Expected a new event sequence number.")
    if type(command) is not dict or type(command.get("op")) is not str:
        raise ValueError("Expected a cycle command.")
    op = command["op"]
    if op not in _FIELDS or command.keys() != _FIELDS[op]:
        raise ValueError("Unknown operation or unexpected command fields.")
    for key in ("title", "evidence", "reason"):
        if key in command:
            text = command[key]
            if type(text) is not str or not text.strip():
                raise ValueError(f"Supply nonempty text for {key}.")
            text.encode("utf-8")  # Reject unpaired surrogates before recording.

    if op == "cycle":
        if type(command["scope"]) is not str or command["scope"] not in scopes:
            raise ValueError("Choose your own subworld or the common scope.")
        state["cycles"].append({"id": seq, "title": command["title"], "scope": command["scope"],
                                "status": "open", "blocks": []})
    else:
        kind = _PARENT[op]
        item = _target(state, scopes, kind, command[kind])
        if op == "block":
            item["blocks"].append({"id": seq, "title": command["title"], "bricks": []})
        elif op == "brick":
            item["bricks"].append({"id": seq, "title": command["title"], "author": actor,
                                   "evidence": command["evidence"], "status": "pending", "reason": ""})
        elif op == "review":
            if item["author"] == actor:
                raise ValueError("A different resident must review this brick.")
            if item["status"] != "pending":
                raise ValueError("This review stands. A revision needs a new brick.")
            verdict = command["verdict"]
            if type(verdict) is not str or verdict not in ("accept", "revise"):
                raise ValueError("Choose accept or revise.")
            item["status"] = "accepted" if verdict == "accept" else "revise"
            item["reason"] = command["reason"]
        else:  # close
            bricks = [b for block in item["blocks"] for b in block["bricks"]]
            if not bricks or any(b["status"] == "pending" for b in bricks):
                raise ValueError("Submit at least one brick and have each reviewed before closing.")
            item["status"] = "closed"
    state["cycle_seq"] = seq
