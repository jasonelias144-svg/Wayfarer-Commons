"""Wayfarer Islands Biosphere, a native adaptation of Glion's 1.0.0 handoff.

The host authenticates aliases and calls on_entry on each arrival. Only room
actions advance the simulation. Weather and habitat are local game rules.
The host's ledger keeps history. This room keeps a bounded public snapshot.
"""

from copy import deepcopy
import re


TEMPLATE = "wayfarer-islands-biosphere@2"
KIND = "wayfarer-islands-biosphere-v2"
CATALOG_ENTRY = {
    "kind": KIND,
    "title": "Wayfarer Islands Biosphere",
    "purpose": "Explore from canopy to vents and leave a spore beacon for another visitor.",
    "rule": "open",
}
PLACE = {"networkId": "faces-v1/36.5007,-118.4012/r24000000",
         "node": "N3", "xMetres": 0, "zMetres": 0}
ZONES = (
    ("sky_atoll", "Sky Atoll Canopy", 45),
    ("jungle", "Volcanic Jungle", 12),
    ("beach_lagoon", "Tidal Beach Lagoon", 0),
    ("coral_reef", "Subtropical Coral Reef", -24),
    ("abyssal_vents", "East Pacific Rise Vents", -3486),
)
ZONE_INDEX = {zone[0]: i for i, zone in enumerate(ZONES)}
LAGOON = "beach_lagoon"
WEATHER_CYCLE = ("trade_breeze", "sunlit_swell", "monsoon_squall", "calm_upwelling")
MAX_VISITORS = 256
MAX_NOTES = 12
MAX_BEACONS = 12
# Six other choices at most, so every beacon fits the cabin's twelve slots.
MAX_LOCAL = 6
MAX_TEXT = 240
MAX_TURN = (1 << 53) - 1  # Keep IDs distinct in a browser too.


def fresh(seed):
    if type(seed) is not int:
        raise ValueError("Use an integer seed.")
    return {
        "turn": 0, "positions": {}, "reading": {}, "sightings": {},
        "weather": WEATHER_CYCLE[abs(seed) % len(WEATHER_CYCLE)],
        "vitality": 92, "species_logged": 3 + abs(seed) % 3,
        "beacons": [], "notes": [], "last_event": {},
    }


def _zone(state, actor):
    if type(actor) is not str or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,31}", actor):
        raise ValueError("Use a short public alias supplied by the host.")
    return state["positions"].get(actor, LAGOON)


def _place(state, actor, zone):
    if actor not in state["positions"] and len(state["positions"]) >= MAX_VISITORS:
        raise ValueError("This edition has reached its visitor limit.")
    state["positions"][actor] = zone
    # Another visitor's action must not erase this visitor's inspection
    # before their next observation. Only keep the selected public ID.
    state["reading"].pop(actor, None)
    state["sightings"].pop(actor, None)


def _event(state, actor, kind, **details):
    # The eligible set on entry records opportunities. Only a subsequent
    # inspect identifies a chosen beacon. Sampling names no particular one.
    eligible = [b["id"] for b in state["beacons"]
                if b["by"] != actor and not b["returned"]]
    return {"kind": kind, "actor": actor, "zone": state["positions"][actor],
            "eligible_ids": eligible, **details}


def on_entry(state, actor):
    """Reset one visitor. The first return after each planting ends its window."""
    _zone(state, actor)
    new = deepcopy(state)
    _place(new, actor, LAGOON)
    returned = []
    for beacon in new["beacons"]:
        if beacon["by"] == actor and not beacon["returned"]:
            beacon["returned"] = True
            returned.append(beacon["id"])
    new["last_event"] = _event(new, actor, "entry", returned_ids=returned)
    return new


def return_to_shore(state, actor, zone):
    """Rejoin the public trail without a new island visit, weather step or beacon event."""
    if zone not in (LAGOON, "jungle") or state["positions"].get(actor) not in (LAGOON, "jungle"):
        raise ValueError("Choose an available path.")
    new = deepcopy(state)
    _place(new, actor, zone)
    return new


def _actions(state, actor):
    zone = _zone(state, actor)
    if state["turn"] >= MAX_TURN:
        return {}
    i = ZONE_INDEX[zone]
    actions = {}
    for direction, index in (("Ascend", i - 1), ("Descend", i + 1)):
        if 0 <= index < len(ZONES):
            target, label, _ = ZONES[index]
            actions[f"{direction} to {label}"] = ("move", target)
    actions["Survey local wildlife"] = ("survey", None)
    actions["Plant a spore beacon"] = ("plant", None)
    actions["Tend habitat health"] = ("tend", None)
    actions["Leave a field note"] = ("note", None)
    if zone == "abyssal_vents":
        actions["Sample hydrothermal plume"] = ("sample", None)
    for beacon in state["beacons"]:
        if beacon["zone"] == zone:
            actions[f"Inspect beacon #{beacon['id']}"] = ("inspect", beacon["id"])
    return actions


def options(state, actor):
    return list(_actions(state, actor))


def _public_text(kind, words):
    if type(words) is not str:
        raise ValueError("Use plain text.")
    text = words.strip()
    if text == "-":
        text = ""
    if kind == "note" and not text:
        raise ValueError("Write a public field note.")
    if text and kind not in ("plant", "note"):
        raise ValueError("Only a public field note or beacon accepts text.")
    if len(text) > MAX_TEXT or (text and not text.isprintable()):
        raise ValueError("Use up to 240 printable characters.")
    return text


