#!/usr/bin/env python3
"""The Metal Genre DNA Test: how much of each style lives inside a band?

  test     a model that learns, from the sound of a song, which style words people give its album; what it hears on bands it has not
           seen, how well that agrees with the people, which styles it mixes up, which bands are of one piece and which are mixed:
           dna_test.json in the folder of --out, and the tables of albums and bands
  export   dna.json for the page (the bands, each with its mix and with what people call it, and the tests) and dna/<band>.json (a
           band's albums, each with its mix)

Everything runs from files: the pack of `essential.py pack` (the songs, their two embeddings, the bands' styles) and reference-data
(discographies.csv, discogs_masters.csv: the styles that the users of Discogs give an album; album_listeners.csv).

What people call an album is the list of styles on its Discogs page. Fifteen styles (or pairs of styles) that enough bands of the
collection carry are kept by name; everything else is "other". An album's words are shared out evenly among its styles: an album filed
under Heavy Metal and Speed Metal is half one and half the other. The model is a plain one (a softmax on the two embeddings of an
album, each the mean of its songs), taught on the albums of four fifths of the bands to give that share-out, and asked about the albums
of the other fifth: no band is ever judged by a model that has seen it. A band's mix is the mean over its studio albums. So "38 per cent
heavy metal" means: of the style words people give albums that sound like these, 38 in 100 are Heavy Metal.
"""
import argparse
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

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
HERE = Path(__file__).resolve().parent
# the styles kept by name: each is carried by 25 bands of the collection or more. The order is the order of the page.
STYLES = [("heavy", ["Heavy Metal"]), ("hard", ["Hard Rock"]), ("thrash", ["Thrash", "Crossover Thrash"]), ("speed", ["Speed Metal"]), ("power", ["Power Metal"]), ("symphonic", ["Symphonic Metal"]),
          ("progmetal", ["Progressive Metal"]), ("prog", ["Prog Rock"]), ("doom", ["Doom Metal", "Funeral Doom Metal"]), ("stoner", ["Stoner Rock"]), ("psych", ["Psychedelic Rock", "Acid Rock", "Space Rock"]),
          ("blues", ["Blues Rock"]), ("death", ["Death Metal", "Melodic Death Metal", "Technical Death Metal"]), ("black", ["Black Metal", "Atmospheric Black Metal", "Depressive Black Metal"]),
          ("folk", ["Folk Metal", "Viking Metal"])]
IDS = [s for s, _ in STYLES] + ["other"]
MIN_SONGS = 3             # songs of a studio album, for the album to count
FOLDS, SEED = 5, 0
RIDGES, STEPS = (300.0, 100.0, 30.0), 600      # the softmax: the penalties tried, and the steps of the descent
BAND_SONGS = 12           # a band's mix is read for the lists from this many songs on
KNOWN_LISTENERS = 500     # the lists name bands and albums that this many people have played
TWO = 0.3                 # an album "between two styles": both hold this share or more


def softmax(S):
    S = S - S.max(1, keepdims=True)
    P = np.exp(S)
    return P / P.sum(1, keepdims=True)


def fit(X, T, w, ridge, steps=STEPS):
    """Weights of a softmax that gives every row of X the share-out T (rows of T sum to one), every row weighing w. A plain descent
    with momentum; the step is safe by the largest curvature the loss can have."""
    d, k = X.shape[1], T.shape[1]
    v = np.random.default_rng(0).normal(size=d)
    for _ in range(40):
        v = X.T @ (w * (X @ v))
        v /= np.linalg.norm(v)
    L = 0.5 * float(v @ (X.T @ (w * (X @ v)))) + ridge
    W = np.zeros((d, k))
    Z, tk = W.copy(), 1.0
    pen = np.ones((d, 1))
    pen[-1] = 0                                              # the last column of X is the constant: no penalty on it
    for _ in range(steps):
        G = X.T @ (w[:, None] * (softmax(X @ Z) - T)) + ridge * pen * Z
        Wn = Z - G / L
        tn = (1 + np.sqrt(1 + 4 * tk * tk)) / 2
        Z, W, tk = Wn + ((tk - 1) / tn) * (Wn - W), Wn, tn
    return W


