#!/usr/bin/env python3
"""The influence model: time-aware band profiles, pair features, held-out evaluation, proposed links.

An influence can only run forward in time. For an ordered pair (A -> B), A is represented by what it had released
before B's first release, and B by its first five years. Every family of measurements (overall style, artist
embedding, each separated instrument, each group of named descriptors) gives two numbers for the pair: how close
the two profiles are, and how well B's individual tracks are matched by some earlier track of A.

Subcommands:
  dataset   merge catalog, feature shards and band identities into one table (run after the feature stages)
  pairs     compute the pair features
  eval      cross-validated evaluation against the documented influences, with baselines and ablations
  discover  train on everything, score every pair, write the proposed links

Usage: model.py <subcommand> [--root ~/metal-lineage] [--labels labels/influence_edges.csv]
"""
import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
THREADS = int(os.environ.get("MODEL_THREADS", "4"))     # few threads: on a busy machine more threads only fight each other
EARLY_YEARS = 4          # B's "formative" period: first release year .. +4
DRAWS = int(os.environ.get("DISCOVER_DRAWS", "10"))        # proposals: average the scores of this many training samples (1 = a single sample)
NEAR = 25                                                  # a proposal must be among this many closest earlier bands (as in the export)
MATCH_SUBSET = int(os.environ.get("MATCH_SUBSET", "5"))    # track matching: best of this many of A's tracks (size-invariant)
STEMS = ["drums", "bass", "other", "vocals"]

HC_GROUPS = {   # named descriptors of the full mix, by what they describe
    "rhythm": r"^(tempo|tempo2|tempo_ratio|pulse_clarity|onset_rate|onset_sd|beat_cv|perc_ratio|beatspec\d+)$",
    "harmony": r"^(deg\d+|key_clarity|minor|chroma_entropy|rootdeg\d+|rootmove\d+|root_change_rate|root_entropy|harm_change|low_note|low_centroid)$",
    "timbre": r"^(mfcc\d+|mfcc\d+_sd|contrast\d|centroid|centroid_sd|rolloff85|bandwidth|flatness|flux|zcr|band_\w+)$",
    "production": r"^(rms_db|loud_range|crest)$",
}
STEM_GROUPS = {
    "drums_desc": r"^(drums_\w+|kick_\w+|snare_rate|hat_rate|blast_index|swing_pos|subdivision)$",
    "bass_desc": r"^bass_\w+$",
    "guitar_desc": r"^gtr_\w+$",
    "lead_desc": r"^lead_\w+$",
    "vocal_desc": r"^vox_\w+$",
}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)).strip()


# ============================================================================================ dataset ===========
def load_npz_dir(folder, keys):
    out = {k: [] for k in keys}
    tids = []
    for f in sorted(Path(folder).glob("part-*.npz")):
        z = np.load(f)
        if not all(k in z.files for k in keys):
            continue
        tids.extend(z["tids"].tolist())
        for k in keys:
            out[k].append(z[k].astype(np.float32))
    if not tids:
        return [], {k: np.zeros((0, 1), np.float32) for k in keys}
    arr = {k: np.concatenate(v) for k, v in out.items()}
    # a track can appear twice after a restart: keep the last
    idx = pd.Series(range(len(tids)), index=tids)
    idx = idx[~idx.index.duplicated(keep="last")]
    return idx.index.tolist(), {k: v[idx.values] for k, v in arr.items()}


