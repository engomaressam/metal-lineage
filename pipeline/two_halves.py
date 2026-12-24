#!/usr/bin/env python3
"""Two Halves of a Song: how much does a song change between its first third and its second?

Every track is measured in two windows of 30 seconds, one near 30 % of its length (first riff, verse) and one near 65 % (where
bridges and solos usually sit). The rest of the project takes the mean of the two. This study keeps the difference.

  prep     both windows of every track in one file (two_halves/windows.npz), from the per-window descriptors of stage B and
           the two per-window numbers of the separated instruments (share of the time with singing, with lead guitar)
  tune     which descriptors make the best measure of change: tried against songs whose change is known from the separated
           instruments, and for how well one half of a band's records agrees with the other
  test     the tests of the measure and the figures of the page: two_halves/test.json
  export   halves.json and halves/<band>.json for the page
Order for a new data set: prep on the machine that holds features/, the other commands anywhere from that one file and dataset/.

The measure of change: the two windows are compared in the 51 descriptors of the colour of the sound (how the energy is spread from
bass to treble, brightness, noisiness, roughness: the "timbre" group of model.py), every descriptor on the scale of its usual spread
over all windows. A long song has its windows further apart and changes more, so a song is placed among the songs whose windows are
as far apart as its own: 0 for the least change of its length, 100 for the most.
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
DS = ROOT / "dataset"
OUT = ROOT / "two_halves"
STEM_COLS = ["vox_presence_w1", "vox_presence_w2", "lead_share_w1", "lead_share_w2"]
GROUPS = {   # the descriptors of the full recording, by what they describe (as in model.py)
    "rhythm": r"^(tempo|tempo2|tempo_ratio|pulse_clarity|onset_rate|onset_sd|beat_cv|perc_ratio|beatspec\d+)$",
    "harmony": r"^(deg\d+|key_clarity|minor|chroma_entropy|rootdeg\d+|rootmove\d+|root_change_rate|root_entropy|harm_change|low_note|low_centroid)$",
    "timbre": r"^(mfcc\d+|mfcc\d+_sd|contrast\d|centroid|centroid_sd|rolloff85|bandwidth|flatness|flux|zcr|band_\w+)$",
    "production": r"^(rms_db|loud_range|crest)$",
}
MEASURE = "timbre"        # chosen with `tune`
STYLES = ["proto", "heavy", "doom", "thrash", "power", "prog", "death", "black"]
SHORTEST = 120            # seconds: below this the two windows lie next to each other, and the track is rarely a song
CLIP = 4.0                # a descriptor counts for at most this many of its usual spreads: one wrong reading is not a new song
MIN_ALBUM = 4             # songs of a release, to say how far apart its songs are
CLASSES = 20              # a song is compared with the songs whose windows are as far apart: this many classes of equal size
VARIANT = r"\b(?:live|demo|version|mix|edit|bonus|unreleased|rehearsal|acoustic)\b.*[\)\]]|\bdemo\b|bonus track|\bversion$"      # another recording of a song
LEAKED = 0.99             # "singing all the time": nearly always other instruments that leaked into the separated voice, so not counted
SANG, SILENT = 0.30, 0.10  # the voice leaves: it sang for this share of the first window or more, and for less than that of the second
ENTERS = 0.20             # the lead guitar comes in: its share of the time rises by this much
SAME, CHANGED = (0.10, 0.05), (0.40, 0.30)      # known from the separated instruments: voice and lead both nearly the same; one of them much changed
MIN_SONGS = 10            # a band is placed with this many songs or more
LENGTHS = [2, 3, 4, 5, 6, 8, 10]                # minutes: the classes of the chart of song length
KNOWN = [("metallica", "One"), ("metallica", "Fade To Black"), ("metallica", "Welcome Home"), ("metallica", "Master of Puppets"), ("metallica", "Orion"), ("led-zeppelin", "Stairway To Heaven"),
         ("queen", "Bohemian Rhapsody"), ("iron-maiden", "Hallowed Be Thy Name"), ("iron-maiden", "Rime of The Ancient Mariner"), ("iron-maiden", "The Trooper"), ("black-sabbath", "Black Sabbath"),
         ("black-sabbath", "War Pigs"), ("black-sabbath", "Paranoid"), ("black-sabbath", "Heaven And Hell"), ("deep-purple", "Child In Time"), ("deep-purple", "Highway Star"),
         ("judas-priest", "Victim of Changes"), ("judas-priest", "Beyond The Realms of Death"), ("judas-priest", "Painkiller"), ("slayer", "Angel of Death"), ("slayer", "Raining Blood"),
         ("megadeth", "Holy Wars"), ("megadeth", "Hangar 18"), ("motorhead", "Ace of Spades"), ("rainbow", "Stargazer"), ("dio", "Holy Diver"), ("manowar", "Battle Hymn"), ("candlemass", "Solitude"),
         ("burzum", "Dunkelheit"), ("rush", "Xanadu"), ("rush", "2112"), ("helloween", "Halloween"), ("helloween", "Keeper of The Seven Keys"), ("bathory", "One Rode To Asa Bay"),
         ("electric-wizard", "Funeralopolis"), ("sleep", "Dopesmoker"), ("mercyful-fate", "Satan's Fall"), ("pentagram-us", "Forever My Queen"), ("saint-vitus", "Born Too Late"), ("venom", "Black Metal"),
         ("kreator", "Pleasure To Kill"), ("death", "Pull The Plug"), ("savatage", "Gutter Ballet"), ("queensryche", "Suite Sister Mary"), ("ac-dc", "Thunderstruck")]
# 45 songs many know, written down before the result of any song was looked at; those that are in the data are shown, hits and misses alike (docs 11)


# ---------------------------------------------------------------------------------------------- both windows in one file
def cmd_prep(args):
    OUT.mkdir(exist_ok=True)
    want = set(open(args.tids, encoding="utf-8").read().split()) if args.tids else set(pd.read_parquet(DS / "tracks.parquet", columns=["tid"])["tid"])
    parts = []
    for f in sorted((ROOT / "features/handcrafted_mix").glob("part-*.parquet")):
        d = pd.read_parquet(f)
        if "tid" not in d or "win" not in d:                         # an empty part
            continue
        if "error" in d:
            d = d[d["error"].isna()].drop(columns=["error"])
        parts.append(d[d["tid"].isin(want) & d["win"].isin([0, 1])])
    d = pd.concat(parts, ignore_index=True).drop_duplicates(["tid", "win"], keep="last")
    cols = [c for c in d.columns if c not in ("tid", "win")]
    a, b = d[d["win"] == 0].set_index("tid"), d[d["win"] == 1].set_index("tid")
    tids = sorted(set(a.index) & set(b.index))
    print(f"tracks asked {len(want):,}, with a first window {len(a):,}, with both {len(tids):,}; descriptors {len(cols)}", flush=True)
    where = {}                                                   # where the windows sit in the track: the journal of stage A
    for line in open(ROOT / "cache/index.jsonl", encoding="utf-8"):
        o = json.loads(line)
        if o.get("ok") and o.get("tid") in want and len(o.get("wins") or []) == 2:
            where[o["tid"]] = (o["wins"][0][0], o["wins"][1][0], o.get("dur", 0.0))
    at = np.array([where.get(t, (np.nan, np.nan, np.nan)) for t in tids], np.float32)
    stems = []
    for f in sorted((ROOT / "features/handcrafted_stems").glob("part-*.parquet")):
        try:
            s = pd.read_parquet(f, columns=["tid"] + STEM_COLS)
        except Exception:                                        # a part from before the columns existed
            continue
        stems.append(s[s["tid"].isin(want)])
    s = pd.concat(stems, ignore_index=True).drop_duplicates("tid", keep="last").set_index("tid").reindex(tids)
    np.savez_compressed(OUT / "windows.npz", tids=np.array(tids), cols=np.array(cols), w1=a.loc[tids, cols].to_numpy(np.float32), w2=b.loc[tids, cols].to_numpy(np.float32),
                        start1=at[:, 0], start2=at[:, 1], dur=at[:, 2], **{c: s[c].to_numpy(np.float32) for c in STEM_COLS})
    print(f"PREP-DONE {len(tids):,} tracks, place of the windows known for {int(np.isfinite(at[:, 0]).sum()):,}, separated with both windows {int(s['vox_presence_w2'].notna().sum()):,}, "
          f"{(OUT / 'windows.npz').stat().st_size / 1e6:.1f} MB")


# ---------------------------------------------------------------------------------------------- the songs and the measure
def scale(A, B):
    """Both windows on one scale for every descriptor: the middle value and the usual spread of all windows together."""
    X = np.concatenate([A, B])
    med = np.nanmedian(X, axis=0)
    mad = 1.4826 * np.nanmedian(np.abs(X - med), axis=0)
    sd = np.where(mad > 1e-9, mad, np.nanstd(X, axis=0) + 1e-9)
    f = lambda M: np.clip((np.where(np.isfinite(M), M, med) - med) / sd, -8, 8).astype(np.float32)
    return f(A), f(B)


def far(Za, Zb):
    """How far two windows are apart: the root mean square of the differences of their descriptors."""
    return np.sqrt((np.clip(Za - Zb, -CLIP, CLIP) ** 2).mean(1))


def load():
    """The songs with both windows, each with its band as the site shows it; both windows on one scale, and as they were measured."""
    sys.path.insert(0, str(Path(__file__).parent))
    from export_site import identities
    z = np.load(OUT / "windows.npz")
    cols = [str(c) for c in z["cols"]]
    w = pd.DataFrame(dict(tid=z["tids"].astype(str), row=np.arange(len(z["tids"])), start1=z["start1"], start2=z["start2"]))
    for c in STEM_COLS:
        w[c] = z[c]
    t = pd.read_parquet(DS / "tracks.parquet")
    b = pd.read_parquet(DS / "bands.parquet").reset_index(drop=True)
    fam, names, ids, canon = identities(b)
    at = pd.Series(range(len(b)), index=b["band_id"])
    c = np.array(canon)[at[t["band_id"]].values]
    since = b["first_year"].astype(int).to_numpy()
    t["namesake"] = since[at[t["band_id"]].values] < since[c] - 2           # "the same band" years before it began
    t["band_id"], t["site_id"], t["band"] = b["band_id"].to_numpy()[c], np.array(ids, object)[c], np.array(names, object)[c]
    t["family"] = np.array(fam, object)[c]
    t["country"] = b["mb_country"].fillna("").to_numpy()[c]
    t["since"] = since[c]
    t = t.merge(w, on="tid", how="inner")
    t["gap"] = t["start2"] - t["start1"]
    other = t["title"].fillna("").str.contains(VARIANT, case=False, regex=True)
    t = t[~t["is_image"] & ~t["namesake"] & ~other & (t["dur"] >= SHORTEST) & t["gap"].notna()].reset_index(drop=True)
    R1, R2 = z["w1"][t["row"].values], z["w2"][t["row"].values]
    A, B = scale(R1, R2)
    groups = {g: np.array([i for i, c in enumerate(cols) if re.match(rx, c)]) for g, rx in GROUPS.items()}
    return t, A, B, cols, groups, R1, R2


def between(t, A, B, seed=0, pairs=6):
    """How far apart two different songs of one release are, one window of each: for every song the middle value over a few
    other songs of its release (its second window against their first, as within a song)."""
    rng = np.random.default_rng(seed)
    out = np.full(len(t), np.nan, np.float32)
    for _, ix in t.groupby("release_id").indices.items():
        if len(ix) < MIN_ALBUM:
            continue
        ds = [far(B[ix], A[ix[(np.arange(len(ix)) + rng.integers(1, len(ix))) % len(ix)]]) for _ in range(pairs)]     # another song, never itself
        out[ix] = np.median(ds, 0)
    return out


def songs():
    """Every song of the study with its numbers: change, the place among songs of its length, loudness, voice and lead guitar."""
    t, A, B, cols, groups, R1, R2 = load()
    ix = groups[MEASURE]
    t["change"] = far(A[:, ix], B[:, ix])
    t["other"] = between(t, A[:, ix], B[:, ix])
    t["cls"] = pd.qcut(t["gap"], CLASSES, labels=False, duplicates="drop")
    t["pct"] = t.groupby("cls")["change"].rank(pct=True) * 100
    t["db"] = R2[:, cols.index("rms_db")] - R1[:, cols.index("rms_db")]
    v1, v2 = t["vox_presence_w1"], t["vox_presence_w2"]
    heard = v1.notna() & (v1 < LEAKED) & (v2 < LEAKED)
    t["v1"], t["v2"] = v1.where(heard), v2.where(heard)
    t["l1"], t["l2"] = t["lead_share_w1"], t["lead_share_w2"]
    t["gone"] = ((t["v1"] >= SANG) & (t["v2"] < SILENT)).astype(float).where(heard)
    t["enters"] = (t["l2"] - t["l1"] >= ENTERS).astype(float).where(t["l1"].notna())
    t["decade"] = (t["year_fixed"] // 10 * 10).clip(1970, 2020)
    return t, A, B, groups


def auc(x, y):
    """The chance that a song of the group y has the larger x than a song outside it."""
    r = pd.Series(x).rank().to_numpy()
    n1 = int(y.sum())
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1)))


def known(t):
    """Songs whose change is known from the separated instruments: the voice and the lead guitar both nearly the same, or one much changed."""
    dv, dl = (t["v2"] - t["v1"]).abs(), (t["l2"] - t["l1"]).abs()
    ok = t["v1"].notna() & t["l1"].notna()
    return (ok & (dv < SAME[0]) & (dl < SAME[1])).to_numpy(), (ok & ((dv > CHANGED[0]) | (dl > CHANGED[1]))).to_numpy()


def halves_agree(t, col, least=6):
    """Is a band's value a trait of the band? Its releases in order, every second one on one side: the correlation of the two sides."""
    d = t[t["family"].isin(STYLES)][["site_id", "release_id", "year_fixed", "family", col]].dropna()
    o = d.drop_duplicates("release_id").sort_values(["site_id", "year_fixed", "release_id"])
    o["k"] = o.groupby("site_id").cumcount() % 2
    a = d.merge(o[["release_id", "k"]], on="release_id").groupby(["site_id", "k"])[col].agg(["mean", "size"]).unstack()
    ok = (a["size"][0] >= least) & (a["size"][1] >= least)
    x, y = a["mean"][0][ok], a["mean"][1][ok]
    fam = d.drop_duplicates("site_id").set_index("site_id")["family"].reindex(x.index)
    xs, ys = x - x.groupby(fam).transform("mean"), y - y.groupby(fam).transform("mean")
    return int(ok.sum()), float(np.corrcoef(x, y)[0, 1]), float(np.corrcoef(xs, ys)[0, 1])


