#!/usr/bin/env python3
"""Can AI recognise a band without its singer? The band of an album it has never heard, from the separated instruments.

  test     every album is held out once. The band is known from its other albums; the album is heard through its voice, guitars,
           bass and drums, alone and in every combination. Result: the place of the right band among all bands
  checks   is it the band, or only its style and its years? Does the voice leak into the other instruments? Do the results
           of a single band repeat when its albums are split into two halves that never meet?
  singers  bands known only from the albums with one singer and heard with another; the same distance in years without a
           change; does the voice lead to the singer's other band?
  export   fingerprints.json for the page
  pack     everything the other commands need in one small file, to run them on another computer (--pack <folder>)
Order for a new data set: test, checks, singers, export (after `prep` of dream_band.py, whose tables this script reads).

How an album is recognised: each instrument has a recogniser of its own, the measure of dream_band.py with all its directions.
A song is a direction, a band the mean of its known songs, an album the mean of its songs. The closeness to every band is
expressed in standard deviations over the bands; for a combination these values are added with fixed weights.
"""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, os.environ.get("MODEL_THREADS", "2"))
import numpy as np
import pandas as pd

import dream_band as db
from dream_band import unit

PARTS = ["vocals", "guitar", "bass", "drums"]
WHOLE = "overall"
WEIGHT = dict(vocals=1.05, guitar=0.81, bass=0.46, drums=0.53)      # learned on the other rounds, the same within 0.01 in all five
SHRINK, ALBUMS = 0.3, 1.0                                             # the measure's settings, chosen on two of the five rounds
ROUNDS = 5
MIN_KNOWN = 3                                                         # songs from which a band can be known
ALL, NO_SINGER, VOICE, RHYTHM = 15, 14, 1, 12                         # combinations as bits: voice 1, guitars 2, bass 4, drums 8
NAMES = {1: "voice", 2: "guitars", 4: "bass", 8: "drums", 12: "bass+drums", 14: "no singer", 15: "all four", 0: "whole recording"}


def members(mask):
    return [p for i, p in enumerate(PARTS) if mask >> i & 1]


# ---------------------------------------------------------------------------------------------- the data
class Data:
    """Songs with their band, record, year and measurements; `y` band, `key` album (records that share a song are one)."""


def read(args):
    d = Data()
    if args.pack:
        at = Path(args.pack)
        d.out = at
        d.t = pd.read_parquet(at / "tracks.parquet")
        z, use = np.load(at / "parts_int8.npz"), np.load(at / "use.npz")
        Z = {k: z[k].astype(np.float32) / 127 * z[k + "_top"] for k in z.files if not k.endswith("_top")}
        d.use = {p: use[p] for p in use.files}
        d.info = pd.read_parquet(at / "info.parquet").set_index("band_id")
        words = np.load(at / "descriptors.npz")
        d.singing = words["values"][:, list(words["columns"]).index("vox_presence")].astype(float)
        L = json.load(open(at / "lineups.json", encoding="utf-8"))
        d.name, d.who, d.people = L["name"], L["who"], {b: set(v) for b, v in L["people"].items()}
    else:
        d.out = db.ROOT / "fingerprints"
        d.out.mkdir(exist_ok=True)
        d.t, Z, d.use, d.info = db.load()
        hs = pd.read_parquet(db.DS / "hc_stems.parquet", columns=["vox_presence"])
        d.singing = hs["vox_presence"].reindex(d.t["tid"]).to_numpy(float)
        d.name, d.who, people = db.lineups(d.t)
        d.people = {b: set().union(*r.values()) for b, r in people.items()}
    d.singing = np.nan_to_num(d.singing)
    d.F = {p: db.features(p, Z) for p in PARTS + [WHOLE]}
    d.y, d.rel = d.t["band_id"].to_numpy(object), d.t["release_id"].to_numpy(object)
    d.year = d.t["year_fixed"].astype(int).to_numpy()
    d.ok = d.use[WHOLE]
    d.key = album_groups(d, unit(Z["overall_emb"]))
    d.fold = deal(d)
    return d


def plain(s):
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[\(\[].*?[\)\]]", " ", s)
    s = re.sub(r"^\s*\d{1,3}\s*[-_.)]+\s*", " ", s)
    return re.sub(r"[^\w]+", " ", s).strip()


def album_groups(d, X, same=0.93):
    """A band's records that share a song (its title, or nearly the same sound) or a name are one album: a song that is also on
    a compilation must not be known from there when the album is heard."""
    song = [plain(x) for x in d.t["title"]]
    album = [plain(x) for x in d.t["album_norm"]]
    up = {r: r for r in np.unique(d.rel)}

    def root(x):
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x
    here = np.where(d.ok)[0]
    for ix in d.t[d.ok].groupby("band_id").indices.values():
        ix = here[ix]
        if len(np.unique(d.rel[ix])) < 2:
            continue
        S = X[ix] @ X[ix].T
        for a in range(len(ix)):
            for c in range(a + 1, len(ix)):
                i, j = ix[a], ix[c]
                if d.rel[i] != d.rel[j] and (S[a, c] > same or (len(song[i]) > 2 and song[i] == song[j] and S[a, c] > 0.3)
                                             or (len(album[i]) > 2 and album[i] == album[j])):
                    up[root(d.rel[i])] = root(d.rel[j])
    return np.array([f"{b}|{root(r)}" for b, r in zip(d.y, d.rel)], object)


