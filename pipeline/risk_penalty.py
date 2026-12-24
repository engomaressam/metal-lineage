#!/usr/bin/env python3
"""The Risk Penalty: when a band leaves the sound of its first albums, do listeners follow?

  prep     the styles that the audio model hears in every track, the six strongest of 400, in one small file (risk/genres.npz)
  test     the tests of the measure and every figure of the page: risk_test.json in the folder of --out
  export   risk.json for the page: the bands with three studio albums or more, and every album with its numbers
Order for a new data set: `essential.py pack` and prep on the machine that holds dataset/, the rest anywhere from the pack and genres.npz.

An album's sound is its mix of styles: the audio model (Essentia's classifier of the 400 styles of Discogs) names the styles it hears in
each song, and the album is the mean of its songs. A band's early sound is the mean of its first two studio albums. From the third album
on, the jump is the distance between the album's mix and the early one (Hellinger: 0 the same mix, 1 nothing in common), and the step is
the distance from the album before. Listeners are those of ListenBrainz. What is usual for an album is worked out inside each band: its
own middle, the album's place in the catalogue and the years of its release are taken out, and what is left is compared with the jump.
The albums are those of `essential.py`: studio albums that MusicBrainz knows, of the eight styles, with three songs or more measured.
"""
import argparse
import json
import os
import re
import sys
import time
import types
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, os.environ.get("MODEL_THREADS", "2"))
import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
DS = ROOT / "dataset"
OUT = ROOT / "risk"
TOP = 6                   # styles kept for a track: the rest of the 400 is noise
EARLY = 2                 # albums that make the early sound
MIN_ALBUMS = 3            # a band is shown with this many studio albums or more
MODEL_ALBUMS, MODEL_LISTENERS = 4, 20       # listeners are compared inside bands with this many albums and this middle number of listeners
PLACES = 10               # the tenth album and all later ones are one place in the catalogue
PERIODS = [1960, 1979, 1984, 1989, 1994, 1999, 2004, 2009, 2014, 2019, 2100]
SINCE = [-1, 4, 7, 10, 15, 20, 30, 99]      # years since the first album
SCENE = 2                 # the sound of a style "at the time": albums of other bands up to this many years before and after
WITH, AGAINST = 0.2, -0.2  # the direction of a jump against the way its style moved: with the times above, against them below
FAR = 0.8                 # "far from the early sound": the fifth of the albums with the largest jumps
KNOWN_LISTENERS = 300     # the lists of albums name bands whose middle album has this many listeners or more
# 20 albums, written down before the result of any album was looked at (docs 11): 17 said to leave the band's sound, 3 said to stay
KNOWN = [("celtic-frost", "Cold Lake", 1), ("metallica", "Load", 1), ("metallica", "St. Anger", 1), ("megadeth", "Risk", 1), ("kreator", "Endorama", 1), ("helloween", "Chameleon", 1),
         ("judas-priest", "Turbo", 1), ("paradise-lost", "Host", 1), ("slayer", "Diabolus in Musica", 1), ("sepultura", "Roots", 1), ("bathory", "Hammerheart", 1),
         ("ulver", "Perdition City", 1), ("anathema", "Judgement", 1), ("black-sabbath", "Seventh Star", 1), ("iron-maiden", "The X Factor", 1), ("darkthrone", "A Blaze in the Northern Sky", 1),
         ("queensryche", "Hear in the Now Frontier", 1), ("motorhead", "1916", 0), ("ac-dc", "Black Ice", 0), ("running-wild", "Victory", 0)]