def auc(s, y):
    o = np.argsort(s, kind="stable")
    r = np.empty(len(s))
    r[o] = np.arange(1, len(s) + 1)
    n1 = y.sum()
    return float((r[y > 0].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1)))


def ci(v, key, w=None, n=2000, seed=0, digits=3):
    """The mean of v, and where 95 of 100 such means lie when the bands (key) are drawn again. With w: minus the mean of w."""
    v = np.asarray(v, float)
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
    return round(m, digits), [round(float(np.percentile(d, 2.5)), digits), round(float(np.percentile(d, 97.5)), digits)]


def world(args):
    """A: the studio albums with what people call them (Y, rows sum to one, or zero where Discogs has no style); X: one row of features
    an album (the mean of its songs); X2: the same from every second song, twice (for albums of four songs or more); f: the part of
    the bands every album belongs to."""
    sys.path.insert(0, str(HERE))
    import essential as es
    from album_titles import SHOWN
    ref = Path(args.reference)
    t = pd.read_parquet(Path(args.pack) / "songs.parquet")
    info = pd.read_parquet(Path(args.pack) / "bands.parquet").set_index("band_id")
    z = np.load(Path(args.pack) / "songs.npz")
    assert len(z["style_emb"]) == len(t) and ("tids" not in z.files or (z["tids"] == t["tid"].to_numpy()).all())      # the rows of the two files are the same songs
    keep = ~(t["namesake"].astype(bool) | t["is_image"].astype(bool)).to_numpy()
    E = np.hstack([z["style_emb"][keep].astype(np.float32) * z["style_emb_top"] / 127.0, z["artist_emb"][keep].astype(np.float32) * z["artist_emb_top"] / 127.0])
    t = t[keep].reset_index(drop=True)
    r = t.groupby("release_id").agg(band_id=("band_id", "first"), band=("band", "first"), site_id=("site_id", "first"), album=("album", "first"), album_norm=("album_norm", "first"),
                                    y=("year_fixed", "min"), n=("tid", "size")).reset_index()
    D = pd.read_csv(ref / "discographies.csv", dtype=str).fillna("")
    m = es.match(r, D)
    studio = lambda c: c is not None and c.primary_type == "Album" and not c.secondary_types and not re.search(r"\bdemo\b", c.title, re.I)
    r["rg"] = [c.release_group_id if studio(c) else "" for c in m]
    r["title"] = [SHOWN.get(c.title, c.title) if c is not None else "" for c in m]
    r["year"] = [int(c.y or y) if c is not None else 0 for c, y in zip(m, r["y"])]
    A = r[(r["rg"] != "") & (r["n"] >= MIN_SONGS)].sort_values(["n", "release_id"], ascending=[False, True]).drop_duplicates("rg")
    day = D.drop_duplicates("release_group_id").set_index("release_group_id")["first_release_date"]
    A["day"] = [d if len(d) >= 7 else f"{y}-07-01" for d, y in zip(A["rg"].map(day).fillna(""), A["year"])]
    A = A.sort_values(["band", "band_id", "day", "title"]).reset_index(drop=True)
    A["family"], A["country"], A["since"] = A["band_id"].map(info["family"]), A["band_id"].map(info["country"]), A["band_id"].map(info["year"])
    heard = pd.read_csv(ref / "album_listeners.csv").set_index("release_group_id")["listeners"]
    A["listeners"] = heard.reindex(A["rg"]).fillna(0).astype(int).to_numpy()
    # what the users of Discogs call an album: its styles, shared out evenly
    M = pd.read_csv(ref / "discogs_masters.csv", dtype=str).fillna("")
    pages = {}
    for q in M.assign(k=M["title"].map(es.plain)).itertuples():
        pages.setdefault((q.band_id, q.k), []).append((int(q.year) if q.year.isdigit() else 0, {x.strip() for x in q.styles.split(";") if x.strip()}))

    def styles_of(band, title, year):
        """The styles of the album's page; where a band has several pages of that title, those of the year nearest to the album's."""
        got = [(abs(y - year) if y else 99, st) for y, st in pages.get((band, es.plain(title)), []) if st]
        return sorted(set().union(*[st for d, st in got if d == min(d_ for d_, _ in got)])) if got else []
    group = {x: i for i, (_, names) in enumerate(STYLES) for x in names}
    A["tags"] = [styles_of(b, ti, y) for b, ti, y in zip(A["band_id"], A["title"], A["year"])]
    Y = np.zeros((len(A), len(IDS)))
    for i, ts in enumerate(A["tags"]):
        for x in ts:
            Y[i, group.get(x, len(IDS) - 1)] += 1
    Y /= np.maximum(Y.sum(1, keepdims=True), 1)
    at = pd.Series(np.arange(len(A)), index=A["release_id"]).reindex(t["release_id"]).to_numpy()
    ok = np.isfinite(at)
    E, al = E[ok], at[ok].astype(int)
    E = (E - E.mean(0)) / (E.std(0) + 1e-6)

    def album(pick):
        """One row an album: the mean of its songs (of those picked), in the spreads of the whole albums."""
        M_ = np.zeros((len(A), E.shape[1]))
        np.add.at(M_, al[pick], E[pick])
        n = np.bincount(al[pick], minlength=len(A))
        return M_ / np.maximum(n, 1)[:, None], n
    whole, n = album(np.ones(len(E), bool))
    mu, sd = whole.mean(0), whole.std(0) + 1e-6
    feat = lambda M_: np.c_[(M_ - mu) / sd, np.ones(len(M_))]
    A["songs"] = n
    order = np.zeros(len(E), int)                                           # the place of a song among the songs of its album
    seen = {}
    for i, a in enumerate(al):
        order[i] = seen.get(a, 0)
        seen[a] = order[i] + 1
    halves = [feat(album(order % 2 == h)[0]) for h in (0, 1)]
    band = A["band_id"].to_numpy()
    names = np.array(sorted(set(band)))
    fold = dict(zip(names, np.random.default_rng(SEED).permutation(len(names)) % FOLDS))
    return A, Y, feat(whole), halves, np.array([fold[b] for b in band])


