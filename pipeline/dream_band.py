#!/usr/bin/env python3
"""Dream Band Builder: how alike two bands are in ONE part of the sound (vocals, guitars, bass, drums, overall sound).

  prep    one compact file per part from the data set: standardised, reduced to 160 dimensions, separated tracks only
  people  who can be picked as a singer (public line-ups, corrected by a short list made by hand, labels/singer_fixes.csv)
  tune    the identity test below for a few settings of the learned measure
  test    is a part's measure any good? Three tests, always on bands the measure has not learned from:
            identity    a band's albums, split in two: does one half find the other half among all bands?
            musician    two bands that share one musician and no other: are they closer in that musician's part?
            overlap     how much two parts repeat each other
  combo   does a COMBINATION find the right band? Real bands whose musicians came from other bands of the data: given only the
          former bands' parts, where does the real band rank among all? Also: do a few bands turn up for every line-up?
  try     results to read by eye, and whether the coarse vectors of the page give the same answers
  years   the year next to each song: which records are compilations or concerts, and what their songs get instead
  export  dream.json and dream/<band>.json for the page (learned from all bands), with the results of `test` and `combo`
Order for a new data set: prep, test, combo, try, export. Reads the data set of model.py and labels/band_members.csv; writes dream/ under the project's data folder.
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, os.environ.get("MODEL_THREADS", "1"))
import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
DS = ROOT / "dataset"
OUT = ROOT / "dream"
PARTS = ["vocals", "guitar", "bass", "drums", "overall"]
STEM_OF = {"vocals": "vocals", "guitar": "other", "bass": "bass", "drums": "drums"}
DESCRIPTORS = {"vocals": r"^vox_(?!presence_w)", "guitar": r"^(gtr_|lead_)", "bass": r"^bass_",
               "drums": r"^(drums_|kick_|snare_|hat_|blast_|swing_|subdivision)"}
DIMS, SHRINK, ALBUMS = 32, 0.4, 1.0      # the learned measure, chosen with `tune`
MIN_TRACKS = 3
MIN_SINGING = 0.08        # share of the analysed time with a voice, below which a track says nothing about the vocals


def standard(A):
    A = A.astype(np.float32)
    med = np.nanmedian(A, axis=0)
    A = np.where(np.isfinite(A), A, med)
    return np.clip((A - A.mean(0)) / (A.std(0) + 1e-6), -6, 6)


def cmd_prep(args):
    from sklearn.decomposition import PCA
    OUT.mkdir(exist_ok=True)
    t = pd.read_parquet(DS / "tracks.parquet")
    hs = pd.read_parquet(DS / "hc_stems.parquet")
    hm = pd.read_parquet(DS / "hc_mix.parquet")
    first = np.load(DS / "X_stem_vocals.npy", mmap_mode="r")
    has = np.isfinite(first[:, 0]) & hs.notna().any(axis=1).values
    rows = np.where(has)[0]
    t = t.iloc[rows].reset_index(drop=True)
    t.to_parquet(OUT / "tracks.parquet", index=False)
    save = {}
    for part in PARTS:
        f = DS / ("X_style.npy" if part == "overall" else f"X_stem_{STEM_OF[part]}.npy")
        X = standard(np.load(f, mmap_mode="r")[rows])
        p = PCA(n_components=160, svd_solver="randomized", random_state=0).fit(X)
        save[f"{part}_emb"] = p.transform(X).astype(np.float32)
        D = hm if part == "overall" else hs[[c for c in hs.columns if re.match(DESCRIPTORS[part], c)]]
        save[f"{part}_desc"] = standard(D.iloc[rows].to_numpy(np.float32)).astype(np.float32)
        print(f"{part}: embedding variance kept {p.explained_variance_ratio_.sum():.3f}, descriptors {D.shape[1]}", flush=True)
    np.savez(OUT / "parts.npz", **save)
    print(f"PREP-DONE {len(rows):,} separated tracks, {t.band_id.nunique():,} bands")


# ---------------------------------------------------------------------------------------------- who played where
def roles_of(s):
    got = set()
    for x in (y.strip().lower() for y in s.split(";")):
        if x in ("lead vocals", "vocals", "vocal"):
            got.add("vocals")
        elif x in ("guitar", "electric guitar", "lead guitar", "rhythm guitar", "guitar family"):
            got.add("guitar")
        elif x in ("bass guitar", "electric bass guitar", "bass"):
            got.add("bass")
        elif x in ("drums (drum set)", "membranophone", "drums"):
            got.add("drums")
    return got


def year(s):
    m = re.match(r"(\d{4})", s or "")
    return int(m.group(1)) if m else None


def lineups(t):
    """person -> role -> band -> the separated tracks of the years in which the person held that role in the band."""
    mem = pd.read_csv(ROOT / "labels/band_members.csv", dtype=str).fillna("")
    mem = mem[mem["band_id"].isin(set(t["band_id"]))]
    ent = pd.read_csv(ROOT / "labels/band_entities.csv", dtype=str).fillna("")
    ty = t["year_fixed"].to_numpy(float)
    rows_of = {b: np.asarray(ix) for b, ix in t.groupby("band_id").indices.items()}
    name, known, who = {}, defaultdict(set), defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    band_people = defaultdict(lambda: defaultdict(set))
    for r in mem.itertuples():
        known[r.member_mbid] |= roles_of(r.role)
    for r in mem.itertuples():
        rs = roles_of(r.role)
        if not r.role.strip() and len(known[r.member_mbid]) == 1:          # no role written: the one the person has elsewhere
            rs = set(known[r.member_mbid])
        name[r.member_mbid] = r.member
        for x in rs or {"?"}:
            band_people[r.band_id][x].add(r.member_mbid)
        a, z = year(r.begin), year(r.end)
        if a is None:
            continue
        rr = rows_of[r.band_id]
        hit = rr[(ty[rr] >= a) & (ty[rr] <= (z if z is not None else 9999))]
        for x in rs:
            who[r.member_mbid][x][r.band_id] |= set(hit.tolist())
    for r in ent[(ent["mb_type"] == "Person") & (ent["mbid"] != "")].itertuples():
        if r.mbid in known and r.band_id in rows_of:                      # a solo artist is a band of one
            for x in known[r.mbid]:
                who[r.mbid][x][r.band_id] |= set(rows_of[r.band_id].tolist())
                band_people[r.band_id][x].add(r.mbid)
    f = ROOT / "labels/singer_fixes.csv"                                   # the corrections made by hand
    if f.exists() and "site_id" in t:
        plain = lambda n: n.replace("’", "'").replace("“", '"').replace("”", '"').lower()
        sid = t["site_id"].to_numpy()
        by_name = {plain(v): k for k, v in name.items()}
        fixes = pd.read_csv(f, dtype=str, comment="#").fillna("")
        for r in fixes.itertuples():
            here = set(np.where(sid == r.site_id)[0].tolist())
            if not here:
                print("  no separated track of", r.site_id)
                continue
            b = t["band_id"].iloc[min(here)]
            pid = by_name.get(plain(r.singer))
            if r.drop:
                if pid is None or b not in who[pid]["vocals"]:
                    print("  nothing to drop:", r.site_id, r.singer)
                else:
                    who[pid]["vocals"].pop(b)
                continue
            if pid is None:
                pid = by_name.setdefault(plain(r.singer), "hand:" + r.singer)
                name[pid] = r.singer
            hit = {i for i in here if float(r.first or 0) <= ty[i] <= float(r.last or 9999)}
            if not hit:
                print("  no track in these years:", r.site_id, r.singer, r.first, r.last)
            for rs in who.values():                                        # the hand list is worth more than the public line-ups
                if b in rs.get("vocals", {}):
                    rs["vocals"][b] -= hit
            who[pid]["vocals"][b] |= hit
    f = ROOT / "labels/latin_names.csv"                                    # names in another script, spelled in Latin letters
    if f.exists():
        for r in pd.read_csv(f, dtype=str).fillna("").itertuples():
            if r.latin and r.mbid in name:
                name[r.mbid] = r.latin
    return name, who, band_people


def singers(t, use, name, who):
    """Who can be picked as a voice: person -> the separated tracks on which that person alone held the vocals. A year in
    which the band had two singers counts for neither: the data does not say who sings which song."""
    from collections import Counter
    holds = Counter()
    for pid, rs in who.items():
        for b, rr in rs.get("vocals", {}).items():
            holds.update(rr)
    out = {}
    ok = use["vocals"]
    for pid, rs in who.items():
        rr = [r for b, d in rs.get("vocals", {}).items() for r in d if holds[r] == 1 and ok[r]]
        if len(rr) >= MIN_TRACKS:
            rr = np.array(sorted(rr))
            out[pid] = dict(name=name[pid], rows=rr, bands=t.iloc[rr].groupby("site_id").size().sort_values(ascending=False).to_dict())
    return out


def cmd_people(args):
    t, Z, use, info = load()
    name, who, _ = lineups(t)
    S = singers(t, use, name, who)
    names = defaultdict(list)
    for pid, v in S.items():
        names[v["name"]].append(pid)
    print(f"singers {len(S)}, in two bands or more {sum(len(v['bands']) >= 2 for v in S.values())}, same name twice {[n for n, p in names.items() if len(p) > 1][:12]}")
    print("not in Latin letters:", [n for n in names if not re.search(r"[A-Za-z]", n)][:12])
    for want in ("Ronnie James Dio", "Bruce Dickinson", "Rob Halford", "Ozzy Osbourne", "Tony Martin", "Ian Gillan", "David Coverdale", "Michael Kiske", "Geoff Tate",
                 "King Diamond", "Lemmy", "Kai Hansen", "James Hetfield", "Dave Mustaine", "Tom Araya", "Chuck Billy", "Messiah Marcolin", "Udo Dirkschneider",
                 "Klaus Meine", "Jon Oliva", "Eric Adams", "Hansi Kürsch", "Chuck Schuldiner", "Tom G. Warrior", "Robert Plant", "Freddie Mercury", "Paul Di", "Blaze Bayley",
                 "Doro", "Biff Byford", "Warrel Dane", "Ray Gillen", "Glenn Hughes", "Phil Anselmo", "Scott “Wino”", "Bobby Liebling", "Eric Wagner", "Tarja Turunen", "Floor Jansen"):
        hit = [v for v in S.values() if want.lower() in v["name"].lower()]
        print(f"  {want}: " + ("; ".join(f"{v['name']} {len(v['rows'])} songs {v['bands']} {int(t.year_fixed.iloc[v['rows']].min())}-{int(t.year_fixed.iloc[v['rows']].max())}" for v in hit[:3]) or "-"))
    have = set().union(*[set(v["bands"]) for v in S.values()])
    g = json.load(open(args.graph, encoding="utf-8")) if args.graph else None
    if g:
        deg = {x["id"]: (x["degree"], x["name"], x["first_year"]) for x in g["nodes"]}
        n = t.groupby("site_id").size()
        sang = {b for rs in who.values() for b in rs.get("vocals", {})}
        rest = sorted(((deg[i][0], i, deg[i][1], deg[i][2], int(n[i])) for i in n.index if i in deg and n[i] >= MIN_TRACKS and i not in have), reverse=True)
        yr = t.groupby("site_id").year_fixed.agg(["min", "max"]).astype(int)
        print(f"{len(rest)} bands without a singer to pick; the best known:")
        print("; ".join(f"{i} [{yr.at[i, 'min']}-{yr.at[i, 'max']}, {k}]" for _, i, nm, y, k in rest[:args.top]))
    if args.check:                                                        # every band with the singers it gives, to read through by eye
        N = t.groupby("site_id").size()
        per = defaultdict(list)
        for v in S.values():
            for b, k in v["bands"].items():
                yy = t.year_fixed.iloc[[r for r in v["rows"] if t.site_id.iloc[r] == b]]
                per[b].append(f"{v['name']} {k} ({int(yy.min())}-{int(yy.max())})")
        print("\n".join(f"{b} {N[b]}: " + ", ".join(x) for b, x in sorted(per.items())))
    print("PEOPLE-DONE")


# ---------------------------------------------------------------------------------------------- the measures
def unit(A):
    return A / (np.linalg.norm(A, axis=-1, keepdims=True) + 1e-9)


def lda(X, y, k, shrink=0.15, rel=None, beta=0.0):
    """Directions in which bands differ, relative to how much the tracks of one band differ among themselves. With `rel`
    (the release of each track) and `beta`, the change from one album of a band to the next counts as well: a direction
    that tells the band's albums apart (their production) is worth less."""
    cls, yi = np.unique(y, return_inverse=True)
    n = np.bincount(yi)
    mu = np.zeros((len(cls), X.shape[1]))
    np.add.at(mu, yi, X)
    mu /= n[:, None]
    ok = n >= 2
    keep = ok[yi]
    W = X[keep] - mu[yi[keep]]
    w = 1.0 / n[yi[keep]]                                                 # every band counts once, not every track
    Sw = (W * w[:, None]).T @ W / ok.sum()
    if rel is not None and beta:
        rc, ri = np.unique(rel, return_inverse=True)
        rn = np.bincount(ri)
        rm = np.zeros((len(rc), X.shape[1]))
        np.add.at(rm, ri, X)
        rm /= rn[:, None]
        rb = np.zeros(len(rc), int); rb[ri] = yi                            # the band of each release
        nr = np.bincount(rb, minlength=len(cls))
        many = nr[rb] >= 2
        bm = np.zeros((len(cls), X.shape[1]))
        np.add.at(bm, rb, rm)
        bm /= np.maximum(nr, 1)[:, None]
        R = rm[many] - bm[rb[many]]
        Sw = Sw + beta * (R * (1.0 / (nr[rb[many]] - 1))[:, None]).T @ R / (nr >= 2).sum()
    Sw = (1 - shrink) * Sw + shrink * np.trace(Sw) / len(Sw) * np.eye(len(Sw))
    M = mu[ok] - mu[ok].mean(0)
    Sb = M.T @ M / ok.sum()
    ew, ev = np.linalg.eigh(Sw)
    H = ev / np.sqrt(ew)
    _, U = np.linalg.eigh(H.T @ Sb @ H)
    return H @ U[:, ::-1][:, :k]


