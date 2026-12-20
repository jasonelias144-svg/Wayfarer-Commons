"""An artificial two-layer garden. Coordinates, charges and resources are in garden units."""

import hashlib
import json
import math
import random
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

W, H, CELL = 640, 384, 8
TAU = 2 * math.pi
ACTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
SEASON = 240
TRIALS = ("open", "still", "separate", "untended")


def bound(x, lo, hi):
    return max(lo, min(hi, x))


def bearing(x, y):
    return math.atan2(y, x)


@dataclass(frozen=True)
class Traits:
    # Successive daughter limbs inherit a turn, contraction, tropism and field sensitivity.
    turn: float
    scale: float
    light: float
    water: float
    charge: float

    def values(self):
        return [
            round(x, 6)
            for x in (self.turn, self.scale, self.light, self.water, self.charge)
        ]


@dataclass
class Tip:
    x: float
    y: float
    angle: float
    depth: int
    left: int


@dataclass
class Plant:
    id: int
    plane: int
    x: float
    y: float
    traits: Traits
    born: int
    lifespan: int
    generation: int
    parents: tuple
    tips: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    crossed: int = -10000
    fruited: bool = False


@dataclass
class Raft:
    plant: Plant
    x: float
    y: float
    vx: float = 0
    vy: float = 0
    age: int = 0
    distance: float = 0
    reward: float = 0
    last_action: int = 0
    # Four direction contexts, four electrode settings. Learned while afloat.
    q: list = field(default_factory=lambda: [[0.0] * 4 for _ in range(4)])
    visits: list = field(default_factory=lambda: [[0] * 4 for _ in range(4)])


