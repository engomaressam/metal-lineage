#!/usr/bin/env python3
"""The Ship of Theseus Band: is it still the same band after its members have changed?

  test     how far two albums of one band stand apart, on the whole recording and on each separated instrument, against the years between
           them and against who was replaced in between: theseus_test.json in the folder of --out, and the tables of albums and pairs
  export   theseus.json for the page: the bands with their albums (how far each stands from the band's first two) and their members

Everything runs from files: the separated tracks with their vectors (`dream_band.py prep`: tracks.parquet, parts.npz), the pack of
`essential.py pack` (the bands' styles, the songs as they are filed now), the descriptors of the separated instruments (how much singing
a song has) and reference-data (band_members.csv, shared_members.csv, discographies.csv, album_listeners.csv).

The measure is the one of the dream band and of the fingerprints: directions in which bands differ, on the whole recording and on each of
four separated instruments. It is always taught on other bands than the one it is used on, and bands that share a musician stay together.
An album is the mean of its separated songs (two or more; three in most cases). The distance between two albums is 1 minus the cosine of
their vectors, and it is read on a scale of its own for every part: 0 is where two albums of one band stand that came out a year apart
at most with the same player, 100 is where two albums of different bands of one style stand.

Who played is MusicBrainz's list of members, by years: a member belongs to an album when the album's year lies between the member's
first and last year in the band. A role "stayed" between two albums when the same people hold it on both and none of them joined or left
in one of the two years; it "changed" when nobody holds it on both; everything between is "partly".
"""
import argparse
import json
import os
import re
import sys
import time
import warnings
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, os.environ.get("MODEL_THREADS", "2"))
import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
HERE = Path(__file__).resolve().parent
ROLES = ["vocals", "guitar", "bass", "drums"]          # the four roles, each heard on its own separated instrument
PARTS = ROLES + ["overall"]                            # and the whole recording
GAPS = [-1, 1, 3, 6, 10, 15, 99]                       # years between two albums
GAP_NAMES = ["0 to 1", "2 to 3", "4 to 6", "7 to 10", "11 to 15", "16 and more"]
CREW = [(0, 0, "nobody"), (0.5, 1, "one"), (1.5, 2, "two"), (2.5, 4, "three or four")]      # roles replaced; a role replaced partly counts half
MIN_SONGS = 2             # separated songs of an album, for one vector
FAR_YEARS = 3             # "another band": of the same style, an album from within this many years
FOLDS, SEED = 5, 0
MIN_ALBUMS = 3            # a band is shown on the page with this many studio albums
KNOWN_LISTENERS = 500     # the lists name bands with an album that this many people have played
LATE = 8                  # years between a band's first and last albums, for the lists