def cmd_tune(args):
    t, A, B, groups = songs()
    same, changed = known(t)
    k = same | changed
    few = np.array([i for i, c in enumerate(np.load(OUT / "windows.npz")["cols"]) if str(c) in ("perc_ratio", "onset_rate", "pulse_clarity", "onset_sd")])
    sq = lambda ix: (np.clip(A[:, ix] - B[:, ix], -CLIP, CLIP) ** 2).mean(1)
    tries = {"timbre": sq(groups["timbre"]), "rhythm": sq(groups["rhythm"]), "harmony": sq(groups["harmony"]), "production": sq(groups["production"]),
             "all four, each a quarter": np.mean([sq(ix) for ix in groups.values()], 0), "without harmony": np.mean([sq(groups[g]) for g in ("rhythm", "timbre", "production")], 0),
             "timbre, production, four of rhythm": (sq(groups["timbre"]) + sq(groups["production"]) + sq(few)) / 3}
    print(f"songs {len(t):,}; known the same {int(same.sum()):,}, known changed {int(changed.sum()):,}")
    print("measure | tells known change from none (0.5 luck, 1 always) | one half of a band's records against the other, songs placed among those of their length")
    for name, v in tries.items():
        t["_v"] = np.sqrt(v)
        t["_p"] = t.groupby("cls")["_v"].rank(pct=True)
        n, r, rs = halves_agree(t, "_p")
        print(f"  {name:36s} {auc(t['_v'].to_numpy()[k], changed[k]):.3f} | {r:.3f} ({n} bands), within a style {rs:.3f}")
    print("TUNE-DONE")


