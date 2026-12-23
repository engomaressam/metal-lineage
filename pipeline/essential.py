#!/usr/bin/env python3
"""How few albums cover all of metal? The Minimum Essential Metal Collection.

  pack        the measurements of every song in one small file, to run the other commands on another computer (--pack <folder>)
  listeners   how many people have listened to each album (ListenBrainz): decides between albums that add nearly the same
  test        --only alike|curves|samples|bands|limits|measure|alone, or all of them one after another: test_<name>.json
  map         places for the songs in two dimensions: map.npy
  export      essential.json, and in essential/ one file per ear with the songs that every album covers, for the page
Order for a new data set: pack, listeners, then test and map (side by side if the computer has room), export.

A song counts as covered when an album on the shelf holds a song so close to it that the two could be from one album: as close as two
songs of one album usually are, the middle value of all such pairs in the style of the song that is asked for. (One limit for all styles
would not mean the same everywhere: the collection holds far more heavy metal than death metal, so the measure tells heavy metal songs
apart better, and two death metal songs always look closer.) How strict "alike" is decides every percentage, so there are three ears:
loose, middle and fine, the values that a quarter, a half and three quarters of the pairs of one album stay below.
Songs to be covered: 400 of each of eight styles, taken as evenly from the bands as their number of songs allows, so that a style counts
the same however many albums of it the collection holds. Albums that can be chosen: studio albums that MusicBrainz knows.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, os.environ.get("MODEL_THREADS", "2"))
import numpy as np
import pandas as pd

import dream_band as db
from dream_band import unit

STYLES = ["proto", "heavy", "doom", "thrash", "power", "prog", "death", "black"]
PARTS = ["HEAVY", "DOOM", "THRASH", "POWER", "BLACK"]      # the parts of the collection that hold metal
DIMS, SHRINK, ALBUMS = 24, 0.4, 1.0        # the measure: best on listeners' lists and on style folders at every strictness (8 to 48 tried)
EARS = dict(loose=25, middle=50, fine=75)  # per cent of the pairs of songs of one album that are less alike than the limit
SONGS, SEED = 400, 10                      # songs of each style that have to be covered
SHORTEST = 90                              # seconds: nobody misses an intro
VARIANT = r"\b(?:live|demo|version|mix|edit|bonus|unreleased|rehearsal|acoustic)\b.*[\)\]]|\bdemo\b|bonus track|\bversion$"      # another recording of a song
TIE = 7, 10                                # albums that add at least 7/10 of the most are a near tie: the best known one is taken
W_SONG, W_BAND = 2, 5                      # history: a band whose named forebear joins the shelf counts as two and a half songs
HIDDEN = 100                               # listeners: an album with fewer is hidden
LONGEST = 250
KINDS = ["essential", "any", "hidden"]


# ---------------------------------------------------------------------------------------------- the data
def as_bytes(A):
    """Columns as signed bytes, each on its own scale; the scales go with them."""
    top = np.maximum(np.abs(A).max(0), 1e-9)
    return np.round(A / top * 127).astype(np.int8), top.astype(np.float32)


def cmd_pack(args):
    from sklearn.decomposition import PCA
    from export_site import identities
    at = Path(args.out)
    at.mkdir(parents=True, exist_ok=True)
    t = pd.read_parquet(db.DS / "tracks.parquet")
    b = pd.read_parquet(db.DS / "bands.parquet").reset_index(drop=True)
    fam, names, ids, canon = identities(b)
    c = np.array(canon)[pd.Series(range(len(b)), index=b["band_id"])[t["band_id"]].values]
    since = b["first_year"].astype(int).to_numpy()
    t["namesake"] = since[pd.Series(range(len(b)), index=b["band_id"])[t["band_id"]].values] < since[c] - 2
    t["band_id"], t["site_id"], t["band"] = b["band_id"].to_numpy()[c], np.array(ids, object)[c], np.array(names, object)[c]
    info = pd.DataFrame(dict(band_id=b["band_id"], family=fam, year=b["first_year"].astype(int), country=b["mb_country"].fillna("")))
    save = {}
    for name in ("style", "artist"):
        X = np.load(db.DS / f"X_{name}.npy", mmap_mode="r")
        if name == "style":
            rows = np.where(np.isfinite(X[:, 0]))[0]
        X = db.standard(np.asarray(X[rows]))
        p = PCA(n_components=160, svd_solver="randomized", random_state=0).fit(X[::3])
        save[f"{name}_emb"], save[f"{name}_emb_top"] = as_bytes(p.transform(X))
        print(f"{name}: variance kept {p.explained_variance_ratio_.sum():.3f}", flush=True)
        del X
    D = pd.read_parquet(db.DS / "hc_mix.parquet")
    save["desc"], save["desc_top"] = as_bytes(db.standard(D.iloc[rows].to_numpy(np.float32)))
    del D
    np.savez_compressed(at / "songs.npz", **save)
    t = t.iloc[rows].reset_index(drop=True).drop(columns=["md5"], errors="ignore")
    for k in t.columns:
        if t[k].dtype == object:
            t[k] = t[k].astype(str)
    t.to_parquet(at / "songs.parquet")
    info.to_parquet(at / "bands.parquet")
    print(f"PACK-DONE {len(t):,} songs, {t.release_id.nunique():,} records, {t.band_id.nunique():,} bands, {sum(f.stat().st_size for f in at.iterdir()) / 1e6:.1f} MB")


def plain(x):
    x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    x = re.sub(r"[\(\[].*?[\)\]]", " ", x)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", x).split())


def match(r, D):
    """The MusicBrainz entry of every record: the same title, or nearly the same title from the same time."""
    from album_titles import AT_MUSICBRAINZ, NOT_AN_ALBUM, RELEASED_LATER
    D = D.assign(k=D.title.map(plain), y=pd.to_numeric(D.year, errors="coerce").fillna(0).astype(int))
    per = {b: list(g.itertuples()) for b, g in D.groupby("band_id")}
    kind = {"Album": 0, "EP": 1, "Single": 2}
    off = lambda c, y: abs(c.y - y) if c.y else 0
    out = []
    for x in r.itertuples():
        mine, own = per.get(x.band_id, []), re.escape(plain(x.band))
        hand = AT_MUSICBRAINZ.get((x.band, x.album))
        got = [c for c in mine if hand and c.title == hand]
        for k in () if got or (x.band, x.album) in NOT_AN_ALBUM else {plain(x.album), plain(x.album_norm)} - {""}:
            got += [c for c in mine if c.k == k]
        later = (x.band, x.album) in RELEASED_LATER
        got = [c for c in got if off(c, x.y) <= 3 or later]
        if got:
            out.append(min(got, key=lambda c: (kind.get(c.primary_type, 3), bool(c.secondary_types), off(c, x.y)))); continue
        a = re.sub(rf"^{own}\s+", "", plain(x.album)) if own else plain(x.album)
        best = (0, None)
        if len(a) > 1 and (x.band, x.album) not in NOT_AN_ALBUM and not re.search(r"bootleg|\bdemos?\b|\blive\b|single", x.album, re.I):
            for c in mine:
                if c.primary_type in ("Album", "EP") and c.y and off(c, x.y) <= 2:
                    k = (re.sub(rf"^{own}\s+", "", c.k) if own else c.k) or c.k
                    v = SequenceMatcher(None, a, k).ratio()
                    if min(len(a), len(k)) >= 5 and (f" {a} " in f" {k} " or f" {k} " in f" {a} "):
                        v = max(v, 0.9)
                    best = max(best, (v - 0.02 * off(c, x.y), c), key=lambda q: q[0])
        out.append(best[1] if best[0] >= 0.78 else None)
    return out


class World:
    """t songs of the eight styles with their place on the unit sphere V; A albums that can be chosen, q songs to be covered."""

    def __init__(self, args, seed=SEED):
        from album_titles import SHOWN
        from song_titles import song_title
        self.pack, self.ref = Path(args.pack), Path(args.reference)
        self.out = Path(args.out or args.pack)
        t = pd.read_parquet(self.pack / "songs.parquet")
        z = np.load(self.pack / "songs.npz")
        X = np.hstack([(lambda A: A / A.std())(z[k].astype(np.float32) / 127 * z[k + "_top"]) for k in ("style_emb", "artist_emb", "desc")]).astype(np.float64)
        info = pd.read_parquet(self.pack / "bands.parquet").set_index("band_id")
        ok = ~(t.namesake.astype(bool) | t.is_cover).to_numpy()
        self.X, self.y, self.rel, self.ok = X - X[ok].mean(0), t.band_id.to_numpy(object), t.release_id.to_numpy(object), ok
        L = db.lda(self.X[ok], self.y[ok], DIMS, SHRINK, self.rel[ok], ALBUMS)
        self.V = unit(self.X @ L).astype(np.float32)
        t["style"], t["country"], t["row"] = t.band_id.map(info.family), t.band_id.map(info.country), np.arange(len(t))
        t = t[ok & t.category.isin(PARTS).to_numpy() & t["style"].isin(STYLES).to_numpy()].reset_index(drop=True)
        # the albums
        r = t.groupby("release_id").agg(band_id=("band_id", "first"), band=("band", "first"), album=("album", "first"), album_norm=("album_norm", "first"), y=("year_fixed", "min"), n=("row", "size"), style=("style", "first")).reset_index()
        D = pd.read_csv(self.ref / "discographies.csv", dtype=str).fillna("")
        m = match(r, D)
        studio = lambda c: c is not None and c.primary_type == "Album" and not c.secondary_types and not re.search(r"\bdemo\b", c.title, re.I)
        r["rg"] = [c.release_group_id if studio(c) else "" for c in m]
        r["title"] = [SHOWN.get(c.title, c.title) if c is not None else "" for c in m]
        r["year"] = [int(c.y or y) if c is not None else 0 for c, y in zip(m, r.y)]
        self.records, self.matched = len(r), sum(c is not None for c in m)
        t["rg"] = t.release_id.map(dict(zip(r.release_id, r.rg)))
        n = t[t.rg != ""].groupby("rg").size()
        A = r[r.rg != ""].sort_values(["n", "release_id"], ascending=[False, True]).drop_duplicates("rg").set_index("rg").sort_values(["band", "year", "title"])
        A = A[n.reindex(A.index) >= 3].assign(songs=n)
        heard = pd.read_csv(self.ref / "album_listeners.csv").set_index("release_group_id").listeners
        self.A = A.assign(listeners=heard.reindex(A.index).fillna(0).astype(int))
        self.t, self.info, self.li = t, info, self.A.listeners.to_numpy()
        self.c_rows, self.c_who = (lambda c: (c.row.to_numpy(), c.rg.map({g: i for i, g in enumerate(self.A.index)}).to_numpy()))(t[t.rg.isin(self.A.index)])
        t["name"] = [song_title(a, b, c) for a, b, c in zip(t.title, t.band, t.album)]
        self.may_be_asked = t[(t.dur >= SHORTEST) & (t["name"] != "") & ~t["name"].str.contains(VARIANT, case=False)]
        # the documented influences between bands of the eight styles
        E = pd.read_csv(self.ref / "influence_edges.csv", dtype=str)
        have = set(t.band_id)
        E = E[(E.strong == "True") & E.source_id.isin(have) & E.target_id.isin(have)]
        self.targets = np.array(sorted(set(E.target_id)))
        at = {b: i for i, b in enumerate(self.targets)}
        self.named = {b: sorted(at[x] for x in g) for b, g in E.groupby("source_id").target_id}
        self.H = np.zeros((len(self.A), len(self.targets)), bool)
        for i, b in enumerate(self.A.band_id):
            self.H[i, self.named.get(b, [])] = True
        self.limits = self.closeness()
        self.q = self.draw(seed)

    def draw(self, seed, n=SONGS, only=None):
        """n songs of each style: every band gives the same number, or all it has; which of its songs is chance."""
        rng, out = np.random.default_rng(seed), []
        s = self.may_be_asked if only is None else self.may_be_asked[self.may_be_asked.band_id.isin(only)]
        for f in STYLES:
            parts = [rng.permutation(g.row.to_numpy()) for _, g in s[s["style"] == f].groupby("band_id")]
            take, depth = [], 0
            while len(take) < n and any(len(p) > depth for p in parts):
                layer = [p[depth] for p in parts if len(p) > depth]
                take += layer if len(take) + len(layer) <= n else list(rng.permutation(layer)[:n - len(take)])
                depth += 1
            out += sorted(take)
        return np.array(out)

    def closeness(self, V=None, only=None):
        """The limits: how close two songs of one record are, for each style and each ear. Every record counts once."""
        V, out = self.V if V is None else V, {k: {} for k in EARS}
        for z, t in (self.t if only is None else self.t[self.t.band_id.isin(only)]).groupby("style"):
            v, w = [], []
            for _, g in t.groupby("release_id").row:
                if len(g) > 1:
                    G = V[g] @ V[g].T
                    v.append(G[np.triu_indices(len(g), 1)]); w.append(np.full(len(v[-1]), 1 / len(v[-1])))
            v, w = np.concatenate(v), np.concatenate(w)
            o = np.argsort(v); c = np.cumsum(w[o]) / w.sum()
            for k, p in EARS.items():
                out[k][z] = float(v[o][np.searchsorted(c, p / 100)])
        return out

    def covers(self, songs, ear="middle", V=None, limits=None, block=1500):
        """albums x songs: true where one song of the album is alike."""
        V, o = self.V if V is None else V, np.argsort(self.c_who, kind="stable")
        starts, A, B = np.searchsorted(self.c_who[o], np.arange(len(self.A))), V[self.c_rows[o]], V[songs]
        lim = np.array([(limits or self.limits)[ear][z] for z in self.style_of(songs)], np.float32)
        out = np.zeros((len(self.A), len(songs)), bool)
        for a in range(0, len(songs), block):
            out[:, a:a + block] = np.logical_or.reduceat((A @ B[a:a + block].T) >= lim[a:a + block], starts, axis=0)
        return out

    def even(self, bands=24, songs=40, seed=5):
        """The same measure, learned from as many bands and songs of every style."""
        rng, rows = np.random.default_rng(seed), []
        for z in STYLES:
            g = self.t[self.t["style"] == z]
            for b in rng.choice(np.array(sorted(set(g.band_id)), object), bands, replace=False):
                x = g.row[g.band_id == b].to_numpy()
                rows += list(rng.choice(x, min(len(x), songs), replace=False))
        L = db.lda(self.X[rows], self.y[rows], DIMS, SHRINK, self.rel[rows], ALBUMS)
        return unit((self.X - self.X[rows].mean(0)) @ L).astype(np.float32)

    def style_of(self, songs):
        return self.t.set_index("row")["style"].loc[songs].to_numpy(object)


def choose(C, H, listeners, k, kind="essential", may=None, start=()):
    """The shelf, album by album. Whole numbers only, so that the page finds the same one.
    essential: songs and history; of the albums that add nearly as much as the best one (TIE) the best known is taken
    any: the album that adds the most songs; hidden: the same among albums that hardly anyone has listened to"""
    may = np.ones(len(C), bool) if may is None else may.copy()
    if kind == "hidden":
        may &= listeners < HIDDEN
    M, N = C.astype(np.float32), H.astype(np.float32)
    left, open_ = np.ones(C.shape[1], bool), np.ones(H.shape[1], bool)
    for i in start:
        left &= ~C[i]; open_ &= ~H[i]; may[i] = False
    out = []
    for _ in range(k):
        g = np.rint(M @ left.astype(np.float32)).astype(np.int64)
        if kind == "essential":
            g = W_SONG * g + W_BAND * np.rint(N @ open_.astype(np.float32)).astype(np.int64)
        g = np.where(may, g, -1)
        top = g.max()
        if top <= 0:
            break
        near = np.where(TIE[1] * g >= TIE[0] * top if kind == "essential" else g == top)[0]
        i = int(near[np.argmax(listeners[near])])
        out.append(i); may[i] = False; left &= ~C[i]; open_ &= ~H[i]
    return out


# ---------------------------------------------------------------------------------------------- the tests
AT = (10, 25, 50, 100)
pct = lambda x: round(100 * float(x), 1)


def test_alike(w):
    """What does "alike" mean outside of the measure? Bands the measure has never seen; pairs of songs of two different bands."""
    bands = np.array(sorted(set(w.y[w.ok])), object)
    fold = dict(zip(np.random.default_rng(0).permutation(bands), np.arange(len(bands)) % 5))
    S = pd.read_csv(w.ref / "similar_artists.csv", dtype=str)
    S = S[(S.in_data_set == "1") & S.similar_band_id.notna()]
    sim = set(zip(S.band_id, S.similar_band_id)) | set(zip(S.similar_band_id, S.band_id))
    fy, rows, near = np.array([fold.get(b, -1) for b in w.y]), [], []
    for k in range(5):
        learn = w.ok & (fy != k)
        L = db.lda(w.X[learn], w.y[learn], DIMS, SHRINK, w.rel[learn], ALBUMS)
        V = unit((w.X - w.X[learn].mean(0)) @ L).astype(np.float32)
        t = w.t[w.t.band_id.map(fold) == k]
        lim = w.closeness(V, set(t.band_id))
        near.append([np.mean(list(x.values())) for x in lim.values()])
        t = pd.concat([g.sample(min(len(g), 900), random_state=k) for _, g in t.groupby("style")])
        b, bi = np.unique(t.band_id, return_inverse=True)
        P = np.array([[(p, q) in sim for q in b] for p in b])[bi][:, bi]
        G, F = V[t.row] @ V[t.row].T, t.genre.to_numpy(object)[:, None] == t.genre.to_numpy(object)[None]
        two, z = bi[:, None] != bi[None], t["style"].to_numpy(object)
        for q in STYLES:                                                   # songs of one style asked for, compared with songs of all of them
            i = np.where(z == q)[0]
            g, p, f = G[i][two[i]], P[i][two[i]], F[i][two[i]]
            rows.append([[(hit := g >= x[q]).mean(), f[hit].mean() / f.mean(), p[hit].mean() / p.mean()] for x in lim.values()])
    m = np.nanmean(rows, 0)
    return {e: dict(pairs_alike=round(100 * float(a), 3), same_folder_times=round(float(b), 1), similar_lists_times=round(float(c), 1)) for e, (a, b, c) in zip(EARS, m)} | dict(limits_unseen=np.mean(near, 0).round(3).tolist())


def known_order(w, one=False):
    o = np.argsort(-w.li, kind="stable")
    return o if not one else o[~w.A.band_id.iloc[o].duplicated().to_numpy()]


def test_curves(w):
    """How much a shelf of 1 to 250 albums covers, chosen in different ways; the critics' lists; songs without a say."""
    out, rng = {}, np.random.default_rng(1)
    for ear in EARS:
        C = w.covers(w.q, ear)
        n = LONGEST if ear == "middle" else 100
        grow = lambda o: [pct(x) for x in np.logical_or.accumulate(C[list(o[:n])]).mean(1)]
        L = {k: choose(C, w.H, w.li, n, k) for k in KINDS}
        e = {k: grow(o) for k, o in L.items()}
        e |= dict(known=grow(known_order(w)), known_one_each=grow(known_order(w, True)))
        draws = np.stack([np.logical_or.accumulate(C[rng.permutation(len(C))[:n]]).mean(1) for _ in range(200)])
        e |= dict(random=[pct(x) for x in draws.mean(0)], random_low=[pct(x) for x in np.percentile(draws, 5, 0)], random_high=[pct(x) for x in np.percentile(draws, 95, 0)])
        e["history"] = {k: [pct(w.H[o[:x]].any(0).mean()) for x in AT] for k, o in L.items()}
        e["needed"] = {k: {str(x): next((i + 1 for i, v in enumerate(e[k]) if v >= x), None) for x in (50, 75, 90)} for k in (*KINDS, "known", "random")}
        out[ear] = e
        if ear == "middle":
            keep, base = L, C
    rest = w.may_be_asked[~w.may_be_asked.row.isin(w.q)]
    wt = 1 / rest.groupby(["style", "band_id"]).row.transform("size").to_numpy() / rest.groupby("style").band_id.transform("nunique").to_numpy() / len(STYLES)
    R = w.covers(rest.row.to_numpy())
    out["other_songs"] = dict(songs=len(rest)) | {k: [pct((R[o[:x]].any(0) * wt).sum()) for x in AT] for k, o in keep.items()}
    lists, who = [], {g: i for i, g in enumerate(w.A.index)}
    with open(w.ref / "critics_lists.csv", encoding="utf-8", newline="") as f:
        C_ = pd.DataFrame(list(csv.DictReader(f)))
    for (name, year, url), g in C_.groupby(["list", "year", "url"], sort=False):
        have = [who[x] for x in g.release_group_id if x in who]
        k = len(have)
        sh = lambda o: pct(base[list(o)].any(0).mean())
        lists.append(dict(name=name, year=int(year), url=url, of=len(g), have=k, covers=sh(have), essential=sh(keep["essential"][:k]), any=sh(keep["any"][:k]), known=sh(known_order(w)[:k]),
                          random=pct(np.mean([base[rng.choice(len(base), k, replace=False)].any(0).mean() for _ in range(300)])), shared=len(set(have) & set(keep["essential"][:k]))))
    return out | dict(critics=lists)


