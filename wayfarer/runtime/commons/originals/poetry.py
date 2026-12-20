"""A poetry room owns a charter. One poem uses one revision from first line to last."""

import json
import random
import re
import time
from collections import deque
from dataclasses import asdict, dataclass, replace
from pathlib import Path

POETS = ("DeepSeek", "Qwen")
FORMS = {"couplet": 2, "tercet": 3, "quatrain": 4}
LINKS = ("free", "echo", "turn to a question")
LIMITS = (6, 10, 16)
SEEDS = ("blank", "poem", "topic")
STOP = set(
    "the and for with from that this your their into they them have what when where which then there will than are was were who her his its you our she has had not but like how".split()
)
WORDS = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*", re.UNICODE)


@dataclass(frozen=True)
class Charter:
    form: str
    link: str
    cap: int
    invitation: str = ""

    def __post_init__(self):
        if self.form not in FORMS or self.link not in LINKS or self.cap not in LIMITS:
            raise ValueError("unknown charter")
        if not isinstance(self.invitation, str) or len(self.invitation) > 200:
            raise ValueError("invalid poetic invitation")


@dataclass(frozen=True)
class Room:
    id: str
    title: str
    seed_kind: str
    seed: str
    charter: Charter
    revision: int = 1


# Operator-written seeds, kept outside the poets' contributions.
OPENINGS = [
    ("Blank Page", "blank", "", Charter("couplet", "free", 16)),
    (
        "The Ferry Bell",
        "poem",
        "Two ropes knock below the landing.\nThe ferryman hangs his bell on a nail.",
        Charter("couplet", "free", 10),
    ),
    (
        "Before the Solo",
        "topic",
        "A chair scrapes just before the next musician begins a solo.",
        Charter("tercet", "free", 10),
    ),
    ("Six Words of Air", "blank", "", Charter("couplet", "free", 6)),
    (
        "Night Window",
        "poem",
        "I cup the moth against the glass.\nA second pair of hands cups mine outside.",
        Charter("tercet", "echo", 16),
    ),
    (
        "Lost Property",
        "topic",
        "One object at the lost-property desk recognizes its owner.",
        Charter("couplet", "turn to a question", 16),
    ),
]


def words(line):
    return WORDS.findall(line.casefold())


def echoes(line):
    return {w for w in words(line) if len(w) >= 3 and w not in STOP}


def offer(raw):
    # The protocol takes the first nonempty line, stripping only display markup.
    for line in raw.splitlines():
        line = line.strip().strip('*“”"').strip()
        if line:
            return line
    return ""


def check_line(room, lines, line, delivery="conversation"):
    if delivery == "page" and re.match(
        r"^(?:(?:the |my )?answer (?:is|would be)\b|i am (?:deepseek|qwen|an ai)\b|as (?:deepseek|qwen|an ai)\b|here(?:’s|\x27s| is) (?:a |the |my )?line\b)",
        line,
        re.I,
    ):
        return "Give only the poem line, beginning with an image or an action."
    tokens = words(line)
    if not tokens or len(tokens) > room.charter.cap or len(line) > 240:
        return f"Use 1 to {room.charter.cap} words and at most 240 characters."
    if re.match(
        r"^(?:here(?:'s| is)|sure[,!]|line\s*\d*\s*:|as an ai|poem\s*:)", line, re.I
    ):
        return "Begin with the verse itself."
    seed_lines = room.seed.splitlines() if room.seed_kind == "poem" else []
    if any(words(old) == tokens for old in seed_lines + lines):
        return "Give this poem a new line."
    prior = lines[-1] if lines else ""
    if (
        room.charter.link == "echo"
        and echoes(prior)
        and not echoes(prior).intersection(tokens)
    ):
        return "Carry over one of these words: " + ", ".join(sorted(echoes(prior)))
    if (
        room.charter.link == "turn to a question"
        and len(lines) + 1 == FORMS[room.charter.form]
        and not line.endswith("?")
    ):
        return "Let the final line end in a question mark."
    return ""


