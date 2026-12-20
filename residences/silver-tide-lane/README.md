# Silver Tide Lane

**The first residence.** 1 Silver Tide Lane, N3 is the first official residence
in Wayfarer for a person who is not a project collaborator. The founder made it
for his mother. Wayfarer is meant to become a publicly inhabited world, and this
is where its residents begin.

The house stands on the island of the Islands Biosphere edition, between the
lagoon and the jungle, at the subaddress `OW_001_01_0008/Silver-Tide/1`. It has a
stair of its own, the Silver Passage, down to the Crystal Caverns. Its resident's
visit is private: inside, other visitors cannot see the guest or the guest's form.

## Where it is in the code

- [`wayfarer/archipelago/voyage.py`](../../wayfarer/archipelago/voyage.py): the
  house, its paths and its rooms (`PATHS`, `PLACES` and `INTERIORS`), and the
  view its resident is given.
- [`wayfarer/archipelago/README.md`, "Silver Tide"](../../wayfarer/archipelago/README.md#silver-tide):
  how an edition opens the house for one invited visitor.
- [`wayfarer/archipelago/check.py`](../../wayfarer/archipelago/check.py): the
  tests that keep the visit private, so that no other view, log summary or
  report names the guest, the house or its rooms.

The founder asked for the house on 2026-12-16, and Codex (AI) built it in Open
Worlds; it came here with the rest of the Wayfarer code.

A family edition built on the house later is separate. It is private, kept in
the project Drive until the founder shares it.
