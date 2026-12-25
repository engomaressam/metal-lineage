#!/usr/bin/env python3
"""Borders of Steel: until what year could you tell a band's country just by listening?

  test     two bands of one style and one time, from two countries: does a model that has heard neither put them right? The curve over the
           years, the same bands early and late, the old accent in later bands, the parts of the band, the measures that differ, and one
           country against all others: borders_test.json
  places   the place of every album between the United States, the United Kingdom and Germany, by models that never heard its band:
           borders_places.json and borders_albums.pkl
  export   borders.json for the page: the bands with their albums, and the tests

`test` and `places` do not need each other and can run side by side (about a minute each). No graphics card is needed. They read the pack of `essential.py pack`, the separated parts of the dream band's `prep` and reference-data.

How a pair is judged: the model learns from the differences between the two bands of other pairs (ridge without a constant). Style and time
fall out of a difference, because the two bands of a pair play one style and stand at most three years apart. Every draw takes the same
number of pairs, each band once, and no two bands that share a musician, and every pair is judged by the model of the other pairs of its
draw. With the countries shuffled inside the pairs the answer has to be 50 of 100, and is.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, os.environ.get("MODEL_THREADS", "2"))
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
STYLES = ["heavy", "power", "thrash", "death", "black", "doom", "prog"]
THREE = ["US", "GB", "DE"]
PAIRS = [("US", "GB"), ("US", "DE"), ("GB", "DE")]
GAP = 3                     # the two bands of a pair stand at most this many years apart
SPAN = 3                    # a year on the curve is the albums of three years before it to three years after
N = 18                      # pairs in a draw
DRAWS = 60
OWN_DRAWS = 15              # draws for a band that shares musicians with half of its country
SHRINK = 3.0
BOOT = 1000
YEARS = list(range(1981, 2023))
EARLY, LATE = (1979, 1986), (1995, 2026)
PARTS = {"whole": [], "same_songs": ["overall"], "parts": ["guitar", "bass", "drums", "vocals"], "instruments": ["guitar", "bass", "drums"], "voice": ["vocals"], "guitar": ["guitar"], "bass": ["bass"], "drums": ["drums"]}
SEED = 28
KNOWN_LISTENERS = 500      # a band is well known when this many people have played one of its albums


# ---------------------------------------------------------------------------------------------- the albums
def world(a):
    """A: the studio albums of metal bands with a country; X: what is heard in them, one row an album; H: the same from every second song"""
    sys.path.insert(0, str(HERE))
    import genre_dna as gd
    A, _, X, H, _ = gd.world(a)
    ok = (A["family"].isin(STYLES) & (A["country"].fillna("") != "")).to_numpy()
    at = np.flatnonzero(ok)
    A = A[ok].reset_index(drop=True)
    A["log"] = np.log10(A["listeners"] + 1)
    return A, X[at][:, :-1], [h[at][:, :-1] for h in H]


def part_of(A, a, names):
    """The same albums through the separated instruments (up to three songs an album); rows of zeros where there are none."""
    z = np.load(a.parts)
    T = pd.read_parquet(a.tracks)
    at = pd.Series(np.arange(len(A)), index=A["release_id"]).reindex(T["release_id"]).to_numpy()
    ok = np.isfinite(at)
    al = at[ok].astype(int)
    E = np.nan_to_num(np.hstack([z[p + "_emb"][ok] for p in names]).astype(float))
    E = (E - E.mean(0)) / (E.std(0) + 1e-6)
    X, n = np.zeros((len(A), E.shape[1])), np.bincount(al, minlength=len(A))
    np.add.at(X, al, E)
    X /= np.maximum(n, 1)[:, None]
    X[n > 0] = (X[n > 0] - X[n > 0].mean(0)) / (X[n > 0].std(0) + 1e-6)
    return X, n > 0


def relatives(ref):
    """band -> the bands that share a musician with it"""
    out = {}
    s = pd.read_csv(Path(ref) / "shared_members.csv", dtype=str)
    for x, y in zip(s["band_a_id"], s["band_b_id"]):
        out.setdefault(x, set()).add(y)
        out.setdefault(y, set()).add(x)
    return out


def spell(A, X, lo, hi, ok=None):
    """The bands of a span of years, each the mean of its albums in it"""
    m = A["year"].between(lo, hi)
    if ok is not None:
        m &= ok
    g = A[m].groupby("band_id", sort=True)
    h = g.agg(country=("country", "first"), style=("family", "first"), year=("year", "mean"), log=("log", "mean"), since=("since", "first")).reset_index()
    return h, np.stack([X[g.groups[b]].mean(0) for b in h["band_id"]]) if len(h) else np.zeros((0, X.shape[1]))


# ---------------------------------------------------------------------------------------------- pairs and their judge
def pairs(h, one, two, rng, n, kin, fame=None, gap=GAP):
    """n pairs: a band of country `one`, a band of `two` (a country, or a list: every country of it as likely as any other)"""
    style, year, log, country, name = (h[c].to_numpy() for c in ("style", "year", "log", "country", "band_id"))
    J = np.flatnonzero(country == two) if isinstance(two, str) else np.flatnonzero(np.isin(country, two))
    w = None if isinstance(two, str) else (1 / pd.Series(country[J]).map(pd.Series(country[J]).value_counts())).to_numpy()
    out, taken, barred = [], set(), set()
    for i in rng.permutation(np.flatnonzero(country == one)):
        if name[i] in barred:
            continue
        ok = np.array([style[j] == style[i] and abs(year[j] - year[i]) <= gap and j not in taken and name[j] not in barred and name[j] not in kin.get(name[i], ())
                       and (fame is None or abs(log[i] - log[j]) <= fame) for j in J], bool)
        if not ok.any():
            continue
        j = rng.choice(J[ok], p=None if w is None else w[ok] / w[ok].sum())
        taken.add(j)
        for b in (name[i], name[j]):
            barred |= {b} | kin.get(b, set())
        out.append((i, j))
        if len(out) == n:
            return np.array(out)
    return None


def teach(D):
    """The direction in which the first bands of the pairs differ from the second"""
    K = D @ D.T
    return D.T @ np.linalg.solve(K + SHRINK * np.trace(K) / len(D) * np.eye(len(D)), np.ones(len(D)))


def others(D):
    """Every pair judged by the model of all other pairs of its draw: over 0 is right (closed form of leaving one out)"""
    K = D @ D.T
    V = np.linalg.inv(K + SHRINK * np.trace(K) / len(D) * np.eye(len(D)))
    return 1 - V.sum(1) / np.diag(V)


class Count:
    """Right answers by pair of bands, and what they say when the bands are drawn again"""
    def __init__(self, ids):
        self.ids = {b: i for i, b in enumerate(ids)}
        self.i, self.j, self.v = [], [], []

    def add(self, x, y, right):
        self.i += [self.ids[b] for b in x]
        self.j += [self.ids[b] for b in y]
        self.v += list(np.asarray(right, float))

    def under(self, w):
        """w: weights of the bands, one row a drawing"""
        i, j, v = np.array(self.i), np.array(self.j), np.array(self.v)
        z = w[:, i] * w[:, j]
        return 100 * (z @ v) / np.maximum(z.sum(1), 1e-9)


def again(ids, n=BOOT, seed=SEED):
    """The bands drawn again n times: how often each is in; the first row is the bands as they are"""
    rng = np.random.default_rng(seed)
    return np.vstack([np.ones(len(ids)), np.stack([np.bincount(rng.integers(0, len(ids), len(ids)), minlength=len(ids)) for _ in range(n)])]).astype(np.float32)


def rng3(x, d=1):
    """value, and where 95 of 100 drawings lie"""
    return [round(float(x[0]), d), round(float(np.nanpercentile(x[1:], 2.5)), d), round(float(np.nanpercentile(x[1:], 97.5)), d)]


def ask(h, M, one, two, ids, kin, seed, n=N, draws=DRAWS, null=False, **kw):
    rng = np.random.default_rng(seed)
    c, got, name = Count(ids), 0, h["band_id"].to_numpy()
    for _ in range(draws):
        p = pairs(h, one, two, rng, n, kin, **kw)
        if p is None:
            continue
        got += 1
        flip = np.where(rng.random(n) < .5, -1, 1) if null else np.ones(n)
        s = others((M[p[:, 0]] - M[p[:, 1]]) * flip[:, None])
        c.add(name[p[:, 0]], name[p[:, 1]], s > 0)
    return c if got >= draws // 2 else None


# ---------------------------------------------------------------------------------------------- the place of an album between three countries
def direction(M, p, st):
    """What a draw of pairs teaches: the direction from the second country to the first, its scale, and its middle for every style"""
    D = M[p[:, 0]] - M[p[:, 1]]
    w = teach(D)
    R = D @ w
    mid = (M[p[:, 0]] + M[p[:, 1]]) @ w / 2
    return w, np.sqrt(((R - R.mean()) ** 2).mean() / 2) + 1e-9, {q: mid[st[p[:, 0]] == q].mean() for q in set(st[p[:, 0]])}, mid.mean()


def places(A, X, kin, seed=SEED, halves=()):
    """For every album (any country) three scores, one a country of THREE, from models that never heard its band or a band it shares a musician
    with: two countries at a time, taught on the bands of the years around it, measured from the middle of the pairs of its own style."""
    rng = np.random.default_rng(seed)
    sets = [X, *halves]
    S = [np.full((len(A), 3), np.nan) for _ in sets]
    name, style, year = A["band_id"].to_numpy(), A["family"].to_numpy(), A["year"].to_numpy()
    for y in range(max(1980, year.min()), year.max() + 1):
        rows = np.flatnonzero(year == y)
        if not len(rows):
            continue
        t = min(max(y, YEARS[0]), YEARS[-1])
        h, M = spell(A, X, t - SPAN, t + SPAN)
        who = h["band_id"].to_numpy()
        st = h["style"].to_numpy()
        got = np.zeros((len(sets), 3, len(rows)))
        cnt = np.zeros((3, len(rows)))
        for k, (one, two) in enumerate(PAIRS):
            for _ in range(DRAWS):
                p = pairs(h, one, two, rng, N, kin)
                if p is None:
                    continue
                w, size, own, mid = direction(M, p, st)
                heard = set(who[p.ravel()])
                heard |= set().union(*[kin.get(b, set()) for b in heard])
                fresh = np.array([name[r] not in heard for r in rows])
                off = np.array([own.get(style[r], mid) for r in rows])
                for s, Z in enumerate(sets):
                    got[s, k] += np.where(fresh, (Z[rows] @ w - off) / size, 0)
                cnt[k] += fresh
            for b in sorted({name[r] for r in rows[cnt[k] < 8]}):                           # bands with relatives in nearly every draw: draws of their own
                near = {b} | kin.get(b, set())
                free = np.array([q not in near for q in who])
                hb, Mb, sb = h[free].reset_index(drop=True), M[free], st[free]
                mine = np.flatnonzero(name[rows] == b)
                for _ in range(OWN_DRAWS):
                    p = pairs(hb, one, two, rng, N, kin)
                    if p is None:
                        break
                    w, size, own, mid = direction(Mb, p, sb)
                    for s, Z in enumerate(sets):
                        got[s, k, mine] += (Z[rows[mine]] @ w - np.array([own.get(style[r], mid) for r in rows[mine]])) / size
                    cnt[k, mine] += 1
        for s in range(len(sets)):
            d = np.where(cnt >= 5, got[s] / np.maximum(cnt, 1), np.nan)                 # US-GB, US-DE, GB-DE
            S[s][rows] = np.c_[(d[0] + d[1]) / 3, (d[2] - d[0]) / 3, (-d[1] - d[2]) / 3]
    return S


def shares(S, k):
    e = np.exp(np.asarray(k).reshape(-1, 1) * (S - S.max(1, keepdims=True)))
    return e / e.sum(1, keepdims=True)


# ---------------------------------------------------------------------------------------------- the named measures
MEASURES = [  # column, what it is; read from the separated instruments
    ("drums_tempo", "tempo"), ("drums_onset_rate", "drum strokes a second"), ("drums_pulse_clarity", "how clear the drums' beat is"), ("drums_beat_cv", "how uneven the drums' beat is"),
    ("kick_rate", "bass drum strokes a second"), ("snare_rate", "snare strokes a second"), ("kick_fast_share", "double bass drumming"), ("blast_index", "blast beats"), ("drums_cymbal_share", "cymbals"), ("drums_low_share", "low end of the drums"), ("drums_level", "level of the drums"),
    ("bass_level", "level of the bass"), ("bass_pitch_med", "height of the bass line"), ("bass_note_rate", "bass notes a second"),
    ("gtr_level", "level of the guitars"), ("gtr_centroid", "brightness of the guitars"), ("gtr_band_lowmid", "low middle of the guitars"), ("gtr_band_highmid", "upper middle of the guitars"), ("gtr_flatness", "noise in the guitars"), ("gtr_onset_rate", "guitar strokes a second"),
    ("gtr_root_change_rate", "how often the riff changes its note"), ("gtr_rootmove01", "riff steps of a semitone"), ("gtr_rootmove06", "riff steps of a tritone"), ("gtr_low_note", "lowest guitar note"), ("gtr_trem_share", "tremolo picking"), ("gtr_minor", "minor"),
    ("lead_share", "lead guitar"), ("lead_note_rate", "lead notes a second"), ("lead_pitch_med", "height of the lead guitar"),
    ("vox_presence", "how much is sung"), ("vox_level", "level of the voice"), ("vox_pitched", "clean singing"), ("vox_pitch_med", "height of the voice"), ("vox_high_share", "high singing"), ("vox_pitch_range", "range of the voice"), ("vox_centroid", "brightness of the voice")]


def measured(A, a):
    T = pd.read_parquet(Path(a.pack) / "songs.parquet", columns=["tid", "release_id"])
    H = pd.read_parquet(a.stems, columns=[c for c, _ in MEASURES]).reindex(T["tid"])
    H["r"] = T["release_id"].to_numpy()
    G = H.groupby("r").mean().reindex(A["release_id"]).reset_index(drop=True)
    ok = G["gtr_centroid"].notna()
    G = G.rank() / len(G)                                                                   # ranks: no measure's far ends decide
    G = (G - G.mean()) / G.std()
    return G.fillna(0).to_numpy(), ok.to_numpy()


def cmd_test(a):
    A, X, H = world(a)
    kin = relatives(a.reference)
    ids = sorted(A["band_id"].unique())
    W = again(ids)
    out = dict(rule=dict(pairs=N, draws=DRAWS, gap=GAP, span=SPAN, early=EARLY, late=LATE, styles=STYLES, three=THREE),
               counts=dict(albums=int(len(A)), bands=len(ids), countries=int(A["country"].nunique()), by={c: int(n) for c, n in A.groupby("country")["band_id"].nunique().sort_values(ascending=False).items()}))
    print(f"studio albums of metal bands with a country: {len(A):,} by {len(ids):,} bands from {A['country'].nunique()} countries", {c: n for c, n in list(out["counts"]["by"].items())[:12]})
    name = lambda one, two: f"{one}-{two}"

    # 1. the curve
    curve, nulls, raw = [], [], {}
    for y in YEARS:
        h, M = spell(A, X, y - SPAN, y + SPAN)
        row = dict(year=y)
        for k, (one, two) in enumerate(PAIRS):
            c = ask(h, M, one, two, ids, kin, SEED + 10 * y + k)
            if c:
                raw[y, k] = c.under(W)
                row[name(one, two)] = rng3(raw[y, k])
            z = ask(h, M, one, two, ids, kin, SEED + 10 * y + k + 5, null=True)
            if z:
                nulls.append(z.under(W[:1])[0])
        if all((y, k) in raw for k in range(3)):
            raw[y, "all"] = np.mean([raw[y, k] for k in range(3)], 0)
            row["all"] = rng3(raw[y, "all"])
        curve.append(row)
    out["curve"], out["null"] = curve, dict(mean=round(float(np.mean(nulls)), 1), low=round(float(np.min(nulls)), 1), high=round(float(np.max(nulls)), 1), n=len(nulls))
    print("null test", out["null"])
    for r in curve[::3]:
        print("  ", r["year"], {k: v for k, v in r.items() if k != "year"})
    # what is over 50, halved every h years
    ys = np.array([y for y in YEARS if (y, "all") in raw])
    hs = np.geomspace(3, 200, 160)

    def half(v):
        """v: one row a drawing, one column a year, over 50"""
        best, err = np.zeros(len(v)), np.full(len(v), np.inf)
        a0 = np.zeros(len(v))
        for h_ in hs:
            z = 2.0 ** (-(ys - ys[0]) / h_)
            amp = v @ z / (z @ z)
            e = ((v - amp[:, None] * z) ** 2).sum(1)
            t = e < err
            best[t], err[t], a0[t] = h_, e[t], amp[t]
        return best, a0
    hl, amp = half(np.stack([raw[y, "all"] - 50 for y in ys], 1))
    out["half_life"] = dict(years=rng3(hl, 0), start=rng3(amp + 50, 0), first=int(ys[0]))
    for k, (one, two) in enumerate(PAIRS):
        q, _ = half(np.stack([raw[y, k] - 50 for y in ys], 1))
        out["half_life"][name(one, two)] = rng3(q, 0)
    last = {key: max([y for y in ys if rng3(raw[y, key])[1] > 50], default=None) for key in [0, 1, 2, "all"]}
    first_miss = {key: min([y for y in ys if rng3(raw[y, key])[1] <= 50], default=None) for key in [0, 1, 2, "all"]}
    out["until"] = {("all" if k == "all" else name(*PAIRS[k])): dict(last_sure=None if last[k] is None else int(last[k]), first_unsure=None if first_miss[k] is None else int(first_miss[k])) for k in last}
    print("half-life", out["half_life"], "until", out["until"])

    # 2. the same in five spans: the parts of the band, bands of one fame, single styles
    SP = [(1979, 1986), (1987, 1994), (1995, 2004), (2005, 2014), (2015, 2026)]
    out["spans"] = SP
    table = {}

    def spans(key, A_, X_, ok=None, n=N, only=PAIRS, **kw):
        rows = {name(*p): [] for p in only}
        allc = []
        for lo, hi in SP:
            h, M = spell(A_, X_, lo, hi, ok)
            got = []
            for k, (one, two) in enumerate(only):
                c = ask(h, M, one, two, ids, kin, SEED + lo + 7 * k, n=n, **kw)
                v = c.under(W) if c else None
                rows[name(one, two)].append(rng3(v) if c else None)
                got.append(v)
            allc.append(rng3(np.mean(got, 0)) if all(v is not None for v in got) else None)
        table[key] = dict(rows, all=allc, pairs=n)
        print(f"   {key:14s}", " | ".join("-" if v is None else f"{v[0]:.0f} [{v[1]:.0f}, {v[2]:.0f}]" for v in allc), "   ", {p: ["-" if v is None else round(v[0]) for v in r] for p, r in rows.items()})
    print("five spans of years", SP)
    spans("whole", A, X)
    spans("null", A, X, null=True)
    spans("fame", A, X, n=14, fame=.5)
    spans("nearer", A, X, n=14, gap=1.5)
    spans("fewer", A, X, n=12)
    for key, names in PARTS.items():
        if names:
            Z, ok = part_of(A, a, names)
            spans(key, A, Z, pd.Series(ok), n=14)
            if key == "instruments":
                spans("instruments_null", A, Z, pd.Series(ok), n=14, null=True)
                spans("instruments_fame", A, Z, pd.Series(ok), n=14, fame=.6)
    for st, only in (("heavy", PAIRS), ("thrash", [("US", "DE")]), ("power", [("US", "DE")]), ("doom", [("US", "GB")])):
        spans("style_" + st, A, X, A["family"] == st, n=8 if st != "heavy" else 14, only=only)
    out["table"] = table

    # 3. the same bands, early and late, and the old accent in later bands: taught on the early years only
    h0, M0 = spell(A, X, *EARLY)
    h1, M1 = spell(A, X, *LATE)
    both = set(h0["band_id"]) & set(h1["band_id"])
    at0, at1 = (pd.Series(range(len(h)), index=h["band_id"]) for h in (h0, h1))
    young = h1[h1["since"] >= 1990].reset_index(drop=True)
    hb = h0[h0["band_id"].isin(both)].reset_index(drop=True)
    same = {}
    acc = {k: [] for k in ("early", "late", "young")}
    for k, (one, two) in enumerate(PAIRS):
        rng = np.random.default_rng(SEED + 100 + k)
        C = {q: Count(ids) for q in acc}
        for _ in range(300):
            q = pairs(hb, one, two, rng, 6, kin)
            if q is None:
                continue
            x, y = hb["band_id"].to_numpy()[q[:, 0]], hb["band_id"].to_numpy()[q[:, 1]]
            u = pairs(young, one, two, rng, 6, kin)
            ux, uy = young["band_id"].to_numpy()[u[:, 0]], young["band_id"].to_numpy()[u[:, 1]]
            shut = set(x) | set(y) | set(ux) | set(uy)
            shut |= set().union(*[kin.get(b, set()) for b in shut])
            free = np.flatnonzero(~h0["band_id"].isin(shut).to_numpy())
            p = pairs(h0.iloc[free].reset_index(drop=True), one, two, rng, 14, kin)
            if p is None:
                continue
            w = teach(M0[free[p[:, 0]]] - M0[free[p[:, 1]]])
            C["early"].add(x, y, (M0[at0[x]] - M0[at0[y]]) @ w > 0)
            C["late"].add(x, y, (M1[at1[x]] - M1[at1[y]]) @ w > 0)
            C["young"].add(ux, uy, (M1[at1[ux]] - M1[at1[uy]]) @ w > 0)
        v = {q: c.under(W) for q, c in C.items()}
        for q in acc:
            acc[q].append(v[q])
        same[name(one, two)] = dict({q: rng3(x) for q, x in v.items()}, change=rng3(v["late"] - v["early"]), bands=[int((hb["country"] == c).sum()) for c in (one, two)])
    m = {q: np.mean(x, 0) for q, x in acc.items()}
    same["all"] = dict({q: rng3(x) for q, x in m.items()}, change=rng3(m["late"] - m["early"]), bands=int(hb["country"].isin(THREE).sum()))
    # and judged by models of their own later years: did they take on a new accent of the country?
    late_own = []
    for k, (one, two) in enumerate(PAIRS):
        rng = np.random.default_rng(SEED + 200 + k)
        hl_ = h1[h1["band_id"].isin(both)].reset_index(drop=True)
        c = Count(ids)
        for _ in range(300):
            q = pairs(hl_, one, two, rng, 6, kin)
            if q is None:
                continue
            x, y = hl_["band_id"].to_numpy()[q[:, 0]], hl_["band_id"].to_numpy()[q[:, 1]]
            shut = set(x) | set(y)
            shut |= set().union(*[kin.get(b, set()) for b in shut])
            free = np.flatnonzero(~h1["band_id"].isin(shut).to_numpy())
            p = pairs(h1.iloc[free].reset_index(drop=True), one, two, rng, 14, kin)
            w = teach(M1[free[p[:, 0]]] - M1[free[p[:, 1]]])
            c.add(x, y, (M1[at1[x]] - M1[at1[y]]) @ w > 0)
        late_own.append(c.under(W))
        same[name(one, two)]["late_own"] = rng3(late_own[-1])
    same["all"]["late_own"] = rng3(np.mean(late_own, 0))
    out["same"] = same
    print("the same bands"), [print("  ", k, v) for k, v in same.items()]

    # 4. what the accent is: the named measures, inside pairs
    G, ok = measured(A, a)
    named, where = {}, {b: i for i, b in enumerate(ids)}
    for lo, hi in ((1979, 1986), (1987, 1996), (1997, 2008), (2009, 2026)):
        h, M = spell(A, G, lo, hi, pd.Series(ok))
        for k, (one, two) in enumerate(PAIRS):
            rng = np.random.default_rng(SEED + 300 + lo + k)
            D = []
            for _ in range(200):
                p = pairs(h, one, two, rng, 14, kin)
                if p is not None:
                    d = M[p[:, 0]] - M[p[:, 1]]
                    D.append(np.concatenate([d.mean(0), [0]]))
            if not D:
                continue
            d = np.mean(D, 0)[:-1]
            # the range and the luck of the best of all measures: countries shuffled inside the style
            st, co = h["style"].to_numpy(), h["country"].to_numpy()
            use = np.isin(co, [one, two])
            Mu, su, yu = M[use], st[use], (co[use] == one).astype(float)

            def gap_of(y_, w_):
                num, den = 0, 0
                for q in set(su):
                    i = su == q
                    wa, wb = w_[i] * y_[i], w_[i] * (1 - y_[i])
                    if wa.sum() < 3 or wb.sum() < 3:
                        continue
                    n_ = wa.sum() * wb.sum() / (wa.sum() + wb.sum())
                    num, den = num + n_ * (wa @ Mu[i] / wa.sum() - wb @ Mu[i] / wb.sum()), den + n_
                return num / den
            one_ = np.ones(use.sum())
            g0 = gap_of(yu, one_)
            boots = np.array([gap_of(yu, np.bincount(rng.integers(0, len(one_), len(one_)), minlength=len(one_)).astype(float)) for _ in range(400)])
            sd = boots.std(0)

            def mix():
                y_ = yu.copy()
                for q in set(su):
                    i = np.flatnonzero(su == q)
                    y_[i] = rng.permutation(y_[i])
                return y_
            luck = np.percentile([np.abs(gap_of(mix(), one_) / sd).max() for _ in range(400)], 95)
            order = np.argsort(-np.abs(g0 / sd))
            i, j = np.flatnonzero(co == one), np.flatnonzero(co == two)
            i, j = (q.ravel() for q in np.meshgrid(i, j, indexing="ij"))
            ok2 = (st[i] == st[j]) & (np.abs(h["year"].to_numpy()[i] - h["year"].to_numpy()[j]) <= GAP)
            i, j = i[ok2], j[ok2]
            up = 100 * ((M[i] > M[j]) + .5 * (M[i] == M[j])).astype(np.float32)
            at = np.array([where[b] for b in h["band_id"]])
            z = W[:, at[i]] * W[:, at[j]]
            ahead = (z @ up) / np.maximum(z.sum(1, keepdims=True), 1e-9)
            named[f"{lo}:{name(one, two)}"] = dict(lo=lo, hi=hi, one=one, two=two, bands=[int(yu.sum()), int((1 - yu).sum())], luck=round(float(luck), 2),
                                                   rows=[[MEASURES[i][0], round(float(g0[i]), 2), round(float(np.percentile(boots[:, i], 2.5)), 2), round(float(np.percentile(boots[:, i], 97.5)), 2), round(float(g0[i] / sd[i]), 1), *rng3(ahead[:, i])] for i in order])
            print("   measures", lo, hi, one, two, named[f"{lo}:{name(one, two)}"]["bands"], f"luck {luck:.1f}:", ", ".join(f"{MEASURES[i][1]} {g0[i]:+.2f} ({g0[i] / sd[i]:+.1f})" for i in order[:6]), "| ahead in", ", ".join(f"{ahead[0, i]:.0f}" for i in order[:6]))
    out["named"] = named

    # 5. one country against all others
    ones = []
    for lo, hi in ((1979, 1990), (1991, 2004), (2005, 2026)):
        h, M = spell(A, X, lo, hi)
        for c in [c for c, n in out["counts"]["by"].items() if n >= 12]:
            rest = [d for d in h["country"].unique() if d != c]
            z = ask(h, M, c, rest, ids, kin, SEED + 400 + lo, n=10)
            if z:
                ones.append(dict(country=c, lo=lo, hi=hi, bands=int((h["country"] == c).sum()), right=rng3(z.under(W))))
    out["ones"] = ones
    print("one country against the others", [(o["country"], o["lo"], o["bands"], *o["right"]) for o in ones])

    json.dump(out, open(Path(a.out) / "borders_test.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def cmd_places(a):
    A, X, H = world(a)
    kin = relatives(a.reference)
    ids = sorted(A["band_id"].unique())
    W = again(ids)
    S, S0, S1 = places(A, X, kin, halves=H)
    fine = np.isfinite(S).all(1)
    cls = A["country"].map({c: i for i, c in enumerate(THREE)})
    own = (cls.notna() & fine).to_numpy()
    ks = np.geomspace(.05, 4, 60)
    lab, bnd, yr = cls.to_numpy(), A["band_id"].to_numpy(), A["year"].to_numpy()

    def even(mask):
        """weights that give every country and every band in it the same say"""
        d = pd.DataFrame(dict(b=bnd[mask], c=lab[mask]))
        w = 1 / d.groupby("b")["b"].transform("size")
        return (w / w.groupby(d["c"]).transform("sum") / 3).to_numpy()
    best = []
    for y in YEARS:
        m = own & (np.abs(yr - y) <= SPAN)
        w = even(m)
        L = [w @ np.log(shares(S[m], k)[np.arange(m.sum()), lab[m].astype(int)]) for k in ks]
        best.append(np.log(ks[int(np.argmax(L))]))
    smooth = np.exp([np.mean([b for b, z in zip(best, YEARS) if abs(z - y) <= 3]) for y in YEARS])
    kk = np.interp(yr, YEARS, smooth)
    P = np.where(fine[:, None], shares(np.nan_to_num(S), kk), np.nan)
    right = []
    idx = {b: i for i, b in enumerate(ids)}
    for lo, hi in [(1980, 1984), (1985, 1989), (1990, 1994), (1995, 1999), (2000, 2004), (2005, 2009), (2010, 2014), (2015, 2026)]:
        m = own & (yr >= lo) & (yr <= hi)
        d = pd.DataFrame(dict(b=bnd[m], c=lab[m].astype(int), r=P[m].argmax(1) == lab[m], p=P[m][np.arange(m.sum()), lab[m].astype(int)]))
        g = d.groupby("b").mean()
        w = W[:, [idx[b] for b in g.index]]
        val = lambda col: np.mean([100 * (w[:, (g.c == c).to_numpy()] @ g[col][g.c == c]) / np.maximum(w[:, (g.c == c).to_numpy()].sum(1), 1e-9) for c in range(3)], 0)
        right.append(dict(lo=lo, hi=hi, albums=int(m.sum()), right=rng3(val("r")), own_share=rng3(val("p")), by=[round(100 * float(g.r[g.c == c].mean())) for c in range(3)]))
    ok2 = np.isfinite(S0).all(1) & np.isfinite(S1).all(1) & (A["songs"] >= 6).to_numpy()
    agree = [round(float(np.corrcoef(S0[ok2, i], S1[ok2, i])[0, 1]), 2) for i in range(3)]
    # is a share a share?
    m = own
    w = even(m)
    p3, y3 = P[m].ravel(), (np.arange(3)[None] == lab[m][:, None]).ravel().astype(float)
    w3 = np.repeat(w, 3)
    bins = [(0, .2), (.2, .3), (.3, .4), (.4, .5), (.5, .65), (.65, 1.01)]
    honest = [dict(lo=lo, hi=min(hi, 1), n=int(((p3 >= lo) & (p3 < hi)).sum()), says=round(100 * float(np.average(p3[(p3 >= lo) & (p3 < hi)], weights=w3[(p3 >= lo) & (p3 < hi)])), 1),
                   true=round(100 * float(np.average(y3[(p3 >= lo) & (p3 < hi)], weights=w3[(p3 >= lo) & (p3 < hi)])), 1)) for lo, hi in bins if ((p3 >= lo) & (p3 < hi)).sum() > 20]
    print("right country of three", [(r["lo"], *r["right"], r["by"]) for r in right], "halves of an album agree", agree, "\nshares", honest, "\nk", dict(zip(YEARS[::4], np.round(smooth[::4], 2))))
    # guests: bands of other countries
    guests = []
    for lo, hi in ((1980, 1994), (1995, 2026)):
        m = fine & (yr >= lo) & (yr <= hi) & ~np.isin(A["country"], THREE)
        d = pd.DataFrame(P[m], columns=THREE).assign(b=bnd[m], c=A["country"].to_numpy()[m])
        g = d.groupby(["c", "b"])[THREE].mean().reset_index()
        for c, q in g.groupby("c"):
            if len(q) >= 8:
                w = W[:, [idx[b] for b in q["b"]]]
                v = [100 * (w @ q[t].to_numpy()) / np.maximum(w.sum(1), 1e-9) for t in THREE]
                guests.append(dict(country=c, lo=lo, hi=hi, bands=len(q), **{t: rng3(x) for t, x in zip(THREE, v)}))
    out = dict(right=right, halves=agree, honest=honest, k=[round(float(x), 3) for x in smooth], guests=guests)
    print("guests", [(g["country"], g["lo"], g["bands"], g["US"][0], g["GB"][0], g["DE"][0]) for g in guests])
    for i, c in enumerate(THREE):
        A[c] = P[:, i]
    A.drop(columns=["log"]).to_pickle(Path(a.out) / "borders_albums.pkl")
    json.dump(out, open(Path(a.out) / "borders_places.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def hundred(v):
    """Shares as whole numbers that make 100"""
    v = 100 * np.asarray(v, float) / np.sum(v)
    n = np.floor(v).astype(int)
    for i in np.argsort(-(v - n), kind="stable")[:100 - n.sum()]:
        n[i] += 1
    return [int(x) for x in n]


TRACED = [("vox_high_share", "US-GB"), ("drums_pulse_clarity", "US-DE")]      # the two traits that the page follows through all years


def cmd_export(a):
    """borders.json: every band that has a place, with its albums and their three shares, and the tests"""
    at = Path(a.out)
    test, place = (json.load(open(at / f"borders_{x}.json", encoding="utf-8")) for x in ("test", "places"))
    A = pd.read_pickle(at / "borders_albums.pkl")
    A = A[A[THREE].notna().all(axis=1)].sort_values(["band", "band_id", "year", "title", "release_id"])
    on_map = {x["id"] for x in json.load(open(a.graph, encoding="utf-8"))["nodes"]} if a.graph else set()
    bands = []
    for _, g in A.groupby("band_id", sort=False):
        b = g.iloc[0]
        bands.append([b.site_id, b.band, int(b.since), b.country, b.family, int(b.site_id in on_map), [[r.title, int(r.year), *hundred([r.US, r.GB, r.DE])] for r in g.itertuples()]])
    known = A.groupby("band_id").agg(id=("site_id", "first"), band=("band", "first"), country=("country", "first"), listeners=("listeners", "max"))
    named = {}
    for key, q in test.pop("named").items():
        rows = [dict(measure=m, right=ahead, t=t) for m, _, _, _, t, *ahead in q["rows"]]
        named[key] = dict({k: v for k, v in q.items() if k != "rows"}, over=[r for r in rows if abs(r["t"]) >= q["luck"]], traced=[r for r in rows if (r["measure"], f"{q['one']}-{q['two']}") in TRACED])
    out = dict(generated=time.strftime("%Y-%m-%d"), rule=dict(test["rule"], known=KNOWN_LISTENERS), three=THREE, band_fields=["id", "name", "year", "country", "family", "on_map", "albums"], album_fields=["title", "year", *THREE], bands=bands,
               counts=dict(bands=len(bands), albums=int(len(A)), own=int(A["country"].isin(THREE).sum())), known=known[known["listeners"] >= KNOWN_LISTENERS].sort_values("listeners", ascending=False)["id"].tolist(), measures=dict(MEASURES), named=named, test=test, places=place)
    json.dump(out, open(Path(a.to) / "borders.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"EXPORT-DONE {len(bands):,} bands, {len(A):,} albums; borders.json {os.path.getsize(Path(a.to) / 'borders.json') // 1024} KB")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("test", "places"):
        t = sp.add_parser(name)
        t.add_argument("--pack", required=True)
        t.add_argument("--reference", default=str(HERE.parents[1] / "reference-data"))
        if name == "test":
            t.add_argument("--parts", required=True, help="parts.npz of `dream_band.py prep`")
            t.add_argument("--tracks", required=True, help="tracks.parquet of `dream_band.py prep`")
            t.add_argument("--stems", required=True, help="hc_stems.parquet: the descriptors of the separated instruments")
        t.add_argument("--out", required=True)
    t = sp.add_parser("export")
    t.add_argument("--out", required=True, help="the folder that `test` and `places` wrote")
    t.add_argument("--graph", default="")
    t.add_argument("--to", required=True)
    a = ap.parse_args()
    t0 = time.time()
    globals()["cmd_" + a.cmd](a)
    print(f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
