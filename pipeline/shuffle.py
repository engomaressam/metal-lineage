#!/usr/bin/env python3
"""The Extinction of the Blues Shuffle: when did metal stop swinging, and when did its riffs leave the blues scale?

  teach    a small model that hears whether the beat of ten seconds of music divides in three (a shuffle, a swing, a slow blues) or in
           two and four (straight): taught on made-up drum parts and on half of the songs of test_songs.csv, whose rhythm is well known
           and was written down before anything was measured, and asked about the other half: rhythm_model.json, rhythm_test.json
  songs    what it hears in every song of the collection, and the riff's roots, as one table: songs.parquet
  riffs    how often the roots are right, on made-up riffs whose notes are known: riffs_test.json
  test     the history: years, styles, the same bands over time, the notes of the riffs, the bands: shuffle_test.json and the tables
  export   shuffle.json for the page and shuffle/<band>.json (a band's songs)

The first two read what shuffle_measure.py wrote (the delays after which a song repeats itself; the riff's roots); the last two run on the
laptop from the table of `songs`, the pack of `essential.py pack` and reference-data.

How the model hears: a rhythm repeats itself after certain delays. When the beat lasts T, a straight song repeats after T/2, a shuffle
after T/3 and two thirds of T. The model lays the delays of a piece over 87 possible beats from 45 to 240 a minute, reads 24 points (the
twelfths of two beats) at each, and gives every beat two scores, one for "in three" and one for "in two". The share of "in three" over
all beats together is what it says. It has 54 numbers to learn, no more. It is taught to say "in three" only when thirds can be heard: slow and sparse music with nothing
between its beats is not in three for it.
"""
import argparse
import glob
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, os.environ.get("MODEL_THREADS", "2"))
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HOP_S = 0.005
BPM = np.geomspace(45, 240, 87)
TWELFTHS = np.arange(1, 25) / 12
AT = np.round((60 / BPM)[:, None] * TWELFTHS[None] / HOP_S).astype(int)
HERE_TOO = (AT < 499)[None]                      # a slow beat's later twelfths lie beyond the 2.5 seconds that were measured: they say nothing
LT = np.log2(BPM / 120)
Q = np.stack([LT, LT ** 2])
# the made-up parts: what the beat is divided in, whether thirds are heard in it (a part with nothing between its beats has none, and "none" has no
# beat at all, only strokes at random), and between
# which tempos it is played
KINDS = dict(straight8=(0, 35, 200), straight16=(0, 35, 170), gallop=(0, 60, 200), blast=(0, 150, 260), plain=(0, 45, 200), none=(0, 45, 200), shuffle=(1, 50, 200), triplet=(1, 38, 190))
MADE, MADE_WEIGHT, RIDGE, ROUNDS, SEED = 2400, 2.0, 0.001, 200, 0
LINE = 0.55               # a song goes "in three" from here on
PULSE = 0.08              # under this a song has no clear beat (the lowest of the known songs has 0.08), and nothing is said about it
# the notes of a riff by their distance from its home note, in frets on one string
BLUES, DARK, MINOR, MAJOR = (3, 5, 7, 10), (1, 6, 11), (2, 8), (4, 9)      # the blues scale's own four; the three that neighbour the home note or halve the octave
AWAY = 0.1                # a riff that spends less of its time away from home says nothing about its other notes
TRUNK = ("proto", "rock", "heavy")
STYLES = ("rock", "proto", "heavy", "power", "thrash", "death", "black", "doom", "prog")
PERIODS = ((1960, 1969), (1970, 1974), (1975, 1979), (1980, 1984), (1985, 1989), (1990, 1994), (1995, 1999), (2000, 2004), (2005, 2009), (2010, 2014), (2015, 2019), (2020, 2026))
BAND_BEAT, BAND_RIFF = 10, 6                     # a band is placed from this many songs with a beat and with a riff on
KNOWN_LISTENERS = 500     # the lists name bands with an album that this many people have played


# ---- made-up drum parts
def made_up(kind, bpm, rng, secs=10.0):
    """The strokes of a drum part and of a riff that follows it, in four registers, with a player's inaccuracy and other sounds around
    them, as `shuffle_measure.hits` would show them; then the likeness after every delay."""
    import shuffle_measure as sm
    T, n = 60 / bpm, int(secs / HOP_S)
    E = np.zeros((n, 4))
    bar = 4 if rng.random() < 0.88 else 3
    swing = rng.uniform(0.62, 0.70)
    grid = {"straight8": [0, .5], "straight16": [0, .25, .5, .75], "gallop": [0, .5, .75], "blast": [0, .5], "shuffle": [0, swing], "triplet": [0, 1 / 3, 2 / 3], "plain": [0], "none": []}[kind]
    cymbal = rng.choice(["all", "beat"], p=[0.7, 0.3])
    bass, half_time, busy = rng.uniform(0.2, 0.8), rng.random() < 0.2, rng.random() < 0.3

    loose, noise = rng.uniform(0.004, 0.014), 0.03 * 40 ** rng.random()       # a tight or a loose player; a clear or a muddy recording

    def hit(t, r, a):
        i = (t + rng.normal(0, loose)) / HOP_S
        for j in range(int(i) - 2, int(i) + 4):
            if 0 <= j < n:
                E[j, r] += a * np.exp(-0.5 * ((j - i) / 1.2) ** 2)
    if kind == "none":
        for _ in range(int(secs / T * rng.uniform(1, 4))):
            hit(rng.uniform(0, secs), int(rng.integers(0, 4)), rng.uniform(0.4, 1.2))
    for b in range(int(secs / T) + 1 if kind != "none" else 0):
        t0, p = b * T, b % bar
        for g in grid:
            if cymbal == "all" or g == 0:
                hit(t0 + g * T, 3, 1.0 if g == 0 else rng.uniform(0.4, 0.9))
        if kind == "blast":
            for g in (0, 0.5):
                hit(t0 + g * T, 0, 1)
                hit(t0 + (g if rng.random() < 0.5 else g + 0.25) * T, 1, 1)
            continue
        snare = p == 2 if half_time else p % 2 == 1
        hit(t0, 1 if snare else 0, 1.2 if snare else 1.0)
        hit(t0, 2, 0.8)
        fill = rng.random() < 0.06
        for g in grid[1:]:
            if rng.random() < bass * (1.5 if busy else 1):
                hit(t0 + g * T, 0, 0.8)
            if rng.random() < 0.6:
                hit(t0 + g * T, 2, 0.7)
            if fill:
                hit(t0 + g * T, 1, 0.8)
    E += noise * np.abs(rng.normal(size=E.shape))
    return sm.repeats(E.astype(np.float32))