# ---------------------------------------------------------------------------------------------- the styles of every track
def cmd_prep(args):
    OUT.mkdir(exist_ok=True)
    if args.tids:                                                # before a model run: straight from the embedding stage
        want = open(args.tids, encoding="utf-8").read().split()
        files = sorted((ROOT / "features/effnet_mix").glob("part-*.npz"))
        have = {}
        for i, f in enumerate(files):                            # a track can appear twice after a restart: the last one counts
            for j, t in enumerate(np.load(f)["tids"].tolist()):
                have[t] = (i, j)
        tids = [t for t in want if t in have]
        at = pd.DataFrame([have[t] for t in tids], columns=["file", "row"])
        G = None
        for i, g in at.groupby("file"):
            a = np.load(files[i])["genre_discogs400"]
            if G is None:
                G = np.empty((len(tids), a.shape[1]), np.float32)
            G[g.index.values] = a[g["row"].values]
        names = json.load(open(ROOT / "features/effnet_mix/head_classes.json", encoding="utf-8"))["genre_discogs400"]
    else:
        tids = pd.read_parquet(DS / "tracks.parquet", columns=["tid"])["tid"].tolist()
        G = np.load(DS / "X_genre400.npy")
        names = json.load(open(DS / "genre400_classes.json", encoding="utf-8"))
    idx = np.argsort(-G, axis=1)[:, :TOP].astype(np.int16)
    val = np.round(np.clip(np.take_along_axis(G, idx.astype(np.int64), axis=1), 0, 1) * 255).astype(np.uint8)
    np.savez_compressed(OUT / "genres.npz", tids=np.array(tids), genre_at=idx, genre=val, names=np.array(names))
    print(f"PREP-DONE {len(tids):,} tracks, {len(names)} styles, {(OUT / 'genres.npz').stat().st_size / 1e6:.1f} MB")


# ---------------------------------------------------------------------------------------------- the albums and their numbers
hell = lambda a, b: np.sqrt(0.5 * ((a - b) ** 2).sum(-1))       # on the square roots of two mixes


class Albums:
    """A: one row an album, in the order of each band's catalogue; G: its mix of styles; S: the square roots of G."""

    def __init__(self, args):
        sys.path.insert(0, str(Path(__file__).parent))
        import essential as es
        self.es = es
        w = es.World(types.SimpleNamespace(pack=args.pack, reference=args.reference, out=args.out or args.pack))
        self.ref = Path(args.reference)
        z = np.load(args.genres or (Path(args.pack) / "genres.npz"))
        self.names = [str(x).split("---")[-1] for x in z["names"]]
        at = pd.Series(range(len(z["tids"])), index=z["tids"].astype(str))
        gi = at[pd.read_parquet(Path(args.pack) / "songs.parquet", columns=["tid"])["tid"].to_numpy()].to_numpy()
        self.g_at, self.g_w = z["genre_at"][gi], z["genre"][gi].astype(np.float32)
        self.rows, self.who, self.n = w.c_rows, w.c_who, len(w.A)
        self.G = self.mix()
        self.S = np.sqrt(self.G)
        A = w.A.reset_index().rename(columns={"index": "rg"})
        A["i"] = np.arange(len(A))
        A["site_id"] = A["band_id"].map(w.t.groupby("band_id").site_id.first())
        A["country"] = A["band_id"].map(w.info.country)
        A = A.sort_values(["band_id", "year", "title"]).reset_index(drop=True)
        g = A.groupby("band_id")
        A["k"], A["albums"], A["since"] = g.cumcount(), g.i.transform("size"), A["year"] - g.year.transform("min")
        jump, step = np.full(len(A), np.nan), np.full(len(A), np.nan)
        self.early, self.early_year = {}, {}
        for b, ix in A.groupby("band_id").indices.items():
            i = A["i"].to_numpy()[ix]
            step[ix[1:]] = hell(self.S[i[1:]], self.S[i[:-1]])
            if len(ix) >= MIN_ALBUMS:
                self.early[b], self.early_year[b] = self.S[i[:EARLY]].mean(0), int(round(A["year"].to_numpy()[ix[:EARLY]].mean()))
                jump[ix[EARLY:]] = hell(self.S[i[EARLY:]], self.early[b])
        A["jump"], A["step"] = jump, step
        A["gap"] = (A["year"] - g.year.shift()).where(A["k"] > 0)
        self.A = A
        self.listeners()
        self.times()

    def mix(self, pick=None):
        """The mix of styles of every album: the mean of its songs (of some of them, for the test of the two halves)."""
        r, wh = (self.rows, self.who) if pick is None else (self.rows[pick], self.who[pick])
        G = np.zeros((self.n, len(self.names)), np.float32)
        for k in range(self.g_at.shape[1]):
            np.add.at(G, (wh, self.g_at[r, k]), self.g_w[r, k])
        return G / np.maximum(G.sum(1, keepdims=True), 1e-9)

    def listeners(self, col="listeners"):
        """What is left of an album's listeners (log10) when the band's own middle, the place in the catalogue and the years of
        release are taken out, each in turn until nothing moves: `extra`. Only for bands with enough albums and listeners."""
        A = self.A
        if col != "listeners":
            A[col] = pd.read_csv(self.ref / "album_listeners.csv").set_index("release_group_id")[col].reindex(A["rg"]).fillna(0).to_numpy()
        ok = (A["albums"] >= MODEL_ALBUMS) & (A.groupby("band_id").listeners.transform("median") >= MODEL_LISTENERS)
        B = A[ok]
        ll = np.log10(B[col].clip(lower=0) + 1)
        place, period = B["k"].clip(upper=PLACES - 1), pd.cut(B["year"], PERIODS, labels=False)
        r = ll - ll.groupby(B["band_id"]).transform("mean")
        for _ in range(12):
            r = r - r.groupby(place).transform("mean")
            r = r - r.groupby(period).transform("mean")
            r = r - r.groupby(B["band_id"]).transform("mean")
        A["extra" if col == "listeners" else "extra_" + col] = r.reindex(A.index)
        if col == "listeners":
            self.by_place = (10 ** (ll - ll.groupby(B["band_id"]).transform("mean")).groupby(place).mean()).round(3).tolist()
            self.spread = float(10 ** r.std())

    def times(self):
        """Did the album move the way its style moved? The sound of the style around the album's year and around the band's first
        albums, from other bands only. `toward`: how much closer the album is to the style's sound of its time than the band's early
        sound is. `dir`: the cosine between the band's move and the style's move (1 with the times, -1 against them)."""
        A, S = self.A, self.S
        at = {k: A["i"].to_numpy()[ix] for k, ix in A.groupby(["style", "year"]).indices.items()}
        band = A.set_index("i")["band_id"]
        memo = {}

        def scene(style, year, b):
            if (style, year) not in memo:
                memo[(style, year)] = np.concatenate([at.get((style, y), np.array([], int)) for y in range(year - SCENE, year + SCENE + 1)])
            ix = memo[(style, year)]
            ix = ix[band[ix].to_numpy() != b]
            return S[ix].mean(0) if len(ix) >= 8 else None

        toward, way = np.full(len(A), np.nan), np.full(len(A), np.nan)
        for k, r in enumerate(A.itertuples()):
            if np.isnan(r.jump):
                continue
            now, then = scene(r.style, r.year, r.band_id), scene(r.style, self.early_year[r.band_id], r.band_id)
            if now is None or then is None:
                continue
            e, a = self.early[r.band_id], S[r.i]
            d, t = a - e, now - then
            toward[k], way[k] = hell(e, now) - hell(a, now), float(d @ t / (np.linalg.norm(d) * np.linalg.norm(t) + 1e-9))
        A["toward"], A["dir"] = toward, way

    def top(self, i, n=3):
        o = np.argsort(-self.G[i])[:n]
        return [[self.names[x], int(round(float(self.G[i, x]) * 100))] for x in o]


