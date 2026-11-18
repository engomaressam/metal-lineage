#!/usr/bin/env python3
"""Knowledge-base enrichment, part 4: Last.fm similar artists, tags and listener counts.

The API key is read from the environment (LASTFM_API_KEY) or from ~/metal-lineage/.secrets/lastfm.env; it is never
written to a log or an output file. Lookups go by MusicBrainz id first, by name second, and a name lookup whose
Last.fm identity differs from ours is flagged (Last.fm keeps namesakes on one page).

Usage: enrich_lastfm.py <labels dir>
Writes: labels/lastfm.jsonl (parsed fields only), labels/lastfm_artists.csv, lastfm_similar.csv, lastfm_tags.csv
"""
import csv
import json
import os
import sys
import time
from pathlib import Path

import requests

API = "https://ws.audioscrobbler.com/2.0/"
S = requests.Session()
S.headers["User-Agent"] = "metal.lineage/0.1 (non-commercial music research)"


def key():
    k = os.environ.get("LASTFM_API_KEY", "")
    if not k:
        p = Path.home() / "metal-lineage/.secrets/lastfm.env"
        if p.exists():
            k = p.read_text().split("=", 1)[1].strip()
    if not k:
        sys.exit("no Last.fm key: set LASTFM_API_KEY")
    return k


def call(k, **params):
    for i in range(5):
        try:
            r = S.get(API, params=dict(params, api_key=k, format="json"), timeout=40)
            if r.status_code == 200:
                time.sleep(0.25)
                return r.json()
            if r.status_code in (429, 500, 502, 503):
                time.sleep(3 + 3 * i)
                continue
            return {}
        except Exception:
            time.sleep(3 + 2 * i)
    return None


def main():
    lab = Path(sys.argv[1])
    k = key()
    ents = [e for e in csv.DictReader(open(lab / "band_entities_mb.csv", encoding="utf-8"))]
    by_mbid = {e["mbid"]: e for e in ents if e.get("mbid")}
    p = lab / "lastfm.jsonl"
    done = {}
    if p.exists():
        for line in open(p, encoding="utf-8"):
            try:
                o = json.loads(line)
                done[o["key"]] = o
            except Exception:
                pass
    with open(p, "a", encoding="utf-8") as fh:
        todo = [e for e in ents if e["band_id"] not in done]
        for i, e in enumerate(todo):
            who = {"mbid": e["mbid"]} if e.get("mbid") else {"artist": e["band"], "autocorrect": 0}
            info = call(k, method="artist.getinfo", **who)
            how = "mbid" if "mbid" in who else "name"
            if info is not None and "artist" not in info and "mbid" in who:
                who = {"artist": e.get("mb_name") or e["band"], "autocorrect": 0}
                info = call(k, method="artist.getinfo", **who)
                how = "name"
            if info is None:
                continue
            a = info.get("artist") or {}
            o = {"key": e["band_id"], "band": e["band"], "how": how, "found": bool(a), "name": a.get("name", ""),
                 "lastfm_mbid": a.get("mbid", ""), "listeners": int((a.get("stats") or {}).get("listeners", 0) or 0),
                 "playcount": int((a.get("stats") or {}).get("playcount", 0) or 0), "similar": [], "tags": []}
            if a:
                sim = call(k, method="artist.getsimilar", limit=100, **who) or {}
                o["similar"] = [{"name": s.get("name", ""), "mbid": s.get("mbid", ""), "match": round(float(s.get("match", 0) or 0), 4)}
                                for s in (sim.get("similarartists") or {}).get("artist", [])]
                tg = call(k, method="artist.gettoptags", **who) or {}
                o["tags"] = [{"name": t.get("name", ""), "count": int(t.get("count", 0) or 0)}
                             for t in (tg.get("toptags") or {}).get("tag", [])[:25]]
            fh.write(json.dumps(o, ensure_ascii=False) + "\n")
            fh.flush()
            done[e["band_id"]] = o
            if i % 100 == 0:
                print(f"lastfm {i}/{len(todo)}", flush=True)

    name_idx = {}
    for e in ents:
        name_idx.setdefault(e["band"].lower(), []).append(e)
    n_in = 0
    with open(lab / "lastfm_artists.csv", "w", newline="", encoding="utf-8") as fa, \
            open(lab / "lastfm_similar.csv", "w", newline="", encoding="utf-8") as fs, \
            open(lab / "lastfm_tags.csv", "w", newline="", encoding="utf-8") as ft:
        wa, ws, wt = csv.writer(fa), csv.writer(fs), csv.writer(ft)
        wa.writerow(["band_id", "band", "found", "lookup", "lastfm_name", "same_identity", "listeners", "playcount", "top_tags"])
        ws.writerow(["band_id", "band", "rank", "similar_name", "similar_mbid", "similar_band_id", "in_data_set", "match", "identity_ok"])
        wt.writerow(["band_id", "band", "tag", "count"])
        for e in ents:
            o = done.get(e["band_id"])
            if not o:
                continue
            # by id the identity is ours; by name it is only trusted when Last.fm's own id agrees or the name is unique for us
            same = o["how"] == "mbid" or (o["lastfm_mbid"] and o["lastfm_mbid"] == e.get("mbid")) or \
                (not o["lastfm_mbid"] and len(name_idx.get(e["band"].lower(), [])) == 1 and e.get("mb_candidates", "1") in ("", "1"))
            wa.writerow([e["band_id"], e["band"], int(o["found"]), o["how"], o["name"], int(bool(same)), o["listeners"], o["playcount"],
                         "; ".join(t["name"] for t in o["tags"][:8])])
            for r, s in enumerate(o["similar"], 1):
                other = by_mbid.get(s["mbid"]) if s["mbid"] else None
                if other is None:
                    hits = name_idx.get(s["name"].lower(), [])
                    other = hits[0] if len(hits) == 1 else None
                n_in += bool(other)
                ws.writerow([e["band_id"], e["band"], r, s["name"], s["mbid"], other["band_id"] if other else "", int(bool(other)),
                             s["match"], int(bool(same))])
            for t in o["tags"]:
                wt.writerow([e["band_id"], e["band"], t["name"], t["count"]])
    found = sum(1 for o in done.values() if o["found"])
    print(f"LASTFM-DONE bands {len(done)}; found {found}; with similar artists {sum(1 for o in done.values() if o['similar'])}; "
          f"similar pairs inside the data set {n_in}")


if __name__ == "__main__":
    main()
