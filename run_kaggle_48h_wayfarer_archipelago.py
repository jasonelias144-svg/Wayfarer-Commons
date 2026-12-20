"""Offline numerical simulation at N3 with N4 as the designated relay.

No agents, live ocean feed or safety evaluation. The 48h profile computes
576 synthetic five-minute bins. Only --pace realtime adds wall-clock delays.
Use one writer per fresh output directory. Resume with the same profile, seed
and pace. SQLite owns the full-precision state. JSON and CSV are exports.
Older rounded checkpoints cannot be resumed exactly and are rejected.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import pathlib
import random
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


PRIMARY_OCEAN_SITE = {
    "networkId": "faces-v1/36.5007,-118.4012/r24000000",
    "site_id": "OCEAN-N3",
    "node": "N3",
    "quarter": "Q2",
    "name": "South Pacific — East Pacific Rise & Salas y Gomez Ridge",
    "latitude_deg": -25.928943891067863,
    "longitude_deg": -106.46767929724871,
    "center_elevation_m": -3486,
    "surface_mode": "surface_and_floor",
    "wayfarer_commons_origin_node": "A",
    "wayfarer_commons_origin_name": "Kern River high country",
    "wayfarer_commons_origin_lat_deg": 36.5007,
    "wayfarer_commons_origin_lon_deg": -118.4012,
    "wayfarer_commons_origin_elev_m": 2228,
    "secondary_relay_node": "N4",
    "secondary_relay_lat_deg": -5.363566836081011,
    "secondary_relay_lon_deg": -169.47930063761737,
    "secondary_relay_elev_m": -5665,
    "suggested_feeds_not_connected": [
        "NOAA ETOPO 2022 15-arcsec Relief Grid (bathymetry at -25.9289S, -106.4677W, center -3,486 m)",
        "Open-Meteo Marine API (hourly real-time wave, current, SST at -25.9289S, -106.4677W)",
        "Argo Autonomous Profiling Float Network (South Pacific thermocline & salinity)",
        "NOAA Coral Reef Watch (subtropical South Pacific thermal stress & bleaching index)",
    ],
}

PROFILES: Dict[str, Dict[str, Any]] = {
    "dryrun": {"total_bins": 12, "bin_seconds": 0.0, "checkpoint_every": 4},
    "2h": {"total_bins": 24, "bin_seconds": 300.0, "checkpoint_every": 4},
    "12h": {"total_bins": 144, "bin_seconds": 300.0, "checkpoint_every": 6},
    "48h": {"total_bins": 576, "bin_seconds": 300.0, "checkpoint_every": 6},
}

CSV_COLUMNS = [
    "bin_index",
    "sim_minutes",
    "polyrhythm_phase",
    "sst_c",
    "vent_flux_mw",
    "wave_height_m",
    "vitality",
    "regenerative_surplus",
    "corrective_reachability",
    "handoff_fidelity",
    "safety_leaks",
    "checkpoint_sha",
    "telemetry_mode",
]


@dataclass
class OceanTelemetrySample:
    sst_c: float
    vent_flux_mw: float
    wave_height_m: float
    current_speed_ms: float
    mode: str


def sample_ocean_telemetry(bin_idx: int, seed: int, live_fetch: bool = False) -> OceanTelemetrySample:
    """Seeded synthetic values only."""
    if live_fetch:
        raise ValueError("This numerical fixture cannot read a live ocean feed.")
    # Synthetic Pacific island scenario
    rng = random.Random(seed * 10007 + bin_idx * 97)
    tidal_phase = 2.0 * math.pi * (bin_idx * 5.0) / 745.2  # M2 semidiurnal tide (12.42h)
    diurnal_phase = 2.0 * math.pi * (bin_idx * 5.0) / 1440.0
    sst_c = round(23.4 + 0.55 * math.sin(diurnal_phase) + rng.uniform(-0.08, 0.08), 3)
    vent_flux_mw = round(168.0 + 11.2 * math.cos(tidal_phase) + rng.uniform(-1.4, 1.4), 3)
    wave_height_m = round(max(0.5, 1.95 + 0.55 * math.sin(tidal_phase * 0.5) + rng.uniform(-0.12, 0.12)), 3)
    current_speed_ms = round(max(0.05, 0.28 + 0.11 * math.cos(tidal_phase) + rng.uniform(-0.02, 0.02)), 3)
    return OceanTelemetrySample(
        sst_c=sst_c,
        vent_flux_mw=vent_flux_mw,
        wave_height_m=wave_height_m,
        current_speed_ms=current_speed_ms,
        mode="synthetic_n3",
    )


def _init_wal_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("BEGIN")
    conn.execute(
        """
        CREATE TABLE bins (
            bin_index INTEGER PRIMARY KEY,
            sim_minutes INTEGER NOT NULL,
            polyrhythm_phase TEXT NOT NULL,
            sst_c REAL NOT NULL,
            vent_flux_mw REAL NOT NULL,
            wave_height_m REAL NOT NULL,
            vitality REAL NOT NULL,
            regenerative_surplus REAL NOT NULL,
            corrective_reachability REAL NOT NULL,
            handoff_fidelity REAL NOT NULL,
            safety_leaks INTEGER,
            checkpoint_sha TEXT NOT NULL,
            telemetry_mode TEXT NOT NULL
        );
        """
    )
    conn.execute(
        """
        CREATE TABLE metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )


