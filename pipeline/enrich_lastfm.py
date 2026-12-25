#!/usr/bin/env python3
"""Knowledge-base enrichment, part 4: Last.fm similar artists, tags and listener counts.

The API key is read from the environment (LASTFM_API_KEY) or from ~/metal-lineage/.secrets/lastfm.env; it is never
written to a log or an output file. Without a key the tables are made from the answers already stored.

Last.fm has one page for all artists of a name, and a look-up by MusicBrainz id lands on it just the same: asked for the
Danish metal band Jackal it answers with a DJ's listeners. So every page is given to one of our bands at most (`owners`): the
one whose similar artists at ListenBrainz, which goes by id, agree with the page's; without that the one whose id it carries; and
a page without an id to the only band of that name. A band without a page of its own has `same_identity` 0, `identity_ok` 0.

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
            if r.status_code in (401, 403):       # the key is refused: no answer, which is not the same as "no such artist"
                return None
            return {}
        except Exception:
            time.sleep(3 + 2 * i)
    return None


def alone(e):
    """Is this band the only artist of its name that MusicBrainz knows? (Settled by hand means that there was a doubt.)"""
    return e.get("mb_candidates") == "1" and e.get("mb_identity_note") != "checked by hand"


AGREE = 13             # similar artists in common, of up to a hundred on either side; pages of a namesake reach 11


def owners(ents, done, lb):
    """Page name -> (the answer, our band it belongs to or None)."""
    pages, stored = {}, {}
    for key, o in done.items():
        if o["found"]:
            pages.setdefault(o["name"].lower(), o)
            stored.setdefault(o["name"].lower(), set()).add(key)
    out = {}
    for name, o in pages.items():
        who = [e for e in ents if e["band_id"] in stored[name] or e["band"].lower() == name or (e.get("mbid") and e["mbid"] == o["lastfm_mbid"])]
        names = {s["name"].lower() for s in o["similar"]}
        best = max(who, key=lambda e: len(names & lb.get(e.get("mbid"), set())), default=None)
        if best is None or len(names & lb.get(best.get("mbid"), set())) < AGREE:
            if o["lastfm_mbid"]:
                best = next((e for e in who if e.get("mbid") == o["lastfm_mbid"]), None)
            else:
                best = who[0] if len(who) == 1 and alone(who[0]) else None
        out[name] = (o, best)
    return out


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
    if not k:
        print(f"no Last.fm key: the {len(done):,} stored answers only", flush=True)
    with open(p, "a", encoding="utf-8") as fh:
        todo = [e for e in ents if e["band_id"] not in done] if k else []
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

    name_idx, lb = {}, {}
    for e in ents:
        name_idx.setdefault(e["band"].lower(), []).append(e)
    if (lab / "similar_listenbrainz.jsonl").exists():             # from enrich_similar.py, asked by MusicBrainz id
        for line in open(lab / "similar_listenbrainz.jsonl", encoding="utf-8"):
            o = json.loads(line)
            lb[o["key"]] = {(r.get("name") or "").lower() for r in o["similar"]}

    page = owners(ents, done, lb)
    own = {e["band_id"]: o for o, e in page.values() if e}

    def meant(s):
        """The band of ours that a similar artist is, or None."""
        name = s["name"].lower()
        if name in page:
            return page[name][1]
        hits, by_id = name_idx.get(name, []), by_mbid.get(s["mbid"]) if s["mbid"] else None
        if len(hits) == 1 and (by_id or alone(hits[0]) or hits[0]["band_id"] in own):
            return hits[0]                          # the id can be a namesake's, even another band of ours; Riot's own page is "Riot V"
        return by_id

    n_in = n_own = 0
    with open(lab / "lastfm_artists.csv", "w", newline="", encoding="utf-8") as fa, \
            open(lab / "lastfm_similar.csv", "w", newline="", encoding="utf-8") as fs, \
            open(lab / "lastfm_tags.csv", "w", newline="", encoding="utf-8") as ft:
        wa, ws, wt = csv.writer(fa), csv.writer(fs), csv.writer(ft)
        wa.writerow(["band_id", "band", "found", "lookup", "lastfm_name", "same_identity", "listeners", "playcount", "top_tags"])
        ws.writerow(["band_id", "band", "rank", "similar_name", "similar_mbid", "similar_band_id", "in_data_set", "match", "identity_ok"])
        wt.writerow(["band_id", "band", "tag", "count"])
        for e in ents:
            o = own.get(e["band_id"]) or done.get(e["band_id"])
            if not o:
                continue
            same = e["band_id"] in own
            n_own += bool(same)
            wa.writerow([e["band_id"], e["band"], int(o["found"]), o["how"], o["name"], int(bool(same)), o["listeners"], o["playcount"],
                         "; ".join(t["name"] for t in o["tags"][:8])])
            for r, s in enumerate(o["similar"], 1):
                other = meant(s)
                n_in += bool(other and same)
                ws.writerow([e["band_id"], e["band"], r, s["name"], s["mbid"], other["band_id"] if other else "", int(bool(other)),
                             s["match"], int(bool(same))])
            for t in o["tags"]:
                wt.writerow([e["band_id"], e["band"], t["name"], t["count"]])
    known = [done[e["band_id"]] for e in ents if e["band_id"] in done]
    print(f"LASTFM-DONE bands {len(ents):,}; asked {len(known):,}; found {sum(o['found'] for o in known):,}; the page is surely theirs {n_own:,}; "
          f"similar pairs of these inside the data set {n_in:,}")


if __name__ == "__main__":
    main()
