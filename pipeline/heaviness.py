#!/usr/bin/env python3
"""The Science of Heaviness: what do the albums that are called heavier have that the others lack?

  test     the written judgments against the measurements: every measure alone, all together on bands left out, the pairs written down
           beforehand: heaviness_test.json in the folder of --out, and the albums with their scores (heaviness_albums.pkl)
  export   heaviness.json for the page: the albums with their dials and scores, the bands, the weights of the dials, and all tests
Everything runs from files: the pack of `essential.py pack`, the styles of `risk_penalty.py prep` (genres.npz in the pack's folder), both
windows of every track (`two_halves.py prep`: windows.npz) and the descriptors of the separated instruments (dataset/hc_stems.parquet).

Nobody was asked to rate anything here. The ground truth is what has been written: sentences in the English Wikipedia articles of albums
and bands that call an album heavier or softer than the one before it, or the heaviest of its band. Each was read by a person
(`statements_read.csv` in the folder `heaviness`). A judgment becomes pairs of albums of one band, the one called heavier first. A measure is
tested by asking in how many pairs the album called heavier has more of it; because "heavier" albums are mostly the later ones and
"softer" albums too, the two kinds are counted apart and averaged, and every measure is taken against the albums of its own years, so
that a measure that only grows with the years (loudness) scores 50. The model is a logistic regression on the differences of a pair, and
it is always tested on bands it has not seen.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, os.environ.get("MODEL_THREADS", "2"))
import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
HERE = Path(__file__).resolve().parent
MIN_SONGS = 4             # an album is measured from this many songs or more
MIN_STEMS = 2             # and its instruments from this many separated songs or more
PERIODS = [1960, 1974, 1979, 1984, 1989, 1994, 1999, 2004, 2009, 2014, 2019, 2100]     # "the albums of its years"
RIDGE = 1.0               # strength of the penalty of the model (chosen before any result was looked at: the usual value)
# The suspects: what the idea names as possible causes of heaviness, each with the measures that stand for it and the direction that
# the idea expects (+: more of it should be heavier). The first six are measured on the full recording and make the score; the last four
# are measured on the separated instruments, which not every album has, and are tested beside it.
DIALS = {
    "low":     ("m:band_sub +", "m:band_bass +", "m:low_centroid -", "m:low_note -"),
    "speed":   ("m:onset_rate +", "m:tempo +"),
    "dense":   ("m:contrast3 -", "m:flatness +"),
    "dark":    ("m:minor +", "m:rootmove01 +", "m:rootmove06 +", "m:key_clarity -"),
    "loud":    ("m:rms_db +", "m:crest -", "m:loud_range -"),
    "bright":  ("m:centroid +", "m:band_high +"),
    "guitars": ("gtr_level +", "gtr_low_note -", "gtr_trem_share +", "gtr_onset_rate +"),
    "bass":    ("bass_level +", "bass_pitch_low -"),
    "drums":   ("kick_rate +", "kick_fast_share +", "blast_index +"),
    "voice":   ("vox_pitched -", "vox_flatness +", "vox_pitch_med -"),
}
SCORE = ["low", "speed", "dense", "dark", "loud", "bright"]
# 33 pairs of one band's albums, the first of each said to be the heavier one: written down before the score of any album was looked at
KNOWN = [("metallica", "Master of Puppets", "Load"), ("metallica", "Ride the Lightning", "Reload"), ("judas-priest", "Painkiller", "Turbo"), ("megadeth", "Rust in Peace", "Risk"),
         ("kreator", "Pleasure to Kill", "Endorama"), ("celtic-frost", "To Mega Therion", "Cold Lake"), ("black-sabbath", "Master of Reality", "Technical Ecstasy"),
         ("black-sabbath", "Vol. 4", "Never Say Die!"), ("helloween", "Walls of Jericho", "Chameleon"), ("queensryche", "Operation: Mindcrime", "Hear in the Now Frontier"),
         ("paradise-lost", "Gothic", "One Second"), ("anathema", "Serenades", "Judgement"), ("opeth", "Deliverance", "Damnation"), ("opeth", "Blackwater Park", "Heritage"),
         ("ulver", "Nattens madrigal", "Perdition City"), ("scorpions", "Blackout", "Eye II Eye"), ("def-leppard", "High 'n' Dry", "Hysteria"),
         ("amorphis", "Tales from the Thousand Lakes", "Tuonela"), ("tiamat", "Clouds", "A Deeper Kind of Slumber"), ("entombed", "Left Hand Path", "Same Difference"),
         ("testament", "The Gathering", "The Ritual"), ("accept", "Restless and Wild", "Eat the Heat"), ("saxon", "Wheels of Steel", "Destiny"), ("rainbow", "Rising", "Bent Out of Shape"),
         ("deep-purple", "Deep Purple in Rock", "Slaves and Masters"), ("rush", "2112", "Power Windows"), ("my-dying-bride", "Turn Loose the Swans", "34.788%... Complete"),
         ("dark-tranquillity", "The Gallery", "Projector"), ("voivod", "Killing Technology", "Angel Rat"), ("therion", "Of Darkness", "Vovin"), ("moonspell", "Wolfheart", "Sin/Pecado"),
         ("the-gathering", "Always", "How to Measure a Planet?"), ("sentenced", "North From Here", "Crimson")]


def measures():
    """(name, dial, sign) of every measure, in the order of DIALS."""
    return [(m.split()[0], d, 1 if m.endswith("+") else -1) for d, ms in DIALS.items() for m in ms]


class Albums:
    """A: the studio albums of all bands in the order of each band's catalogue; Z: their measures, each against the albums of its own
    years, in spreads; raw: the same as measured."""

    def __init__(self, args):
        sys.path.insert(0, str(HERE))
        import essential as es
        from album_titles import SHOWN
        self.es, self.ref = es, Path(args.reference)
        t = pd.read_parquet(Path(args.pack) / "songs.parquet")
        info = pd.read_parquet(Path(args.pack) / "bands.parquet").set_index("band_id")
        t = t[~(t["namesake"].astype(bool) | t["is_cover"] | t["is_image"])].reset_index(drop=True)
        t["style"], t["country"] = t["band_id"].map(info["family"]), t["band_id"].map(info["country"])
        r = t.groupby("release_id").agg(band_id=("band_id", "first"), band=("band", "first"), site_id=("site_id", "first"), album=("album", "first"), album_norm=("album_norm", "first"),
                                        y=("year_fixed", "min"), n=("tid", "size"), style=("style", "first"), country=("country", "first")).reset_index()
        D = pd.read_csv(self.ref / "discographies.csv", dtype=str).fillna("")
        m = es.match(r, D)
        studio = lambda c: c is not None and c.primary_type == "Album" and not c.secondary_types and not re.search(r"\bdemo\b", c.title, re.I)
        r["rg"] = [c.release_group_id if studio(c) else "" for c in m]
        r["title"] = [SHOWN.get(c.title, c.title) if c is not None else "" for c in m]
        r["year"] = [int(c.y or y) if c is not None else 0 for c, y in zip(m, r["y"])]
        A = r[r["rg"] != ""].sort_values(["n", "release_id"], ascending=[False, True]).drop_duplicates("rg")
        A = A[A["n"] >= MIN_SONGS].reset_index(drop=True)
        t = t[t["release_id"].isin(A["release_id"])]
        who = t["release_id"].map(dict(zip(A["release_id"], A.index))).to_numpy()
        tids = t["tid"].to_numpy()
        z = np.load(args.windows)
        cols = [str(c) for c in z["cols"]]
        at = pd.Series(np.arange(len(z["tids"])), index=z["tids"].astype(str))
        mix = (z["w1"] + z["w2"]) / 2
        S = pd.read_parquet(args.stems)
        names = [m for m, _, _ in measures()]
        row = at.reindex(tids).to_numpy()
        ok = np.isfinite(row)
        T = {}
        for m in names:
            if m.startswith("m:"):
                x = np.full(len(tids), np.nan)
                x[ok] = mix[row[ok].astype(int), cols.index(m[2:])]
                T[m] = x
            else:
                T[m] = S[m].reindex(tids).to_numpy(float) if m in S.columns else np.full(len(tids), np.nan)
        T = pd.DataFrame(T)
        T["who"] = who
        g = T.groupby("who")
        raw = g[names].mean().reindex(np.arange(len(A)))
        n_mix = g["m:tempo"].count().reindex(np.arange(len(A))).fillna(0)
        n_stems = g["kick_rate"].count().reindex(np.arange(len(A))).fillna(0)
        for m in names:                                     # an instrument measured on one song only says little about an album
            raw.loc[(n_stems < MIN_STEMS) if not m.startswith("m:") else (n_mix < MIN_SONGS), m] = np.nan
        A["i"], A["songs"], A["separated"] = np.arange(len(A)), n_mix.to_numpy().astype(int), n_stems.to_numpy().astype(int)
        # the order of a band's albums: by the day of the first release, where MusicBrainz knows it
        day = D.drop_duplicates("release_group_id").set_index("release_group_id")["first_release_date"]
        A["day"] = [d if len(d) >= 7 else f"{y}-12-31" for d, y in zip(A["rg"].map(day).fillna(""), A["year"])]
        A = A.sort_values(["band_id", "day", "title"]).reset_index(drop=True)
        A["k"] = A.groupby("band_id").cumcount()
        A["albums"] = A.groupby("band_id")["i"].transform("size")
        # the real album before, by MusicBrainz: only if it is here too
        st = D[(D["primary_type"] == "Album") & (D["secondary_types"] == "") & ~D["title"].str.contains(r"\bdemo\b", case=False) & (D["year"] != "")].copy()
        st["d"] = [d if len(d) >= 7 else f"{y}-12-31" for d, y in zip(st["first_release_date"], st["year"])]
        st = st.sort_values(["band_id", "d"])
        before = dict(zip(st["release_group_id"], st.groupby("band_id")["release_group_id"].shift().fillna("")))
        here = dict(zip(A["rg"], A.index))
        A["prev"] = [here.get(before.get(r, ""), -1) if before.get(r, "") else -1 for r in A["rg"]]
        self.A, self.raw = A, raw.to_numpy()[A["i"].to_numpy()]
        self.names, self.dial, self.sign = names, [d for _, d, _ in measures()], np.array([s for _, _, s in measures()], float)
        # every measure against the albums of its years, in spreads (robust); no reading counts for more than four spreads
        per = pd.cut(A["year"], PERIODS, labels=False).to_numpy()
        self.Z = np.full_like(self.raw, np.nan)
        for j in range(self.raw.shape[1]):
            x = self.raw[:, j]
            d = x - pd.Series(x).groupby(per).transform("median").to_numpy()
            s = 1.4826 * np.nanmedian(np.abs(d - np.nanmedian(d)))
            self.Z[:, j] = np.clip(d / (s if s > 0 else 1.0), -4, 4)

    def find(self, band_id=None, site_id=None, title="", band=""):
        """The row of an album by its band and its title, as the collection or MusicBrainz writes it; -1 if it is not here."""
        A, p = self.A, self.es.plain
        q = A[A["band_id"] == band_id] if band_id else A[A["site_id"] == site_id]
        if band_id and not len(q) and band:
            q = A[A["band"].map(p) == p(band)]
        for col in ("title", "album"):
            hit = q[q[col].map(p) == p(title)]
            if len(hit):
                return int(hit.index[0])
        for col in ("title", "album"):
            hit = q[q[col].map(p).str.startswith(p(title))] if len(p(title)) >= 4 else q.iloc[:0]
            if len(hit) == 1:
                return int(hit.index[0])
        return -1

    def judged(self, path):
        """The written judgments as pairs (heavier, other, weight, band, kind, judgment): every judgment weighs one in all."""
        J = pd.read_csv(path, dtype=str).fillna("")
        A, pairs, lost = self.A, [], []
        for n, r in enumerate(J.itertuples()):
            a = self.find(band_id=getattr(r, "band_id", "") or "-", title=r.album, band=r.band)       # the band by its name
            if a < 0:
                lost.append((r.band, r.album, "not among the studio albums here"))
                continue
            band = A.at[a, "band_id"]
            mine = A.index[A["band_id"] == band].to_numpy()
            if r.verdict in ("heavier", "softer"):
                o = self.find(band_id=band, title=r.against) if r.against else int(A.at[a, "prev"])
                if o < 0:
                    lost.append((r.band, r.album, "the album before it is not here"))
                    continue
                others, up = [o], r.verdict == "heavier"
            else:
                others = [i for i in mine if i != a and (r.verdict == "heaviest" or A.at[i, "day"] < A.at[a, "day"])]
                up = True
                if not others:
                    lost.append((r.band, r.album, "no other album of the band is here"))
                    continue
            for o in others:
                pairs.append((a, o, 1.0 / len(others), band, r.verdict, n) if up else (o, a, 1.0 / len(others), band, r.verdict, n))
        P = pd.DataFrame(pairs, columns=["hi", "lo", "w", "band", "kind", "j"])
        P["later"] = (A["day"].to_numpy()[P["hi"]] > A["day"].to_numpy()[P["lo"]])
        return P, J, lost


def wmean(x, w):
    ok = np.isfinite(x)
    return float(np.sum(x[ok] * w[ok]) / np.sum(w[ok])) if ok.any() and np.sum(w[ok]) > 0 else np.nan


def balanced(right, P):
    """Of 100 pairs, in how many the album called heavier has more: pairs in which it is the later album and pairs in which it is the
    earlier one count the same, so a measure that only grows with the years gives 50."""
    w = P["w"].to_numpy()
    a, b = P["later"].to_numpy(), ~P["later"].to_numpy()
    return 100 * np.nanmean([wmean(right[a], w[a]), wmean(right[b], w[b])])


def boot(f, P, n=1000, seed=0):
    """Where 95 of 100 values lie when the bands are drawn again."""
    rng = np.random.default_rng(seed)
    bands = P["band"].unique()
    parts = {b: g for b, g in P.groupby("band")}
    v = []
    for _ in range(n):
        d = pd.concat([parts[b] for b in rng.choice(bands, len(bands))])
        v.append(f(d))
    v = np.array(v, float)
    return [round(float(np.nanpercentile(v, 2.5)), 1), round(float(np.nanpercentile(v, 97.5)), 1)]


def even(P):
    """The weight of every pair for the fit: as in the count, the pairs in which the album called heavier is the later one and those in
    which it is the earlier one weigh the same in all."""
    w, a = P["w"].to_numpy().astype(float).copy(), P["later"].to_numpy()
    for m in (a, ~a):
        if w[m].sum() > 0:
            w[m] *= 0.5 / w[m].sum()
    return w * len(w)


def fit(X, w, ridge=RIDGE, steps=200):
    """Logistic regression through the origin on the differences of the pairs (each pair also turned round), with a ridge penalty."""
    X = np.vstack([X, -X])
    y = np.r_[np.ones(len(X) // 2), np.zeros(len(X) // 2)]
    w = np.r_[w, w] / np.mean(w)
    b = np.zeros(X.shape[1])
    for _ in range(steps):                                  # Newton steps
        p = 1 / (1 + np.exp(-np.clip(X @ b, -30, 30)))
        g = X.T @ (w * (p - y)) + ridge * b
        H = (X * (w * p * (1 - p))[:, None]).T @ X + ridge * np.eye(len(b))
        step = np.linalg.solve(H, g)
        b -= step
        if np.abs(step).max() < 1e-8:
            break
    return b


class Model:
    """The dials of every album: the mean of a dial's measures, each turned the way the idea expects, against the albums of its years."""

    def __init__(self, W):
        self.W, self.dials = W, list(DIALS)
        self.D = np.full((len(W.Z), len(self.dials)), np.nan)
        for k, d in enumerate(self.dials):
            j = [i for i, x in enumerate(W.dial) if x == d]
            v = W.Z[:, j] * W.sign[j]
            n = np.isfinite(v).sum(1)
            self.D[:, k] = np.where(n > 0, np.nansum(v, 1) / np.maximum(n, 1), np.nan)
        self.at = [self.dials.index(d) for d in SCORE]

    def diffs(self, P, which=None):
        k = self.at if which is None else [self.dials.index(d) for d in which]
        X = self.D[P["hi"].to_numpy()][:, k] - self.D[P["lo"].to_numpy()][:, k]
        return X, np.isfinite(X).all(1)

    def held_out(self, P, which=None):
        """For every pair what a model says that never saw its band: the margin of the album called heavier over the other."""
        X, ok = self.diffs(P, which)
        out = np.full(len(P), np.nan)
        for b in P["band"].unique():
            te, tr = (P["band"] == b).to_numpy() & ok, (P["band"] != b).to_numpy() & ok
            if te.any() and tr.sum() >= 20:
                out[te] = X[te] @ fit(X[tr], even(P[tr]))
        return out