# ---------------------------------------------------------------------------------------------- albums and their vectors
def prepare(args):
    """A: the studio albums with separated songs, in the order of each band's catalogue; AV[part], AN[part]: one vector an album (length
    one) and the songs it rests on."""
    sys.path.insert(0, str(HERE))
    import dream_band as db
    import essential as es
    from album_titles import SHOWN
    ref = Path(args.reference)
    t = pd.read_parquet(args.tracks)
    Z = dict(np.load(args.parts))
    now = pd.read_parquet(Path(args.pack) / "songs.parquet").set_index("tid")
    info = pd.read_parquet(Path(args.pack) / "bands.parquet").set_index("band_id")
    here = t["tid"].isin(now.index).to_numpy()
    namesake = t["tid"].map(now["namesake"]).to_numpy()
    ok = here & ~np.array([bool(x) if x == x and x is not None else True for x in namesake]) & ~t["is_image"].to_numpy(bool)
    band = t["tid"].map(now["band_id"]).where(here, t["band_id"]).to_numpy()            # a band filed twice is one band
    t = t.assign(band_now=band, site_id=t["tid"].map(now["site_id"]).to_numpy(), band=t["tid"].map(now["band"]).where(here, t["band"]).to_numpy())     # the band's public name
    rel = t["release_id"].to_numpy()
    use = {p: ok.copy() for p in PARTS}
    pres = pd.read_parquet(args.stems, columns=["vox_presence"])["vox_presence"].reindex(t["tid"]).to_numpy(float)
    use["vocals"] &= np.nan_to_num(pres) >= db.MIN_SINGING                              # a song with hardly any singing says nothing about the voice
    # bands that share a musician stay in one fold: the measure must not know a band through its members
    sh = pd.read_csv(ref / "shared_members.csv", dtype=str)
    bands = sorted(set(band[ok]))
    fold, biggest = db.folds(bands, list(zip(sh["band_a_id"], sh["band_b_id"])), n=FOLDS, seed=SEED)
    f = np.array([fold.get(b, -1) for b in band])
    V = {}
    for part in PARTS:
        X = db.features(part, Z)
        out = np.zeros((len(t), db.DIMS), np.float32)
        for k in range(FOLDS):
            tr, te = use[part] & (f != k) & (f >= 0), f == k
            Xc = X - X[tr].mean(0)
            out[te] = db.unit(Xc[te] @ db.lda(Xc[tr], band[tr], db.DIMS, db.SHRINK, rel[tr], db.ALBUMS))
        V[part] = out
    # the studio albums, as MusicBrainz knows them
    r = t[ok].groupby("release_id").agg(band_id=("band_now", "first"), band=("band", "first"), site_id=("site_id", "first"), album=("album", "first"),
                                        album_norm=("album_norm", "first"), y=("year_fixed", "min"), n=("tid", "size")).reset_index()
    D = pd.read_csv(ref / "discographies.csv", dtype=str).fillna("")
    m = es.match(r, D)
    studio = lambda c: c is not None and c.primary_type == "Album" and not c.secondary_types and not re.search(r"\bdemo\b", c.title, re.I)
    r["rg"] = [c.release_group_id if studio(c) else "" for c in m]
    r["title"] = [SHOWN.get(c.title, c.title) if c is not None else "" for c in m]
    r["year"] = [int(c.y or y) if c is not None else 0 for c, y in zip(m, r["y"])]
    A = r[r["rg"] != ""].sort_values(["n", "release_id"], ascending=[False, True]).drop_duplicates("rg").reset_index(drop=True)
    day = D.drop_duplicates("release_group_id").set_index("release_group_id")["first_release_date"]
    A["day"] = [d if len(d) >= 7 else f"{y}-07-01" for d, y in zip(A["rg"].map(day).fillna(""), A["year"])]
    A = A.sort_values(["band_id", "day", "title"]).reset_index(drop=True)
    A["style"], A["country"], A["since"] = A["band_id"].map(info["family"]), A["band_id"].map(info["country"]), A["band_id"].map(info["year"])
    A["band"] = A.groupby("band_id")["band"].transform("first")
    A["fold"] = A["band_id"].map(fold).fillna(-1).astype(int)              # the measure of an album is the one that did not learn from its band
    heard = pd.read_csv(ref / "album_listeners.csv").set_index("release_group_id")["listeners"]
    A["listeners"] = heard.reindex(A["rg"]).fillna(0).astype(int).to_numpy()
    at = pd.Series(np.arange(len(A)), index=A["release_id"]).reindex(t["release_id"]).to_numpy()
    AV, AN = {}, {}
    for part in PARTS:
        k = use[part] & np.isfinite(at)
        M = np.zeros((len(A), db.DIMS))
        np.add.at(M, at[k].astype(int), V[part][k])
        n = np.bincount(at[k].astype(int), minlength=len(A))
        M[n < MIN_SONGS] = 0
        AV[part], AN[part] = db.unit(M), n
    print(f"separated tracks {len(t):,}, of them usable {int(ok.sum()):,}; bands {len(bands):,} in {FOLDS} parts (the largest group joined by musicians: {biggest}); "
          f"studio albums {len(A):,} of {A['band_id'].nunique():,} bands; with a vector: " + ", ".join(f"{p} {int((AN[p] >= MIN_SONGS).sum()):,}" for p in PARTS))
    return A, AV, AN, dict(tracks=int(len(t)), usable=int(ok.sum()))