def cmd_dataset(args):
    ds = ROOT / "dataset"
    ds.mkdir(exist_ok=True)
    tr = pd.read_parquet(ROOT / "out/catalog/tracks.parquet")
    tr = tr[tr["tier1"]].drop_duplicates("md5")
    # journal: which analysis ids exist (album images give several ids per file)
    rows = []
    for line in open(ROOT / "cache/index.jsonl", encoding="utf-8"):
        o = json.loads(line)
        if o.get("ok"):
            rows.append((o["tid"], o["md5"], o.get("dur", 0.0)))
    j = pd.DataFrame(rows, columns=["tid", "md5", "dur"]).drop_duplicates("tid", keep="last")
    t = j.merge(tr[["md5", "band_id", "band", "release_id", "category", "genre", "subgenre", "year", "album", "album_norm",
                    "rtype", "title", "is_cover", "is_image", "stems"]], on="md5", how="inner")

    # band identities and MusicBrainz discographies (for real first-release years)
    ent_p = ROOT / "labels/band_entities.csv"
    if not ent_p.exists():
        ent_p = ROOT / "labels/band_entities_mb.csv"
    ent = pd.read_csv(ent_p, dtype=str).fillna("") if ent_p.exists() else pd.DataFrame(columns=["band_id"])
    rg = {}
    p = ROOT / "labels/mb_rgroups_v2.jsonl"
    if not p.exists():
        p = ROOT / "labels/mb_rgroups.jsonl"
    if p.exists():
        for line in open(p, encoding="utf-8"):
            o = json.loads(line)
            rg[o["key"]] = o["groups"]
    mbid = dict(zip(ent["band_id"], ent.get("mbid", pd.Series(dtype=str))))
    # release years: the collection's own year, corrected by the MusicBrainz release group with the same title
    fixed = {}
    for (bid, rid), g in t.groupby(["band_id", "release_id"]):
        y = g["year"].iloc[0]
        y = int(y) if pd.notna(y) else None
        title = g["album_norm"].iloc[0]
        cands = {}
        for grp in rg.get(mbid.get(bid, ""), []):
            m = re.match(r"(\d{4})", grp.get("d", ""))
            if m:
                k = norm(grp["t"])
                cands[k] = min(cands.get(k, 9999), int(m.group(1)))
        my = cands.get(title)
        if my is None and title and cands:
            from rapidfuzz import fuzz, process
            hit = process.extractOne(title, list(cands), scorer=fuzz.token_sort_ratio, score_cutoff=90)
            if hit:
                my = cands[hit[0]]
        if my is not None:
            y = my if y is None else min(y, my)
        fixed[(bid, rid)] = y
    t["year_fixed"] = [fixed[(b, r)] for b, r in zip(t["band_id"], t["release_id"])]
    med = t.groupby("band_id")["year_fixed"].median()
    t["year_fixed"] = t["year_fixed"].fillna(t["band_id"].map(med))
    t = t[t["year_fixed"].notna()].copy()
    t["year_fixed"] = t["year_fixed"].astype(int)

    # features
    tids_e, emb = load_npz_dir(ROOT / "features/effnet_mix", ["style", "artist", "genre_discogs400"])
    t = t[t["tid"].isin(set(tids_e))]
    hc = [pd.read_parquet(f) for f in sorted((ROOT / "features/handcrafted_mix").glob("part-*.parquet"))]
    if hc:
        hc = pd.concat(hc, ignore_index=True)
        if "error" in hc:
            hc = hc[hc["error"].isna()].drop(columns=["error"])
        # An excerpt under 10 s (nearly all are empty files) has no descriptors, but the embedding stage pads it with
        # silence and records it: leave such tracks out. More than one in a hundred means the descriptors are not complete.
        known = t["tid"].isin(set(hc["tid"]))
        print(f"left out, no descriptors (excerpt too short): {int((~known).sum()):,} of {len(t):,} tracks", flush=True)
        if (~known).mean() > 0.01:
            sys.exit("too many tracks without descriptors: run stage_b_handcrafted.py to its end first")
        t = t[known]
    t = t.reset_index(drop=True)
    pos = pd.Series(range(len(tids_e)), index=tids_e)
    order = pos[t["tid"]].values
    np.save(ds / "X_style.npy", emb["style"][order])
    np.save(ds / "X_artist.npy", emb["artist"][order])
    np.save(ds / "X_genre400.npy", emb["genre_discogs400"][order])
    heads = json.load(open(ROOT / "features/effnet_mix/head_classes.json"))
    json.dump(heads["genre_discogs400"], open(ds / "genre400_classes.json", "w"))

    if len(hc):
        num = [c for c in hc.columns if c not in ("tid", "win")]
        hcm = hc.groupby("tid")[num].mean()
        hcm = hcm.reindex(t["tid"].values)
        hcm.to_parquet(ds / "hc_mix.parquet")

    tids_s, semb = load_npz_dir(ROOT / "features/effnet_stems", ["style"])
    if tids_s:
        sp = pd.Series(range(len(tids_s)), index=tids_s)
        has = t["tid"].isin(set(tids_s)).values
        S = np.full((len(t), 4, semb["style"].shape[-1]), np.nan, np.float32)
        S[has] = semb["style"][sp[t.loc[has, "tid"]].values]
        for i, s in enumerate(STEMS):
            np.save(ds / f"X_stem_{s}.npy", S[:, i])
    sh = [pd.read_parquet(f) for f in sorted((ROOT / "features/handcrafted_stems").glob("part-*.parquet"))]
    if sh:
        sh = pd.concat(sh, ignore_index=True)
        if "error" in sh:
            sh = sh[sh["error"].isna()].drop(columns=["error"])
        sh = sh.drop_duplicates("tid", keep="last").set_index("tid").reindex(t["tid"].values)
        sh.to_parquet(ds / "hc_stems.parquet")

    # band table
    b = (t.groupby("band_id").agg(band=("band", "first"), category=("category", "first"), genre=("genre", "first"),
                                  subgenre=("subgenre", "first"), n_tracks=("tid", "count"), n_releases=("release_id", "nunique"),
                                  first_have=("year_fixed", "min"), last_have=("year_fixed", "max")).reset_index())
    ent2 = ent.set_index("band_id") if len(ent) else pd.DataFrame()
    for col in ["mbid", "mb_name", "mb_titles_matched", "mb_country", "mb_begin", "mb_first_release", "mb_tags", "wikidata", "enwiki", "sitelinks"]:
        b[col] = b["band_id"].map(ent2[col]) if col in ent2 else ""
    mbf = pd.to_numeric(b["mb_first_release"], errors="coerce")
    b["first_year"] = np.fmin(b["first_have"], mbf.fillna(9999)).astype(int)
    b.to_parquet(ds / "bands.parquet", index=False)
    t.to_parquet(ds / "tracks.parquet", index=False)
    print(f"DATASET tracks {len(t):,} bands {len(b):,} releases {t['release_id'].nunique():,} "
          f"with stems {int(np.isfinite(S[:, 0, 0]).sum()) if tids_s else 0:,} "
          f"years {int(t['year_fixed'].min())}-{int(t['year_fixed'].max())}")


