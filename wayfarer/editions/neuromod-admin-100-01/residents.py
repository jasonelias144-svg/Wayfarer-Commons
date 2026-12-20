from settings import *
import hashlib, importlib.util, json, time
import voices
import edition_studios as composition
from models import technical_turn, MotifEar
from world import office, js
from admin_cabin import templates
from course_feed import SCHEMA as COURSE_SCHEMA, pitches

COMMONS = json.loads((ROOT / "commons-map.json").read_text())
ATLAS = {n["id"]: n for n in COMMONS["atlas"]}


def menu(world, actor):
    s = world.state()
    rooms = world.rooms(s)
    pos = s["presence"].get(actor)
    opts = {
        "rest": "Rest for this visit",
        "withdraw": "Leave this edition. Further turns stop.",
    }
    if world.get("learning") and not (world.office.path.parent / "pause").exists():
        opts["teach-score"] = (
            "Write four new MIDI pitches of your own for the shared score desk. "
            "Choosing this allows the private full-v144 and Qwen-in-R6 course to learn from these four notes. "
            "Enter four comma-separated numbers from 0 to 127 as your text."
        )
    for wid, r in rooms.items():
        if wid != pos:
            opts["go-" + wid] = "Visit " + r["title"]
    location = world.db.execute(
        "select node from locations where name=?", (actor,)
    ).fetchone()
    node = ATLAS[location[0] if location else "A"]
    for dest in node["neighbors"]:
        opts["travel-" + dest] = (
            "Travel across the atlas to " + dest + " (" + ATLAS[dest]["surface"] + ")"
        )
    opts["home"] = "Visit your private edition desk and recall your last activity"
    opts["directory"] = (
        "Consult the twelve-source Commons catalog and its access descriptions"
    )
    for topic, cards in COMMONS["cards"].items():
        if cards:
            opts["read-" + topic] = "Visit the library shelf for " + topic
    opts.update(composition.history_actions(world, actor))
    if world.phrases():
        opts["hear-score"] = "Read the latest resident score at the music desk"
    if pos in rooms:
        r = rooms[pos]
        if r["kind"] in composition.ROOMS and not r["paused"]:
            opts.update(composition.project_menu(world, actor, composition.ROOMS[r["kind"]][0]))
        opts["listen"] = "Observe " + r["title"]
        opts["speak"] = "Share a thought or longer passage at this table (up to 1,000 characters)"
        opts["signal"] = "Ask ADMIN to review activity in this room."
        if not r["paused"] and not (r["rule"] == "relay" and r["last"] == actor):
            for j, opt in enumerate(templates.options(r["kind"], r["state"])[:12]):
                # This bounded menu offers games and instrumental choices. There is no fabricated written verse.
                opts["play-" + str(j)] = opt
    return opts, s, pos