def deal(d, seed=0):
    """The round in which each album is heard: a band's albums in the order of their years, dealt in turn from a random start."""
    g = d.t[d.ok].assign(k=d.key[d.ok], yr=d.year[d.ok]).groupby(["band_id", "k"]).yr.min().reset_index().sort_values(["band_id", "yr", "k"])
    rng = np.random.default_rng(seed)
    start = {b: rng.integers(ROUNDS) for b in g["band_id"].unique()}
    of = dict(zip(g["k"], [(start[b] + i) % ROUNDS for b, i in zip(g["band_id"], g.groupby("band_id").cumcount())]))
    return np.array([of.get(k, -1) for k in d.key])


# ---------------------------------------------------------------------------------------------- the recogniser
def mean_by(V, use, keys, order):
    at = {k: i for i, k in enumerate(order)}
    i = np.array([at.get(k, -1) for k in keys])
    k = use & (i >= 0)
    M = np.zeros((len(order), V.shape[1]))
    np.add.at(M, i[k], V[k])
    return M, np.bincount(i[k], minlength=len(order))


def listen(d, known, heard, parts=PARTS, by_song=False):
    """Learn every band from the songs `known`, then hear the albums (or single songs) of `heard`. Returns the bands, the albums,
    which band is the right one, and for each part the closeness of each album to each band in standard deviations."""
    n = pd.Series(d.y[known]).value_counts()
    bands = np.array(sorted(b for b in n.index if n[b] >= MIN_KNOWN), object)
    at = {b: i for i, b in enumerate(bands)}
    if by_song:
        what = np.where(heard & np.isin(d.y, list(bands)))[0]
        own = np.array([at[b] for b in d.y[what]])
    else:
        what = np.array([k for k in pd.unique(d.key[heard]) if k.split("|", 1)[0] in at], object)
        own = np.array([at[k.split("|", 1)[0]] for k in what])
    Z = {}
    for p in parts:
        learn = known & d.use[p]
        X = d.F[p] - d.F[p][learn].mean(0)
        V = unit(X @ db.lda(X[learn], d.y[learn], X.shape[1], SHRINK, d.rel[learn], ALBUMS))
        B, nb = mean_by(V, learn, d.y, bands)
        if by_song:
            A, na = V[what], np.ones(len(what), int)
        else:
            A, na = mean_by(V, heard & d.use[p], d.key, what)
        S = unit(A) @ unit(B).T
        S[:, nb < 1] = np.nan
        S[na < 1] = np.nan
        if len(S):
            some = na > 0
            S[some] = (S[some] - np.nanmean(S[some], 1, keepdims=True)) / np.nanstd(S[some], 1, keepdims=True)
        Z[p] = S
    return bands, what, own, Z, n


def total(Z, mask):
    ps = members(mask) if mask else [WHOLE]
    return sum(np.nan_to_num(Z[p]) * (WEIGHT[p] if len(ps) > 1 else 1) for p in ps)


def places(Z, own, mask):
    """The place of the right band for each album; nothing where the only instrument asked for is not on it."""
    T = total(Z, mask)
    r = 1.0 + (T > T[np.arange(len(own)), own][:, None]).sum(1)
    ps = members(mask) if mask else [WHOLE]
    if len(ps) == 1:
        r[np.isnan(Z[ps[0]][np.arange(len(own)), own])] = np.nan
    return r, T.argmax(1)


def spread(x, groups, n=1000):
    """A share with its 95 % interval, whole bands resampled."""
    g = pd.factorize(pd.Series(groups))[0]
    s, c = np.bincount(g, weights=np.asarray(x, float)), np.bincount(g)
    ix = np.random.default_rng(0).integers(0, len(c), (n, len(c)))
    v = s[ix].sum(1) / c[ix].sum(1)
    return [round(float(np.mean(x)), 3), round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]


