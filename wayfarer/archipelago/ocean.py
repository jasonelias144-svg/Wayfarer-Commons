"""Glion v9.5.0 N3 numerical model adapted for a 72-hour Wayfarer edition.

Synthetic only. No sensor, resident action, safety test or clock here.
See OCEAN.md for the CC0 source, comparison procedure and gap rule.
"""

from hashlib import sha256
import math
import random
import re


GLION_COMMIT = "442c22ff1545a833950ee5d76534fde91a3596dd"
SLOT_SECONDS = 300
SLOTS = 864
_FORMAT = "glion-9.5.0/n3-72h/1"
# (starting value, lower bound, upper bound), in Glion checkpoint order.
_METRICS = {
    "vitality": (0.9945, 0.96, 0.9998),
    "regenerative_surplus": (0.342, 0.30, 0.65),
    "corrective_reachability": (0.985, 0.95, 0.9995),
    "handoff_fidelity": (0.988, 0.95, 0.9995),
}


def _checkpoint(payload):
    # This short ID matches Glion. The host must verify its own full records.
    return sha256(payload.encode("ascii")).hexdigest()[:16]


def fresh(seed: int) -> dict:
    """Return the initial state before any synthetic observations."""
    if type(seed) is not int:
        raise ValueError("An integer seed is required.")
    return {
        "format": _FORMAT,
        "seed": seed,
        "next_bin": 0,
        "samples": 0,
        "checkpoint_sha": _checkpoint(f"genesis:72h:{seed}:OCEAN-N3"),
        **{name: start for name, (start, _, _) in _METRICS.items()},
    }


def _validate(state):
    if not isinstance(state, dict) or state.get("format") != _FORMAT:
        raise ValueError("Use a Glion N3 72-hour state.")
    initial = fresh(state.get("seed"))
    if state.keys() != initial.keys():
        raise ValueError("Incomplete or unexpected N3 state fields.")
    count, cursor = state["samples"], state["next_bin"]
    head = state["checkpoint_sha"]
    if (type(cursor) is not int or type(count) is not int
            or not 0 <= count <= cursor <= SLOTS
            or (count == 0 and state != initial)
            or not isinstance(head, str) or not re.fullmatch("[0-9a-f]{16}", head)):
        raise ValueError("Invalid N3 checkpoint.")
    for name, (_, low, high) in _METRICS.items():
        if type(state[name]) is not float or not low <= state[name] <= high:
            raise ValueError(f"Invalid N3 metric {name}.")


def _ocean(seed, index):
    # Draw in the upstream order, using a separate generator for each slot.
    jitter = random.Random(seed * 10007 + index * 97).uniform
    angle = 2.0 * math.pi * (index * 5.0)
    tide = angle / 745.2
    day = angle / 1440.0
    return {
        "sst_c": round(23.4 + 0.55 * math.sin(day) + jitter(-0.08, 0.08), 3),
        "vent_flux_mw": round(168.0 + 11.2 * math.cos(tide) + jitter(-1.4, 1.4), 3),
        "wave_height_m": round(max(0.5, 1.95 + 0.55 * math.sin(tide / 2) + jitter(-0.12, 0.12)), 3),
        "current_speed_ms": round(max(0.05, 0.28 + 0.11 * math.cos(tide) + jitter(-0.02, 0.02)), 3),
    }


def _advance(state, reading):
    load = max(0.0, (reading["wave_height_m"] - 2.1) * 0.015)
    flux = reading["vent_flux_mw"] - 155.0
    values = {
        "vitality": state["vitality"] * 0.998 + 0.002 - load * 0.12,
        "regenerative_surplus": state["regenerative_surplus"] * 0.997 + 0.0014 + flux * 0.00004,
        "corrective_reachability": state["corrective_reachability"] * 0.998 + 0.002,
        "handoff_fidelity": state["handoff_fidelity"] * 0.998 + 0.002,
    }
    return {name: max(low, min(high, values[name])) for name, (_, low, high) in _METRICS.items()}


def step(state: dict, index: int) -> tuple[dict, dict]:
    """Return a new checkpoint and one public sample at an increasing index.

    A jump leaves the intervening slots empty. The tide follows the slot
    clock while the four metrics advance only once from their last values.
    """
    _validate(state)
    if type(index) is not int or not state["next_bin"] <= index < SLOTS:
        raise ValueError("Use an unprocessed slot from 0 through 863.")
    reading = _ocean(state["seed"], index)
    metrics = _advance(state, reading)
    phase = "|".join(f"p{period}={index % period}" for period in (1, 3, 5, 12))
    head = _checkpoint("|".join([
        state["checkpoint_sha"], str(index), phase,
        f"{reading['sst_c']:.3f}", f"{reading['vent_flux_mw']:.3f}",
        *(f"{metrics[name]:.6f}" for name in _METRICS),
    ]))
    updated = {
        **state, **metrics, "next_bin": index + 1,
        "samples": state["samples"] + 1, "checkpoint_sha": head,
    }
    public = {
        "node": "N3",
        "secondary_relay_node": "N4",
        "telemetry_mode": "synthetic_n3",
        "bin_index": index,
        "sim_minutes": (index + 1) * 5,
        "polyrhythm_phase": phase,
        "samples": updated["samples"],
        "skipped_slots": index - state["next_bin"],
        "safety_leaks": None,
        "checkpoint_sha": head,
        **reading,
        **{name: round(value, 6) for name, value in metrics.items()},
    }
    return updated, public