def hear(X, Y, f, ridge, others=()):
    """What a model hears in every album that was taught on the albums of the other parts of the bands; and in other rows of features
    of the same albums (`others`), asked of the same models."""
    has = Y.sum(1) > 0
    P, more = np.zeros((len(X), Y.shape[1])), [np.zeros((len(X), Y.shape[1])) for _ in others]
    for k in range(FOLDS):
        tr, te = (f != k) & has, f == k
        W = fit(X[tr], Y[tr], np.ones(int(tr.sum())), ridge=ridge)
        P[te] = softmax(X[te] @ W)
        for o, m in zip(others, more):
            m[te] = softmax(o[te] @ W)
    return P, more


hell = lambda a, b: np.sqrt(0.5 * ((np.sqrt(a) - np.sqrt(b)) ** 2).sum(-1))      # 0 the same mix, 1 nothing in common
loss = lambda P, Y: float(-(Y * np.log(np.clip(P, 1e-9, 1))).sum(1).mean())


def cmd_test(args):
    t0 = time.time()
    A, Y, X, X2, f = world(args)
    has = Y.sum(1) > 0
    key = A["band_id"].to_numpy()
    res = dict(styles=IDS, names={s: n for s, n in STYLES}, albums=int(len(A)), bands=int(A["band_id"].nunique()), songs=int(A["songs"].sum()), albums_called=int(has.sum()), bands_called=int(A[has]["band_id"].nunique()),
               words=round(float(A[has]["tags"].map(len).mean()), 2))
    print(f"studio albums {len(A):,} of {res['bands']:,} bands, {res['songs']:,} songs; Discogs has styles for {res['albums_called']:,} albums of {res['bands_called']:,} bands, {res['words']} an album")
    # ---- 0. the penalty: the one that gives the people's words the highest chance on the bands left out
    tried = {}
    for ridge in RIDGES:
        tried[ridge] = round(loss(hear(X, Y, f, ridge)[0][has], Y[has]), 3)
        print(f"   penalty {ridge:g}: loss {tried[ridge]}", flush=True)
    ridge = min(tried, key=tried.get)
    PA, (H0, H1) = hear(X, Y, f, ridge, X2)
    flat = np.tile(Y[has].mean(0), (int(has.sum()), 1))
    res["fit"] = dict(penalty=ridge, tried={str(k): v for k, v in tried.items()}, loss=tried[ridge], loss_without_hearing=round(loss(flat, Y[has]), 3))
    print(f"penalty {ridge:g}; loss {res['fit']['loss']} against {res['fit']['loss_without_hearing']} for the same share-out for every album")
    # ---- 1. what can be heard: every style against the albums that people call so
    heard = []
    for j, s in enumerate(IDS):
        y = (Y[has, j] > 0).astype(float)
        heard.append(dict(style=s, albums=int(y.sum()), bands=int(A[has][y > 0]["band_id"].nunique()), auc=round(auc(PA[has, j], y), 3), said=round(float(100 * PA[has, j][y > 0].mean()), 1), not_said=round(float(100 * PA[has, j][y == 0].mean()), 1),
                          people=round(float(100 * Y[has, j].mean()), 1), model=round(float(100 * PA[has, j].mean()), 1)))
    res["heard"] = heard
    res["usual"] = [round(float(x), 4) for x in PA.mean(0)]
    print("style: albums, bands, picked out (0.5 luck, 1 always), share where people say it and where they do not; people's share overall and the model's")
    for h in heard:
        print(f"   {h['style']:10s} {h['albums']:5d} {h['bands']:4d}  {h['auc']:.3f}  {h['said']:5.1f} / {h['not_said']:4.1f}   {h['people']:5.1f} {h['model']:5.1f}")
    # ---- 2. the strongest style of an album: is it one of those people give?
    o = np.argsort(-PA, 1)
    rows = np.arange(len(A))
    hit = (Y[rows, o[:, 0]] > 0).astype(float)
    most = int(Y[has].sum(0).argmax())
    v, r = ci(100 * hit[has], key[has], digits=1)
    v0, r0 = ci(100 * (Y[has, most] > 0), key[has], digits=1)
    both = ((Y[rows, o[:, 0]] > 0) | (Y[rows, o[:, 1]] > 0)).astype(float)
    v3, r3 = ci(100 * both[has], key[has], digits=1)
    res["top"] = dict(right=v, range=r, always_most=v0, always_most_range=r0, most=IDS[most], one_of_two=v3, one_of_two_range=r3)
    print(f"the strongest style is one of those people give: {v} of 100 albums {r}; always saying {IDS[most]}: {v0} {r0}; one of the two strongest: {v3} {r3}")
    # ---- 3. is a share a share? every album and style by the share the model gives, against the share people give
    p, y = PA[has].ravel(), Y[has].ravel()
    edges = [0, 0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0001]
    b = np.digitize(p, edges) - 1
    res["shares"] = [dict(low=round(100 * edges[k]), high=round(100 * min(edges[k + 1], 1)), cases=int((b == k).sum()), model=round(float(100 * p[b == k].mean()), 1), people=round(float(100 * y[b == k].mean()), 1)) for k in range(len(edges) - 1) if (b == k).sum() >= 30]
    res["shares_off"] = round(float(np.average([abs(q["model"] - q["people"]) for q in res["shares"]], weights=[q["cases"] for q in res["shares"]])), 1)
    print("a share the model gives against the share people give:", [(q["model"], q["people"], q["cases"]) for q in res["shares"]], "| off by", res["shares_off"], "points on average")
    # ---- 4. what is mixed up: albums that people give one style only, and what the model hears in them
    one = has & (Y.max(1) == 1)
    mixed = {}
    for j, s in enumerate(IDS[:-1]):
        m = one & (Y[:, j] == 1)
        if m.sum() >= 15:
            row = PA[m].mean(0)
            oo = np.argsort(-row)
            mixed[s] = dict(albums=int(m.sum()), own=round(float(100 * row[j]), 1), heavy=round(float(100 * row[IDS.index("heavy")]), 1), then=[[IDS[i], round(float(100 * row[i]), 1)] for i in oo if i != j][:2])
    res["one_style"] = mixed
    print("albums of one style only: own share, then what else is heard")
    for s, v_ in mixed.items():
        print(f"   {s:10s} {v_['albums']:4d} albums: {v_['own']:5.1f} | {v_['then']}")
    # ---- 5. how far a mix can be trusted: an album heard through every second song, twice
    four = (A["songs"] >= 4).to_numpy()
    res["halves"] = dict(albums=int(four.sum()), apart=round(float(np.median(hell(H0[four], H1[four]))), 3), same_top=round(float(100 * (H0.argmax(1) == H1.argmax(1))[four].mean()), 1))
    # ---- 6. the bands: their mix (the mean over their albums), what people call them, how far the two agree
    names = A["band_id"].drop_duplicates().to_numpy()
    bi = pd.Series(np.arange(len(names)), index=names)
    ab = bi.reindex(key).to_numpy()
    B = A.groupby("band_id", sort=False).agg(band=("band", "first"), site_id=("site_id", "first"), family=("family", "first"), country=("country", "first"), since=("since", "first"),
                                             albums=("rg", "size"), songs=("songs", "sum"), listeners=("listeners", "max")).reindex(names).rename_axis("band_id").reset_index()
    PB = np.zeros((len(B), len(IDS)))
    np.add.at(PB, ab, PA)
    PB /= B["albums"].to_numpy()[:, None]
    YB = np.zeros((len(B), len(IDS)))
    np.add.at(YB, ab[has], Y[has])
    called = np.bincount(ab[has], minlength=len(B))
    YB /= np.maximum(called, 1)[:, None]
    B["called"] = called
    okb = called > 0
    same = np.minimum(PB, YB).sum(1)                                        # the part of the two mixes that lies on the same styles
    rng = np.random.default_rng(SEED)
    pool = np.flatnonzero(okb)
    other = np.array([np.minimum(PB[i], YB[rng.choice(pool[pool != i])]).sum() for i in range(len(B))])
    v, r = ci(100 * same[okb], B["band_id"].to_numpy()[okb], digits=1)
    vo, ro = ci(100 * other[okb], B["band_id"].to_numpy()[okb], digits=1)
    won, wr = ci(100 * ((same > other) + 0.5 * (same == other))[okb], B["band_id"].to_numpy()[okb], digits=1)
    res["agree"] = dict(bands=int(okb.sum()), same=v, range=r, another_band=vo, another_band_range=ro, own_closer=won, own_closer_range=wr)
    print(f"a band's mix and what people call it lie on the same styles for {v} of 100 parts {r}; with another band's words {vo} {ro}; its own words are the closer ones in {won} of 100 bands {wr}")
    B["same"] = same
    # ---- 7. of one piece, or of many: how far a band's albums stand from the band's own mix
    spread = np.zeros(len(B))
    np.add.at(spread, ab, hell(PA, PB[ab]))
    B["spread"] = spread / B["albums"].to_numpy()
    s0, s1 = np.zeros(len(B)), np.zeros(len(B))
    for H, sp in ((H0, s0), (H1, s1)):
        HB = np.zeros((len(B), len(IDS)))
        np.add.at(HB, ab[four], H[four])
        c = np.bincount(ab[four], minlength=len(B))
        HB /= np.maximum(c, 1)[:, None]
        np.add.at(sp, ab[four], hell(H[four], HB[ab[four]]))
        sp /= np.maximum(c, 1)
    many = (B["albums"] >= 4).to_numpy() & (np.bincount(ab[four], minlength=len(B)) >= 4)
    res["spread"] = dict(bands=int(many.sum()), middle=round(float(np.median(B["spread"].to_numpy()[many])), 3), low=round(float(np.percentile(B["spread"].to_numpy()[many], 10)), 3), high=round(float(np.percentile(B["spread"].to_numpy()[many], 90)), 3),
                         twice=round(float(np.corrcoef(s0[many], s1[many])[0, 1]), 2), one_album_twice=res["halves"]["apart"])
    print(f"an album heard through every second song, twice ({res['halves']['albums']:,} albums): the two mixes stand {res['halves']['apart']} apart in the middle case, the strongest style is the same for {res['halves']['same_top']} of 100")
    print(f"how far a band's albums stand from its own mix ({res['spread']['bands']} bands with four albums or more): middle {res['spread']['middle']}, one band in ten under {res['spread']['low']}, one in ten over {res['spread']['high']}; measured twice from halves of the songs: {res['spread']['twice']}")
    known = B[many & (B["listeners"] >= KNOWN_LISTENERS) & ~B["family"].isin(["rock", "other"])]
    top3 = lambda M_, i: [[IDS[k], round(float(100 * M_[i, k]), 1)] for k in np.argsort(-M_[i])[:3]]
    row = lambda r_: dict(id=r_.site_id, band=r_.band, albums=int(r_.albums), spread=round(float(r_.spread), 3), top=top3(PB, r_.Index))
    res["lists"] = dict(of=int(len(known)), steady=[row(r_) for r_ in known.sort_values("spread").head(12).itertuples()], many=[row(r_) for r_ in known.sort_values("spread", ascending=False).head(12).itertuples()])
    print(f"bands many know with four albums or more ({len(known)}): of one piece:", [(x["band"], x["spread"], x["top"][0]) for x in res["lists"]["steady"][:10]])
    print("   of many:", [(x["band"], x["spread"], x["top"][:2]) for x in res["lists"]["many"][:10]])
    # where the ear and the word part: bands whose mix and words share least
    heardof = B[(B["albums"] >= 3) & (B["called"] >= 3) & (B["listeners"] >= KNOWN_LISTENERS) & ~B["family"].isin(["rock", "other"])]
    res["lists"]["apart_of"] = int(len(heardof))
    res["lists"]["apart"] = [dict(id=r_.site_id, band=r_.band, same=round(float(100 * r_.same), 1), top=top3(PB, r_.Index), people=[x for x in top3(YB, r_.Index) if x[1] > 0]) for r_ in heardof.sort_values("same").head(12).itertuples()]
    print(f"   mix and words furthest apart (of {len(heardof)}):", [(x["band"], x["same"], x["top"][:2], x["people"][:2]) for x in res["lists"]["apart"][:10]])
    # ---- 8. albums between two styles
    a2 = PA[rows, o[:, 1]]
    named = (o[:, 0] != len(IDS) - 1) & (o[:, 1] != len(IDS) - 1)
    between = (a2 >= TWO) & named
    pair_of = lambda i: " + ".join(sorted((IDS[o[i, 0]], IDS[o[i, 1]]), key=IDS.index))
    pairs = pd.Series([pair_of(i) for i in np.flatnonzero(between)]).value_counts()
    res["between"] = dict(albums=int(between.sum()), of100=round(float(100 * between.mean()), 1), pairs=[[k, int(v_)] for k, v_ in pairs.items()])
    cand = A[between & (A["listeners"] >= KNOWN_LISTENERS).to_numpy() & ~A["family"].isin(["rock", "other"]).to_numpy()].copy()
    cand["pair"], cand["low"] = [pair_of(i) for i in cand.index], a2[cand.index]
    cand["rare"] = cand["pair"].map(pairs)
    alb = lambda r_: dict(id=r_.site_id, band=r_.band, title=r_.title, year=int(r_.year), top=[[IDS[i], round(float(100 * PA[r_.Index, i]), 1)] for i in o[r_.Index, :2]], people=list(r_.tags))
    usual_pairs = set(pairs.index[:4])
    res["between"]["known_of"] = int(len(cand))
    res["between"]["known"] = [alb(r_) for r_ in cand[~cand["pair"].isin(usual_pairs)].sort_values("low", ascending=False).head(12).itertuples()]
    print(f"albums between two styles (both {int(TWO * 100)} per cent or more): {res['between']['albums']} ({res['between']['of100']} of 100); pairs: {res['between']['pairs'][:8]}")
    print("   known, the less usual pairs:", [(x["band"], x["title"], x["top"], x["people"]) for x in res["between"]["known"][:10]])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "dna_test.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    A.to_pickle(out / "dna_albums.pkl"); B.to_pickle(out / "dna_bands.pkl")
    np.savez(out / "dna_mix.npz", PA=PA, PB=PB, Y=Y, YB=YB)
    print(f"TEST-DONE {time.time() - t0:.0f} s")


