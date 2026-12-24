#!/usr/bin/env python3
"""The Anatomy of a Metal Album: is there a formula behind a running order?

  test     the shape of an album by place, by years and by style, and whether a model can put a shuffled album back in order:
           anatomy_test.json in the folder of --out, and every song with its numbers (anatomy_songs.pkl). The albums that open with
           an intro (a first song under two minutes) are looked at apart; the step into the second half of an album is set beside
           the same step one place earlier and later; and a difference between years is looked for again inside heavy metal alone
           and inside the same bands
  export   anatomy.json for the page (the bands, the tests) and anatomy/<band>.json (each band's albums, song by song)
Everything runs from files: the pack of `essential.py pack`, both windows of every track (`two_halves.py prep`: windows.npz) and the
place of every track on its album (positions.parquet: tid, disc, track_no; it comes from the catalogue step, which is not published).

An album counts when it is a studio album that MusicBrainz knows, on one disc, with its songs numbered from 1 without a gap, every song
measured, and 6 to 16 songs. Songs at the end that are marked as bonus tracks, live or demo recordings are cut off first. A song's energy
is how it stands inside its own album: the mean of four measures (notes a second, loudness, brightness, how evenly the spectrum is filled),
each in spreads of the album's own songs. So an album has no energy of its own here; only its shape counts. The model that orders an
album is always tested on bands it has not seen.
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
FEWEST, MOST = 6, 16      # songs of an album
MEASURES = ["onset_rate", "rms_db", "centroid", "flatness"]          # what makes the energy of a song inside its album
OTHERS = ["tempo", "crest"]
BONUS = r"\b(?:bonus|live|demo|rehearsal|remix|unreleased|alternate|single version|radio edit)\b"      # at the end of an album: not part of it
ERAS = [1960, 1979, 1989, 1999, 2009, 2100]
ERA_NAMES = ["to 1979", "1980s", "1990s", "2000s", "2010 on"]
INTRO = 2.0               # minutes: a first song shorter than this is called an intro
KNOWN_LISTENERS = 500     # the lists name albums that this many people have played
LIST_SONGS = 8            # and that have this many songs or more
FOLDS, SEED = 5, 0


def albums(args):
    """t: every song of the albums that count, in the order of the album; A: the albums."""
    sys.path.insert(0, str(HERE))
    import essential as es
    from album_titles import SHOWN
    ref = Path(args.reference)
    t = pd.read_parquet(Path(args.pack) / "songs.parquet")
    info = pd.read_parquet(Path(args.pack) / "bands.parquet").set_index("band_id")
    pos = pd.read_parquet(args.positions)
    t = t.merge(pos[["tid", "disc", "track_no"]], on="tid", how="left")
    t = t[~t["is_image"].astype(bool) & ~t["namesake"].astype(bool)].copy()
    t["n"] = pd.to_numeric(t["track_no"], errors="coerce")
    t["disc"] = t["disc"].astype(str).replace({"nan": "", "None": ""})
    z = np.load(args.windows)
    cols = [str(c) for c in z["cols"]]
    at = pd.Series(np.arange(len(z["tids"])), index=z["tids"].astype(str))
    mix = (z["w1"] + z["w2"]) / 2
    row = at.reindex(t["tid"]).to_numpy()
    ok = np.isfinite(row)
    for m in MEASURES + OTHERS:
        x = np.full(len(t), np.nan)
        x[ok] = mix[row[ok].astype(int), cols.index(m)]
        t[m] = x
    t["minutes"] = t["dur"] / 60
    # the studio albums, as MusicBrainz knows them
    r = t.groupby("release_id").agg(band_id=("band_id", "first"), band=("band", "first"), site_id=("site_id", "first"), album=("album", "first"), album_norm=("album_norm", "first"),
                                    y=("year_fixed", "min"), songs=("tid", "size")).reset_index()
    D = pd.read_csv(ref / "discographies.csv", dtype=str).fillna("")
    m = es.match(r, D)
    studio = lambda c: c is not None and c.primary_type == "Album" and not c.secondary_types and not re.search(r"\bdemo\b", c.title, re.I)
    r["rg"] = [c.release_group_id if studio(c) else "" for c in m]
    r["title"] = [SHOWN.get(c.title, c.title) if c is not None else "" for c in m]
    r["year"] = [int(c.y or y) if c is not None else 0 for c, y in zip(m, r["y"])]
    r = r[r["rg"] != ""].sort_values(["songs", "release_id"], ascending=[False, True]).drop_duplicates("rg")
    t = t[t["release_id"].isin(r["release_id"])].sort_values(["release_id", "n"])
    # songs at the end that are not part of the album
    extra = t["title"].fillna("").str.contains(BONUS, case=False, regex=True)
    last_real = t["n"].where(~extra).groupby(t["release_id"]).transform("max")
    t = t[t["n"] <= last_real]
    g = t.groupby("release_id")
    q = g.agg(k=("n", "count"), s=("n", "size"), u=("n", "nunique"), mx=("n", "max"), mn=("n", "min"), discs=("disc", "nunique"), meas=("onset_rate", "count"))
    whole = q[(q["k"] == q["s"]) & (q["u"] == q["s"]) & (q["mx"] == q["s"]) & (q["mn"] == 1) & (q["discs"] == 1) & (q["meas"] == q["s"]) & (q["s"] >= FEWEST) & (q["s"] <= MOST)]
    A = r[r["release_id"].isin(whole.index)].copy()
    A["size"] = A["release_id"].map(whole["s"]).astype(int)
    A["style"], A["country"] = A["band_id"].map(info["family"]), A["band_id"].map(info["country"])
    A["since"] = A["band_id"].map(info["year"])
    A["era"] = pd.cut(A["year"], ERAS, labels=False)
    heard = pd.read_csv(ref / "album_listeners.csv").set_index("release_group_id")["listeners"]
    A["listeners"] = heard.reindex(A["rg"]).fillna(0).astype(int).to_numpy()
    A = A.sort_values(["band", "band_id", "year", "title"]).reset_index(drop=True)
    t = t[t["release_id"].isin(A["release_id"])].copy()
    t["album"] = t["release_id"].map(dict(zip(A["release_id"], A.index)))
    t = t.sort_values(["album", "n"]).reset_index(drop=True)
    t["n"] = t["n"].astype(int)
    t["size"] = A["size"].to_numpy()[t["album"]]
    t["era"], t["style"], t["band_key"] = A["era"].to_numpy()[t["album"]], A["style"].to_numpy()[t["album"]], A["band_id"].to_numpy()[t["album"]]
    for m in MEASURES + OTHERS + ["minutes"]:               # a song inside its album: in spreads of the album's own songs
        gg = t.groupby("album")[m]
        sd = gg.transform("std", ddof=0)
        t["z_" + m] = ((t[m] - gg.transform("mean")) / sd.where(sd > 0)).fillna(0.0)
    t["energy"] = t[["z_" + m for m in MEASURES]].mean(1)
    t["rel"] = (t["n"] - 1) / (t["size"] - 1)
    t["last"], t["first"] = t["n"] == t["size"], t["n"] == 1
    t["intro_album"] = (t.groupby("album")["minutes"].transform("first") < INTRO).to_numpy()      # the album opens with a song under two minutes
    return t, A, es


def ci(v, key, w=None, n=2000, seed=0, digits=3):
    """The mean of v, and where 95 of 100 such means lie when the bands (key) are drawn again. With w: the mean of v minus the mean of w,
    both from the same draw. Rows that are not numbers are left out."""
    v = np.asarray(v, float)
    _, code = np.unique(np.asarray(key), return_inverse=True)
    nb = code.max() + 1
    idx = np.random.default_rng(seed).integers(0, nb, (n, nb))

    def part(x):
        ok = np.isfinite(x)
        sm, cn = np.bincount(code[ok], x[ok], nb), np.bincount(code[ok], minlength=nb).astype(float)
        return float(sm.sum() / cn.sum()), sm[idx].sum(1) / np.maximum(cn[idx].sum(1), 1)
    m, d = part(v)
    if w is not None:
        m2, d2 = part(np.asarray(w, float))
        m, d = m - m2, d - d2
    return round(m, digits), [round(float(np.percentile(d, 2.5)), digits), round(float(np.percentile(d, 97.5)), digits)]


def opening(g):
    """The first and the second song of the albums in g against their albums, and how far the first leads the second."""
    a, b = g[g["n"] == 1].sort_values("album"), g[g["n"] == 2].sort_values("album")
    k = a["band_key"].to_numpy()
    f, fr = ci(a["energy"].to_numpy(), k)
    s, sr = ci(b["energy"].to_numpy(), k)
    l, lr = ci(a["energy"].to_numpy() - b["energy"].to_numpy(), k)
    return dict(albums=int(len(a)), first=f, first_range=fr, second=s, second_range=sr, lead=l, lead_range=lr)


def same_bands(v, band, early, late, n=4000, seed=0):
    """The bands with albums on both sides: the mean of v on each side, band by band, and how it changed, with the range of 95 of 100
    values when those bands are drawn again."""
    d = pd.DataFrame(dict(v=np.asarray(v, float), band=np.asarray(band)))
    a, b = d[np.asarray(early)].groupby("band")["v"].mean(), d[np.asarray(late)].groupby("band")["v"].mean()
    both = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
    diff = (both["b"] - both["a"]).to_numpy()
    bs = diff[np.random.default_rng(seed).integers(0, len(diff), (n, len(diff)))].mean(1)
    return dict(bands=int(len(both)), early=round(float(both["a"].mean()), 3), late=round(float(both["b"].mean()), 3), change=round(float(diff.mean()), 3),
                change_range=[round(float(np.percentile(bs, 2.5)), 3), round(float(np.percentile(bs, 97.5)), 3)])


def stands(t, col, top):
    """For every album the song with the most (or the least) of something: its place and the size of its album."""
    i = t.groupby("album")[col].idxmax() if top else t.groupby("album")[col].idxmin()
    return t.loc[i, ["n", "size", "band_key", "era", "style"]].reset_index(drop=True)


# ---------------------------------------------------------------------------------------------- the model that orders an album
def features(t):
    """What the model knows of a song: how it stands inside its album, whether it is the album's extreme in something, and the same
    again for albums from the years of the record (to 1989), whose two sides each had a beginning and an end."""
    X = [t["z_" + m].to_numpy() for m in MEASURES + OTHERS + ["minutes"]] + [t["energy"].to_numpy()]
    g = t.groupby("album")
    for col in ("energy", "minutes"):
        X += [(t[col] == g[col].transform("max")).to_numpy(float), (t[col] == g[col].transform("min")).to_numpy(float)]
    X.append((t["minutes"] < INTRO).to_numpy(float))
    X = np.array(X).T
    vinyl = (t["era"] <= 1).to_numpy(float)[:, None]
    return np.hstack([X, X * vinyl])


def softmax_fit(X, y, groups, ridge=1.0, steps=25):
    """One song of every album is the one looked for (y): weights that give it the highest score among the songs of its album.
    Newton steps on the likelihood of a choice among the songs of an album, with a ridge penalty."""
    w = np.zeros(X.shape[1])
    _, inv = np.unique(groups, return_inverse=True)
    n, starts = inv.max() + 1, np.r_[0, np.flatnonzero(np.diff(inv)) + 1]
    for _ in range(steps):
        s = X @ w
        e = np.exp(s - np.maximum.reduceat(s, starts)[inv])
        p = e / np.bincount(inv, e, n)[inv]
        g = X.T @ (y - p) - ridge * w
        m = np.add.reduceat(X * p[:, None], starts, axis=0)          # for every album the expected song
        H = (X * p[:, None]).T @ X - m.T @ m + ridge * np.eye(len(w))
        step = np.linalg.solve(H, g)
        w += step
        if np.abs(step).max() < 1e-7:
            break
    return w


def order_albums(t, X, w_first, w_last, w_place):
    """The model's order of every album: the pair of songs it likes best as opener and closer (never the same song for both), and the
    others by the place it expects them at. Returns the place it gives every song (1 the first)."""
    out = np.zeros(len(t), int)
    sf, sl, sp = X @ w_first, X @ w_last, X @ w_place
    for _, ix in t.groupby("album").indices.items():
        pair = sf[ix][:, None] + sl[ix][None, :]
        np.fill_diagonal(pair, -np.inf)
        i, j = np.unravel_index(np.argmax(pair), pair.shape)
        a, z = ix[i], ix[j]
        mid = ix[(ix != a) & (ix != z)]
        seq = [a] + list(mid[np.argsort(sp[mid], kind="stable")]) + [z]
        out[seq] = np.arange(1, len(seq) + 1)
    return out


def model(t):
    """Every album ordered by a model that has not seen its band."""
    X = features(t)
    X = (X - X.mean(0)) / np.where(X.std(0) > 0, X.std(0), 1)
    bands = np.array(sorted(t["band_key"].unique()))
    fold = dict(zip(bands, np.random.default_rng(SEED).permutation(len(bands)) % FOLDS))
    f = t["band_key"].map(fold).to_numpy()
    place = np.zeros(len(t), int)
    grp = t["album"].to_numpy()
    for k in range(FOLDS):
        tr, te = f != k, f == k
        wf = softmax_fit(X[tr], t["first"].to_numpy(float)[tr], grp[tr])
        wl = softmax_fit(X[tr], t["last"].to_numpy(float)[tr], grp[tr])
        mid = tr & ~t["first"].to_numpy() & ~t["last"].to_numpy()
        wp = np.linalg.solve(X[mid].T @ X[mid] + 10.0 * np.eye(X.shape[1]), X[mid].T @ (t["rel"].to_numpy()[mid] - 0.5))
        place[te] = order_albums(t[te].reset_index(drop=True), X[te], wf, wl, wp)
    return place


def rank_corr(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return float(np.corrcoef(a, b)[0, 1]) if len(a) > 1 else np.nan


def cmd_test(args):
    t, A, es = albums(args)
    res = dict(albums=int(len(A)), bands=int(A["band_id"].nunique()), songs=int(len(t)), sizes=dict(middle=float(A["size"].median()), fewest=FEWEST, most=MOST),
               chance=round(100 * float((1 / A["size"]).mean()), 1))
    print(f"albums {len(A):,} of {A['band_id'].nunique():,} bands, {len(t):,} songs; a song at one place by chance: {res['chance']} of 100")
    key = t["band_key"].to_numpy()
    # ---- 1. the shape: the first, the second, the middle, the one before the last, the last
    t["where"] = np.where(t["n"] == 1, "first", np.where(t["n"] == 2, "second", np.where(t["last"], "last", np.where(t["n"] == t["size"] - 1, "before_last", "middle"))))
    shape = {}
    for w in ("first", "second", "middle", "before_last", "last"):
        m = (t["where"] == w).to_numpy()
        e, er = ci(t["energy"].to_numpy()[m], key[m])
        l, lr = ci(t["z_minutes"].to_numpy()[m], key[m])
        shape[w] = dict(energy=e, energy_range=er, length=l, length_range=lr, minutes=round(float(t["minutes"][m].median()), 2), **{x: round(float(t["z_" + x][m].mean()), 3) for x in MEASURES + OTHERS})
    res["shape"] = shape
    top = t.groupby("album")["energy"]
    res["scale"] = dict(hardest=round(float(top.max().median()), 2), softest=round(float(top.min().median()), 2))       # what the figures mean: the extremes of an album in the middle case
    tenth = np.minimum((t["rel"] * 10).astype(int), 9)
    res["tenths"] = dict(energy=[round(float(v), 3) for v in t.groupby(tenth)["energy"].mean()], length=[round(float(v), 3) for v in t.groupby(tenth)["z_minutes"].mean()],
                         songs=[int(v) for v in t.groupby(tenth).size()])
    print("energy, length and minutes by place:", {w: (v["energy"], v["energy_range"], v["length"], v["minutes"]) for w, v in shape.items()})
    # ---- 1b. the opening: an intro is the softest thing on its album, so the albums that open with one are looked at apart
    full = t[~t["intro_album"]]
    lead = full[full["n"] == 1].sort_values("album")[["album", "band_key", "era", "style"]].copy()
    lead["lead"] = lead["album"].map(full[full["n"] == 1].set_index("album")["energy"] - full[full["n"] == 2].set_index("album")["energy"]).to_numpy()
    res["opening"] = dict(intro_albums=int(t[t["n"] == 1]["intro_album"].sum()), full=opening(full), intro=opening(t[t["intro_album"]]),
                          same_bands=same_bands(lead["lead"], lead["band_key"], lead["era"] <= 1, lead["era"] >= 2))
    mix = lead["style"].map(lead.groupby("style")["lead"].mean())      # what the styles alone would give: every album with the mean of its style
    old, new = (lead["era"] == 0).to_numpy(), (lead["era"] >= 2).to_numpy()
    res["opening"]["years"] = dict(before_1980=round(float(lead["lead"][old].mean()), 3), since_1990=round(float(lead["lead"][new].mean()), 3),
                                   before_1980_by_style=round(float(mix[old].mean()), 3), since_1990_by_style=round(float(mix[new].mean()), 3))
    op = res["opening"]
    print(f"   the lead of the first song before 1980 and since 1990: {op['years']['before_1980']} and {op['years']['since_1990']}; from the mix of styles alone {op['years']['before_1980_by_style']} and {op['years']['since_1990_by_style']}")
    print(f"the opening: {op['intro_albums']} albums open with a song under {INTRO:g} minutes; the others: first {op['full']['first']} {op['full']['first_range']}, second {op['full']['second']} {op['full']['second_range']}, "
          f"first minus second {op['full']['lead']} {op['full']['lead_range']}; with an intro: first {op['intro']['first']}, second {op['intro']['second']} {op['intro']['second_range']}")
    print(f"   the same bands on both sides of 1990 ({op['same_bands']['bands']}): the lead of the first song {op['same_bands']['early']} then {op['same_bands']['late']}, change {op['same_bands']['change']} {op['same_bands']['change_range']}")
    # ---- 2. where the extreme songs stand
    ex = {}
    for name, col, top in (("longest", "minutes", True), ("shortest", "minutes", False), ("softest", "energy", False), ("hardest", "energy", True)):
        x = stands(t, col, top)
        ex[name] = {}
        for wname, hit in (("first", x["n"] == 1), ("second", x["n"] == 2), ("last", x["n"] == x["size"])):
            v, r = ci(100.0 * hit.to_numpy(float), x["band_key"].to_numpy(), digits=1)
            ex[name][wname] = dict(of100=v, range=r)
    res["extremes"] = ex
    print("where the extreme songs stand (of 100 albums):", {k: {w: (v[w]["of100"], v[w]["range"]) for w in v} for k, v in ex.items()})
    # ---- 3. the years: the first song, intros, the second side of a record, the last song
    even = t[t["size"] % 2 == 0]
    at = lambda k: even[even["n"] == even["size"] // 2 + k].sort_values("album")
    step = at(1)[["album", "band_key", "era", "style"]].copy()
    for name, k in (("side", 1), ("earlier", 0), ("later", 2)):        # the first song of the second half against the song before it, and the same one place earlier and later
        step[name] = at(k)["energy"].to_numpy() - at(k - 1)["energy"].to_numpy()
    eras = []
    for e, name in enumerate(ERA_NAMES):
        g = t[t["era"] == e]
        if g["album"].nunique() < 30:
            continue
        k = g["band_key"].to_numpy()
        f1, last = g[g["n"] == 1], g[g["last"]]
        ten, even = g[g["size"] == 10], g[g["size"] % 2 == 0]
        a, b = even[even["n"] == even["size"] // 2 + 1].sort_values("album"), even[even["n"] == even["size"] // 2].sort_values("album")
        side, side_range = ci((a["energy"].to_numpy() - b["energy"].to_numpy()), a["band_key"].to_numpy())      # the opener of the second half against the song before it
        first, first_range = ci(f1["energy"].to_numpy(), f1["band_key"].to_numpy())
        intro, intro_range = ci(100.0 * (f1["minutes"] < INTRO).to_numpy(float), f1["band_key"].to_numpy(), digits=1)
        ll, ll_range = ci(last["z_minutes"].to_numpy(), last["band_key"].to_numpy())
        eras.append(dict(era=name, albums=int(g["album"].nunique()), first=first, first_range=first_range, second=round(float(g[g["n"] == 2]["energy"].mean()), 3), intro=intro, intro_range=intro_range,
                         last=round(float(last["energy"].mean()), 3), last_length=ll, last_length_range=ll_range, last_minutes=round(float(last["minutes"].median()), 2), other_minutes=round(float(g[~g["last"]]["minutes"].median()), 2),
                         side=side, side_range=side_range, side_albums=int(even["album"].nunique()),
                         **{f"side_{w}{x}": v for w in ("earlier", "later") for x, v in zip(("", "_range"), ci(step[step["era"] == e][w].to_numpy(), step[step["era"] == e]["band_key"].to_numpy()))},
                         full=opening(g[~g["intro_album"]]),
                         ten=dict(albums=int(ten["album"].nunique()), energy=[round(float(v), 3) for v in ten.groupby("n")["energy"].mean()]) if ten["album"].nunique() >= 40 else None))
    res["eras"] = eras
    # the years of the record (to 1989) against those of the CD (1990 to 2009): all albums, heavy metal alone, and the same bands
    rec, cd = (step["era"] <= 1).to_numpy(), step["era"].isin([2, 3]).to_numpy()
    k = step["band_key"].to_numpy()
    sides = {}
    for name, m in (("record", rec), ("disc", cd)):
        v, r = ci(step["side"].to_numpy()[m], k[m])
        sides[name] = dict(albums=int(m.sum()), side=v, range=r)
    v, r = ci(np.where(cd, step["side"], np.nan), k, np.where(rec, step["side"], np.nan))
    sides["change"], sides["change_range"] = v, r
    hv = step[step["style"] == "heavy"]
    sides["heavy"] = [dict(era=ERA_NAMES[int(e)], albums=int(len(x)), **dict(zip(("side", "range"), ci(x["side"].to_numpy(), x["band_key"].to_numpy())))) for e, x in hv.groupby("era") if len(x) >= 40]
    sides["same_bands"] = same_bands(step["side"], step["band_key"], rec, cd)
    res["sides"] = sides
    print(f"the step into the second half: to 1989 {sides['record']['side']} {sides['record']['range']} ({sides['record']['albums']} albums), 1990 to 2009 {sides['disc']['side']} {sides['disc']['range']} ({sides['disc']['albums']}), "
          f"change {sides['change']} {sides['change_range']}; heavy metal alone: {[(h['era'], h['side'], h['range']) for h in sides['heavy']]}; "
          f"the same bands ({sides['same_bands']['bands']}): {sides['same_bands']['early']} then {sides['same_bands']['late']}, change {sides['same_bands']['change']} {sides['same_bands']['change_range']}")
    for r in eras:
        print(f"  {r['era']:8s} n {r['albums']:4d}: first {r['first']:+.2f} ({r['first_range']}) second {r['second']:+.2f} | intro {r['intro']:4.1f}% {r['intro_range']} | second side {r['side']:+.2f} {r['side_range']} n {r['side_albums']} | "
              f"last {r['last']:+.2f}, length {r['last_length']:+.2f} {r['last_length_range']}, {r['last_minutes']} min against {r['other_minutes']}" + (f" | ten songs ({r['ten']['albums']}): {r['ten']['energy']}" if r["ten"] else ""))
        print(f"           one place earlier {r['side_earlier']:+.2f} {r['side_earlier_range']}, later {r['side_later']:+.2f} {r['side_later_range']} | without intros ({r['full']['albums']}): first {r['full']['first']:+.2f} {r['full']['first_range']}, "
              f"second {r['full']['second']:+.2f} {r['full']['second_range']}, first minus second {r['full']['lead']:+.2f} {r['full']['lead_range']}")
    # ---- 4. the styles
    res["styles"] = {}
    for s_, g in t.groupby("style"):
        if g["album"].nunique() < 60:
            continue
        x = stands(g, "minutes", True)
        two, end = g[g["n"] <= 2], g[g["last"]]
        start, start_range = ci(two["energy"].to_numpy(), two["band_key"].to_numpy())
        last, last_range = ci(end["energy"].to_numpy(), end["band_key"].to_numpy())
        res["styles"][s_] = dict(albums=int(g["album"].nunique()), start=start, start_range=start_range, last=last, last_range=last_range, full=opening(g[~g["intro_album"]]),
                                 last_length=round(float(g[g["last"]]["z_minutes"].mean()), 3), last_minutes=round(float(g[g["last"]]["minutes"].median()), 2), other_minutes=round(float(g[~g["last"]]["minutes"].median()), 2),
                                 longest_last=round(100 * float((x["n"] == x["size"]).mean()), 1), intro=round(100 * float((g[g["n"] == 1]["minutes"] < INTRO).mean()), 1))
    print("styles (start, last, minutes of the last and of the others, longest song last, intros):",
          {s_: (v["start"], v["start_range"], v["last"], v["last_range"], v["last_minutes"], v["other_minutes"], v["longest_last"], v["intro"]) for s_, v in res["styles"].items()})
    print("styles without intros (first, second, first minus second):", {s_: (v["full"]["first"], v["full"]["second"], v["full"]["lead"], v["full"]["lead_range"]) for s_, v in res["styles"].items()})
    # ---- 5. can a model put a shuffled album back in order?
    t["guess"] = model(t)
    ix = t.groupby("album").indices
    n_, g_ = t["n"].to_numpy(), t["guess"].to_numpy()
    per = pd.DataFrame(dict(first=[float(n_[i][g_[i] == 1][0] == 1) for i in ix.values()], last=[float(n_[i][g_[i] == len(i)][0] == len(i)) for i in ix.values()],
                            corr=[rank_corr(n_[i], g_[i]) for i in ix.values()], near=[float((np.abs(n_[i] - g_[i]) <= 1).mean()) for i in ix.values()]), index=list(ix.keys()))
    per["band_key"], per["era"], per["style"], per["size"] = A["band_id"].to_numpy(), A["era"].to_numpy(), A["style"].to_numpy(), A["size"].to_numpy()
    # what shuffling alone gives for "within one place": worked out for every album size
    rng = np.random.default_rng(1)
    luck_near = {n: float(np.mean([(np.abs(rng.permutation(n) - np.arange(n)) <= 1).mean() for _ in range(4000)])) for n in range(FEWEST, MOST + 1)}
    k = per["band_key"].to_numpy()
    f, fr = ci(100 * per["first"].to_numpy(), k, digits=1)
    l, lr = ci(100 * per["last"].to_numpy(), k, digits=1)
    c, cr = ci(per["corr"].to_numpy(), k)
    nr, nrr = ci(100 * per["near"].to_numpy(), k, digits=1)
    res["model"] = dict(first=f, first_range=fr, last=l, last_range=lr, corr=c, corr_range=cr, near=nr, near_range=nrr, near_luck=round(100 * float(per["size"].map(luck_near).mean()), 1), chance=res["chance"],
                        both=round(100 * float((per["first"] * per["last"]).mean()), 1),
                        by_era=[dict(era=ERA_NAMES[int(e)], albums=int(len(d)), first=round(100 * float(d["first"].mean()), 1), last=round(100 * float(d["last"].mean()), 1), corr=round(float(d["corr"].mean()), 3)) for e, d in per.groupby("era") if len(d) >= 30],
                        by_style={s_: dict(albums=int(len(d)), first=round(100 * float(d["first"].mean()), 1), last=round(100 * float(d["last"].mean()), 1), corr=round(float(d["corr"].mean()), 3)) for s_, d in per.groupby("style") if len(d) >= 60})
    md = res["model"]
    print(f"the model, on bands it has not seen: opener {md['first']} of 100 {md['first_range']}, closer {md['last']} {md['last_range']}, both {md['both']}; chance {md['chance']}; "
          f"order agrees {md['corr']} {md['corr_range']}; within one place {md['near']} {md['near_range']} against {md['near_luck']} by shuffling")
    print("   by years:", [(r["era"], r["first"], r["last"], r["corr"]) for r in md["by_era"]])
    print("   by style:", {s_: (v["first"], v["last"], v["corr"]) for s_, v in md["by_style"].items()})
    A["first_ok"], A["last_ok"], A["corr"], A["near"] = per["first"].to_numpy(), per["last"].to_numpy(), per["corr"].to_numpy(), per["near"].to_numpy()
    # ---- 6. albums many know: those the model orders best, and those that turn the usual order round
    known = A[(A["listeners"] >= KNOWN_LISTENERS) & (A["size"] >= LIST_SONGS) & ~A["style"].isin(["rock", "other"])]        # the lists stay with metal and its forerunners
    row = lambda r: dict(id=r.site_id, band=r.band, title=r.title, year=int(r.year), songs=int(r.size), corr=round(float(r.corr), 2), listeners=int(r.listeners))
    res["lists"] = dict(of=int(len(known)), with_=[row(r) for r in known.sort_values(["corr", "listeners"], ascending=[False, False]).head(12).itertuples()],
                        against=[row(r) for r in known.sort_values(["corr", "listeners"], ascending=[True, False]).head(12).itertuples()])
    print("ordered best:", [(r["band"], r["title"], r["corr"]) for r in res["lists"]["with_"][:8]])
    print("turned round:", [(r["band"], r["title"], r["corr"]) for r in res["lists"]["against"][:8]])
    out = Path(args.out or args.pack)
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "anatomy_test.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    t.to_pickle(out / "anatomy_songs.pkl")
    A.to_pickle(out / "anatomy_albums.pkl")
    print("TEST-DONE")


def cmd_export(args):
    """anatomy.json (the bands, the tests) and anatomy/<band>.json: each band's albums, song by song, with the place the model gives each."""
    sys.path.insert(0, str(HERE))
    from song_titles import song_title
    at = Path(args.out or args.pack)
    test = json.load(open(at / "anatomy_test.json", encoding="utf-8"))
    t, A = pd.read_pickle(at / "anatomy_songs.pkl"), pd.read_pickle(at / "anatomy_albums.pkl")
    on_map = {x["id"] for x in json.load(open(args.graph, encoding="utf-8"))["nodes"]} if args.graph else set()
    to = Path(args.to or at)
    if (to / "anatomy").exists():
        shutil.rmtree(to / "anatomy")
    (to / "anatomy").mkdir(parents=True)
    songs = {a: g for a, g in t.groupby("album")}
    bands, n_albums, n_songs, unnamed = [], 0, 0, 0
    for sid, g in A.groupby("site_id", sort=True):
        r, rows = g.iloc[0], []
        for a, x in g.sort_values(["year", "title"]).iterrows():
            tracks = []
            for q in songs[a].itertuples():
                name = song_title(q.title, x["band"], x["album"]) or ""
                if not name:                                 # a title the cleaner does not take for one ("666"): as it is written, if it is short and plain
                    raw = str(q.title).strip()
                    name = raw if re.fullmatch(r"[\w\s'&.,!?:()/+-]{1,48}", raw) else f"({q.n})"
                    unnamed += 1
                tracks.append([name, int(round(q.dur)), int(round(q.energy * 100)), int(q.guess)])
            rows.append([x["title"], int(x["year"]), tracks])
            n_songs += len(tracks)
        n_albums += len(rows)
        json.dump(rows, open(to / "anatomy" / f"{sid}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        bands.append([sid, r["band"], int(r["since"]), r["country"] or "", r["style"], int(sid in on_map), int(len(g))])
    out = dict(generated=time.strftime("%Y-%m-%d"), rule=dict(fewest=FEWEST, most=MOST, energy=MEASURES, intro_minutes=INTRO, eras=ERA_NAMES, list_listeners=KNOWN_LISTENERS, list_songs=LIST_SONGS),
               band_fields=["id", "name", "year", "country", "family", "on_map", "albums"], bands=bands, album_fields=["title", "year", "songs"], song_fields=["title", "seconds", "energy", "model"],
               counts=dict(albums=n_albums, songs=n_songs, bands=len(bands)), test=test)
    json.dump(out, open(to / "anatomy.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    size = sum(f.stat().st_size for f in (to / "anatomy").glob("*.json"))
    print(f"EXPORT-DONE {len(bands):,} bands, {n_albums:,} albums, {n_songs:,} songs ({unnamed} without a readable title); anatomy.json {os.path.getsize(to / 'anatomy.json') // 1024} KB, {len(bands)} band files {size // 1024} KB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["test", "export"])
    ap.add_argument("--pack", default="", help="folder written by `essential.py pack`")
    ap.add_argument("--windows", default=str(ROOT / "two_halves" / "windows.npz"), help="both windows of every track, of `two_halves.py prep`")
    ap.add_argument("--positions", default=str(ROOT / "anatomy" / "positions.parquet"), help="tid, disc, track_no of every track")
    ap.add_argument("--reference", default=str(HERE.parents[1] / "reference-data"), help="discographies.csv, album_listeners.csv")
    ap.add_argument("--graph", default="", help="export: the published graph.json, for the links to the band pages")
    ap.add_argument("--out", default="", help="folder for the results, else the pack's")
    ap.add_argument("--to", default="", help="export: folder for anatomy.json and anatomy/, else --out")
    args = ap.parse_args()
    {"test": cmd_test, "export": cmd_export}[args.cmd](args)