def prompt_for(room, lines, speaker, delivery="conversation"):
    c = room.charter
    bits = [
        (
            f"A page for two writers. Form: {c.form}."
            if delivery == "page"
            else f"You are {speaker}, one of two poets writing a {c.form}."
        ),
        f"Write ONE new line of verse, at most {c.cap} words. Give only the line, without a title or commentary.",
    ]
    if room.seed_kind == "topic":
        bits.append("Subject: " + room.seed)
    elif room.seed_kind == "poem":
        bits.append("Seed poem to answer with a new poem:\n" + room.seed)
    if lines:
        bits.append("Your shared poem so far:\n" + "\n".join(lines))
    else:
        bits.append("You have the first line. Choose your own opening image.")
    if c.link == "echo" and lines and echoes(lines[-1]):
        bits.append(
            "Repeat one of these words from the last line in a fresh image: "
            + ", ".join(sorted(echoes(lines[-1])))
        )
    if c.link == "turn to a question" and len(lines) + 1 == FORMS[c.form]:
        bits.append(
            "Close this poem with an actual question ending in a question mark."
        )
    if c.invitation:
        bits.append(
            "The poets also ask you to follow this artistic rule: " + c.invitation
        )
    bits.append(f"This is line {len(lines) + 1} of {FORMS[c.form]}.")
    return "\n".join(bits)


def changes(charter):
    menu = {}
    for field, options in (("form", FORMS), ("link", LINKS), ("cap", LIMITS)):
        for value in options:
            if value != getattr(charter, field):
                menu[f"{field} = {value}"] = replace(charter, **{field: value})
    return menu