def cmd_export(args):
    """dna.json: the bands, each with its mix and with what people call it, and the tests; dna/<band>.json: its albums, each with its mix."""
    at = Path(args.out)
    test = json.load(open(at / "dna_test.json", encoding="utf-8"))
    A, B = pd.read_pickle(at / "dna_albums.pkl"), pd.read_pickle(at / "dna_bands.pkl")
    z = np.load(at / "dna_mix.npz")
    on_map = {x["id"] for x in json.load(open(args.graph, encoding="utf-8"))["nodes"]} if args.graph else set()
    to = Path(args.to or at)
    if (to / "dna").exists():
        shutil.rmtree(to / "dna")
    (to / "dna").mkdir(parents=True)
    mille = lambda v: [int(x) for x in np.floor(1000 * np.asarray(v, float) + 0.5)]            # in thousandths
    order = B.sort_values(["band", "band_id"]).index
    bands, n_albums = [], 0
    for i in order:
        b = B.loc[i]
        g = A[A["band_id"] == b["band_id"]]
        rows = [[x["title"], int(x["year"]), mille(z["PA"][a]), mille(z["Y"][a]) if z["Y"][a].sum() > 0 else None] for a, x in g.sort_values(["day", "title"]).iterrows()]
        json.dump(rows, open(to / "dna" / f"{b['site_id']}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        n_albums += len(rows)
        bands.append([b["site_id"], b["band"], int(b["since"]), b["country"] or "", b["family"], int(b["site_id"] in on_map), int(b["albums"]), int(b["songs"]), mille(z["PB"][i]),
                      mille(z["YB"][i]) if b["called"] > 0 else None, int(b["called"]), round(float(b["spread"]), 3), round(float(100 * b["same"]), 1) if b["called"] > 0 else None])
    out = dict(generated=time.strftime("%Y-%m-%d"), rule=dict(styles=IDS, names={s: n for s, n in STYLES}, songs=MIN_SONGS, band_songs=BAND_SONGS, list_listeners=KNOWN_LISTENERS, two=TWO),
               band_fields=["id", "name", "year", "country", "family", "on_map", "albums", "songs", "mix", "people", "albums_called", "spread", "same"], bands=bands,
               album_fields=["title", "year", "mix", "people"], counts=dict(bands=len(bands), albums=n_albums), test=test)
    json.dump(out, open(to / "dna.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    size = sum(f.stat().st_size for f in (to / "dna").glob("*.json"))
    print(f"EXPORT-DONE {len(bands):,} bands, {n_albums:,} albums; dna.json {os.path.getsize(to / 'dna.json') // 1024} KB, {len(bands)} band files {size // 1024} KB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["test", "export"])
    ap.add_argument("--pack", default="", help="folder written by `essential.py pack`")
    ap.add_argument("--reference", default=str(HERE.parents[1] / "reference-data"), help="discographies.csv, discogs_masters.csv, album_listeners.csv")
    ap.add_argument("--graph", default="", help="export: the published graph.json, for the links to the band pages")
    ap.add_argument("--out", default="", help="folder for the results")
    ap.add_argument("--to", default="", help="export: folder for dna.json and dna/, else --out")
    args = ap.parse_args()
    {"test": cmd_test, "export": cmd_export}[args.cmd](args)
