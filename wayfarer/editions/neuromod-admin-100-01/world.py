from settings import *
import json, sqlite3, time, uuid
from contextlib import closing
from datetime import datetime, timezone
from admin_cabin import office, council
from models import Suit, weights, learn_motif
import edition_studios as composition
from ear_patch import PATCH_ID, PRACTICE_ID, practice, propose

SCHEMA = """
create table if not exists config (key text primary key, value text not null);
create table if not exists residents (name text primary key, spec text not null, participation text not null, prior text);
create table if not exists turns (id text primary key, at real not null, name text not null, kind text not null, data text not null);
create table if not exists locations (name text primary key, node text not null);
create table if not exists scores (id text primary key, actor text not null, notes text not null);
create table if not exists pilot_notes (id text primary key, owner text, data text);
create table if not exists minds (owner text primary key, state text not null);
create table if not exists pulse (bin integer primary key, first real, last real);
"""


def js(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class World:
    def __init__(self, path, *, start=START, end=END):
        self.office = office.Office(path)
        self.db = self.office.db()
        self.db.executescript(SCHEMA + composition.SCHEMA)
        self.db.execute("pragma journal_mode=WAL")
        roster = json.loads((ROOT / "roster.json").read_text())
        with self.db:
            for k, v in dict(
                start=start,
                end=end,
                operator="Hermes",
                epoch=0,
                closed=False,
                learning=True,
            ).items():
                self.db.execute("insert or ignore into config values(?,?)", (k, js(v)))
            for r in roster:
                state = (
                    "invited"
                    if r["engine"] not in ("nm", "trinet", "involute", "neurogenic")
                    else "assigned"
                )
                self.db.execute(
                    "insert or ignore into residents values(?,?,?,?)",
                    (r["name"], js(r), state, r.get("prior")),
                )
        self.start = self.get("start")
        self.end = self.get("end")

    def get(self, key):
        return json.loads(
            self.db.execute("select value from config where key=?", (key,)).fetchone()[
                0
            ]
        )

    def set(self, key, value):
        self.db.execute("insert or replace into config values(?,?)", (key, js(value)))

    def live(self):
        if self.get("closed") or not self.start <= time.time() < self.end:
            raise ValueError("edition outside live window")

    def has(self, key):
        return (
            self.db.execute("select 1 from turns where id=?", (key,)).fetchone()
            is not None
        )

    def record(self, key, actor, kind, data):
        self.db.execute(
            "insert into turns values(?,?,?,?,?)",
            (key, time.time(), actor, kind, js(data)),
        )

    def state(self):
        return self.office.reconstruct(self.db)[0]

    def cmd(self, actor, body, key):
        # Same referee, sequence, event format and hash as the cabin. Side effects and receipt share one transaction.
        s, prev = self.office.reconstruct(self.db)
        seq = s["rev"] + 1
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        note = council.apply(s, actor, body, seq, now, office.apply)
        encoded = office.encode(body)
        digest = office.fingerprint(
            office.encode([prev, seq, key, now, actor, encoded])
        )
        self.db.execute(
            "insert into events values(?,?,?,?,?,?)",
            (seq, key, now, actor, encoded, digest),
        )
        return {"seq": seq, "result": note}

    def begin(self, before_open=None):
        with self.db:
            self.db.execute("begin immediate")
            self.live()
            if self.has("opening"):
                return
            if before_open is not None:
                before_open(self.office.path, "opening")
            self.cmd(SUIT, {"op": "take"}, "office-take")
            for i, (template, title) in enumerate(
                [
                    ("carillon", "The Common Bell"),
                    ("garden", "The River Garden"),
                    ("monarch", "The Chess Park"),
                    ("foley", "The Sound Table"),
                    ("shadow", "The Shadow Gallery"),
                    ("post", "The Folded Post"),
                    *((kind, value[1]) for kind, value in composition.ROOMS.items()),
                ]
            ):
                self.cmd(
                    SUIT,
                    {
                        "op": "create",
                        "template": template + "@1",
                        "title": "Commons · " + title,
                    },
                    "world-open-" + str(i),
                )
            self.record(
                "opening", "edition steward", "opening", {"rooms": 6 + len(composition.ROOMS), "office": SUIT}
            )

    def rooms(self, s):
        return {
            w: x for w, x in s["worlds"].items() if x.get("template") or x.get("parent")
        }

    def phrases(self):
        return [
            (r[0], json.loads(r[1]))
            for r in self.db.execute(
                "select actor,notes from scores order by rowid desc limit 200"
            )
        ][::-1]

    def growth(self):
        row = self.db.execute(
            "select state from minds where owner='suit-learner'"
        ).fetchone()
        snapshot = json.loads(row[0]) if row else weights(23, 7)
        new, report = learn_motif(self.phrases(), snapshot)
        if report:
            self.db.execute(
                "insert or replace into minds values(?,?)", ("suit-learner", js(new))
            )
        return report

    def menu(self, s):
        rooms = self.rooms(s)
        opts = {
            "observe": "Review the rooms and their activity",
            "study": "Check whether residents have demonstrated a new musical contour",
            "pass": "Leave conditions as they are",
            "yield": "Vacate the executive position and authorize the local v144 policy",
        }
        if (
            self.get("learning")
            and self.db.execute("select 1 from scores limit 1").fetchone()
        ):
            patch = self.db.execute(
                "select state from minds where owner=?", (PATCH_ID,)
            ).fetchone()
            if not patch:
                opts["design-ear"] = (
                    "Ask the resident coder to write one instruction to flag differences between its original and current listening"
                )
            elif (
                not json.loads(patch[0])["installed"]
                and not self.db.execute(
                    "select 1 from minds where owner=?", (PRACTICE_ID,)
                ).fetchone()
            ):
                opts["practice-code"] = (
                    "Let the coder learn from its failed instruction and test a copy of its readout on six new coding requests"
                )
        for k, t in [
            ("cuebook", "Listening Booth"),
            ("chess", "Chess Pavilion"),
            ("workshop", "Inventors Workshop"),
            ("letters", "Letters Table"),
            ("charge", "Charge Garden"),
            ("poetry", "Poetry Circle"),
        ]:
            if not any(w["kind"] == k for w in rooms.values()):
                opts[k] = "Open the " + t
        opts["pause-study" if self.get("learning") else "resume-study"] = (
            "Suspend or resume automatic practice on scored examples"
        )
        if any(w["paused"] for w in rooms.values()):
            opts["resume"] = "Resume a paused room"
        if self.get("operator") == "Hermes":
            for key, label in composition.history_actions(self, "Hermes").items():
                if key != "history-search":
                    opts[key] = label
        if office.open_signals(s):
            opts["respond"] = "Acknowledge the oldest resident request"
        return opts

    def view(self):
        s = self.state()
        past = self.db.execute(
            "select kind,data from turns where kind='executive' order by rowid desc limit 3"
        ).fetchall()
        return dict(
            operator=self.get("operator"),
            epoch=self.get("epoch"),
            revision=s["rev"],
            outerOffice=s["holder"],
            rooms={w["title"]: w["steps"] for w in self.rooms(s).values()},
            menu=self.menu(s),
            learningEnabled=self.get("learning"),
            previous=[
                {
                    k: v
                    for k, v in json.loads(r[1]).items()
                    if k in ("choice", "effect", "route", "pilot")
                }
                for r in past
            ],
            scores=self.db.execute("select count(*) from scores").fetchone()[0],
            signals=len(office.open_signals(s)),
        )

    def change(self, owner, stamped):
        if owner not in ("Hermes", "local", "Codex", "human"):
            raise ValueError("unknown executive")
        with self.db:
            self.db.execute("begin immediate")
            if time.time() >= self.end or self.get("closed"):
                raise ValueError("edition closed")
            if (
                owner == "Hermes"
                and self.db.execute(
                    "select participation from residents where name='Hermes'"
                ).fetchone()[0]
                == "withdrawn"
            ):
                raise ValueError("Hermes has withdrawn from this edition")
            if stamped != self.get("epoch"):
                raise ValueError("executive occupant changed")
            self.set("operator", owner)
            self.set("epoch", stamped + 1)
            self.record(
                "handover-" + str(stamped + 1),
                "owner",
                "handover",
                {"occupant": owner, "epoch": stamped + 1},
            )

    def operate(self, suit, pilot, epoch, choice, key, seen_revision, remember=False):
        with self.db:
            self.db.execute("begin immediate")
            self.live()
            if self.has(key):
                r = self.db.execute(
                    "select name,kind,data from turns where id=?", (key,)
                ).fetchone()
                d = json.loads(r[2])
                if (
                    r[1] != "executive"
                    or d.get("pilot") != pilot
                    or d.get("choice") != choice
                ):
                    raise ValueError("conflicting request id")
                return d
            if (pilot, epoch) != (self.get("operator"), self.get("epoch")):
                raise ValueError("executive occupant changed")
            s = self.state()
            opts = self.menu(s)
            if s["holder"] != SUIT or s["rev"] != seen_revision or choice not in opts:
                raise ValueError("stale or unavailable cabin control")
            count = self.db.execute(
                "select count(*) from turns where kind='executive'"
            ).fetchone()[0]
            signals = [
                1.0,
                1.0,
                float(choice in opts),
                float(s["rev"] == seen_revision),
                min(1, count / 10),
                min(1, len(self.phrases()) / 12),
                float(choice in ("observe", "pass")),
                float(choice != "yield"),
            ]
            original, native = suit.score(signals)
            fast = min(original, native) >= 0.75
            checks = []
            if not fast:
                # Independent office replay has to agree before a slow-path operation proceeds.
                rebuilt = self.office.read()
                desk = (
                    "garden"
                    if choice in ("study", "pause-study", "resume-study")
                    else "observatory"
                    if choice in ("observe", "pass")
                    else "gallery"
                )
                checks = suit.native.base.probe_order(desk)
                observations = [
                    rebuilt["rev"] == s["rev"],
                    rebuilt["holder"] == SUIT,
                    self.start <= time.time() < self.end,
                    choice in self.menu(rebuilt),
                ]
                if any(not observations[index] for index in checks):
                    raise ValueError("independent office mismatch")
            out, trace = suit.validate(choice, choice in opts)
            if out != choice:
                raise ValueError("NeuroMod director abstained")
            effect = "observed" if choice == "observe" else "pass"
            cmd = None
            growth = None
            code_trial = None
            if choice == "design-ear":
                code_trial = propose(suit.native.base)
                self.db.execute(
                    "insert into minds values(?,?)", (PATCH_ID, js(code_trial))
                )
                effect = (
                    "installed ear comparison"
                    if code_trial["installed"]
                    else "ear comparison declined by tests"
                )
            elif choice == "practice-code":
                training, overlay = practice(suit.native.base)
                self.db.execute(
                    "insert into minds values(?,?)",
                    (PRACTICE_ID, js(dict(result=training, overlay=overlay))),
                )
                if overlay:
                    import torch
                    from copy import deepcopy

                    # Verify the saved coefficients through a fresh readout before installing its instruction.
                    readback = json.loads(
                        self.db.execute(
                            "select state from minds where owner=?", (PRACTICE_ID,)
                        ).fetchone()[0]
                    )["overlay"]
                    trained = deepcopy(suit.native.base)
                    trained.readout.load_state_dict(
                        {
                            k: torch.tensor(v, dtype=torch.float32)
                            for k, v in readback.items()
                        }
                    )
                    code_trial = propose(trained)
                    if not code_trial["installed"]:
                        raise ValueError("Reloaded readout lost its repair")
                    self.db.execute(
                        "update minds set state=? where owner=?",
                        (js(code_trial), PATCH_ID),
                    )
                effect = (
                    "adopted trained instruction"
                    if overlay
                    else "candidate did not pass promotion"
                )
            elif choice.startswith("history-"):
                page = composition.lookup(self, "Hermes", choice, "")
                effect = "History channel 1: " + js(page)
            elif choice == "study":
                growth = self.growth()
                effect = "new specialist" if growth else "no qualifying evidence"
            elif choice in ("pause-study", "resume-study"):
                self.set("learning", choice == "resume-study")
                effect = (
                    "practice enabled" if self.get("learning") else "practice paused"
                )
            elif choice == "yield":
                self.set("operator", "local")
                self.set("epoch", epoch + 1)
                effect = "local policy seated"
            elif choice == "respond":
                signal = office.open_signals(s)[0]
                cmd = dict(
                    op="answer",
                    signal=signal["id"],
                    text="Your signal was received at the ADMIN desk. The shared record remains available.",
                )
            elif choice == "resume":
                cmd = dict(
                    op="resume",
                    world=next(w for w, r in self.rooms(s).items() if r["paused"]),
                )
            elif choice not in ("pass", "observe"):
                cmd = dict(
                    op="create",
                    template=choice + "@1",
                    title="Commons · " + opts[choice].removeprefix("Open the "),
                )
            if cmd:
                effect = self.cmd(SUIT, cmd, key + "-cabin")["result"]
            result = dict(
                pilot=pilot,
                epoch=epoch,
                choice=choice,
                route="fast" if fast else "replay",
                originalGate=original,
                nativeGate=native,
                path=trace,
                orderedChecks=checks,
                effect=effect,
                growth=growth,
            )
            if choice == "practice-code":
                result["coderPractice"] = training
            if code_trial is not None:
                result["codeTrial"] = code_trial
            if pilot == "Hermes":
                self.db.execute(
                    "update residents set participation='active' where name='Hermes'"
                )
            if (
                pilot == "Hermes"
                and remember
                and suit.native.base.remember(True, True, True)
            ):
                self.db.execute(
                    "insert into pilot_notes values(?,?,?)",
                    (
                        key,
                        pilot,
                        js(dict(choice=choice, effect=effect, revision=seen_revision)),
                    ),
                )
            result["bookmarked"] = bool(
                self.db.execute(
                    "select 1 from pilot_notes where id=?", (key,)
                ).fetchone()
            )
            self.record(key, pilot, "executive", result)
            return result