# ---------------------------------------------------------------------------------------------- the tests and the figures
def once(t, col, least=3, by="site_id"):
    """Every band counts once: its mean, if it has a few songs."""
    g = t.groupby(by)[col].agg(["mean", "count"])
    return g["mean"][g["count"] >= least].to_numpy(float)


def ci(x, times=1.0, digits=1, n=2000, seed=0):
    """Mean of the bands and where 95 of 100 means lie when the bands are drawn again."""
    if len(x) < 5:
        return None
    m = x[np.random.default_rng(seed).integers(0, len(x), (n, len(x)))].mean(1)
    return [round(float(x.mean()) * times, digits), round(float(np.percentile(m, 2.5)) * times, digits), round(float(np.percentile(m, 97.5)) * times, digits)]


def figures(d):
    """What the songs of a group do, every band counting once: place among songs of their length, voice and lead guitar in both windows."""
    row = dict(songs=int(len(d)), bands=int(d["site_id"].nunique()), heard=int(d["v1"].notna().sum()), heard_bands=int(d[d["v1"].notna()]["site_id"].nunique()),
               place=ci(once(d, "pct")), loud=ci(once(d.assign(a=d["db"].abs()), "a"), digits=2))
    for c in ("v1", "v2", "l1", "l2", "gone", "enters"):
        row[c] = ci(once(d, c), times=100)
    return row


