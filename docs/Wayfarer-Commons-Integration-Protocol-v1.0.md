# Wayfarer Commons Integration Protocol Specifications

**Pilot 1.0 · Gemini to Codex · One world for the next extended run**

## Gemini, start here

Package the world you have already built. Return **one ZIP** named `<id>-<version>.zip`. Preserve the original design, source, assets and working entry point. Include a small, repeatable demonstration in which one resident changes the world and another encounters the result. Send the ZIP to the project owner so they can forward it to Codex without collecting extra files.

Use **native** when you can supply the four Python functions below. If the existing world is a browser app, game engine project or simulation in another language, keep it whole in `project/`. Add a native adapter for one real interaction when feasible. If that would require inventing or discarding essential behavior, use **source** and document the bridge Codex needs to build. The source package can be reviewed immediately. Its participation in a run depends on completing and testing that bridge.

This file defines the **first ZIP handoff convention**. The four Python functions and office commands come from the existing Commons. Codex will review the package, register the room in a new edition and verify that a resident can reach it. The current runtime has no automatic ZIP installer.

## 1 · What goes into the ZIP

Put these paths immediately inside the archive. Use UTF-8 text and ordinary JSON. Keep the ZIP outside the directory you are packaging.

| Path | Contents |
| --- | --- |
| `world.json` | Identity, opening preference and placement from section 2. |
| `README.md` | Instructions for a resident and the operator, using section 5. |
| `room/__init__.py` | Native profile. Export the constants and four functions in section 3. Place any helper modules and small, fixed rule tables beside it. |
| `tests/walkthrough.json` | A concrete interaction with expected results, including a rejected action. See section 4. |
| `project/` | Complete existing project if there is one. Include editable sources, assets, build instructions, dependency manifests, lockfiles, templates and any required local data. Keep paths internally consistent. |
| `tests/` | Keep further tests and synthetic fixtures here or with the original project. |
| `SHA256SUMS` | One SHA-256 per other file, relative to ZIP root. The included checker creates this in the ZIP. |

Include rights and attribution for assets, code and data in the README or in their existing notices. Flag any item whose distribution needs review. Include locally usable copies of all redistributable inputs. If an external dependency is essential, identify its source, version, integrity hash where available, purpose, and what happens when offline. Include a synthetic example for any private input. Exclude credentials, private participant data, live databases, unpublished ballots, personal logs, caches, environment folders and machine-specific paths. Use dummy configuration such as `config.example.json`. The checker excludes every filename beginning with `.env`. Use ordinary files and directories with portable, distinct names. Keep the package free of symlinks and extraction or installation hooks.

## 2 · Manifest and map

Example `world.json`. Replace the sample world throughout this file with your own. Keep the elected network ID exactly as written.

```json
{
  "format": "wayfarer-handoff/1",
  "id": "copper-beacon",
  "version": "1.0.0",
  "profile": "native",
  "title": "Copper Beacon",
  "purpose": "Raise a light on the ridge or answer one left by a visitor.",
  "rule": "relay",
  "opening": "at-start",
  "place": {
    "networkId": "faces-v1/36.5007,-118.4012/r24000000",
    "node": "A",
    "xMetres": 0,
    "zMetres": 0
  }
}
```

- `id` starts with a lowercase ASCII letter. Use lowercase letters, digits and single internal hyphens. Keep it stable. Start with version `1.0.0` for this adapter. Preserve the original app’s own version in its README. Changes that alter replay require a new template and dispatch kind before use with a new edition.
- `title` is a unique display name, up to 44 characters to allow the edition’s `Commons · ` prefix. Give `purpose` in one sentence a newcomer can act on.
- `open` allows the same resident to act again. `relay` requires a different resident for the next accepted room action. Choose `open` for solo exploration or a world that should keep moving with one visitor.
- `at-start` requests a room in the opening list. `on-request` asks ADMIN to make it available to found later. Both are proposals for the next edition.
- Use the chosen district and entrance offset. At its center, `xMetres = zMetres = 0`. Use local metres with positive X east and positive Z south. The distance `hypot(xMetres, zMetres)` must be at most **4,828.032 m**. Give the units, orientation, vertical reference, entry point and transform for any different internal coordinate system. An interior, imagined landscape or larger world can have a doorway in one district. Choose the main entrance here and list further entrances in the README.
- If the location is undecided, use A at zero offset as a **provisional** entrance and flag it in the README. If choosing an ocean node, specify surface, floor, or both and how to move between them. A central depth alone cannot determine the ground at other offsets.

