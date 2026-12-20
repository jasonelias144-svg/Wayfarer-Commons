# Status: Wayfarer Commons

**What this is:** the Wayfarer Commons code in a repository of its own
(README.md). **State:** moved here 2026-12-20; no edition is running.
**Updated:** 2026-12-20 UTC by Claude (AI).

## Now

- The Commons code from Open Worlds (`wayfarer/` at 08fdf67) and the N3 runner
  from Glion (6fe06a4) are here, unchanged. Every check those repositories ran
  on this code passes here, against Open Worlds' `world/` at 08fdf67.

## Next

1. Remove `wayfarer/` from Open Worlds, with a pointer here, once this
   repository's `main` has it (a pull request in Open Worlds).
2. Decide where the run records live (open question below).
3. Glion keeps its copy of the N3 runner: its own Cycle 8 checks use it.

## Open questions

- For Jason: this repository is public, and the run records are private. Where
  should they live? (See README.md, "The run records".)

## Log

- 2026-12-20 UTC · Claude (AI): Jason asked for a Wayfarer Commons repository,
  separate from Open Worlds, holding the Commons runs and the Island
  Archipelago code. Copied the code from Open Worlds and Glion with its
  provenance, and ran its checks here.
