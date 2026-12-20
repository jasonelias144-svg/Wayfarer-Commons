"""A concertina postal district. All transitions use integer stacks of two-sided paper."""

from collections import deque
from functools import lru_cache

ADDRESSES = ("Quay", "Bakery", "Kiln", "Baths", "Clock", "Dyehouse", "Arcade", "Loft")
# Each pair gives slots on the printed face and the back, in that order.
SLOTS = (
    ("reed", "moon"),
    ("key", "reed"),
    ("moon", "key"),
    ("reed", "key"),
    ("key", "moon"),
    ("moon", "reed"),
    ("reed", "moon"),
    ("key", "reed"),
)
MODES = ("matched", "brass", "open")
FLAT = tuple((i + 1,) for i in range(len(ADDRESSES)))
START = (FLAT,)
PAUSE = "Leave as is"
UNFOLD = "Undo last fold"


def address(panel):
    return ADDRESSES[abs(panel) - 1]


def slots(panel, mode):
    front, back = SLOTS[abs(panel) - 1]
    if mode == "brass" and abs(panel) in (3, 7):
        back = "brass"
    return (front, back) if panel > 0 else (back, front)


@lru_cache(maxsize=24000)
def creases(stack):
    changes = {}
    for width in range(1, len(stack) // 2 + 1):
        for left in (True, False):
            columns = list(stack if left else reversed(stack))
            for i, moving in enumerate(columns[:width]):
                at = 2 * width - 1 - i
                columns[at] += tuple(-p for p in reversed(moving))
            after = columns[width:]
            side = "Left" if left else "Right"
            changes[f"{side} {width}"] = tuple(after if left else reversed(after))
    return changes


def folds(history):
    actions = {PAUSE: history}
    if len(history) > 1:
        actions[UNFOLD] = history[:-1]
    actions.update(
        {name: history + (new,) for name, new in creases(history[-1]).items()}
    )
    return actions


@lru_cache(maxsize=48000)
def passages(stack, panel, mode):
    if mode not in MODES:
        raise ValueError("unknown slot law")
    for column in stack:
        for i, p in enumerate(column):
            if abs(p) != panel:
                continue
            doors = []
            for j in (i - 1, i + 1):
                if not 0 <= j < len(column):
                    continue
                q = column[j]
                up, down = (q, p) if j > i else (p, q)
                upper_back = slots(up, mode)[1]
                lower_front = slots(down, mode)[0]
                if (
                    mode == "open"
                    or upper_back == lower_front
                    or "brass" in (upper_back, lower_front)
                ):
                    doors.append(abs(q))
            return tuple(doors)
    raise ValueError("letter is off the paper")


def reachable(start, mode, bells):
    """Shortest witness for every address reachable from the flat sheet within the limit."""
    initial = (START, start)
    queue = deque([(initial, ())])
    seen = {initial}
    routes = {}
    while queue:
        (history, panel), route = queue.popleft()
        if len(route) == bells:
            continue
        for name, new in folds(history).items():
            for dest in (panel, *passages(new[-1], panel, mode)):
                state = (new, dest)
                if state in seen:
                    continue
                seen.add(state)
                plan = route + ((name, dest),)
                if dest != start:
                    routes.setdefault(dest, plan)
                queue.append((state, plan))
    return routes


def backward_stamp(out, mode):
    """Read an outward stamp backwards on fresh flat paper, copying crease names literally."""
    history = START
    position = out[-1]["after"]
    for i, row in enumerate(reversed(out), 1):
        action = row["fold"]
        options = folds(history)
        if action not in options:
            return dict(
                worked=False, bell=i, reason=f"{action} unavailable", position=position
            )
        history = options[action]
        want = row["before"]
        if want not in (position, *passages(history[-1], position, mode)):
            return dict(
                worked=False,
                bell=i,
                reason=f"no open slot to {address(want)}",
                position=position,
            )
        position = want
    return dict(worked=True, bell=len(out), reason="arrived", position=position)
