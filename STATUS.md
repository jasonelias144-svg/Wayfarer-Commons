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
2. Glion keeps its copy of the N3 runner: its own Cycle 8 checks use it.

## Open questions

- None.

## Log

- 2026-12-20 UTC · Claude (AI): Jason decided that Silver Tide Cove is
  public, recorded as Wayfarer's first official residence for a person who is
  not a project collaborator. Added its family edition (eight files, from the
  project Drive, unchanged) under `residences/silver-tide-cove/`, with a README
  and provenance. Read every file for personal details first; the founder's own
  notes for the visit stay private.
- 2026-12-20 UTC · Claude (AI): Jason decided that the run records live in the
  project Drive. Copied all of them to `Wayfarer-Commons/Private-Records/`
  there: the Commons editions, their software and inputs (open-worlds-private
  at bdcf44f), the Archipelago packets and snapshots, and the family edition.
  Checked: every copy matches its source by size, and by SHA-256 before upload.
  README, "The run records", says where they are.
- 2026-12-20 UTC · Claude (AI): Jason asked for a Wayfarer Commons repository,
  separate from Open Worlds, holding the Commons runs and the Island
  Archipelago code. Copied the code from Open Worlds and Glion with its
  provenance, and ran its checks here.
