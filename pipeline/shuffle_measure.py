#!/usr/bin/env python3
"""The Extinction of the Blues Shuffle, the measuring: does the beat divide in two or in three, and on which roots does the riff move?

  rhythm   for every song, from the full mix (or from its separated drums): how strongly the hits of the song repeat after every delay
           from 0 to 2.5 seconds, in pieces of ten seconds. A straight song repeats at half a beat, a shuffle at a third and two
           thirds of it. What the numbers mean is decided later, by shuffle.py; here only the delays are written down
  roots    for every separated song: the note the bass and the guitar share, forty times a second, and from it the time spent on each
           root and the moves between roots

Both write parts of a few hundred songs to --out and skip what is there, so they can be stopped and started again.
"""
import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, "1")
import numpy as np

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
HOP_S = 0.005             # one step of the rhythm: five milliseconds
LAGS = 500                # delays up to 2.5 seconds
PIECE, STEP = 10.0, 5.0   # pieces of ten seconds, one every five
GROUPS = ((40, 160), (160, 900), (900, 4000), (4000, 12000))    # bass drum; snare and low strings; the middle; hi-hats and cymbals


def frames(y, n, hop):
    k = 1 + (len(y) - n) // hop
    return np.lib.stride_tricks.as_strided(y, (k, n), (y.strides[0] * hop, y.strides[0]), writeable=False)


