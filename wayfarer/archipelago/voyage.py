"""The edition's pure rules. The civic desk and local models share this dispatcher."""

from ..civic import names, pilot
from . import island, ocean

N3 = pilot.HOME + "_0008"
PORT = "islands-n3"
TITLE = "Islands Biosphere"
CLOCK = "@clock"
SECONDS = ocean.SLOTS * ocean.SLOT_SECONDS

# The island's ordinary movement menu already connects the lagoon and jungle.
PATHS = {island.LAGOON: ("home",), "jungle": ("home",),
         "home": (island.LAGOON, "jungle", "passage"),
         "passage": ("home", "caverns"), "caverns": ("passage",)}
PLACES = {**{key: title for key, title, _ in island.ZONES},
          "home": "Silver Tide", "passage": "Silver Passage", "caverns": "Crystal Caverns"}
INTERIORS = {
    "home": "Soft linen, golden light and the sound of the sea.",
    "passage": "A stair for this house alone. The handrail catches the light.",
    "caverns": "Every crystal on the water’s edge has its own voice.",
}


def fresh(roster, seed):
    civic = roster
    if isinstance(roster, dict) and "retreat" in roster:
        civic = roster.copy()
        civic.pop("retreat")
    state = pilot.setup(civic)
    if "retreat" in roster:
        if roster["retreat"] not in roster["visitors"]:
            raise ValueError("Assign the optional retreat to one existing visitor seat.")
        state["inside"] = {}
    if not roster["residents"] or len(roster["residents"]) + len(roster["visitors"]) > 256:
        raise ValueError("Supply a resident roster with at most 256 participants including guests.")
    names.add_room(state["book"], N3, TITLE)
    state["links"][N3] = PORT
    state["cabin"]["worlds"][PORT] = dict(
        kind=island.KIND, template=island.TEMPLATE, title=TITLE, parent=None,
        rule="open", paused=False, last="", steps=0, state=island.fresh(seed))
    state.update(consent={}, ocean=ocean.fresh(seed), sample=None, slot=-1,
                 last=None, observed=0, closed=False)
    return state


def active(state, roster):
    return {"visitors": roster["visitors"],
            "residents": {a: h for a, h in roster["residents"].items()
                          if state["consent"].get(a) == "joined"}}


def clock_command(state, start, at):
    if state["closed"] or at < start:
        return None
    slot = (at - start) // ocean.SLOT_SECONDS
    if slot >= ocean.SLOTS:
        return {"op": "close-window"}
    if slot > state["slot"]:
        _, sample = ocean.step(state["ocean"], slot)
        return {"op": "pulse", "slot": slot, "sample": sample}
    return None


def _walk(state, roster, actor, cmd):
    """Only the invitation bound to this seat at creation opens the private path."""
    pilot.fields(cmd, "to")
    cabin = state["cabin"]
    if actor != roster.get("retreat") or cabin["presence"].get(actor) != PORT:
        raise ValueError("Choose an available path.")
    world = cabin["worlds"][PORT]
    here = state["inside"].get(actor, world["state"]["positions"][actor])
    target = cmd["to"]
    if target not in PATHS.get(here, ()):
        raise ValueError("Choose an available path.")
    if target in INTERIORS:
        state["inside"][actor] = target
    else:
        world["state"] = island.return_to_shore(world["state"], actor, target)
        del state["inside"][actor]


