from settings import *
import hashlib, importlib.util, json
import numpy as np
import torch
from neuromod2.origin import OriginResident
from neuromod2.portable_coder import PortableCoder
from neuromod2.growing_coder import GrowingCoder
from neuromod2.model import BinaryNeuron
from neuromod2.director import Director, Offer
from neuromod2.storage import Memory
from neuromod2.promotion import PromotionGate
from neuromod2.lantern import LanternReader
from neuromod2.duet import DuetReader
from neuromod2.errands import RouteCost
from neuromod2.greeting import Greeting
from neuromod2.rendezvous import Rendezvous
from neuromod2.surveyor import Surveyor
from neuromod2.listening_window import ListeningWindow
from neuromod2.counterpoint import MotifEar

torch.set_num_threads(1)
PINS = json.loads((ROOT / "pins.json").read_text())
for name, digest in PINS.items():
    if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
        raise ValueError("edition pin: " + name)
WEIGHTS = json.loads((ROOT / "checkpoints.json").read_text())


def weights(v, seed):
    return WEIGHTS[f"{v}/{seed}"]["state"]


def restore_admin():
    data = torch.load(ROOT / "resident.pt", map_location="cpu", weights_only=True)
    words = data["vocabulary"]
    m = OriginResident(
        PortableCoder(
            GrowingCoder(len(words), data["width"]), {w: i for i, w in enumerate(words)}
        )
    )
    m.load_state_dict(data["weights"])
    return m.eval()


class Suit:
    def __init__(self):
        self.native = restore_admin()
        with np.load(ROOT / "original-router.npz", allow_pickle=False) as w:
            self.original = dict(w)
        self.director = Director(**weights(25, 7))
        self.memory = Memory(":memory:")
        self.office = self.director.executive(self.memory)

    def score(self, signals):
        w = self.original
        x = np.asarray(signals, dtype=np.float32)
        a = np.maximum(x @ w["W1"] + w["b1"], 0)
        b = np.maximum(a @ w["W2"] + w["b2"], 0)
        gemini = float(
            (1 / (1 + np.exp(-np.clip(b @ w["W3"] + w["b3"], -20, 20)))).item()
        )
        return gemini, float(self.native.trust(signals))

    def validate(self, key, admissible):
        out, r = self.director.choose(
            [Offer(key, "steward", 1, admissible=admissible)], "steward", 1, self.office
        )
        return out, list(r.path)


PATTERNS = [(0, 2, 8, 7), (0, -2, -8, -7), (0, 3, 7, 5), (0, -1, 2, 5), (0, 2, 4, 7)]