def auc(x, y):
    r = pd.Series(x).rank().to_numpy()
    n1 = int(y.sum())
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1)))


def within(d, x, y="extra"):
    """Inside each band: x and y against the band's own means."""
    return d[x] - d.groupby("band_id")[x].transform("mean"), d[y] - d.groupby("band_id")[y].transform("mean")


def slope(d, x="jump_at", y="extra"):
    a, b = within(d, x, y)
    return float(np.polyfit(a, b, 1)[0])


def boot(f, d, n=1000, seed=0):
    """Where 95 of 100 values lie when the bands are drawn again."""
    parts = [g for _, g in d.groupby("band_id")]
    rng = np.random.default_rng(seed)
    v = [f(pd.concat([parts[i] for i in rng.integers(0, len(parts), len(parts))], keys=range(len(parts))).reset_index(level=0).assign(band_id=lambda s: s["level_0"])) for _ in range(n)]
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]


def per_cent(s, by=0.2):
    """A slope in log10 of listeners for one whole unit of distance, as per cent more or fewer listeners for `by` of it."""
    return round((10 ** (by * s) - 1) * 100, 1)


def cmd_test(args):
    W = Albums(args)
    A, S, es = W.A, W.S, W.es
    res = dict(albums=int(len(A)), bands=int(A["band_id"].nunique()), shown_bands=int((A.groupby("band_id").size() >= MIN_ALBUMS).sum()),
               shown_albums=int((A["albums"] >= MIN_ALBUMS).sum()), jumps=int(A["jump"].notna().sum()), with_listeners=int((A["listeners"] > 0).sum()))
    # is the first album in the data the band's first studio album?
    D0 = pd.read_csv(W.ref / "discographies.csv", dtype=str).fillna("")
    D0 = D0[(D0["primary_type"] == "Album") & (D0["secondary_types"] == "")]
    real = pd.to_numeric(D0["year"], errors="coerce").groupby(D0["band_id"]).min()
    shown = A[(A["albums"] >= MIN_ALBUMS) & (A["k"] == 0)]
    res["first_album_here"] = int((shown["year"] <= shown["band_id"].map(real)).sum())
    # ---- 1. the measure
    j = A[A["jump"].notna()]
    rng = np.random.default_rng(0)
    other = []
    for _, ix in A.groupby("style").indices.items():
        a, b = rng.choice(ix, 4000), rng.choice(ix, 4000)
        ok = A["band_id"].to_numpy()[a] != A["band_id"].to_numpy()[b]
        other.append(hell(S[A["i"].to_numpy()[a[ok]]], S[A["i"].to_numpy()[b[ok]]]))
    halves = [np.sqrt(W.mix(np.arange(len(W.rows)) % 2 == h)) for h in (0, 1)]
    hj = [np.full(len(A), np.nan), np.full(len(A), np.nan)]
    for b, ix in A.groupby("band_id").indices.items():
        i = A["i"].to_numpy()[ix]
        if len(ix) >= MIN_ALBUMS:
            for h in (0, 1):
                hj[h][ix[EARLY:]] = hell(halves[h][i[EARLY:]], halves[h][i[:EARLY]].mean(0))
    ok = np.isfinite(hj[0]) & np.isfinite(hj[1])
    res["measure"] = dict(jump=round(float(j["jump"].median()), 3), step=round(float(A["step"].median()), 3), other_band=round(float(np.median(np.concatenate(other))), 3),
                          one_album=round(float(np.median(hell(halves[0], halves[1]))), 3), halves=round(float(np.corrcoef(hj[0][ok], hj[1][ok])[0, 1]), 3))
    # the styles that the users of Discogs give an album, against those of the band's first two
    D = pd.read_csv(W.ref / "discogs_masters.csv", dtype=str).fillna("")
    tags = {}
    for r in D.assign(k=D["title"].map(es.plain)).itertuples():
        tags.setdefault((r.band_id, r.k), set()).update(x.strip() for x in r.styles.split(";") if x.strip())
    A["tags"] = [tags.get((b, es.plain(t)), set()) for b, t in zip(A["band_id"], A["title"])]
    first = A[A["k"] < EARLY].groupby("band_id")["tags"].agg(lambda s: set().union(*s))
    new = np.array([len(a - first[b]) / len(a) if a and first.get(b) else np.nan for a, b in zip(A["tags"], A["band_id"])])
    m = A["jump"].notna().to_numpy() & np.isfinite(new)
    same, changed = m & (new == 0), m & (new == 1)
    low = {n.lower(): i for i, n in enumerate(W.names)}
    own, any_ = [], []
    for i, t in zip(A["i"], A["tags"]):
        ix = [low[x.lower()] for x in t if x.lower() in low]
        if ix:
            own.append(float(W.G[i, ix].sum())); any_.append(float(W.G[rng.integers(0, W.n), ix].sum()))
    res["discogs"] = dict(albums=int((A["tags"].map(len) > 0).sum()), same=int(same.sum()), changed=int(changed.sum()), auc=round(auc(A["jump"].to_numpy()[same | changed], changed[same | changed]), 3),
                          own=round(float(np.mean(own)), 3), other=round(float(np.mean(any_)), 3), compared=len(own))
    # ---- 2. how far bands move
    A["since_class"] = pd.cut(A["since"], SINCE, labels=False)
    res["drift"] = dict(years=[[a + 1, b] for a, b in zip(SINCE[:-1], SINCE[1:])], jump=[round(float(v), 3) for v in j.groupby(A["since_class"])["jump"].median()], albums=[int(v) for v in j.groupby(A["since_class"]).size()])
    near = A[A["step"].notna() & (A["gap"] <= 3)]
    per = pd.cut(near["year"], PERIODS, labels=False)
    res["periods"] = dict(years=[[a + 1, b] for a, b in zip(PERIODS[:-1], PERIODS[1:])], step=[round(float(v), 3) for v in near.groupby(per)["step"].median().reindex(range(len(PERIODS) - 1))],
                          albums=[int(v) for v in near.groupby(per).size().reindex(range(len(PERIODS) - 1)).fillna(0)])
    # ---- 3. the listeners
    M = A[A["extra"].notna()]
    J = M[M["jump"].notna()].copy()
    J["jump_at"] = J["jump"] - J.groupby(J["since_class"])["jump"].transform("mean")          # against albums as many years after the first
    s = slope(J)
    lo, hi = boot(slope, J)
    a, b = within(J, "jump_at")
    J["fifth"] = pd.qcut(a, 5, labels=False)
    J["m_in"] = b
    fifths = []
    for q in range(5):
        g = J[J["fifth"] == q]
        f = lambda d: float(d["m_in"].mean())
        l2, h2 = boot(f, g, 600)
        fifths.append(dict(jump=round(float(g["jump"].mean()), 3), times=round(10 ** f(g), 3), low=round(10 ** l2, 3), high=round(10 ** h2, 3), albums=int(len(g))))
    St = M[M["step"].notna()].copy()
    ss = slope(St, "step")
    slo, shi = boot(lambda d: slope(d, "step"), St)
    a2, b2 = within(St, "step")
    St["fifth"], St["m_in"] = pd.qcut(a2, 5, labels=False), b2
    step_fifths = []
    for q in range(5):
        g = St[St["fifth"] == q]
        f = lambda d: float(d["m_in"].mean())
        l2, h2 = boot(f, g, 600)
        step_fifths.append(dict(step=round(float(g["step"].mean()), 3), times=round(10 ** f(g), 3), low=round(10 ** l2, 3), high=round(10 ** h2, 3), albums=int(len(g))))
    both = J[J["step"].notna()]

    def beside(d):                                                # the step at the same jump: both in one fit
        x1, y1 = within(d, "jump_at")
        x2, _ = within(d, "step")
        return float(np.linalg.lstsq(np.c_[x1, x2], y1, rcond=None)[0][1])
    bl, bh = boot(beside, both, 600)
    res["listeners"] = dict(bands=int(M["band_id"].nunique()), albums=int(len(M)), by_place=W.by_place, spread=round(W.spread, 2),
                            jump=dict(albums=int(len(J)), bands=int(J["band_id"].nunique()), slope=round(s, 3), low=round(lo, 3), high=round(hi, 3), per_cent=[per_cent(s), per_cent(lo), per_cent(hi)],
                                      corr=round(float(np.corrcoef(a, b)[0, 1]), 3), fifths=fifths),
                            step=dict(albums=int(len(St)), slope=round(ss, 3), low=round(slo, 3), high=round(shi, 3), per_cent=[per_cent(ss), per_cent(slo), per_cent(shi)],
                                      corr=round(float(np.corrcoef(a2, b2)[0, 1]), 3), fifths=step_fifths, beside_jump=[per_cent(beside(both)), per_cent(bl), per_cent(bh)]))
    # the same in other ways: plays for listeners, a higher bar for the bands, the first five years as the early sound
    other_ways = {}
    W.listeners("listens")
    P = W.A[W.A["extra_listens"].notna() & W.A["jump"].notna()].copy()
    P["jump_at"] = P["jump"] - P.groupby(pd.cut(P["since"], SINCE, labels=False))["jump"].transform("mean")
    other_ways["plays"] = per_cent(slope(P, y="extra_listens"))
    big = J[J.groupby("band_id")["listeners"].transform("median") >= 200]
    other_ways["known_bands"] = [per_cent(slope(big)), int(big["band_id"].nunique())]
    raw = slope(J, "jump")
    other_ways["without_years"] = per_cent(raw)
    res["listeners"]["other_ways"] = other_ways
    # ---- 4. with the times or against them
    T = J[J["dir"].notna()]
    res["times"] = dict(albums=int(len(T)), toward=round(float((T["toward"] > 0).mean()) * 100, 1), with_=round(float((T["dir"] > WITH).mean()) * 100, 1), against=round(float((T["dir"] < AGAINST).mean()) * 100, 1),
                        middle=round(float(T["dir"].median()), 3))
    for name, d in (("with_listeners", T[T["dir"] > WITH]), ("other_listeners", T[T["dir"] <= WITH])):
        v = slope(d)
        l2, h2 = boot(slope, d, 600)
        res["times"][name] = dict(albums=int(len(d)), per_cent=[per_cent(v), per_cent(l2), per_cent(h2)])
    # ---- 5. albums far from the early sound: those that kept their listeners, and those that did not
    far = J[(J["jump"] >= J["jump"].quantile(FAR)) & (J.groupby("band_id")["listeners"].transform("median") >= KNOWN_LISTENERS)]
    row = lambda r: dict(id=r.site_id, band=r.band, title=r.title, year=int(r.year), jump=round(float(r.jump), 2), listeners=int(r.listeners), times=round(10 ** float(r.extra), 2), styles=W.top(r.i))
    res["far"] = dict(albums=int(len(far)), least=round(float(J["jump"].quantile(FAR)), 3), kept=[row(r) for r in far.sort_values("extra", ascending=False).head(12).itertuples()],
                      lost=[row(r) for r in far.sort_values("extra").head(12).itertuples()])
    # ---- 6. albums many know
    known, pct = [], j["jump"].rank(pct=True)
    for band, title, left in KNOWN:
        q = A[(A["site_id"] == band) & (A["title"].map(es.plain) == es.plain(title))]
        if not len(q):
            q = A[(A["site_id"] == band) & A["title"].map(es.plain).str.startswith(es.plain(title))]
        if len(q):
            r = q.iloc[0]
            known.append(dict(id=band, band=r["band"], title=r["title"], year=int(r["year"]), said="leaves" if left else "stays", place=int(r["k"]) + 1,
                              jump=None if np.isnan(r["jump"]) else round(float(r["jump"]), 2), rank=None if np.isnan(r["jump"]) else int(round(float(pct[q.index[0]]) * 100)),
                              step=None if np.isnan(r["step"]) else round(float(r["step"]), 2), listeners=int(r["listeners"]), times=None if np.isnan(r["extra"]) else round(10 ** float(r["extra"]), 2), styles=W.top(r["i"])))
        else:
            known.append(dict(id=band, title=title, said="leaves" if left else "stays", missing=True))
    res["known"] = known
    Path(args.out or args.pack).mkdir(parents=True, exist_ok=True)
    json.dump(res, open(Path(args.out or args.pack) / "risk_test.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    A.drop(columns=["tags"]).to_pickle(Path(args.out or args.pack) / "risk_albums.pkl")
    np.save(Path(args.out or args.pack) / "risk_mix.npy", W.G)
    json.dump(W.names, open(Path(args.out or args.pack) / "risk_names.json", "w", encoding="utf-8"))
    L, ms, dg = res["listeners"], res["measure"], res["discogs"]
    print(f"albums {res['albums']:,} of {res['bands']:,} bands; shown {res['shown_albums']:,} of {res['shown_bands']:,}; with a jump {res['jumps']:,}")
    print(f"measure: jump {ms['jump']}, step {ms['step']}, another band of the style {ms['other_band']}, two halves of one album {ms['one_album']}; halves agree {ms['halves']}")
    print(f"discogs: {dg['albums']:,} albums with styles; all styles new {dg['changed']} against none new {dg['same']}: {dg['auc']}; own styles {dg['own']} against {dg['other']} ({dg['compared']:,})")
    print(f"drift by years since the first album: {res['drift']['jump']} n {res['drift']['albums']}")
    print(f"steps by years of release (albums at most three years apart): {res['periods']['step']} n {res['periods']['albums']}")
    print(f"listeners: {L['albums']:,} albums of {L['bands']} bands; by place {L['by_place']}; spread x{L['spread']}")
    print(f"  jump: {L['jump']['albums']:,} albums of {L['jump']['bands']} bands, slope {L['jump']['slope']} ({L['jump']['low']} to {L['jump']['high']}), per 0.2: {L['jump']['per_cent']} %, corr {L['jump']['corr']}")
    print(f"  fifths: {[(f['jump'], f['times'], f['low'], f['high']) for f in L['jump']['fifths']]}")
    print(f"  step: {L['step']['albums']:,} albums, slope {L['step']['slope']} ({L['step']['low']} to {L['step']['high']}), per 0.2: {L['step']['per_cent']} %")
    print(f"  step fifths: {[(f['step'], f['times'], f['low'], f['high']) for f in L['step']['fifths']]}; beside the jump {L['step']['beside_jump']} %, corr {L['step']['corr']}")
    print(f"  other ways: {L['other_ways']}")
    print(f"times: {res['times']}")
    for k in ("kept", "lost"):
        print(k + ":", "; ".join(f"{r['band']}: {r['title']} ({r['year']}) {r['jump']} x{r['times']}" for r in res["far"][k]))
    for r in known:
        print("  " + (f"{r['band']}: {r['title']} ({r['year']}), album {r['place']}, said {r['said']}: jump {r['jump']} (rank {r['rank']}), step {r['step']}, x{r['times']} | {r['styles']}" if not r.get("missing") else f"not in the data: {r['id']} {r['title']}"))
    print("TEST-DONE")


# ---------------------------------------------------------------------------------------------- for the page
def cmd_export(args):
    at = Path(args.out or args.pack)
    A = pd.read_pickle(at / "risk_albums.pkl")
    G = np.load(at / "risk_mix.npy")
    names = json.load(open(at / "risk_names.json", encoding="utf-8"))
    test = json.load(open(at / "risk_test.json", encoding="utf-8"))
    on_map = {x["id"] for x in json.load(open(args.graph, encoding="utf-8"))["nodes"]} if args.graph else set()
    A = A[A["albums"] >= MIN_ALBUMS]
    used, bands, albums = {}, [], []
    num = lambda v, f=100: None if pd.isna(v) else int(round(float(v) * f))
    for b, g in A.groupby("band_id", sort=False):
        r = g.iloc[0]
        later = g[g["jump"].notna()]
        bands.append([r["site_id"], r["band"], int(g["year"].min()), r["country"], r["style"], int(r["site_id"] in on_map), int(len(g)), num(later["jump"].mean()), int(g["extra"].notna().any())])
        for x in g.itertuples():
            o = np.argsort(-G[x.i])[:3]
            mix = [[used.setdefault(names[k], len(used)), int(round(float(G[x.i, k]) * 100))] for k in o]
            albums.append([len(bands) - 1, x.title, int(x.year), num(x.jump), num(x.step), int(x.listeners), None if pd.isna(x.extra) else round(10 ** float(x.extra), 2), num(x.dir), mix])
    order = np.argsort([b[0] for b in bands])
    back = {int(o): k for k, o in enumerate(order)}
    out = dict(generated=time.strftime("%Y-%m-%d"), styles=sorted(used, key=used.get), rule=dict(early=EARLY, min_albums=MIN_ALBUMS, model_albums=MODEL_ALBUMS, model_listeners=MODEL_LISTENERS, with_=WITH, against=AGAINST),
               band_fields=["id", "name", "year", "country", "family", "on_map", "albums", "jump", "listeners"], bands=[bands[o] for o in order],
               album_fields=["band", "title", "year", "jump", "step", "listeners", "times", "dir", "styles"], albums=sorted(([back[a[0]]] + a[1:] for a in albums), key=lambda a: (a[0], a[2], a[1])), test=test)
    to = Path(args.to or at)
    to.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(to / "risk.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"EXPORT-DONE {len(bands):,} bands, {len(albums):,} albums, {len(used)} styles named; risk.json {(to / 'risk.json').stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prep", "test", "export"])
    ap.add_argument("--tids", default="", help="prep: a text file of track ids, for a machine without dataset/")
    ap.add_argument("--pack", default="", help="folder written by `essential.py pack`")
    ap.add_argument("--genres", default="", help="genres.npz of `prep`, else the one in the pack's folder")
    ap.add_argument("--reference", default=str(Path(__file__).resolve().parents[2] / "reference-data"), help="discographies.csv, album_listeners.csv, discogs_masters.csv")
    ap.add_argument("--graph", default="", help="export: the published graph.json, for the links to the band pages")
    ap.add_argument("--out", default="", help="folder for the results, else the pack's")
    ap.add_argument("--to", default="", help="export: folder for risk.json, else --out")
    args = ap.parse_args()
    globals()["cmd_" + args.cmd](args)
