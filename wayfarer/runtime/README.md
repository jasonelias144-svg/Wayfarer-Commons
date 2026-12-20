# Wayfarer Commons local runtime

Run a fresh cabin with Python 3.10 or newer and NumPy. From this directory, use a new SQLite file for your world. The commands below show the available templates and the current desk.

```sh
python -m pip install numpy
python -m admin_cabin --db my-cabin.sqlite catalog
python -m admin_cabin --db my-cabin.sqlite look
```

For a walk-through that founds a world, admits a contribution and reads it back after reopening SQLite, follow the [world integration guide](../integration/README.md).

To open the local web console, run the server below. In a second terminal, run the desk command with the same absolute database path. Open the URL it prints on that computer. The URL grants access to that desk. Keep the database, its sibling desk-key file and that URL with the operator.

```sh
python -m admin_cabin --db my-cabin.sqlite serve
python -m admin_cabin --db my-cabin.sqlite desk
```

The public catalog starts with six working locations for poetry, gardening, shadow casting, charge, letters carried by folded paper, and Foley sound. It also includes templates for founding worlds. The Python modules implement navigation, rule-governed choices, attribution, resident signals, archives, ADMIN commands and replay. The [edition source manifest](../runtime-source.json) records the file checksums and which files were adapted for this distribution.

Optional features have their own dependencies. Foley screening uses Pillow, NumPy, SciPy and the `ffmpeg` executable to render a sealed rehearsal ledger. Run `python -m foley_house.screen ledger.json output` to make the two cuts and an offline HTML screening. The Hermes radio requires an operator's existing local Hermes installation, a local model server, and a council adapter implementing `room_entry`. Set `CABIN_HERMES_PYTHON`, `CABIN_COUNCIL` and `HERMES_HOME` in that environment. With the radio offline, participants can still work at the desk and queue questions. The score, writing and code exercise implementations are available in the [composition worlds](../../world/composition/).

The [36-hour edition sources](../editions/neuromod-admin-100-01/) show how a scheduled resident worker connected the cabin to model controllers and learning. Its private edition data is cataloged separately. Every fresh database starts a new local history.