def features(part, Z):
    """What the measure sees of a track: the embedding of the separated instrument and its descriptors, equal in weight."""
    E, D = Z[f"{part}_emb"], Z[f"{part}_desc"]
    return np.hstack([E / E.std(), D / D.std()]).astype(np.float64)


def project(kind, part, Z, train, y, rel):
    """The track vectors of a part, length one; `train` marks the tracks the measure may learn from."""
    if kind == "plain":                                                   # the embedding as it is: what the lineage model uses
        E = Z[f"{part}_emb"]
        return unit(E[:, :48] - E[train, :48].mean(0))
    X = features(part, Z)
    X -= X[train].mean(0)
    return unit(X @ lda(X[train], y[train], DIMS, SHRINK, rel[train], ALBUMS)).astype(np.float32)


def folds(bands, links, n=5, seed=0):
    """Bands joined by a shared musician of this part go into the same fold."""
    up = {b: b for b in bands}

    def root(x):
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x
    for a, c in links:
        if a in up and c in up:
            up[root(a)] = root(c)
    groups = defaultdict(list)
    for b in bands:
        groups[root(b)].append(b)
    size, out = np.zeros(n), {}
    rng = np.random.default_rng(seed)
    gs = sorted(groups.values(), key=lambda g: (-len(g), rng.random()))
    for g in gs:
        f = int(size.argmin())
        size[f] += len(g)
        for b in g:
            out[b] = f
    return out, max(len(g) for g in gs)


