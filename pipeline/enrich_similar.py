#!/usr/bin/env python3
"""Knowledge-base enrichment, part 1: "this band is similar to ..." from two open, keyless sources.

  ListenBrainz  similar artists computed from listening sessions (by MusicBrainz id, so no name confusion)
  Deezer        related artists and fan counts (by name; the match is verified against our release titles)

Deezer files the records of namesakes under one artist, so a shared title does not prove whose "related artists" these are:
the Swedish metal band RAM stands on the page of a trance DJ. Where MusicBrainz knows several artists of a name, the list
must agree with ListenBrainz' (see `namesake`).

Runs on the analysis machine. Polite pacing, cached and resumable.
Usage: enrich_similar.py <catalog dir> <labels dir>
Writes: labels/similar_listenbrainz.jsonl, labels/similar_deezer.jsonl, labels/similar_artists.csv
"""
import csv
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import requests

UA = "metal-influence-study/0.1 (non-commercial music research; low volume)"
S = requests.Session()
S.headers["User-Agent"] = UA
LB = ("https://labs.api.listenbrainz.org/similar-artists/json?artist_mbids={mbid}"
      "&algorithm=session_based_days_7500_session_300_contribution_5_threshold_10_limit_100_filter_True_skip_30")


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)).strip()


def get(url, pause, tries=5):
    for i in range(tries):
        try:
            r = S.get(url, timeout=40)
            if r.status_code == 200:
                time.sleep(pause)
                return r.json()
            if r.status_code in (429, 503):
                time.sleep(float(r.headers.get("Retry-After", 3)) + 1 + i)
                continue
            if r.status_code in (400, 404):
                return {}
            time.sleep(2)
        except Exception:
            time.sleep(3 + 2 * i)
    return None


NAMELESS = re.compile(r"(demos?|ep|live|promo|singles?|untitled|compilation|anthology|the collection|(the )?best of|greatest hits)( \d+| [ivx]+)*")


def namesake(e, o, lb_names, titles):
    """Is this Deezer list more likely that of another artist of the same name?"""
    if e.get("mb_candidates") == "1" and e.get("mb_identity_note") != "checked by hand":
        return False                                 # the only artist of this name that MusicBrainz knows
    names, me = {norm(r["name"]) for r in o["related"]}, norm(e["band"])
    shared = len(names & lb_names)
    # one title in common, and we hold a record without a name of its own: that may be all that agrees
    weak = o["matched_titles"] <= 1 and any(t in (me, re.sub("^the ", "", me)) or NAMELESS.fullmatch(t) for t in titles)
    return (weak and shared < 3) or (len(lb_names) >= 10 and len(names) >= 10 and not shared)


def load(p):
    d = {}
    if p.exists():
        for line in open(p, encoding="utf-8"):
            try:
                o = json.loads(line)
                d[o["key"]] = o
            except Exception:
                pass
    return d


