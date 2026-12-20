"""Original stereo prop sounds. Each cue is struck against the same quiet room tone."""

import hashlib
import wave
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt
from world_visits.foley import CUES, SILENCE

RATE = 44100
DURATION = 12


def timebase(seconds):
    return np.arange(round(RATE * seconds)) / RATE


def soften(x, fade=0.025):
    n = min(round(fade * RATE), len(x) // 2)
    if n:
        x[-n:] *= np.linspace(1, 0, n)
        x[: min(n, 48)] *= np.linspace(0, 1, min(n, 48))
    return x


def noise(rng, t, low, high):
    shape = butter(2, [low, high], fs=RATE, btype="bandpass", output="sos")
    return sosfilt(shape, rng.normal(size=len(t)))


def strike(seconds, modes):
    t = timebase(seconds)
    return soften(
        sum(a * np.exp(-t / decay) * np.sin(2 * np.pi * f * t) for f, a, decay in modes)
    )


def lay(target, start, signal):
    i = int(start * RATE)
    n = min(len(signal), len(target) - i)
    if n > 0:
        target[i : i + n] += signal[:n]


def friction(rng, secs, pitch, slope):
    t = timebase(secs)
    gesture = np.sin(np.pi * t / secs) ** 1.5
    teeth = 0.35 + 0.65 * (0.5 + 0.5 * np.sin(2 * np.pi * (11 * t + 2.6 * t * t))) ** 3
    phase = 2 * np.pi * (pitch * t + slope * t * t / 2) + 0.7 * np.sin(
        2 * np.pi * 3 * t
    )
    return soften(
        gesture
        * teeth
        * (
            0.28 * np.sin(phase)
            + 0.14 * np.sin(2.04 * phase)
            + 0.19 * noise(rng, t, 480, 2400)
        )
    )


def prop(name):
    rng = np.random.default_rng(
        int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "big")
    )
    out = np.zeros((RATE * 3, 2))

    def place(at, x, pan, gain=1):
        angle = (pan + 1) * np.pi / 4
        for ch, g in enumerate((np.cos(angle), np.sin(angle))):
            lay(out[:, ch], at, x * g * gain)
            lay(out[:, 1 - ch], at + 0.043, x * g * gain * 0.12)
            lay(out[:, ch], at + 0.089, x * g * gain * 0.07)

    if name == SILENCE:
        return out
    if name == "Two knocks on pine":
        t = timebase(0.30)
        tap = strike(
            0.30, [(168, 0.55, 0.047), (330, 0.32, 0.028), (612, 0.14, 0.018)]
        ) + 0.42 * noise(rng, t, 700, 2400) * np.exp(-t / 0.008)
        place(0, tap, -0.42)
        place(0.31, tap, -0.42, 0.78)
    elif name == "A keyring turns":
        for i, at in enumerate((0.01, 0.096, 0.145, 0.31, 0.43, 0.49, 0.63)):
            f = rng.uniform(1450, 2450)
            place(
                at,
                strike(
                    0.46,
                    [(f, 0.15, 0.081), (2.3 * f, 0.116, 0.11), (3.15 * f, 0.07, 0.04)],
                ),
                -0.5 + 0.035 * i,
            )
        place(0.76, strike(0.16, [(340, 0.39, 0.023), (710, 0.19, 0.012)]), -0.31)
    elif name == "A dry hinge":
        place(0, friction(rng, 1.65, 665, -250), -0.42)
    elif name == "Porcelain on a saucer":
        for i, at in enumerate(
            (0, 0.24, 0.43, 0.60, 0.74, 0.86, 0.96, 1.05, 1.12, 1.18)
        ):
            place(
                at,
                strike(
                    0.46, [(1085, 0.27, 0.10), (2590, 0.16, 0.19), (3911, 0.106, 0.08)]
                ),
                -0.08 + i * 0.044,
                0.95 - 0.055 * i,
            )
    elif name == "A spinning nickel":
        t = timebase(1.81)
        env = np.sin(np.pi * np.minimum(t / 0.055, 1) / 2) * np.sqrt(
            np.maximum(0, 1 - t / 1.81)
        )
        wobble = (0.50 + 0.50 * np.cos(2 * np.pi * (3.4 * t + 8 * t * t))) ** 7
        metal = (
            0.17 * np.sin(2 * np.pi * 2450 * t)
            + 0.10 * np.sin(2 * np.pi * 3891 * t)
            + 0.18 * noise(rng, t, 1800, 6500)
        )
        place(0, soften(env * wobble * metal), 0.15)
        place(1.79, strike(0.17, [(1950, 0.29, 0.036), (4855, 0.10, 0.02)]), 0.22)
    elif name == "Cup caught in linen":
        t = timebase(0.58)
        env = np.exp(-t / 0.15) * (1 + 0.25 * np.sin(2 * np.pi * 29 * t))
        place(0, strike(0.23, [(136, 0.42, 0.065), (310, 0.12, 0.052)]), 0.08)
        place(0.018, soften(noise(rng, t, 200, 2200) * env * 0.43), 0.17)
    elif name == "Corduroy on cane":
        t = timebase(1.13)
        env = np.sin(np.pi * t / 1.13) ** 1.4
        place(
            0,
            soften(
                0.38
                * noise(rng, t, 180, 1800)
                * env
                * (0.5 + 0.5 * np.cos(2 * np.pi * (33 * t - 8 * t * t)))
            ),
            0.5,
        )
        place(0.48, friction(rng, 0.45, 133, -40), 0.54, 0.54)
    elif name == "One floorboard creaks":
        place(0, friction(rng, 1.36, 187, -68), 0.58)
        place(0.87, strike(0.52, [(89, 0.32, 0.15), (192, 0.17, 0.07)]), 0.48)
    elif name == "A second chair answers":
        place(0, friction(rng, 0.46, 292, -145), 0.55)
        place(0.74, friction(rng, 0.65, 167, -75), -0.62, 0.72)
    else:
        raise ValueError(f"unknown prop {name}")
    return out


def soundtrack(choices):
    if len(choices) != len(CUES):
        raise ValueError("a sealed cut needs three choices")
    t = timebase(DURATION)
    rng = np.random.default_rng(431)
    bed = 0.009 * noise(rng, t, 90, 850) + 0.002 * np.sin(2 * np.pi * 96 * t)
    result = np.column_stack((bed, np.roll(bed, 140) * 0.86))
    for choice, (_, at, menu) in zip(choices, CUES):
        if choice != SILENCE and choice not in menu:
            raise ValueError("prop at wrong cue")
        fx = prop(choice)
        start = round(at * RATE)
        result[start : start + len(fx)] += 0.83 * fx
    return result


def write_wav(path, choices):
    data = soundtrack(choices)
    if abs(data).max() >= 1:
        raise ValueError("clipping")
    with wave.open(str(Path(path)), "wb") as out:
        out.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        out.writeframes(np.round(data * 32767).astype("<i2").tobytes())