# ---------------------------------------------------------------------------------------------- who played
def members(ref, with_albums):
    """P: one row for every member and role of the four (band, person, name, role, first year, last year); strict: the bands in whose list
    every member has an instrument and a first year. A guest ("additional") is no member. A member without an instrument gets the one
    the same person holds in other bands, when that is one only."""
    sys.path.insert(0, str(HERE))
    import dream_band as db
    mem = pd.read_csv(ref / "band_members.csv", dtype=str).fillna("")
    mem = mem[mem["band_id"].isin(with_albums)]
    known = {}
    for q in pd.read_csv(ref / "band_members.csv", dtype=str).fillna("").itertuples():
        known.setdefault(q.member_mbid, set()).update(db.roles_of(q.role))
    rows, loose = [], set()
    for q in mem.itertuples():
        words = [x.strip().lower() for x in q.role.split(";") if x.strip()]
        if "additional" in words:
            continue
        rs = db.roles_of(q.role)
        other = [x for x in words if x not in ("original", "eponymous", "background vocals") and not db.roles_of(x)]
        if not rs and not other:
            if len(known[q.member_mbid]) == 1:
                rs = set(known[q.member_mbid])
            else:
                loose.add(q.band_id)
                continue
        a, z = db.year(q.begin), db.year(q.end)
        if a is None:
            loose.add(q.band_id)
        for x in sorted(rs):
            rows.append((q.band_id, q.member_mbid, q.member, x, a, z))
    P = pd.DataFrame(rows, columns=["band_id", "who", "name", "role", "a", "z"]).drop_duplicates(["band_id", "who", "role", "a", "z"]).reset_index(drop=True)
    return P, set(mem["band_id"]) - loose


class Lines:
    """Who held a role in a band in a year."""

    def __init__(self, P):
        self.by = {k: g for k, g in P.groupby(["band_id", "role"])}

    def at(self, band, role, y):
        """The holders in the year y, and those of them who neither joined nor left in that year; None when a member of that role has no first year."""
        g = self.by.get((band, role))
        if g is None or g["a"].isna().any():
            return None, None
        return (frozenset(g[(g["a"] <= y) & (g["z"].isna() | (g["z"] >= y))]["who"]), frozenset(g[(g["a"] < y) & (g["z"].isna() | (g["z"] > y))]["who"]))

    def between(self, band, role, y1, y2):
        """same, changed, partly, or None when it is not known."""
        (l1, s1), (l2, s2) = self.at(band, role, y1), self.at(band, role, y2)
        if l1 is None or l2 is None or not l1 or not l2:
            return None
        if l1 == l2 and s1 == s2 and l1 == s1:
            return "same"
        return "changed" if not (l1 & l2) else "partly"


def pairs(A, AV, AN, lines, strict):
    """Every two albums of one band: the years between them, how far they stand apart on every part, and what happened to every role."""
    recs = []
    for b, g in A.groupby("band_id"):
        if len(g) < 2:
            continue
        ix, ys = g.index.to_numpy(), g["year"].to_numpy()
        for i in range(len(ix)):
            for j in range(i + 1, len(ix)):
                rec = dict(band_id=b, i=int(ix[i]), j=int(ix[j]), gap=int(ys[j] - ys[i]), strict=b in strict)
                for p in PARTS:
                    if AN[p][ix[i]] >= MIN_SONGS and AN[p][ix[j]] >= MIN_SONGS:
                        rec["d_" + p] = 1 - float(AV[p][ix[i]] @ AV[p][ix[j]])
                for role in ROLES:
                    rec["s_" + role] = lines.between(b, role, int(ys[i]), int(ys[j]))
                recs.append(rec)
    Q = pd.DataFrame(recs)
    for p in PARTS:
        if "d_" + p not in Q:
            Q["d_" + p] = np.nan
    Q["gapc"] = pd.cut(Q["gap"], GAPS, labels=False)
    S = Q[["s_" + x for x in ROLES]]
    Q["known"] = S.notna().all(1)
    Q["replaced"] = (S == "changed").sum(1) + 0.5 * (S == "partly").sum(1)
    Q["crew"] = -1
    for k, (lo, hi, _) in enumerate(CREW):
        Q.loc[Q["known"] & (Q["replaced"] >= lo) & (Q["replaced"] <= hi), "crew"] = k
    return Q


def far_apart(A, AV, AN, n=1500000, seed=0):
    """Two albums of different bands of one style: how far apart, within FAR_YEARS years (the 100 of the scale) and by the years between them.
    Both albums are taken from the same part of the bands: only then were they measured with the same taught measure."""
    rng = np.random.default_rng(seed)
    band, style, year, fold = A["band_id"].to_numpy(), A["style"].to_numpy(), A["year"].to_numpy(), A["fold"].to_numpy()
    far, by_gap = {}, {}
    for p in PARTS:
        okA = np.where(AN[p] >= MIN_SONGS)[0]
        a, b = rng.choice(okA, n), rng.choice(okA, n)
        k = (band[a] != band[b]) & (style[a] == style[b]) & (fold[a] == fold[b])
        d, g = 1 - (AV[p][a[k]] * AV[p][b[k]]).sum(1), np.abs(year[a[k]] - year[b[k]])
        far[p] = float(d[g <= FAR_YEARS].mean())
        c = np.digitize(g, GAPS[1:-1], right=True)
        by_gap[p] = [round(float(d[c == x].mean()), 3) for x in range(len(GAP_NAMES))]
    return far, by_gap