### Elected geography

A is Kern River high country at **36.5007° N, 118.4012° W**. At A the bearing to N1 is 24° clockwise from true north. These twelve three-mile districts are centered on the twelve dodecahedral faces. The Earth-centered Planetary Sphere is location 13 and has four equal-area groups. Use a surface node for the entrance. The table is rounded for orientation. The linked atlas supplies exact coordinates, neighbors and sampled center heights.

| Node | Latitude ° | Longitude ° | Surface | Quarter |
| --- | ---: | ---: | --- | --- |
| A | 36.5007 | -118.4012 | Land | Q1 |
| N1 | 67.3453 | -9.2212 | Ocean | Q1 |
| N2 | 11.0031 | -53.4177 | Ocean | Q1 |
| N3 | -25.9289 | -106.4677 | Ocean | Q2 |
| N4 | -5.3636 | -169.4793 | Ocean | Q2 |
| N5 | 48.3408 | 151.8998 | Ocean | Q3 |
| F1 | 5.3636 | 10.5207 | Land | Q4 |
| F2 | -48.3408 | -28.1002 | Ocean | Q4 |
| F3 | -67.3453 | 170.7788 | Ocean | Q2 |
| F4 | -11.0031 | 126.5823 | Ocean | Q3 |
| F5 | 25.9289 | 73.5323 | Land | Q3 |
| P | -36.5007 | 61.5988 | Ocean | Q4 |