def test_samples(w, n=10):
    """Other songs of the same bands to be covered: is a list as good elsewhere, and is it the same list?"""
    q = [w.draw(100 + k) for k in range(n)]
    C = [w.covers(x) for x in q]
    out, first = {}, []
    for kind in ("essential", "any"):
        L = [choose(c, w.H, w.li, 50, kind) for c in C]
        out[kind] = {str(k): dict(own=pct(np.mean([C[i][L[i][:k]].any(0).mean() for i in range(n)])), other=pct(np.mean([C[j][L[i][:k]].any(0).mean() for i in range(n) for j in range(n) if i != j])),
                                  albums_shared=pct(np.mean([len(set(L[i][:k]) & set(L[j][:k])) / k for i in range(n) for j in range(i)]))) for k in (10, 25, 50)}
        often = pd.Series([i for o in L for i in o[:25]]).value_counts()
        out[kind]["in_all"] = [f"{w.A.band.iloc[i]} - {w.A.title.iloc[i]}" for i in often[often == n].index]
        out[kind]["ever_in_25"] = len(often)
    for c in C:
        first.append([f"{w.A.band.iloc[i]} - {w.A.title.iloc[i]}" for i in np.argsort(-c.sum(1), kind="stable")[:5]])
    out["one_album"] = dict(first={k: int(v) for k, v in pd.Series([x[0] for x in first]).value_counts().items()}, among_five={k: int(v) for k, v in pd.Series(sum(first, [])).value_counts().head(8).items()}, of=n)
    return out


