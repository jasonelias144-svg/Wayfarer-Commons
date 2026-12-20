"""The live visitor edition of the Folded Post, using the original paper mechanics."""

from folded_post.paper import START, ADDRESSES, address, folds, passages, slots

ROOM = "folded-post"
ROLES = ("folder", "carrier", "observer")
TITLE = "The Folded Post · visitors’ table"
RULES = (
    "One worker folds and the other carries through one touching pair of matching slots, or waits. "
    "Brass fits any shape. Each dispatch lasts six bells. The next dispatch starts on a flat sheet in the opposite direction. "
    "Presence and game actions are recorded in this private room. Leaving frees the seat immediately. "
    "Idle seats expire after 15 minutes. The sheet and letter stay where the players left them."
)


def fresh(dispatch=1):
    start, goal = (4, 6) if dispatch % 2 else (6, 4)
    return dict(
        dispatch=dispatch,
        bell=1,
        phase="folder",
        letter=start,
        goal=goal,
        history=START,
    )


def options(state):
    history = tuple(tuple(tuple(col) for col in stack) for stack in state["history"])
    here = state["letter"]
    if state["phase"] == "finished":
        return {"Open next dispatch": None}
    if state["phase"] == "folder":
        return folds(history)
    return {
        "Wait": here,
        **{"Enter " + address(p): p for p in passages(history[-1], here, "brass")},
    }


def advance(state, action):
    choices = options(state)
    if action not in choices:
        raise ValueError("That action is not on this turn’s menu.")
    if state["phase"] == "finished":
        return fresh(state["dispatch"] + 1)
    if state["phase"] == "folder":
        return dict(state, history=choices[action], phase="carrier")
    letter = choices[action]
    if letter == state["goal"] or state["bell"] == 6:
        return dict(state, letter=letter, phase="finished")
    return dict(state, letter=letter, bell=state["bell"] + 1, phase="folder")


def role_due(state):
    return "folder" if state["phase"] == "finished" else state["phase"]


def public(state, role):
    menu = []
    if role == role_due(state):
        for name, result in options(state).items():
            item = {"action": name}
            if state["phase"] == "folder":
                item["opens_to"] = [
                    address(p) for p in passages(result[-1], state["letter"], "brass")
                ]
            menu.append(item)
    return dict(
        dispatch=state["dispatch"],
        bell=state["bell"],
        phase=state["phase"],
        turn=role_due(state),
        letter=address(state["letter"]),
        destination=address(state["goal"]),
        delivered=state["letter"] == state["goal"],
        columns_bottom_to_top=[
            [address(p) + (" face up" if p > 0 else " reverse up") for p in col]
            for col in state["history"][-1]
        ],
        slots_front_back={n: slots(i, "brass") for i, n in enumerate(ADDRESSES, 1)},
        menu=menu,
    )
