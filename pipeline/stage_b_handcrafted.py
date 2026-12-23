#!/usr/bin/env python3
"""Stage B2: interpretable descriptors of the full mix, one row per analysis window (two windows per track).

Reads the mono excerpt cache, writes parquet shards. Resumable; --follow keeps polling until stage A is done.
Usage: stage_b_handcrafted.py [--workers 6] [--follow]
"""
import argparse
import os
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("NUMBA_NUM_THREADS", "1")
warnings.filterwarnings("ignore")
import numpy as np
import pandas as pd
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
WIN = 30 * 32000


def one(path):
    import audiofeat
    tid = Path(path).stem
    try:
        y, sr = sf.read(path, dtype="float32", always_2d=True)
        y = y.mean(axis=1)
        rows = []
        n_win = max(1, round(len(y) / WIN)) if len(y) >= WIN * 1.5 else 1
        seg = len(y) // n_win
        for w in range(n_win):
            part = y[w * seg:(w + 1) * seg]
            if len(part) < 32000 * 10:
                continue
            f = audiofeat.mix_features(part)
            f["tid"], f["win"] = tid, w
            rows.append(f)
        return rows
    except Exception as e:
        return [{"tid": tid, "win": -1, "error": f"{type(e).__name__}: {e}"[:200]}]


def _worker_init():
    """Each worker compiles into its own just-in-time cache. Workers that start together and share one cache can
    read a half-written entry and crash at address 0 (stage D had this first, this stage on 22 Dec)."""
    import multiprocessing
    ident = multiprocessing.current_process()._identity
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(os.environ.get("TMPDIR", "/tmp"), f"numba-mix-w{ident[0] if ident else 0}")
    os.makedirs(os.environ["NUMBA_CACHE_DIR"], exist_ok=True)


def run_chunk(chunk, workers):
    """One chunk through a fresh pool; if a worker dies, the chunk runs again with one worker. A chunk that fails three
    times ends the stage: no track is written off without a word."""
    for attempt, w in enumerate((workers, 1, 1)):
        try:
            with ProcessPoolExecutor(w, initializer=_worker_init) as pool:
                return [r for rs in pool.map(one, chunk, chunksize=4) for r in rs]
        except BrokenProcessPool:
            print(f"a worker died (attempt {attempt + 1}); running the chunk again with one worker", flush=True)
    sys.exit(f"three attempts failed on the chunk that starts with {Path(chunk[0]).stem}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--follow", action="store_true")
    ap.add_argument("--chunk", type=int, default=600)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    src = ROOT / "cache/mono"
    out = ROOT / "features/handcrafted_mix"
    out.mkdir(parents=True, exist_ok=True)
    done = set()
    for f in out.glob("part-*.parquet"):
        try:   # an empty shard (no rows, no columns) has no tid column; newer pyarrow refuses to select it
            done |= set(pd.read_parquet(f, columns=["tid"])["tid"])
        except Exception:
            pass
    t0 = time.time()
    n_new = 0
    n_err = 0
    if True:
        while True:
            upstream_done = (ROOT / "cache/stage_a.done").exists()
            todo = sorted(str(p) for p in src.glob("*/*.ogg") if not p.name.endswith(".tmp.ogg") and p.stem not in done)
            if args.limit:
                todo = todo[: args.limit]
            if not todo:
                if args.follow and not upstream_done:
                    time.sleep(120)
                    continue
                break
            for b in range(0, len(todo), args.chunk):
                chunk = todo[b:b + args.chunk]
                rows = run_chunk(chunk, args.workers)
                n_err += sum("error" in r for r in rows)
                if rows:   # never write an empty shard
                    df = pd.DataFrame(rows)
                    part = out / f"part-{int(time.time())}.parquet"
                    df.to_parquet(part.with_suffix(".tmp"), index=False)
                    part.with_suffix(".tmp").rename(part)
                done |= {Path(p).stem for p in chunk}
                n_new += len(chunk)
                print(f"{time.strftime('%H:%M:%S')} handcrafted mix: +{len(chunk)} total new {n_new:,} "
                      f"({n_new / (time.time() - t0) * 3600:,.0f}/h) left now {len(todo) - b - len(chunk):,}, errors {n_err}", flush=True)
            if args.limit:
                break
    print(f"HANDCRAFTED-DONE {n_new:,} new, {len(done):,} total, errors {n_err}", flush=True)


if __name__ == "__main__":
    main()
