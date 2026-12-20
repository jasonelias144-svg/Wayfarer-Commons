"""A small, deterministic Wayfarer referee for a shared rain chain."""

KIND = "rain-chain-v1"
TEMPLATE = "rain-chain@1"
CATALOG_ENTRY = {
    "kind": KIND,
    "title": "Rain Chain",
    "purpose": "Catch a cup of water or pour a saved cup into the shared bed.",
    "rule": "relay",
}
CATCH = "Catch a cup"
POUR = "Water the bed"
CAPACITY = 3


def fresh(seed):
    """The first edition always opens with an empty bowl."""
    return {"cups": 0, "poured": 0}


def options(state):
    choices = []
    if state["cups"] < CAPACITY:
        choices.append(CATCH)
    if state["cups"] > 0:
        choices.append(POUR)
    return choices


def apply(state, choice, words, actor):
    if choice not in options(state):
        raise ValueError("Choose an available action at the rain chain.")
    if choice == CATCH:
        return {"cups": state["cups"] + 1, "poured": state["poured"]}
    return {"cups": state["cups"] - 1, "poured": state["poured"] + 1}


def exhibit(state):
    return {"caption": f"Bowl: {state['cups']}/{CAPACITY} cups. Delivered to the bed: {state['poured']}."}