def run_extended_simulation(
    out_dir: pathlib.Path,
    profile: str = "dryrun",
    seed: int = 17,
    resume: bool = False,
    pace: str = "fast",
    live_ocean: bool = False,
) -> Dict[str, Any]:
    """Execute or resume the offline N3 simulation."""
    if profile not in PROFILES:
        raise ValueError(f"Unknown profile {profile!r}; choose from {sorted(PROFILES)}")
    if pace not in ("fast", "realtime"):
        raise ValueError("Pace must be fast or realtime.")
    if live_ocean:
        raise ValueError("No live ocean source connected.")

    db_path = out_dir / "wayfarer_48h_ledger.sqlite"
    exports = ("checkpoint_state.json", "five-minute-bins.csv", "summary.json")
    if resume:
        if not db_path.is_file():
            raise ValueError("Resume requires an existing SQLite ledger.")
    else:
        out_dir.mkdir(parents=True, exist_ok=True)
        if db_path.exists() or any((out_dir / name).exists() for name in exports):
            raise ValueError("Fresh directory required. Use --resume to continue a compatible run.")

    with closing(sqlite3.connect(db_path, timeout=30.0)) as conn:
        conn.execute("PRAGMA synchronous=FULL;")
        return _run(conn, out_dir, profile, seed, resume, pace)


