"""Adapters for the private expedition's new tables of existing Open Worlds."""

from dataclasses import asdict

from world_visits import foley, table
from .originals import charge, garden, optics, poetry

PLACES = {
    "hub": ("Lantern Quay", "Meet the residents, find an island or open a new door."),
    "post": (
        "The Folded Post",
        "Fold a paper city and carry its letter through matching mail slots.",
    ),
    "foley": (
        "The Foley House",
        "Choose three sounds for each of two readings of The Spare Key.",
    ),
    "poetry": (
        "The Poetry Rooms",
        "Leave a line for the next visitor. Finish a poem together.",
    ),
    "shadow": (
        "Shadow Foundry",
        "Change a lantern mold and cast its shadow with a different lamp.",
    ),
    "garden": (
        "Fractal Garden",
        "Tend two planes of living branches. Water, plant or place a field stone.",
    ),
    "charge": (
        "Charge Walk",
        "Switch two invented elements' charges to bond, move and return with gold.",
    ),
}
KINDS = tuple(k for k in PLACES if k != "hub")


def fresh(kind, seed):
    if kind == "post":
        return table.fresh()
    if kind == "foley":
        return foley.fresh()
    if kind == "shadow":
        return {
            "mold": 0,
            "lamp": optics.NAMES[0],
            "pins": len(optics.PLATES[optics.NAMES[0]][0]),
        }
    if kind == "poetry":
        return {"lines": [], "last_poem": [], "poems": 0}
    if kind == "charge":
        return {"beads": asdict(charge.State()), "tick": 0, "home": False}
    if kind == "garden":
        return {"seed": seed, "moves": [], "edition": 1}
    return {}


# An expedition bed applies the original growth law after each act of tending.
# The room log is authoritative; this cache can always be thrown away.
_gardens = {}


def bed(state):
    seed = state["seed"] + state["edition"]
    path = tuple(tuple(p) for p in state["moves"])
    cached = _gardens.get(seed)
    if cached and path[: len(cached[0])] == cached[0]:
        old, g = cached
    else:
        old, g = (), garden.Garden(seed)
    for actor, act in path[len(old) :]:
        g.tend(actor, act)
        for _ in range(2):
            g.step()
    _gardens[seed] = path, g
    return g


def options(k, s):
    if k == "post":
        return list(table.options(s))
    if k == "foley":
        return [a["action"] for a in foley.public(s, foley.role_due(s))["menu"]]
    if k == "garden":
        return bed(s).choices()
    if k == "charge":
        return (
            ["Start a new trail"]
            if s["home"]
            else [f"{a} / {b}" for a in charge.CHARGES for b in charge.CHARGES]
        )
    if k == "poetry":
        return ["Write a line"]
    if k == "shadow":
        return ["Turn " + t for t in optics.TABS] + [
            "Cast " + lamp for lamp in optics.NAMES
        ]
    return []


def apply(k, s, choice, words, actor):
    if choice not in options(k, s):
        raise ValueError("That choice is no longer available.")
    if k == "post":
        return table.advance(s, choice)
    if k == "foley":
        return foley.advance(s, choice)
    if k == "garden":
        return {**s, "moves": [*s["moves"], [actor, choice]]}
    if k == "charge":
        if choice == "Start a new trail":
            return fresh(k, 0)
        pair = [charge.CHARGES[a] for a in choice.split(" / ")]
        result, frame = charge.step(
            charge.State(**s["beads"]), pair, charge.Track(), s["tick"] + 1
        )
        return dict(beads=asdict(result), tick=frame["tick"], home=frame["home"])
    if k == "shadow":
        code = s["mold"]
        lamp = s["lamp"]
        if choice.startswith("Turn "):
            code ^= 1 << optics.TABS.index(choice[5:])
        else:
            lamp = choice[5:]
        return {"mold": code, "lamp": lamp, "pins": len(optics.PLATES[lamp][code])}
    if k == "poetry":
        line = poetry.offer(words)
        r = poetry.Room(
            "quay",
            "At the Quay",
            "topic",
            "What crossed the water?",
            poetry.Charter("couplet", "free", 16),
        )
        err = poetry.check_line(r, [v[1] for v in s["lines"]], line, delivery="page")
        if err:
            raise ValueError(err)
        lines = [*s["lines"], [actor, line]]
        if len(lines) == 2:
            return dict(lines=[], last_poem=lines, poems=s["poems"] + 1)
        return {**s, "lines": lines}
    raise ValueError("Choose an island activity.")


def exhibit(k, s):
    if k == "post":
        v = table.public(s, table.role_due(s))
        return {
            "caption": f"Letter at {v['letter']} · destination {v['destination']} · bell {v['bell']}",
            "turn": v["turn"],
        }
    if k == "foley":
        v = foley.public(s, foley.role_due(s))
        return {
            "caption": v.get("cue", "Both soundtracks are sealed"),
            "brief": v.get("brief"),
            "turn": v["turn"],
            "cuts": s["cuts"],
        }
    if k == "shadow":
        return {
            "caption": f"{optics.mark(s['mold'])} · {s['lamp']} · {s['pins']} pins",
            "plate": sorted(optics.PLATES[s["lamp"]][s["mold"]]),
        }
    if k == "charge":
        return {
            "caption": f"Beads at {s['beads']['a']} and {s['beads']['b']} · "
            + ("bonded" if s["beads"]["bonded"] else "separate"),
            **s,
        }
    if k == "garden":
        g = bed(s)
        stats = g.stats()
        return {
            "caption": f"{stats['rooted']} rooted · {stats['living_segments']} branches · day {g.tick}",
            "stats": stats,
            "beds": g.decisions(),
        }
    if k == "poetry":
        return {
            "caption": f"{s['poems']} completed · {len(s['lines'])} of two lines on the page",
            **s,
        }
    return {"caption": "A path leads from the quay to every original island."}