def boot(x, groups, n=2000):
    g = pd.factorize(pd.Series(groups))[0]
    per = [x[g == i] for i in range(g.max() + 1)]
    s, c = np.array([p.sum() for p in per]), np.array([len(p) for p in per])
    rng = np.random.default_rng(0)
    ix = rng.integers(0, len(per), (n, len(per)))
    v = s[ix].sum(1) / c[ix].sum(1)
    return [round(float(np.percentile(v, q)), 3) for q in (2.5, 97.5)]


def load():
    """The separated tracks with the site's band ids; `use[part]` marks the tracks a part can be measured on."""
    from export_site import identities
    t = pd.read_parquet(OUT / "tracks.parquet")
    Z = dict(np.load(OUT / "parts.npz"))
    b = pd.read_parquet(DS / "bands.parquet").reset_index(drop=True)
    fam, names, ids, canon = identities(b)
    row = pd.Series(range(len(b)), index=b["band_id"])
    c = np.array(canon)[row[t["band_id"]].values]
    since = b["first_year"].astype(int).to_numpy()
    other = since[row[t["band_id"]].values] < since[c] - 2                  # "the same band" years before it began: a namesake
    t["band_id"] = b["band_id"].to_numpy()[c]                               # a band filed twice is one band
    t["site_id"] = np.array(ids, object)[c]
    t["band"] = np.array(names, object)[c]
    hs = pd.read_parquet(DS / "hc_stems.parquet", columns=["vox_presence"])
    pres = hs["vox_presence"].reindex(t["tid"]).to_numpy(float)
    use = {p: ~other for p in PARTS}
    use["vocals"] = use["vocals"] & (np.nan_to_num(pres) >= MIN_SINGING)
    info = pd.DataFrame(dict(band_id=b["band_id"], family=fam, year=b["first_year"].astype(int), country=b["mb_country"].fillna(""))).set_index("band_id")
    return t, Z, use, info


