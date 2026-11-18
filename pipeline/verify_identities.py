#!/usr/bin/env python3
"""Check every MusicBrainz identity against the release titles of the data set, and fix namesakes.

A band name alone is not an identity: there are several bands called Pentagram, Wolf, Legend, Coven. For each
band, the discographies of the best name-matching MusicBrainz artists are compared with the titles we hold; the
artist whose discography contains the most of them is the band. A match with no shared title is flagged.

Usage: verify_identities.py <catalog dir> <labels dir>
Writes: labels/mb_verify.json  {band_id: {mbid, matched, owned, checked, changed, note}}
        (resolve_bands.py reads it and prefers the verified artist)
"""
import csv
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import resolve_bands as R
from rapidfuzz import fuzz


def titles_of(groups):
    return {R.norm(g.get("t", "")) for g in groups if g.get("t")}


def overlap(owned, mb_titles):
    n = 0
    for t in owned:
        if t in mb_titles:
            n += 1
        elif len(t) >= 6 and any(fuzz.token_sort_ratio(t, m) >= 90 for m in mb_titles if abs(len(m) - len(t)) <= 6):
            n += 1
    return n


def main():
    cat, lab = Path(sys.argv[1]), Path(sys.argv[2])
    bands = [b for b in csv.DictReader(open(cat / "bands.csv", encoding="utf-8")) if int(float(b.get("usable_tracks") or 0)) > 0]
    owned = {}
    for a in csv.DictReader(open(cat / "albums.csv", encoding="utf-8")):
        t = R.norm(a.get("album", ""))
        if t and len(t) >= 3:
            owned.setdefault(a["band_id"], set()).add(t)
    search = R.load_jsonl(lab / "mb_search.jsonl")
    p_rg = lab / "mb_rgroups_v2.jsonl"
    rg = R.load_jsonl(p_rg)
    out, n_req = {}, 0
    with open(p_rg, "a", encoding="utf-8") as fh:
        for i, b in enumerate(bands):
            bid = b["band_id"]
            mine = owned.get(bid, set())
            fy = int(float(b["first_year"])) if b.get("first_year") not in ("", None, "nan") else None
            cands = sorted(((R.score_candidate(c, R.norm(b["band"]), fy, b["category"] != R.CATCH_ALL), c)
                            for c in (search.get(bid) or {}).get("artists", [])), key=lambda t: -t[0])
            cands = [t for t in cands if t[0] >= 0][:4]
            if not cands:
                continue
            best = None
            for rank, (sc, c) in enumerate(cands):
                if c["id"] not in rg:
                    js = R.get(f"{R.MB}/release-group", {"artist": c["id"], "limit": 100, "fmt": "json"}, 1.05)
                    n_req += 1
                    if js is None:
                        continue
                    groups = [{"id": g.get("id", ""), "t": g.get("title", ""), "d": g.get("first-release-date", ""),
                               "p": g.get("primary-type") or "", "s": g.get("secondary-types") or []} for g in js.get("release-groups", [])]
                    o = {"key": c["id"], "n": js.get("release-group-count", len(groups)), "groups": groups}
                    fh.write(json.dumps(o, ensure_ascii=False) + "\n")
                    fh.flush()
                    rg[c["id"]] = o
                m = overlap(mine, titles_of(rg[c["id"]]["groups"])) if mine else 0
                key = (m, sc)
                if best is None or key > best[0]:
                    best = (key, c, rank)
                if rank == 0 and mine and m >= max(2, len(mine) // 2):
                    break                               # the first pick already holds most of our titles
            (m, sc), c, rank = best
            note = ""
            if not mine:
                note = "no titled release to check against"
            elif m == 0:
                note = "no shared title: identity unverified"
            out[bid] = {"mbid": c["id"], "name": c.get("name", ""), "matched": m, "owned": len(mine), "checked": len(cands),
                        "changed": rank != 0, "note": note}
            if i % 100 == 0:
                print(f"verify {i}/{len(bands)}  requests {n_req}", flush=True)
    json.dump(out, open(lab / "mb_verify.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    ch = [v for v in out.values() if v["changed"]]
    un = [v for v in out.values() if v["note"].startswith("no shared")]
    print(f"VERIFY-DONE bands {len(out)}; identity changed for {len(ch)}; unverified (no shared title) {len(un)}; "
          f"verified with at least one shared title {sum(1 for v in out.values() if v['matched'] > 0)}")
    name = {b["band_id"]: b["band"] for b in bands}
    print("changed:", ", ".join(sorted(name[k] for k, v in out.items() if v["changed"]))[:1500])


if __name__ == "__main__":
    main()
