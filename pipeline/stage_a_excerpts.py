#!/usr/bin/env python3
"""Stage A: build the excerpt cache.

For every tier-1 track: fetch the file from the read-only remote (one band at a time), cut two 30 s analysis
windows (centred near 30 % and 65 % of the track: first riff / verse, and the region where solos usually sit),
store them as one small mono ogg, and delete the source. Tracks in the stems tier also get the middle 20 s of
each window in stereo 44.1 kHz for source separation.

Nothing is ever written to the remote. Resumable: a journal line is appended per track and done tracks are skipped.

Usage: stage_a_excerpts.py --catalog out/catalog/tracks.parquet [--remote library:] [--workers 4]
"""
import argparse
import os
import json
import posixpath
import queue
import shutil
import subprocess
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(os.environ.get("LINEAGE_ROOT", str(Path.home() / "metal-lineage")))
GLOB_CHARS = set("\\*?[]{}")
WIN = os.name == "nt"
# low priority on both systems: the machine is shared
NICE = [] if WIN else ["nice", "-n", "10"]
RUN = dict(capture_output=True, text=True, encoding="utf-8", errors="replace",
           **({"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS} if WIN else {}))


def longpath(p) -> str:
    """Windows opens paths over 260 characters only with this prefix."""
    return "\\\\?\\" + str(Path(p).resolve()) if WIN else str(p)


def name_key(rel: str) -> str:
    """One spelling for a file's path on the remote and on this disk. On Windows rclone stores the characters a file name
    may not have (colon, question mark, a final dot ...) as full-width look-alikes, so both sides are folded."""
    s = unicodedata.normalize("NFKC", rel.replace("\\", "/")).replace("\u201b", "").replace("\u2420", " ")
    return "/".join(c.rstrip(" .") for c in s.split("/"))


def short_names(dest: Path, rels):
    """Move the fetched files to short plain names -> {path on the remote: local file}. ffmpeg then never sees an odd or long name."""
    base, found = longpath(dest), {}
    for d, _, files in os.walk(base):
        for f in files:
            full = os.path.join(d, f)
            found[name_key(os.path.relpath(full, base))] = full
    flat, out = Path(str(dest) + "_f"), {}
    flat.mkdir(parents=True, exist_ok=True)
    for i, rel in enumerate(rels):
        local = flat / f"{i:04d}{Path(rel).suffix.lower()}"
        src = found.pop(name_key(rel), None)
        if src:
            os.replace(src, longpath(local))
        out[rel] = local
    return flat, out


def esc(p: str) -> str:
    return "".join("\\" + c if c in GLOB_CHARS else c for c in p)


def ffprobe_duration(path: Path) -> float:
    """Duration in seconds. Some lossless files carry no length in their header: then the stream is walked
    (packets copied to nowhere, no decoding) and the last timestamp is the duration."""
    for entries in ("format=duration", "stream=duration"):
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", entries, "-of", "csv=p=0", str(path)],
                           timeout=300, **RUN)
        for tok in r.stdout.replace(",", " ").split():
            try:
                d = float(tok)
                if d > 0:
                    return d
            except ValueError:
                pass
    r = subprocess.run(["ffmpeg", "-nostdin", "-i", str(path), "-map", "0:a:0", "-c", "copy", "-f", "null", "-"],
                       timeout=1800, **RUN)
    import re
    times = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
    if times:
        h, m, sec = times[-1]
        return int(h) * 3600 + int(m) * 60 + float(sec)
    return 0.0


def windows(d0: float, d1: float):
    """Two 30 s windows inside the span [d0, d1] (seconds), or one, or none for very short spans."""
    D = d1 - d0
    if D < 40:
        return []
    if D < 75:
        L = min(30.0, D - 6)
        return [(d0 + (D - L) / 2, L)]
    s1 = max(5.0, 0.30 * D - 15)
    s2 = max(s1 + 30, 0.65 * D - 15)
    if s2 + 30 > D - 2:
        s2 = D - 32
    return [(d0 + s1, 30.0), (d0 + s2, 30.0)]


def cut(src: Path, wins, out: Path, mono: bool):
    """Concatenate the windows of `src` into one ogg. Mono 32 kHz for features, stereo 44.1 kHz for separation.
    Fast seeking first; if the decoder trips over the seek point, a second try seeks exactly (decodes from the start)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.ogg")
    err = "ffmpeg failed"
    for exact in (False, True):
        cmd = NICE + ["ffmpeg", "-nostdin", "-v", "error", "-y"]
        for s, L in wins:
            if exact:
                cmd += ["-i", str(src)]
            else:
                cmd += ["-ss", f"{s:.2f}", "-t", f"{L:.2f}", "-i", str(src)]
        if exact:
            chain = "".join(f"[{i}:a:0]atrim=start={s:.2f}:duration={L:.2f},asetpts=PTS-STARTPTS[w{i}];" for i, (s, L) in enumerate(wins))
            chain += "".join(f"[w{i}]" for i in range(len(wins))) + f"concat=n={len(wins)}:v=0:a=1[o]"
            cmd += ["-max_error_rate", "1", "-filter_complex", chain, "-map", "[o]"]
        elif len(wins) > 1:
            cmd += ["-filter_complex", "".join(f"[{i}:a:0]" for i in range(len(wins))) + f"concat=n={len(wins)}:v=0:a=1[o]", "-map", "[o]"]
        else:
            cmd += ["-map", "0:a:0"]
        cmd += (["-ac", "1", "-ar", "32000", "-c:a", "libvorbis", "-q:a", "5"] if mono
                else ["-ac", "2", "-ar", "44100", "-c:a", "libvorbis", "-q:a", "7"])
        cmd.append(str(tmp))
        r = subprocess.run(cmd, timeout=1800, **RUN)
        want = sum(L for _, L in wins)
        if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 2000 * max(1.0, want / 10):
            tmp.replace(out)
            return ""
        tmp.unlink(missing_ok=True)
        lines = (r.stderr or "").strip().splitlines()
        err = lines[-1][:200] if lines else "ffmpeg failed"
    return err


def process(row, local: Path, cache: Path):
    """-> list of journal records (one per track; several for a single-file album image)."""
    recs = []
    base = dict(md5=row["md5"], path=row["path"])
    if not local.exists():
        return [dict(base, tid=row["md5"], ok=False, err="missing after copy")]
    dur = ffprobe_duration(local)
    if dur <= 0 and local.suffix.lower() == ".wv":
        # WavPack files that start with padding or an old self-extractor stub: ffmpeg cannot open them, wvunpack can
        wav = local.with_suffix(".unpacked.wav")
        r = subprocess.run(NICE + ["wvunpack", "-q", "-y", str(local), "-o", str(wav)], timeout=3600, **RUN)
        if r.returncode == 0 and wav.exists():
            local = wav
            dur = ffprobe_duration(local)
    if dur <= 0:
        return [dict(base, tid=row["md5"], ok=False, err="no duration")]
    if row["is_image"]:
        K = max(3, min(10, round(dur / 300)))
        spans = [(k * dur / K, (k + 1) * dur / K, f"{row['md5']}_{k:02d}", k in {round(p * (K - 1)) for p in (1 / 6, 1 / 2, 5 / 6)})
                 for k in range(K)]
    else:
        spans = [(0.0, dur, row["md5"], bool(row["stems"]))]
    for d0, d1, tid, stems in spans:
        w = windows(d0, d1)
        rec = dict(base, tid=tid, dur=round(d1 - d0, 1), wins=[[round(s, 2), L] for s, L in w], stems=False)
        if not w:
            recs.append(dict(rec, ok=False, err="too short"))
            continue
        err = cut(local, w, cache / "mono" / tid[:2] / f"{tid}.ogg", True)
        if not err and stems:
            err = cut(local, [(s + (L - 20) / 2, 20.0) if L >= 20 else (s, L) for s, L in w], cache / "stereo" / tid[:2] / f"{tid}.ogg", False)
            rec["stems"] = not err
        recs.append(dict(rec, ok=not err, err=err))
    return recs


def real_base(band_path: str, paths) -> str:
    """The folder to copy from. Usually the band's own; where the catalog's band path leaves out a level that the files
    have (a format folder above the bands), it is the deepest folder the files share."""
    if all(p.startswith(band_path + "/") for p in paths):
        return band_path
    return posixpath.commonpath([posixpath.dirname(p) for p in paths])


def fetch(remote: str, band_path: str, rels, dest: Path, transfers: int, log):
    dest.mkdir(parents=True, exist_ok=True)
    flt = dest.parent / (dest.name + ".filter")
    flt.write_text("".join(f"+ /{esc(r)}\n" for r in rels) + "- **\n", encoding="utf-8")
    cmd = NICE + ["rclone", "copy", f"{remote}{band_path}", str(dest), "--filter-from", str(flt),
           "--transfers", str(transfers), "--checkers", "8", "--retries", "3", "--low-level-retries", "10",
           "--stats", "0", "--log-level", "ERROR"]
    r = subprocess.run(cmd, **RUN)
    flt.unlink(missing_ok=True)
    if r.returncode != 0:
        log(f"rclone exit {r.returncode} for {band_path}: {(r.stderr or '').strip()[-300:]}")
    return r.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", default=str(ROOT / "out/catalog/tracks.parquet"))
    ap.add_argument("--remote", default="library:")
    ap.add_argument("--cache", default=str(ROOT / "cache"))
    ap.add_argument("--work", default=str(ROOT / "work/dl"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--transfers", type=int, default=8)
    ap.add_argument("--batch", type=int, default=120, help="tracks per download batch")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many tracks (testing)")
    ap.add_argument("--only", default="", help="only band paths starting with this prefix")
    ap.add_argument("--retry", action="store_true", help="try again the tracks that failed for a fixable reason")
    args = ap.parse_args()

    cache, work = Path(args.cache), Path(args.work)
    cache.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(longpath(work), ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    journal = cache / "index.jsonl"
    logf = open(ROOT / "out/stage_a.log", "a", encoding="utf-8")

    def log(msg):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    done = set()
    if journal.exists():
        for line in open(journal, encoding="utf-8"):
            try:
                o = json.loads(line)
            except Exception:
                continue
            if args.retry and not o.get("ok") and o.get("err") != "too short":
                continue
            done.add(o["md5"])
    df = pd.read_parquet(args.catalog)
    df = df[df["tier1"] & (df["md5"] != "")].drop_duplicates("md5")
    if args.only:
        df = df[df["band_path"].str.startswith(args.only)]
    todo = df[~df["md5"].isin(done)]
    if args.limit:
        todo = todo.head(args.limit)
    log(f"tier-1 tracks {len(df):,}; already cached {len(df) - len(df[~df['md5'].isin(done)]):,}; to do now {len(todo):,} "
        f"({todo['size'].sum() / 1e9:,.1f} GB to read)")

    batches = []
    for bp, g in todo.groupby("band_path", sort=False):
        rows = g.to_dict("records")
        for i in range(0, len(rows), args.batch):
            batches.append((bp, rows[i:i + args.batch]))

    q = queue.Queue(maxsize=2)

    def downloader():
        for n, (bp, rows) in enumerate(batches):
            dest = work / f"b{n:05d}"
            base = real_base(bp, [r["path"] for r in rows])
            rels = [r["path"][len(base) + 1:] for r in rows]
            fetch(args.remote, base, rels, dest, args.transfers, log)
            flat, local = short_names(dest, rels)
            shutil.rmtree(longpath(dest), ignore_errors=True)
            q.put((bp, rows, flat, [local[rel] for rel in rels]))
        q.put(None)

    threading.Thread(target=downloader, daemon=True).start()
    t0 = time.time()
    n_ok = n_bad = n_bytes = 0
    with ThreadPoolExecutor(args.workers) as pool, open(journal, "a", encoding="utf-8") as jf:
        while True:
            item = q.get()
            if item is None:
                break
            bp, rows, dest, local = item
            futs = [pool.submit(process, r, f, cache) for r, f in zip(rows, local)]
            for r, f in zip(rows, futs):
                try:
                    recs = f.result()
                except Exception as e:  # keep going: one bad file must not stop the run
                    recs = [dict(md5=r["md5"], tid=r["md5"], path=r["path"], ok=False, err=f"{type(e).__name__}: {e}"[:200])]
                for rec in recs:
                    jf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    if rec["ok"]:
                        n_ok += 1
                    else:
                        n_bad += 1
                n_bytes += r["size"]
            jf.flush()
            shutil.rmtree(dest, ignore_errors=True)
            el = time.time() - t0
            total = todo["size"].sum()
            eta = (total - n_bytes) / max(n_bytes / el, 1) / 3600
            log(f"{bp}  +{len(rows)}  ok {n_ok:,} bad {n_bad:,}  {n_bytes / 1e9:,.1f}/{total / 1e9:,.1f} GB  "
                f"{n_bytes / 1e6 / el:,.1f} MB/s  eta {eta:,.1f} h")
    log(f"STAGE-A-DONE ok {n_ok:,} bad {n_bad:,} in {(time.time() - t0) / 3600:.2f} h")


if __name__ == "__main__":
    main()
