"""Check the archived five-minute series against the published receipt, using Python 3.10+."""
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def verify(directory):
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    series = directory / "five-minute-bins.csv"
    if hashlib.sha256(series.read_bytes()).hexdigest() != summary["provenance"]["five_minute_csv_sha256"]:
        raise ValueError("The archived CSV differs from its receipt.")
    start = parse_time(summary["scheduled_start_utc"]).timestamp()
    end = parse_time(summary["scheduled_end_utc"]).timestamp()
    with series.open(encoding="utf-8", newline="") as data:
        rows = list(csv.DictReader(data))
    expected = summary["expected_five_minute_bins"]
    if len(rows) != expected or 300 * expected != end - start:
        raise ValueError("The bin series does not cover the planned window.")
    totals = dict(summary["recorded_counts"]["turn_rows_by_kind"])
    totals["cabin_events"] = summary["recorded_counts"]["cabin_events_replayed"]
    measured = dict.fromkeys(totals, 0)
    observed = 0
    for i, row in enumerate(rows):
        ts = parse_time(row["start_utc"]).timestamp()
        if int(row["bin"]) != i or ts != start + 300 * i:
            raise ValueError(f"Unexpected bin or timestamp at {i}.")
        flag = row["worker_pulse_present"]
        if flag == "0":
            if any(row[k] != "" for k in (*totals, "first_pulse_utc", "last_pulse_utc")):
                raise ValueError(f"Unobserved bin {i} has a filled observation.")
            continue
        if flag != "1":
            raise ValueError(f"Bad observation flag at {i}.")
        first = parse_time(row["first_pulse_utc"]).timestamp()
        last = parse_time(row["last_pulse_utc"]).timestamp()
        if not ts <= first <= last < ts + 300:
            raise ValueError(f"Out-of-bin pulse at {i}.")
        observed += 1
        for k in totals:
            value = int(row[k])
            if value < 0:
                raise ValueError(f"Negative {k} count at {i}.")
            measured[k] += value
    if (measured != totals or observed != summary["observed_five_minute_bins"]
            or len(rows) - observed != summary["unobserved_five_minute_bins"]):
        raise ValueError("Published observation totals disagree.")
    recorded = summary["recorded_counts"]
    if sum(recorded["turn_rows_by_kind"].values()) != recorded["turn_rows"]:
        raise ValueError("Turn categories do not account for all recovered receipts.")
    if sum(measured[k] for k in ("resident","technical","executive")) != recorded["decisions"]:
        raise ValueError("Decision count disagrees.")
    return f"{len(rows)} scheduled bins; {observed} observed; {recorded['turn_rows']} retained turn receipts; {measured['cabin_events']} cabin events"


if __name__ == "__main__":
    print(verify(Path(__file__).resolve().parent))
