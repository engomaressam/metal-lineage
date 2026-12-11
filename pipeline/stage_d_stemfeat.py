#!/usr/bin/env python3
"""Stage D: instrument-level descriptors from the separated stems, one row per track.

drums  -> kick density, double-bass share, blast index, swing, tempo
bass   -> register, note rate, level
guitar -> riff root movement, register, picking rate, palm-mute ratio, lead-guitar share and style
vocals -> presence, pitchedness (clean vs harsh), register, vibrato

Usage: stage_d_stemfeat.py [--workers 6] [--follow]
"""
import argparse
import os
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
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
HOST = os.environ.get("PART_TAG") or __import__("socket").gethostname()
SRC = ROOT / "cache/stems"


def one(tid):
    import audiofeat as af
    try:
        st = {}
        for name in ("drums", "bass", "other", "vocals"):
            y, sr = sf.read(str(SRC / tid[:2] / f"{tid}.{name}.ogg"), dtype="float32", always_2d=True)
            st[name] = y.mean(axis=1)
        n = min(len(v) for v in st.values())
        mix = sum(v[:n] for v in st.values())
        mix_rms = af.db(np.mean(mix ** 2))
        f = {"tid": tid}
        f.update(af.drum_features(st["drums"][:n], mix_rms))
        f.update(af.bass_features(st["bass"][:n], mix_rms))
        f.update(af.guitar_features(st["other"][:n], mix_rms))
        f.update(af.vocal_features(st["vocals"][:n], mix_rms))
        # vocals in each window (the second window sits where solos usually are)
        half = n // 2
        if half > 32000 * 8:
            import librosa
            v = []
            for seg in (st["vocals"][:half], st["vocals"][half:n]):
                r = librosa.feature.rms(y=seg, frame_length=4096, hop_length=1024)[0]
                v.append(float((r > max(0.15 * np.percentile(r, 98), 2e-3)).mean()))
            f["vox_presence_w1"], f["vox_presence_w2"] = v
        return f
    except Exception as e:
        return {"tid": tid, "error": f"{type(e).__name__}: {e}"[:200]}


def _worker_init():
    """Each worker compiles into its own just-in-time cache. Workers that start together and share one cache can
    read a half-written entry and crash (seen as a segfault at address 0 on two machines)."""
    import multiprocessing
    ident = multiprocessing.current_process()._identity
    os.environ["NUMBA_CACHE_DIR"] = os.path.join(os.environ.get("TMPDIR", "/tmp"), f"numba-stemfeat-w{ident[0] if ident else 0}")
    os.makedirs(os.environ["NUMBA_CACHE_DIR"], exist_ok=True)


def run_chunk(chunk, workers):
    """One chunk of tracks through a fresh pool; if a worker dies, the chunk is run again with a single worker."""
    from concurrent.futures.process import BrokenProcessPool
    for attempt, w in enumerate((workers, 1, 1)):
        try:
            with ProcessPoolExecutor(w, initializer=_worker_init) as pool:
                return list(pool.map(one, chunk, chunksize=2))
        except BrokenProcessPool:
            print(f"a worker died (attempt {attempt + 1}); running the chunk again with one worker", flush=True)
    return [{"tid": t, "error": "worker died three times"} for t in chunk]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--follow", action="store_true")
    ap.add_argument("--chunk", type=int, default=200)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--slice", default="", help="lo:hi:n  only tracks whose hash modulo n falls in [lo, hi)")
    ap.add_argument("--shard", default="0/1")
    args = ap.parse_args()
    si, sn = (int(x) for x in args.shard.split("/"))
    sl = tuple(int(x) for x in args.slice.split(":")) if args.slice else None

    def mine(tid):
        h = int(tid[:8], 16)
        if sl:
            if not (sl[0] <= h % sl[2] < sl[1]):
                return False
            h //= sl[2]
        return h % sn == si
    out = ROOT / "features/handcrafted_stems"
    out.mkdir(parents=True, exist_ok=True)
    done = set()
    for f in out.glob("part-*.parquet"):
        try:   # an empty shard (no rows, no columns) has no tid column; newer pyarrow refuses to select it
            done |= set(pd.read_parquet(f, columns=["tid"])["tid"])
        except Exception:
            pass
    t0 = time.time()
    n_new = 0
    if True:
        while True:
            upstream_done = (ROOT / "cache/stage_c.done").exists()
            todo = sorted(t for t in {p.name.split(".")[0] for p in SRC.glob("*/*.vocals.ogg")} - done if mine(t))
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
                part = out / f"part-{HOST}-{int(time.time())}.parquet"      # host in the name: two machines write shards
                pd.DataFrame(rows).to_parquet(part.with_suffix(".tmp"), index=False)
                part.with_suffix(".tmp").rename(part)
                done |= set(chunk)
                n_new += len(chunk)
                print(f"{time.strftime('%H:%M:%S')} stem features: +{len(chunk)} total new {n_new:,} "
                      f"({n_new / (time.time() - t0) * 3600:,.0f}/h) left now {len(todo) - b - len(chunk):,}", flush=True)
            if args.limit:
                break
    print(f"STEMFEAT-DONE {n_new:,} new, {len(done):,} total", flush=True)


if __name__ == "__main__":
    main()
