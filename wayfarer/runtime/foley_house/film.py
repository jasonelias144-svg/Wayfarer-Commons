"""An original cut-paper interior, animated in three locked-off shots."""

from functools import lru_cache
import math
import random
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H, S = 960, 540, 1.5
FPS = 24
INK = "#282c29"


def poly(d, pts, fill):
    d.polygon([(round(x * S), round(y * S)) for x, y in pts], fill=fill)


def line(d, pts, fill, w=1):
    d.line(
        [(round(x * S), round(y * S)) for x, y in pts],
        fill=fill,
        width=max(1, round(w * S)),
        joint="curve",
    )


def box(d, xy, fill):
    d.rectangle([round(v * S) for v in xy], fill=fill)


def oval(d, xy, fill):
    d.ellipse([round(v * S) for v in xy], fill=fill)


def smooth(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


@lru_cache
def set_wall():
    rng = random.Random(156)
    Y, X = np.mgrid[: int(H * S), : int(W * S)]
    lit = np.exp(-(((X / S - 125) / 680) ** 2) - ((Y / S - 140) / 570) ** 2)
    grain = np.random.default_rng(140).normal(0, 1.5, lit.shape)
    rgb = np.clip(
        np.array([64, 77, 68])[None, None, :]
        + lit[:, :, None] * [63, 63, 44]
        + grain[:, :, None],
        0,
        255,
    )
    im = Image.fromarray(rgb.astype("uint8"))
    d = ImageDraw.Draw(im)
    # Distemper, dado rail and tongue-and-groove panelling.
    for _ in range(1300):
        x = rng.randrange(W)
        y = rng.randrange(298)
        if rng.random() < 0.3:
            line(d, [(x, y), (x + rng.uniform(1, 4), y + 0.2)], "#84907b")
    box(d, (0, 309, 960, 397), "#546559")
    for x in range(-20, 970, 32):
        line(d, [(x, 309), (x, 394)], "#435348", 1)
        line(d, [(x + 2, 312), (x + 2, 392)], "#647162")
    box(d, (0, 302, 960, 308), "#92947a")
    box(d, (0, 309, 960, 313), "#475449")
    box(d, (0, 387, 960, 401), "#464e43")
    box(d, (0, 389, 960, 391), "#7b7860")
    poly(d, [(0, 401), (960, 401), (960, 540), (0, 540)], "#a28d69")
    for end in range(-990, 1700, 117):
        x = 382 + (end - 382) * 0.22
        line(d, [(x, 401), (end, 540)], "#675f4c", 1.3)
    for jj in range(140):
        y = rng.uniform(404, 541)
        x = rng.uniform(0, 960)
        w = rng.uniform(3, 29)
        line(
            d,
            [(x, y), (x + w, y + 0.4)],
            rng.choice(["#a69473", "#998765", "#a99878"]),
            0.7,
        )
    for y in [416, 441, 478, 523]:
        line(d, [(0, y), (960, y)], "#82745c", 0.8)
    # Recess and casing. The warm rectangle behind the leaf belongs to the adjoining hall.
    box(d, (68, 36, 383, 409), "#3b443b")
    box(d, (72, 31, 374, 400), "#c5b795")
    box(d, (77, 36, 369, 398), "#b4a789")
    box(d, (84, 43, 362, 399), "#e0cfaa")
    box(d, (92, 51, 354, 396), "#635a46")
    box(d, (97, 56, 351, 392), "#b59970")
    box(d, (98, 56, 351, 268), "#cbb38c")
    poly(d, [(98, 56), (170, 56), (170, 268), (98, 298)], "#9e8d72")
    box(d, (170, 68, 351, 71), "#dfc59b")
    box(d, (170, 255, 351, 261), "#8a785a")
    box(d, (98, 263, 351, 268), "#806b51")
    poly(d, [(98, 302), (170, 269), (351, 269), (351, 391), (98, 391)], "#c29e70")
    for i in range(4):
        line(d, [(169 + i * 47, 268), (82 + i * 96, 391)], "#997e5d", 1)
    # A small enamel hall light, a print in a wooden frame and a hook rail.
    line(d, [(429, 75), (429, 107), (440, 107)], "#414c43", 3)
    poly(d, [(420, 103), (440, 103), (453, 123), (408, 123)], "#d4c7a1")
    line(d, [(408, 124), (453, 124)], "#5a6252", 2)
    box(d, (535, 75, 643, 186), "#576150")
    box(d, (531, 71, 639, 181), "#654e3a")
    box(d, (535, 75, 635, 177), "#beaa83")
    box(d, (542, 82, 628, 170), "#dbcaac")
    box(d, (550, 90, 620, 159), "#969d88")
    poly(
        d,
        [
            (550, 139),
            (569, 122),
            (582, 133),
            (601, 113),
            (620, 132),
            (620, 159),
            (550, 159),
        ],
        "#6e7e70",
    )
    poly(
        d,
        [(550, 147), (577, 137), (598, 142), (620, 133), (620, 159), (550, 159)],
        "#4d6259",
    )
    box(d, (717, 136, 866, 146), "#766048")
    line(d, [(718, 136), (863, 136)], "#ad9270", 2)
    for x in (737, 778, 819, 850):
        line(d, [(x, 140), (x + 2, 153), (x + 7, 150), (x + 7, 144)], "#373f37", 2.6)
        oval(d, (x + 5, 142, x + 9, 146), "#b29a70")
    # Long shadows and warm bars from an unseen window.
    light = Image.new("RGBA", im.size)
    ld = ImageDraw.Draw(light)
    for x in (-290, -199, -108, 520, 611):
        poly(
            ld,
            [(x, 0), (x + 46, 0), (x + 448, 397), (x + 386, 397)],
            (244, 210, 149, 20),
        )
    litim = Image.alpha_composite(
        im.convert("RGBA"), light.filter(ImageFilter.GaussianBlur(2 * S))
    ).convert("RGB")
    return litim


def door(d, t):
    p = smooth((t - 1.8) / 1.65)
    theta = math.radians(3 + 66 * p)

    def loc(u, v):
        return (
            99 + u * 249 * math.cos(theta),
            55 + v * 338 + (1 - 2 * v) * u * 25 * math.sin(theta),
        )

    def rect(a, b, c, e, col):
        poly(d, [loc(a, b), loc(c, b), loc(c, e), loc(a, e)], col)

    rect(0, 0, 1, 1, "#465b53")
    rect(0.016, 0.012, 0.98, 0.99, "#52695e")
    for y0, y1 in ((0.07, 0.48), (0.57, 0.92)):
        for x0, x1 in ((0.085, 0.466), (0.532, 0.915)):
            rect(x0, y0, x1, y1, "#344c45")
            rect(x0 + 0.009, y0 + 0.009, x1 - 0.009, y1 - 0.012, "#9b9e7e")
            rect(x0 + 0.019, y0 + 0.018, x1 - 0.020, y1 - 0.022, "#4a6156")
            rect(x0 + 0.033, y0 + 0.03, x1 - 0.031, y1 - 0.035, "#576e60")
    for i in range(18):
        u = 0.068 + i * 0.049
        line(d, [loc(u, 0.50), loc(u + 0.009, 0.553)], "#586e60", 0.65)
    x, y = loc(0.89, 0.515)
    w = max(1, 4.7 * math.cos(theta))
    oval(d, (x - w, y - 7, x + w, y + 7), "#3a4540")
    line(d, [(x, y), (x - 10 * math.cos(theta), y - 0.9)], "#c7aa70", 3)
    oval(d, (x - 2, y - 2, x + 2.5, y + 2), "#dac38d")
    line(d, [loc(0.992, 0.005), loc(0.992, 0.99)], "#354a42", 2)


def chair(d, t):
    m = smooth((t - 8.8) / 0.42)
    w = smooth((t - 9.25) / 1.1)
    dx = 8 * m - 2 * w
    dy = 3 * m

    def shape(pts, col):
        poly(d, [(x + dx, y + dy) for x, y in pts], col)

    shape([(839, 395), (856, 397), (838, 507), (829, 508)], "#493d32")
    shape([(902, 400), (914, 395), (936, 492), (929, 494)], "#5c4435")
    shape([(926, 241), (939, 238), (931, 422), (916, 420)], "#604b39")
    shape([(852, 248), (862, 244), (875, 413), (861, 415)], "#624938")
    shape([(848, 238), (941, 229), (944, 247), (850, 257)], "#795c42")
    shape([(853, 243), (938, 235), (938, 239), (854, 248)], "#b2976f")
    for x in (871, 883, 895, 907, 919):
        shape([(x, 252), (x + 4, 251), (x + 5, 351), (x + 1, 354)], "#77614a")
    shape([(850, 350), (934, 342), (931, 353), (852, 362)], "#634b3a")
    shape([(811, 385), (902, 369), (939, 391), (855, 416), (813, 406)], "#594838")
    shape(
        [
            (814, 384 + dy),
            (901, 370 + dy),
            (932, 389 + dy),
            (854, 406 + dy),
            (815, 399 + dy),
        ],
        "#aa7853",
    )
    shape(
        [(817, 395), (855, 402), (929, 387), (929, 391), (855, 409), (817, 401)],
        "#7c573e",
    )


def table(d):
    poly(d, [(448, 386), (461, 386), (456, 505), (447, 510)], "#634b39")
    poly(d, [(740, 382), (750, 378), (778, 486), (771, 487)], "#5b4939")
    poly(d, [(391, 407), (406, 409), (403, 539), (386, 539)], "#5f4431")
    poly(d, [(788, 409), (803, 402), (820, 534), (806, 539)], "#604732")
    poly(d, [(369, 384), (748, 349), (817, 384), (400, 426)], "#c29968")
    poly(
        d,
        [(369, 384), (400, 412), (817, 373), (817, 385), (399, 428), (369, 397)],
        "#876441",
    )
    poly(d, [(369, 384), (748, 348), (817, 373), (400, 414)], "#c7a678")
    for i in range(6):
        line(
            d, [(392 + i * 2, 386 + i * 3), (747 + i * 6, 354 + i * 3)], "#ad8c65", 0.62
        )
    # Folded flax towel near the front of the table.
    poly(d, [(596, 381), (679, 373), (733, 396), (646, 407)], "#857b62")
    poly(d, [(593, 378), (680, 370), (731, 391), (643, 401)], "#d1c6a4")
    for i in (1, 2, 8):
        line(d, [(598 + i, 380), (647 + i, 399)], "#879386", 0.85)


def cup(d, t):
    p = smooth((t - 5.4) / 1.52)
    rock = math.sin(13 * p) * math.sin(math.pi * p)
    x = 512 + 100 * p
    y = 370 - 8 * p
    oval(d, (x - 24, y + 2, x + 21, y + 7), "#96876a")
    # The mug lies on its side. A small cobalt handle rotates with the roll.
    ang = 0.57 + 5.9 * p
    hx = x + 12
    hy = y - 12 + math.cos(ang) * 14
    oval(d, (hx - 2, hy - 5, hx + 15, hy + 6), "#4f7474")
    oval(d, (hx + 2, hy - 2, hx + 10, hy + 3), "#b59a74")
    poly(
        d,
        [
            (x - 18, y - 22 + rock),
            (x + 17, y - 24 + rock),
            (x + 18, y - 3),
            (x - 18, y + 2),
        ],
        "#c4d1bd",
    )
    oval(d, (x - 24, y - 22 + rock, x - 9, y + 2), "#5d7d78")
    oval(d, (x - 22, y - 20 + rock, x - 11, y), "#879b88")
    line(d, [(x - 17, y - 20 + rock), (x + 15, y - 22 + rock)], "#e4ddba", 2)
    line(d, [(x - 13, y - 4), (x + 17, y - 8)], "#6b8c81", 2)
    line(d, [(x - 11, y - 1), (x + 15, y - 5)], "#809787", 1)


def frame(t):
    im = set_wall().copy()
    d = ImageDraw.Draw(im)
    door(d, t)
    # The chair is visible through the doorway shot and at the edge of the cup insert.
    chair(d, t)
    table(d)
    cup(d, t)
    if t < 4.45:
        crop = (0, 0, 960, 540)
    elif t < 8.15:
        crop = (405, 240, 725, 420)
    else:
        crop = (652, 248, 960, 421.25)
    rect = tuple(round(v * S) for v in crop)
    return im.crop(rect).resize((W, H), Image.Resampling.LANCZOS)


def render(target):
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(target),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for i in range(12 * FPS):
            proc.stdin.write(frame(i / FPS).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("could not encode the film")