class Habitat:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        yy, xx = np.mgrid[: H // CELL, : W // CELL]
        self.xx = xx.astype(float)
        self.yy = yy.astype(float)
        phase = self.rng.random() * TAU
        self.rock = np.clip(
            0.52
            + 0.22 * np.sin(xx * 0.145 + phase)
            + 0.14 * np.cos(yy * 0.27 - xx * 0.08)
            + 0.09 * np.sin(yy * 0.6 + xx * 0.19),
            0.08,
            0.95,
        )
        self.soil = self.rock.copy()
        self.water = 0.27 + 0.22 * (1 - self.rock)
        self.shade = np.zeros_like(self.soil)
        self.light = np.ones_like(self.soil) * 0.5
        self.springs = [(124.0, 104.0), (480.0, 260.0)]
        self.poles = []
        self.habitat = np.zeros_like(self.soil)
        self.dx = self.habitat.copy()
        self.dy = self.dx.copy()
        self.sun = (W / 2.0, 50.0)
        self.climate = 1.0
        self.update(0)

    def patch(self, array, x, y, radius, amount):
        cx, cy = x / CELL, y / CELL
        x0 = max(0, int(cx - radius * 2))
        x1 = min(array.shape[1], int(cx + radius * 2) + 1)
        y0 = max(0, int(cy - radius * 2))
        y1 = min(array.shape[0], int(cy + radius * 2) + 1)
        sl = np.s_[y0:y1, x0:x1]
        array[sl] += amount * np.exp(
            -((self.xx[sl] - cx) ** 2 + (self.yy[sl] - cy) ** 2) / (2 * radius**2)
        )
        np.clip(array[sl], 0, 1, out=array[sl])

    def update(self, t):
        angle = t * TAU / SEASON
        self.sun = (
            W * (0.5 + 0.40 * math.sin(angle)),
            H * (0.43 + 0.30 * math.cos(0.5 * angle)),
        )
        self.light = np.clip(
            0.21
            + 0.79
            * np.exp(
                -(
                    (self.xx * CELL - self.sun[0]) ** 2
                    + (self.yy * CELL - self.sun[1]) ** 2
                )
                / (2 * 166**2)
            )
            - 0.18 * self.shade,
            0.06,
            1,
        )
        if t % 32 == 0:
            self.climate = 0.8 + 0.37 * math.sin(angle * 0.47)
            self.patch(
                self.water,
                self.rng.uniform(0, W),
                self.rng.uniform(0, H),
                self.rng.uniform(3, 7),
                self.rng.uniform(0.18, 0.46) * self.climate,
            )
        w = np.pad(self.water, 1, mode="edge")
        near = (w[:-2, 1:-1] + w[2:, 1:-1] + w[1:-1, :-2] + w[1:-1, 2:]) * 0.25
        self.water = np.clip(
            0.76 * self.water
            + 0.24 * near
            + 0.009 * (1 - self.rock) * self.climate
            - 0.009 * self.light,
            0,
            1,
        )
        for x, y in self.springs:
            self.patch(self.water, x, y, 3.3, 0.023)
        self.soil = np.clip(self.soil + 0.012 * (self.rock - self.soil), 0, 1)
        self.shade *= 0.95
        self.habitat = 0.38 * self.light + 0.39 * self.water + 0.23 * self.soil
        self.dy, self.dx = np.gradient(self.habitat)
        self.poles = [p for p in self.poles if p[2] > t]

    @staticmethod
    def site(x, y):
        return int(bound(y // CELL, 0, H // CELL - 1)), int(
            bound(x // CELL, 0, W // CELL - 1)
        )

    def field_angle(self, x, y, t):
        a = 0.55 * math.sin(t / 130) + 0.44 * math.sin(x / 94 + y / 67)
        for px, py, expiry, sign in self.poles:
            a += sign * 1.4 * math.exp(-((x - px) ** 2 + (y - py) ** 2) / (2 * 108**2))
        return a

    def target(self, x, y):
        j, i = self.site(x, y)
        return float(self.dx[j, i]), float(self.dy[j, i])


def pulse(raft, site, t, rng, mode):
    """Integrate force once on a bonded four-site seed. No direct position command."""
    x, y = raft.x, raft.y
    a = site.field_angle(x, y, t)
    c, s = math.cos(a), math.sin(a)
    gx, gy = site.target(x, y)
    projections = (gx * c + gy * s, -gx * c - gy * s, -gx * s + gy * c, gx * s - gy * c)
    context = max(range(4), key=projections.__getitem__)
    menu = raft.q[context]
    counts = raft.visits[context]
    untried = [i for i in range(4) if counts[i] == 0]
    if mode == "random" or rng.random() < 0.12:
        act = rng.randrange(4)
    elif untried:
        act = rng.choice(untried)
    else:
        act = max(range(4), key=menu.__getitem__)
    px, py = ACTIONS[act] if mode != "still" else (0, 0)
    # Two electrode pairs couple to perpendicular local field modes.
    raft.vx = 0.45 * raft.vx + 1.95 * (px * c - py * s)
    raft.vy = 0.45 * raft.vy + 1.95 * (px * s + py * c)
    raft.x = bound(x + raft.vx, 5, W - 5)
    raft.y = bound(y + raft.vy, 5, H - 5)
    dx, dy = raft.x - x, raft.y - y
    distance = math.hypot(dx, dy)
    mag = math.hypot(gx, gy)
    reward = (gx * dx + gy * dy) / (3.55 * mag) if mag > 1e-8 else 0
    counts[act] += 1
    menu[act] += 0.38 * (reward - menu[act])
    raft.reward += reward
    raft.distance += distance
    raft.age += 1
    raft.last_action = act


class Garden:
    def __init__(self, seed=271127, condition="open", emit=None):
        if condition not in TRIALS:
            raise ValueError("unknown condition")
        self.seed = seed
        self.condition = condition
        self.rng = random.Random(seed)
        self.motion_rng = random.Random(seed + 807)
        self.keep_rng = random.Random(seed + 193)
        self.land = Habitat(seed + 29)
        self.tick = 0
        self.serial = 0
        self.plants = {}
        self.rafts = {}
        self.grid = {}
        self.bank = [[], []]
        self.count = Counter()
        self.emit = emit
        self.recent = []
        self.maxdepth = 0
        self.walk_record = 0.0
        self.birth_count = 0
        for k in range(15):
            x = 64 + (k % 5) * 128 + self.rng.uniform(-17, 17)
            y = 66 + (k // 5) * 121 + self.rng.uniform(-14, 14)
            for plane in range(2):
                p = self.new_plant(
                    plane,
                    x + (-1 if plane == 0 else 1) * self.rng.uniform(4, 12),
                    y + self.rng.uniform(-8, 8),
                    self.wild(plane),
                    (),
                    0,
                )
                self.root(p, "opening")
                self.bank[plane].append((p.traits, p.id, p.generation))
        self.note(
            "opening",
            seed=seed,
            condition=condition,
            planes=2,
            world=[W, H],
            rooted=len(self.plants),
        )

    def note(self, kind, **fields):
        e = {"tick": self.tick, "kind": kind, **fields}
        if self.emit:
            self.emit(e)
        if kind in ("hybrid", "landing", "garden", "germination"):
            self.recent = (self.recent + [e])[-10:]

    def wild(self, plane):
        r = self.rng
        return Traits(
            r.uniform(0.37, 0.71) if plane == 0 else r.uniform(0.78, 1.18),
            r.uniform(0.64, 0.83),
            r.uniform(0.2, 0.86),
            r.uniform(0.32, 1.05),
            r.uniform(-1.0, 1.0),
        )

    def offspring(self, a, b):
        # Independently inherited traits, small bounded mutations, permanently logged at birth.
        lim = ((0.30, 1.29), (0.62, 0.87), (0.15, 1.15), (0.15, 1.15), (-1.0, 1.0))
        child = []
        for x, y, (lo, hi) in zip(a.values(), b.values(), lim):
            w = self.rng.uniform(0.22, 0.78)
            child.append(
                bound(
                    x * w + y * (1 - w) + self.rng.gauss(0, (hi - lo) * 0.035), lo, hi
                )
            )
        return Traits(*child)

    def new_plant(self, plane, x, y, traits, parents, generation):
        self.serial += 1
        return Plant(
            self.serial,
            plane,
            x,
            y,
            traits,
            self.tick,
            self.rng.randint(130, 220),
            generation,
            parents,
        )

    def root(self, p, reason):
        p.born = self.tick
        self.plants[p.id] = p
        a = self.rng.uniform(-math.pi, math.pi)
        p.tips = [
            Tip(p.x, p.y, a + i * TAU / 3, 0, self.rng.randint(5, 9)) for i in range(3)
        ]
        self.count["rooted_" + reason] += 1
        self.note(
            "root",
            id=p.id,
            plane=p.plane,
            parents=p.parents,
            generation=p.generation,
            traits=p.traits.values(),
            at=[round(p.x, 2), round(p.y, 2)],
            source=reason,
        )

    def crossing(self, p, x, y):
        if (
            self.condition == "separate"
            or self.tick - p.crossed < 28
            or len(self.rafts) >= 20
            or len(self.plants) + len(self.rafts) >= 90
        ):
            return
        ix, iy = int(x // 8), int(y // 8)
        for dx, dy in (
            (0, 0),
            (-1, 0),
            (1, 0),
            (0, 1),
            (0, -1),
            (-1, -1),
            (-1, 1),
            (1, -1),
            (1, 1),
        ):
            hit = self.grid.get((1 - p.plane, ix + dx, iy + dy))
            if hit is None:
                continue
            oid, ox, oy = hit
            o = self.plants.get(oid)
            if (
                o is None
                or self.tick - o.crossed < 28
                or oid in p.parents
                or p.id in o.parents
            ):
                continue
            gap = math.hypot(x - ox, y - oy)
            if gap > 6:
                continue
            self.count["contact_opportunities"] += 1
            if self.rng.random() > 0.047:
                return
            traits = self.offspring(p.traits, o.traits)
            child = self.new_plant(
                self.rng.randrange(2),
                x,
                y,
                traits,
                (p.id, o.id),
                max(p.generation, o.generation) + 1,
            )
            self.rafts[child.id] = Raft(child, x, y)
            p.crossed = o.crossed = self.tick
            self.count["hybrids"] += 1
            self.note(
                "hybrid",
                id=child.id,
                parents=child.parents,
                planes=[p.plane, o.plane],
                gap=round(gap, 2),
                at=[round(x, 2), round(y, 2)],
                traits=traits.values(),
                generation=child.generation,
            )
            return

    def grow(self, p):
        t = p.traits
        for tip in p.tips[: min(3, len(p.tips))]:
            p.tips.remove(tip)
            j, i = self.land.site(tip.x, tip.y)
            h = self.land
            food = 0.22 * h.light[j, i] + 0.44 * h.water[j, i] + 0.34 * h.soil[j, i]
            if self.rng.random() > min(0.92, 0.15 + food):
                p.tips.append(tip)
                continue
            a = tip.angle
            sun = bearing(h.sun[0] - tip.x, h.sun[1] - tip.y)
            yw, xw = h.water.shape
            wx = h.water[j, min(xw - 1, i + 1)] - h.water[j, max(0, i - 1)]
            wy = h.water[min(yw - 1, j + 1), i] - h.water[max(0, j - 1), i]
            angle_field = h.field_angle(tip.x, tip.y, self.tick)
            a += (
                0.115 * t.light * math.sin(sun - a)
                + 0.19 * t.water * (wy * math.cos(a) - wx * math.sin(a)) / 0.13
                + 0.042 * t.charge * math.sin(angle_field - a)
                + self.rng.gauss(0, 0.048)
            )
            length = 4.5 * (t.scale ** min(4, tip.depth)) + 0.78
            x = tip.x + math.cos(a) * length
            y = tip.y + math.sin(a) * length
            if not (3 < x < W - 3 and 3 < y < H - 3):
                continue
            p.segments.append((tip.x, tip.y, x, y, tip.depth))
            self.count["segments"] += 1
            self.maxdepth = max(self.maxdepth, tip.depth)
            h.water[j, i] = max(0, h.water[j, i] - 0.013)
            h.soil[j, i] = max(0, h.soil[j, i] - 0.004)
            h.shade[j, i] = min(1.0, h.shade[j, i] + 0.12)
            self.crossing(p, x, y)
            self.grid[(p.plane, int(x // 8), int(y // 8))] = (p.id, x, y)
            if tip.left > 1:
                p.tips.append(Tip(x, y, a, tip.depth, tip.left - 1))
            elif tip.depth < 6:
                for side in (-1, 1):
                    d = tip.depth + 1
                    p.tips.append(
                        Tip(
                            x,
                            y,
                            a + side * t.turn * self.rng.uniform(0.87, 1.13),
                            d,
                            max(2, round(8 * t.scale**d)),
                        )
                    )
                self.count["forks"] += 1

    def station(self, n):
        return (W * (0.17 + 0.33 * (n % 3)), H * (0.25 + 0.50 * (n // 3)))

    def choices(self):
        verbs = ["water", "place field stone"]
        if len(self.plants) + len(self.rafts) < 90:
            verbs += ["seed amber", "seed teal"]
        return ["leave wild"] + [
            f"{verb} at bed {i + 1}" for verb in verbs for i in range(6)
        ]

    def tend(self, actor, act):
        if act not in self.choices():
            raise ValueError("invalid garden action")
        success = False
        if act != "leave wild":
            verb, bed = act.split(" at bed ")
            x, y = self.station(int(bed) - 1)
            if verb == "water":
                self.land.patch(self.land.water, x, y, 5, 0.52)
                success = True
            elif verb == "place field stone":
                sign = self.keep_rng.choice((-1, 1))
                self.land.poles.append((x, y, self.tick + 110, sign))
                success = True
            elif len(self.plants) + len(self.rafts) < 90:
                p = self.new_plant(
                    int(verb == "seed teal"),
                    x + self.keep_rng.uniform(-14, 14),
                    y + self.keep_rng.uniform(-14, 14),
                    self.wild(int(verb == "seed teal")),
                    (),
                    0,
                )
                self.root(p, "gardener")
                success = True
        self.count["gardener_turns"] += 1
        self.note("garden", actor=actor, action=act, applied=success)

    def step(self):
        self.tick += 1
        if self.tick % 4 == 0:
            self.land.update(self.tick)
        for p in list(self.plants.values()):
            if self.tick - p.born >= p.lifespan:
                self.land.patch(self.land.soil, p.x, p.y, 1.7, 0.18)
                self.count["composted"] += 1
                del self.plants[p.id]
                continue
            if len(p.segments) < 260 and p.tips:
                self.grow(p)
            if len(p.segments) > 54 and not p.fruited:
                reserve = self.bank[p.plane]
                reserve.append((p.traits, p.id, p.generation))
                if len(reserve) > 100:
                    reserve.pop(0)
                p.fruited = True
        for id, r in list(self.rafts.items()):
            pulse(
                r,
                self.land,
                self.tick,
                self.motion_rng,
                "still" if self.condition == "still" else "learn",
            )
            if r.age < 26 or (
                r.age < 52 and self.land.habitat[self.land.site(r.x, r.y)] < 0.49
            ):
                continue
            p = r.plant
            displacement = math.hypot(r.x - p.x, r.y - p.y)
            p.x, p.y = r.x, r.y
            self.walk_record = max(self.walk_record, displacement)
            self.count["learning_updates"] += sum(map(sum, r.visits))
            self.note(
                "landing",
                id=id,
                age=r.age,
                at=[round(r.x, 2), round(r.y, 2)],
                distance=round(r.distance, 2),
                displacement=round(displacement, 2),
                reward=round(r.reward, 3),
                field_updates=sum(map(sum, r.visits)),
            )
            self.root(p, "landing")
            del self.rafts[id]
        if self.tick % 8 == 0:
            for plane in range(2):
                population = sum(p.plane == plane for p in self.plants.values())
                if (
                    len(self.plants) + len(self.rafts) >= 90
                    or population >= 24
                    or not self.bank[plane]
                ):
                    continue
                # Regeneration uses actual stored seeds; finite reserve is visible in telemetry.
                if population >= 9 and self.rng.random() > 0.28:
                    continue
                bank = self.bank[plane]
                old, parent, gen = bank.pop(self.rng.randrange(len(bank)))
                x = self.rng.uniform(25, W - 25)
                y = self.rng.uniform(25, H - 25)
                p = self.new_plant(
                    plane, x, y, self.offspring(old, old), (parent,), gen + 1
                )
                self.root(p, "bank")
                self.note("germination", id=p.id, parent=parent)
        if self.tick % 48 == 0:
            self.grid = {k: h for k, h in self.grid.items() if h[0] in self.plants}

    def stats(self):
        return dict(
            tick=self.tick,
            rooted=len(self.plants),
            planes=[sum(p.plane == i for p in self.plants.values()) for i in range(2)],
            mobile=len(self.rafts),
            bank=[len(x) for x in self.bank],
            living_segments=sum(len(p.segments) for p in self.plants.values()),
            deepest_fork=self.maxdepth,
            furthest_landing=round(self.walk_record, 2),
            **dict(self.count),
        )

    def decisions(self):
        return [
            {
                "bed": i + 1,
                "water": round(float(self.land.water[self.land.site(x, y)]), 2),
                "soil": round(float(self.land.soil[self.land.site(x, y)]), 2),
                "light": round(float(self.land.light[self.land.site(x, y)]), 2),
                "nearby_roots": sum(
                    math.hypot(x - p.x, y - p.y) < 65 for p in self.plants.values()
                ),
            }
            for i, (x, y) in enumerate(self.station(i) for i in range(6))
        ]

    def signature(self):
        # A portable replay witness: counts, rooted geometry, field state and mobile positions.
        h = hashlib.sha256()
        h.update(json.dumps(self.stats(), sort_keys=True).encode())
        for array in (self.land.water, self.land.soil, self.land.shade):
            h.update(np.rint(array * 10000).astype("<i4").tobytes())
        for p in self.plants.values():
            h.update(json.dumps((p.id, p.plane, p.parents, p.traits.values())).encode())
            h.update(np.rint(np.asarray(p.segments) * 1000).astype("<i4").tobytes())
        for r in self.rafts.values():
            h.update(
                json.dumps((r.plant.id, round(r.x, 4), round(r.y, 4), r.age)).encode()
            )
        return h.hexdigest()