def cmd_test(args):
    W = Albums(args)
    A = W.A
    P, J, lost = W.judged(args.statements)
    P = P.reset_index(drop=True)
    M = Model(W)
    w = P["w"].to_numpy()
    res = dict(albums=int(len(A)), bands=int(A["band_id"].nunique()), with_instruments=int((A["separated"] >= MIN_STEMS).sum()),
               statements=dict(read=int(len(J)), used=int(P["j"].nunique()), bands=int(P["band"].nunique()), pairs=int(len(P)), kinds=P.drop_duplicates("j")["kind"].value_counts().to_dict(),
                               later=round(100 * wmean(P["later"].to_numpy().astype(float), w), 1), lost=[list(x) for x in lost]))
    print(f"studio albums {len(A):,} of {A['band_id'].nunique():,} bands, {res['with_instruments']:,} with separated instruments")
    print(f"judgments read {len(J)}, used {P['j'].nunique()} from {P['band'].nunique()} bands as {len(P)} pairs {res['statements']['kinds']}; the album called heavier is the later one in {res['statements']['later']} of 100")
    for x in lost:
        print("   left out:", *x)
    right = lambda v, Q: balanced(np.where(np.isfinite(v), (v > 0).astype(float), np.nan), Q)
    # ---- 1. every measure alone, turned the way the idea expects
    rows = []
    for j, (m, d, s) in enumerate(measures()):
        one = lambda Q, j=j, s=s: right((W.Z[Q["hi"].to_numpy(), j] - W.Z[Q["lo"].to_numpy(), j]) * s, Q)
        x = W.Z[P["hi"].to_numpy(), j] - W.Z[P["lo"].to_numpy(), j]
        rows.append(dict(measure=m, dial=d, sign=int(s), right=round(one(P), 1), range=boot(one, P, 500), judgments=int(P[np.isfinite(x)]["j"].nunique())))
    res["measures"] = rows
    print("\nevery measure alone (of 100 pairs, the album called heavier has more of it; 50 is luck):")
    for r in rows:
        print(f"  {r['dial']:8s} {r['measure']:16s} {'+' if r['sign'] > 0 else '-'}  {r['right']:5.1f}  ({r['range'][0]} to {r['range'][1]})  n {r['judgments']}")
    # ---- 2. the dials alone
    res["dials"] = []
    for k, d in enumerate(M.dials):
        one = lambda Q, k=k: right(M.D[Q["hi"].to_numpy(), k] - M.D[Q["lo"].to_numpy(), k], Q)
        x = M.D[P["hi"].to_numpy(), k] - M.D[P["lo"].to_numpy(), k]
        res["dials"].append(dict(dial=d, score=d in SCORE, right=round(one(P), 1), range=boot(one, P, 1000), judgments=int(P[np.isfinite(x)]["j"].nunique())))
    print("\nthe dials alone:")
    for r in res["dials"]:
        print(f"  {r['dial']:8s} {r['right']:5.1f}  ({r['range'][0]} to {r['range'][1]})  n {r['judgments']}")
    # ---- 3. the six dials of the full recording together, on bands the model has not seen
    marg = M.held_out(P)
    acc = lambda Q: right(marg[Q.index.to_numpy()], Q)
    kinds = {}
    for kind in ("heavier", "softer", "heaviest", "heaviest so far"):
        Q = P[P["kind"] == kind]
        v = marg[Q.index.to_numpy()]
        o = np.isfinite(v)
        kinds[kind.replace(" ", "_")] = dict(judgments=int(Q[o]["j"].nunique()), right=round(100 * wmean((v[o] > 0).astype(float), Q["w"].to_numpy()[o]), 1) if o.any() else None)
    # what a guess by the calendar gets: "the later album is the heavier one", counted the same way, is 50 by construction
    plain = 100 * wmean((marg > 0).astype(float)[np.isfinite(marg)], w[np.isfinite(marg)])
    res["model"] = dict(right=round(acc(P), 2), range=boot(acc, P, 1000), judgments=int(P[np.isfinite(marg)]["j"].nunique()), pairs=int(np.isfinite(marg).sum()), unbalanced=round(plain, 1),
                        later=res["statements"]["later"], by_kind=kinds)
    print(f"\nthe six dials of the full recording together, bands left out: {res['model']['right']} of 100 ({res['model']['range'][0]} to {res['model']['range'][1]}); "
          f"{res['model']['judgments']} judgments; all pairs alike {res['model']['unbalanced']}; by kind {kinds}")
    # do the instruments add anything? the same pairs, with and without them
    inst = [d for d in M.dials if d not in SCORE]
    Xa, oka = M.diffs(P, SCORE + inst)
    sub = P[oka]
    if len(sub) >= 30:
        m6, m10 = M.held_out(sub.reset_index(drop=True)), M.held_out(sub.reset_index(drop=True), SCORE + inst)
        S2 = sub.reset_index(drop=True)
        res["instruments"] = dict(judgments=int(S2["j"].nunique()), full_recording=round(right(m6, S2), 1), with_instruments=round(right(m10, S2), 1))
        print(f"on the {S2['j'].nunique()} judgments whose albums both have separated instruments: full recording {res['instruments']['full_recording']}, with the instruments {res['instruments']['with_instruments']}")
    X, ok = M.diffs(P)
    b = fit(X[ok], even(P[ok]))
    res["weights"] = {d: round(float(v), 3) for d, v in zip(SCORE, b)}
    res["model"]["seen"] = round(right(np.where(ok, X @ b, np.nan), P), 1)
    # every dial counts the same: nothing is taught, so nothing has to be left out
    plainly = (M.D[P["hi"].to_numpy()][:, M.at] - M.D[P["lo"].to_numpy()][:, M.at]).sum(1)
    flat = lambda Q: right(plainly[Q.index.to_numpy()], Q)
    ek = {}
    for kind in ("heavier", "softer", "heaviest", "heaviest so far"):
        Q = P[P["kind"] == kind]
        v = plainly[Q.index.to_numpy()]
        ek[kind.replace(" ", "_")] = dict(judgments=int(Q["j"].nunique()), right=round(100 * wmean((v > 0).astype(float), Q["w"].to_numpy()), 1))
    res["even"] = dict(right=round(flat(P), 2), range=boot(flat, P, 1000), judgments=int(P["j"].nunique()), by_kind=ek,
                       unbalanced=round(100 * wmean((plainly > 0).astype(float), w), 1))
    if len(sub) >= 30:
        k10 = [M.dials.index(d) for d in SCORE + inst]
        e6 = (M.D[S2["hi"].to_numpy()][:, M.at] - M.D[S2["lo"].to_numpy()][:, M.at]).sum(1)
        e10 = (M.D[S2["hi"].to_numpy()][:, k10] - M.D[S2["lo"].to_numpy()][:, k10]).sum(1)
        res["instruments"].update(even_full_recording=round(right(e6, S2), 1), even_with_instruments=round(right(e10, S2), 1))
    print("weights of the dials (for one spread of a dial):", res["weights"], "| on the judgments it has seen:", res["model"]["seen"], "\nall six the same, nothing taught:", res["even"], res.get("instruments"))
    # two roads? the speed dial alone, for the bands of slow styles and for the others
    slow = P["band"].map(A.drop_duplicates("band_id").set_index("band_id")["style"]).isin(["doom", "black"]).to_numpy()
    sp = M.D[P["hi"].to_numpy(), M.dials.index("speed")] - M.D[P["lo"].to_numpy(), M.dials.index("speed")]
    lw = M.D[P["hi"].to_numpy(), M.dials.index("low")] - M.D[P["lo"].to_numpy(), M.dials.index("low")]
    res["roads"] = {name: dict(judgments=int(P[m]["j"].nunique()), speed=round(right(sp[m], P[m]), 1), low=round(right(lw[m], P[m]), 1)) for name, m in (("doom_and_black", slow), ("the_others", ~slow))}
    print("speed and low end alone, by the band's style:", res["roads"])
    # ---- 4. the score of every album, against the albums of its years
    full = np.isfinite(M.D[:, M.at]).all(1)
    score = np.full(len(A), np.nan)
    score[full] = M.D[full][:, M.at].mean(1)                # all six count the same
    A["score"] = score
    A["pct"] = (pd.Series(score).rank(pct=True) * 100).round(1)
    for k, d in enumerate(M.dials):
        A["d_" + d] = M.D[:, k]
    res["scored"] = int(full.sum())
    # a judgment and the score: for the page, what the article says beside what the measurements say
    said = []
    for n, r in enumerate(J.itertuples()):
        Q = P[P["j"] == n]
        if not len(Q):
            continue
        a = int(Q["hi"].iloc[0]) if r.verdict != "softer" else int(Q["lo"].iloc[0])
        v = plainly[Q.index.to_numpy()]
        said.append(dict(j=n, band=A.at[a, "band"], id=A.at[a, "site_id"], rg=A.at[a, "rg"], title=A.at[a, "title"], year=int(A.at[a, "year"]), verdict=r.verdict, kind=r.kind, article=r.article, words=r.words,
                         agrees=None if not np.isfinite(v).any() else round(100 * wmean((v > 0).astype(float), Q["w"].to_numpy())), others=int(len(Q)),
                         against=A.at[int(Q["lo"].iloc[0]) if r.verdict == "heavier" else int(Q["hi"].iloc[0]), "title"] if r.verdict in ("heavier", "softer") else ""))
    res["said"] = said
    # ---- 5. the pairs written down beforehand: scored by a model that has not seen the band
    known = []
    for site, hi, lo in KNOWN:
        a, o = W.find(site_id=site, title=hi), W.find(site_id=site, title=lo)
        row = dict(id=site, heavier=hi, other=lo)
        if a < 0 or o < 0 or not (full[a] and full[o]):
            row["missing"] = True
        else:
            tr = (P["band"] != A.at[a, "band_id"]).to_numpy() & ok
            bb = fit(X[tr], even(P[tr]))                    # the taught weights, from the other bands
            row.update(band=A.at[a, "band"], heavier=A.at[a, "title"], other=A.at[o, "title"], years=[int(A.at[a, "year"]), int(A.at[o, "year"])], right=bool(score[a] > score[o]),
                       taught=bool(float(M.D[a, M.at] @ bb) > float(M.D[o, M.at] @ bb)), score=[round(float(score[a]), 2), round(float(score[o]), 2)])
        known.append(row)
    here = [r for r in known if not r.get("missing")]
    res["known"] = dict(asked=len(KNOWN), here=len(here), right=int(sum(r["right"] for r in here)), taught=int(sum(r["taught"] for r in here)), pairs=known)
    print(f"\npairs written down beforehand: {len(here)} of {len(KNOWN)} here, {res['known']['right']} right (with the taught weights {res['known']['taught']})")
    for r in known:
        print("  ", "MISSING" if r.get("missing") else ("ok " if r["right"] else "NO "), r.get("band", r["id"]), "|", r["heavier"], ">", r["other"], r.get("score", ""))
    # ---- 6. the styles: the middle of every dial (how a style is heavy), and the years
    sc = A[A["score"].notna()]
    res["styles"] = {s: dict(albums=int(len(g)), bands=int(g["band_id"].nunique()), pct=round(float(g["pct"].median()), 1),
                             **{d: (round(float(g["d_" + d].median()), 2) if g["d_" + d].notna().sum() >= 20 else None) for d in M.dials}) for s, g in sc.groupby("style")}
    print("\nthe middle of every dial by style (in spreads, against the albums of the same years):")
    for s_, v in sorted(res["styles"].items(), key=lambda kv: -kv[1]["pct"]):
        print(f"  {s_:7s} n {v['albums']:4d}  place {v['pct']:5.1f} |", "  ".join(f"{d} {v[d]:+.2f}" if v[d] is not None else f"{d} -" for d in M.dials))
    per = pd.cut(A["year"], PERIODS, labels=False)
    raw = pd.DataFrame(W.raw, columns=W.names)
    res["periods"] = dict(years=[[a + 1, b] for a, b in zip(PERIODS[:-1], PERIODS[1:])], albums=[int(v) for v in A.groupby(per).size()],
                          **{m: [round(float(v), 3) for v in raw[m].groupby(per.to_numpy()).median()] for m in ("m:rms_db", "m:crest", "m:onset_rate", "m:tempo", "m:low_centroid", "m:centroid", "m:band_bass")})
    out = Path(args.out or args.pack)
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "heaviness_test.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    A.to_pickle(out / "heaviness_albums.pkl")
    P.assign(ok=ok).to_pickle(out / "heaviness_pairs.pkl")
    print("TEST-DONE")