def action(world, r, key, i):
    actor = r["name"]
    composition.deliver(world)
    opts, s, pos = menu(world, actor)
    own = world.db.execute(
        "select kind,data from turns where name=? and kind='resident' order by rowid desc limit 1",
        (actor,),
    ).fetchone()
    last = json.loads(own[1]) if own else {}
    memory = last.get("choice", r.get("prior"))
    public_words = [
        {"by": c["speaker"], "words": c["text"]}
        for c in s["conversation"][-80:]
        if c["world"] == pos
    ][-2:]
    returned = (
        last.get("reading")
        or last.get("heard")
        or last.get("destination")
        or last.get("homeRecall")
        or last.get("directory")
    )
    nearby = (
        office.summary(s["worlds"][pos])["exhibit"]
        if pos
        else "The waiting area opens onto the Common Bell and garden."
    )
    current_kind = s["worlds"][pos]["kind"] if pos else None
    studio = composition.ROOMS.get(current_kind)
    if studio:
        nearby = composition.studio_context(world, actor, studio[0])
    history = last.get("libraryResult") or last.get("compositionReading") or {}
    context = (" Reading from your last chosen tool: " + js(history)) if history else ""
    observed_project = composition.desk(world, actor, studio[0]).get("id") if studio else None
    observed_revision = composition.store(world.office.path).project(observed_project)["revision"] if observed_project else None
    prompt = (
        f"You are {actor}, the returning Wayfarer Commons resident. Your interest: {r.get('interest', '')}. "
        "You are invited to a voluntary 36-hour private edition. Travel, play with neighbors, rest, or withdraw. "
        "Any world action opts into this edition. Rest defers. Withdrawing ends future turns. "
        f"Your last recorded activity: {memory}. Result you brought back: {str(returned)[:650]}. Words at this table: {js(public_words)[:1100]}. Current room: {pos}. Observation: {nearby[:2800]}. {context} "
        f"Last two shared score contributions: {world.phrases()[-2:]}. Music Composition, the Writing Room and Code Composition all produce real files. Channel 1 reaches the entire history from here. Select one key from this menu: {js(opts)}. Return JSON with choice and text. Catalog text and prior contributions are reading material. Supply your own words for speaking or poetry, four new pitches for teach-score, or the title, full contribution or query requested by a studio or history tool. A dash suffices for a choice without an input."
    )
    engine = r["engine"]
    with voices.server(engine) as (url, alias):
        reply = voices.decide(engine, url, alias, prompt, list(opts), i)
        pick = reply["choice"]
        words = reply["text"].strip()
        if pick == "speak":
            words = words[:1000]
        if pick not in ("studio-write", "speak") and not pick.startswith(("studio-", "history-")):
            words = words[:1000]
    with world.db:
        world.db.execute("begin immediate")
        world.live()
        if world.has(key):
            return
        if (
            world.db.execute(
                "select participation from residents where name=?", (actor,)
            ).fetchone()[0]
            == "withdrawn"
        ):
            return
        if pick in ("studio-write", "studio-finish") and (composition.desk(world, actor, studio[0]).get("id") != observed_project or composition.store(world.office.path).project(observed_project)["revision"] != observed_revision):
            raise ValueError("The project changed while you were composing; reopen it before editing.")
        fresh, _, newpos = menu(world, actor)
        if newpos != pos or fresh.get(pick) != opts[pick]:
            raise ValueError("the resident menu changed")
        cmd = None
        status = "active"
        details = {}
        if pick == "withdraw":
            status = "withdrawn"
        elif pick == "rest":
            status = "deferred" if own is None else "active"
        elif pick == "teach-score":
            notes = pitches(words)
            world.db.execute("insert into scores values(?,?,?)", (key, actor, js(notes)))
            details.update(nativeCourse=COURSE_SCHEMA, contributedNotes=notes)
        elif pick.startswith("studio-"):
            details["compositionReading"] = composition.project_action(world, actor, studio[0], pick, words, key, observed_revision)
        elif pick.startswith("history-"):
            details["libraryResult"] = composition.lookup(world, actor, pick, words)
        elif pick.startswith("go-"):
            cmd = dict(op="visit", world=pick[3:])
        elif pick.startswith("read-"):
            cards = COMMONS["cards"][pick[5:]]
            details["reading"] = cards[i % len(cards)]
        elif pick.startswith("travel-"):
            node = ATLAS[pick[7:]]
            details["destination"] = node
            world.db.execute(
                "insert or replace into locations values(?,?)", (actor, node["id"])
            )
        elif pick == "directory":
            details["directory"] = [e["label"] for e in COMMONS["sources"]]
        elif pick == "home":
            details["homeRecall"] = memory
        elif pick == "speak":
            if not words or words == "-":
                raise ValueError("empty spoken remark")
            cmd = dict(op="say", world=pos, text=words)
        elif pick == "hear-score":
            pass
        elif pick == "listen":
            cmd = dict(op="observe", world=pos)
        elif pick == "signal":
            cmd = dict(
                op="signal", world=pos, text="Please review activity in this room."
            )
        else:
            if "line" in opts[pick].lower() and (not words or words == "-"):
                raise ValueError("empty poem")
            cmd = dict(op="participate", world=pos, choice=opts[pick], text=words)
        if cmd and cmd.get("op") == "say":
            details["spoken"] = words
        rec = world.cmd(actor, cmd, key + "-cabin") if cmd else None
        if cmd and cmd.get("choice", "").startswith("Ring "):
            # Four successive actual bells, attributed to a room ensemble, can be heard by the technical residents.
            from admin_cabin.carillon import TONES

            s2 = world.state()
            bars = s2["worlds"][pos]["state"]["bars"][-4:]
            if len(bars) == 4 and all(b["choice"].startswith("Ring ") for b in bars):
                notes = [60 + TONES[b["choice"].split()[1]] for b in bars]
                world.db.execute(
                    "insert into scores values(?,?,?)",
                    (key, "Bell ensemble", js(notes)),
                )
        world.db.execute(
            "update residents set participation=? where name=?", (status, actor)
        )
        if pick.startswith(("studio-", "history-")):
            world.live()
        world.record(
            key,
            actor,
            "resident",
            dict(
                choice=pick,
                option=opts[pick],
                receipt=rec,
                memoryProvided=memory,
                heard=world.phrases()[-1] if pick == "hear-score" else None,
                **details,
            ),
        )
    if pick.startswith("studio-"):
        composition.deliver(world)