# ---------------------------------------------------------------------------------------------- the tests
def cmd_test(d, args):
    rows = []
    for f in range(ROUNDS):
        known, heard = d.ok & (d.fold != f), d.ok & (d.fold == f)
        bands, what, own, Z, n = listen(d, known, heard, PARTS + [WHOLE])
        r = pd.DataFrame(dict(key=what, band=bands[own], of=len(bands), known=n.reindex(bands[own]).to_numpy()))
        r["year"] = pd.Series(d.year[heard]).groupby(d.key[heard]).min().reindex(what).to_numpy()
        r["songs"] = pd.Series(d.key[heard]).value_counts().reindex(what).to_numpy()
        for m in range(16):
            r[f"p{m}"], top = places(Z, own, m)
            r[f"a{m}"] = bands[top]
        rows.append(r)
    D = pd.concat(rows, ignore_index=True)
    D.to_parquet(d.out / "albums.parquet")
    res = dict(albums=len(D), bands=int(D.band.nunique()), candidates=[int(D.of.min()), int(D.of.max())], songs=int(D.songs.median()), rows={})
    print(f"{len(D):,} albums of {res['bands']} bands, {res['candidates'][0]} to {res['candidates'][1]} candidates, {res['songs']} songs heard of an album (middle)")
    for m in range(16):
        x = D[f"p{m}"].fillna(9999)
        q = dict(first=spread(x == 1, D.band), ten=spread(x <= 10, D.band), middle=float(D[f"p{m}"].median()))
        res["rows"][m] = q
        print(f"  {'+'.join(members(m)) or 'whole recording':28s} first {q['first']}, among the first ten {q['ten']}, middle place {q['middle']:.0f}")
    json.dump(res, open(d.out / "test.json", "w"))


def logs(D, masks):
    return D[[f"p{m}" for m in masks]].apply(lambda c: np.log10(c.astype(float))).set_axis(list(masks), axis=1)


def best_part(L, rng, n=1000):
    """The instrument with the best (geometric) mean place, and in which share of resampled albums it stays the best."""
    M = L[[1, 2, 4, 8]].to_numpy()
    M = M[np.isfinite(M).all(1)]
    if len(M) < 3:
        return None, 0.0
    w = np.bincount(M[rng.integers(0, len(M), (n, len(M)))].mean(1).argmin(1), minlength=4) / n
    return PARTS[int(w.argmax())], float(w.max())


def is_sure(p, albums):
    """When a band's best part may be named: with these limits two separate halves of the albums agree in about four of five bands."""
    return (p >= 0.95 and albums >= 10) or (p >= 0.99 and albums >= 6)


