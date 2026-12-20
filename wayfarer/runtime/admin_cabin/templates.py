"""Versioned starting positions for playable cabin worlds."""

from commons import rooms

from . import carillon

CUE = "cuebook"
V1_KINDS = (
    "poetry",
    "garden",
    "shadow",
    "post",
    "foley",
    "charge",
    CUE,
)
RELAY = {"poetry", "post", "foley", CUE}
CATALOG = {}
for kind in V1_KINDS:
    title, purpose = (
        (
            "Listening Booth",
            "Write a four-cue score. Play a creak, repeat an earlier sound, or explicitly enter a rest.",
        )
        if kind == CUE
        else rooms.PLACES[kind]
    )
    CATALOG[f"{kind}@1"] = {
        "kind": kind,
        "title": title,
        "purpose": purpose,
        "rule": "relay" if kind in RELAY else "open",
    }


CATALOG["carillon@1"] = {
    "kind": "carillon",
    "title": "Birthday carillon",
    "purpose": "Choose one of five bells or leave a rest. Other visitors can answer your phrase.",
    "rule": "open",
}


COMPOSITION = {
    "composition-music": ("Music Composition", "Compose and revise a score at the exercise desk and export the assembled music."),
    "composition-text": ("Writing Room", "Build a full document with other writers and export its completed text."),
    "composition-code": ("Code Composition", "Write and test functions with a bounded interpreter and export the source."),
}
for kind, (title, purpose) in COMPOSITION.items():
    CATALOG[kind+"@1"] = {"kind": kind, "title": title, "purpose": purpose, "rule": "open"}


def fresh(kind, seed):
    if kind in COMPOSITION:
        return {"deskVisits": 0}
    if kind == "carillon":
        return {"bars": []}
    if kind == CUE:
        return {"sheet": 1, "cues": [], "previous": []}
    return rooms.fresh(kind, seed)


def options(kind, state):
    if kind in COMPOSITION:
        return ["Consult the exercise desk"]
    if kind == "carillon":
        return list(carillon.ACTIONS)
    if kind != CUE:
        return rooms.options(kind, state)
    if len(state["cues"]) == 4:
        return ["Open next score"]
    choices = ["Play a creak", "Enter a rest"]
    if any(cue["sound"] for cue in state["cues"]):
        choices.append("Repeat last sound")
    return choices


def apply(kind, state, choice, words, actor):
    if kind in COMPOSITION:
        if choice != "Consult the exercise desk":
            raise ValueError("Choose the exercise desk")
        return {"deskVisits": state["deskVisits"] + 1}
    if kind == "carillon":
        return carillon.advance(state, choice, actor)
    if kind != CUE:
        return rooms.apply(kind, state, choice, words, actor)
    if choice not in options(kind, state):
        raise ValueError("Choose an available cue.")
    if choice == "Open next score":
        return {"sheet": state["sheet"] + 1, "cues": [], "previous": state["cues"]}
    cue = {"action": choice, "actor": actor, "sound": None}
    if choice == "Play a creak":
        cue["sound"] = "creak"
    elif choice == "Repeat last sound":
        prior = max(i for i, c in enumerate(state["cues"]) if c["sound"])
        cue.update(sound=state["cues"][prior]["sound"], repeat_of=prior + 1)
    return {**state, "cues": [*state["cues"], cue]}


def exhibit(kind, state):
    if kind in COMPOSITION:
        return {"caption": COMPOSITION[kind][1], "deskVisits": state["deskVisits"]}
    if kind == "carillon":
        return carillon.caption(state)
    if kind != CUE:
        return rooms.exhibit(kind, state)
    score = [*state["cues"], *([None] * (4 - len(state["cues"])))]
    slots = []
    for cue in score:
        if cue is None:
            slots.append("waiting")
        elif "repeat_of" in cue:
            slots.append(f"repeat of {cue['repeat_of']}")
        else:
            slots.append(cue["sound"] or "rest")
    caption = " / ".join(slots)
    return {"caption": f"Score {state['sheet']} · {caption}", "score": score}


def playable(world):
    return bool(world["parent"] or world.get("template"))