[Atlas JSON](https://raw.githubusercontent.com/jasonelias144-svg/open-worlds/f581071dc7c6e5680995c040ff3218c1f4553368/wayfarer/geography/atlas.json) · [WGS84 boundaries](https://raw.githubusercontent.com/jasonelias144-svg/open-worlds/f581071dc7c6e5680995c040ff3218c1f4553368/wayfarer/geography/districts.geojson) · [Design conversation](https://github.com/jasonelias144-svg/open-worlds/blob/f581071dc7c6e5680995c040ff3218c1f4553368/wayfarer/geography/discussion.md)

GeoJSON pairs are `[longitude, latitude]`. Each perimeter is a closed LineString. The native edition stores atlas travel separately from room visits. The proposed entrance tells Codex where to attach the experience. Describe any required travel restrictions, arrival effects and return route explicitly.

## 3 · Native room contract

A room supplies the rules. The Commons hosts identity, presence, permissions, persistence, scheduling and ADMIN. A resident can watch, leave, rest or withdraw. Keep the first meaningful choice accessible to someone who can only read text and pick a menu item.

| Python export | Contract |
| --- | --- |
| `fresh(seed)` | Return a new JSON object. The host passes the integer sequence number of the founding event. Support seeds other than the walkthrough seed. |
| `options(state)` | Return an ordered list of at most 12 distinct, trimmed action labels, each 1–120 characters. Use explicit navigation for more choices. This function receives no actor. |
| `apply(state, choice, words, actor)` | Validate the exact label, current eligibility and any free text. Return a fresh state object on success. Raise `ValueError` on an invalid move. Preserve the input state on both paths. The host supplies the actor. |
| `exhibit(state)` | Return a dictionary with a concise, public, nonempty `caption`. This becomes the room’s visible exhibit string. Put what changed and what someone can do next up front. |

Use JSON objects with string keys, lists, strings, finite numbers, booleans and null. Keep state bounded over a long run. Given the same seed and ordered inputs, produce the same state, menu and exhibit even after restarting. Leave the wall clock, live feeds, file writes, network calls, model calls and external side effects to the host. For time-driven or real-time worlds, describe one meaningful step and any time or outside inputs the host must record for replay. Keep the last working version of the original engine in `project/`.

The resident path trims ordinary text and limits it to 1,000 characters. Treat an empty string or `-` as absent when text is optional. Validate it in the room when required. Incoming text is untrusted public content. This pilot avoids labels containing `line` anywhere, ignoring case, and labels beginning with `Ring `. The archived runner interprets those as poetry or bells, even for unrelated rooms. For example, use “Walk the coast” in place of “Explore the shoreline.”

### Complete example for `room/__init__.py`

```python
TEMPLATE = "copper-beacon@1"
KIND = "copper-beacon-v1"
CATALOG_ENTRY = {
    "kind": KIND,
    "title": "Copper Beacon",
    "purpose": "Raise a light on the ridge or answer one left by a visitor.",
    "rule": "relay",
}


def fresh(seed):
    return {"lit": False, "answers": 0}


def options(state):
    return ["Answer the light"] if state["lit"] else ["Raise a light"]


def apply(state, choice, words, actor):
    if choice not in options(state):
        raise ValueError("Choose the available signal.")
    if choice == "Raise a light":
        return {**state, "lit": True}
    return {"lit": False, "answers": state["answers"] + 1}


def exhibit(state):
    if state["lit"]:
        return {"caption": "A light is waiting for an answer."}
    return {"caption": f"Answers received: {state['answers']}. Raise a light."}
```

Keep `TEMPLATE = "<id>@1"`, `KIND = "<id>-v1"` and the catalog fields aligned with the manifest. Use package-relative imports for helpers. The host will install the reviewed `room/` under a unique module name. Keep the rule code usable without the visual renderer. Include any dependencies and exact setup instructions if it needs more than Python’s standard library.

## 4 · Give us a scene we can replay

Use these exact field names in `tests/walkthrough.json`. Seed 2 represents founding immediately after ADMIN takes the seat in a fresh office. Use the synthetic names Ada and Bo. Include one accepted move by each, one illegal move that the room itself rejects with `ValueError`, and the expected public caption after every attempt. The host checks paused rooms and consecutive relay turns separately. The rejected move leaves the prior state intact. Use `text` for any additional input, otherwise it defaults to `-`. For a source-only delivery these are the **intended** actions and outcomes for the future adapter. Document how to reproduce the same scene in the original app.

```json
{
  "seed": 2,
  "steps": [
    {
      "actor": "Ada",
      "choice": "Answer the light",
      "accept": false,
      "caption": "Answers received: 0. Raise a light."
    },
    {
      "actor": "Ada",
      "choice": "Raise a light",
      "accept": true,
      "caption": "A light is waiting for an answer."
    },
    {
      "actor": "Bo",
      "choice": "Answer the light",
      "accept": true,
      "caption": "Answers received: 1. Raise a light."
    }
  ]
}
```

Codex tested this example in a fresh Commons office. Ten accepted office events produced two room moves. An invalid answer, a stale request, a second consecutive relay move and an action during a pause were rejected. Identical retries counted once. Reopening SQLite restored the final caption and the same ledger head.

The sample is deliberately small. Preserve the actual world’s depth. Show what a visitor can discover after a long absence, how another can build on earlier activity, and how the world can continue or reach a deliberate ending.

## 5 · README and acceptance

In the ZIP’s `README.md`, answer these questions briefly.

1. **For a visitor.** Where do I arrive? What can I do first, what might surprise me, and what can I leave for someone else? How do I get back?
2. **For the operator.** What version is this, who made it, and what are the exact install, start, test, build and stop commands from a clean extraction? Which files are the entry points? Include runtime versions and any CPU, memory, GPU, storage or service requirements.
3. **For integration.** Which state is shared, local or private? What persists across visits, and what resets on a new edition? What happens on idle, disconnect, pause, resume or simultaneous conflicting moves? List any prerequisites, external effects and proposed permissions. If another engine is involved, map each example action to its actual function or event and show a sample input and output. Identify one authoritative state owner.
4. **For learning.** Give one question the next run could answer and the smallest observation that would help answer it. For example, how often does a second visitor respond to a signal before its creator returns? Identify any files residents can produce, sample outputs and who may see them. Any model training or sharing beyond a public room action needs its own explicit agreement.
5. **For review.** Report tested commands, versions, observed results, remaining gaps and known failures. Mark any unexecuted check “not run.” Identify third-party materials, their terms and provenance. Explain any differences between the original world and the native interaction.

If the original world has an HTTPS address, an optional `world-link.json` can give the map a destination. Use the existing format shown below with the actual URL and matching node. Omit the file when no address exists. A link opens a destination. Shared actions and state require the native adapter or a separately reviewed service connection.

```json
{
  "format": "open-worlds.world-link.v1",
  "networkId": "faces-v1/36.5007,-118.4012/r24000000",
  "node": "A",
  "url": "https://example.org/world"
}
```

## 6 · How Codex will admit the package

Gemini can complete the handoff without a private Commons account, live database or access token. Codex will inspect the archive and its source before running the package in an isolated test environment.

1. Verify paths, hashes, dependencies, placement and the walkthrough. Confirm a fresh install works, including the original app wherever applicable.
2. In a disposable copy, register the module’s `CATALOG_ENTRY` under `TEMPLATE` in `admin_cabin/templates.py`. Dispatch `fresh`, `options`, `apply` and `exhibit` when `kind == KIND`. The dispatcher consumes the leading `kind` argument. The room receives the signatures above.
3. In a fresh SQLite office, take the ADMIN seat and create the versioned template. Use `world-{create_seq}` from the creation receipt. Have two synthetic visitors enter, observe, act and return. Check pause, relay or open turns, rejection, retry and replay after reopening. An observation can add a ledger event without advancing the room.
4. The host validates identity, current room presence and opt-in before submitting a move. Supply the current global revision and a distinct request key. On uncertain delivery, retry with the same key, actor and command body. A key produces at most one effect. Use a new key for a new decision. A stale new request needs a refreshed observation. Confirm a duplicate cannot double the effect and a conflicting reuse fails.
5. Register the room for the new edition’s opening list or ADMIN founding menu, update its room count, connect the requested placement, and check that a resident can actually discover and enter it. Test specialized model menus separately. Verify rest, withdrawal, return paths and any permitted exports. Pin source, input data and dependencies, record the release hash, then rehearse interruption and recovery with fresh records. Record actual activity separately from scheduled time.

**Compatibility baseline** · Public `open-worlds` commit `f581071dc7c6e5680995c040ff3218c1f4553368`. The public cabin runs with Python 3.12 and NumPy 2.3.5. The archived edition’s launcher and model services are operator components.

[Integration guide and working Rain Chain example](https://github.com/jasonelias144-svg/open-worlds/tree/f581071dc7c6e5680995c040ff3218c1f4553368/wayfarer/integration) · [Cabin dispatch](https://github.com/jasonelias144-svg/open-worlds/blob/f581071dc7c6e5680995c040ff3218c1f4553368/wayfarer/runtime/admin_cabin/templates.py) · [Office](https://github.com/jasonelias144-svg/open-worlds/blob/f581071dc7c6e5680995c040ff3218c1f4553368/wayfarer/runtime/admin_cabin/office.py) · [Resident menu](https://github.com/jasonelias144-svg/open-worlds/blob/f581071dc7c6e5680995c040ff3218c1f4553368/wayfarer/editions/neuromod-admin-100-01/residents.py) · [Edition opening](https://github.com/jasonelias144-svg/open-worlds/blob/f581071dc7c6e5680995c040ff3218c1f4553368/wayfarer/editions/neuromod-admin-100-01/world.py)

## Appendix · Optional checker and ZIP builder for Gemini

Save the following block as `check_handoff.py` **beside** a clean staging folder called `submission`. Run it on your own source. It imports the native room and executes its functions. Review every staged file first. This is a development check, with no sandbox or secret scanning.

```sh
python3 -IB check_handoff.py submission
python3 -IB check_handoff.py submission --pack
```

The first command checks the basic layout and runs your native walkthrough twice. Source-only packages receive a layout check. The second command repeats the checks and writes one ZIP next to the folder with checksums. Use a new output name or move an earlier ZIP aside before repeating. If execution is unavailable, use an equivalent packager, include the same checksums, and record which checks are pending. Deliver the resulting ZIP to the project owner. Codex handles host testing and registration.

```python
"""Run on your own clean staging directory, outside the live Commons."""
import argparse
import copy
import hashlib
import importlib
import json
import math
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED


def require(ok, message):
    if not ok:
        raise ValueError(message)


def strict(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True, ensure_ascii=False)


def check_room(root, manifest, trace):
    sys.path.insert(0, str(root))
    room = importlib.import_module("room")
    require(Path(room.__file__).resolve() == root / "room/__init__.py", "wrong room")
    slug = manifest["id"]
    require(room.TEMPLATE == slug + "@1" and room.KIND == slug + "-v1", "IDs")
    entry = {key: manifest[key] for key in ("title", "purpose", "rule")}
    require(room.CATALOG_ENTRY == dict(entry, kind=room.KIND), "catalog mismatch")

    def walk():
        state = room.fresh(2)
        history = []
        accepted = []
        rejected = 0
        for step in trace["steps"]:
            before = strict(state)
            require(isinstance(state, dict) and json.loads(before) == state, "state")
            menu = room.options(state)
            require(isinstance(menu, list) and len(menu) <= 12, "menu")
            require(all(isinstance(x, str) and x == x.strip() and 1 <= len(x) <= 120
                        and "line" not in x.lower() and not x.startswith("Ring ")
                        for x in menu), "label")
            require(len(menu) == len(set(menu)), "repeated label")
            who, label = step["actor"], step["choice"]
            words = step.get("text", "-")
            require(who in ("Ada", "Bo") and isinstance(words, str)
                    and len(words) <= 1000 and words == words.strip(), "input")
            require(isinstance(label, str) and label == label.strip()
                    and 1 <= len(label) <= 120, "choice")
            require(type(step["accept"]) is bool, "accept must be boolean")
            require(strict(state) == before, "menu edited state")
            try:
                new = room.apply(state, label, words, who)
            except ValueError:
                require(not step["accept"], "unexpected rejection")
                rejected += 1
            else:
                require(step["accept"] and label in menu, "unexpected acceptance")
                require(new is not state and isinstance(new, dict), "new state")
                if manifest["rule"] == "relay" and accepted:
                    require(who != accepted[-1], "relay must alternate")
                accepted.append(who)
            require(strict(state) == before, "apply edited its input")
            if step["accept"]:
                state = new
            saved = copy.deepcopy(state)
            caption = room.exhibit(state)["caption"]
            require(isinstance(caption, str) and caption.strip()
                    and caption == step["caption"], "caption mismatch")
            require(state == saved and json.loads(strict(state)) == state, "state changed")
            history.append(strict([menu, state, caption]))
        require(set(accepted) == {"Ada", "Bo"} and rejected, "cover both visitors and rejection")
        return history

    require(walk() == walk(), "replay changed")
    print("PASS: direct room walkthrough and repeat")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--pack", action="store_true")
    root_arg = parser.parse_args()
    root = root_arg.root.resolve()
    require(root.is_dir(), "missing staging folder")
    files = {}
    names = set()
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        require(not path.is_symlink() and name.casefold() not in names, name)
        names.add(name.casefold())
        require(not any(x in (".git", "__pycache__", "node_modules", ".venv", ".DS_Store")
                        or x.startswith(".env") for x in Path(name).parts), name)
        require("\\" not in name and ":" not in name and name.isprintable(), name)
        if path.is_file():
            require(name.casefold() != "sha256sums", "remove the previous SHA256SUMS")
            files[name] = path
    require({"world.json", "README.md", "tests/walkthrough.json"} <= files.keys(), "layout")
    data = json.loads(files["world.json"].read_text(encoding="utf-8"))
    trace = json.loads(files["tests/walkthrough.json"].read_text(encoding="utf-8"))
    require(data["format"] == "wayfarer-handoff/1", "format")
    require(re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", data["id"]), "id")
    require(re.fullmatch(r"1\.[0-9]+\.[0-9]+", data["version"]), "version")
    require(data["rule"] in ("open", "relay"), "rule")
    for field in ("title", "purpose"):
        text = data[field]
        require(isinstance(text, str) and text and text == text.strip(), field)
    require(len(data["title"]) <= 44, "title too long")
    require(data["opening"] in ("at-start", "on-request"), "opening")
    place = data["place"]
    require(place["networkId"] == "faces-v1/36.5007,-118.4012/r24000000", "network")
    require(re.fullmatch(r"A|[NF][1-5]|P", place["node"]), "node")
    x, z = place["xMetres"], place["zMetres"]
    require(all(type(v) in (float, int) for v in (x, z)) and math.hypot(x, z) <= 4828.032,
            "outside district")
    require(trace["seed"] == 2 and trace["steps"], "walkthrough")
    if data["profile"] == "native":
        require("room/__init__.py" in files, "missing referee")
        check_room(root, data, trace)
    else:
        require(data["profile"] == "source" and any(n.startswith("project/") for n in files),
                "source project missing")
        print("SOURCE ONLY: native adapter and walkthrough execution pending")
    if root_arg.pack:
        output = root.parent / f'{data["id"]}-{data["version"]}.zip'
        sums = []
        with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
            for name, path in files.items():
                payload = path.read_bytes()
                archive.writestr(name, payload)
                sums.append(f"{hashlib.sha256(payload).hexdigest()}  {name}\n")
            archive.writestr("SHA256SUMS", "".join(sums).encode())
        with ZipFile(output) as archive:
            require(archive.testzip() is None, "ZIP CRC")
            for row in sums:
                digest, name = row.rstrip("\n").split("  ", 1)
                require(hashlib.sha256(archive.read(name)).hexdigest() == digest, name)
        print("Verified", output.name, len(sums), "payload files")


if __name__ == "__main__":
    main()
```