def cmd_checks(d, args):
    res = {}
    masks = (1, 2, 4, 8, NO_SINGER, ALL)
    # 1. The right band against bands of the same style only, known from the same years: is it more than style and decade?
    fam, out = d.info["family"].to_dict(), defaultdict(list)
    for f in range(ROUNDS):
        known, heard = d.ok & (d.fold != f), d.ok & (d.fold == f)
        bands, what, own, Z, _ = listen(d, known, heard)
        year = pd.Series(d.year[heard]).groupby(d.key[heard]).min().reindex(what).to_numpy()
        at = {b: i for i, b in enumerate(bands)}
        bi, by = np.array([at.get(b, -1) for b in d.y[known]]), d.year[known]
        style = np.array([fam.get(b) for b in bands], object)
        peers = np.zeros((len(what), len(bands)), bool)
        for i, a in enumerate(year):
            peers[i, np.unique(bi[(np.abs(by - a) <= 5) & (bi >= 0)])] = True
        peers &= style[own][:, None] == style[None, :]
        peers[np.arange(len(what)), own] = True
        out["of"].append(peers.sum(1))
        out["band"].append(bands[own])
        for m in masks:
            T = total(Z, m)
            out[m].append(1 + ((T > T[np.arange(len(own)), own][:, None]) & peers).sum(1))
    out = {k: np.concatenate(v) for k, v in out.items()}
    enough = out["of"] >= 5
    res["style"] = dict(albums=int(enough.sum()), of=int(np.median(out["of"][enough])), luck=round(float(np.mean(1 / out["of"][enough])), 3),
                        first={m: spread(out[m][enough] == 1, out["band"][enough]) for m in masks})
    print("same style, same years:", res["style"])
    # 2. Songs without singing: if the voice leaked into the other tracks, the instruments of sung songs would do better
    rows = []
    for f in range(ROUNDS):
        bands, what, own, Z, _ = listen(d, d.ok & (d.fold != f), d.ok & (d.fold == f), by_song=True)
        rows.append(pd.DataFrame({"i": what, **{m: np.log10(places(Z, own, m)[0]) for m in (2, 4, 8, NO_SINGER)}}))
    S = pd.concat(rows).set_index("i")
    S["rel"], S["sing"], S["dur"] = d.rel[S.index], d.singing[S.index], d.t["dur"].astype(float).to_numpy()[S.index]
    S = S[S.dur > 150]
    a, b = S[S.sing < 0.02].groupby("rel").mean(), S[S.sing > 0.2].groupby("rel").mean()
    both = a.index.intersection(b.index)
    diff = (a.loc[both] - b.loc[both])[[2, 4, 8, NO_SINGER]]
    res["leak"] = dict(albums=len(both), difference={int(m): [round(float(diff[m].mean()), 2), round(float(1.96 * diff[m].std() / np.sqrt(len(both))), 2)] for m in diff})
    print("songs without singing minus sung songs of the same album, log10 of the place:", res["leak"])
    # 3. Wrong answers: how many name a band that shares a musician? Luck: the wrong answer to any other album, to one of the same
    # style, to one of the same style from within five years; never the album's own band, which a wrong answer cannot be
    D, res["mixups"] = pd.read_parquet(d.out / "albums.parquet"), {}
    order = sorted(set(D["band"]) | set(D[[f"a{m}" for m in (ALL, NO_SINGER, VOICE)]].to_numpy().ravel()))
    at, who = {x: i for i, x in enumerate(order)}, defaultdict(set, d.people)
    link = np.array([[x != y and not who[x].isdisjoint(who[y]) for y in order] for x in order])
    for m in (ALL, NO_SINGER, VOICE):
        q = D[D[f"p{m}"] > 1]
        a, b, yr = q["band"].map(at).to_numpy(), q[f"a{m}"].map(at).to_numpy(), q["year"].to_numpy(int)
        style = pd.factorize(np.array([str(fam.get(x)) for x in q["band"]]))[0]
        like, near = style[:, None] == style[None, :], np.abs(yr[:, None] - yr[None, :]) <= 5
        other = b[None, :] != a[:, None]

        def luck(may):
            n = (may & other).sum(1)
            return round(float(((link[a][:, b] & may).sum(1)[n > 0] / n[n > 0]).mean()), 4)
        res["mixups"][m] = dict(wrong=len(q), shared=int(link[a, b].sum()), share=spread(link[a, b], q["band"]), luck=luck(np.ones_like(like)),
                                luck_in_style=luck(like), luck_in_style_and_years=luck(like & near))
    print("wrong answers that name a band with a shared musician:", res["mixups"])
    # 4. Two halves of a band's albums that never meet: each half is learned and heard by itself
    g = d.t[d.ok].assign(k=d.key[d.ok], yr=d.year[d.ok]).groupby(["band_id", "k"]).yr.min().reset_index().sort_values(["band_id", "yr", "k"])
    g["n"] = g.groupby("band_id").k.transform("size")
    g = g[g.n >= 6].copy()
    flip = {b: r for b, r in zip(g.band_id.unique(), np.random.default_rng(1).integers(0, 2, g.band_id.nunique()))}
    g["half"] = [(i + flip[b]) % 2 for i, b in zip(g.groupby("band_id").cumcount(), g.band_id)]
    mine, half, H = np.isin(d.y, list(flip)), dict(zip(g.k, g.half)), []
    hv = np.array([half.get(k, -1) for k in d.key])
    for h in (0, 1):
        q = g[g.half == h].copy()
        q["third"] = q.groupby("band_id").cumcount() % 3
        for f in range(3):
            heard = d.ok & np.isin(d.key, list(q[q.third == f].k))
            bands, what, own, Z, _ = listen(d, d.ok & (~mine | (hv == h)) & ~heard, heard)
            H.append(pd.DataFrame({"band": bands[own], "half": h, **{m: np.log10(places(Z, own, m)[0]) for m in (1, 2, 4, 8, RHYTHM, NO_SINGER, ALL)}}))
    H = pd.concat(H)
    A, B = (H[H.half == h].groupby("band")[[1, 2, 4, 8, RHYTHM, NO_SINGER, ALL]].mean() for h in (0, 1))
    i = A.index.intersection(B.index)
    A, B = A.loc[i], B.loc[i]
    L, rng = logs(D, range(1, 16)).assign(band=D.band), np.random.default_rng(0)
    n = D.groupby("band").size()
    sure = pd.Series({b: is_sure(best_part(q, rng)[1], n[b]) for b, q in L[L.band.isin(i)].groupby("band")}).reindex(i).fillna(False).astype(bool)
    same = (A[[1, 2, 4, 8]].idxmin(axis=1) == B[[1, 2, 4, 8]].idxmin(axis=1))
    ten = n.reindex(i) >= 10

    def stand(a, b, top=15):
        """Where the first of one half stand in the other half: 0 is the top, 1 the bottom."""
        r = np.r_[b.rank(pct=True)[a.sort_values().index[:top]], a.rank(pct=True)[b.sort_values().index[:top]]]
        return [round(float(np.median(r)), 2), round(float(np.mean(r <= 1 / 3)), 2)]
    c = lambda a, b: round(float(np.corrcoef(a, b)[0, 1]), 2)
    res["halves"] = dict(
        bands=len(i), strength={int(m): c(A[m], B[m]) for m in A}, best_same=round(float(same.mean()), 2), sure=int(sure.sum()), sure_same=round(float(same[sure].mean()), 2),
        ten=int(ten.sum()), lists=dict(voice=stand((A[1] - A[NO_SINGER])[ten], (B[1] - B[NO_SINGER])[ten]), instruments=stand((A[NO_SINGER] - A[1])[ten], (B[NO_SINGER] - B[1])[ten]),
                                       rhythm=stand(A[RHYTHM][ten], B[RHYTHM][ten]), no_singer=stand(A[NO_SINGER][ten], B[NO_SINGER][ten])))
    print("two halves that never meet:", res["halves"])
    json.dump(res, open(d.out / "checks.json", "w"))