def advance(state, plan, actor, cmd, seq, at):
    """Return only public event attributes for the aggregate observer."""
    start = plan["start"]
    if actor == CLOCK:
        if cmd != clock_command(state, start, at) or not cmd:
            raise ValueError("Clock or Glion observation mismatch.")
        if cmd["op"] == "close-window":
            state["closed"] = True
        else:
            state["slot"], state["last"] = cmd["slot"], at
            state["ocean"], state["sample"] = ocean.step(state["ocean"], state["slot"])
            state["observed"] += 1
        return {}
    if not start <= at < start + SECONDS or state["closed"]:
        raise ValueError("Outside the edition window.")
    if type(cmd) is not dict or type(cmd.get("op")) is not str:
        raise ValueError("Expected an action.")
    roster = plan["roster"]
    role = pilot.role_of(roster, actor)
    op = cmd["op"]
    cabin = state["cabin"]
    w = cabin["worlds"][PORT]
    if role != "operator":
        consent = state["consent"].get(actor, "pending")
        if op in ("join", "withdraw"):
            pilot.fields(cmd)
            if consent == "withdrawn" or (op == "join" and consent != "pending"):
                raise ValueError("That change is unavailable.")
            if op == "withdraw":
                cabin["presence"].pop(actor, None)
                state["arrivals"].pop(actor, None)
                state.get("inside", {}).pop(actor, None)
            state["consent"][actor] = "joined" if op == "join" else "withdrawn"
            names.reconcile(state["book"], active(state, roster)["residents"])
            return {}
        if consent != "joined":
            raise ValueError("Participation requires an explicit choice to join.")
    if op == "walk":
        _walk(state, roster, actor, cmd)
        return {}
    if actor in state.get("inside", {}) and op not in ("exit", "visit", "shift", "favorite", "hide-form"):
        raise ValueError("Return to a shared space first.")
    if op == "participate" and cabin["presence"].get(actor) == PORT:
        pilot.fields(cmd, "choice", "text")
        slot = (at - start) // ocean.SLOT_SECONDS
        sample = state["sample"] if slot == state["slot"] else None
        updated = island.apply(w["state"], cmd["choice"], cmd["text"], actor, sample=sample)
        w.update(state=updated, last=actor, steps=w["steps"] + 1)
        return updated["last_event"]
    pilot.advance(state, active(state, roster), actor, cmd, seq)
    if op in ("visit", "exit"):
        state.get("inside", {}).pop(actor, None)
    if op == "say":
        # The journal keeps the entire record. The active desk shows 30 lines per room.
        wid = cabin["presence"][actor]
        recent = [m["id"] for m in cabin["conversation"] if m["world"] == wid][-30:]
        cabin["conversation"] = [m for m in cabin["conversation"]
                                 if m["world"] != wid or m["id"] >= recent[0]]
    if op == "visit" and cabin["presence"].get(actor) == PORT:
        w["state"] = island.on_entry(w["state"], actor)
        return w["state"]["last_event"]
    return {}


def observe(state, plan, actor, rev, now):
    role = pilot.role_of(plan["roster"], actor)
    consent = ("operator" if role == "operator"
               else state["consent"].get(actor, "pending"))
    start = plan["start"]
    end = start + SECONDS
    status = ("closed" if state["closed"] or now >= end
              else "waiting" if now < start else "open")
    zone = None
    if consent in ("joined", "operator") and status == "open":
        def summarize(world):
            if world["kind"] != island.KIND:
                return pilot.office.summary(world)
            scene = world["state"]
            return dict(rule=world["rule"], last=world["last"],
                        exhibit=island.exhibit(scene, actor)["caption"],
                        menu=island.options(scene, actor))
        zones = None
        if state["cabin"]["presence"].get(actor) == PORT:
            # A private visitor remains in N3 but shares neither shore's view.
            zones = state["cabin"]["worlds"][PORT]["state"]["positions"] | state.get("inside", {})
            zone = zones[actor]
        view = pilot.observe(state, active(state, plan["roster"]), actor, rev,
                             summarize=summarize, zones=zones, private_caption=INTERIORS.get(zone))
    else:
        view = dict(alias=actor, role=role, rev=rev, room=None, chair=False,
                    rooms=[], proposals=[], cycles=[], scopes=[], targets=[],
                    place=dict(caption="", menu=[], chat=[], lines=[]))
    sample = state["sample"]
    current = ("No current observation." if sample is None or state["slot"] != (now - start) // ocean.SLOT_SECONDS else
               f"Glion · synthetic N3 current {sample['current_speed_ms']} m/s · "
               f"surface {sample['sst_c']} °C · waves {sample['wave_height_m']} m · "
               f"vent flux {sample['vent_flux_mw']} MW · N4 relay")
    elapsed = min(ocean.SLOTS, max(0, (now - start) // ocean.SLOT_SECONDS))
    view["voyage"] = dict(edition=plan["edition"], mode=plan["mode"], status=status, start=start, end=end,
                          observed=state["observed"], last=state["last"], consent=consent,
                          gaps=max(elapsed, state["slot"] + 1) - state["observed"],
                          island=N3, zone=zone, ocean=current)
    if actor == plan["roster"].get("retreat") and zone in PATHS:
        view["voyage"]["retreat"] = dict(
            title=PLACES["home"], address="1 Silver Tide Lane, N3", id=N3 + "/Silver-Tide/1",
            place=zone, label=PLACES[zone], private=zone in INTERIORS,
            paths=[dict(id=target, title=PLACES[target]) for target in PATHS[zone]])
    return view