def test_bands(w, rounds=3):
    """Half of the bands choose, with their own albums; the songs of the other half are to be covered."""
    b, rng, out = np.array(sorted(set(w.t.band_id)), object), np.random.default_rng(3), []
    for r in range(rounds):
        side = dict(zip(rng.permutation(b), np.arange(len(b)) % 2))
        for k in (0, 1):
            q = [w.draw(rng.integers(1 << 30), 200, {x for x in b if (side[x] == k) == mine}) for mine in (True, False)]
            C, may = [w.covers(x) for x in q], (w.A.band_id.map(side) == k).to_numpy()
            wt = [1 / pd.Series(f).groupby(f).transform("size").to_numpy() / len(STYLES) for f in map(w.style_of, q)]
            sh = lambda i, o: float((C[i][list(o)].any(0) * wt[i]).sum())
            for kind in ("essential", "any"):
                o = choose(C[0], w.H, w.li, max(AT), kind, may=may)
                out.append((kind, *[sh(0, o[:x]) for x in AT], *[sh(1, o[:x]) for x in AT], *[np.mean([sh(1, rng.choice(np.where(may)[0], x, replace=False)) for _ in range(60)]) for x in AT]))
    d = pd.DataFrame(out).groupby(0).mean()
    return {k: dict(own=[pct(x) for x in v[:4]], unseen_bands=[pct(x) for x in v[4:8]], random_there=[pct(x) for x in v[8:]]) for k, v in zip(d.index, d.to_numpy())}


