#!/usr/bin/env python3
"""Stage C: source separation of the stereo excerpts into drums / bass / other (guitars) / vocals with Demucs.

Each stem is kept as a small mono ogg so that stem features can be re-computed without separating again
(separation is by far the most expensive step). Resumable; --follow polls until stage A is done.

Usage: stage_c_stems.py [--shard 0/2] [--threads 4] [--batch 2] [--follow]
"""
import argparse
import os
import subprocess
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))


def write_ogg(path: Path, y, sr):
    """Mono float -> ogg vorbis through ffmpeg (keeps the python side free of codec quirks)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.ogg")
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                        "-ar", "32000", "-c:a", "libvorbis", "-q:a", "4", str(tmp)],
                       input=y.astype(np.float32).tobytes(), capture_output=True)
    if p.returncode == 0 and tmp.exists():
        os.replace(tmp, path)   # rename() refuses an existing target on Windows
        return True
    tmp.unlink(missing_ok=True)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--follow", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", default="htdemucs")
    ap.add_argument("--slice", default="", help="lo:hi:n  only tracks whose hash modulo n falls in [lo, hi): shares the work between machines")
    ap.add_argument("--order-file", default="", help="a text file of tids, one per line, in the order to separate them (others after), for example the bands with the fewest stems first")
    args = ap.parse_args()
    order = {}
    if args.order_file and Path(args.order_file).exists():
        order = {t.strip(): i for i, t in enumerate(open(args.order_file, encoding="utf-8")) if t.strip()}
    si, sn = (int(x) for x in args.shard.split("/"))
    sl = tuple(int(x) for x in args.slice.split(":")) if args.slice else None

    def mine(tid):
        h = int(tid[:8], 16)
        if sl:
            if not (sl[0] <= h % sl[2] < sl[1]):
                return False
            h //= sl[2]
        return h % sn == si
    os.environ["OMP_NUM_THREADS"] = str(args.threads)
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    torch.set_num_threads(args.threads)
    torch.set_flush_denormal(True)      # near-silent passages otherwise produce denormal floats, which are very slow on CPU
    model = get_model(args.model)
    model.eval()
    sr = model.samplerate
    src = ROOT / "cache/stereo"
    dst = ROOT / "cache/stems"
    names = model.sources

    bad = set()     # tracks this process could not separate: never offered again, or the loop below would not end

    def pending():
        tids = sorted(p.stem for p in src.glob("*/*.ogg") if not p.name.endswith(".tmp.ogg"))
        todo = [t for t in tids if mine(t) and t not in bad and not (dst / t[:2] / f"{t}.vocals.ogg").exists()]
        return sorted(todo, key=lambda t: order.get(t, len(order))) if order else todo

    t0 = time.time()
    n_new = 0
    audio_s = 0.0
    while True:
        upstream_done = (ROOT / "cache/stage_a.done").exists()
        todo = pending()
        if args.limit:
            todo = todo[: args.limit]
        if not todo:
            if args.follow and not upstream_done:
                time.sleep(120)
                continue
            break
        # batches of equal-length clips run together
        clips = []
        for tid in todo:
            try:
                y, fs = sf.read(str(src / tid[:2] / f"{tid}.ogg"), dtype="float32", always_2d=True)
                if fs != sr or len(y) < sr * 5:
                    bad.add(tid)
                    print(f"skip {tid}: sample rate {fs}, {len(y) / max(fs, 1):.1f} s", flush=True)
                else:
                    if y.shape[1] == 1:
                        y = np.repeat(y, 2, axis=1)
                    clips.append((tid, y.T[:2]))
            except Exception as e:
                bad.add(tid)
                print(f"skip {tid}: {e}", flush=True)
            if clips and (len(clips) >= args.batch or tid == todo[-1]):
                L = max(c[1].shape[1] for c in clips)
                x = np.zeros((len(clips), 2, L), np.float32)
                for i, (_, c) in enumerate(clips):
                    x[i, :, :c.shape[1]] = c
                wav = torch.from_numpy(x)
                ref = wav.mean(1)
                mu, sd = ref.mean(-1)[:, None, None], ref.std(-1)[:, None, None] + 1e-8
                with torch.no_grad():
                    out = apply_model(model, (wav - mu) / sd, shifts=0, split=True, overlap=0.1, progress=False)
                out = (out * sd[:, None] + mu[:, None]).numpy()         # (B, stems, 2, L)
                for i, (t, c) in enumerate(clips):
                    n = c.shape[1]
                    ok = True
                    for s, name in enumerate(names):
                        if name == "vocals":
                            continue
                        ok &= write_ogg(dst / t[:2] / f"{t}.{name}.ogg", out[i, s, :, :n].mean(0), sr)
                    # vocals last: its presence marks the track as complete
                    if ok:
                        ok = write_ogg(dst / t[:2] / f"{t}.vocals.ogg", out[i, names.index("vocals"), :, :n].mean(0), sr)
                    if not ok:
                        bad.add(t)
                        print(f"skip {t}: a stem could not be written", flush=True)
                    audio_s += n / sr
                n_new += len(clips)
                clips = []
                if n_new % 20 < args.batch:
                    el = time.time() - t0
                    print(f"{time.strftime('%H:%M:%S')} stems shard {si}/{sn}: {n_new:,} done, {audio_s / el:.2f}x realtime, "
                          f"{n_new / el * 3600:,.0f} tracks/h, left now {len(todo) - todo.index(tid) - 1:,}", flush=True)
        if args.limit:
            break
    print(f"STEMS-DONE shard {si}/{sn}: {n_new:,} new", flush=True)


if __name__ == "__main__":
    main()