def ci(v, key, w=None, n=2000, seed=0, digits=3):
    """The mean of v, and where 95 of 100 such means lie when the bands (key) are drawn again. With w: the mean of v minus the mean of w,
    both from the same draw. Rows that are not numbers are left out."""
    v = np.asarray(v, float)
    if not len(v):
        return None, [None, None]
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


def inside(X, n=300, seed=0):
    """Inside bands: the distance of the whole recording on the years apart (their logarithm) and on the share of the four roles replaced.
    Returns the two slopes with their ranges (bands drawn again)."""
    def fit(d):
        dm = lambda c: (d[c] - d.groupby("band_id")[c].transform("mean")).to_numpy()
        return np.linalg.lstsq(np.c_[dm("lg"), dm("share")], dm("pct"), rcond=None)[0]
    b = fit(X)
    rng, names = np.random.default_rng(seed), X["band_id"].unique()
    grp = {k: g for k, g in X.groupby("band_id")}
    bs = np.array([fit(pd.concat([grp[k].assign(band_id=f"{k}-{i}") for i, k in enumerate(rng.choice(names, len(names)))])) for _ in range(n)])
    rg = lambda k: [round(float(np.percentile(bs[:, k], q)), 1) for q in (2.5, 97.5)]
    return dict(pairs=int(len(X)), bands=int(len(names)), per_log_year=round(float(b[0]), 1), per_log_year_range=rg(0), all_four=round(float(b[1]), 1), all_four_range=rg(1))


def own_part(Q, key, points):
    """For every role: pairs in which its holders changed while at least one other role stayed. The role's own instrument against the
    instruments of the roles that stayed, both read against pairs of the same years apart in which the holders stayed; and the same
    difference where the role stayed, which is what the difference of the two instruments is without any change. The four instruments
    are compared in the distances as they are (their spreads are the same); the result is written in points of the role's own scale
    (`points`: what one unit of distance is worth there)."""
    out = {}
    for p in ROLES:
        others = [x for x in ROLES if x != p]
        zo = np.where(np.array([(Q["s_" + x] == "same").to_numpy() for x in others]), np.array([Q["r_" + x].to_numpy() for x in others]), np.nan) * points[p]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ctrl = np.nanmean(zo, 0)
        own = Q["r_" + p].to_numpy() * points[p]
        fine = np.isfinite(ctrl) & np.isfinite(own)
        ch, st = (Q["s_" + p] == "changed").to_numpy() & fine, (Q["s_" + p] == "same").to_numpy() & fine
        o, orr = ci(own[ch], key[ch], digits=1)
        c, cr = ci(ctrl[ch], key[ch], digits=1)
        d, dr = ci(np.where(ch, own - ctrl, np.nan), key, np.where(st, own - ctrl, np.nan), digits=1)
        out[p] = dict(pairs=int(ch.sum()), bands=int(len(set(key[ch]))), own=o, own_range=orr, stayed=c, stayed_range=cr, difference=d, difference_range=dr)
    return out


