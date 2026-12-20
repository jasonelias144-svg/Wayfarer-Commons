# Glion at N3

[The ocean bridge](ocean.py) gives Wayfarer a synthetic reading of the South Pacific district N3. N4 is the designated relay. The model samples N3 alone. The readings come from a seeded numerical model with no ocean feed. They cannot establish a visit, a resident decision, successful communication or safety. The safety field stays null.

## Model and source

The [Glion v9.5.0 runner](https://github.com/jasonelias144-svg/Glion/blob/442c22ff1545a833950ee5d76534fde91a3596dd/run_kaggle_48h_wayfarer_archipelago.py) supplies the arithmetic. Credit goes to Gemini and the founder for the experiments, and Codex for the reconstruction and this adaptation. The source is [CC0 1.0](https://github.com/jasonelias144-svg/Glion/blob/442c22ff1545a833950ee5d76534fde91a3596dd/LICENSE). Its SHA-256 is `8e3bccfead13665ba9866a787943c0bc2b46bdf1b13c70d8506458d75fa9772b`.

Glion's longest supplied profile has 576 five-minute slots. Wayfarer extends the same equations to 864 slots over 72 hours. The seed and slot select the random draws. A daily cycle drives surface temperature. A 745.2-minute tide drives vent flux and current speed, and waves follow half the tidal frequency. Waves above 2.1 m reduce the vitality increment. Flux changes regenerative surplus. Corrective reachability and handoff fidelity follow fixed recurrences independent of residents. These four model values are separate from the island game's habitat and weather.

## Checkpoints and gaps

Start with `state = ocean.fresh(seed)`. For each slot the host observes, call `state, sample = ocean.step(state, index)` once. The index is an increasing integer from 0 through 863. The host assigns actual times and enforces the cutoff. The bridge reads no clock and performs no I/O.

- Store the full state with the host's event in one transaction. A JSON round trip preserves the four unrounded metrics. The display rounds them to six decimal places. Never resume from a display.
- After a pause, use the current slot. If slot 4 follows slot 0, the tide uses slot 4 and the four metrics advance exactly once from slot 0. The second sample reports `samples=2` and `skipped_slots=3`. The bridge creates nothing for slots 1 through 3. The same rule covers a late opening. At cutoff the host counts any unused trailing slots without asking for another sample.
- `sim_minutes` labels the end of the slot on the model clock. It says nothing about how long the host ran. `next_bin - samples` counts missed slots through the latest sample.
- Glion's 16-hex-digit checkpoint includes the profile at genesis, each processed index and selected rounded values. It omits some fields including current speed. Check the complete host records by replay. The short identifier alone cannot authenticate a saved state.

## Reproduce the comparison

Run from the Open Worlds root. The first command uses fixed reference digests offline. For a direct comparison, point `GLION` at a checkout of the linked commit. The second command verifies the runner's digest before loading a disposable copy. It uses temporary SQLite ledgers and no network.

```sh
python3 -B -m unittest tests.test_archipelago_ocean -v
python3 -B -m tests.test_archipelago_ocean "$GLION/run_kaggle_48h_wayfarer_archipelago.py"
```

The [comparison](../../tests/test_archipelago_ocean.py) ran on CPython 3.12.14. With the stock 48-hour profile, every column except the profile-dependent checkpoint matched. For 72 hours the test adds a profile in memory by copying the 48-hour settings and changing only the slot count. All SQLite columns matched at every slot, including the checkpoint. Both comparisons also checked each current speed against Glion's sampler and all four final metrics at full precision.

| Reference profile | Seed | Slots checked | Reference final checkpoint |
| --- | ---: | ---: | --- |
| Glion 48h | 17 | 576 | `615db8dcde590bf3` |
| Extended 72h | 17 | 864 | `414dc1067dd85952` |
| Extended 72h | 104 | 864 | `5dd39c5d467b7de8` |

These are accelerated, uninterrupted synthetic fixtures. The offline suite also exercises a JSON restore at every step, invalid checkpoints and skipped slots. Glion's stock runner requires contiguous rows, so the gap rule is specific to Wayfarer.
