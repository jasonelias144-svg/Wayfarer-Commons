"""One optional model-selected instruction for comparing the original and developed ear."""

import json
from operator import and_, or_, xor

import torch
from models import MotifEar, weights
from neuromod2.growing_coder import GATES

PATCH_ID = "ear-disagreement-v1"
BRIEF = "Flag a score when exactly one listener recognizes it"
OPERATIONS = {"AND": and_, "OR": or_, "XOR": xor}
# Independent examples specify the desired behavior, including the no-listener case.
CASES = [
    (False, False, False),
    (False, True, True),
    (True, False, True),
    (True, True, False),
]


def examine(opcode):
    operation = OPERATIONS[opcode]
    return [operation(a, b) == expected for a, b, expected in CASES]


@torch.no_grad()
def propose(coder):
    scores = coder.scores(BRIEF)[0]
    if scores.shape != (len(GATES),) or not torch.isfinite(scores).all():
        raise ValueError("Invalid coder output")
    opcode = GATES[int(scores.argmax())]
    tests = examine(opcode)
    return dict(
        brief=BRIEF,
        proposedOpcode=opcode,
        passed=sum(tests),
        cases=len(tests),
        installed=all(tests),
        logits=scores.tolist(),
        source="rebuiltV144.workshopReadout",
    )


def compare_ears(db, phrase, current_hit):
    row = db.execute("SELECT state FROM minds WHERE owner=?", (PATCH_ID,)).fetchone()
    if row is None:
        return None
    patch = json.loads(row[0])
    if not patch["installed"]:
        return None
    origin = MotifEar(weights(23, 7))
    before = any(origin.listen(("score", p) for p in phrase))
    after = before if current_hit is None else current_hit
    return dict(
        origin=before,
        current=after,
        flagged=bool(OPERATIONS[patch["proposedOpcode"]](before, after)),
    )


PRACTICE_ID = "ear-coder-practice-v1"
# The explicitly failed brief is a known repair target. The six transfer prompts are separate.
LESSONS = (
    ("both inputs must be on", "AND"),
    ("accept only when both lights show", "AND"),
    ("one input or both may pass", "OR"),
    ("at least one light is on", "OR"),
    ("exactly one of the two", "XOR"),
    ("the signs must be different", "XOR"),
)
TRANSFER = (
    ("both signals must be 1", "AND"),
    ("return true if both are active", "AND"),
    ("either light may be on", "OR"),
    ("accept one or accept both", "OR"),
    ("one active input but never both", "XOR"),
    ("accept only a single active input", "XOR"),
)


@torch.no_grad()
def practice(coder):
    """Fit a residual in the portable readout only. Rejected coefficients stay out of the suit."""

    def inputs(prompt):
        return coder.encode(prompt).flatten().tolist()

    train = (*LESSONS, (BRIEF, "XOR"))
    train_keys = {tuple(inputs(prompt)) for prompt, _ in train}
    test_keys = [tuple(inputs(prompt)) for prompt, _ in TRANSFER]
    if len(set(test_keys)) != len(test_keys) or train_keys.intersection(test_keys):
        return {
            "accepted": False,
            "reason": "evaluation cues collide after tokenization",
        }, None

    x = torch.cat([coder.coder.features(coder.encode(p)) for p, _ in train])
    x = torch.cat((x, torch.ones_like(x[:, :1])), dim=1).double()
    logits = torch.cat([coder.scores(p) for p, _ in train])
    targets = (
        torch.nn.functional.one_hot(torch.tensor([GATES.index(k) for _, k in train]), 3)
        * 8
    )
    correction = torch.linalg.lstsq(
        x, (targets - logits).double(), driver="gelsd"
    ).solution.float()
    weight = coder.readout.weight.detach().clone()
    bias = coder.readout.bias.detach().clone()

    def matches():
        return [GATES[int(coder.scores(p)[0].argmax())] == k for p, k in TRANSFER]

    original = matches()
    try:
        coder.readout.weight.add_(correction[:-1].T)
        coder.readout.bias.add_(correction[-1])
        patch = propose(coder)
        updated = matches()
        accepted = (
            patch["installed"]
            and sum(updated) > sum(original)
            and all(not ok or new for ok, new in zip(original, updated))
        )
        report = dict(
            accepted=accepted,
            repairTestsPassed=patch["passed"],
            repairTestsTotal=patch["cases"],
            transferBefore=original,
            transferAfter=updated,
            trainingExamples=len(train),
            distinctTransferExamples=len(test_keys),
            changedScalars=int(
                (weight != coder.readout.weight).sum()
                + (bias != coder.readout.bias).sum()
            ),
            candidateParameters=weight.numel() + bias.numel(),
            architectureChanged=False,
            installedOpcode=patch["proposedOpcode"] if accepted else None,
        )
        overlay = (
            dict(weight=coder.readout.weight.tolist(), bias=coder.readout.bias.tolist())
            if accepted
            else None
        )
        return report, overlay
    finally:
        coder.readout.weight.copy_(weight)
        coder.readout.bias.copy_(bias)
