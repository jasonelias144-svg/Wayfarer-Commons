# Working in Wayfarer Commons

This repository follows the policy handbook at
https://github.com/jasonelias144-svg/policy-handbook. Read its orientation
(README.md) before your first session here. The rules below add to the
handbook; they never loosen it.

## Every session

1. Read `STATUS.md` and the open pull requests (P1).
2. Work on a branch; never push to `main` (P3).
3. End by pushing, updating `STATUS.md` on your branch, and opening or updating
   the pull request (P1).

## This repository

- **What it is:** the Wayfarer Commons code (rooms, residents, editions, the
  Islands Biosphere archipelago and the N3 ocean runner), moved here from
  Open Worlds and Glion so that it has a home of its own.
- **Test:** the steps in `.github/workflows/test.yml`. They need Open Worlds'
  `world/` package at the commit the workflow names (README.md, "Run the checks").
- **Merge method:** merge commit.

## Rules specific to this repository

- **This repository is public.** Run records, rosters, invitations, journals,
  ballots, private correspondence and anything a source marks private stay out
  of it. They live in the owner-private archives the README names.
- **Copied files keep their provenance.** `PROVENANCE.json` records where each
  copied file came from and its SHA-256, and `tools/check_provenance.py`
  checks it. A deliberate change to a copied file updates its entry, with the
  reason, in the same pull request.
- **`wayfarer/` is covered by its own `SHA256SUMS`** (`wayfarer/verify_archive.py`).
  Change an archived file only together with its digest.

## Always

- Say who made each change: `Made-by: <name> (AI|human)` in commits, and the
  "Made by" field in pull requests (P3).
- No secrets or personal data anywhere in the repository (P8).
- Report outcomes honestly: what you checked, and what you did not.
- An AI agent is "they", never "it".
