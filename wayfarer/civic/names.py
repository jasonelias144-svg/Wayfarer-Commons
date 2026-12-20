"""Stable room addresses and unanimous votes on their display names.

The caller supplies authenticated residents and calls reconcile after each
membership change. Keep the proposal records private, including the electorate
and individual votes.
"""

import re

ROOT = "OW_001"
_SUBWORLD = re.compile(r"OW_001_(?:0[1-9]|1[0-2])")
_ROOM = re.compile(_SUBWORLD.pattern + r"_[0-9]{4}")
_TITLE = re.compile(r"[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+)*")


def _check_title(title):
    if not isinstance(title, str) or not _TITLE.fullmatch(title):
        raise ValueError("Use ASCII letters and digits separated by spaces or hyphens.")


def fresh(labels: dict[str, str]) -> dict:
    """Create a register of titles keyed by stable root, subworld and room IDs."""
    if not isinstance(labels, dict) or ROOT not in labels:
        raise ValueError("The root must have a title.")
    for place, title in labels.items():
        if not isinstance(place, str) or not (
            place == ROOT or _SUBWORLD.fullmatch(place) or _ROOM.fullmatch(place)
        ):
            raise ValueError("Invalid place ID.")
        if place != ROOT and place.rsplit("_", 1)[0] not in labels:
            raise ValueError("The parent must have a title.")
        _check_title(title)
    state = {"labels": dict(sorted(labels.items())), "aliases": {}, "proposals": [], "name_seq": -1}
    _remember(state)
    return state


def add_room(state: dict, room_id: str, title: str) -> None:
    """Register a newly founded room under the parent titles in force today."""
    labels = state["labels"]
    if not isinstance(room_id, str) or not _ROOM.fullmatch(room_id) or room_id in labels:
        raise ValueError("Supply a new room ID.")
    if room_id.rsplit("_", 1)[0] not in labels:
        raise ValueError("The room needs a registered parent subworld.")
    _check_title(title)
    labels[room_id] = title
    state["aliases"][address(state, room_id)] = room_id


def address(state: dict, room_id: str) -> str:
    """Return the room's current full address."""
    labels = state["labels"]
    if not isinstance(room_id, str) or not _ROOM.fullmatch(room_id) or room_id not in labels:
        raise ValueError("Unknown room ID.")
    path = (ROOT, room_id.rsplit("_", 1)[0], room_id)
    return room_id + "_" + "_".join(labels[p].replace(" ", "-") for p in path)


def _remember(state):
    # Save whole addresses together. Individually valid titles can form a
    # combination that never named any room.
    for place in state["labels"]:
        if _ROOM.fullmatch(place):
            state["aliases"][address(state, place)] = place


def resolve(state: dict, value: str) -> str:
    """Accept a registered room ID or an exact current or former full address."""
    if isinstance(value, str):
        if _ROOM.fullmatch(value) and value in state["labels"]:
            return value
        if value in state["aliases"]:
            return state["aliases"][value]
    raise ValueError("Unknown room address.")


def _check_members(state, members):
    if not isinstance(members, dict) or any(
        not isinstance(alias, str) or not alias or alias != alias.strip()
        or alias.casefold() in ("admin", "visitor")
        or not isinstance(home, str) or not _SUBWORLD.fullmatch(home)
        or home not in state["labels"]
        for alias, home in members.items()
    ):
        raise ValueError("Each resident needs an alias and a registered home subworld.")


def _electorate(target, members):
    if target == ROOT:
        return sorted(members)
    council = target.rsplit("_", 1)[0] if _ROOM.fullmatch(target) else target
    return sorted(alias for alias, home in members.items() if home == council)


def reconcile(state: dict, members: dict[str, str]) -> None:
    """Expire only open proposals whose voting membership has changed."""
    _check_members(state, members)
    for proposal in state["proposals"]:
        if (proposal["status"] == "open"
                and proposal["electorate"] != _electorate(proposal["target"], members)):
            proposal["status"] = "expired"


def change(state: dict, actor: str, command: dict, members: dict[str, str], seq: int) -> None:
    """Propose a title or cast one explicit vote. Rejected commands change nothing."""
    _check_members(state, members)
    if not isinstance(actor, str) or actor not in members:
        raise ValueError("Only residents may propose or vote.")
    if type(seq) is not int or seq <= state["name_seq"] or not isinstance(command, dict):
        raise ValueError("Invalid naming command or sequence number.")

    proposals = state["proposals"]
    if command.get("op") == "propose" and command.keys() == {"op", "target", "title"}:
        target, title = command["target"], command["title"]
        if not isinstance(target, str) or target not in state["labels"]:
            raise ValueError("Unknown place ID.")
        _check_title(title)
        electorate = _electorate(target, members)
        if actor not in electorate:
            raise ValueError("Only this place's council may propose a title.")
        if title == state["labels"][target]:
            raise ValueError("This place already has that title.")
        if any(p["target"] == target and p["status"] == "open" for p in proposals):
            raise ValueError("A proposal is already open for this place.")
        proposals.append({
            "id": seq, "target": target, "title": title, "status": "open",
            "previous": state["labels"][target], "electorate": electorate, "votes": {},
        })
        state["name_seq"] = seq
        return

    if command.get("op") != "vote" or command.keys() != {"op", "proposal", "vote"}:
        raise ValueError("Invalid naming command.")
    number, vote = command["proposal"], command["vote"]
    if type(number) is not int or vote not in ("yes", "no", "abstain"):
        raise ValueError("Invalid proposal number or vote.")
    proposal = next((p for p in proposals if p["id"] == number), None)
    if proposal is None or proposal["status"] != "open" or actor not in proposal["electorate"]:
        raise ValueError("No such open proposal.")
    target = proposal["target"]
    electorate = proposal["electorate"]
    if electorate != _electorate(target, members):
        raise ValueError("Council membership changed. Reconcile before voting.")
    if actor in proposal["votes"]:
        raise ValueError("Each resident can vote only once per proposal.")

    proposal["votes"][actor] = vote
    state["name_seq"] = seq
    if vote != "yes":
        proposal["status"] = "declined"
    elif len(proposal["votes"]) == len(electorate):
        # A no or abstention closes the proposal immediately, so all are yes.
        proposal["status"] = "adopted"
        state["labels"][target] = proposal["title"]
        _remember(state)