def _plant(state, actor, zone, text):
    beacons = state["beacons"]
    local = [b for b in beacons if b["zone"] == zone]
    if len(local) == MAX_LOCAL:
        beacons.remove(local[0])
    _, label, height = ZONES[ZONE_INDEX[zone]]
    beacons.append({"id": state["turn"], "by": actor, "zone": zone, "elev_m": height,
                    "tag": text or f"{label} spore beacon", "returned": False})
    state["beacons"] = beacons[-MAX_BEACONS:]


# A sketchable field mark in each zone. These are fictional observations
# selected by the numerical model, not species records or a scientific claim.
MARKS = {
    "sky_atoll": ("A moth folds its blue hindwings.", "A pale moth fans two blue eyespots."),
    "jungle": ("A copper beetle clings to a leaf.", "A beetle opens two copper wing cases."),
    "beach_lagoon": ("A crab trails one white claw.", "A crab raises its white claw."),
    "coral_reef": ("A striped fish circles a fan.", "A striped fish shelters behind a fan."),
    "abyssal_vents": ("A white fan opens in a ring.", "A white fan bends into a crescent."),
}


def apply(state, choice, words, actor, *, sample=None):
    """Resolve labels against this visitor's menu, including the exact beacon ID."""
    actions = _actions(state, actor)
    if type(choice) is not str or choice not in actions:
        raise ValueError("Choose an available action in your current zone.")
    kind, target = actions[choice]
    text = _public_text(kind, words)
    zone = _zone(state, actor)
    new = deepcopy(state)
    _place(new, actor, target if kind == "move" else zone)
    new["turn"] += 1
    phase = WEATHER_CYCLE.index(state["weather"]) + 1
    new["weather"] = WEATHER_CYCLE[phase % len(WEATHER_CYCLE)]
    gain = {"survey": 1, "plant": 2, "tend": 3, "sample": 2}.get(kind, 0)
    species = {"survey": 1, "sample": 2}.get(kind, 0)
    new["vitality"] = min(100, state["vitality"] + gain)
    new["species_logged"] = min(999, state["species_logged"] + species)

    details = {}
    if sample is not None and kind in ("survey", "sample"):
        marker = MARKS[zone][sample["current_speed_ms"] >= 0.28]
        if kind == "sample":
            marker += (" Amber flecks drift in pairs." if sample["vent_flux_mw"] >= 168
                       else " Amber flecks form a thin line.")
        details["sighting"] = {"slot": sample["bin_index"], "mark": marker}
        new["sightings"][actor] = dict(details["sighting"])
    if kind == "move":
        details["from_zone"] = zone
    elif kind == "plant":
        _plant(new, actor, zone, text)
        details["beacon_id"] = new["turn"]
    elif kind == "inspect":
        details["beacon_id"] = target
        new["reading"][actor] = target
    elif kind == "note":
        new["notes"].append({"by": actor, "zone": zone, "text": text})
        new["notes"] = new["notes"][-MAX_NOTES:]
    new["last_event"] = _event(new, actor, kind, **details)
    return new


def exhibit(state, actor):
    """Give a detached view. Only local beacon numbers and authors are listed."""
    zone = _zone(state, actor)
    _, label, height = ZONES[ZONE_INDEX[zone]]
    counts = {key: 0 for key in ZONE_INDEX}
    local = []
    selected = state["reading"].get(actor)
    inspection = None
    for beacon in state["beacons"]:
        counts[beacon["zone"]] += 1
        if beacon["zone"] == zone:
            local.append({"id": beacon["id"], "by": beacon["by"]})
            if selected == beacon["id"]:
                inspection = deepcopy(beacon)
    notes = [dict(n) for n in state["notes"] if n["zone"] == zone]
    caption = (f"N3 · {label} ({height:+d} m). Vitality {state['vitality']}%. "
               f"Species logged {state['species_logged']}. "
               f"Weather {state['weather'].replace('_', ' ')}.")
    # A resident's display may have a character limit. Put their reading
    # ahead of the index so the text they chose is visible in full.
    if actor in state["sightings"]:
        seen = state["sightings"][actor]
        caption += f" Fictional sighting, slot {seen['slot']}. {seen['mark']}"
    if inspection:
        caption += f" Beacon #{inspection['id']} by {inspection['by']} reads “{inspection['tag']}”."
    elif notes:
        caption += f" Latest field note by {notes[-1]['by']} reads “{notes[-1]['text']}”."
    caption += f" Local beacons ({len(local)} of {len(state['beacons'])})"
    if local:
        caption += " · " + ", ".join(f"#{b['id']} {b['by']}" for b in local)
    caption += "."
    elsewhere = [f"{count} at {ZONES[ZONE_INDEX[key]][2]:+d} m"
                 for key, count in counts.items() if count and key != zone]
    if elsewhere:
        caption += " Also " + ", ".join(elsewhere) + "."
    return {"caption": caption, "zone": zone, "elevation_m": height,
            "beacons_by_zone": counts, "beacons": local, "notes": notes,
            "inspection": inspection}