# ---- the model
def lay(A):
    """Every piece over every beat: (pieces, 87 beats, 24 twelfths), what stands out of the piece's usual likeness."""
    v = np.full((len(A),) + AT.shape, -1.0, np.float32)
    for d in (-1, 0, 1):
        v = np.maximum(v, A[:, np.clip(AT + d, 0, A.shape[1] - 1)])
    return (v - np.median(A[:, 20:], axis=1)[:, None, None]) * HERE_TOO


def scores(X, m):
    W, b, c = m
    F = 4 * np.einsum("ntk,ck->nct", X, W, optimize=True) + b[None, :, None] + (c @ Q)[None]
    E = np.exp(F - F.max((1, 2), keepdims=True))
    return E / E.sum((1, 2), keepdims=True)


def fit(X, y, w, ridge=RIDGE, rounds=ROUNDS, lr=0.05):
    """y 1 = in three; the beat itself is never told: the model finds the one that explains the piece."""
    K = X.shape[2]
    W = np.zeros((2, K))
    W[0, [3, 7, 11, 23]] = 1                      # where it starts: thirds and whole beats
    W[1, [5, 11, 17, 23]] = 1                     # halves and whole beats
    P = [W, np.zeros(2), np.zeros((2, 2))]
    M, V = [np.zeros_like(p) for p in P], [np.zeros_like(p) for p in P]
    w = (w / w.sum()).astype(np.float32)
    t = np.stack([y, 1 - y], 1)
    for s in range(1, rounds + 1):
        R = scores(X, P)
        G = (R - (t / np.maximum(R.sum(2), 1e-9))[:, :, None] * R) * w[:, None, None]
        g = [4 * np.einsum("nct,ntk->ck", G, X, optimize=True) + ridge * P[0], G.sum((0, 2)), np.einsum("nct,qt->cq", G, Q) + ridge * P[2]]
        for i in range(3):
            M[i] = 0.9 * M[i] + 0.1 * g[i]
            V[i] = 0.999 * V[i] + 0.001 * g[i] ** 2
            P[i] = P[i] - lr * (M[i] / (1 - 0.9 ** s)) / (np.sqrt(V[i] / (1 - 0.999 ** s)) + 1e-8)
    return P


def hear(A, m, size=4000):
    """For every piece: the share of "in three", the beat a minute that explains it best, and how clearly the piece repeats after its
    clearest beat and after two of them (its pulse: near 0 for music without a beat)."""
    p, b, c = [], [], []
    for a in range(0, len(A), size):
        X = lay(A[a:a + size])
        R = scores(X, m)
        p.append(R[:, 0].sum(1))
        b.append(BPM[R.max(1).argmax(1)])
        c.append(((X[:, :, 11] + X[:, :, 23]) / 2)[:, BPM >= 60].max(1))
    return np.concatenate(p), np.concatenate(b), np.concatenate(c)


def read_parts(folder, kind):
    """The parts of shuffle_measure.py: ids of the songs, and for every piece its delays and the number of its song."""
    ids, own, A = [], [], []
    for f in sorted(glob.glob(str(Path(folder) / f"{kind}_*.npz"))):
        if ".tmp" in f:
            continue
        q = np.load(f)
        own.append(np.repeat(np.arange(len(q["tid"])) + len(ids), q["n"]))
        ids += [str(t) for t in q["tid"]]
        A.append(q["A"])
    return ids, np.concatenate(own), np.concatenate(A)


def auc(s, y):
    r = pd.Series(np.asarray(s, float)).rank().values
    y = np.asarray(y, bool)
    return float((r[y].sum() - y.sum() * (y.sum() + 1) / 2) / (y.sum() * (~y).sum()))


def balance(y):
    """Weights that give each side half of the say."""
    return y * 0.5 / max(y.sum(), 1) + (1 - y) * 0.5 / max((1 - y).sum(), 1)


def parts(n, rng):
    """n made-up parts, their kind, how much of each is in three, and the beat."""
    names = list(KINDS)
    k = np.arange(n) % len(names)
    lo, hi = np.array([KINDS[names[i]][1] for i in k]), np.array([KINDS[names[i]][2] for i in k])
    b = lo * (hi / lo) ** rng.random(n)
    return np.array([made_up(names[i], x, rng) for i, x in zip(k, b)]), k, np.array([KINDS[names[i]][0] for i in k], float), b


