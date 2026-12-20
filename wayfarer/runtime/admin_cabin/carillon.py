"""A public score built from individually attributed bell and rest choices."""

TONES = {"C": 0, "D": 2, "E": 4, "G": 7, "A": 9}
REST = "Leave a rest"
ACTIONS = tuple("Ring " + p for p in TONES) + (REST,)


def advance(state, action, actor):
    if action not in ACTIONS:
        raise ValueError("Choose a bell or a rest.")
    return {"bars": state["bars"] + [{"choice": action, "actor": actor}]}


def caption(state):
    bars = state["bars"]
    last = ", ".join(f"{b['actor']} · {b['choice']}" for b in bars[-3:])
    return {
        "caption": f"{len(bars)} beats scored. {last}"
        if bars
        else "An empty staff. Five bells and a rest are available."
    }
