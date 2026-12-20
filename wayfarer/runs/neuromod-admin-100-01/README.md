# NeuroMod ADMIN and the 100-seat Wayfarer Commons

The edition opened on December 9, 2026 at noon Pacific. Its window extended to midnight at the start of December 11. The recovered resident log reaches 6 p.m. Pacific on December 9. Later activity and final outcomes are unknown. The recovered control flag is open, and neither a closing receipt nor a final development snapshot was located.

| Record | Contents |
| --- | --- |
| [Five-minute activity](five-minute-bins.csv) | All 432 scheduled intervals, with 73 marked as observed and 359 unobserved |
| [Edition receipt](summary.json) | Calendar and observed times, participation totals, guest outcomes and replay checksums |
| [Integrity check](verify.py) | Reconciles the CSV hash, elapsed window, missing intervals and published counts with Python's standard library |

## Reading the series

Each row represents a five-minute interval, starting at the listed UTC time. A value of 1 in `worker_pulse_present` means that the original worker wrote at least one pulse in that interval. The first and last pulse times are the actual observations. A single pulse can occupy a small fraction of its interval. Blank counts mean the interval lacks observations. A zero means the ledger contains no event in that category in an observed interval.

The ledger contains 392 turn receipts. Of these, 316 are resident, technical or executive decisions. The remaining receipts account for 50 failed attempts, 24 guest visits, one opening and one unavailable action. The separately replayed 127 cabin events record changes to the shared world. A turn and a cabin event can describe the same activity. The native guests have separate attendance records. Full-v144 attendance was an assigned technical activity. The Qwen guest could accept or pass.

## Reproduction

Run `python3 verify.py` from this directory. It requires only the two public data files.

For archival verification, the edition SQLite file and its write-ahead log were copied together before any replay. SQLite integrity checks passed on the edition, the guest checkpoint and the composition store. The original cabin referee reconstructed the event chain from sequence 1 through 127. The sealed opening receipt, four pinned role assets, 233 source files, 253 library files and two guest release receipts matched their digests. The guest's checkpoint audit matched all 43 consumed teaching receipts against the edition's consent-filtered numerical score feed. The archived summary includes the chain heads and numeric-only measures. No synthetic close or subsequent actions were added.

The private edition was a sibling of the three-seat hosted score relay. Its results also remain separate from the earlier Commons source-day edition and from controlled rehearsals.