def cmd_test(args):
    t0 = time.time()
    A, AV, AN, counts = prepare(args)
    ref = Path(args.reference)
    P, strict = members(ref, set(A["band_id"]))
    lines = Lines(P)
    Q = pairs(A, AV, AN, lines, strict)
    key = Q["band_id"].to_numpy()
    far, far_by_gap = far_apart(A, AV, AN)
    res = dict(albums=int(len(A)), bands=int(A["band_id"].nunique()), **counts, bands_with_members=int(P["band_id"].nunique()), bands_strict=int(len(strict & set(A["band_id"]))),
               members=int(P["who"].nunique()), pairs=int(len(Q)), pairs_known=int(Q["known"].sum()), bands_known=int(Q[Q["known"]]["band_id"].nunique()),
               gaps=GAP_NAMES, crew=[c[2] for c in CREW])
    print(f"members of the four roles: {P['who'].nunique():,} people in {P['band_id'].nunique()} bands ({res['bands_strict']} with every member's instrument and first year); "
          f"pairs of albums of one band {len(Q):,}; all four roles known in {res['pairs_known']:,} pairs of {res['bands_known']} bands")
    # ---- the scale of every part: 0 = two albums a year apart at most with the same holder, 100 = another band of the style
    near, scale, spread = {}, {}, {}
    for p in PARTS:
        same = (Q["s_" + p] == "same") if p != "overall" else (Q["crew"] == 0)
        near[p] = float(Q[same & (Q["gap"] <= 1)]["d_" + p].mean())
        Q["p_" + p] = 100 * (Q["d_" + p] - near[p]) / (far[p] - near[p])
        usual = Q[same].groupby("gapc")["p_" + p].mean()                 # what the years alone do, where the holder stayed
        Q["x_" + p] = Q["p_" + p] - Q["gapc"].map(usual)
        Q["r_" + p] = Q["d_" + p] - Q["gapc"].map(Q[same].groupby("gapc")["d_" + p].mean())      # the same in the distance as it is
        spread[p] = float(Q[same]["d_" + p].std())
        scale[p] = dict(near=round(near[p], 3), far=round(far[p], 3), spread=round(spread[p], 3), other_bands_by_years=far_by_gap[p], stayed_by_years=[round(float(usual.get(k, np.nan)), 1) for k in range(len(GAP_NAMES))])
    res["scale"] = scale
    print("the scale (distance at 0 and at 100, and the spread of the distance where the holder stayed):", {p: (v["near"], v["far"], v["spread"]) for p, v in scale.items()})
    print("two albums of different bands of one style, by years apart:", {p: v["other_bands_by_years"] for p, v in scale.items()})
    # ---- 1. the years: nobody replaced
    K = Q[Q["known"]]
    years = []
    for k, name in enumerate(GAP_NAMES):
        m = ((Q["crew"] == 0) & (Q["gapc"] == k) & Q["p_overall"].notna()).to_numpy()
        v, r = ci(Q["p_overall"].to_numpy()[m], key[m], digits=1)
        years.append(dict(years=name, pairs=int(m.sum()), bands=int(len(set(key[m]))), moved=v, range=r))
    res["years"] = years
    print("nobody replaced, the whole recording by years apart:", [(y["years"], y["moved"], y["range"], y["pairs"]) for y in years])
    # ---- 2. the crew: at equal years apart, by how many of the four roles were replaced
    crew, table = [], []
    for k, (lo, hi, name) in enumerate(CREW):
        m = ((Q["crew"] == k) & Q["x_overall"].notna()).to_numpy()
        v, r = ci(Q["x_overall"].to_numpy()[m], key[m], digits=1)
        crew.append(dict(replaced=name, pairs=int(m.sum()), bands=int(len(set(key[m]))), years_apart=round(float(Q["gap"].to_numpy()[m].mean()), 1), added=v, range=r))
        row = []
        for g in range(len(GAP_NAMES)):
            mm = m & (Q["gapc"] == g).to_numpy()
            row.append(dict(pairs=int(mm.sum()), moved=round(float(Q["p_overall"].to_numpy()[mm].mean()), 1) if mm.sum() >= 20 else None))
        table.append(row)
    res["crew_added"], res["crew_by_years"] = crew, table
    m = ((Q["crew"] >= 2) & Q["x_overall"].notna()).to_numpy()            # two or more together
    v, r = ci(Q["x_overall"].to_numpy()[m], key[m], digits=1)
    res["two_or_more"] = dict(pairs=int(m.sum()), bands=int(len(set(key[m]))), added=v, range=r, by_years=[])
    for g in range(len(GAP_NAMES)):
        mm = m & (Q["gapc"] == g).to_numpy()
        vv, rr = ci(Q["p_overall"].to_numpy()[mm], key[mm], digits=1)
        res["two_or_more"]["by_years"].append(dict(pairs=int(mm.sum()), bands=int(len(set(key[mm]))), moved=vv, range=rr))
    print("two or more replaced:", res["two_or_more"]["added"], res["two_or_more"]["range"], "| by years apart:", [(x["moved"], x["range"], x["pairs"]) for x in res["two_or_more"]["by_years"]])
    print("at equal years apart, added by replacing:", [(c["replaced"], c["added"], c["range"], c["pairs"], c["bands"]) for c in crew])
    for c, row in zip(CREW, table):
        print(f"   {c[2]:14s}", [(x["moved"], x["pairs"]) for x in row])
    # ---- 3. inside bands: years and crew together
    X = K[K["p_overall"].notna()].assign(lg=lambda d: np.log1p(d["gap"]), share=lambda d: d["replaced"] / 4, pct=lambda d: d["p_overall"])
    res["inside"] = dict(all=inside(X), strict=inside(X[X["strict"]]))
    for k, v in res["inside"].items():
        print(f"inside bands ({k}: {v['pairs']} pairs, {v['bands']} bands): per log-year {v['per_log_year']} {v['per_log_year_range']}; all four replaced against none {v['all_four']} {v['all_four_range']}")
    # ---- 4. the role's own instrument against the instruments of those who stayed
    points = {p: 100 / (far[p] - near[p]) for p in ROLES}
    res["own_part"] = dict(all=own_part(Q, key, points), strict=own_part(Q[Q["strict"]], Q[Q["strict"]]["band_id"].to_numpy(), points))
    for k, v in res["own_part"].items():
        print(f"a role changed, another stayed ({k}):")
        for p, x in v.items():
            print(f"   {p:7s} {x['pairs']:5d} pairs, {x['bands']:3d} bands | own instrument {x['own']} {x['own_range']} | instruments of those who stayed {x['stayed']} {x['stayed_range']} | difference {x['difference']} {x['difference_range']}")
    # ---- 5. spill-over: the instrument of somebody who stayed, when somebody else left
    spill = {}
    for p in ROLES:
        m = ((Q["s_" + p] == "same") & Q["known"] & (Q["replaced"] >= 1) & Q["x_" + p].notna()).to_numpy()
        v, r = ci(Q["x_" + p].to_numpy()[m], key[m], digits=1)
        spill[p] = dict(pairs=int(m.sum()), bands=int(len(set(key[m]))), moved=v, range=r)
    res["spill"] = spill
    print("stayed while another changed:", {p: (v["moved"], v["range"], v["pairs"]) for p, v in spill.items()})
    # ---- 6. every band: its albums against its first two, and what is usual for the years (all pairs of one band, whoever played)
    usual = {p: Q.groupby("gapc")["p_" + p].mean() for p in PARTS}
    mid = [0.5, 2.5, 5, 8.5, 13, 22]                                         # the middle of each span of years, for a line between them
    usual_at = {p: (lambda g, p=p: float(np.interp(g, mid, [usual[p].get(k, np.nan) for k in range(len(mid))]))) for p in PARTS}
    res["usual"] = {p: [round(float(usual[p].get(k, np.nan)), 1) for k in range(len(mid))] for p in PARTS}
    res["usual_at"] = mid
    D = {p: {(r.i, r.j): getattr(r, "p_" + p) for r in Q[["i", "j", "p_" + p]].itertuples()} for p in PARTS}
    rows, bands = [], []
    for b, g in A.groupby("band_id"):
        ix, ys = g.index.to_numpy(), g["year"].to_numpy()
        if len(ix) < MIN_ALBUMS:
            continue
        y0 = float(ys[:2].mean())
        for n_, (a, y) in enumerate(zip(ix, ys)):
            rec = dict(band_id=b, a=int(a), k=n_)
            for p in PARTS:
                to = [D[p].get((int(x), int(a))) if x < a else D[p].get((int(a), int(x))) for x in ix[:2] if x != a]
                to = [v for v in to if v is not None and v == v]
                rec[p] = float(np.mean(to)) if to else np.nan
            rec["usual"] = usual_at["overall"](abs(y - (ys[1] if n_ == 0 else ys[0] if n_ == 1 else y0)))
            rows.append(rec)
        # the first two albums against the last two
        early, late = ix[:2], ix[-2:] if len(ix) >= 4 else ix[-1:]
        dd = [(D["overall"].get((int(i), int(j))), int(A["year"].iloc[j] - A["year"].iloc[i])) for i in early for j in late if i < j]
        dd = [(v, gp) for v, gp in dd if v is not None and v == v]
        st = {role: lines.between(b, role, int(ys[0]), int(ys[-1])) for role in ROLES}
        known = sum(v is not None for v in st.values())
        bands.append(dict(band_id=b, albums=int(len(ix)), span=int(ys[-1] - ys[0]), known=known, replaced=sum(v == "changed" for v in st.values()) + 0.5 * sum(v == "partly" for v in st.values()),
                          moved=float(np.mean([v for v, _ in dd])) if dd else np.nan, usual=float(np.mean([usual_at["overall"](gp) for _, gp in dd])) if dd else np.nan,
                          listeners=int(g["listeners"].max()), **{"s_" + r_: st[r_] for r_ in ROLES}))
    R, B = pd.DataFrame(rows), pd.DataFrame(bands)
    # how far one value can be trusted: an album read twice (against the band's first album and against its second), and a band read
    # twice (its first against its last album, its second against the one before the last)
    get = lambda a, b_: D["overall"].get((int(min(a, b_)), int(max(a, b_))), np.nan)
    one, two, far1, far2 = [], [], [], []
    for b, g in A.groupby("band_id"):
        ix = g.index.to_numpy()
        for k in range(2, len(ix)):
            one.append(get(ix[0], ix[k])); two.append(get(ix[1], ix[k]))
        if len(ix) >= 4:
            far1.append(get(ix[0], ix[-1])); far2.append(get(ix[1], ix[-2]))
    corr = lambda a, b_: (lambda a, b_, ok: (round(float(np.corrcoef(a[ok], b_[ok])[0, 1]), 2), int(ok.sum())))(np.array(a, float), np.array(b_, float), np.isfinite(np.array(a, float)) & np.isfinite(np.array(b_, float)))
    (ra, na), (rb, nb_) = corr(one, two), corr(far1, far2)
    res["reliable"] = dict(album=ra, albums=na, album_mean=round(2 * ra / (1 + ra), 2), band=rb, bands=nb_, band_mean=round(4 * rb / (1 + 3 * rb), 2))
    print(f"read twice: an album {ra} ({na:,} albums; the mean of the two readings about {res['reliable']['album_mean']}), a band {rb} ({nb_} bands; the mean of four pairs about {res['reliable']['band_mean']})")
    B = B.merge(A.groupby("band_id").agg(band=("band", "first"), site_id=("site_id", "first"), style=("style", "first"), country=("country", "first"), since=("since", "first")).reset_index(), on="band_id")
    res["page"] = dict(bands=int(len(B)), albums=int(len(R)), with_members=int((B["known"] > 0).sum()), all_four=int((B["known"] == 4).sum()))
    print(f"the page: {len(B)} bands with {MIN_ALBUMS} studio albums or more, {len(R):,} albums; some role known for {res['page']['with_members']}, all four for {res['page']['all_four']}")
    # ---- 7. the lists: most replaced and least moved; nobody replaced and most moved
    L = B[(B["known"] == 4) & (B["listeners"] >= KNOWN_LISTENERS) & (B["span"] >= LATE) & B["moved"].notna() & ~B["style"].isin(["rock", "other"])].copy()
    L["extra"] = L["moved"] - L["usual"]
    row = lambda r: dict(id=r.site_id, band=r.band, albums=int(r.albums), years=int(r.span), replaced=float(r.replaced), moved=round(float(r.moved), 1), usual=round(float(r.usual), 1))
    ships = L[L["replaced"] >= 3].sort_values("extra")
    crews = L[L["replaced"] <= 1].sort_values("extra", ascending=False)
    print("   bands by roles replaced between the first and the last album:", L["replaced"].value_counts().sort_index().to_dict())
    res["lists"] = dict(of=int(len(L)), replaced_three=int(len(ships)), replaced_one_at_most=int(len(crews)), ships=[row(r) for r in ships.head(12).itertuples()], same_crew=[row(r) for r in crews.itertuples()])
    v, r = ci((ships["moved"] - ships["usual"]).to_numpy(), ships["band_id"].to_numpy(), digits=1)
    v0, r0 = ci((crews["moved"] - crews["usual"]).to_numpy(), crews["band_id"].to_numpy(), digits=1)
    res["lists"]["ships_extra"], res["lists"]["ships_extra_range"], res["lists"]["same_crew_extra"], res["lists"]["same_crew_extra_range"] = v, r, v0, r0
    print(f"bands many know with all four roles known and {LATE} years or more between first and last album: {len(L)}; three or more roles replaced {len(ships)} (against the usual {v} {r}); one at most {len(crews)} ({v0} {r0})")
    print("   most replaced, least moved:", [(x["band"], x["replaced"], x["moved"], x["usual"]) for x in res["lists"]["ships"][:10]])
    print("   one replaced at most, most moved:", [(x["band"], x["years"], x["moved"], x["usual"]) for x in res["lists"]["same_crew"][:10]])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "theseus_test.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    A.to_pickle(out / "theseus_albums.pkl"); R.to_pickle(out / "theseus_rows.pkl"); B.to_pickle(out / "theseus_bands.pkl"); P.to_pickle(out / "theseus_members.pkl"); Q.to_pickle(out / "theseus_pairs.pkl")
    print(f"TEST-DONE {time.time() - t0:.0f} s")


