"""Persistent, locally readable notes for visitors to each room."""


def local_note(state, world, ident):
    if type(ident) is int:
        for note in state["noticeboards"].get(world, []):
            if note["id"] == ident:
                return note
    raise ValueError("Choose a note on the board in your current room.")


def pin(state, actor, cmd, seq, clean):
    wid = cmd.get("world")
    if not wid or state["presence"].get(actor) != wid:
        raise ValueError("Enter this room before writing on its board.")
    note = {
        "id": seq,
        "origin": seq,
        "world": wid,
        "author": actor,
        "text": clean(cmd.get("text"), 240),
    }
    if "reply_to" in cmd:
        note["reply_to"] = local_note(state, wid, cmd["reply_to"])["id"]
    state["noticeboards"].setdefault(wid, []).append(note)
    return f"Pinned note #{seq} in {state['worlds'][wid]['title']}."


def carry(state, actor, dest, ident, seq):
    source = state["presence"].get(actor)
    note = local_note(state, source, ident)
    board = state["noticeboards"].setdefault(dest, [])
    if any(n["origin"] == note["origin"] for n in board):
        raise ValueError("That note already appears on the destination board.")
    board.append(
        {
            "id": seq,
            "world": dest,
            "origin": note["origin"],
            "author": note["author"],
            "text": note["text"],
            "from_room": source,
            "from_note": note["id"],
            "carrier": actor,
        }
    )
    return f"Carried note #{note['id']} to {state['worlds'][dest]['title']}."


def resident_view(state, actor):
    here = state["presence"].get(actor)
    local = state["noticeboards"].get(here, [])
    origins = {n["origin"] for n in local}
    # Duplicate-copy hints reveal only where a note already present here also hangs.
    copies = {
        wid: [n["origin"] for n in board if n["origin"] in origins]
        for wid, board in state["noticeboards"].items()
        if wid != here
    }
    return {
        "world": here,
        "entries": local,
        "copies": {w: ids for w, ids in copies.items() if ids},
    }


def encounters(accepted, rows, boards):
    """Verify the board shown before each choice against the ledger at its opening revision."""
    import json
    from bisect import bisect_right
    from collections import defaultdict

    visits = defaultdict(list)
    for seq, _, _, actor, body, _ in rows:
        cmd = json.loads(body)
        if cmd["op"] == "visit":
            visits[actor].append((seq, cmd["world"]))

    def location(actor, rev):
        history = visits[actor]
        i = bisect_right(history, rev, key=lambda row: row[0])
        return history[i - 1][1] if i else None

    first = {}
    board_turns = 0
    for receipt, rec in accepted:
        scene = rec["scene"]
        if "noticeboard" not in scene:
            continue
        board_turns += 1
        rev = rec["opening_revision"]
        if type(rev) is not int or not 0 <= rev < receipt[0]:
            raise ValueError("Invalid opening revision for a noticeboard view.")
        actor = rec["actor"]
        here = location(actor, rev)
        expected = [n for n in boards.get(here, []) if n["id"] <= rev][-3:]
        if expected != scene["noticeboard"]:
            raise ValueError(f"Saved board differs from the room at revision {rev}.")
        cmd = rec["choice"]
        target = cmd.get("carry", cmd.get("reply_to"))
        if target is not None and target not in [n["id"] for n in expected]:
            raise ValueError(
                f"Board action refers to a note absent from its saved view at {rev}."
            )
        for n in expected:
            if actor != n["author"] and (actor, n["id"]) not in first:
                first[actor, n["id"]] = {
                    "note": n["id"],
                    "resident": actor,
                    "world": here,
                    "turn": receipt[0],
                    "author_elsewhere": location(n["author"], rev) != here,
                }
    return {"board_enabled_turns": board_turns, "first_views": list(first.values())}