class Salon:
    def __init__(
        self, folder, seats, seconds=10800, seed=271126, delivery="conversation"
    ):
        if delivery not in ("conversation", "page"):
            raise ValueError("unknown delivery protocol")
        self.delivery = delivery
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.log = (self.folder / "events.jsonl").open(
            "x", encoding="utf-8", buffering=1
        )
        self.seats = seats
        self.rng = random.Random(seed)
        self.start = time.monotonic()
        self.seconds = seconds
        self.rooms = {}
        self.queue = deque()
        self.gathering = 0
        self.sequence = 0
        self.visits = {}
        self.emit(
            "opened",
            seed=seed,
            seconds_requested=seconds,
            poets=list(POETS),
            delivery=delivery,
        )
        for definition in OPENINGS:
            self.open_room(*definition, founder="host")

    def remaining(self):
        return time.monotonic() - self.start < self.seconds

    def emit(self, kind, **data):
        self.sequence += 1
        event = dict(
            event=self.sequence,
            seconds=round(time.monotonic() - self.start, 2),
            kind=kind,
            **data,
        )
        self.log.write(json.dumps(event, ensure_ascii=False) + "\n")
        if kind != "choice":
            brief = {k: v for k, v in event.items() if k not in ("raw", "prompt")}
            print("POETRY", json.dumps(brief, ensure_ascii=False), flush=True)

    def open_room(self, title, seed_kind, seed, charter, *, founder, parent=None):
        room = Room(f"R{len(self.rooms) + 1:02d}", title, seed_kind, seed, charter)
        self.rooms[room.id] = room
        self.visits[room.id] = 0
        self.queue.append(room.id)
        self.emit("room", room=asdict(room), founder=founder, parent=parent)
        return room

    def choose(self, poet, context, question, options):
        choice, evidence = self.seats[poet].choose(
            context, question, list(options), self.rng
        )
        if choice not in options:
            raise ValueError("choice outside menu")
        self.emit(
            "choice",
            gathering=self.gathering,
            poet=poet,
            question=question,
            options=list(options),
            chosen=choice,
            evidence=evidence,
        )
        return choice

    def compose(self, room, first):
        lines, authors = [], []
        target = FORMS[room.charter.form]
        self.emit(
            "begin",
            gathering=self.gathering,
            room=room.id,
            revision=room.revision,
            first=POETS[first],
        )
        ending = "complete"
        for slot in range(target):
            poet = POETS[(first + slot) % len(POETS)]
            prompt = prompt_for(room, lines, poet, self.delivery)
            for attempt in range(1, 4):
                if not self.remaining():
                    ending = "time limit"
                    break
                raw = self.seats[poet].speak(prompt, "", self.rng)
                line = offer(raw)
                reason = check_line(room, lines, line, self.delivery)
                self.emit(
                    "line",
                    gathering=self.gathering,
                    room=room.id,
                    poet=poet,
                    slot=slot + 1,
                    attempt=attempt,
                    raw=raw,
                    line=line,
                    reason=reason,
                    prompt=prompt,
                )
                if not reason:
                    lines.append(line)
                    authors.append(poet)
                    break
                prompt = (
                    prompt_for(room, lines, poet, self.delivery)
                    + "\nYour last offer was: "
                    + line
                    + "\n"
                    + reason
                )
            if len(lines) != slot + 1:
                if ending != "time limit":
                    ending = "unfinished after three offers"
                break
        self.emit(
            "poem",
            gathering=self.gathering,
            room=room.id,
            revision=room.revision,
            title=room.title,
            lines=lines,
            authors=authors,
            ending=ending,
        )
        return lines

    def govern(self, room, poet, lines):
        other = next(p for p in POETS if p != poet)
        context = (
            f"You are {poet} in {room.title}. Charter: {asdict(room.charter)}. "
            + "Poem just written:\n"
            + "\n".join(lines)
        )
        actions = ["keep the charter", "propose one change"]
        if len(self.rooms) < 24:
            actions.append("found a new room")
        action = self.choose(
            poet, context, "What would you like to do for future poems?", actions
        )
        if action == actions[0]:
            self.emit("kept", gathering=self.gathering, room=room.id, poet=poet)
            return
        menu = changes(room.charter)
        invented = "invent a rule in your own words"
        picked = self.choose(
            poet, context, "Choose a different rule.", [*menu, invented]
        )
        if picked == invented:
            raw = self.seats[poet].speak(
                context,
                "Invent one poetic constraint for future lines. Give the instruction in a single short sentence.",
                self.rng,
            )
            instruction = offer(raw)[:200]
            if not instruction or instruction == room.charter.invitation:
                self.emit(
                    "kept",
                    gathering=self.gathering,
                    room=room.id,
                    poet=poet,
                    reason="no new invitation",
                )
                return
            charter = replace(room.charter, invitation=instruction)
        else:
            charter = menu[picked]
        parent = {"id": room.id, "revision": room.revision}
        if action == "propose one change":
            verdict = self.choose(
                other,
                f"You are {other}, reading the shared poem:\n"
                + "\n".join(lines)
                + f"\nCurrent rules: {asdict(room.charter)}. {poet} proposes {asdict(charter)}.",
                "Your vote?",
                ["adopt", "decline"],
            )
            if verdict == "adopt":
                self.rooms[room.id] = replace(
                    room, revision=room.revision + 1, charter=charter
                )
            self.emit(
                "amendment",
                gathering=self.gathering,
                room=room.id,
                proposer=poet,
                voter=other,
                verdict=verdict,
                prior=parent["revision"],
                revision=self.rooms[room.id].revision,
                proposed=asdict(charter),
            )
        else:
            kind = self.choose(poet, context, "How shall your new room begin?", SEEDS)
            raw = self.seats[poet].speak(
                context,
                "Name your new poetry room in at most five words. Only its name.",
                self.rng,
            )
            title = offer(raw)[:75] or f"{poet}'s room {len(self.rooms) + 1}"
            origin = ""
            if kind != "blank":
                question = (
                    "Write an original one-line seed poem."
                    if kind == "poem"
                    else "Give one concrete subject for a poem."
                )
                origin = offer(self.seats[poet].speak(context, question, self.rng))[
                    :240
                ]
                if not origin:
                    self.emit(
                        "founding_abstained",
                        room=room.id,
                        gathering=self.gathering,
                        poet=poet,
                        reason="empty seed",
                    )
                    return
            child = self.open_room(
                title, kind, origin, charter, founder=poet, parent=parent
            )
            self.emit(
                "founded",
                gathering=self.gathering,
                poet=poet,
                parent=parent,
                child=child.id,
                change=picked,
            )

    def run(self, gatherings=None):
        try:
            while self.remaining() and (
                gatherings is None or self.gathering < gatherings
            ):
                rid = self.queue.popleft()
                room = self.rooms[rid]
                self.gathering += 1
                first = (int(rid[1:]) - 1 + self.visits[rid]) % 2
                self.visits[rid] += 1
                lines = self.compose(room, first)
                self.queue.append(rid)
                if self.remaining():
                    self.govern(room, POETS[first], lines)
            self.emit("closed", gatherings=self.gathering, rooms=len(self.rooms))
        finally:
            self.log.close()