# ============================================================================================ pairs =============
def reduce_family(X, k, valid=None):
    """Standardise, PCA to k dims, centre: cosine similarity then ignores what every track shares."""
    from sklearn.decomposition import PCA
    ok = np.isfinite(X).all(axis=1) if valid is None else valid
    Z = np.full((len(X), min(k, X.shape[1])), np.nan, np.float32)
    if ok.sum() < 20:
        return Z
    A = X[ok].astype(np.float64)
    mu, sd = A.mean(0), A.std(0) + 1e-9
    A = np.clip((A - mu) / sd, -6, 6)
    if A.shape[1] > k:
        A = PCA(n_components=k, random_state=0).fit_transform(A)
    A = A - A.mean(0)
    Z[ok] = A.astype(np.float32)
    return Z


def families(ds):
    """name -> (track matrix, kind). Rows aligned with dataset/tracks.parquet; NaN rows where a track has no value."""
    fam = {}
    for name, k in (("style", 64), ("artist", 64)):
        fam[name] = reduce_family(np.load(ds / f"X_{name}.npy"), k)
    g = np.load(ds / "X_genre400.npy")
    fam["genre400"] = reduce_family(np.log(np.clip(g, 1e-5, 1)), 32)
    if (ds / "hc_mix.parquet").exists():
        hc = pd.read_parquet(ds / "hc_mix.parquet")
        for gname, rx in HC_GROUPS.items():
            cols = [c for c in hc.columns if re.match(rx, c)]
            if cols:
                X = hc[cols].to_numpy(np.float32).copy()
                if gname == "rhythm" and "tempo" in cols:
                    X[:, cols.index("tempo")] = np.log2(np.clip(X[:, cols.index("tempo")], 30, 400))
                fam[gname] = reduce_family(X, 24)
    for s in STEMS:
        p = ds / f"X_stem_{s}.npy"
        if p.exists():
            fam[f"stem_{'guitar' if s == 'other' else s}"] = reduce_family(np.load(p), 48)
    if (ds / "hc_stems.parquet").exists():
        hs = pd.read_parquet(ds / "hc_stems.parquet")
        for gname, rx in STEM_GROUPS.items():
            cols = [c for c in hs.columns if re.match(rx, c)]
            if cols:
                fam[gname] = reduce_family(hs[cols].to_numpy(np.float32).copy(), 16)
    return fam


_SUBSET_W = {}


def subset_max_weights(n, m=None):
    """Weights w[i] such that sum(w * sorted_descending_values) is the expected maximum of m of the n values drawn
    at random without replacement: w[i] = C(n-1-i, m-1) / C(n, m). With n <= m it is the plain maximum."""
    m = min(m or MATCH_SUBSET, n)
    key = (n, m)
    if key not in _SUBSET_W:
        i = np.arange(1, n - m + 1, dtype=np.float64)                 # steps from one rank to the next
        w = (m / n) * np.concatenate([[1.0], np.cumprod((n - i - m + 1) / (n - i))])
        _SUBSET_W[key] = w.astype(np.float32)
    return _SUBSET_W[key]