def only_singer(d):
    """The singer of each song where the line-ups name exactly one for its year."""
    sung = [[] for _ in range(len(d.t))]
    for p, roles in d.who.items():
        for rr in roles.get("vocals", {}).values():
            for i in rr:
                sung[i].append(p)
    return np.array([s[0] if len(s) == 1 else "" for s in sung], object)


GAPS = [(0, 2), (3, 5), (6, 10), (11, 99)]


def cmd_singers(d, args):
    masks, res = (1, 2, 4, 8, NO_SINGER, ALL), {}
    s1 = only_singer(d)
    ok = d.ok
    A = d.t[ok].assign(s=s1[ok], k=d.key[ok], yr=d.year[ok], v=d.use["vocals"][ok]).groupby("k").agg(
        band=("band_id", "first"), songs=("s", "size"), s=("s", lambda x: x.iloc[0] if x.nunique() == 1 else ""), yr=("yr", "min"), v=("v", "sum")).reset_index()
    A = A[(A.s != "") & (A.songs >= 2) & (A.v >= 2)]                        # albums on which one known singer is heard
    era = A.groupby(["band", "s"]).agg(albums=("k", "size"), songs=("songs", "sum"), a=("yr", "min"), z=("yr", "max")).reset_index()

    def hear(known, heard, span):
        bands, what, own, Z, _ = listen(d, known, heard)
        r = pd.DataFrame({"k": what, **{m: places(Z, own, m)[0] for m in masks}}).merge(A[["k", "band", "s", "yr"]], on="k")
        r["answer"] = [bands[j] for j in total(Z, ALL).argmax(1)[[list(what).index(k) for k in r.k]]] if len(r) else []
        r["gap"] = [max(0, a - span[b][1], span[b][0] - a) for a, b in zip(r.yr, r.band)]
        return r
    # 1. Bands with more than one singer: known only from the albums with the one who made most of them
    main = {}
    for b, q in era.groupby("band"):
        m = q.sort_values(["albums", "songs"], ascending=False).iloc[0]
        if len(q) > 1 and m.songs >= 6:
            main[b] = (m.s, (m.a, m.z))
    mine = np.array([b in main for b in d.y])
    with_main = np.array([b in main and main[b][0] == s for b, s in zip(d.y, s1)])
    known = ok & ~(mine & ~with_main)
    span = {b: v[1] for b, v in main.items()}
    N = hear(known, ok & mine & ~with_main, span)
    N = N[[s != main[b][0] for s, b in zip(N.s, N.band)]]
    same = pd.concat([hear(known & ~(mine & (d.fold == f)), ok & with_main & (d.fold == f), span) for f in range(ROUNDS)])
    # 2. Bands with one singer only, their career cut in two at a random place: the same distance in years, nobody new
    one = era.groupby("band").agg(n=("s", "nunique"), albums=("albums", "sum"))
    one, rng, out = one[(one.n == 1) & (one.albums >= 3)].index, np.random.default_rng(0), []
    for _ in range(4):
        hidden, span, hear_k = np.zeros(len(d.t), bool), {}, set()
        for b in one:
            q = A[A.band == b].sort_values("yr")
            cut, early = rng.integers(1, len(q)), rng.random() < 0.5
            keep, rest = (q.iloc[:cut], q.iloc[cut:]) if early else (q.iloc[cut:], q.iloc[:cut])
            hidden |= (d.y == b) & ~np.isin(d.key, keep.k.to_numpy(object))
            span[b] = (keep.yr.min(), keep.yr.max())
            hear_k |= set(rest.k)
        out.append(hear(ok & ~hidden, ok & hidden & np.isin(d.key, list(hear_k)), span))
    C = pd.concat(out)
    inside = lambda D, g: D[(D.gap >= g[0]) & (D.gap <= g[1])]
    mix = np.array([len(inside(N, g)) for g in GAPS]) / len(N)
    share = lambda D, m, top: float((D[m] <= top).mean())
    res["change"] = dict(bands=int(N.band.nunique()), albums=len(N), control_bands=int(C.band.nunique()), control_albums=len(C),
                         new={m: [round(share(N, m, top), 3) for top in (1, 10)] for m in masks},
                         same={m: [round(float(sum(w * share(inside(C, g), m, top) for w, g in zip(mix, GAPS))), 3) for top in (1, 10)] for m in masks})
    for m in masks:                                                          # the difference with its 95 % interval, bands resampled
        rng, v = np.random.default_rng(0), []
        gn, gc = {b: q for b, q in N.groupby("band")}, {b: q for b, q in C.groupby("band")}
        kn, kc = list(gn), list(gc)
        hn = np.array([[(gn[b][m] <= 10).sum(), len(gn[b])] for b in kn], float)
        hc = np.array([[[(inside(gc[b], g)[m] <= 10).sum(), len(inside(gc[b], g))] for g in GAPS] for b in kc], float)
        for _ in range(1000):
            a = hn[rng.integers(0, len(kn), len(kn))].sum(0)
            c = hc[rng.integers(0, len(kc), len(kc))].sum(0)
            v.append(a[0] / a[1] - (mix * c[:, 0] / np.maximum(c[:, 1], 1)).sum())
        res["change"].setdefault("difference", {})[m] = [round(res["change"]["new"][m][1] - res["change"]["same"][m][1], 3)] + [round(float(np.percentile(v, q)), 3) for q in (2.5, 97.5)]
    res["years"] = [dict(gap=g, albums=len(inside(C, g)), ten={m: spread(inside(C, g)[m] <= 10, inside(C, g).band) for m in masks}) for g in GAPS]
    print("after a change of singer:", json.dumps(res["change"]))
    for q in res["years"]:
        print("  same singer,", q["gap"], "years away:", q["albums"], "albums", {NAMES[m]: v for m, v in q["ten"].items()})
    names = d.t.groupby("band_id").band.first()
    N["singer"], N["main"] = N.s.map(d.name), N.band.map(lambda b: d.name[main[b][0]])
    same_n, same_mid = same.groupby("band").size(), same.groupby("band")[list(masks)].median()
    N["main_albums"] = N.band.map(era.set_index(["band", "s"]).albums.loc[[(b, m[0]) for b, m in main.items()]].droplevel(1))
    N.columns = [str(c) for c in N.columns]
    N.to_parquet(d.out / "after_the_singer.parquet")
    for (b, s), q in N.assign(name=N.band.map(names)).sort_values(["name", "yr"]).groupby(["name", "singer"], sort=False):
        if q.main_albums.iloc[0] >= 4:
            k = q.band.iloc[0]
            print(f"  {b}: known with {q.main.iloc[0]} ({int(q.main_albums.iloc[0])} albums; heard again without one of them: voice {same_mid[1].get(k, np.nan):.0f}, no singer {same_mid[14].get(k, np.nan):.0f}, all {same_mid[15].get(k, np.nan):.0f}), with {s}: "
                  + "; ".join(f"{d.t.album[d.key == r.k].iloc[0]} {r.yr} voice {r.v1:.0f} no singer {r.v14:.0f} all {r.v15:.0f}" for r in q.rename(columns={'1': 'v1', '14': 'v14', '15': 'v15'}).itertuples()))
    # 3. The same singer in another band: at what place is that band when an album of the first one is heard?
    people = defaultdict(lambda: defaultdict(set))
    for p, roles in d.who.items():
        for r in PARTS:
            for b in roles.get(r, {}):
                people[b][p].add(r)
    count, rows = pd.Series(d.key[ok]).value_counts(), []
    for f in range(ROUNDS):
        known, heard = ok & (d.fold != f), ok & (d.fold == f)
        bands, what, own, Z, _ = listen(d, known, heard)
        at, gi, kr = {b: i for i, b in enumerate(bands)}, {k: i for i, k in enumerate(what)}, np.where(known)[0]
        for p, roles in d.who.items():
            bs = {b: np.array(sorted(r), int) for b, r in roles.get("vocals", {}).items() if len(r)}
            for X in bs:
                sung = pd.Series(d.key[bs[X]]).value_counts()
                for Y in bs:
                    if X == Y or Y not in at or any(q != p and q in people[Y] for q in people[X]):
                        continue                                             # only pairs that share this singer and nobody else
                    if np.isin(kr[d.y[kr] == Y], bs[Y]).mean() < 0.6:
                        continue                                             # the other band is mostly known with this singer
                    for k, c in sung.items():
                        if k in gi and c >= 0.6 * count.get(k, 1e9):
                            row = dict(person=p, X=X, Y=Y)
                            for part in PARTS:
                                z = Z[part][gi[k]].copy()
                                z[at[X]] = np.nan
                                row[part] = 1 + np.nansum(z > z[at[Y]]) if np.isfinite(z[at[Y]]) else np.nan
                            rows.append(row)
    Q = pd.DataFrame(rows)
    pairs = Q.groupby(["person", "X", "Y"])[PARTS].median()
    v = Q.assign(person=Q.person)
    res["person"] = dict(albums=len(Q), pairs=len(pairs), singers=int(Q.person.nunique()), middle={p: float(Q[p].median()) for p in PARTS}, ten={p: spread(v[p] <= 10, v.person) for p in PARTS},
                         cases=[[d.name[p], names[x], names[y], round(float(r.vocals)), round(float(r.guitar))] for (p, x, y), r in pairs.sort_values("vocals").head(12).iterrows()])
    print("the singer's other band:", json.dumps(res["person"], ensure_ascii=False))
    json.dump(res, open(d.out / "singers.json", "w", encoding="utf-8"), ensure_ascii=False)