def technical_turn(r, i, phrases, head):
    """An edition harness supplies the task and interprets typed outputs. No prose is attributed."""
    v = r["version"]
    d = weights(v, r["seed"])
    call = phrases[-1] if phrases else [60, 62, 68, 67]
    base = 53 + i % 15
    if v == 17:
        delta = [n - call[0] for n in call]
        answers = [[base + x for x in delta], [base - x for x in delta]]
        inst = ["flute", "pluck"][i % 2]
        m = DuetReader(d)
        chosen = m.choice(call, answers, inst)
        return dict(
            action="answer", phrase=answers[chosen], instrument=inst, choice=chosen
        )
    if v == 22:
        # Time budget comes from the edition. Pitch contours are supplied stimuli.
        window = [2.7, 3.1, 1.9, 2.65][i % 4]
        count = ListeningWindow(d).choose("ensemble", 0, window, (1, 2, 3, 4))
        return dict(
            action="score",
            beats=count,
            phrase=[base + x for x in PATTERNS[(i // 4) % len(PATTERNS)][:count]],
            window=window,
        )
    if v == 23:
        m = MotifEar(d)
        hits = [h.name for h in m.listen(("score", n) for n in call)]
        return dict(action="listen", recognized=hits, heard=call)
    if v == 1:
        m = BinaryNeuron()
        m.load_state_dict(
            {k: torch.tensor(a, dtype=torch.float64) for k, a in d.items()}
        )
        obs = [(call[-1] - call[0]) / 12, len(call) / 4, 1]
        return dict(action="beacon", reading=m.predict(obs), inputs=obs)
    if v == 14:
        obs = [(p - 60) / 24 for p in call]
        return dict(action="lantern", reading=LanternReader(d).predict(obs), inputs=obs)
    if v == 18:
        paths = [["hall", "garden"], ["hall", "bells", "garden"]]
        return dict(
            action="journey",
            route=paths[RouteCost(d).choose(paths, "bells" if i % 2 else None)],
        )
    if v == 19:
        distance = 4 + (head % 26)
        return dict(
            action="greet", signal=Greeting(d).choose(2, distance), distance=distance
        )
    if v == 20:
        return dict(
            action="timing",
            waitMs=Rendezvous(d).wait(
                0, 2000, ["on_site", "walker", "cycle", "heron"][i % 4]
            ),
        )
    if v == 21:
        return dict(
            action="survey",
            durationMs=Surveyor(d).duration([[3, 1], [2, i % 5]], "walker"),
        )
    if v == 24:
        m = PromotionGate(d)
        inputs = {"gain": len(set(call)) * 10, "intact": 1, "in_budget": 1}
        return dict(action="review", passGate=m.approve(inputs), inputs=inputs)
    if v == 25:
        m = Director(**d)
        memory = Memory(":memory:")
        try:
            offers = [
                Offer("publish a copy", "share", 0.8, mode="copies"),
                Offer("give the original", "share", 0.9, mode="gift"),
            ]
            pick, reply = m.choose(offers, "share", 2, m.executive(memory))
            return dict(action="exchange", choice=pick, trace=reply.status)
        finally:
            memory.db.close()
    raise ValueError(v)


def learn_motif(records, snapshot):
    """Only novel contours observed in independent players' scored parts are eligible."""
    m = MotifEar(snapshot)
    old = m.snapshot()
    groups = {}
    for actor, notes in records:
        if len(notes) != 4:
            continue
        key = tuple(np.diff(notes).tolist())
        groups.setdefault(key, {})[(actor, notes[0])] = notes
    for intervals, examples in groups.items():
        if len(set(n for n, _ in examples)) < 2 or len(set(p for _, p in examples)) < 3:
            continue
        if list(intervals) in old["subjects"].values():
            continue
        distinct = {notes[0]: notes for notes in examples.values()}
        a, b, c = list(distinct.values())[:3]
        label = (
            "resident_"
            + hashlib.sha256(bytes(x + 128 for x in intervals)).hexdigest()[:9]
        )
        if len(old["subjects"]) >= 18:
            break
        before = MotifEar(old)
        recognized_before = any(before.listen(("withheld", p) for p in c))
        m.learn(label, [a, b])
        hit = lambda notes: list(m.listen(("heldout", x) for x in notes))
        if not any(h.name == label for h in hit(c)):
            raise AssertionError("withheld transposition")
        for prior, ds in old["subjects"].items():
            if not any(
                h.name == prior
                for h in hit([60, *(60 + np.cumsum(ds).astype(int)).tolist()])
            ):
                raise AssertionError("previous subject lost")
        restored = MotifEar(m.snapshot())
        if not any(h.name == label for h in restored.listen(("reload", p) for p in c)):
            raise AssertionError("restored ear lost the held-out recognition")
        return m.snapshot(), dict(
            subject=label,
            training=[a, b],
            heldout=c,
            oldWidth=len(old["subjects"]),
            newWidth=len(m.subjects),
            priorEarRecognizedHeldout=recognized_before,
            newSubjectRecognizedHeldout=True,
            retainedSubjects=len(old["subjects"]),
            reloadedRecognition=True,
        )
    return old, None