def cmd_export(args):
    """heaviness.json: the bands with two scored studio albums or more, every album with its six dials, the judgments as pairs, the tests."""
    at = Path(args.out or args.pack)
    test = json.load(open(at / "heaviness_test.json", encoding="utf-8"))
    A, P = pd.read_pickle(at / "heaviness_albums.pkl"), pd.read_pickle(at / "heaviness_pairs.pkl")
    info = pd.read_parquet(Path(args.pack) / "bands.parquet").set_index("band_id")
    on_map = {x["id"] for x in json.load(open(args.graph, encoding="utf-8"))["nodes"]} if args.graph else set()
    S = A[A["score"].notna()].copy()
    S = S[S.groupby("band_id")["i"].transform("size") >= 2]
    bands, albums, row = [], [], {}
    ten = lambda v: int(round(float(v) * 100))            # a dial in hundredths of a spread
    for b, g in S.sort_values(["band", "band_id", "day", "title"]).groupby("band_id", sort=False):
        r = g.iloc[0]
        bands.append([r["site_id"], r["band"], int(info.at[b, "year"]), r["country"] or "", r["style"], int(r["site_id"] in on_map), int(len(g))])
        for i, x in g.iterrows():
            row[i] = len(albums)
            albums.append([len(bands) - 1, x["title"], int(x["year"])] + [ten(x["d_" + d]) for d in SCORE])
    # the judgments: the album they are about, the words, and their pairs in the rows above
    said, pairs = [], []
    for q in test["said"]:
        hit = S.index[S["rg"] == q["rg"]]
        if not len(hit):
            continue
        said.append(dict(j=q["j"], album=row[int(hit[0])], verdict=q["verdict"], against=q["against"], words=q["words"], article=q["article"], kind=q["kind"], agrees=q["agrees"]))
    J = pd.read_csv(args.statements, dtype=str).fillna("")
    for n, g in P[P["ok"]].groupby("j"):
        if all(i in row for i in g["hi"]) and all(i in row for i in g["lo"]):
            for x in g.itertuples():
                pairs.append([int(n), row[x.hi], row[x.lo], round(float(x.w), 4), int(x.later)])
    keep = sorted({p[0] for p in pairs})
    again = {n: k for k, n in enumerate(keep)}
    pairs = [[again[p[0]]] + p[1:] for p in pairs]
    said = [dict(q, j=again[q["j"]]) for q in said if q["j"] in again]
    test.pop("said")
    # what the page's laboratory will count, from the rows as they are written here: all six the same, and the taught weights
    D = np.array([a[3:] for a in albums], float) / 100
    Q = pd.DataFrame(pairs, columns=["j", "hi", "lo", "w", "later"]).assign(later=lambda d: d["later"].astype(bool))
    count = lambda wts: round(balanced(((D[Q["hi"].to_numpy()] - D[Q["lo"].to_numpy()]) @ np.array(wts, float) > 0).astype(float), Q), 1)
    taught = [max(0.0, test["weights"][d]) for d in SCORE]
    def agree(wts):                                        # judgments of which more than half (by weight) comes out right
        v = ((D[Q["hi"].to_numpy()] - D[Q["lo"].to_numpy()]) @ np.array(wts, float) > 0) * Q["w"].to_numpy()
        return int((pd.Series(v).groupby(Q["j"].to_numpy()).sum() / Q.groupby("j")["w"].sum() > 0.5 + 1e-9).sum())     # exactly half is not more than half
    test["page"] = dict(agree=agree([1] * len(SCORE)), even=count([1] * len(SCORE)), taught=count(taught), alone={d: count([float(x == d) for x in SCORE]) for d in SCORE},
                        taught_weights=[int(round(100 * v / max(taught))) for v in taught])
    out = dict(generated=time.strftime("%Y-%m-%d"), rule=dict(min_songs=MIN_SONGS, min_separated=MIN_STEMS, score=SCORE, dials={d: [m.split()[0].replace("m:", "") + (" -" if m.endswith("-") else " +") for m in ms] for d, ms in DIALS.items()}),
               band_fields=["id", "name", "year", "country", "family", "on_map", "albums"], bands=bands, album_fields=["band", "title", "year"] + SCORE, albums=albums,
               said=said, pair_fields=["judgment", "heavier", "other", "weight", "later"], pairs=pairs, judgments=len(keep), test=test)
    to = Path(args.to or at)
    to.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(to / "heaviness.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("the page will count:", test["page"])
    print(f"EXPORT-DONE {len(bands):,} bands, {len(albums):,} albums, {len(said)} judgments shown, {len(keep)} in {len(pairs)} pairs; heaviness.json {os.path.getsize(to / 'heaviness.json') // 1024} KB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["test", "export"])
    ap.add_argument("--pack", default="", help="folder written by `essential.py pack`, with genres.npz of `risk_penalty.py prep`")
    ap.add_argument("--genres", default="", help="genres.npz, else the one in the pack's folder")
    ap.add_argument("--windows", default=str(ROOT / "two_halves" / "windows.npz"), help="both windows of every track, of `two_halves.py prep`")
    ap.add_argument("--stems", default=str(ROOT / "dataset" / "hc_stems.parquet"), help="the descriptors of the separated instruments")
    ap.add_argument("--statements", default=str(HERE.parent / "heaviness" / "statements_read.csv"), help="the judgments read by hand")
    ap.add_argument("--reference", default=str(HERE.parents[1] / "reference-data"), help="discographies.csv, album_listeners.csv")
    ap.add_argument("--graph", default="", help="export: the published graph.json, for the links to the band pages")
    ap.add_argument("--out", default="", help="folder for the results, else the pack's")
    ap.add_argument("--to", default="", help="export: folder for heaviness.json, else --out")
    args = ap.parse_args()
    {"test": cmd_test, "export": cmd_export}[args.cmd](args)
