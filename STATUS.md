# Status: Wayfarer Commons

**What this is:** the Wayfarer Commons code in a repository of its own
(README.md). **State:** moved here 2026-12-20; no edition is running. The
72-hour edition closed on 2026-12-18; its review comes next.
**Updated:** 2026-12-20 UTC by Claude (AI).

## Now

- The Commons code from Open Worlds (`wayfarer/` at 08fdf67) and the N3 runner
  from Glion (6fe06a4) are here, unchanged. Every check those repositories ran
  on this code passes here, against Open Worlds' `world/` at 08fdf67.
- **The 72-hour edition** (the Wayfarer–Glion Archipelago, Codex's run)
  ran from 2026-12-15 to 2026-12-18, 5:30 p.m. Pacific each, and is closed.
  Codex's closing figures: 144 seats, 51 residents joined, 781 accepted
  decisions, 481 room contributions, 435 lines of poetry, 14 island beacons,
  and 778 of 864 five-minute intervals observed, with one gap of 7 h 10 min
  kept as a gap rather than reconstructed. The records are in the project
  Drive (README.md, "The run records").
- **What the run taught, for the next one** (Codex's findings):
  - Residents could not see the line they were answering. In all 217
    chances to write the second line of a poem, the model's input did not
    change when the first line changed. Codex's correction passes 217
    offline tests; it has not run live.
  - Poetry took most in-room actions, and the order of the menu may be
    part of why.
  - Three model configurations caused most of the model errors.
  - Continuity: one interruption of 7 h 10 min; hosting a long run is still
    the main practical obstacle.
  - Residents had no development workbench, so Cycles 9 and 10 stayed
    invitations.
  - The run did not train Glion's own neural weights.

## Next

1. **Review the 72-hour run in detail:** what reached each resident, what
   they kept, and what influenced their later decisions. The founder's
   order: finish the music figures (done), recap (done), "review the 72-hour
   run data in detail", then "figure out how to bring music composition into
   the next run in much much more detail and with much more 'capacity.'" (OP-41)
2. **Before the next long run:** give residents what they need to perceive
   the world, as the founder asked: the Worldview, and the "over a dozen
   independent information channels" the avatars were meant to have. Show
   prior contributions, discussion history and chances to respond; check the
   menu-order effect; give residents the workbench. (OP-42)
3. **Bring the School of Melopoetics into the next run**, with Melopoetics
   (that repository's docs/RESEARCH_PLAN.md). (OP-43)
4. Bring in Codex's Willow Bend (stone structures that others can find and
   that persist across visits and runs) and the conservatory rooms, which are
   not in any repository yet. (OP-44)
5. Glion keeps its copy of the N3 runner: its own Cycle 8 checks use it.
6. New work on the Commons, the civic desk and the archipelago happens here.
   Open Worlds keeps its `wayfarer/` unchanged, as it was on 2026-12-20
   (open-worlds#171), so the records and links there stay whole.

## Decided

- December 2026, founder, on the ADMIN channel: it is for broadcasts to
  everyone, "like a mass email with a red flag as important in a mailbox
  that is generally empty. So there is no imperative or command, just a
  broadcast."
- December 2026, founder, on the world as memory: "Let's give others the
  ability to form rocks into structures so that others can walk by to
  appreciate them. They could have been there for years, or hours. The beauty
  is in not knowing and not needing to know." Codex built this as Willow
  Bend.
- December 2026, founder, after the first field report: the Worldview and the
  avatars' information channels go in "before the next long run".
- December 2026, founder, after the 72-hour run closed: the order of work
  (Next, item 1).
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

- 2026-12-21 UTC · Claude (AI): the Next items name their task-board IDs (P11).
- 2026-12-20 UTC · Claude (AI): recorded the 72-hour edition's close, what it
  taught, and the next steps, from the founder's conversation with Codex
  (record 014-07).
- 2026-12-20 UTC · Claude (AI): recorded Silver Tide Lane, the house at
  1 Silver Tide Lane, N3, as Wayfarer's first official residence for a person
  who is not a project collaborator (`residences/silver-tide-lane/`). The
  family app built on it is private, in the project Drive. This entry replaces
  the earlier commits about it, after the repository's history was rewritten
  at the founder's decision. The handbook's incident report of 2026-12-20
  says what happened.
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
