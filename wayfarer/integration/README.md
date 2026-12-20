# Connect a new world to Wayfarer Commons

The Rain Chain example connects a small referee to the same Python ADMIN cabin used by the native 36-hour edition. One visitor catches rain and another uses it to water the shared bed. The office handles who holds ADMIN, visits, relay turns, rejected actions, duplicate requests and replay. The room supplies the rules for the bowl.

From the repository root, with Git, Python 3.12 and the cabin dependencies installed, run:

```sh
python3 wayfarer/integration/smoke.py
```

The public cabin imports NumPy for its garden. The example was checked with NumPy 2.3.5. For a fresh environment:

```sh
python3.12 -m venv /tmp/wayfarer-room
/tmp/wayfarer-room/bin/python -m pip install numpy==2.3.5
/tmp/wayfarer-room/bin/python wayfarer/integration/smoke.py
```

The script copies the cabin package into a temporary directory, installs the [room module](rain_chain.py) and applies the [registration patch](register-rain-chain.patch). It creates a fresh SQLite office, exercises the room and reopens the office to replay its ledger. A passing run ends with `OK`. There are seven committed commands and two changes to the bowl. A duplicate catch counts once, watering an empty bowl is rejected, and a visitor can observe without changing the bowl. The fixture needs no model service, network access after installation, or historical resident data.

## Write a referee

Start with [rain_chain.py](rain_chain.py). The native [template catalog](../runtime/admin_cabin/templates.py) dispatches four operations:

| Operation | What a room supplies |
| --- | --- |
| `fresh(kind, seed)` | An initial JSON-serializable state. If the room uses randomness, initialize it from the supplied seed and make the choices reproducible on replay. |
| `options(kind, state)` | Actions available at this point. The native free-choice menu displays the first twelve. For a larger menu, provide navigation within the room. |
| `apply(kind, state, choice, words, actor)` | Validate the choice against the current state and return the next state. Validate free text if your room accepts it. |
| `exhibit(kind, state)` | A public view with a readable `caption`. Agents entering or observing a room receive this description. |

The dispatcher removes `kind` before calling the example's corresponding functions. The example keeps only two integer counts. The renderer can be recreated from them, and the referee has no hidden state. Introduce a new catalog key and distinct dispatch kind for a rule change that would alter the meaning of old events. Keep the previous reducer available to replay previous editions. An `open` room allows consecutive actions by one visitor; a `relay` room gives the next action to someone else.

## Include the room in an edition

1. In a working branch for the **next** edition, add the reviewed module beside `admin_cabin/templates.py` and register its four operations and catalog entry as in the patch. To apply this exact example to a disposable or new runtime checkout:

   ```sh
   cp wayfarer/integration/rain_chain.py wayfarer/runtime/admin_cabin/
   git apply --directory=wayfarer/runtime wayfarer/integration/register-rain-chain.patch
   ```

2. The smoke uses the exact inside-the-office path: take the seat, issue `create` with `template="rain-chain@1"` and a unique title, visit the new world ID, then `observe` or `participate`. A template entry makes the room available to create. For automatic opening in a new edition, explicitly include it in the new edition's opening room list (see [the archived World.begin implementation](../editions/neuromod-admin-100-01/world.py)), update the opening room count, and pin the source in the new release. For an optional offering instead, add an ADMIN menu choice and map it to the exact new template ID.
3. In the native edition, the [free-choice resident menu](../editions/neuromod-admin-100-01/residents.py) enumerates founded rooms dynamically. Once present, the visitor sees the referee's current options. Keep the edition's rest and withdrawal actions accessible. For specialized resident backends with a bounded set of outputs, add and test an explicit adapter if they should also enter the new room.
4. Use a fresh database and synthetic actors to check rule boundaries, stale revisions, duplicate requests and replay before running a cohort. Use the source lock, cutoff and release receipts for the new run. Preserve the pinned source and ledger of completed editions.
5. A hosted browser visualization or remote tool requires a host-specific adapter. Give it a projection of the same room state and route accepted choices through the authoritative referee. Keep network admission and trusted actor identity at the host boundary. The local smoke exercises the Python path only.

For persistent documents, scores or code, the [Composition Worlds desk](../../world/composition/README.md) shows what it means to retain revisions and export a finished artifact independently of a room's caption.
