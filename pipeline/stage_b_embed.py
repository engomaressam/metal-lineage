#!/usr/bin/env python3
"""Stage B1: pretrained embeddings of the cached excerpts (full mix, or separated stems with --stems).

Models (Essentia, trained on Discogs metadata): the style embedding (discogs-effnet), the artist-contrastive
embedding, and small classifier heads on top of the style embedding (400 Discogs styles, voice/instrumental,
aggressive, timbre, instruments, mood/theme). One mean vector per track.

Resumable: results are written in shards; tracks already in a shard are skipped. Run several processes with
--shard i/n to use more cores. With --follow the script keeps polling the cache until the upstream stage is done.

Usage: stage_b_embed.py [--stems] [--shard 0/4] [--follow]
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
HOST = os.environ.get("PART_TAG") or __import__("socket").gethostname()
M = ROOT / "models/essentia"
HEADS = [  # (file stem, input node, output node)
    ("genre_discogs400-discogs-effnet-1", "serving_default_model_Placeholder", "PartitionedCall:0"),
    ("voice_instrumental-discogs-effnet-1", "model/Placeholder", "model/Softmax"),
    ("mood_aggressive-discogs-effnet-1", "model/Placeholder", "model/Softmax"),
    ("timbre-discogs-effnet-1", "model/Placeholder", "model/Softmax"),
    ("mtg_jamendo_instrument-discogs-effnet-1", "model/Placeholder", "model/Sigmoid"),
    ("mtg_jamendo_moodtheme-discogs-effnet-1", "model/Placeholder", "model/Sigmoid"),
]
STEMS = ["drums", "bass", "other", "vocals"]
PATCH = 128 * 256      # one EffNet patch: 128 mel frames at hop 256 = 2.048 s; patches do not overlap here


def load16(path):
    y, sr = sf.read(str(path), dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    if sr == 32000:
        y = resample_poly(y, 1, 2).astype(np.float32)
    elif sr != 16000:
        import librosa
        y = librosa.resample(y, orig_sr=sr, target_sr=16000).astype(np.float32)
    return y


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stems", action="store_true", help="embed the separated stems instead of the full mix")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--follow", action="store_true")
    ap.add_argument("--per-shard", type=int, default=200)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    si, sn = (int(x) for x in args.shard.split("/"))
    kind = "stems" if args.stems else "mix"
    out = ROOT / "features" / f"effnet_{kind}"
    out.mkdir(parents=True, exist_ok=True)
    src = ROOT / "cache" / ("stems" if args.stems else "mono")
    done_marker = ROOT / "cache" / ("stage_c.done" if args.stems else "stage_a.done")

    from essentia.standard import TensorflowPredict2D, TensorflowPredictEffnetDiscogs
    import essentia
    essentia.log.infoActive = False
    essentia.log.warningActive = False
    style = TensorflowPredictEffnetDiscogs(graphFilename=str(M / "discogs-effnet-bs64-1.pb"), output="PartitionedCall:1",
                                           patchHopSize=128)
    artist = None if args.stems else TensorflowPredictEffnetDiscogs(
        graphFilename=str(M / "discogs_artist_embeddings-effnet-bs64-1.pb"), output="PartitionedCall:1", patchHopSize=128)
    heads, meta = [], {}
    for stem, inp, outp in HEADS[: (1 if args.stems else len(HEADS))]:
        info = json.load(open(M / f"{stem}.json"))
        sch = info.get("schema", {})
        try:   # the model card names its own nodes; the table above is the fallback
            inp = sch["inputs"][0]["name"]
            outp = next(o["name"] for o in sch["outputs"] if o.get("purpose") == "predictions")
        except Exception:
            pass
        heads.append((stem.split("-")[0], TensorflowPredict2D(graphFilename=str(M / f"{stem}.pb"), input=inp, output=outp)))
        meta[stem.split("-")[0]] = info["classes"]
    json.dump(meta, open(out / "head_classes.json", "w"))

    def done_tids():
        d = set()
        for f in out.glob("part-*.npz"):          # every shard layout: the number of shards may change between runs
            try:
                d |= set(np.load(f, allow_pickle=False)["tids"].tolist())
            except Exception:
                f.unlink(missing_ok=True)
        return d

    def pending(done):
        if args.stems:
            tids = sorted({p.name.split(".")[0] for p in src.glob("*/*.vocals.ogg")})
        else:
            tids = sorted(p.stem for p in src.glob("*/*.ogg") if not p.name.endswith(".tmp.ogg"))
        return [t for t in tids if t not in done and int(t[:8], 16) % sn == si]

    done = done_tids()
    failed = set()
    n_new = 0
    t0 = time.time()
    while True:
        finished_upstream = done_marker.exists()
        todo = pending(done)
        if args.limit:
            todo = todo[: args.limit]
        if not todo:
            if args.follow and not finished_upstream:
                time.sleep(120)
                continue
            break
        for b in range(0, len(todo), args.per_shard):
            chunk = todo[b:b + args.per_shard]
            rec = {"tids": [], "style": [], "artist": []}
            for name, _ in heads:
                rec[name] = []
            # the models take a fixed batch of 64 patches: tracks are packed so that each call is nearly full
            buf, buf_n = [], 0                      # (tid, slot, audio cut to whole patches, n patches)
            per_tid = {}

            def flush():
                nonlocal buf, buf_n
                if not buf:
                    return
                x = np.concatenate([seg for _, _, seg, _ in buf])
                es = style(x)
                ea = artist(x) if artist is not None else None
                ofs = 0
                for tid, slot, _, n in buf:
                    lo, hi = min(ofs, len(es) - 1), min(ofs + n, len(es))
                    d = per_tid.setdefault(tid, {})
                    d[slot] = (es[lo:hi], ea[lo:hi] if ea is not None else None)
                    ofs += n
                buf, buf_n = [], 0

            for tid in chunk:
                try:
                    paths = [src / tid[:2] / f"{tid}.{s}.ogg" for s in STEMS] if args.stems else [src / tid[:2] / f"{tid}.ogg"]
                    segs = []
                    for slot, pth in enumerate(paths):
                        y = load16(pth)
                        n = min(len(y) // PATCH, 30)
                        if n == 0:
                            y, n = np.pad(y, (0, PATCH - len(y))), 1
                        segs.append((tid, slot, y[: n * PATCH], n))
                except Exception as ex:
                    print(f"skip {tid}: {type(ex).__name__}: {ex}", flush=True)
                    continue
                for seg in segs:
                    if buf_n + seg[3] > 64:
                        flush()
                    buf.append(seg)
                    buf_n += seg[3]
            flush()
            for tid in chunk:
                d = per_tid.get(tid)
                if not d or len(d) != (4 if args.stems else 1):
                    continue
                if args.stems:
                    embs = [d[i][0].mean(0) for i in range(4)]
                    e_mean = np.stack(embs)                                  # (4, 1280)
                    hv = {name: np.stack([h(e[None, :])[0] for e in embs]) for name, h in heads}
                else:
                    e, ea = d[0]
                    e_mean = e.mean(0)
                    hv = {name: h(e).mean(0) for name, h in heads}
                    rec["artist"].append(ea.mean(0).astype(np.float16))
                rec["tids"].append(tid)
                rec["style"].append(e_mean.astype(np.float16))
                for name, _ in heads:
                    rec[name].append(hv[name].astype(np.float16))
            if rec["tids"]:
                arrays = {k: (np.array(v) if k == "tids" else np.stack(v)) for k, v in rec.items() if len(v)}
                part = out / f"part-{HOST}-{si:02d}of{sn:02d}-{int(time.time())}.npz"
                np.savez(part.with_suffix(".tmp.npz"), **arrays)
                part.with_suffix(".tmp.npz").rename(part)
                done |= set(rec["tids"])
                n_new += len(rec["tids"])
                rate = n_new / (time.time() - t0)
                print(f"{time.strftime('%H:%M:%S')} shard {si}/{sn} {kind}: +{len(rec['tids'])} total new {n_new:,} "
                      f"({rate * 3600:,.0f}/h) remaining now {len(todo) - b - len(chunk):,}", flush=True)
            # a track that could not be read is offered once per run: left pending, the outer loop would never end
            failed |= set(chunk) - set(rec["tids"])
            done |= set(chunk)
        if args.limit:
            break
    print(f"EMBED-DONE {kind} shard {si}/{sn}: {n_new:,} new, {len(done) - len(failed):,} total"
          + (f", {len(failed):,} could not be read" if failed else ""), flush=True)


if __name__ == "__main__":
    main()