def cmd_teach(a):
    rng = np.random.default_rng(SEED)
    S, kinds, ys, beat = parts(2 * MADE, rng)
    o = pd.read_csv(a.songs).set_index("tid")
    ids, own, A = read_parts(a.test, "mix")
    A = A.astype(np.float32) / 127
    kind, part, which = o.rhythm[ids].values, o.part[ids].values, o["list"][ids].values
    y = (kind != "straight").astype(float)[own]
    tr = np.arange(len(S)) < MADE
    X, XS = lay(A), lay(S)

    def taught(rows):
        return fit(np.concatenate([X[rows], XS[tr]]), np.concatenate([y[rows], ys[tr]]), np.concatenate([balance(y[rows]), MADE_WEIGHT * balance(ys[tr])]))
    if a.cross:                                   # inside the half it is chosen with: every song judged by a model that has not heard it
        fold = np.random.default_rng(3).integers(0, 6, len(ids))
        p = np.full(len(own), np.nan)
        for k in range(6):
            m = taught((part[own] == "choose") & (fold[own] != k))
            p[fold[own] == k] = scores(X[fold[own] == k], m)[:, 0].sum(1)
        names = ["choose"]
    else:
        m = taught((part == "choose")[own])
        p = scores(X, m)[:, 0].sum(1)
        names = ["choose", "test"]
    song = np.array([p[own == i].mean() for i in range(len(ids))])
    ps = scores(XS, m)[:, 0].sum(1)
    made = {}
    for i, k in enumerate(KINDS):
        q = ~tr & (kinds == i)
        made[k] = [[int(lo), int(min(hi, 999)), int((q & (beat >= lo) & (beat < hi)).sum()), round(float((ps[q & (beat >= lo) & (beat < hi)] > LINE).mean()), 2)] for lo, hi in ((0, 50), (50, 75), (75, 110), (110, 999)) if (q & (beat >= lo) & (beat < hi)).any()]
    out = dict(songs=len(ids), made_up=dict(taught=MADE, asked=MADE, auc=round(auc(ps[~tr], ys[~tr] == 1), 3), in_three=made))
    for name in names:
        out[name] = {}
        for w in ("first", "slow"):
            q = (part == name) & (which == w)
            r = dict()
            for k in ("straight", "swung", "slow12"):
                z = song[q & (kind == k)]
                if len(z):
                    r[k] = dict(n=int(len(z)), right=int(((z > LINE) == (k != "straight")).sum()), mean=round(float(z.mean()), 3))
            r["auc_three"] = round(auc(song[q], kind[q] != "straight"), 3)
            out[name][w] = r
    if not a.cross:                               # every song that was asked about, with the answer
        q = np.flatnonzero(part == "test")
        out["asked"] = [[o.band[ids[i]], o.title[ids[i]], which[i], kind[i], round(float(song[i]), 2)] for i in q[np.argsort(-song[q])]]
    if a.final:                                   # is the ear kinder to old recordings? every known song, judged by a model that has not heard it
        fold, r = np.random.default_rng(5).integers(0, 6, len(ids)), np.full(len(own), np.nan)
        for k in range(6):
            r[fold[own] == k] = scores(X[fold[own] == k], taught(fold[own] != k))[:, 0].sum(1)
        over, old, two = np.array([r[own == i].mean() for i in range(len(ids))]) > LINE, o.year[ids].values <= 1974, kind == "straight"
        out["old_and_new"] = {n: dict(straight=int((two & q).sum()), straight_in_three=int((two & q & over).sum()), three=int((~two & q).sum()), three_in_three=int((~two & q & over).sum())) for n, q in (("until_1974", old), ("later", ~old))}
    if a.show:
        d = pd.DataFrame(dict(part=part, list=which, kind=kind, p=song.round(2), band=o.band[ids].values, title=o.title[ids].str[:36].values))
        d = d[d.part.isin(a.show.split(","))]
        print(d[(d.kind != "straight")].sort_values("p").to_string())
        print(d[(d.kind == "straight")].sort_values("p").tail(24).to_string())
    print(json.dumps({k: v for k, v in out.items() if k != "asked"}))
    if a.final:                                   # the model that hears the collection is taught on all the songs; what is reported is the test above
        W = Path(a.out)
        W.mkdir(parents=True, exist_ok=True)
        json.dump([np.round(x, 5).tolist() for x in taught(np.ones(len(A), bool))], open(W / "rhythm_model.json", "w"))
        json.dump(out, open(W / "rhythm_test.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def cmd_songs(a):
    """One row a song: how much of it goes in three, its beat, and the riff's roots where the song has separated instruments."""
    m = [np.array(x) for x in json.load(open(a.model))]
    out = []
    for f in sorted(glob.glob(str(Path(a.mix) / "mix_*.npz"))):
        if ".tmp" in f:
            continue
        q = np.load(f)
        own, k = np.repeat(np.arange(len(q["tid"])), q["n"]), len(q["tid"])
        p, b, c = hear(q["A"].astype(np.float32) / 127, m)
        n = np.bincount(own, minlength=k)
        lb = np.log2(b)
        out.append(pd.DataFrame(dict(tid=q["tid"].astype(str), three=np.bincount(own, p, k) / n, three_pieces=np.bincount(own, p > LINE, k) / n, pieces=n, pulse=np.bincount(own, c, k) / n,
                                     bpm=[2 ** np.median(lb[own == i]) for i in range(k)])))
    t = pd.concat(out, ignore_index=True).drop_duplicates("tid")
    R = []
    for d in a.roots.split(","):
        for f in sorted(glob.glob(str(Path(d) / "roots_*.npz"))):
            if ".tmp" in f:
                continue
            q = np.load(f)
            x = pd.DataFrame(q["R"], columns=[f"deg{i:02d}" for i in range(12)] + [f"move{i:02d}" for i in range(12)] + ["tonic", "in_tune", "clear", "notes", "tuning"])
            x.insert(0, "tid", q["tid"].astype(str))
            R.append(x)
    t = t.merge(pd.concat(R, ignore_index=True).drop_duplicates("tid"), on="tid", how="outer") if R else t
    for c in t.columns[1:]:
        t[c] = t[c].astype(np.float32)
    t.to_parquet(a.out, index=False)
    print(len(t), "songs,", int(t.three.notna().sum()), "with a rhythm,", int(t["deg00"].notna().sum()) if "deg00" in t else 0, "with roots")


def world(args):
    """t: the songs of the studio albums with what was measured, the year of the album's first release, the band's style; A: the albums."""
    sys.path.insert(0, str(HERE))
    import essential as es
    from album_titles import SHOWN
    ref = Path(args.reference)
    t = pd.read_parquet(Path(args.pack) / "songs.parquet")
    info = pd.read_parquet(Path(args.pack) / "bands.parquet").set_index("band_id")
    t = t[~(t["namesake"].astype(bool) | t["is_cover"] | t["is_image"])].reset_index(drop=True)
    r = t.groupby("release_id").agg(band_id=("band_id", "first"), band=("band", "first"), site_id=("site_id", "first"), album=("album", "first"), album_norm=("album_norm", "first"),
                                    y=("year_fixed", "min"), n=("tid", "size")).reset_index()
    D = pd.read_csv(ref / "discographies.csv", dtype=str).fillna("")
    m = es.match(r, D)
    studio = lambda c: c is not None and c.primary_type == "Album" and not c.secondary_types and not re.search(r"\bdemo\b", c.title, re.I)
    r["rg"] = [c.release_group_id if studio(c) else "" for c in m]
    r["album_title"] = [SHOWN.get(c.title, c.title) if c is not None else "" for c in m]
    r["year"] = [int(c.y or y) if c is not None else 0 for c, y in zip(m, r["y"])]
    A = r[r["rg"] != ""].sort_values(["n", "release_id"], ascending=[False, True]).drop_duplicates("rg")
    A["style"], A["country"], A["since"] = A["band_id"].map(info["family"]), A["band_id"].map(info["country"]), A["band_id"].map(info["year"])
    heard = pd.read_csv(ref / "album_listeners.csv").set_index("release_group_id")["listeners"]
    A["listeners"] = heard.reindex(A["rg"]).fillna(0).astype(int).to_numpy()
    t = t.drop(columns=["year"]).merge(A[["release_id", "rg", "album_title", "year", "style", "country", "since", "listeners"]], on="release_id")
    return t.merge(pd.read_parquet(args.measured), on="tid", how="left"), A.reset_index(drop=True)


def cmd_riffs(a):
    """Made-up riffs with known notes: distorted power chords, palm mutes, a bass that sometimes stays silent, leaking drums, a solo on
    top. How much time does the root finder spend on a wrong root, how many moves are wrong, how often is the home note right?"""
    import shuffle_measure as sm
    rng, SR = np.random.default_rng(1), 32000

    def tone(f, n, k=12, dec=3.0):
        t = np.arange(n) / SR
        return sum(np.sin(2 * np.pi * f * h * t + rng.uniform(0, 6)) / h for h in range(1, k)) * np.exp(-t * dec)
    out = []
    pools = [[0, 0, 0, 3, 5], [0, 0, 1, 0, 6], [0, 3, 5, 6], [0, 0, 10, 8, 7], [0, 0, 2, 3], [0, 1, 3, 4], [0, 5, 7, 10]]
    for kind in range(a.n):
        base, tune, e = int(rng.choice([40, 38, 36, 35, 43, 45])), float(rng.uniform(-.4, .4)), 30 / rng.uniform(80, 220)
        seq, d = [], []
        while sum(d) < 30:
            seq.append(int(rng.choice(pools[kind % len(pools)])))
            d.append(e * rng.choice([1, 1, 2, 4]) if e > .12 else e * rng.choice([2, 2, 4]))
        mute, gain, lead, G, B = rng.choice([1, 6, 14]), rng.choice([1, 4, 15]), rng.choice([0, 0, .5]), [], []
        for p, x in zip(seq, d):
            n, f = int(x * SR), 440 * 2 ** ((base + p + tune - 69) / 12)
            G.append(np.tanh(gain * (tone(f, n, dec=mute) + 0.8 * tone(f * 1.4983, n, dec=mute) + 0.6 * tone(f * 2, n, dec=mute))))
            B.append(tone(f / 2 if base > 38 else f, n, k=6, dec=2) * (rng.random() < 0.93))
        g, b = np.concatenate(G), np.concatenate(B)
        if lead:
            i, L = 0, np.zeros(len(g))
            while i < len(g):
                n = min(int(rng.choice([.1, .15, .3]) * SR), len(g) - i)
                L[i:i + n] = np.tanh(3 * tone(440 * 2 ** ((base + rng.integers(24, 40) - 69) / 12), n, dec=1))
                i += n
            g = g + lead * L
        drums = 0.05 * rng.normal(size=len(g)) * np.exp(-0.08 * ((np.arange(len(g)) // (SR // 100)) % 25))
        r = sm.roots_of((b + drums).astype(np.float32), (g / np.abs(g).max() + drums).astype(np.float32), SR)
        pc = [(base + p) % 12 for p in seq]
        h = np.bincount(pc, d, 12)
        T = int(h.argmax())
        pc = np.array([x for i, x in enumerate(pc) if i == 0 or x != pc[i - 1]])
        mv = np.bincount((pc[1:] - pc[:-1]) % 12, minlength=12) / (len(pc) - 1)
        out.append((np.abs(np.roll(r[:12], int(r[24])) - h / h.sum()).sum() / 2, np.abs(r[12:24] - mv).sum() / 2, int(r[24]) == T))
    R = np.array(out, float)
    res = dict(riffs=len(R), wrong_time=round(float(100 * R[:, 0].mean()), 1), wrong_time_middle=round(float(100 * np.median(R[:, 0])), 1), wrong_moves=round(float(100 * R[:, 1].mean()), 1), home_right=round(float(100 * R[:, 2].mean()), 1))
    json.dump(res, open(Path(a.out) / "riffs_test.json", "w"))
    print(res)


# ---- the history
def ci(v, key, w=None, n=1000, seed=0, digits=1):
    """The mean of v, and where 95 of 100 such means lie when the bands (key) are drawn again. With w: minus the mean of w."""
    v = np.asarray(v, float)
    if not np.isfinite(v).any() or (w is not None and not np.isfinite(np.asarray(w, float)).any()):
        return [0.0, 0.0, 0.0]
    _, code = np.unique(np.asarray(key), return_inverse=True)
    nb = code.max() + 1
    idx = np.random.default_rng(seed).integers(0, nb, (n, nb))

    def part(x):
        ok = np.isfinite(x)
        sm, cn = np.bincount(code[ok], x[ok], nb), np.bincount(code[ok], minlength=nb).astype(float)
        return float(sm.sum() / max(cn.sum(), 1)), sm[idx].sum(1) / np.maximum(cn[idx].sum(1), 1)
    m, d = part(v)
    if w is not None:
        m2, d2 = part(np.asarray(w, float))
        m, d = m - m2, d - d2
    return [round(m, digits), round(float(np.percentile(d, 2.5)), digits), round(float(np.percentile(d, 97.5)), digits)]


def fall(d, col, lo, hi, n=400):
    """The year in which half of the fall was behind: high before, low after, a soft step between them, fitted to the songs of every
    year; the range from the bands drawn again."""
    d = d[d[col].notna() & d["year"].between(lo, hi)]
    ys = np.arange(lo, hi + 1)
    _, code = np.unique(d["band_id"], return_inverse=True)
    nb = code.max() + 1
    S, C = np.zeros((nb, len(ys))), np.zeros((nb, len(ys)))
    np.add.at(S, (code, d["year"].to_numpy() - lo), d[col].to_numpy(float))
    np.add.at(C, (code, d["year"].to_numpy() - lo), 1)
    mids, wide = np.arange(lo + 2, hi - 1.9, 0.25), np.array([0.2, 0.5, 1, 1.5, 2, 3, 4])
    G = np.array([[1 / (1 + np.exp(np.clip((ys - m) / w, -50, 50))) for w in wide] for m in mids]).reshape(-1, len(ys))      # 1 before, 0 after

    def best(s, c):
        y = s / np.maximum(c, 1)
        W = c.sum()
        gm, ym = G @ c / W, (y * c).sum() / W
        sgg, sgy = (G ** 2) @ c / W - gm ** 2, G @ (y * c) / W - gm * ym
        b = sgy / np.maximum(sgg, 1e-9)
        i = int(np.argmax(np.where(b > 0, sgy * b, -1)))
        return mids[i // len(wide)], ym - b[i] * gm[i] + b[i], ym - b[i] * gm[i]
    m = best(S.sum(0), C.sum(0))
    rng = np.random.default_rng(0)
    B = np.array([best(S[j].sum(0), C[j].sum(0)) for j in rng.integers(0, nb, (n, nb))])
    r = lambda x: [round(float(np.percentile(x, 2.5)), 1), round(float(np.percentile(x, 97.5)), 1)]
    return dict(year=round(float(m[0]), 1), range=r(B[:, 0]), before=round(float(m[1]), 1), after=round(float(m[2]), 1), songs=int(len(d)), bands=int(nb))


def songs_of(a):
    """The songs of the studio albums with everything the history needs, in hundreds where it is a share."""
    t, A = world(a)
    t = t[t["style"].isin(STYLES)].copy()
    beat = t["three"].notna() & (t["pulse"] >= PULSE)
    t["in3"] = np.where(beat, 100.0 * (t["three"] > LINE), np.nan)
    D = t[[f"deg{i:02d}" for i in range(12)]].to_numpy(float)
    away = 1 - D[:, 0]
    riff = np.isfinite(D[:, 0]) & (away >= AWAY)
    for name, deg in (("blues", BLUES), ("dark", DARK), ("minor", MINOR), ("major", MAJOR)):
        t[name] = np.where(riff, 100 * D[:, list(deg)].sum(1) / np.maximum(away, 1e-9), np.nan)
    t["home"] = np.where(riff, 100 * D[:, 0], np.nan)
    t["shuffle"] = np.where(beat & riff, 100.0 * ((t["three"] > LINE) & (t["blues"] >= 50)), np.nan)     # in three, and at least half of the notes away from home are the blues's
    t["trunk"] = t["style"].isin(TRUNK)
    t["per"] = [next((i for i, (lo, hi) in enumerate(PERIODS) if lo <= y <= hi), -1) for y in t["year"]]
    return t, A


def cmd_test(a):
    t, A = songs_of(a)
    out = Path(a.out)
    key = "band_id"
    has, riff = t["in3"].notna(), t["blues"].notna()
    res = dict(songs=int(len(t)), measured=int(t["three"].notna().sum()), beat=int(has.sum()), riff=int(riff.sum()), both=int((has & riff).sum()), bands=int(t[has][key].nunique()), albums=int(t[has]["rg"].nunique()), riff_bands=int(t[riff][key].nunique()))
    print(f"songs of studio albums {res['songs']:,}, measured {res['measured']:,}, with a clear beat {res['beat']:,} ({res['bands']:,} bands), with a riff {res['riff']:,}")
    res["ear"], res["riffs"] = json.load(open(Path(a.ear) / "rhythm_test.json", encoding="utf-8")), json.load(open(out / "riffs_test.json"))
    M = ("in3", "blues", "dark", "minor", "major", "home", "shuffle")

    def line(d, digits=1):
        return dict(n=int(d["in3"].notna().sum()), riffs=int(d["blues"].notna().sum()), bands=int(d[d["in3"].notna()][key].nunique()), **{m: ci(d[m], d[key], digits=digits) for m in M if d[m].notna().any()})
    show = lambda x: "  ".join(f"{m} {x[m][0]:5.1f} [{x[m][1]:.0f}, {x[m][2]:.0f}]" for m in M if m in x) + f"   ({x['n']:,} songs, {x['riffs']:,} riffs, {x['bands']} bands)"
    # ---- 1. all styles together and the trunk, period by period and year by year
    res["periods"], res["trunk_periods"] = [], []
    for name, d in (("periods", t), ("trunk_periods", t[t["trunk"]])):
        print(name)
        for i, (lo, hi) in enumerate(PERIODS):
            x = dict(lo=lo, hi=hi, **line(d[d["per"] == i]))
            res[name].append(x)
            print(f"   {lo}-{hi}", show(x))
    res["years"] = {}
    for name, d in (("all", t), ("trunk", t[t["trunk"]]), ("doom", t[t["style"] == "doom"])):
        rows = []
        for y in range(1967, 2026):
            q = d[d["year"].between(y - 1, y + 1)]
            q = q[q["in3"].notna()]
            if q[key].nunique() >= 12:
                rows.append([y, *ci(q["in3"], q[key]), int(len(q))])
        res["years"][name] = rows
    # ---- 2. the fall: when was half of it behind?
    res["fall"] = dict(trunk=fall(t[t["trunk"]], "in3", 1964, 1995), strict=fall(t[t["trunk"]], "shuffle", 1964, 1995))
    print("half of the fall:", res["fall"])
    # ---- 3. the same bands before and after, and the newcomers
    k = t[t["trunk"] & has]
    b4, af = k[k["year"] <= 1975], k[k["year"].between(1980, 1995)]
    n4, na = b4.groupby(key).size(), af.groupby(key).size()
    both = sorted(set(n4[n4 >= 4].index) & set(na[na >= 4].index))
    mb, ma = b4.groupby(key)["in3"].mean().reindex(both), af.groupby(key)["in3"].mean().reindex(both)
    names, site = t.drop_duplicates(key).set_index(key)["band"], t.drop_duplicates(key).set_index(key)["site_id"]
    res["same"] = dict(bands=len(both), before=ci(mb, both), after=ci(ma, both), change=ci(ma - mb, both), fell=int((ma < mb).sum()), rose=int((ma > mb).sum()),
                       list=[[names[b], round(float(mb[b]), 0), round(float(ma[b]), 0), int(n4[b]), int(na[b]), site[b]] for b in sorted(both, key=lambda b: ma[b] - mb[b])])
    new = af[af["since"] >= 1976]
    old = af[af["since"] <= 1975]
    res["newcomers"] = dict(old=ci(old["in3"], old[key]), new=ci(new["in3"], new[key]), old_bands=int(old[key].nunique()), new_bands=int(new[key].nunique()), old_songs=int(len(old)), new_songs=int(len(new)))
    print("the same bands", res["same"])
    print("1980-1995 by older and newer bands", res["newcomers"])
    # ---- 4. the styles, and each over time
    res["styles"], res["style_periods"] = {}, {}
    print("styles")
    wide = ((1964, 1975), (1976, 1984), (1985, 1994), (1995, 2004), (2005, 2014), (2015, 2026))
    res["wide"] = wide

    def by_time(d):
        return [dict(lo=lo, hi=hi, **line(q)) if (q := d[d["year"].between(lo, hi)])["in3"].notna().sum() >= 40 and q[key].nunique() >= 8 else None for lo, hi in wide]
    for s in STYLES:
        d = t[t["style"] == s]
        res["styles"][s] = line(d)
        res["styles"][s]["deg"] = [round(float(100 * x), 1) for x in d.loc[riff[d.index], [f"deg{i:02d}" for i in range(12)]].mean()]
        # the same with the tritone, the blue note itself, counted among the blues notes
        res["styles"][s]["tritone_blue"] = [round(float(100 * d.loc[riff[d.index], [f"deg{i:02d}" for i in q]].sum(axis=1).div(1 - d.loc[riff[d.index], "deg00"]).mean()), 1) for q in ((*BLUES, 6), (1, 11))]
        res["styles"][s]["bpm"] = round(float(d.loc[has[d.index], "bpm"].median()), 0)
        print(f"   {s:7s}", show(res["styles"][s]))
        res["style_periods"][s] = by_time(d)
        print("           ", " | ".join(f"{x['lo']}: {x['in3'][0]:.0f} [{x['in3'][1]:.0f}, {x['in3'][2]:.0f}] b{x['blues'][0]:.0f} d{x['dark'][0]:.0f}" if x and "blues" in x else "-" for x in res["style_periods"][s]))
    # two styles hold two kinds of bands each: doom with and without stoner rock in it, black metal and the folk and Viking bands beside it
    G = t["genre"].fillna("")
    res["groups"], res["group_periods"] = {}, {}
    for name, m in (("stoner", (t["style"] == "doom") & G.str.contains("Stoner")), ("other_doom", (t["style"] == "doom") & ~G.str.contains("Stoner")), ("folk", (t["style"] == "black") & G.str.contains("Folk|Viking")), ("black", (t["style"] == "black") & G.str.contains("Black"))):
        res["groups"][name], res["group_periods"][name] = line(t[m]), by_time(t[m])
        print(f"   {name:10s}", show(res["groups"][name]))
    # ---- 5. the return: is a later time above the straightest years?
    res["back"] = {}
    for name, d in (("all", t), ("trunk", t[t["trunk"]]), ("doom", t[t["style"] == "doom"]), ("black", t[t["style"] == "black"]), ("not_doom", t[t["style"] != "doom"])):
        x, y = d["in3"].where(d["year"].between(2005, 2014)), d["in3"].where(d["year"].between(1985, 1999))
        z = d["in3"].where(d["year"] >= 2015)
        res["back"][name] = dict(low=ci(y, d[key]), high=ci(x, d[key]), more=ci(x, d[key], y), now=ci(z, d[key]), now_more=ci(z, d[key], y))
    print("the return, 2005-2014 (and 2015 on) against 1985-1999:", json.dumps(res["back"]))
    # ---- 6. does it hold when the rules change?
    alt = {}
    stoner = (t["style"] == "doom") & G.str.contains("Stoner")
    for name, q in ((f"line {LINE}", None), ("pulse 0.12", t["pulse"] >= 0.12), ("line 0.45", None), ("line 0.65", None), ("with separated drums only", t["blues"].notna()), ("without symphonic and keyboard-heavy folders", ~t["subgenre"].fillna("").str.contains("symph|goth|folk|keyb", case=False) & ~t["genre"].fillna("").str.contains("symph|goth|folk", case=False))):
        v = np.where(has, 100.0 * (t["three"] > float(name.split()[1])), np.nan) if q is None else t["in3"].where(q)
        d = t.assign(v=v)
        g = lambda m: round(float(d.loc[m, "v"].mean()), 1)
        dd = d["style"] == "doom"
        alt[name] = dict(trunk=[g(d["trunk"] & d["year"].between(*p)) for p in ((1964, 1974), (1985, 1999), (2005, 2014))], doom=[g(dd & d["year"].between(*p)) for p in ((1985, 1999), (2005, 2014))],
                         stoner=g(stoner), other_doom=g(dd & ~stoner), all=[g(d["year"].between(*p)) for p in ((1985, 1999), (2005, 2014))], songs=int(d["v"].notna().sum()))
    res["other_rules"] = alt
    print("other rules:", json.dumps(alt))
    # what the errors of the ear do to the shares
    e = res["ear"]["test"]
    right3, n3 = sum(e[w][x]["right"] for w in e for x in ("swung", "slow12") if x in e[w]), sum(e[w][x]["n"] for w in e for x in ("swung", "slow12") if x in e[w])
    right2, n2 = sum(e[w]["straight"]["right"] for w in e), sum(e[w]["straight"]["n"] for w in e)
    tp, fp = right3 / n3, 1 - right2 / n2
    true = lambda p: round(100 * min(max((p / 100 - fp) / (tp - fp), 0), 1), 1)
    res["ear_total"] = dict(three_right=right3, three=n3, straight_right=right2, straight=n2)
    res["corrected"] = dict(trunk=[[x["lo"], x["in3"][0], true(x["in3"][0])] for x in res["trunk_periods"]], styles={s: true(res["styles"][s]["in3"][0]) for s in STYLES})
    print("ear", res["ear_total"], "corrected", res["corrected"])
    # ---- 7. the notes: what sets the riffs of bands apart most, once the time at home is left out? (shares, so in logarithms: Aitchison)
    g = t[riff].groupby(key)
    n = g.size()
    P = g[[f"deg{i:02d}" for i in range(1, 12)]].mean()[n >= 10]
    P = P.div(P.sum(1), axis=0).clip(lower=0.002)
    L = np.log(P)
    L = L.sub(L.mean(1), axis=0)
    U, S_, V = np.linalg.svd((L - L.mean()).to_numpy(), full_matrices=False)
    v = V[0] * np.sign(V[0][[0, 5]].sum())
    res["axis"] = dict(bands=int(len(P)), share=round(float(100 * S_[0] ** 2 / (S_ ** 2).sum()), 1), load=[round(float(x), 2) for x in v], with_dark=round(float(np.corrcoef(L.to_numpy() @ v, t[riff].groupby(key)[["dark"]].mean()["dark"].reindex(P.index) - t[riff].groupby(key)["blues"].mean().reindex(P.index))[0, 1]), 2))
    print("what sets the riffs apart most:", res["axis"])
    # ---- 8. the songs in three and the others: which notes?
    q = t[has & riff]
    res["notes_in_three"] = dict(blues=ci(q["blues"].where(q["in3"] > 0), q[key], q["blues"].where(q["in3"] == 0)), dark=ci(q["dark"].where(q["in3"] > 0), q[key], q["dark"].where(q["in3"] == 0)))
    c = q.assign(b=q["blues"] - q.groupby("style")["blues"].transform("mean"), d=q["dark"] - q.groupby("style")["dark"].transform("mean"))
    res["notes_in_three"]["blues_in_style"] = ci(c["b"].where(c["in3"] > 0), c[key], c["b"].where(c["in3"] == 0))
    res["notes_in_three"]["dark_in_style"] = ci(c["d"].where(c["in3"] > 0), c[key], c["d"].where(c["in3"] == 0))
    print("songs in three against the others:", res["notes_in_three"])
    # ---- 9. the bands
    g = t.groupby(key)
    B = pd.DataFrame(dict(band=g["band"].first(), site_id=g["site_id"].first(), style=g["style"].first(), country=g["country"].first(), since=g["since"].first(), listeners=g["listeners"].max(), songs=g["in3"].count(), riffs=g["blues"].count(),
                          **{m: g[m].mean() for m in M}))
    for i in range(12):
        B[f"deg{i:02d}"] = t[riff].groupby(key)[f"deg{i:02d}"].mean()
    odd = t.groupby(key).cumcount() % 2
    two = [t[odd == h].groupby(key) for h in (0, 1)]
    res["twice"] = {}
    for m, need in (("in3", 20), ("blues", 12), ("dark", 12)):
        c = [x[m].count() for x in two]
        ok = (c[0].reindex(B.index).fillna(0) >= need / 2) & (c[1].reindex(B.index).fillna(0) >= need / 2)
        x, y = [z[m].mean().reindex(B.index)[ok] for z in two]
        res["twice"][m] = dict(bands=int(ok.sum()), songs=need, r=round(float(np.corrcoef(x, y)[0, 1]), 2) if ok.sum() >= 3 else None)
    print("the same number from two halves of a band's songs:", res["twice"])
    placed = (B["songs"] >= BAND_BEAT) & (B["riffs"] >= BAND_RIFF)
    res["placed"] = int(placed.sum())
    K = B[placed & (B["listeners"] >= KNOWN_LISTENERS)]
    row = lambda r: dict(id=r.site_id, band=r.band, style=r.style, songs=int(r.songs), riffs=int(r.riffs), in3=round(float(r.in3), 1), blues=round(float(r.blues), 1), dark=round(float(r.dark), 1))
    metal = K[~K["style"].isin(["rock", "proto"])]
    thrash_dark = float(B[placed & (B["style"] == "thrash")]["dark"].median())
    L_ = dict(of=int(len(K)), of_metal=int(len(metal)), swing=metal[metal["songs"] >= 20].sort_values("in3", ascending=False).head(15), blues=metal[metal["riffs"] >= 10].sort_values("blues", ascending=False).head(12), dark=metal[metal["riffs"] >= 10].sort_values("dark", ascending=False).head(12),
              extreme=metal[metal["style"].isin(["death", "black", "thrash"]) & (metal["songs"] >= 20)].sort_values("in3", ascending=False).head(12), doom=metal[(metal["style"] == "doom") & (metal["riffs"] >= 8) & (metal["dark"] >= thrash_dark)].sort_values("dark", ascending=False).head(12))
    res["lists"] = {k_: [row(r) for r in v_.itertuples()] if hasattr(v_, "itertuples") else v_ for k_, v_ in L_.items()}
    res["lists"]["thrash_dark"] = round(thrash_dark, 1)
    res["lists"]["never"] = int(((metal["songs"] >= 30) & (metal["in3"] == 0)).sum())
    for k_, v_ in res["lists"].items():
        print("  ", k_, [(r["band"], r["style"], r["in3"], r["blues"], r["dark"], r["songs"], r["riffs"]) for r in v_] if isinstance(v_, list) else v_)
    json.dump(res, open(out / "shuffle_test.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    t.to_pickle(out / "shuffle_songs.pkl")
    B.reset_index().to_pickle(out / "shuffle_bands.pkl")


def echo(A, b):
    """How strongly a song repeats after every twenty-fourth of two beats, on the average of its pieces."""
    part, middle, best = np.arange(49) / 24, 2 ** np.median(np.log2(b)), None
    for x in middle * 2 ** np.linspace(-.04, .04, 41):
        at = np.clip(np.round(60 / x * part / HOP_S).astype(int), 0, A.shape[1] - 1)
        v = np.maximum.reduce([A[:, np.clip(at + d, 0, A.shape[1] - 1)] for d in (-1, 0, 1)]).mean(0)
        if best is None or v[24] + v[48] > best[0]:
            best = (v[24] + v[48], x, v - np.median(A[:, 20:]))
    return round(float(best[1])), [round(float(100 * x), 1) for x in best[2]]


def cmd_export(a):
    """shuffle.json: the bands that can be placed, the tests and two echoes; shuffle/<band>.json: a band's songs."""
    sys.path.insert(0, str(HERE))
    from song_titles import song_title
    at = Path(a.out)
    test = json.load(open(at / "shuffle_test.json", encoding="utf-8"))
    t, B = pd.read_pickle(at / "shuffle_songs.pkl"), pd.read_pickle(at / "shuffle_bands.pkl")
    on_map = {x["id"] for x in json.load(open(a.graph, encoding="utf-8"))["nodes"]} if a.graph else set()
    to = Path(a.to)
    if (to / "shuffle").exists():
        shutil.rmtree(to / "shuffle")
    (to / "shuffle").mkdir(parents=True)
    B = B[(B["songs"] >= BAND_BEAT) & (B["riffs"] >= BAND_RIFF)].sort_values(["band", "band_id"])
    songs = {k: g for k, g in t.groupby("band_id")}
    whole = lambda v: None if not np.isfinite(v) else int(np.floor(float(v) + 0.5))
    bands, n_songs = [], 0
    for b in B.itertuples():
        rows = []
        g = songs[b.band_id]
        for q in g[g["three"].notna()].sort_values(["year", "album_title", "tid"]).itertuples():
            name = song_title(q.title, q.band, q.album)
            if not name:
                raw = str(q.title).strip()
                name = raw if re.fullmatch(r"[\w\s'&.,!?:()/+-]{1,48}", raw) else ""
            if name:
                rows.append([name, q.album_title, int(q.year), whole(100 * q.three) if np.isfinite(q.in3) else None, whole(q.blues), whole(q.dark)])
        json.dump(rows, open(to / "shuffle" / f"{b.site_id}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        n_songs += len(rows)
        bands.append([b.site_id, b.band, int(b.since), b.country or "", b.style, int(b.site_id in on_map), int(b.songs), int(b.riffs), round(float(b.in3), 1), round(float(b.blues), 1), round(float(b.dark), 1),
                      [int(np.floor(1000 * getattr(b, f"deg{i:02d}") + 0.5)) for i in range(12)]])
    m = [np.array(x) for x in json.load(open(Path(a.ear) / "rhythm_model.json"))]
    o = pd.read_csv(a.songs).set_index("tid")
    ids, own, P = read_parts(a.test, "mix")
    P = P.astype(np.float32) / 127
    two = []
    for band, title in (("ZZ Top", "Tush"), ("Judas Priest", "Breaking The Law")):
        i = next(i for i, x in enumerate(ids) if o.band[x] == band and o.title[x] == title)
        p, b, _ = hear(P[own == i], m)
        bpm, v = echo(P[own == i], b)
        two.append(dict(band=band, title=title, rhythm=o.rhythm[ids[i]], three=round(float(100 * p.mean()), 0), bpm=bpm, echo=v))
    asked = [[b, song_title(ti, b, "") or ti, *r] for b, ti, *r in test["ear"].pop("asked")]
    out = dict(generated=time.strftime("%Y-%m-%d"), rule=dict(line=LINE, pulse=PULSE, blues=BLUES, dark=DARK, minor=MINOR, major=MAJOR, away=AWAY, band_beat=BAND_BEAT, band_riff=BAND_RIFF, list_listeners=KNOWN_LISTENERS, trunk=TRUNK, styles=STYLES),
               band_fields=["id", "name", "year", "country", "family", "on_map", "songs", "riffs", "in3", "blues", "dark", "degrees"], bands=bands, song_fields=["title", "album", "year", "three", "blues", "dark"],
               counts=dict(bands=len(bands), songs=n_songs), echo=two, asked=asked, test=test)
    json.dump(out, open(to / "shuffle.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    size = sum(f.stat().st_size for f in (to / "shuffle").glob("*.json"))
    print(f"EXPORT-DONE {len(bands):,} bands, {n_songs:,} songs; shuffle.json {os.path.getsize(to / 'shuffle.json') // 1024} KB, band files {size // 1024} KB")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("teach")
    t.add_argument("--songs", default=str(HERE.parent / "shuffle/test_songs.csv"))
    t.add_argument("--test", required=True, help="the folder with the measured test songs")
    t.add_argument("--out", required=True)
    t.add_argument("--show", default="", help="choose, test: the songs one by one")
    t.add_argument("--cross", action="store_true", help="look only inside the half the model is chosen with")
    t.add_argument("--final", action="store_true")
    t = sp.add_parser("songs")
    t.add_argument("--model", required=True)
    t.add_argument("--mix", required=True)
    t.add_argument("--roots", required=True, help="one folder or more, with commas")
    t.add_argument("--out", required=True)
    t = sp.add_parser("riffs")
    t.add_argument("--n", type=int, default=100)
    t.add_argument("--out", required=True)
    t = sp.add_parser("test")
    t.add_argument("--measured", required=True, help="the table of `songs`")
    t.add_argument("--ear", required=True, help="the folder of rhythm_test.json")
    t.add_argument("--pack", required=True)
    t.add_argument("--reference", default=str(HERE.parents[1] / "reference-data"))
    t.add_argument("--out", required=True)
    t = sp.add_parser("export")
    t.add_argument("--out", required=True, help="the folder that `test` wrote")
    t.add_argument("--ear", required=True)
    t.add_argument("--test", required=True, help="the folder with the measured test songs")
    t.add_argument("--songs", default=str(HERE.parent / "shuffle/test_songs.csv"))
    t.add_argument("--graph", default="")
    t.add_argument("--to", required=True)
    a = ap.parse_args()
    t0 = time.time()
    globals()["cmd_" + a.cmd](a)
    print(f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
