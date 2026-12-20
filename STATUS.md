# Status: Wayfarer Commons

**What this is:** the Wayfarer Commons code in a repository of its own
(README.md). **State:** moved here 2026-12-20; no edition is running.
**Updated:** 2026-12-20 UTC by Claude (AI).

## Now

- The Commons code from Open Worlds (`wayfarer/` at 08fdf67) and the N3 runner
  from Glion (6fe06a4) are here, unchanged. Every check those repositories ran
  on this code passes here, against Open Worlds' `world/` at 08fdf67.

## Next

1. Glion keeps its copy of the N3 runner: its own Cycle 8 checks use it.
2. New work on the Commons, the civic desk and the archipelago happens here.
   Open Worlds keeps its `wayfarer/` unchanged, as it was on 2026-12-20
   (open-worlds#171), so the records and links there stay whole.

## Decided

- 2026-12-20, founder: "Yes, please copy over all the Wayfarer run records to
  the Wayfarer-Commons folder." They are in the project Drive,
  `Wayfarer-Commons/Private-Records/` (README.md, "The run records").
- 2026-12-20, founder, excerpt (a clause about funding is left out, because
  the funder is not named in public records): "And you can leave only the
  family visit information private. But since this is intended to be a
  publicly inhabited space eventually, I told my mom she had the first
  residence there, so the Silver Tide Lane material should all stay and be
  public, so that it is recorded as the first official residence for a human
  that is not a project collaborator".
- 2026-12-20, founder, the same day: "Yes, I should have drawn a distinction
  between Silver Tide Cove and Silver Tide Lane. The Silver Tide Lane was made
  first for my mom and should be public. After that, and building on it, there
  is an app that I plan to share with the my family during my Christmas visit
  with them. So that was made for that effort and should be kept separate. It
  was always meant as a placeholder to fine tune before sharing, so lists keep
  the family app material private, but the Silver Tide Lane residence work
  public." So Silver Tide Lane, the residence, is public
  (`residences/silver-tide-lane/`), and the Silver Tide Cove family app is
  private, in the project Drive.
- 2026-12-20, founder, later the same day: "Yeah, I probably did agree, but
  just to keep the two separate, return the original name of Silver Tide Lane
  and once the app is ready, we make it public and switch the names. So the
  final name will be Silver Tide Cove, or that is the name of the whole area,
  which is what I thought, leaving the original residence at Silver Tide Lane.
  Either way, my mom's residence is public and the family gathering is
  private. That's the basic idea." So the residence keeps the name Silver Tide
  Lane; when the family app is public, Silver Tide Cove becomes the name of
  the whole area, and the residence stays at Silver Tide Lane.

## Open questions

- None.

## Log

- 2026-12-20 UTC · Claude (AI): withdrew the Silver Tide Cove family-app
  files that #3 had published (merged at dc47d88, public for about 20
  minutes), at the founder's correction: they are private. Recorded Silver Tide
  Lane, the residence, as public in their place. The files remain in this
  repository's history (commit cf39de0 and pull request #3) until the founder
  decides whether to rewrite it.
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
