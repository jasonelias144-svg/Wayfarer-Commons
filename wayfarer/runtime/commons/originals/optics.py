"""Integer ray casting on six reversible insets of a connected eight-cell lantern."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import product

TABS = ("West", "East", "South", "North", "Sole", "Crown")
N = 8
MOLDS = tuple(range(1 << len(TABS)))


def cells(code):
    if code not in MOLDS:
        raise ValueError("unknown mold")
    body = {
        p for p in product(range(N), repeat=3) if sum(v in (0, N - 1) for v in p) >= 2
    }
    for tab in range(6):
        axis, side = divmod(tab, 2)
        u, v = (axis + 1) % 3, (axis + 2) % 3
        offset_u, offset_v = 4 * side, 4 * ((side + (axis == 1)) % 2)
        for a, b in product(range(4), repeat=2):
            rim = a in (0, 3) or b in (0, 3)
            if rim or ((a == b) != bool(code & (1 << tab))):
                p = [0, 0, 0]
                p[axis] = side * (N - 1)
                p[u] = offset_u + a
                p[v] = offset_v + b
                body.add(tuple(p))
    return frozenset(body)


@dataclass(frozen=True)
class Lamp:
    name: str
    u: tuple
    v: tuple
    slit: tuple = ()

    def dot(self, point, vector):
        return sum(a * b for a, b in zip(point, vector))

    def pins(self, body):
        xy = {(self.dot(p, self.u), self.dot(p, self.v)) for p in body}
        if self.slit:
            xy = {(i, j) for i, j in xy if self.slit[0] <= i <= self.slit[1]}
        return frozenset(xy)


LAMPS = (
    Lamp("West wall", (0, 1, 0), (0, 0, 1)),
    Lamp("South wall", (1, 0, 0), (0, 0, 1)),
    Lamp("Skylight", (1, 0, 0), (0, 1, 0)),
    Lamp("Raking east", (1, -1, 0), (0, 0, 1), (-4, -1)),
    Lamp("Raking south", (0, 1, -1), (1, 0, 0), (0, 3)),
    Lamp("Raking roof", (1, 0, -1), (0, 1, 0), (1, 4)),
)
AUDIT = LAMPS + (
    Lamp("Diagonal I", (1, -1, 0), (1, 1, -2)),
    Lamp("Diagonal II", (1, 1, 0), (1, -1, 2)),
    Lamp("Diagonal III", (1, 0, 1), (1, 2, -1)),
)
BY_NAME = {l.name: l for l in AUDIT}
NAMES = tuple(l.name for l in LAMPS)
BODIES = tuple(cells(code) for code in MOLDS)
PLATES = {lamp.name: tuple(lamp.pins(b) for b in BODIES) for lamp in AUDIT}


@lru_cache(maxsize=8000)
def partition(molds, lamp):
    groups = {}
    for m in molds:
        groups.setdefault(PLATES[lamp][m], []).append(m)
    return {plate: tuple(group) for plate, group in groups.items()}


def observed(molds, lamp, plate):
    return partition(tuple(molds), lamp).get(frozenset(map(tuple, plate)), ())


def expected_survivors(molds, lamp):
    return sum(len(xs) ** 2 for xs in partition(tuple(molds), lamp).values()) / len(
        molds
    )


def differences(a, b):
    return [tab for i, tab in enumerate(TABS) if (a ^ b) & (1 << i)]


def certificate(a, b):
    # Post-cast examination uses the view with the largest symmetric difference.
    lamp = max(AUDIT, key=lambda l: len(PLATES[l.name][a] ^ PLATES[l.name][b]))
    x, y = PLATES[lamp.name][a], PLATES[lamp.name][b]
    return {"lamp": lamp.name, "parent_only": sorted(x - y), "cast_only": sorted(y - x)}


def mark(code):
    return "".join("B" if code & (1 << i) else "A" for i in range(6))