# ---------------------------------------------------------------------------------------------- what the page needs


def prints(d, bands, dims):
    """The numbers a print is drawn from: the band's mean on the first directions of each part, learned from all songs."""
    out = []
    for p in PARTS:
        use = d.use[p] & d.ok
        X = d.F[p] - d.F[p][use].mean(0)
        V = X @ db.lda(X[use], d.y[use], dims, SHRINK, d.rel[use], ALBUMS)
        M, n = mean_by(V / V[use].std(0), use, d.y, bands)
        out.append(M / np.maximum(n, 1)[:, None])
    return np.stack(out, 1)


def scaled(P, top=3.0):
    """Numbers as signed bytes on one scale for all bands (three standard deviations of the songs are 127), so that a band
    far from the average gets a print far from the average."""
    import base64
    return base64.b64encode(np.round(np.clip(P / top, -1, 1) * 127).astype(np.int8).tobytes()).decode()


def cmd_export(d, args):
    from album_titles import album_title, band_name as public
    D = pd.read_parquet(d.out / "albums.parquet").sort_values(["band", "year", "key"]).reset_index(drop=True)
    g = json.load(open(args.graph, encoding="utf-8")) if args.graph else {"nodes": []}
    on_map = {x["id"] for x in g["nodes"]}
    site, name = d.t.groupby("band_id").site_id.first(), d.t.groupby("band_id").band.first()
    tested = sorted(D.band.unique(), key=lambda b: site[b])
    rest = sorted(set(D[[f"a{m}" for m in range(1, 16)]].to_numpy().ravel()) - set(tested), key=lambda b: site[b])
    n_of = d.t[d.ok].groupby("band_id").size()
    order = tested + rest + sorted((b for b in n_of.index if b not in set(tested) | set(rest)), key=lambda b: site[b])
    at = {b: i for i, b in enumerate(order)}
    L, rng = logs(D, range(1, 16)).assign(band=D.band), np.random.default_rng(0)
    n = D.groupby("band").size()
    best = {b: best_part(q, rng) for b, q in L.groupby("band")}
    # an album is shown by its earliest record; a record with more songs of the sample first among those of one year
    ti = d.t[d.ok].assign(k=d.key[d.ok])
    ti = ti.groupby(["k", "release_id"]).agg(album=("album", "first"), band=("band", "first"), yr=("year_fixed", "min"), n=("album", "size")).reset_index()
    ti = ti.sort_values(["k", "yr", "n"], ascending=[True, True, False]).drop_duplicates("k").set_index("k")
    title = {k: album_title(r.album, r.band, int(r.yr)) for k, r in ti.iterrows()}
    albums = []
    for r in D.itertuples():
        pl = [getattr(r, f"p{m}") for m in range(1, 16)]
        albums.append([at[r.band], title[r.key], int(r.year), [0 if np.isnan(x) else int(x) for x in pl], [0 if x == 1 or np.isnan(x) else at[getattr(r, f"a{m}")] + 1 for m, x in zip(range(1, 16), pl)]])
    # the lists: bands with ten albums or more; the difference between voice and instruments must hold when the albums are resampled
    M, many = L.groupby("band").mean(), n[n >= 10].index
    gap, sure = {}, {}
    for b in many:
        q = L[L.band == b]
        x = (q[1] - q[NO_SINGER]).dropna().to_numpy()
        r = x[rng.integers(0, len(x), (1000, len(x)))].mean(1)
        gap[b], sure[b] = x.mean(), (np.percentile(r, 97.5) < 0, np.percentile(r, 2.5) > 0)
    named = lambda b, m: int((D[D.band == b][f"p{m}"] == 1).sum())
    row = lambda b, ms: [at[b], int(n[b])] + [v for m in ms for v in (round(float(10 ** M.at[b, m]), 1), named(b, m))]
    lists = dict(of=len(many), sure_voice=sum(int(v[0]) for v in sure.values()), sure_instruments=sum(int(v[1]) for v in sure.values()),
                 voice=[row(b, (1, NO_SINGER)) for b in sorted((b for b in many if sure[b][0]), key=lambda b: gap[b])[:12]],
                 instruments=[row(b, (1, NO_SINGER)) for b in sorted((b for b in many if sure[b][1]), key=lambda b: -gap[b])[:12]],
                 rhythm=[row(b, (RHYTHM, 4, 8)) for b in sorted(many, key=lambda b: M.at[b, RHYTHM])[:12]])
    P = prints(d, order[:len(tested)], args.dims)
    N = pd.read_parquet(d.out / "after_the_singer.parquet")
    N = N[N["1"].notna()].sort_values(["yr", "k"])
    # a change of singer: the band, the singer it is known with and from how many albums, the other singer, the albums with
    # that one (title, year, place by the voice, without it, by all four), and which of them is nearest in time to the known ones
    left = [[at[b], main, new, int(q.main_albums.iloc[0]), [[title[k], int(y), int(v), int(i), int(a)] for k, y, v, i, a in zip(q.k, q.yr, q["1"], q["14"], q["15"])], int(q.gap.to_numpy().argmin())]
            for (b, main, new), q in N.groupby(["band", "main", "singer"])]
    who = defaultdict(set, d.people)
    mix = [[i, m, at[r[f"a{m}"]], sorted(d.name.get(p, p) for p in who[r["band"]] & who[r[f"a{m}"]])] for m in (ALL, NO_SINGER, VOICE)
           for i, r in enumerate(D[["band", "p1", "p14", "p15", "a1", "a14", "a15"]].to_dict("records")) if r[f"p{m}"] > 1 and who[r["band"]] & who[r[f"a{m}"]]]
    read_json = lambda f: json.load(open(d.out / f, encoding="utf-8"))
    test, checks, singers = read_json("test.json"), read_json("checks.json"), read_json("singers.json")
    singers["person"]["cases"] = [[a, public(b), public(c), v, w] for a, b, c, v, w in singers["person"]["cases"]]
    out = dict(generated=time.strftime("%Y-%m-%d"), parts=PARTS, tested=len(tested), dims=args.dims,
               band_fields=["id", "name", "first_year", "country", "family", "on_map", "best", "sure"],
               bands=[[site[b], public(name[b]), int(d.info.at[b, "year"]), d.info.at[b, "country"], d.info.at[b, "family"], int(site[b] in on_map),
                       *(([PARTS.index(best[b][0]), int(is_sure(best[b][1], n[b]))] if best[b][0] else [-1, 0]) if b in best else [])] for b in order],
               prints=scaled(P), album_fields=["band", "title", "year", "places", "answers"], albums=albums,
               lists=lists, left=left, mixups=mix, test=test, checks=checks, singers=singers)
    f = Path(args.out or d.out) / "fingerprints.json"
    json.dump(out, open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    show = lambda q: "; ".join(f"{name[order[x[0]]]} {x[2:]} of {x[1]}" for x in q)
    for k in ("voice", "instruments", "rhythm"):
        print(f"{k}: {show(lists[k])}")
    print(f"a best part that is sure: {sum(1 for b in best if best[b][0] and is_sure(best[b][1], n[b]))} of {len(best)} bands,", {p: sum(1 for b in best if best[b][0] == p and is_sure(best[b][1], n[b])) for p in PARTS})
    print(f"EXPORT-DONE {len(tested)} bands heard, {len(rest)} more as answers, {len(order)} in all, {len(albums)} albums, {len(left)} changes of singer, {len(mix)} mix-ups with a shared musician; {os.path.getsize(f) / 1024:.0f} KB")


def cmd_pack(d, args):
    """The reduced measurements as bytes, the songs, the line-ups: enough to run the tests elsewhere."""
    at = Path(args.out or d.out / "pack")
    at.mkdir(parents=True, exist_ok=True)
    t, Z, use, info = db.load()
    z = {}
    for k, A in Z.items():
        top = np.maximum(np.abs(A).max(0), 1e-9)
        z[k], z[k + "_top"] = np.round(A / top * 127).astype(np.int8), top.astype(np.float32)
    np.savez_compressed(at / "parts_int8.npz", **z)
    np.savez_compressed(at / "use.npz", **{p: np.asarray(v, bool) for p, v in use.items()})
    for c in t.columns:
        if t[c].dtype == object:
            t[c] = t[c].astype(str)
    t.to_parquet(at / "tracks.parquet")
    info.reset_index().to_parquet(at / "info.parquet")
    np.savez_compressed(at / "descriptors.npz", columns=np.array(["vox_presence"]), values=d.singing[:, None].astype(np.float16))
    json.dump(dict(name=d.name, people={b: sorted(v) for b, v in d.people.items()}, who={p: {r: {b: sorted(int(i) for i in rr) for b, rr in q.items()} for r, q in rs.items()} for p, rs in d.who.items()}),
              open(at / "lineups.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("PACK-DONE", round(sum(f.stat().st_size for f in at.iterdir()) / 1e6, 1), "MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["test", "checks", "singers", "export", "pack"])
    ap.add_argument("--pack", default="", help="read a folder written by `pack` instead of the data set")
    ap.add_argument("--graph", default="", help="graph.json of the website, for the links to the band pages")
    ap.add_argument("--out", default="")
    ap.add_argument("--dims", type=int, default=16, help="numbers a print is drawn from")
    a = ap.parse_args()
    t0 = time.time()
    data = read(a)
    {"test": cmd_test, "checks": cmd_checks, "singers": cmd_singers, "export": cmd_export, "pack": cmd_pack}[a.cmd](data, a)
    print(f"{time.time() - t0:.0f} s", file=sys.stderr)