def test_limits(w):
    """No list can cover more than this, and what exchanging albums still adds to the list that grows one by one."""
    C = w.covers(w.q)
    M, n = C.astype(np.float32), C.shape[1]
    o = choose(C, w.H, w.li, max(AT), "any")
    left, best = np.ones(n, bool), {k: 1.0 for k in AT}
    for i in [None, *o]:
        if i is not None:
            left &= ~C[i]
        g = np.sort(M @ left.astype(np.float32))[::-1]
        for k in AT:
            best[k] = min(best[k], ((~left).sum() + g[:k].sum()) / n)
    out = {}
    for k in AT:
        x = list(o[:k])
        cnt = C[x].sum(0).astype(int)
        while k <= 50:
            most, move = 0, None
            for p, i in enumerate(x):
                free = (cnt - C[i]) == 0
                g = M @ free.astype(np.float32) - (free & C[i]).sum()
                j = int(g.argmax())
                if g[j] > most:
                    most, move = g[j], (p, j)
            if move is None:
                break
            cnt += C[move[1]].astype(int) - C[x[move[0]]]
            x[move[0]] = move[1]
        out[str(k)] = dict(one_by_one=pct(C[o[:k]].any(0).mean()), after_exchanges=pct(C[x].any(0).mean()) if k <= 50 else None, never_more_than=pct(best[k]))
    return out