def means(V, t, bands, ok):
    """One vector for every band: the mean of its usable tracks (length one); a band with too few has a row of zeros."""
    at = {b: i for i, b in enumerate(bands)}
    i = np.array([at.get(b, -1) for b in t["band_id"]])
    k = ok & (i >= 0)
    M = np.zeros((len(bands), V.shape[1]), np.float64)
    np.add.at(M, i[k], V[k])
    n = np.bincount(i[k], minlength=len(bands))
    M[n < MIN_TRACKS] = 0
    return unit(M).astype(np.float32), n


def cmd_tune(args):
    """The identity test alone, for a few settings of the learned measure."""
    t, Z, use, info = load()
    y, rel = t["band_id"].to_numpy(), t["release_id"].to_numpy()
    n = t.groupby("band_id").size()
    bands = [b for b in n.index if n[b] >= MIN_TRACKS]
    at = {b: i for i, b in enumerate(bands)}
    rng = np.random.default_rng(0)
    fold = dict(zip(bands, rng.permutation(len(bands)) % 5))
    ft = np.array([fold.get(b, -1) for b in y])
    order = t[["band_id", "release_id", "year_fixed"]].drop_duplicates("release_id").sort_values(["band_id", "year_fixed", "release_id"])
    half = dict(zip(order["release_id"], order.groupby("band_id").cumcount() % 2))
    h = t["release_id"].map(half).to_numpy()
    print(f"{len(bands)} bands; tracks with singing {use['vocals'].mean():.3f}", flush=True)
    for spec in args.settings.split(";"):
        k, shrink, wd, beta = (float(x) for x in spec.split(","))
        line = []
        for part in PARTS:
            E, D = Z[f"{part}_emb"], Z[f"{part}_desc"]
            X = np.hstack([E / E.std(), D / D.std() * wd]).astype(np.float64)
            ranks = []
            for f in range(5):
                tr = (ft != f) & use[part]
                M = lda(X[tr] - X[tr].mean(0), y[tr], int(k), shrink, rel[tr], beta)
                V = unit((X - X[tr].mean(0)) @ M)
                B, _ = means(V, t, bands, use[part])
                HA, na = means(V, t, bands, use[part] & (h == 0)); HB, nb = means(V, t, bands, use[part] & (h == 1))
                q = [i for i, b in enumerate(bands) if fold[b] == f and na[i] >= MIN_TRACKS and nb[i] >= MIN_TRACKS]
                S = HA[q] @ B.T
                own = (HA[q] * HB[q]).sum(1)
                S[np.arange(len(q)), q] = -9
                ranks.append(1 + (S > own[:, None]).sum(1))
            r = np.concatenate(ranks)
            line.append(f"{part} {np.median(r):.0f} / {np.mean(r <= 10):.3f}")
        print(f"dims {k:.0f} shrink {shrink} descriptors x{wd} albums x{beta}: " + " | ".join(line) + f"  ({len(r)} bands)", flush=True)
    print("TUNE-DONE")


def cmd_test(args):
    t, Z, use, info = load()
    y, rel = t["band_id"].to_numpy(), t["release_id"].to_numpy()
    n = pd.Series(y[use["overall"]]).value_counts()
    bands = sorted(b for b in n.index if n[b] >= MIN_TRACKS)
    at = {b: i for i, b in enumerate(bands)}
    who = lineups(t)[1]
    # identity: the albums of a band in the order of their years, taken in turn, so both halves cover its career
    order = t[["band_id", "release_id", "year_fixed"]].drop_duplicates("release_id").sort_values(["band_id", "year_fixed", "release_id"])
    h = t["release_id"].map(dict(zip(order["release_id"], order.groupby("band_id").cumcount() % 2))).to_numpy()
    # musician: pairs of bands whose shared musicians all play the same part, with enough songs of one of them in both
    shared, pairs = defaultdict(lambda: defaultdict(set)), defaultdict(list)
    for pid, rs in who.items():
        roles = defaultdict(set)
        for x, d in rs.items():
            for b in d:
                roles[b].add(x)
        for a in roles:
            for c in roles:
                if a < c:
                    shared[(a, c)][pid] |= roles[a] | roles[c]
    for (a, c), ps in shared.items():
        if a in at and c in at and len(set().union(*ps.values())) == 1:
            role = next(iter(next(iter(ps.values()))))
            for pid in ps:
                ta, tc = ([i for i in who[pid][role][b] if use[role][i]] for b in (a, c))
                if len(ta) >= MIN_TRACKS and len(tc) >= MIN_TRACKS:
                    pairs[role].append((pid, a, c, np.array(sorted(ta)), np.array(sorted(tc))))
    fold, biggest = folds(bands, [(a, c) for ps in pairs.values() for _, a, c, _, _ in ps])
    ft = np.array([fold.get(b, -1) for b in y])
    print("bands", len(bands), "| pairs that share only a", {r: len(p) for r, p in pairs.items()}, "| folds", np.bincount(list(fold.values())).tolist(),
          "| largest group kept together", biggest, flush=True)
    res = {"bands": len(bands), "songs": int(use["overall"].sum())}
    for kind in args.kinds.split(";"):
        ranks, pct, sims = defaultdict(list), defaultdict(dict), defaultdict(list)
        for f in range(5):
            for part in PARTS:
                V = project(kind, part, Z, (ft != f) & use[part], y, rel)
                B, _ = means(V, t, bands, use[part])
                HA, na = means(V, t, bands, use[part] & (h == 0)); HB, nb = means(V, t, bands, use[part] & (h == 1))
                sims[part].append((B @ B.T)[np.triu_indices(len(bands), 1)][::97])
                q = [i for i, b in enumerate(bands) if fold[b] == f and na[i] >= MIN_TRACKS and nb[i] >= MIN_TRACKS]
                S = HA[q] @ B.T
                own = (HA[q] * HB[q]).sum(1)
                S[np.arange(len(q)), q] = -9
                ranks[part].append(1 + (S > own[:, None]).sum(1))
                for role, ps in pairs.items():
                    for k, (pid, a, c, ta, tc) in enumerate(ps):
                        if fold[a] == f:
                            ua, uc = ta[use[part][ta]], tc[use[part][tc]]
                            if not len(ua) or not len(uc):                 # songs without a voice say nothing about the vocals
                                pct[(role, part)][k] = np.nan
                                continue
                            va, vc = unit(V[ua].mean(0)), unit(V[uc].mean(0))
                            m = np.ones(len(bands), bool); m[[at[a], at[c]]] = False
                            pct[(role, part)][k] = float(np.mean([((B @ v)[m] < va @ vc).mean() for v in (va, vc)]))
        r = {"identity": {}, "musician": {}, "overlap": {}}
        for part in PARTS:
            q = np.concatenate(ranks[part])
            r["identity"][part] = dict(bands=len(q), median_rank=float(np.median(q)), first=round(float((q == 1).mean()), 3), top10=round(float((q <= 10).mean()), 3))
        for role, ps in pairs.items():
            M = np.array([[pct[(role, p)][k] for p in PARTS] for k in range(len(ps))])
            own = M[:, PARTS.index(role)]
            d = own - np.nanmean(np.delete(M[:, :4], PARTS.index(role), axis=1), axis=1)
            r["musician"][role] = dict(pairs=len(ps), closeness={p: round(float(np.nanmean(M[:, i])), 3) for i, p in enumerate(PARTS)},
                                       own_minus_rest=round(float(d.mean()), 3), ci=boot(d, [p[0] for p in ps]))
        for i, p in enumerate(PARTS):
            for q in PARTS[i + 1:]:
                r["overlap"][f"{p}-{q}"] = round(float(np.corrcoef(np.concatenate(sims[p]), np.concatenate(sims[q]))[0, 1]), 2)
        res[kind] = r
        print(f"\n=== {kind}")
        print("identity ", {p: (v["median_rank"], v["first"], v["top10"], v["bands"]) for p, v in r["identity"].items()}, "(median rank, first, in the first ten, bands)")
        for role, v in r["musician"].items():
            print(f"share only a {role} musician", v)
        print("overlap  ", r["overlap"], flush=True)
    json.dump(res, open(OUT / "test.json", "w"), indent=1)
    print("TEST-DONE")