def main():
    cat, lab = Path(sys.argv[1]), Path(sys.argv[2])
    ents = list(csv.DictReader(open(lab / "band_entities_mb.csv", encoding="utf-8")))
    owned = {}
    for a in csv.DictReader(open(cat / "albums.csv", encoding="utf-8")):
        t = norm(a.get("album", ""))
        if t and len(t) >= 3:
            owned.setdefault(a["band_id"], set()).add(t)
    by_mbid = {e["mbid"]: e for e in ents if e.get("mbid")}
    by_name = {}
    for e in ents:
        by_name.setdefault(norm(e["band"]), []).append(e)

    # ---- ListenBrainz -----------------------------------------------------------------------------------
    p_lb = lab / "similar_listenbrainz.jsonl"
    lb = load(p_lb)
    with open(p_lb, "a", encoding="utf-8") as fh:
        todo = [e for e in ents if e.get("mbid") and e["mbid"] not in lb]
        for i, e in enumerate(todo):
            js = get(LB.format(mbid=e["mbid"]), 0.7)
            if js is None:
                continue
            rows = [{"mbid": r.get("artist_mbid"), "name": r.get("name"), "score": r.get("score"), "type": r.get("type")}
                    for r in (js if isinstance(js, list) else [])]
            o = {"key": e["mbid"], "band_id": e["band_id"], "similar": rows}
            fh.write(json.dumps(o, ensure_ascii=False) + "\n")
            fh.flush()
            lb[e["mbid"]] = o
            if i % 100 == 0:
                print(f"listenbrainz {i}/{len(todo)}", flush=True)

    # ---- Deezer ------------------------------------------------------------------------------------------
    p_dz = lab / "similar_deezer.jsonl"
    dz = load(p_dz)
    with open(p_dz, "a", encoding="utf-8") as fh:
        todo = [e for e in ents if e["band_id"] not in dz]
        for i, e in enumerate(todo):
            js = get("https://api.deezer.com/search/artist?q=" + requests.utils.quote(e["band"]) + "&limit=8", 0.15)
            if js is None:
                continue
            cands = [c for c in js.get("data", []) if norm(c.get("name", "")) == norm(e["band"])]
            best, best_m = None, -1
            for c in cands[:3]:
                al = get(f"https://api.deezer.com/artist/{c['id']}/albums?limit=100", 0.15) or {}
                titles = {norm(re.sub(r"\s*[\(\[][^)\]]*[\)\]]", "", a.get("title", ""))) for a in al.get("data", [])}
                m = len(owned.get(e["band_id"], set()) & titles)
                if m > best_m:
                    best, best_m = c, m
            o = {"key": e["band_id"], "band": e["band"], "deezer_id": None, "matched_titles": 0, "nb_fan": None, "related": []}
            # a name alone is not enough: at least one shared release title, unless the name is unique on Deezer and we hold no titles
            if best and (best_m > 0 or (len(cands) == 1 and not owned.get(e["band_id"]))):
                rel = get(f"https://api.deezer.com/artist/{best['id']}/related?limit=50", 0.15) or {}
                o.update(deezer_id=best["id"], matched_titles=best_m, nb_fan=best.get("nb_fan"),
                         related=[{"id": r["id"], "name": r["name"], "nb_fan": r.get("nb_fan")} for r in rel.get("data", [])])
            fh.write(json.dumps(o, ensure_ascii=False) + "\n")
            fh.flush()
            dz[e["band_id"]] = o
            if i % 100 == 0:
                print(f"deezer {i}/{len(todo)}", flush=True)

    # ---- one tidy table ----------------------------------------------------------------------------------
    n_in = 0
    not_ours, sure = set(), {}                                   # bands that Deezer does not mean by their name; Deezer id -> band
    for e in ents:
        o = dz.get(e["band_id"])
        if o and o["deezer_id"]:
            lb_names = {norm(r.get("name")) for r in (lb.get(e.get("mbid", "")) or {}).get("similar", [])}
            if namesake(e, o, lb_names, owned.get(e["band_id"], set())):
                dz[e["band_id"]] = dict(o, deezer_id=None, related=[])
                not_ours.add(e["band_id"])
            elif len(lb_names & {norm(r["name"]) for r in o["related"]}) >= 3:
                sure[o["deezer_id"]] = e["band_id"]
    with open(lab / "similar_artists.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["band_id", "band", "source", "rank", "similar_name", "similar_band_id", "in_data_set", "score", "similar_ref"])
        for e in ents:
            o = lb.get(e.get("mbid", ""))
            for k, r in enumerate((o or {}).get("similar", []), 1):
                other = by_mbid.get(r.get("mbid") or "")
                n_in += bool(other)
                w.writerow([e["band_id"], e["band"], "listenbrainz", k, r.get("name"), other["band_id"] if other else "",
                            int(bool(other)), r.get("score"), r.get("mbid")])
            o = dz.get(e["band_id"])
            for k, r in enumerate((o or {}).get("related", []), 1):
                hits = [x for x in by_name.get(norm(r["name"]), []) if x["band_id"] not in not_ours]
                if len(hits) > 1:                                # a shared name is not resolved by name alone
                    hits = [x for x in hits if x["band_id"] == sure.get(r["id"])]
                other = hits[0] if len(hits) == 1 and hits[0] is not e else None
                n_in += bool(other)
                w.writerow([e["band_id"], e["band"], "deezer", k, r["name"], other["band_id"] if other else "",
                            int(bool(other)), r.get("nb_fan"), r["id"]])
    print(f"SIMILAR-DONE listenbrainz bands with results {sum(1 for o in lb.values() if o['similar'])} of {len(lb)}; "
          f"deezer matched {sum(1 for e in ents if (dz.get(e['band_id']) or {}).get('deezer_id'))} of {len(ents)}, "
          f"{len(not_ours)} more left out as namesakes; pairs inside the data set {n_in}")


if __name__ == "__main__":
    main()