def technical(world, r, key, i):
    from ear_patch import compare_ears

    actor = r["name"]
    phrases = world.phrases()
    with world.db:
        world.db.execute("begin immediate")
        world.live()
        if (
            world.has(key)
            or world.db.execute(
                "select participation from residents where name=?", (actor,)
            ).fetchone()[0]
            == "withdrawn"
        ):
            return
        if r["engine"] == "nm":
            data = technical_turn(
                r, i, [n for _, n in phrases if len(n) == 4], len(phrases)
            )
        else:
            if not phrases:
                world.record(
                    key, actor, "unavailable", {"reason": "no resident score yet"}
                )
                return
            notes = phrases[-1][1]
            path = voices.RUNNER / "score-studies.py"
            spec = importlib.util.spec_from_file_location("edition_learners", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            old = world.db.execute(
                "select state from minds where owner=?", (actor,)
            ).fetchone()
            state, metrics, forecast = mod.study(
                r["engine"],
                [
                    dict(start=j * 0.25, duration=0.24, midi=n, gain=0.5)
                    for j, n in enumerate(notes)
                ],
                json.loads(old[0]) if old else {},
            )
            world.db.execute(
                "insert or replace into minds values(?,?)", (actor, js(state))
            )
            data = dict(
                action="forecast", heard=notes, metrics=metrics, forecast=forecast
            )
        if data.get("phrase"):
            world.db.execute(
                "insert into scores values(?,?,?)", (key, actor, js(data["phrase"]))
            )
        if data["action"] in ("score", "answer", "journey"):
            # Models choose the typed outcome. The situated adapter carries it into the same rooms
            # as the language-model residents; the receipt attributes the move or notation explicitly.
            st = world.state()
            destkind = "garden" if data["action"] == "journey" else "carillon"
            dest = next(
                k for k, r0 in world.rooms(st).items() if r0["kind"] == destkind
            )
            if st["presence"].get(actor) != dest:
                data["arrival"] = world.cmd(
                    actor, dict(op="visit", world=dest), key + "-visit"
                )["seq"]
            if data.get("phrase"):
                words = "MIDI " + ", ".join(map(str, data["phrase"]))
                data["sharedNotation"] = world.cmd(
                    actor, dict(op="say", world=dest, text=words), key + "-score"
                )["seq"]
        if world.get("learning") and data.get("phrase") and len(data["phrase"]) == 4:
            stored = world.db.execute(
                "select state from minds where owner='suit-learner'"
            ).fetchone()
            if stored:
                ear = MotifEar(json.loads(stored[0]))
                data["priorSuitRecognitions"] = [
                    h.name for h in ear.listen(("score", p) for p in data["phrase"])
                ]
            comparison = compare_ears(
                world.db,
                data["phrase"],
                bool(data.get("priorSuitRecognitions")) if stored else None,
            )
            if comparison is not None:
                data["coderEarComparison"] = comparison
            change = world.growth()
            if change:
                data["suitGrowth"] = change
        data["provenance"] = "assigned technical exercise"
        world.record(key, actor, "technical", data)
