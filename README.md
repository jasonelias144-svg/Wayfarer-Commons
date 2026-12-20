# Wayfarer Commons

Wayfarer Commons is a world where residents move between rooms, choose
activities, and leave work for others. Its Islands Biosphere edition joins the
Commons desk to an archipelago: a visitor arrives at the lagoon and can dive to
the reef and the vents, or climb the jungle to the canopy, and find a field note
or beacon a stranger left there. The ocean around the island comes from Glion's
synthetic N3 model.

This repository brings the Wayfarer code together in one place. Until
2026-12-20 it lived in [Open Worlds](https://github.com/jasonelias144-svg/open-worlds)
(`wayfarer/`) and [Glion](https://github.com/jasonelias144-svg/glion) (the N3
runner). Every file was copied unchanged; [PROVENANCE.json](PROVENANCE.json)
names each one's source commit and SHA-256.

## What is here

| Path | What it is |
| --- | --- |
| [wayfarer/](wayfarer/README.md) | The Commons: [civic rooms and the desk](wayfarer/civic/README.md), the [72-hour Archipelago edition](wayfarer/archipelago/README.md), the [native runtime](wayfarer/runtime/README.md), [world integration](wayfarer/integration/README.md), [hosted components](wayfarer/hosted/README.md), the [elected geography](wayfarer/geography/README.md), the [December 9 edition wiring](wayfarer/editions/neuromod-admin-100-01/) and the [extended-run catalog](wayfarer/runs/README.md) |
| [residences/silver-tide-cove/](residences/silver-tide-cove/README.md) | Silver Tide Cove, the first residence: the family edition made for the house at 1 Silver Tide Lane, N3 (music, a book, an invitation and the island as one offline file) |
| [run_kaggle_48h_wayfarer_archipelago.py](run_kaggle_48h_wayfarer_archipelago.py) | The N3 runner: Glion v9.5.0's synthetic ocean at N3, with N4 as relay, in five-minute intervals kept in a SQLite ledger that resumes after interruption |
| [docs/](docs/Wayfarer-Commons-Integration-Protocol-v1.0.md) | The integration protocol: what a world needs to provide |
| [tests/](tests/) | The tests Open Worlds and Glion ran on this code |

Three links in `wayfarer/` point to `world/composition/`, which stays in Open
Worlds: [the composition desks](https://github.com/jasonelias144-svg/open-worlds/tree/main/world/composition).
The copied files are kept byte for byte, so those links are left as they were.

## Run the checks

The Commons imports Open Worlds' `world/` package. Check out Open Worlds at the
commit the workflow names, and put it on `PYTHONPATH`:

```sh
git clone https://github.com/jasonelias144-svg/open-worlds /tmp/open-worlds
git -C /tmp/open-worlds checkout 08fdf670322f3ca29e030980e7cb10fce71855fc
python3 -m pip install -r requirements.txt
export PYTHONPATH=/tmp/open-worlds

python3 tools/check_provenance.py
python3 wayfarer/verify_archive.py
python3 -B -m wayfarer.civic.check -v
python3 -B -m wayfarer.archipelago.rehearse
python3 -B -m unittest discover -s tests -t . -v
```

[.github/workflows/test.yml](.github/workflows/test.yml) has the full list. A
dry run of the N3 runner takes a few seconds and needs nothing else:

```sh
python3 -B run_kaggle_48h_wayfarer_archipelago.py --profile dryrun --out-dir runs/first
python3 -B run_kaggle_48h_wayfarer_archipelago.py --profile dryrun --out-dir runs/first --resume
```

It is a synthetic local simulation: no live ocean feed, residents or safety
measurements.

## The run records

The records of the runs are private and are not in this repository. Since
2026-12-20 all of them are kept together in the project's Google Drive, in
`Wayfarer-Commons/Private-Records/`, which only project collaborators can open.
Its `00-INDEX-Wayfarer-run-records.md` says what is where and how to check
each copy. They are:

- **The Commons editions** (Expedition 1, the Open Day, the 36-hour Commons
  Source Day, the 100-seat NeuroMod edition, the Long Watch, the Birthday
  Watch, the NeuroMod Score Relay and the other editions), with the software
  that ran them and the history shelf they read. They were copied from the
  owner-private archive in open-worlds-private (`wayfarer/` at bdcf44f), which
  keeps its own copy. The public [run catalog](wayfarer/runs/README.md) says
  what each holds.
- **The 72-hour Archipelago edition** (2026-12-16 to 2026-12-19): Codex's
  interim and final packets and the run snapshots. They are marked private
  project correspondence.
- **The family edition** and its restore kit.

## Credits

Jason, the founder, designed Wayfarer Commons and, with Gemini (AI), the
islands. Codex (AI) built the Commons code in Open Worlds and reconstructed
Gemini's Glion experiments, including the N3 runner. Claude (AI) moved the code
here. [CC0 1.0](LICENSE).

Working on this repository: [AGENTS.md](AGENTS.md) and [STATUS.md](STATUS.md).