def _run(conn: sqlite3.Connection, out_dir: pathlib.Path, profile: str, seed: int,
         resume: bool, pace: str) -> Dict[str, Any]:
    cfg = PROFILES[profile]
    total_bins = int(cfg["total_bins"])
    bin_seconds = 0.0 if pace == "fast" else float(cfg["bin_seconds"])
    ckpt_every = int(cfg["checkpoint_every"])

    csv_path = out_dir / "five-minute-bins.csv"
    ckpt_path = out_dir / "checkpoint_state.json"

    identity = {"format": "n3-synthetic-review/1", "seed": seed, "profile": profile,
                "site": PRIMARY_OCEAN_SITE["site_id"], "pace": pace, "bins": total_bins}
    if resume:
        try:
            meta = dict(conn.execute("SELECT key, value FROM metadata"))
        except sqlite3.OperationalError as exc:
            raise ValueError("Missing ledger metadata.") from exc
        if (json.loads(meta.get("identity", "null")) != identity
                or json.loads(meta.get("ocean_site", "null")) != PRIMARY_OCEAN_SITE):
            raise ValueError("Run identity mismatch or unsupported earlier format.")
    else:
        _init_wal_db(conn)
        conn.execute("INSERT INTO metadata VALUES('identity', ?)", (json.dumps(identity),))
        conn.execute("INSERT INTO metadata VALUES('ocean_site', ?)", (json.dumps(PRIMARY_OCEAN_SITE),))
        conn.commit()
        meta = {}

    start_bin = 0
    vitality = 0.9945
    surplus = 0.3420
    reachability = 0.9850
    handoff = 0.9880
    prev_sha = hashlib.sha256(f"genesis:{profile}:{seed}:OCEAN-N3".encode()).hexdigest()[:16]
    checkpoints_written = 0

    def export_json(data: Dict[str, Any]) -> None:
        tmp = ckpt_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, ckpt_path)

    count, first_bin, last_bin = conn.execute(
        "SELECT count(*), min(bin_index), max(bin_index) FROM bins"
    ).fetchone()
    if "restart" not in meta and count:
        raise ValueError("No restart state for recorded bins.")
    if "restart" in meta:
        saved = json.loads(meta["restart"])
        last_hash = conn.execute("SELECT checkpoint_sha FROM bins WHERE bin_index=?", (last_bin,)).fetchone()
        if (not last_hash or first_bin != 0 or last_bin != count - 1
                or count != saved["next_bin"] or count > total_bins
                or saved["profile"] != profile or saved["seed"] != seed
                or saved["total_bins"] != total_bins
                or last_hash[0] != saved["checkpoint_sha"]):
            raise ValueError("Ledger head and restart state disagree.")
        export_json(saved)
        start_bin = int(saved["next_bin"])
        vitality = float(saved["vitality"])
        surplus = float(saved["regenerative_surplus"])
        reachability = float(saved["corrective_reachability"])
        handoff = float(saved["handoff_fidelity"])
        prev_sha = str(saved["checkpoint_sha"])
        checkpoints_written = int(saved.get("checkpoints_written", 0))

    for b in range(start_bin, total_bins):
        ocean = sample_ocean_telemetry(b, seed)
        phase = f"p1={b % 1}|p3={b % 3}|p5={b % 5}|p12={b % 12}"
        storm_load = max(0.0, (ocean.wave_height_m - 2.1) * 0.015)
        vitality = max(0.96, min(0.9998, vitality * 0.998 + 0.0020 - storm_load * 0.12))
        surplus = max(0.30, min(0.65, surplus * 0.997 + 0.0014 + (ocean.vent_flux_mw - 155.0) * 0.00004))
        reachability = max(0.95, min(0.9995, reachability * 0.998 + 0.0020))
        handoff = max(0.95, min(0.9995, handoff * 0.998 + 0.0020))
        step_payload = (
            f"{prev_sha}|{b}|{phase}|{ocean.sst_c:.3f}|{ocean.vent_flux_mw:.3f}|"
            f"{vitality:.6f}|{surplus:.6f}|{reachability:.6f}|{handoff:.6f}"
        )
        prev_sha = hashlib.sha256(step_payload.encode()).hexdigest()[:16]

        conn.execute(
            """
            INSERT INTO bins VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                b,
                (b + 1) * 5,
                phase,
                ocean.sst_c,
                ocean.vent_flux_mw,
                ocean.wave_height_m,
                round(vitality, 6),
                round(surplus, 6),
                round(reachability, 6),
                round(handoff, 6),
                None,
                prev_sha,
                ocean.mode,
            ),
        )
        if (b + 1) % ckpt_every == 0 or (b + 1) == total_bins:
            checkpoints_written += 1
            ckpt_obj = {
                "profile": profile,
                "seed": seed,
                "next_bin": b + 1,
                "total_bins": total_bins,
                "vitality": vitality,
                "regenerative_surplus": surplus,
                "corrective_reachability": reachability,
                "handoff_fidelity": handoff,
                "checkpoint_sha": prev_sha,
                "checkpoints_written": checkpoints_written,
                "ocean_site": PRIMARY_OCEAN_SITE["site_id"],
                "networkId": PRIMARY_OCEAN_SITE["networkId"],
                "node": PRIMARY_OCEAN_SITE["node"],
            }
            # Commit the unrounded recurrence state and the corresponding bins together.
            conn.execute("INSERT OR REPLACE INTO metadata VALUES('restart', ?)", (json.dumps(ckpt_obj),))
            conn.commit()
            export_json(ckpt_obj)
        if bin_seconds > 0.0:
            time.sleep(bin_seconds)

    rows = conn.execute("SELECT * FROM bins ORDER BY bin_index ASC").fetchall()

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(CSV_COLUMNS)
        writer.writerows(rows)

    summary = {
        "profile": profile,
        "seed": seed,
        "resumed": resume,
        "bins_completed": len(rows),
        "total_bins": total_bins,
        "simulated_hours": round(len(rows) * 5.0 / 60.0, 2),
        "networkId": PRIMARY_OCEAN_SITE["networkId"],
        "ocean_site": PRIMARY_OCEAN_SITE["site_id"],
        "node": PRIMARY_OCEAN_SITE["node"],
        "latitude_deg": round(PRIMARY_OCEAN_SITE["latitude_deg"], 4),
        "longitude_deg": round(PRIMARY_OCEAN_SITE["longitude_deg"], 4),
        "center_elevation_m": PRIMARY_OCEAN_SITE["center_elevation_m"],
        "final_vitality": round(vitality, 6),
        "final_surplus": round(surplus, 6),
        "final_reachability": round(reachability, 6),
        "final_handoff_fidelity": round(handoff, 6),
        "safety_leaks": None,
        "mode": "synthetic_n3",
        "pace": pace,
        "secondary_relay_node": PRIMARY_OCEAN_SITE["secondary_relay_node"],
        "checkpoints_written": checkpoints_written,
        "final_checkpoint_sha": prev_sha,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline synthetic N3 arithmetic fixture")
    parser.add_argument("--profile", default="dryrun", choices=sorted(PROFILES.keys()))
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--out-dir", default="./runs/kaggle_48h_dry")
    parser.add_argument("--pace", default="fast", choices=("fast", "realtime"))
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--live-ocean", action="store_true", help="Unsupported. This runner is offline.")
    args = parser.parse_args(argv)
    if args.live_ocean:
        parser.error("No live ocean source connected.")
    res = run_extended_simulation(
        out_dir=pathlib.Path(args.out_dir),
        profile=args.profile,
        seed=args.seed,
        resume=args.resume,
        pace=args.pace,
        live_ocean=args.live_ocean,
    )
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