def cmd_pairs(args):
    ds = ROOT / "dataset"
    t = pd.read_parquet(ds / "tracks.parquet")
    b = pd.read_parquet(ds / "bands.parquet")
    bidx = pd.Series(range(len(b)), index=b["band_id"])
    tb = bidx[t["band_id"]].values                       # band index of each track
    ty = t["year_fixed"].values
    fy = b["first_year"].values
    nb = len(b)
    fam = families(ds)
    print("families:", {k: (v.shape[1], int(np.isfinite(v[:, 0]).sum())) for k, v in fam.items()}, flush=True)

    # candidate pairs: A recorded before B
    A_idx, B_idx = np.where(fy[:, None] < fy[None, :])
    print(f"bands {nb:,}; ordered candidate pairs {len(A_idx):,}", flush=True)
    feats = {}
    early = ty <= (fy[tb] + EARLY_YEARS)
    # bands whose kept tracks all fall after their formative years: use their earliest release instead
    first_have = pd.Series(ty).groupby(tb).transform("min").values
    early |= ty == first_have

    for name, V in fam.items():
        ok = np.isfinite(V[:, 0])
        Vn = V / (np.linalg.norm(V, axis=1, keepdims=True) + 1e-9)
        d = V.shape[1]
        # B side: formative profile and its tracks
        eb = ok & early
        Bsum = np.zeros((nb, d), np.float64)
        np.add.at(Bsum, tb[eb], V[eb])
        Bcnt = np.bincount(tb[eb], minlength=nb).astype(float)
        Bprof = Bsum / np.maximum(Bcnt, 1)[:, None]
        Bprof_n = Bprof / (np.linalg.norm(Bprof, axis=1, keepdims=True) + 1e-9)
        e_rows = np.where(eb)[0]
        e_band = tb[e_rows]
        E = Vn[e_rows]                                    # (M, d) early tracks of every band
        prof_cos = np.full((nb, nb), np.nan, np.float32)  # [A, B]
        match = np.full((nb, nb), np.nan, np.float32)
        proxy = np.zeros((nb, nb), bool)
        for a in range(nb):
            rows = np.where(ok & (tb == a))[0]
            if len(rows) == 0:
                continue
            o = np.argsort(ty[rows], kind="stable")
            rows = rows[o]
            ya = ty[rows]
            P = np.vstack([np.zeros((1, d)), np.cumsum(V[rows].astype(np.float64), axis=0)])
            k = np.searchsorted(ya, fy, side="left")      # how many of A's tracks predate each B
            k0 = int(np.searchsorted(ya, ya[0], side="right"))   # A's earliest release, used when nothing predates B
            px = k == 0
            kk = np.where(px, k0, k)
            prof = P[kk] / kk[:, None]
            prof = prof / (np.linalg.norm(prof, axis=1, keepdims=True) + 1e-9)
            prof_cos[a] = (prof * Bprof_n).sum(axis=1)
            proxy[a] = px
            # track-level matching: for each early track of B, how well the earlier tracks of A match it.
            # The plain maximum grows with the number of tracks A has, so a large catalogue would look like an
            # influence on everybody (a hidden measure of fame). Instead: the expected best match among
            # MATCH_SUBSET tracks of A drawn at random, computed exactly from the sorted similarities.
            St = np.ascontiguousarray((Vn[rows] @ E.T).T)    # (M, nA): one row per early track of any band
            lim = np.where(px, k0, k)[e_band]                # per early track: how many of A's rows are allowed
            St[np.arange(len(rows))[None, :] >= lim[:, None]] = -2
            St.sort(axis=1)
            St = St[:, ::-1]                                 # best first; the rows not allowed sink to the end
            W = np.zeros(St.shape, np.float32)
            for n in np.unique(lim):
                wn = subset_max_weights(int(n))
                W[lim == n, :len(wn)] = wn
            best = (St * W).sum(axis=1)
            tot = np.bincount(e_band, weights=best, minlength=nb)
            match[a] = tot / np.maximum(Bcnt, 1)
        prof_cos[:, Bcnt == 0] = np.nan
        match[:, Bcnt == 0] = np.nan
        feats[f"{name}_cos"] = prof_cos[A_idx, B_idx]
        feats[f"{name}_match"] = match[A_idx, B_idx]
        # the same similarity, seen relative to the two bands' usual level: some later bands resemble everything
        # before them, and some early bands resemble everything after them ("hubs"); a link should stand out from both
        valid = fy[:, None] < fy[None, :]
        M = np.where(valid, match, np.nan)
        with np.errstate(invalid="ignore", divide="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=RuntimeWarning)
                zb = (M - np.nanmean(M, axis=0, keepdims=True)) / (np.nanstd(M, axis=0, keepdims=True) + 1e-6)
                za = (M - np.nanmean(M, axis=1, keepdims=True)) / (np.nanstd(M, axis=1, keepdims=True) + 1e-6)
        feats[f"{name}_zb"] = zb[A_idx, B_idx].astype(np.float32)
        feats[f"{name}_za"] = za[A_idx, B_idx].astype(np.float32)
        if name == "style":
            feats["proxy_profile"] = proxy[A_idx, B_idx].astype(np.float32)
        print(f"  {name}: done", flush=True)

    P = pd.DataFrame(feats)
    P.insert(0, "a", A_idx.astype(np.int32))
    P.insert(1, "b", B_idx.astype(np.int32))
    P["year_gap"] = (fy[B_idx] - fy[A_idx]).astype(np.float32)
    P["a_first"] = fy[A_idx].astype(np.float32)
    P["b_first"] = fy[B_idx].astype(np.float32)
    P["a_tracks"] = np.log1p(b["n_tracks"].values[A_idx]).astype(np.float32)
    P["same_genre"] = (b["genre"].values[A_idx] == b["genre"].values[B_idx]).astype(np.float32)
    P["same_category"] = (b["category"].values[A_idx] == b["category"].values[B_idx]).astype(np.float32)
    ca, cb = b["mb_country"].fillna("").values[A_idx], b["mb_country"].fillna("").values[B_idx]
    P["same_country"] = ((ca == cb) & (ca != "")).astype(np.float32)
    P.to_parquet(ds / "pairs.parquet", index=False)
    print(f"PAIRS {len(P):,} rows, {P.shape[1] - 2} features")


# ============================================================================================ eval ==============
def feature_sets(cols):
    audio_mix = [c for c in cols if re.match(r"^(style|artist|genre400|rhythm|harmony|timbre)_(cos|match|zb|za)$", c)]
    production = [c for c in cols if c.startswith("production_")]
    stems = [c for c in cols if re.match(r"^(stem_\w+|\w+_desc)_(cos|match|zb|za)$", c)]
    # context that does not identify the earlier band: its first year or catalogue size would let the model memorise
    # "this is Black Sabbath", which is fame by another name
    meta = ["year_gap", "b_first", "same_genre", "same_category", "same_country"]
    sets = {
        "context only (genre family, era, country)": meta,
        "full-mix audio": audio_mix,
        "all audio (mix + instruments)": audio_mix + stems,
        "audio + context": audio_mix + stems + meta,
        "audio + context + production": audio_mix + stems + meta + production,
    }
    if stems:
        sets["instruments only"] = stems
        for inst, rx in (("drums", r"^(stem_drums|drums_desc)_"), ("bass", r"^(stem_bass|bass_desc)_"),
                         ("guitars", r"^(stem_guitar|guitar_desc|lead_desc)_"), ("vocals", r"^(stem_vocals|vocal_desc)_")):
            sub = [c for c in stems if re.match(rx, c)]
            if sub:
                sets[f"{inst} only"] = sub
    return sets


def rank_metrics(df, score_col):
    """Per target band: where do its documented influences land among all earlier bands?"""
    aps, r10, r50, aucs = [], [], [], []
    for _, g in df.groupby("b"):
        y = g["y"].values
        if y.sum() == 0 or y.sum() == len(y):
            continue
        s = g[score_col].values
        o = np.argsort(-s, kind="stable")
        yo = y[o]
        hits = np.cumsum(yo)
        aps.append(float((hits[yo == 1] / (np.where(yo == 1)[0] + 1)).mean()))
        r10.append(float(yo[:10].sum() / y.sum()))
        r50.append(float(yo[:50].sum() / y.sum()))
        ranks = pd.Series(s).rank().values
        npos, nneg = y.sum(), len(y) - y.sum()
        aucs.append(float((ranks[y == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg)))
    return dict(MAP=round(float(np.mean(aps)), 4), recall_at_10=round(float(np.mean(r10)), 4),
                recall_at_50=round(float(np.mean(r50)), 4), AUC=round(float(np.mean(aucs)), 4), targets=len(aps))


def source_auc(df, score_col, min_pos=3):
    """Per source band: among the later bands, are the documented followers scored above the rest? (fame cancels out)"""
    out = []
    for _, g in df.groupby("a"):
        y = g["y"].values
        if y.sum() < min_pos or y.sum() == len(y):
            continue
        ranks = g[score_col].rank().values
        npos, nneg = y.sum(), len(y) - y.sum()
        out.append((ranks[y == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg))
    return (round(float(np.mean(out)), 4), len(out)) if out else (None, 0)


def load_labels(path, b):
    e = pd.read_csv(path, dtype=str)
    if "strong" in e.columns:          # comparisons by critics are weak evidence and stay out of the labels
        e = e[e["strong"].astype(str).str.lower() == "true"]
    bidx = pd.Series(range(len(b)), index=b["band_id"])
    e = e[e["source_id"].isin(bidx.index) & e["target_id"].isin(bidx.index)]
    return set(zip(bidx[e["source_id"]].values, bidx[e["target_id"]].values)), e


def digest(items):
    """SHA-256 over one JSON line per item: shows later whether two runs trained on the same bands and pairs."""
    h = hashlib.sha256()
    for item in items:
        h.update((json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
    return h.hexdigest()


def sample_record(b, fold, seed, held, pos, neg):
    names = b["band_id"].to_numpy()
    pairs = lambda df: digest(zip(names[df["a"].to_numpy()], names[df["b"].to_numpy()]))
    held = np.unique(held)
    return dict(fold=fold, seed=seed, targets=int(len(held)), held=digest(sorted(names[held])),
                positives=int(len(pos)), positive_ids=pairs(pos), draws=int(len(neg)), drawn=pairs(neg))


def cmd_eval(args):
    import lightgbm as lgb
    from sklearn.model_selection import GroupKFold
    ds = ROOT / "dataset"
    b = pd.read_parquet(ds / "bands.parquet")
    P = pd.read_parquet(ds / "pairs.parquet")
    pos, edges = load_labels(ROOT / args.labels, b)
    key = P["a"].values.astype(np.int64) * 100000 + P["b"].values
    P["y"] = np.isin(key, np.array([a * 100000 + c for a, c in pos], dtype=np.int64)).astype(np.int8)
    targets = P.loc[P["y"] == 1, "b"].unique()
    D = P[P["b"].isin(targets)].reset_index(drop=True)
    print(f"documented pairs usable {int(P['y'].sum()):,} of {len(pos):,}; target bands with labels {len(targets):,}; "
          f"candidate rows for them {len(D):,}", flush=True)
    sets = feature_sets([c for c in P.columns if c not in ("a", "b", "y")])
    rng = np.random.default_rng(0)
    res = {name: [] for name in sets}
    res["fame of the source only"] = []
    res["style similarity, no training"] = []
    res["fame + audio + context"] = []
    res["fame and audio, stacked"] = []
    samples = []
    gkf = GroupKFold(n_splits=5)
    for fold, (tr_i, te_i) in enumerate(gkf.split(D, D["y"], groups=D["b"])):
        tr, te = D.iloc[tr_i], D.iloc[te_i].copy()
        # training rows: every documented pair and 40 unlabeled pairs per documented one
        neg = tr[tr["y"] == 0]
        neg = neg.sample(n=min(len(neg), 40 * int(tr["y"].sum())), random_state=fold)
        samples.append(sample_record(b, fold, fold, te["b"].unique(), tr[tr["y"] == 1], neg))
        trs = pd.concat([tr[tr["y"] == 1], neg])
        fame = tr[tr["y"] == 1].groupby("a").size()
        te["fame"] = te["a"].map(fame).fillna(0).values + rng.random(len(te)) * 1e-6
        trs = trs.assign(fame=trs["a"].map(fame).fillna(0).values - trs["y"].values)   # leave the row's own label out
        res["fame of the source only"].append(te.assign(s=te["fame"]))
        res["style similarity, no training"].append(te.assign(s=te["style_match"].fillna(-1)))
        for name, cols in list(sets.items()) + [("fame + audio + context", sets["audio + context"] + ["fame"])]:
            m = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=20,
                                   subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0, n_jobs=THREADS)
            m.fit(trs[cols], trs["y"])
            pred = m.predict_proba(te[cols])[:, 1]
            res[name].append(te.assign(s=pred))
            if name == "audio + context":
                audio_te = pred
        # stacked: two numbers per pair, fame and the audio model's score, joined by a logistic regression. The audio
        # scores of the training rows come from inner folds, so the regression never sees a score fitted on its own row.
        from sklearn.linear_model import LogisticRegression
        cols_a = sets["audio + context"]
        inner = np.zeros(len(trs))
        for itr, ite in GroupKFold(n_splits=3).split(trs, trs["y"], groups=trs["b"]):
            mi = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=20,
                                    subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0, n_jobs=THREADS)
            mi.fit(trs.iloc[itr][cols_a], trs.iloc[itr]["y"])
            inner[ite] = mi.predict_proba(trs.iloc[ite][cols_a])[:, 1]
        lg = lambda v: np.log(np.clip(v, 1e-5, 1 - 1e-5) / (1 - np.clip(v, 1e-5, 1 - 1e-5)))
        lr = LogisticRegression(C=1.0, max_iter=500).fit(np.c_[np.log1p(np.clip(trs["fame"].values, 0, None)), lg(inner)], trs["y"])
        res["fame and audio, stacked"].append(te.assign(s=lr.predict_proba(np.c_[np.log1p(te["fame"].values), lg(audio_te)])[:, 1]))
        print(f"fold {fold} done", flush=True)
    out = {"n_documented_pairs": int(P["y"].sum()), "n_target_bands": int(len(targets)), "folds": 5,
           "n_candidate_pairs": int(len(D)), "candidates_per_band": round(len(D) / max(len(targets), 1), 1),
           "n_bands": int(len(b)), "n_pairs_scored": int(len(P)),
           "protocol": "5-fold cross-validation grouped by target band: every band whose influences are ranked was unseen in training",
           "models": {}}
    for name, parts in res.items():
        df = pd.concat(parts)
        mtr = rank_metrics(df, "s")
        sa, ns = source_auc(df, "s")
        # fame is the same number for every pair of one source, so it cannot rank within a source at all
        mtr["per_source_AUC"] = None if name == "fame of the source only" else sa
        mtr["sources_scored"] = ns
        out["models"][name] = mtr
        print(f"{name:42s} {mtr}", flush=True)
    json.dump(out, open(ds / "metrics.json", "w"), indent=1)
    json.dump(samples, open(ds / "samples_eval.json", "w"), indent=1)
    print("EVAL-DONE")


# ============================================================================================ discover ==========
def cmd_discover(args):
    import lightgbm as lgb
    ds = ROOT / "dataset"
    b = pd.read_parquet(ds / "bands.parquet")
    P = pd.read_parquet(ds / "pairs.parquet")
    pos, edges = load_labels(ROOT / args.labels, b)
    key = P["a"].values.astype(np.int64) * 100000 + P["b"].values
    P["y"] = np.isin(key, np.array([a * 100000 + c for a, c in pos], dtype=np.int64)).astype(np.int8)
    sets = feature_sets([c for c in P.columns if c not in ("a", "b", "y")])
    cols = sets["all audio (mix + instruments)"]
    # out-of-fold scores for every pair, so a documented pair is never scored by a model that saw it.
    # Which unlabeled pairs are drawn for training decides more than half of the single links, so the whole thing is
    # repeated on DRAWS samples (same folds) and the scores are averaged. The scores of each sample are kept: the
    # export counts in how many of them a proposed link would have been proposed.
    from sklearn.model_selection import GroupKFold
    folds = list(GroupKFold(n_splits=5).split(P, P["y"], groups=P["b"]))
    draws = np.zeros((DRAWS, len(P)))
    # what drives a score is slow to compute, so only for the pairs that can become a link: the documented ones and each
    # later band's closest earlier bands by plain similarity (the export proposes no others)
    near = (P["y"] == 1).to_numpy(copy=True)
    for c in ("style_match", "artist_match"):
        near |= (P.groupby("b")[c].rank(ascending=False, method="min") <= NEAR).values
    contrib = np.full((len(P), len(cols)), np.nan, np.float32)
    contrib[near] = 0
    samples = []
    for d in range(DRAWS):
        for fold, (tr_i, te_i) in enumerate(folds):
            tr = P.iloc[tr_i]
            lab = tr[tr["b"].isin(tr.loc[tr["y"] == 1, "b"].unique())]
            seed = fold + len(folds) * d
            neg = lab[lab["y"] == 0].sample(n=min(int((lab["y"] == 0).sum()), 40 * int(lab["y"].sum())), random_state=seed)
            samples.append(dict(sample=d, **sample_record(b, fold, seed, P["b"].values[te_i], lab[lab["y"] == 1], neg)))
            trs = pd.concat([lab[lab["y"] == 1], neg])
            m = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=20,
                                   subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0, n_jobs=THREADS)
            m.fit(trs[cols], trs["y"])
            te = P.iloc[te_i]
            draws[d, te_i] = m.predict_proba(te[cols])[:, 1]
            show = te_i[near[te_i]]
            contrib[show] += (m.predict_proba(P.iloc[show][cols], pred_contrib=True)[:, :-1] / DRAWS).astype(np.float32)
        print(f"sample {d + 1} of {DRAWS} scored", flush=True)
    P["score"] = draws.mean(axis=0)
    json.dump(samples, open(ds / "samples_discover.json", "w"), indent=1)
    groups = {"overall sound": r"^(style|artist|genre400|timbre)_", "rhythm and drums": r"^(rhythm|stem_drums|drums_desc)_",
              "riffs and guitars": r"^(harmony|stem_guitar|guitar_desc)_", "lead guitar": r"^lead_desc_",
              "bass": r"^(stem_bass|bass_desc)_", "vocals": r"^(stem_vocals|vocal_desc)_"}
    for gname, rx in groups.items():
        idx = [i for i, c in enumerate(cols) if re.match(rx, c)]
        P["drv_" + gname] = contrib[:, idx].sum(axis=1) if idx else 0.0
    P[["a", "b", "y", "score", "year_gap"] + [c for c in P.columns if c.startswith("drv_")]].to_parquet(ds / "scores.parquet", index=False)
    pd.DataFrame(dict(a=P["a"], b=P["b"], **{f"s{d}": draws[d].astype(np.float32) for d in range(DRAWS)})).to_parquet(ds / "draws.parquet", index=False)
    top = P.sort_values("score", ascending=False).groupby("b").head(args.top)
    top = top.assign(source=b["band"].values[top["a"]], target=b["band"].values[top["b"]],
                     source_year=b["first_year"].values[top["a"]], target_year=b["first_year"].values[top["b"]])
    top.to_csv(ds / "proposed_links.csv", index=False)
    print(f"DISCOVER-DONE pairs scored {len(P):,}; top-{args.top} lists written for {top['b'].nunique():,} bands")


def cmd_similar(args):
    """A second yardstick, independent of the influence labels: do bands that listeners treat as similar
    (ListenBrainz sessions, Deezer and Last.fm related artists) also come out close in the audio measurements?"""
    ds = ROOT / "dataset"
    b = pd.read_parquet(ds / "bands.parquet")
    P = pd.read_parquet(ds / "pairs.parquet")
    bidx = pd.Series(range(len(b)), index=b["band_id"])
    key = P["a"].values.astype(np.int64) * 100000 + P["b"].values
    out = {}
    files = {"listenbrainz": ("labels/similar_artists.csv", "listenbrainz"), "deezer": ("labels/similar_artists.csv", "deezer"),
             "lastfm": ("labels/lastfm_similar.csv", None)}
    cols = [c for c in ("style_match", "artist_match", "genre400_match", "rhythm_match", "harmony_match", "timbre_match",
                        "stem_guitar_match", "stem_drums_match", "stem_vocals_match") if c in P.columns]
    for name, (path, src) in files.items():
        f = ROOT / path
        if not f.exists():
            continue
        s = pd.read_csv(f, dtype=str).fillna("")
        if src:
            s = s[s["source"] == src]
        if "identity_ok" in s:                  # Last.fm mixes namesakes on one page: only pages that are surely the band's own
            s = s[s["identity_ok"] == "1"]
        s = s[(s["similar_band_id"] != "") & s["band_id"].isin(bidx.index) & s["similar_band_id"].isin(bidx.index)]
        i, j = bidx[s["band_id"]].values, bidx[s["similar_band_id"]].values
        pos = set(np.minimum(i, j).astype(np.int64) * 100000 + np.maximum(i, j))
        # a pair is in the table once, earlier band first, whichever way round the similarity was listed
        both = np.minimum(P["a"].values, P["b"].values).astype(np.int64) * 100000 + np.maximum(P["a"].values, P["b"].values)
        y = np.isin(both, np.fromiter(pos, dtype=np.int64))
        res = {"pairs": int(y.sum())}
        for c in cols:
            v = P[c].values
            ok = np.isfinite(v)
            r = pd.Series(v[ok]).rank().values
            yy = y[ok]
            npos, nneg = yy.sum(), (~yy).sum()
            if npos and nneg:
                res[c] = round(float((r[yy].sum() - npos * (npos + 1) / 2) / (npos * nneg)), 4)
        out[name] = res
        print(name, res, flush=True)
    json.dump(out, open(ds / "similar_metrics.json", "w"), indent=1)
    print("SIMILAR-EVAL-DONE")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["dataset", "pairs", "eval", "discover", "similar"])
    ap.add_argument("--labels", default="labels/influence_edges.csv")
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args()
    {"dataset": cmd_dataset, "pairs": cmd_pairs, "eval": cmd_eval, "discover": cmd_discover, "similar": cmd_similar}[args.cmd](args)


if __name__ == "__main__":
    main()