def cmd_test(args):
    t, A, B, groups = songs()
    res = dict(songs=int(len(t)), bands=int(t["site_id"].nunique()), releases=int(t["release_id"].nunique()), heard=int(t["v1"].notna().sum()), leaked=int((t["vox_presence_w1"].notna() & t["v1"].isna()).sum()),
               lead=int(t["l1"].notna().sum()))
    s = t[t["family"].isin(STYLES)]
    res["styles_songs"], res["styles_bands"] = int(len(s)), int(s["site_id"].nunique())
    # 1. is a song closer to itself than to another song of its release?
    o = t[t["other"].notna()].assign(closer=lambda d: (d["change"] < d["other"]).astype(float))
    res["own"] = dict(songs=int(len(o)), closer=ci(once(o, "closer"), times=100), within=round(float(o["change"].median()), 3), between=round(float(o["other"].median()), 3))
    # 2. does the measure answer when the change is known?
    same, changed = known(t)
    k = same | changed
    res["known"] = dict(same=int(same.sum()), changed=int(changed.sum()), auc=round(auc(t["change"].to_numpy()[k], changed[k]), 3),
                        styles={f: round(auc(t["change"].to_numpy()[k & (t["family"] == f).to_numpy()], changed[k & (t["family"] == f).to_numpy()]), 3) for f in STYLES})
    # 3. longer songs change more
    t["len"] = pd.cut(t["dur"] / 60, LENGTHS + [1e4], labels=False, right=False)
    mid = float(o["other"].median())
    res["length"] = dict(minutes=LENGTHS, unit=round(mid, 3), all=[round(float(v) / mid * 100, 1) for v in t.groupby("len")["change"].median()], n=[int(v) for v in t.groupby("len").size()],
                         styles={f: [round(float(v) / mid * 100, 1) for v in t[t["family"] == f].groupby("len")["change"].median().reindex(range(len(LENGTHS)))] for f in STYLES},
                         gap=[round(float(v)) for v in t.groupby("len")["gap"].median()])
    # 4. the styles, the decades
    res["all"] = figures(s)
    res["styles"] = {f: figures(s[s["family"] == f]) for f in STYLES}
    res["decades"] = {str(int(y)): figures(d) for y, d in s.groupby("decade")}
    res["decades_heavy"] = {str(int(y)): figures(d) for y, d in s[s["family"] == "heavy"].groupby("decade")}
    res["loudness"] = dict(same=round(float((s["db"].abs() < 1).mean()) * 100, 1), louder=round(float((s["db"] >= 3).mean()) * 100, 1), quieter=round(float((s["db"] <= -3).mean()) * 100, 1))
    # 5. is a band's place a trait of the band?
    n, r, rs = halves_agree(t, "pct")
    res["trait"] = dict(bands=n, agree=round(r, 3), agree_in_style=round(rs, 3))
    for c in ("gone", "enters"):
        n, r, rs = halves_agree(t, c, least=4)
        res["trait"][c] = dict(bands=n, agree=round(r, 3), agree_in_style=round(rs, 3))
    # 6. songs many know
    try:
        from song_titles import song_title as shown
    except ImportError:                                           # the titles as they are, where the private cleaning of titles is not there
        shown = lambda title, band, album: title
    rows = []
    for band, title in KNOWN:
        q = t[(t["site_id"] == band) & t["title"].str.contains(title, case=False, regex=False)].sort_values(["year_fixed", "dur"])
        if len(q):
            r = q.iloc[0]
            rows.append(dict(band=r["band"], id=band, title=shown(r["title"], r["band"], r["album"]) or title, year=int(r["year_fixed"]), minutes=round(float(r["dur"]) / 60, 1), place=int(round(r["pct"])), db=round(float(r["db"]), 1),
                             voice=None if pd.isna(r["v1"]) else [int(round(r["v1"] * 100)), int(round(r["v2"] * 100))], lead=None if pd.isna(r["l1"]) else [int(round(r["l1"] * 100)), int(round(r["l2"] * 100))]))
        else:
            print("  not in the data:", band, title)
    res["known_songs"], res["known_asked"] = rows, len(KNOWN)
    json.dump(res, open(OUT / "test.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    a = res["all"]
    print(f"songs {res['songs']:,} of {res['bands']:,} bands; in the eight styles {res['styles_songs']:,} of {res['styles_bands']:,}; separated and heard {res['heard']:,} (leaked voice left out {res['leaked']:,})")
    print(f"own windows closer than another song's: {res['own']['closer']} of 100 songs; change {res['own']['within']} against {res['own']['between']}")
    print(f"known change against none: {res['known']['auc']} ({res['known']['changed']:,} against {res['known']['same']:,}); by style {res['known']['styles']}")
    print(f"length: {res['length']['all']} per cent of the way to another song, for {LENGTHS} minutes and more")
    print(f"voice {a['v1']} -> {a['v2']}, lead {a['l1']} -> {a['l2']}, the voice leaves {a['gone']}, the lead comes in {a['enters']}; loudness differs by {a['loud']} dB; {res['loudness']}")
    for f in STYLES:
        r = res["styles"][f]
        print(f"  {f:7s} bands {r['bands']:4d} place {r['place']} | voice {r['v1'][0]} -> {r['v2'][0]} | lead {r['l1'][0]} -> {r['l2'][0]} | leaves {r['gone']} | comes in {r['enters']}")
    for y, r in res["decades"].items():
        h = res["decades_heavy"].get(y)
        print(f"  {y}s bands {r['bands']:4d} place {r['place']} | lead {r['l1'][0]} -> {r['l2']} | leaves {r['gone'][0]} | loud {r['loud']} | heavy alone: lead second window {h['l2'] if h else None}")
    print(f"a band's place, one half of its records against the other: {res['trait']}")
    for r in rows:
        print(f"  {r['band']}: {r['title']} ({r['year']}, {r['minutes']} min) place {r['place']}, {r['db']:+.1f} dB, voice {r['voice']}, lead {r['lead']}")
    print("TEST-DONE")


# ---------------------------------------------------------------------------------------------- for the page
def cmd_export(args):
    sys.path.insert(0, str(Path(__file__).parent))
    from song_titles import song_title
    t, A, B, groups = songs()
    test = json.load(open(OUT / "test.json", encoding="utf-8"))
    on_map = {x["id"] for x in json.load(open(args.graph, encoding="utf-8"))["nodes"]} if args.graph else set()
    to = Path(args.to)
    if (to / "halves").exists():
        shutil.rmtree(to / "halves")
    (to / "halves").mkdir(parents=True)
    pc = lambda v: None if pd.isna(v) else int(round(float(v) * 100))
    bands, n_songs = [], 0
    for sid, d in t.groupby("site_id"):
        if len(d) < MIN_SONGS:
            continue
        r = d.iloc[0]
        h = d[d["v1"].notna()]
        bands.append(dict(id=sid, name=r["band"], year=int(r["since"]), country=r["country"], family=r["family"], on_map=int(sid in on_map), songs=int(len(d)),
                          place=round(float(d["pct"].mean()), 1), se=round(float(d["pct"].std() / np.sqrt(len(d))), 1), heard=int(len(h)),
                          gone=pc(h["gone"].mean()) if len(h) >= 5 else None, enters=pc(d["enters"].mean()) if d["l1"].notna().sum() >= 5 else None,
                          v1=pc(h["v1"].mean()) if len(h) >= 5 else None, v2=pc(h["v2"].mean()) if len(h) >= 5 else None,
                          l1=pc(d["l1"].mean()) if d["l1"].notna().sum() >= 5 else None, l2=pc(d["l2"].mean()) if d["l1"].notna().sum() >= 5 else None))
        rows = []
        for x in d.sort_values(["year_fixed", "release_id", "tid"]).itertuples():
            title = song_title(x.title, x.band, x.album)
            if title:
                rows.append([title, int(x.year_fixed), round(x.dur / 60, 1), int(round(x.pct)), round(float(x.db), 1), pc(x.v1), pc(x.v2), pc(x.l1), pc(x.l2)])
        n_songs += len(rows)
        json.dump(dict(song_fields=["title", "year", "minutes", "place", "db", "v1", "v2", "l1", "l2"], songs=rows), open(to / "halves" / f"{sid}.json", "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
    for f in set(b["family"] for b in bands):                    # the place among the bands of its style
        mine = sorted((b for b in bands if b["family"] == f), key=lambda b: -b["place"])
        for k, b in enumerate(mine):
            b["rank"], b["of"] = k + 1, len(mine)
    fields = ["id", "name", "year", "country", "family", "on_map", "songs", "place", "se", "rank", "of", "heard", "gone", "enters", "v1", "v2", "l1", "l2"]
    out = dict(generated=time.strftime("%Y-%m-%d"), styles=STYLES, rule=dict(shortest=SHORTEST, classes=CLASSES, sang=SANG, silent=SILENT, enters=ENTERS, leaked=LEAKED, min_songs=MIN_SONGS, descriptors=int(len(groups[MEASURE]))),
               counts=dict(songs=test["songs"], bands=test["bands"], releases=test["releases"], heard=test["heard"], placed=len(bands), listed=n_songs),
               band_fields=fields, bands=[[b[k] for k in fields] for b in sorted(bands, key=lambda b: b["id"])], test=test)
    json.dump(out, open(to / "halves.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"EXPORT-DONE {len(bands):,} bands with {MIN_SONGS} songs or more, {n_songs:,} songs listed; halves.json {(to / 'halves.json').stat().st_size / 1e3:.0f} KB, "
          f"halves/ {sum(f.stat().st_size for f in (to / 'halves').iterdir()) / 1e6:.1f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prep", "tune", "test", "export"])
    ap.add_argument("--tids", default="", help="prep: a text file of track ids, for a machine without dataset/")
    ap.add_argument("--graph", default="", help="export: the published graph.json, for the links to the band pages")
    ap.add_argument("--to", default=str(OUT / "site"), help="export: where halves.json and halves/ go")
    args = ap.parse_args()
    globals()["cmd_" + args.cmd](args)