def normal_scores(S):
    """Each row: the similarity as a rank among all bands, written as a value of the normal distribution."""
    from scipy.special import ndtri
    N = S.shape[1]
    r = (-S).argsort(1).argsort(1)
    return ndtri(1 - (r + 0.5) / N).astype(np.float32)


def supergroups(at, who, use):
    """Bands with musicians of at least two parts who also played in at least two other bands of the data."""
    cases = []
    for z in at:
        src = {}
        for pid, rs in who.items():
            for role, d in rs.items():
                if d.get(z):
                    for a, tr in d.items():
                        tr = [i for i in tr if use[role][i]]
                        if a != z and a in at and len(tr) >= MIN_TRACKS and (role not in src or len(tr) > len(src[role][2])):
                            src[role] = (pid, a, np.array(sorted(tr)))
        if len(src) >= 2 and len({v[1] for v in src.values()}) >= 2:
            cases.append((z, src))
    return cases


def cmd_combo(args):
    t, Z, use, info = load()
    y, rel = t["band_id"].to_numpy(), t["release_id"].to_numpy()
    n = pd.Series(y[use["overall"]]).value_counts()
    bands = sorted(b for b in n.index if n[b] >= MIN_TRACKS)
    at = {b: i for i, b in enumerate(bands)}
    label = t.groupby("band_id").band.first().to_dict()
    site = t.groupby("band_id").site_id.first().to_dict()
    name, who, _ = lineups(t)
    cases = supergroups(at, who, use)
    fold, biggest = folds(bands, [(z, v[1]) for z, src in cases for v in src.values()])
    ft = np.array([fold.get(b, -1) for b in y])
    print(f"cases {len(cases)}, largest group kept together {biggest} of {len(bands)}", flush=True)
    rows, seen = [None] * len(cases), None
    for f in range(5):
        V = {p: project("learned", p, Z, (ft != f) & use[p], y, rel) for p in PARTS}
        B = {p: means(V[p], t, bands, use[p])[0] for p in PARTS}
        for c, (z, src) in enumerate(cases):
            if fold[z] != f:
                continue
            ix = np.array([i for i in range(len(bands)) if i not in {at[v[1]] for v in src.values()}])
            me = int(np.where(ix == at[z])[0][0])

            def place(tot):
                return 1 + int((tot > tot[me]).sum())
            ns = {r: normal_scores((B[r][ix] @ unit(V[r][v[2]].mean(0)))[None])[0] for r, v in src.items()}
            whole = np.mean([normal_scores((B["overall"][ix] @ B["overall"][at[v[1]]])[None])[0] for v in src.values()], 0)
            rows[c] = dict(band=label[z], id=site[z], rank=place(np.mean(list(ns.values()), 0)), whole=place(whole), of=len(ix),
                           parts={r: dict(musician=name[v[0]], band=label[v[1]], id=site[v[1]], rank=place(ns[r])) for r, v in src.items()})
        if f == 0:                                                         # do the same bands turn up for every line-up?
            NS = {p: normal_scores(B[p] @ B[p].T) for p in PARTS}
            rng, seen = np.random.default_rng(1), np.zeros(len(bands), int)
            for _ in range(5000):
                q = rng.integers(0, len(bands), 5)
                tot = sum(NS[p][q[i]] for i, p in enumerate(PARTS)); tot[q] = -99
                seen[np.argpartition(-tot, 10)[:10]] += 1
    r, o = np.array([v["rank"] for v in rows]), np.array([v["whole"] for v in rows])
    single = np.array([x["rank"] for v in rows for x in v["parts"].values()])
    rng = np.random.default_rng(0)
    ci = [int(x) for x in np.percentile([np.median(rng.choice(r, len(r))) for _ in range(2000)], [2.5, 97.5])]
    top = np.argsort(-seen)[:5]
    out = dict(cases=len(rows), bands=len(bands), median_rank=float(np.median(r)), ci=ci, first10=round(float((r <= 10).mean()), 3), first50=round(float((r <= 50).mean()), 3),
               one_part=dict(median_rank=float(np.median(single)), first10=round(float((single <= 10).mean()), 3)),
               whole_sound=dict(median_rank=float(np.median(o)), first10=round(float((o <= 10).mean()), 3), first50=round(float((o <= 50).mean()), 3)),
               random_lineups=dict(tries=5000, most=[[label[bands[i]], round(seen[i] / 5000, 4)] for i in top], never=int((seen == 0).sum())), rows=sorted(rows, key=lambda v: v["rank"]))
    json.dump(out, open(OUT / "combo.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, ensure_ascii=False))
    for v in out["rows"]:
        print(f"  {v['rank']:4d} (whole sound {v['whole']})  {v['band']} [{v['id']}]: " + "; ".join(f"{role} {x['musician']} of {x['band']} ({x['rank']})" for role, x in v["parts"].items()))
    print("COMBO-DONE")


# ---------------------------------------------------------------------------------------------- what the page needs
def song_years(t, title):
    """The year next to every track's title, or None. A track carries the year of the record it was taken from, and a record of
    the collection can be a compilation or a concert whose name does not say so ("Barracuda", 1980). MusicBrainz knows the kind of
    each record: one that is only a compilation or a concert gives no year, unless the same song is also in the data on a record of
    the band's own. (A "compilation" from the year of a band's first record is two early records on one disc, and keeps its year.)
    The years of singles named like the song were tried for the rest and left out: 9 in 100 were two or more years too late,
    because MusicBrainz often holds only a later pressing. Also returns what each record was taken for, for the report of `years`."""
    from build_catalog import norm
    from rapidfuzz import fuzz, process
    ent = pd.read_csv(ROOT / "labels/band_entities.csv", dtype=str).fillna("")
    mbid = dict(zip(ent["band_id"], ent["mbid"]))
    want = {mbid.get(b, "") for b in t["band_id"].unique()} - {""}
    groups = {}
    for line in open(ROOT / "labels/mb_rgroups_v2.jsonl", encoding="utf-8"):
        o = json.loads(line)
        if o["key"] in want:
            groups[o["key"]] = o["groups"]
    second = {"Compilation", "Live", "Remix", "DJ-mix"}
    kind = {}
    for (b, r), g in t.groupby(["band_id", "release_id"]):
        titles, first = defaultdict(list), 9999
        for x in groups.get(mbid.get(b, ""), []):
            own = not set(x["s"]) & second
            titles[norm(x["t"])].append(own)
            if own and x["p"] in ("Single", "EP", "Album") and re.match(r"\d{4}", x.get("d") or ""):
                first = min(first, int(x["d"][:4]))
        k = g["album_norm"].iloc[0]
        if k not in titles and k and titles:
            hit = process.extractOne(k, list(titles), scorer=fuzz.token_sort_ratio, score_cutoff=90)
            k = hit[0] if hit else k
        early = first == 9999 or int(g["year_fixed"].iloc[0]) <= first + 1
        kind[(b, r)] = "unknown" if k not in titles else "own" if early or any(titles[k]) else "second"
    k_of = [kind[x] for x in zip(t["band_id"], t["release_id"])]
    key = [norm(re.sub(r"\s*\([^)]*\)\s*$", "", x)) for x in title]
    y = t["year_fixed"].astype(int).tolist()
    own = {}
    for b, s, k, v in zip(t["band_id"], key, k_of, y):
        if s and k != "second":
            own[(b, s)] = min(own.get((b, s), 9999), v)
    return [v if k != "second" else own.get((b, s)) for b, s, k, v in zip(t["band_id"], key, k_of, y)], k_of


def cmd_years(args):
    """How the years of the songs come out: what the records are, and every compilation or concert among them."""
    from song_titles import song_title
    t, _, use, _ = load()
    title = np.array([song_title(a, b, c) for a, b, c in zip(t["title"], t["band"], t["album"])], object)
    y, k = song_years(t, title)
    t = t.assign(k=k, y=y, name=title)[use["overall"]]
    r = t.drop_duplicates(["band_id", "release_id"])
    print("records:", r.k.value_counts().to_dict(), "| tracks:", t.k.value_counts().to_dict())
    s = t[t.k == "second"]
    print(f"tracks on a compilation or a concert: {len(s):,}, with the year of the band's own record {int(s.y.notna().sum()):,}, without {int(s.y.isna().sum()):,}")
    for (b, a), g in s.groupby(["band", "album"]):
        print(f"  {b} | {a} | {int(g.year_fixed.iloc[0])} | " + "; ".join(f"{n}: {'-' if pd.isna(v) else int(v)}" for n, v in zip(g.name, g.y)))


def coarse(V):
    """Vectors as signed bytes, each scaled by its own largest value: the direction is all that counts. (Half a byte was not
    enough: only 83 percent of the first ten bands stayed the same.)"""
    A = np.asarray(V, np.float32)
    return np.round(A / np.maximum(np.abs(A).max(-1, keepdims=True), 1e-9) * 127).astype(np.int8)


def packed(V):
    import base64
    return base64.b64encode(coarse(V).tobytes()).decode()


def everything():
    """The measure learned from all bands (the tests hold bands out, the page does not), with bands and singers."""
    t, Z, use, info = load()
    y, rel = t["band_id"].to_numpy(), t["release_id"].to_numpy()
    n = pd.Series(y[use["overall"]]).value_counts()
    bands = sorted(b for b in n.index if n[b] >= MIN_TRACKS)
    V = {p: project("learned", p, Z, use[p], y, rel) for p in PARTS}
    M = {p: means(V[p], t, bands, use[p])[0] for p in PARTS}
    name, who, _ = lineups(t)
    S = singers(t, use, name, who)
    for pid, v in S.items():
        v["vector"] = unit(V["vocals"][v["rows"]].mean(0))
        v["own"] = {b for b, d in who[pid]["vocals"].items() if d}         # every band the singer sang in, for leaving them out
    return t, use, info, bands, V, M, S


def answer(line, weights, bands, M, S, out=()):
    """The bands closest to a line-up. `line`: part -> band id, or ("singer", id) for the vocals. Rank per part among all
    bands that may be named; the sum of the ranks' normal scores, weighted, decides."""
    from scipy.special import ndtri
    at = {b: i for i, b in enumerate(bands)}
    drop, q = set(out), {}
    for p, w in weights.items():
        if w <= 0:
            continue
        x = line[p]
        if isinstance(x, tuple):
            q[p] = S[x[1]]["vector"]; drop |= S[x[1]]["own"]
        else:
            q[p] = M[p][at[x]]; drop.add(x)
    ok = np.array([b not in drop and all(M[p][i].any() for p in q) for b, i in at.items()])
    ix = np.where(ok)[0]
    tot, place = np.zeros(len(ix)), {}
    for p, v in q.items():
        r = (-(M[p][ix] @ v)).argsort(kind="stable").argsort()
        place[p] = r + 1
        tot += weights[p] * ndtri(1 - (r + 0.5) / len(ix))
    tot /= sum(weights[p] for p in q)
    o = np.argsort(-tot, kind="stable")
    return [(bands[ix[j]], float(tot[j]), {p: int(place[p][j]) for p in q}) for j in o], q, len(ix)


def cmd_try(args):
    """Read results by eye: a few line-ups, and who sounds like whom on one part alone."""
    from song_titles import song_title
    t, use, info, bands, V, M, S = everything()
    label, site = t.groupby("band_id").band.first().to_dict(), t.groupby("band_id").site_id.first().to_dict()
    bid = {v: k for k, v in site.items()}
    pid = {v["name"]: k for k, v in S.items()}
    title = [song_title(a, b, c) for a, b, c in zip(t["title"], t["band"], t["album"])]
    rows_of = {b: np.asarray(ix) for b, ix in t.groupby("band_id").indices.items()}
    who = lambda x: ("singer", pid[x[1:]]) if x.startswith("@") else bid[x]
    even = dict.fromkeys(PARTS, 1.0)
    for spec in args.lineups.split(";"):
        line = dict(zip(PARTS, (who(x) for x in spec.split(","))))
        res, q, N = answer(line, even, bands, M, S)
        print(f"\n== {spec}   ({N} bands)")
        for b, tot, place in res[:10]:
            rr = [i for i in rows_of[b] if title[i] and not t.is_image.iloc[i]]
            sc = [sum(float(V[p][i] @ q[p]) for p in q) for i in rr]
            best = [rr[j] for j in np.argsort(-np.array(sc))[:3]] if rr else []
            print(f"  {tot:5.2f} {label[b]} ({info.at[b, 'year']}, {info.at[b, 'country']}, {info.at[b, 'family']}) {place}  " + " | ".join(f"{title[i]} ({int(t.year_fixed.iloc[i])})" for i in best))
    print("\n== voices alone: the nearest singers and bands")
    ids = list(S); Q = np.stack([S[i]["vector"] for i in ids])
    for n in args.voices.split(","):
        v = S[pid[n]]
        s = Q @ v["vector"]
        near = [S[ids[j]]["name"] for j in np.argsort(-s) if ids[j] != pid[n]][:6]
        res = answer({"vocals": ("singer", pid[n])}, {"vocals": 1.0}, bands, M, S)[0][:6]
        print(f"  {n}: singers {', '.join(near)} | bands {', '.join(label[r[0]] for r in res)}")
    for p in PARTS[1:]:
        print(f"== {p} alone")
        for x in args.bands.split(","):
            print(f"  {label[bid[x]]}: " + ", ".join(label[r[0]] for r in answer({p: bid[x]}, {p: 1.0}, bands, M, S)[0][:7]))
    no = [label[b] for i, b in enumerate(bands) if not M["vocals"][i].any()]
    print("bands without a voice to measure:", len(no), no[:30])
    print("songs without a title to show:", sum(1 for x in title if not x), "| from whole-record files", int(t.is_image.sum()))
    # the page holds the vectors as bytes: does the answer stay the same?
    rng = np.random.default_rng(0)
    C, W = {p: unit(coarse(M[p]).astype(np.float32)) for p in PARTS}, {p: unit(coarse(V[p]).astype(np.float32)) for p in PARTS}
    ten, first, song = [], [], []
    for _ in range(300):
        line = {p: bands[i] for p, i in zip(PARTS, rng.integers(len(bands), size=5))}
        if not M["vocals"][bands.index(line["vocals"])].any():
            continue
        x, qx, _ = answer(line, even, bands, M, S)
        z, qz, _ = answer(line, even, bands, C, S)
        ten.append(len({r[0] for r in x[:10]} & {r[0] for r in z[:10]}) / 10); first.append(x[0][0] == z[0][0])
        rr = rows_of[x[0][0]]
        f1 = sum(V[p][rr] @ qx[p] for p in PARTS); f2 = sum(W[p][rr] @ qz[p] for p in PARTS)
        song.append(np.argmax(f1) == np.argmax(f2))
    print(f"as bytes: {np.mean(ten):.3f} of the first ten bands are the same, the first band in {np.mean(first):.3f}, its first song in {np.mean(song):.3f} of {len(ten)} random line-ups")
    print("TRY-DONE")


# Bands outside the metal and rock families that still belong in an answer: hard rock, gothic and progressive rock. The
# rest of that group (pop, soul, folk) can be picked for a line-up, but is not offered as "the closest real band".
ROCK_ANYWAY = set("""aerosmith artrosis-poland asia autumn-hol bad-company black-flag bon-jovi boston cream def-leppard europe fastway foreigner furyon
godsmack guns-n-roses heart holy-rage jethro-tull journey kansas lacrimas-profundere lacuna-coil lana-lane leaves-eyes lunatica lynyrd-skynyrd meduza
mirage nirvana sandstone son-of-a-bitch steppenwolf t-rex the-almighty the-beyond the-protomen van-halen zz-top""".split())


def cmd_export(args):
    """dream.json (bands, singers, their vectors, the tests) and dream/<band>.json (its songs) for the page."""
    import time
    from export_site import slug
    from song_titles import song_title
    out = Path(args.out)
    (out / "dream").mkdir(parents=True, exist_ok=True)
    g = json.load(open(args.graph, encoding="utf-8"))
    on_map = {x["id"] for x in g["nodes"]}
    known = {e[k] for e in g["edges"] if e["type"] != "proposed" for k in ("source", "target")}
    t, use, info, bands, V, M, S = everything()
    label, site = t.groupby("band_id").band.first().to_dict(), t.groupby("band_id").site_id.first().to_dict()
    order = sorted(range(len(bands)), key=lambda i: site[bands[i]])
    bands, M = [bands[i] for i in order], {p: M[p][order] for p in PARTS}
    n_of = t[use["overall"]].groupby("band_id").size()
    at = {b: i for i, b in enumerate(bands)}
    title = np.array([song_title(a, b, c) for a, b, c in zip(t["title"], t["band"], t["album"])], object)
    show = use["overall"] & (title != "") & ~t["is_image"].fillna(False).to_numpy(bool)
    years, _ = song_years(t, title)
    n_songs = 0
    for b in bands:
        rr = np.where((t["band_id"] == b).to_numpy() & show)[0]
        rr = rr[np.argsort(t["year_fixed"].to_numpy()[rr], kind="stable")]
        X = np.stack([V[p][rr] * use[p][rr, None] for p in PARTS], 1) if len(rr) else np.zeros((0, len(PARTS), DIMS))
        json.dump(dict(songs=[[title[i], years[i]] for i in rr], v=packed(X) if len(rr) else ""),
                  open(out / "dream" / f"{site[b]}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        n_songs += len(rr)
    people = sorted(S.values(), key=lambda v: (v["name"].split()[-1].lower(), v["name"]))
    bid = {v: k for k, v in site.items()}
    slugs = [slug(v["name"]) for v in people]
    assert len(set(slugs)) == len(slugs), "two singers with one address"
    public = lambda n: re.sub(r"\s*\((?:Poland|Hol)\)$", "", n)            # a note of the collection, not a part of the name
    answers = [int(info.at[b, "family"] != "other" or site[b] in ROCK_ANYWAY) for b in bands]
    sang = [[slugs[k], v["name"], [at[bid[x]] for x in v["bands"] if bid[x] in at], sorted(at[b] for b in v["own"] if b in at),
             len(v["rows"]), int(t.year_fixed.iloc[v["rows"]].min()), int(t.year_fixed.iloc[v["rows"]].max())] for k, v in enumerate(people)]
    test, combo = json.load(open(OUT / "test.json")), json.load(open(OUT / "combo.json", encoding="utf-8"))
    d = dict(generated=time.strftime("%Y-%m-%d"), dims=DIMS, parts=PARTS, songs=n_songs, measured=int(use["overall"].sum()),
             band_fields=["id", "name", "first_year", "country", "family", "songs", "documented", "answer", "on_map"],
             bands=[[site[b], public(label[b]), int(info.at[b, "year"]), info.at[b, "country"], info.at[b, "family"], int(n_of[b]), int(site[b] in known), answers[i], int(site[b] in on_map)] for i, b in enumerate(bands)],
             vectors={p: packed(M[p]) for p in PARTS}, singer_fields=["id", "name", "measured_in", "sang_in", "songs", "from", "to"], singers=sang, voices=packed(np.stack([v["vector"] for v in people])),
             test=dict(identity=test["learned"]["identity"], musician=test["learned"]["musician"], overlap=test["learned"]["overlap"], combo=combo))
    json.dump(d, open(out / "dream.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("ids of ROCK_ANYWAY that are not in the data:", sorted(ROCK_ANYWAY - set(site.values())))
    print(f"EXPORT-DONE {len(bands)} bands ({sum(answers)} can be an answer, {sum(site[b] in on_map for b in bands)} on the map, {sum(site[b] not in known for b in bands)} without a documented link), "
          f"{len(people)} singers, {n_songs} songs; dream.json {os.path.getsize(out / 'dream.json') / 1024:.0f} KB, songs {sum(f.stat().st_size for f in (out / 'dream').glob('*.json')) / 1024:.0f} KB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prep", "people", "tune", "test", "combo", "try", "years", "export"])
    ap.add_argument("--out", default=str(OUT / "site"))
    ap.add_argument("--lineups", default="@Ronnie James Dio,megadeth,iron-maiden,slayer,candlemass;@King Diamond,black-sabbath,rush,bathory,electric-wizard;"
                    "@Rob Halford,metallica,motorhead,sodom,manilla-road;@Hansi Kürsch,running-wild,helloween,gamma-ray,rhapsody-of-fire")
    ap.add_argument("--voices", default="Ronnie James Dio,Bruce Dickinson,Rob Halford,King Diamond,Ozzy Osbourne,Geoff Tate,Lemmy Kilmister,Tom Araya,Udo Dirkschneider,Doro Pesch,Messiah Marcolin,Quorthon")
    ap.add_argument("--bands", default="iron-maiden,black-sabbath,slayer,motorhead,megadeth,candlemass,running-wild,bathory")
    ap.add_argument("--settings", default="24,0.4,1,1;32,0.4,1,1;32,0.4,0.7,1;40,0.4,1,1")
    ap.add_argument("--graph", default="")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--top", type=int, default=170)
    ap.add_argument("--kinds", default="plain;learned")
    a = ap.parse_args()
    {"prep": cmd_prep, "people": cmd_people, "tune": cmd_tune, "test": cmd_test, "combo": cmd_combo, "try": cmd_try, "years": cmd_years, "export": cmd_export}[a.cmd](a)