def cmd_export(args):
    """theseus.json: the bands, their albums (how far each stands from the band's first two, on the whole recording and on each instrument),
    their members with their years, and the tests."""
    at = Path(args.out)
    test = json.load(open(at / "theseus_test.json", encoding="utf-8"))
    A, R, B, P = (pd.read_pickle(at / f"theseus_{n}.pkl") for n in ("albums", "rows", "bands", "members"))
    on_map = {x["id"] for x in json.load(open(args.graph, encoding="utf-8"))["nodes"]} if args.graph else set()
    B = B.sort_values(["band", "band_id"]).reset_index(drop=True)
    num = lambda v: None if v != v else int(np.sign(v) * np.floor(abs(float(v)) + 0.5))        # a half goes away from nought, as the page rounds
    bands, albums, people = [], [], []
    for n, b in enumerate(B.itertuples()):
        bands.append([b.site_id, b.band, int(b.since), b.country or "", b.style, int(b.site_id in on_map), int(b.albums), int(b.known), float(b.replaced), num(b.moved), num(b.usual),
                      [None if getattr(b, "s_" + r) is None else ("same", "partly", "changed").index(getattr(b, "s_" + r)) for r in ROLES]])
        for r in R[R["band_id"] == b.band_id].sort_values("k").itertuples():
            x = A.loc[r.a]
            albums.append([n, x["title"], int(x["year"]), num(r.overall), num(r.vocals), num(r.guitar), num(r.bass), num(r.drums), num(r.usual)])
        g = P[(P["band_id"] == b.band_id) & P["a"].notna()]
        years = sorted({int(y) for y in A[A["band_id"] == b.band_id]["year"]})
        for (role, who), m in sorted(g.groupby(["role", "who"]), key=lambda kv: (ROLES.index(kv[0][0]), kv[1]["a"].min(), kv[1]["name"].iloc[0])):
            terms = sorted({(int(a), None if z != z else int(z)) for a, z in zip(m["a"], m["z"])}, key=lambda x: x[0])
            if any(a <= y <= (9999 if z is None else z) for a, z in terms for y in years):          # only who was there in the year of an album
                people.append([n, m["name"].iloc[0], ROLES.index(role), [list(x) for x in terms]])
    out = dict(generated=time.strftime("%Y-%m-%d"), rule=dict(roles=ROLES, songs=MIN_SONGS, albums=MIN_ALBUMS, far_years=FAR_YEARS, list_listeners=KNOWN_LISTENERS, list_years=LATE),
               band_fields=["id", "name", "year", "country", "family", "on_map", "albums", "roles_known", "roles_replaced", "moved", "usual", "roles"],
               bands=bands, album_fields=["band", "title", "year", "overall", "vocals", "guitar", "bass", "drums", "usual"], albums=albums,
               member_fields=["band", "name", "role", "terms"], members=people, test=test)
    to = Path(args.to or at)
    json.dump(out, open(to / "theseus.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"EXPORT-DONE {len(bands):,} bands, {len(albums):,} albums, {len(people):,} members' terms; theseus.json {os.path.getsize(to / 'theseus.json') // 1024} KB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["test", "export"])
    ap.add_argument("--pack", default="", help="folder written by `essential.py pack`")
    ap.add_argument("--tracks", default=str(ROOT / "dream" / "tracks.parquet"), help="the separated tracks, of `dream_band.py prep`")
    ap.add_argument("--parts", default=str(ROOT / "dream" / "parts.npz"), help="their vectors on every part, of `dream_band.py prep`")
    ap.add_argument("--stems", default=str(ROOT / "dataset" / "hc_stems.parquet"), help="the descriptors of the separated instruments")
    ap.add_argument("--reference", default=str(HERE.parents[1] / "reference-data"), help="band_members.csv, shared_members.csv, discographies.csv, album_listeners.csv")
    ap.add_argument("--graph", default="", help="export: the published graph.json, for the links to the band pages")
    ap.add_argument("--out", default="", help="folder for the results")
    ap.add_argument("--to", default="", help="export: folder for theseus.json, else --out")
    args = ap.parse_args()
    {"test": cmd_test, "export": cmd_export}[args.cmd](args)
