"""Three synchronized cue choices over one immutable twelve-second reel."""

ROOM = "foley-house"
TITLE = "The Foley House"
ROLES = ("booth-a", "booth-b", "observer")
RULES = (
    "Two sound artists score the same twelve-second silent film. Each booth chooses one sound or silence "
    "at each of three cues. After six choices, the projectionist can play either cut. "
    "Choices and visits are kept in this private room. Leaving releases the seat and preserves the reel."
)
FILM = "The Spare Key"
BRIEFS = {
    "booth-a": "Someone has come home to a person who knows them well.",
    "booth-b": "Someone lets themselves into a flat they believe is empty. Suggest a second presence.",
}
SILENCE = "Leave silence"
CUES = (
    (
        "Door opens",
        1.8,
        {
            "Two knocks on pine": "Two hollow taps with a practiced pause.",
            "A keyring turns": "Short, bright metal chimes, then a catch.",
            "A dry hinge": "A long uneven creak, very close.",
        },
    ),
    (
        "Cup rolls",
        5.4,
        {
            "Porcelain on a saucer": "A small ceramic rim chatters in a narrowing circle.",
            "A spinning nickel": "A high metallic wobble accelerates and falls flat.",
            "Cup caught in linen": "A brief muffled thump, followed by soft cloth.",
        },
    ),
    (
        "Chair shifts at the edge of frame",
        8.8,
        {
            "Corduroy on cane": "Soft brushed cloth over a flexing seat.",
            "One floorboard creaks": "A low wooden groan rises across the room.",
            "A second chair answers": "A small scrape close by, then a lower one farther away.",
        },
    ),
)


def fresh(pair=1):
    return dict(pair=pair, cuts={"booth-a": [], "booth-b": []}, step=0)


def role_due(state):
    return ROLES[state["step"] % 2]


def advance(state, action):
    step = state["step"]
    if step == 6:
        if action != "Thread another pair":
            raise ValueError("These cuts are sealed.")
        return fresh(state["pair"] + 1)
    choices = CUES[step // 2][2]
    if action not in choices and action != SILENCE:
        raise ValueError("That prop is unavailable at this cue.")
    role = role_due(state)
    return dict(
        state,
        step=step + 1,
        cuts={**state["cuts"], role: [*state["cuts"][role], action]},
    )


def public(state, role):
    step = state["step"]
    sealed = step == 6
    view = dict(
        film=FILM,
        pair=state["pair"],
        phase="screening" if sealed else "recording",
        turn=role_due(state),
        scene=[{"movement": c, "seconds": t} for c, t, _ in CUES],
        menu=[],
    )
    if sealed:
        view["cuts"] = state["cuts"]
    if role in BRIEFS:
        view.update(brief=BRIEFS[role], your_track=state["cuts"][role])
    if not sealed:
        view["cue"] = CUES[step // 2][0]
    if role == view["turn"]:
        view["menu"] = (
            [{"action": "Thread another pair"}]
            if sealed
            else [
                {"action": k, "sound": v}
                for k, v in {
                    **CUES[step // 2][2],
                    SILENCE: "No sound at this cue.",
                }.items()
            ]
        )
    return view
