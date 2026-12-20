"""Owner-private developmental measurements of this edition's persisted checkpoints."""

import hashlib
import importlib.util
import json

import numpy as np

from models import MotifEar, PATTERNS, Suit, weights


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tensor_inventory(arrays, architecture):
    tensors = {}
    for name, value in sorted(arrays.items()):
        a = np.asarray(value)
        tensors[name] = dict(
            shape=list(a.shape),
            dtype=a.dtype.str,
            count=int(a.size),
            sha256=digest(a.tobytes(order="C")),
        )
    return dict(
        parameters=sum(t["count"] for t in tensors.values()),
        parameterTensors=len(tensors),
        architecture=architecture,
        tensors=tensors,
    )


def from_torch(model, dimensions=None):
    arrays = {k: v.detach().cpu().numpy() for k, v in model.named_parameters()}
    modules = {k: type(v).__name__ for k, v in model.named_modules()}
    return tensor_inventory(arrays, {"modules": modules, **(dimensions or {})})


def single_listener_states(db):
    from voices import RUNNER

    spec = importlib.util.spec_from_file_location(
        "measure_score_studies", RUNNER / "score-studies.py"
    )
    study = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(study)
    study.source("legacy_batch11")
    acoustic = study.source("stage14_core")
    tri = study.source("tri_net").TriColumn(12, 12, seed=41)
    rows = dict(
        db.execute(
            "SELECT owner,state FROM minds WHERE owner IN ('Timbre','Prism','Parity')"
        )
    )
    saved = {who: json.loads(value) for who, value in rows.items()}
    if "Timbre" in saved:
        ear = acoustic.ListeningModel.restore(saved["Timbre"]["model"])
    else:
        ear = acoustic.ListeningModel(seed=7, hidden_size=4, max_modules=4)
    arrays = {}
    for i, m in enumerate(ear.modules):
        for name in ("Wx", "Wh", "b", "Wo", "bo"):
            arrays[f"module.{i}.{name}"] = getattr(m, name)
        arrays[f"module.{i}.routingPrototype"] = ear.thematic_proto[i]
    timbre = tensor_inventory(
        arrays, dict(modules=len(ear.modules), hiddenWidth=ear.H, inputWidth=ear.D)
    )
    if "Prism" in saved:
        tri.F[:] = saved["Prism"]["fast"]
    prism = tensor_inventory(
        {"slow": tri.W_base, "bias": tri.b_base, "fast": tri.F},
        dict(input=tri.d_in, output=tri.d_out),
    )
    bits = np.asarray(
        saved.get("Parity", {}).get("memory", np.zeros((12, 12))), dtype=np.uint8
    )
    return {"Timbre": timbre, "Prism": prism}, dict(
        Parity=dict(
            binaryCells=int(bits.size),
            setBits=int(bits.sum()),
            sha256=digest(bits.tobytes()),
        ),
        savedLearners=sorted(saved),
    )


def probes(ear):
    # Fixed synthetic transpositions; separate from actual third examples and natural returns.
    initial = weights(23, 7)["subjects"]

    def recognize(pitches):
        return [h.name for h in ear.listen(("probe", int(p)) for p in pitches)]

    retained = {
        k: k in recognize([91, *(91 + np.cumsum(ds))]) for k, ds in initial.items()
    }
    standard = [bool(recognize([91 + x for x in contour])) for contour in PATTERNS]
    negatives = [(0, 11, -2, 8), (0, -9, 5, -4)]
    return dict(
        originCorrect=sum(retained.values()),
        originTotal=len(retained),
        recognizedStandardContours=sum(standard),
        standardTotal=len(standard),
        unexpectedNegativeHits=sum(
            bool(recognize([91 + x for x in c])) for c in negatives
        ),
        negativeTotal=len(negatives),
    )


def model_inventory(db):
    row = db.execute("SELECT state FROM minds WHERE owner='suit-learner'").fetchone()
    ear = MotifEar(json.loads(row[0]) if row else weights(23, 7))
    suit = Suit()
    try:
        torch_coder = suit.native.base.coder
        coder = from_torch(
            suit.native,
            dict(
                hiddenWidth=torch_coder.input.out_features,
                coderContext=torch_coder.context,
            ),
        )
        models = {
            "rebuiltV144": coder,
            "originalDecisionRouter": tensor_inventory(
                suit.original, dict(denseWidths=[8, 32, 16, 1])
            ),
            "executiveDirector": from_torch(
                suit.director, suit.director.architecture()
            ),
            "suitListeningCompanion": from_torch(ear, ear.architecture()),
        }
        resident_models, other = single_listener_states(db)
        practice_row = db.execute(
            "select state from minds where owner='ear-coder-practice-v1'"
        ).fetchone()
        overlay = json.loads(practice_row[0])["overlay"] if practice_row else None
        retained_readout = (
            tensor_inventory(
                {k: np.asarray(v, dtype=np.float32) for k, v in overlay.items()},
                {"replaces": "base.readout"},
            )
            if overlay
            else None
        )
        return dict(
            retainedWorkshopOverlay=retained_readout,
            suitParameters=sum(m["parameters"] for m in models.values()),
            components={**models, **resident_models},
            nonParameterState=other,
            earSource="saved" if row else "origin",
            earProbes=probes(ear),
        )
    finally:
        suit.memory.db.close()


def compare_models(before, after):
    changes = {}
    for component, old in before["components"].items():
        new = after["components"][component]
        a, b = old["tensors"], new["tensors"]
        common = sorted(a.keys() & b.keys())
        changes[component] = dict(
            before=old["parameters"],
            after=new["parameters"],
            delta=new["parameters"] - old["parameters"],
            architectureChanged=old["architecture"] != new["architecture"]
            or any(a[k]["shape"] != b[k]["shape"] for k in common)
            or a.keys() != b.keys(),
            addedTensors=sorted(b.keys() - a.keys()),
            removedTensors=sorted(a.keys() - b.keys()),
            resizedTensors=[k for k in common if a[k]["shape"] != b[k]["shape"]],
            changedWeightTensors=[k for k in common if a[k] != b[k]],
        )

    def workshop(snapshot):
        if snapshot.get("retainedWorkshopOverlay"):
            return snapshot["retainedWorkshopOverlay"]["tensors"]
        bank = snapshot["components"]["rebuiltV144"]["tensors"]
        return {k: bank["base.readout." + k] for k in ("bias", "weight")}

    wa, wb = workshop(before), workshop(after)
    return dict(
        effectiveWorkshopReadoutChanged=wa != wb,
        effectiveWorkshopReadoutParameters=sum(t["count"] for t in wb.values()),
        suitParametersBefore=before["suitParameters"],
        suitParametersAfter=after["suitParameters"],
        components=changes,
        beforeProbes=before["earProbes"],
        afterProbes=after["earProbes"],
        beforeNonParameterState=before["nonParameterState"],
        afterNonParameterState=after["nonParameterState"],
    )
