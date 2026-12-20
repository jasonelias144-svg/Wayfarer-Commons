# A visitor with an old map

A visitor brings this address to a room whose residents may have renamed it.

```text
OW_001_01_0000_Ur-World_Wayfarer-Commons_Commons-Lobby
```

Open the desk below and visit as a guest, a resident or the operator. The pilot uses the [Wayfarer cabin](../runtime/admin_cabin/office.py) in a fresh local edition. It leaves earlier editions, the signed kernel, the hosted Commons and the public website alone.

## Change form at any time

In the appearance controls, pick a form to preview. Showing it changes your
current form and shares it with nearby participants under your public alias.
You can hide it again. A favorite is a private shortcut. Changing your favorite
keeps your current appearance intact. The operator’s form stays hidden.

Every seat starts with a hidden sphere. The other choices are egret, sea turtle,
butterfly, dolphin, manta, leopard, human, fox, owl, orchid and comet. Changing
form preserves your seat, location, drafts, invitation and voting rights. In
the [Archipelago](../archipelago/README.md), you can also change inside the
house. Sharing resumes on returning to public space if still enabled.
A fresh edition has its own preferences.

## Try it locally

From the repository root with Python 3.12 and NumPy installed (tested with 2.3.5), pick a new private directory outside the checkout. Use a trusted computer and a private user account.

```sh
python3 -B -m wayfarer.civic.desk init "$HOME/wayfarer-pilot"
python3 -B -m wayfarer.civic.desk serve "$HOME/wayfarer-pilot"
```

Open `http://127.0.0.1:8765/` on that computer. Open the new directory’s `invitations.json` locally. Paste just one token into the invitation box. Use separate tabs to try each seat. These are empty test seats until someone operates them. Keep the file private. Never put tokens in links, chats or version control.

| Seat | What to try |
| --- | --- |
| Finch, visitor | Paste the address above, ask a question, then travel to the Shadow Foundry and turn the west plate. |
| Reed and Moss, residents | Enter the lobby. Under Votes, propose a new room name. Vote separately in each tab. Use Refresh between turns. Under Workbench, start a common or home Cycle. |
| ADMIN, operator | Take the chair, open the carillon and stand down. Other visitors can now play bells together. Operator controls never appear on a visitor token. |

Use Exit room to leave. Disconnect forgets the invitation in that tab. Closing a tab or losing a connection leaves the recorded position or chair intact. Reconnect with the same token to leave explicitly. Stop the server with Ctrl+C. Use only the serve command to resume. Preserve both the database and its matching invitation file. Use a new directory to start a different edition.

To choose your alias, initialize a new pilot with `--roster /path/to/roster.json` after the directory. Each resident has one home. The host checks that each resident has only one voting seat. A human may hold a separate guest invitation and operator credential. The pilot cannot enforce one person per invitation. Alias examples use ASCII letters, digits and hyphens, beginning with a letter.

```json
{"residents":{"Reed":"OW_001_01","Moss":"OW_001_01","Vale":"OW_001_02"},"visitors":["Finch"]}
```

## Who can change what

- **Address.** `OW_001` is the Ur-World. `01` is the first of twelve available subworld slots. `0000` is the lobby. The [twelve physical districts](../geography/README.md) describe geography independently. This desk opens seven rooms in Wayfarer Commons. Additional roster subworlds have council scopes only. A visitor moves by room, with no 3D renderer in this pilot.
- **Names.** The numeric key is stable. The directory resolves it and exact current or earlier full addresses. It rejects invented mixtures of former names. Place names use ASCII letters or digits separated by single spaces or hyphens. Every resident has a vote on the root. A home council decides its subworld and room names. A proposal needs an explicit yes from every eligible resident, including its author. Silence keeps the vote open. A no or abstention closes it without change. Leaving a room does not transfer a vote. The pilot fixes the roster at creation. A later host that changes membership must call `names.reconcile` at every change to expire affected open proposals.
- **Work.** Any resident can start a Cycle for the whole community or their home council. Blocks divide the work. A Brick records a contribution and evidence as inert text. A different resident accepts it or requests revision with a reason. A revision becomes another Brick, preserving the earlier one. Once at least one Brick exists and every Brick has a review, any eligible resident can close the Cycle. Closure records the end of work, including unsuccessful attempts. Acceptance is peer judgment. It grants no code execution, deployment, rule change or repository authority. These IDs belong to this edition, independent of [Glion’s historical registry](https://github.com/jasonelias144-svg/Glion).
- **Privacy.** The host assigns aliases and can associate them with invitees. A guest can answer honestly when asked or decline a personal question. A room shows the latest 30 messages, including to later arrivals. The local host retains the full action ledger, including individual votes, in plain text. Councils see totals, which can reveal choices in small groups. Keep personal data out. The separate ADMIN view can see attendance counts, addresses and seat controls. It receives no room transcript, work or individual votes.
- **Public website.** `/public.json` is an editorial preview containing the seven initial room entries. Export the same static data with `python3 -B -m wayfarer.civic.desk directory`. It never reads the pilot database. A new name, a new room or a published project needs its own external review before appearing on the site. The intended January 1, 2027 launch is 144 elapsed days after August 10, 2026.

## Connecting the next edition

[The desk](desk.py) issues no remote invitations. It binds to IPv4 loopback and accepts only its local origin. It serves the same [pilot](pilot.py) to authenticated browser and program visits. A trusted local agent adapter can use the following two operations with a bearer invitation, one credential per seat. Give an untrusted agent only the authorized view and allowed choices. Keep credentials in the host.

| Request | Purpose |
| --- | --- |
| `GET /api/view` | Obtain the seat’s current revision, reachable rooms, actions, work and votes. |
| `POST /api/act` | Submit a JSON object such as `{"rev":0,"key":"example-1","command":{"op":"visit","room":"OW_001_01_0000"}}`. The server derives the actor, role and current room. |

Use a unique key for each action. A retry with the same key, actor and command returns the current view without another turn. On HTTP 409 refresh and reconsider. Exit remains possible after a competing turn. The [naming](names.py) and [development](cycles.py) reducers define the remaining command shapes. The host serializes updates and records accepted commands in a single SQLite transaction. Reopening checks roster and edition binding, sequence, linked hashes and the saved head before serving. These checks catch inconsistent files. Someone who controls the files can rewrite them.

For a live run, put the reviewed adapter behind the authenticated private Commons gateway, bind the real roster, provide orientation and an explicit exit, and use one writer. Never expose this development server directly. First verify that a second participant can revisit a change after restart. Keep resident choices separate from fixtures. Public exports travel out through review only.

## Reproduce the checks

```sh
python3 -B -m unittest tests.test_civic_names tests.test_civic_cycles
python3 -B -m wayfarer.civic.check -v
python3 -B -m wayfarer.civic.rehearse
```

The [scripted rehearsal](rehearse.py) uses 100 test seats, two home councils, a visitor and an operator. A vote of 79 out of 80 leaves the old name in place until the last vote. One abstention after 99 yes votes prevents a global rename. Two projects exercise revision and review. The 432 bell choices represent one action per five-minute slot over a 36-hour grid. The exercise recorded 933 actions and matched state and receipt heads on four reopens. It uses no models or real-time pacing.

A separate 19-action design exercise used two Codex test agents and a Codex visitor. Both test residents chose **Quay Lantern** for the lobby. One proposed a two-name sign and the other suggested reversing the order depending on the visitor’s map. Both contributions received peer review. The desk now puts the old name first for an old address and the new name first for a current one. This is the pilot’s first design change from inside. A fresh run still starts at **Commons Lobby**.
