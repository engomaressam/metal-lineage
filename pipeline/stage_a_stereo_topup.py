#!/usr/bin/env python3
"""Stereo excerpts for the bands that were left out of the stems tier (the background artists), so that every band
of the data set gets the same instrument measurements. Without them the model can tell a background artist from
the missing values alone, which is a hidden cue about who is widely cited.

For each such band, a few of its analysed tracks (spread evenly) are read again and the middle 20 s of both
analysis windows are cut in stereo, at exactly the window positions recorded for the mono excerpts.

Usage: stage_a_stereo_topup.py [--per-band 6] [--copy-to <folder>]
Writes cache/stereo/<..>/<tid>.ogg, a copy of the new files under --copy-to (same layout), and out/topup_tids.txt
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import stage_a_excerpts as A  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-band", type=int, default=6)
    ap.add_argument("--remote", default="library:")
    ap.add_argument("--copy-to", default="")
    args = ap.parse_args()
    cache = A.ROOT / "cache"
    work = A.ROOT / "work/dl_topup"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)

    def log(msg):
        print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)

    wins = {}
    for line in open(cache / "index.jsonl", encoding="utf-8"):
        try:
            o = json.loads(line)
        except Exception:
            continue
        if o.get("ok") and o.get("wins"):
            wins[o["tid"]] = o["wins"]
    df = pd.read_parquet(A.ROOT / "out/catalog/tracks.parquet")
    df = df[df["tier1"] & (df["md5"] != "")].drop_duplicates("md5")
    with_stems = set(df.loc[df["stems"], "band_key"])
    rest = df[~df["band_key"].isin(with_stems) & ~df["is_image"] & df["md5"].isin(set(wins))]
    picks = []
    for _, g in rest.groupby("band_key", sort=False):
        idx = list(g.index)
        n = min(args.per_band, len(idx))
        picks += [idx[i] for i in sorted({round(i * (len(idx) - 1) / max(n - 1, 1)) for i in range(n)})]
    todo = df.loc[picks]
    log(f"bands without stems {rest['band_key'].nunique():,}; tracks chosen {len(todo):,} ({todo['size'].sum() / 1e9:,.1f} GB to read)")

    made, bad = [], 0
    for n, (bp, g) in enumerate(todo.groupby("band_path", sort=False)):
        rows = g.to_dict("records")
        need = [r for r in rows if not (cache / "stereo" / r["md5"][:2] / f"{r['md5']}.ogg").exists()]
        made += [r["md5"] for r in rows if r not in need]
        if not need:
            continue
        dest = work / f"b{n:05d}"
        A.fetch(args.remote, bp, [r["path"][len(bp) + 1:] for r in need], dest, 8, log)
        for r in need:
            tid = r["md5"]
            local = dest / r["path"][len(bp) + 1:]
            out = cache / "stereo" / tid[:2] / f"{tid}.ogg"
            if not local.exists():
                bad += 1
                continue
            err = A.cut(local, [(s + (L - 20) / 2, 20.0) if L >= 20 else (s, L) for s, L in wins[tid]], out, False)
            if err:
                bad += 1
                log(f"failed {tid}: {err}")
            else:
                made.append(tid)
        shutil.rmtree(dest, ignore_errors=True)
        if n % 20 == 0:
            log(f"{n + 1} bands, {len(made):,} stereo excerpts")
    (A.ROOT / "out/topup_tids.txt").write_text("".join(t + chr(10) for t in made), encoding="utf-8")
    if args.copy_to:
        for tid in made:
            dst = Path(args.copy_to) / "cache/stereo" / tid[:2] / f"{tid}.ogg"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(cache / "stereo" / tid[:2] / f"{tid}.ogg", dst)
    shutil.rmtree(work, ignore_errors=True)
    log(f"TOPUP-DONE stereo excerpts {len(made):,}; failed {bad}")


if __name__ == "__main__":
    main()