def test_measure(w, rounds=6):
    """Another measure, learned from as many bands and songs of every style: what is the list worth there, and how much of it stays?"""
    C, out = w.covers(w.q), []
    mine = {k: choose(C, w.H, w.li, max(AT), k) for k in ("essential", "any")}
    rng = np.random.default_rng(6)
    for r in range(rounds):
        V = w.even(seed=5 + r)
        E = w.covers(w.q, V=V, limits=w.closeness(V))
        for k, o in mine.items():
            p = choose(E, w.H, w.li, max(AT), k)
            out += [(k, x, pct(E[o[:x]].any(0).mean()), pct(E[p[:x]].any(0).mean()), pct(np.mean([E[rng.permutation(len(E))[:x]].any(0).mean() for _ in range(60)])), 100 * len(set(o[:x]) & set(p[:x])) / x) for x in AT]
    d = pd.DataFrame(out).groupby([0, 1]).mean().round(1)
    return {k: {str(x): dict(zip(("list_there", "own_list_there", "random_there", "albums_shared"), map(float, d.loc[(k, x)]))) for x in AT} for k in mine}


def test_alone(w, n=8):
    """One style by itself. Its widest albums, counted over all its songs, every band the same; and how many albums cover half of it:
    of the songs asked for here, of other songs of the same bands, and with the measure that learned from every style alike."""
    none, out = np.zeros((len(w.A), 1), bool), {}
    def half(C):
        o = choose(C, none, w.li, 60, "any")
        return int(np.argmax(np.logical_or.accumulate(C[o]).mean(1) >= 0.5)) + 1
    def halves(q, **k):
        C, st = w.covers(q, **k), w.style_of(q)
        return [half(C[:, st == z]) for z in STYLES]
    here = halves(w.q)
    other = np.array([halves(w.draw(200 + k)) for k in range(n)])
    even = np.array([halves(w.q, V=V, limits=w.closeness(V)) for V in (w.even(seed=5 + k) for k in range(n // 2))])
    for z, h, o, e in zip(STYLES, here, other.T, even.T):
        g = w.may_be_asked[w.may_be_asked["style"] == z]
        wt = 1 / g.groupby("band_id").row.transform("size").to_numpy()
        share = w.covers(g.row.to_numpy()).astype(np.float32) @ (wt / wt.sum()).astype(np.float32)
        top = np.argsort(-share, kind="stable")[:3]
        out[z] = dict(half=h, half_other=[int(o.min()), int(o.max())], half_even=[int(e.min()), int(e.max())], widest=[[int(i), pct(share[i])] for i in top])
    return out


TESTS = dict(alike=test_alike, curves=test_curves, samples=test_samples, bands=test_bands, limits=test_limits, measure=test_measure, alone=test_alone)


def cmd_test(args):
    w = World(args)
    for k in args.only.split(",") if args.only else TESTS:
        t0 = time.time()
        r = TESTS[k](w)
        json.dump(r, open(w.out / f"test_{k}.json", "w", encoding="utf-8"), ensure_ascii=False)
        print(k, f"{time.time() - t0:.0f} s", json.dumps(r, ensure_ascii=False)[:3500], flush=True)


# ---------------------------------------------------------------------------------------------- the map and the page's files
def cmd_map(args, perplexity=40, steps=500):
    """Exact t-SNE of the songs to be covered."""
    w = World(args)
    V, n = w.V[w.q], len(w.q)
    D = np.maximum(2 - 2 * (V @ V.T), 0).astype(np.float64)
    np.fill_diagonal(D, np.inf)
    b, lo, hi, fin = np.full(n, 2.0), np.zeros(n), np.full(n, np.inf), np.where(np.isfinite(D), D, 0)
    for _ in range(50):
        P = np.exp(-D * b[:, None])
        S = P.sum(1)
        up = np.log(S) + b * (fin * P).sum(1) / S > np.log(perplexity)
        lo, hi = np.where(up, b, lo), np.where(up, hi, b)
        b = np.where(np.isfinite(hi), (lo + hi) / 2, b * 2)
    P = P / S[:, None]
    P = np.maximum(((P + P.T) / (2 * n)).astype(np.float32), 1e-12)
    u, s, _ = np.linalg.svd(V - V.mean(0), full_matrices=False)
    Y = (u[:, :2] * np.sign(u[np.abs(u[:, :2]).argmax(0), [0, 1]]) * s[:2] / (u[:, 0] * s[0]).std() * 1e-2).astype(np.float32)
    v, g, rate = np.zeros_like(Y), np.ones_like(Y), max(n / 48, 50)
    for k in range(steps):
        r = (Y ** 2).sum(1)
        W = 1 / (1 + np.maximum(r[:, None] + r[None] - 2 * Y @ Y.T, 0))
        np.fill_diagonal(W, 0)
        F = (P * (12 if k < 150 else 1) - W / W.sum()) * W
        G = 4 * (F.sum(1)[:, None] * Y - F @ Y)
        g = np.where(np.sign(G) != np.sign(v), g + 0.2, g * 0.8).clip(0.01)
        v = (0.5 if k < 150 else 0.8) * v - rate * g * G
        Y = Y + v
        Y -= Y.mean(0)
    np.save(w.out / "map.npy", Y)
    print(f"MAP-DONE {n} songs")


def curve(Y, bits=8):
    """An order in which neighbours on the map stay together (Hilbert), so that lists of covered songs become short."""
    k = 1 << bits
    P = np.minimum(((Y - Y.min(0)) / np.ptp(Y, axis=0).max() * k).astype(int), k - 1)
    d, x, y, s = np.zeros(len(P), int), P[:, 0].copy(), P[:, 1].copy(), k // 2
    while s:
        rx, ry = (x & s) > 0, (y & s) > 0
        d += s * s * ((3 * rx) ^ ry)
        flip = ~ry & rx
        x, y = np.where(flip, k - 1 - x, x), np.where(flip, k - 1 - y, y)
        x, y = np.where(~ry, y, x), np.where(~ry, x, y)
        s //= 2
    return d


LETTERS = "".join(chr(c) for c in range(35, 127) if c != 92)                   # 91 signs that need no escape in a file


def steps_of(row):
    """The covered songs of an album as steps from one to the next: one sign each, the last sign means "90 more"."""
    out, at = [], -1
    for i in np.flatnonzero(row):
        d = int(i) - at - 1
        out.append(LETTERS[-1] * (d // 90) + LETTERS[d % 90])
        at = int(i)
    return "".join(out)


def short_ids(rgs):
    """Five signs of the MusicBrainz id: enough to tell the albums apart in an address, and they stay when the data change."""
    sign = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    out = ["".join(sign[int(g.replace("-", "")[:8], 16) >> (26 - 6 * i) & 63] for i in range(5)) for g in rgs]
    assert len(set(out)) == len(out), "two albums with the same short id: take one sign more"
    return out


def name_places(P, style, near=90):
    """Where each style's name stands on the map: the middle of the spot where most of its songs lie together."""
    out = []
    for k in range(len(STYLES)):
        Q = P[style == k].astype(float)
        N = ((Q[:, None] - Q[None]) ** 2).sum(2) < near ** 2
        out.append(np.round(Q[N[N.sum(1).argmax()]].mean(0)).astype(int).tolist())
    return out


def cmd_export(args):
    from album_titles import band_name as public
    w = World(args)
    Y = np.load(w.out / "map.npy")
    assert len(Y) == len(w.q), "map.npy belongs to other songs: run `map` again"
    o = np.argsort(curve(Y), kind="stable")
    q, Y = w.q[o], Y[o]
    s = w.t.set_index("row").loc[q]
    site, name = w.t.groupby("band_id").site_id.first(), w.t.groupby("band_id").band.first()
    on_map = {x["id"] for x in json.load(open(args.graph, encoding="utf-8"))["nodes"]}
    order = sorted(set(w.A.band_id) | set(s.band_id), key=lambda b: site[b])
    at = {b: i for i, b in enumerate(order)}
    A = w.A.reset_index()
    P = np.round((Y - Y.min(0)) / np.ptp(Y, axis=0).max() * 1000).astype(int)
    kinds = np.array([STYLES.index(x) for x in s["style"]])
    files, lists = {}, {}
    for ear in EARS:
        C = w.covers(q, ear)
        files[ear] = [steps_of(r) for r in C]
        lists[ear] = {k: choose(C, w.H, w.li, LONGEST, k) for k in KINDS}
        print(ear, {k: f"{C[v[:25]].any(0).mean() * 100:.1f} % with 25, history {w.H[v[:25]].any(0).mean() * 100:.0f} %" for k, v in lists[ear].items()})
    out = dict(generated=time.strftime("%Y-%m-%d"), styles=STYLES, rule=dict(tie=TIE, song=W_SONG, band=W_BAND, hidden=HIDDEN), targets=len(w.targets),
               counts=dict(songs=len(w.t), records=w.records, matched=w.matched, bands=int(w.t.band_id.nunique()), asked=len(w.may_be_asked), albums=len(A), album_bands=int(A.band_id.nunique()), hidden=int((w.li < HIDDEN).sum())),
               limits={k: {z: round(x, 3) for z, x in v.items()} for k, v in w.limits.items()},
               band_fields=["id", "name", "country", "on_map", "named_by"], bands=[[site[b], public(name[b]), w.info.at[b, "country"], int(site[b] in on_map), w.named.get(b, [])] for b in order],
               album_fields=["id", "band", "title", "year", "style", "listeners"], albums=[[i, at[r.band_id], r.title, int(r.year), STYLES.index(r.style), int(r.listeners)] for i, r in zip(short_ids(A.rg), A.itertuples())],
               song_fields=["band", "title", "year", "style", "x", "y"], songs=[[at[r.band_id], r.name, int(r.year_fixed), STYLES.index(r.style), int(x), int(y)] for r, (x, y) in zip(s.reset_index(drop=True).itertuples(index=False), P)],
               name_places=name_places(P, kinds), lists=lists, test={k: json.load(open(w.out / f"test_{k}.json", encoding="utf-8")) for k in TESTS})
    to = Path(args.to or w.out)
    to.mkdir(parents=True, exist_ok=True)
    (to / "essential").mkdir(exist_ok=True)
    json.dump(out, open(to / "essential.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    for ear, rows in files.items():
        json.dump(rows, open(to / "essential" / f"{ear}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("EXPORT-DONE", {f.name: f"{f.stat().st_size / 1024:.0f} KB" for f in [to / "essential.json", *sorted((to / "essential").iterdir())]})
    for i in lists["middle"]["essential"][:25]:
        a = A.iloc[i]
        print(f"   {a.band} - {a.title} ({a.year}) [{a['style']}] {a.listeners}")


def cmd_listeners(args):
    """Listeners of every album and EP at ListenBrainz (open data, CC0), 500 albums in one request."""
    ref = Path(args.reference)
    D = pd.read_csv(ref / "discographies.csv", dtype=str).fillna("")
    ids, rows = D[D.primary_type.isin(["Album", "EP"])].release_group_id.drop_duplicates().tolist(), []
    for a in range(0, len(ids), 500):
        ask = urllib.request.Request("https://api.listenbrainz.org/1/popularity/release-group", data=json.dumps({"release_group_mbids": ids[a:a + 500]}).encode(), headers={"Content-Type": "application/json", "User-Agent": "music-research-script/1.0"})
        for tries in range(6):
            try:
                r = urllib.request.urlopen(ask, timeout=60)
                break
            except OSError as e:
                print("again:", str(e)[:80], flush=True)
                time.sleep(3 + 5 * tries)
        rows += [(x["release_group_mbid"], x["total_user_count"] or 0, x["total_listen_count"] or 0) for x in json.load(r)]
        if int(r.headers.get("X-RateLimit-Remaining", 1)) < 2:
            time.sleep(float(r.headers.get("X-RateLimit-Reset-In", 5)) + 0.5)
    L = pd.DataFrame(rows, columns=["release_group_id", "listeners", "listens"])
    L[L.listeners > 0].sort_values("release_group_id").to_csv(ref / "album_listeners.csv", index=False, lineterminator="\n")
    print(f"LISTENERS-DONE {len(ids):,} albums and EPs asked, {(L.listeners > 0).sum():,} with listeners")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pack", "listeners", "test", "map", "export"])
    ap.add_argument("--pack", default="", help="folder written by `pack`")
    ap.add_argument("--reference", default=str(Path(__file__).resolve().parents[2] / "reference-data"), help="discographies.csv, album_listeners.csv, influence_edges.csv, similar_artists.csv, critics_lists.csv")
    ap.add_argument("--graph", default="", help="graph.json of the website, for the links to the band pages")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="", help="folder for the results, else the pack's")
    ap.add_argument("--to", default="", help="export: folder for the page's files, else --out")
    a = ap.parse_args()
    t0 = time.time()
    {"pack": cmd_pack, "listeners": cmd_listeners, "test": cmd_test, "map": cmd_map, "export": cmd_export}[a.cmd](a)
    print(f"{time.time() - t0:.0f} s", file=sys.stderr)