def hits(y, sr):
    """How much louder each of four registers gets at every step: (steps, 4)."""
    n, hop = int(round(0.032 * sr)), int(round(HOP_S * sr))
    y = np.concatenate([np.zeros(n // 2, np.float32), y.astype(np.float32), np.zeros(n // 2, np.float32)])
    w = np.hanning(n).astype(np.float32)
    F = frames(y, n, hop)
    fq = np.fft.rfftfreq(n, 1 / sr)
    edges = np.geomspace(40, min(12000, sr / 2 * 0.95), 33)
    B = np.zeros((len(fq), 32), np.float32)
    for i in range(32):
        m = (fq >= edges[i]) & (fq < edges[i + 1])
        if not m.any():
            m[np.argmin(np.abs(fq - np.sqrt(edges[i] * edges[i + 1])))] = True
        B[m, i] = 1
    out = np.empty((len(F), 32), np.float32)
    for a in range(0, len(F), 2000):
        out[a:a + 2000] = (np.abs(np.fft.rfft(F[a:a + 2000] * w, axis=1)).astype(np.float32) ** 2) @ B
    ref = np.percentile(out, 99, axis=0) + 1e-9
    L = np.log1p(1000 * out / ref)
    d = np.zeros_like(L)
    d[2:] = np.maximum(L[2:] - L[:-2], 0)
    mid = np.sqrt(edges[:-1] * edges[1:])
    G = np.stack([d[:, (mid >= a) & (mid < b)].mean(1) if ((mid >= a) & (mid < b)).any() else np.zeros(len(d)) for a, b in GROUPS], 1)
    k = int(0.4 / HOP_S) | 1                                   # what stands out of the four tenths of a second around it
    c = np.cumsum(np.vstack([np.zeros((1, G.shape[1])), np.pad(G, ((k // 2, k // 2), (0, 0)), mode="edge")]), 0)
    return np.maximum(G - (c[k:] - c[:-k]) / k, 0).astype(np.float32)


def repeats(E):
    """The likeness of a piece with itself after every delay, the mean of its registers: (LAGS,), 1 at no delay."""
    X = E - E.mean(0)
    n = len(X)
    pw = (X ** 2).mean(0)
    ok = pw > 1e-6
    if not ok.any():
        return np.zeros(LAGS, np.float32)
    m = 1 << int(np.ceil(np.log2(2 * n)))
    f = np.fft.rfft(X[:, ok], m, axis=0)
    ac = np.fft.irfft(np.abs(f) ** 2, m, axis=0)[:LAGS] / (n - np.arange(LAGS))[:, None] / pw[ok]
    return ac.mean(1).astype(np.float32)


def rhythm_of(y, sr):
    """The pieces of a song (its two excerpts of thirty seconds stand one after the other in the file): (pieces, LAGS)."""
    E = hits(y, sr)
    half = len(E) // 2 if len(E) * HOP_S > 40 else len(E)
    p, s = int(PIECE / HOP_S), int(STEP / HOP_S)
    out = []
    for a in range(0, len(E), half):
        W = E[a:a + half]
        for b in range(0, max(len(W) - p, 0) + 1, s):
            if len(W) - b >= p * 0.8:
                out.append(repeats(W[b:b + p]))
    return np.array(out[:10], np.float32).reshape(-1, LAGS)


# ---- the riff's roots
RSR = 4000                # the low register is enough: roots lie under 250 Hz
RHOP = 100                # forty looks a second
RWIN = 512                # 128 ms


def low(y, sr):
    """The signal at 4,000 samples a second, by a plain windowed-sinc filter."""
    q = sr // RSR
    t = np.arange(-8 * q, 8 * q + 1)
    h = (np.sinc(t / q * 0.9) * np.hanning(len(t))).astype(np.float32)
    h /= h.sum()
    m = 1 << int(np.ceil(np.log2(len(y) + len(h))))
    z = np.fft.irfft(np.fft.rfft(y, m) * np.fft.rfft(h, m), m)[len(h) // 2:len(h) // 2 + len(y)]
    return z[::q].astype(np.float32)


def shared_note(parts):
    """The pitch (MIDI, a real number) whose period fits all parts best, and how well it fits (0 to 1), forty times a second. A power
    chord repeats with the period of its root, an octave lower: the name of the note is right, the octave is not looked at."""
    n = min(len(p) for p in parts)
    w = np.hanning(RWIN).astype(np.float32)
    lag = np.arange(RWIN)
    ww = np.fft.irfft(np.abs(np.fft.rfft(w, 2 * RWIN)) ** 2)[:RWIN]
    tot, wt = 0, 0
    for y in parts:
        F = frames(np.concatenate([np.zeros(RWIN // 2, np.float32), y[:n], np.zeros(RWIN // 2, np.float32)]), RWIN, RHOP) * w
        F = F - F.mean(1, keepdims=True) * 1.0
        a = np.fft.irfft(np.abs(np.fft.rfft(F, 2 * RWIN, axis=1)) ** 2, axis=1)[:, :RWIN]
        e = a[:, :1]
        lvl = np.sqrt(e / RWIN)
        a = a / (e + 1e-9) / (ww / ww[0] + 1e-3)
        g = lvl / (np.percentile(lvl, 95) + 1e-9)                    # a part counts by how loud it is for itself at that moment
        g = np.clip(g, 0, 1)
        tot = tot + a * g
        wt = wt + g
    A = tot / (wt + 1e-6)
    lo, hi = int(RSR / 220), min(int(RSR / 27), RWIN * 2 // 3)       # 27 to 220 Hz
    S = A[:, lo - 1:hi + 2] - 0.0004 * np.arange(lo - 1, hi + 2)      # of two equal fits the shorter period
    top = S[:, 1:-1].max(1, keepdims=True)
    peak = (S[:, 1:-1] >= S[:, :-2]) & (S[:, 1:-1] >= S[:, 2:]) & (S[:, 1:-1] >= top - 0.06)
    k = np.where(peak.any(1), peak.argmax(1), S[:, 1:-1].argmax(1)) + 1
    r = np.arange(len(k))
    a, b, c = S[r, k - 1], S[r, k], S[r, k + 1]
    d = np.where(np.abs(a - 2 * b + c) > 1e-9, 0.5 * (a - c) / (a - 2 * b + c + 1e-12), 0)
    per = lo - 1 + k + np.clip(d, -0.5, 0.5)
    return 69 + 12 * np.log2(RSR / per / 440), A[r, lo - 1 + k], np.asarray(wt)[:, 0] / len(parts)


def roots_of(bass, other, sr):
    """Time on each root and moves between roots, from what the bass and the guitar share. Returns 12 + 12 + a few numbers."""
    p, fit, loud = shared_note([low(bass, sr), low(other, sr)])
    ok = (fit > 0.55) & (loud > 0.12)
    if ok.sum() < 80:
        return None
    z = np.exp(2j * np.pi * p[ok])
    tune = np.angle(z.mean()) / (2 * np.pi)                          # how far the band is tuned off the piano
    pc = np.where(ok, np.round(p - tune).astype(int) % 12, -1)
    notes, dur = [], []
    i = 0
    while i < len(pc):                                               # a note is the same name for three looks (75 ms) or more
        j = i
        while j < len(pc) and pc[j] == pc[i]:
            j += 1
        if pc[i] >= 0 and j - i >= 3:
            if notes and notes[-1] == pc[i]:
                dur[-1] += j - i
            else:
                notes.append(int(pc[i]))
                dur.append(j - i)
        i = j
    if len(notes) < 4:
        return None
    notes, dur = np.array(notes), np.array(dur, float)
    h = np.bincount(notes, weights=dur, minlength=12)
    tonic = int(h.argmax())
    mv = np.bincount((notes[1:] - notes[:-1]) % 12, minlength=12).astype(float)
    return np.concatenate([np.roll(h, -tonic) / h.sum(), mv / max(mv.sum(), 1), [tonic, float(np.abs(z.mean())), ok.mean(), len(notes), float(tune)]])


# ---- the work
def job(a):
    import soundfile as sf
    kind, tid = a
    try:
        if kind == "mix":
            y, sr = sf.read(str(ROOT / "cache/mono" / tid[:2] / f"{tid}.ogg"), dtype="float32", always_2d=True)
            return tid, rhythm_of(y.mean(1), sr)
        S = ROOT / "cache/stems" / tid[:2]
        rd = lambda n: sf.read(str(S / f"{tid}.{n}.ogg"), dtype="float32", always_2d=True)
        if kind == "drums":
            y, sr = rd("drums")
            return tid, rhythm_of(y.mean(1), sr)
        b, sr = rd("bass")
        g, _ = rd("other")
        n = min(len(b), len(g))
        return tid, roots_of(b[:n].mean(1), g[:n].mean(1), sr)
    except Exception as e:
        return tid, f"{type(e).__name__}: {e}"[:160]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["mix", "drums", "roots"])
    ap.add_argument("--ids", required=True, help="a text file of song ids, one a line")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--part", type=int, default=500)
    ap.add_argument("--from-end", action="store_true", help="the last part first: a second run beside the first one, until the two meet")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ids = [t.strip() for t in open(a.ids, encoding="utf-8") if t.strip()]
    parts = [ids[i:i + a.part] for i in range(0, len(ids), a.part)]
    t0, done = time.time(), 0
    with ProcessPoolExecutor(a.workers) as pool:
        for k, P in (reversed(list(enumerate(parts))) if a.from_end else enumerate(parts)):
            f = out / f"{a.kind}_{k:04d}.npz"
            if f.exists():
                continue
            got, bad = [], []
            for tid, r in pool.map(job, [(a.kind, t) for t in P], chunksize=8):
                (bad if isinstance(r, str) or r is None or not len(r) else got).append((tid, r))
            for t, r in bad[:3]:
                print("  not read", t, r, flush=True)
            if a.kind == "roots":
                d = dict(tid=np.array([t for t, _ in got]), R=np.array([r for _, r in got], np.float32).reshape(len(got), -1))
            else:
                d = dict(tid=np.array([t for t, _ in got]), n=np.array([len(r) for _, r in got], np.int16),
                         A=np.clip(np.round(np.concatenate([r for _, r in got]) * 127), -127, 127).astype(np.int8))
            tmp = out / f"tmp_{os.getpid()}_{k:04d}.npz"
            np.savez_compressed(tmp, **d)
            os.replace(tmp, f)
            done += len(P)
            print(f"{a.kind}: part {k + 1} of {len(parts)}, {len(got)} read, {len(bad)} not, {done / (time.time() - t0) * 3600:,.0f} songs an hour", flush=True)
    print(f"{a.kind.upper()}-DONE", flush=True)


if __name__ == "__main__":
    main()
