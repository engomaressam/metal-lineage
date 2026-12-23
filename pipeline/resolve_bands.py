#!/usr/bin/env python3
"""Match every band in the catalog to its public identity: MusicBrainz -> Wikidata -> English Wikipedia.

Only band names and years leave the machine (as search queries to public APIs). Results are cached on disk, so
the script is resumable and polite: MusicBrainz at one request a second, Wikimedia in batches.

Usage: resolve_bands.py <bands.csv> <out_dir>
Writes: mb_search.jsonl, mb_artist.jsonl, wikidata.jsonl, wikipedia/<title>.json, band_entities.csv
"""
import csv
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import requests

UA = {"User-Agent": "MetalInfluenceStudy/0.1 (research script; python-requests)"}
MB = "https://musicbrainz.org/ws/2"
WD = "https://www.wikidata.org/w/api.php"
WP = "https://en.wikipedia.org/w/api.php"
S = requests.Session()
S.headers.update(UA)

try:      # the collection's own layout (private) says which top-level category is not metal
    _CFG = json.load(open(Path(__file__).with_name("catalog_config.json"), encoding="utf-8"))
except Exception:
    _CFG = {}
CATCH_ALL = _CFG.get("catch_all_category", "")

METALISH = re.compile(r"metal|rock|doom|thrash|punk|prog|psychedel|blues|hardcore|grind|sludge|stoner|goth|folk|pop|"
                      r"new wave|soul|funk|country|jazz|electronic|disco|singer", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def get(url, params, pause, tries=10):
    """GET with the server's own pacing: MusicBrainz answers 503 with Retry-After when its limiter is busy."""
    for i in range(tries):
        try:
            r = S.get(url, params=params, timeout=40)
            if r.status_code == 200:
                time.sleep(pause)
                return r.json()
            if r.status_code in (429, 503):
                try:
                    wait = float(r.headers.get("Retry-After", 1))
                except ValueError:
                    wait = 1.0
                time.sleep(min(30.0, wait + 0.6 + 0.5 * i))
                continue
            if r.status_code == 404:
                return {}
            time.sleep(2)
        except Exception:
            time.sleep(3 + 3 * i)
    return None


def load_jsonl(p):
    d = {}
    if p.exists():
        for line in open(p, encoding="utf-8"):
            try:
                o = json.loads(line)
                d[o["key"]] = o
            except Exception:
                pass
    return d


def year_of(s):
    m = re.match(r"(\d{4})", s or "")
    return int(m.group(1)) if m else None


def score_candidate(c, name_n, first_year, metal_ctx):
    """Higher is better. Name must match (or an alias); then type, era and genre tags decide between namesakes."""
    names = {norm(c.get("name", ""))} | {norm(a.get("name", "")) for a in c.get("aliases", []) or []}
    names |= {norm(c.get("sort-name", ""))}
    strip = lambda s: re.sub(r"^the ", "", s)
    if name_n not in names and strip(name_n) not in {strip(n) for n in names}:
        return -1
    sc = 50 + (c.get("score", 0) or 0) / 10
    if c.get("type") == "Group":
        sc += 8
    elif c.get("type") == "Person":
        sc += 2
    begin = year_of((c.get("life-span") or {}).get("begin"))
    if begin and first_year:
        if begin <= first_year + 1 and first_year - begin <= 30:
            sc += 15 - min(10, (first_year - begin) / 3)
        elif begin > first_year + 1:
            sc -= 25                      # formed after our earliest release: a different band
        else:
            sc -= 5
    tags = " ".join(t.get("name", "") for t in c.get("tags", []) or [])
    dis = c.get("disambiguation", "") or ""
    if re.search(r"metal|doom|thrash|nwobhm|heavy", tags + " " + dis, re.I):
        sc += 12 if metal_ctx else 4
    elif METALISH.search(tags + " " + dis):
        sc += 5
    elif tags:
        sc -= 4
    return sc


def main():
    bands_csv, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    (out / "wikipedia").mkdir(exist_ok=True)
    bands = list(csv.DictReader(open(bands_csv, encoding="utf-8")))
    bands = [b for b in bands if int(float(b.get("usable_tracks") or 0)) > 0]
    print(f"bands to resolve: {len(bands)}", flush=True)

    # ---- 1. MusicBrainz search -------------------------------------------------------------------------
    p_search = out / "mb_search.jsonl"
    cache = load_jsonl(p_search)
    with open(p_search, "a", encoding="utf-8") as fh:
        for i, b in enumerate(bands):
            key = b["band_id"]
            if key in cache:
                continue
            q = 'artist:"%s"' % b["band"].replace('"', "")
            js = get(f"{MB}/artist", {"query": q, "fmt": "json", "limit": 10}, 1.05)
            o = {"key": key, "band": b["band"], "artists": (js or {}).get("artists", []), "failed": js is None}
            if js is not None:
                fh.write(json.dumps(o, ensure_ascii=False) + "\n")
                fh.flush()
            cache[key] = o
            if i % 100 == 0:
                print(f"mb search {i}/{len(bands)}", flush=True)

    # identities checked against the titles we hold (verify_identities.py), when that check has run
    p_ver = out / "mb_verify.json"
    verified = json.load(open(p_ver, encoding="utf-8")) if p_ver.exists() else {}
    picks = {}
    for b in bands:
        o = cache.get(b["band_id"]) or {}
        fy = int(float(b["first_year"])) if b.get("first_year") not in ("", None, "nan") else None
        metal_ctx = b["category"] != CATCH_ALL
        scored = sorted(((score_candidate(c, norm(b["band"]), fy, metal_ctx), c) for c in o.get("artists", [])),
                        key=lambda t: -t[0])
        scored = [t for t in scored if t[0] >= 0]
        if scored:
            best = scored[0]
            ver = verified.get(b["band_id"])
            if ver:
                best = next((t for t in scored if t[1]["id"] == ver["mbid"]), best)
            margin = best[0] - scored[1][0] if len(scored) > 1 else 99
            picks[b["band_id"]] = dict(mbid=best[1]["id"], mb_name=best[1].get("name", ""), mb_score=round(best[0], 1),
                                       mb_margin=round(margin, 1), mb_candidates=len(scored),
                                       mb_titles_matched=(ver or {}).get("matched", ""), mb_titles_owned=(ver or {}).get("owned", ""),
                                       mb_identity_note=(ver or {}).get("note", "not checked"),
                                       mb_type=best[1].get("type", ""), mb_country=best[1].get("country", ""),
                                       mb_begin=(best[1].get("life-span") or {}).get("begin", ""),
                                       mb_disamb=best[1].get("disambiguation", ""))

    # identities checked by hand (identity_fixes.csv in the labels folder): a band whose public name is written in another
    # script, or whose folder name carries a country, is not found by a search for its name
    p_fix = out / "identity_fixes.csv"
    ids = {b["band_id"]: b["band"] for b in bands}
    for r in csv.DictReader(open(p_fix, encoding="utf-8")) if p_fix.exists() else []:
        if ids.get(r["band_id"]) == r["band"]:
            picks[r["band_id"]] = dict(mbid=r["mbid"], mb_name=r["mb_name"], mb_score=100.0, mb_margin=99, mb_candidates=1,
                                       mb_titles_matched=int(r["matched"]), mb_titles_owned=int(r["owned"]), mb_identity_note="checked by hand",
                                       mb_type="Group", mb_country=r["country"], mb_begin=r["begin"], mb_disamb=r["note"])
        else:
            print(f"identity fix for {r['band']!r} skipped: no such band id now", flush=True)

    # ---- 2. MusicBrainz artist lookup: links to Wikidata and others, tags, genres -------------------------
    p_art = out / "mb_artist.jsonl"
    acache = load_jsonl(p_art)
    with open(p_art, "a", encoding="utf-8") as fh:
        todo = [v["mbid"] for v in picks.values() if v["mbid"] not in acache]
        for i, mbid in enumerate(todo):
            js = get(f"{MB}/artist/{mbid}", {"inc": "url-rels+tags+genres+aliases", "fmt": "json"}, 1.05)
            if js is not None:
                o = {"key": mbid, "artist": js}
                fh.write(json.dumps(o, ensure_ascii=False) + "\n")
                fh.flush()
                acache[mbid] = o
            if i % 100 == 0:
                print(f"mb artist {i}/{len(todo)}", flush=True)

    for bid, v in picks.items():
        a = (acache.get(v["mbid"]) or {}).get("artist") or {}
        urls = {}
        for r in a.get("relations", []) or []:
            u = (r.get("url") or {}).get("resource", "")
            t = r.get("type", "")
            if "wikidata.org" in u:
                urls["wikidata"] = u.rsplit("/", 1)[-1]
            elif "metal-archives.com" in u:
                urls["metal_archives"] = u
            elif "allmusic.com" in u:
                urls["allmusic"] = u
            elif "discogs.com" in u and "discogs" not in urls:
                urls["discogs"] = u
            elif "last.fm" in u:
                urls["lastfm"] = u
            elif t == "wikipedia":
                urls["wikipedia_url"] = u
        v.update(urls)
        v["mb_tags"] = "; ".join(f"{t['name']}:{t.get('count', 0)}" for t in sorted(a.get("tags", []) or [], key=lambda t: -t.get("count", 0))[:12])
        v["mb_genres"] = "; ".join(g["name"] for g in sorted(a.get("genres", []) or [], key=lambda t: -t.get("count", 0))[:8])
        v["mb_area"] = (a.get("area") or {}).get("name", "")

    # ---- 2b. MusicBrainz release groups: the band's real first release year and its discography ---------
    p_rg = out / "mb_rgroups_v2.jsonl"          # v2 keeps the release-group ids (cover art, cross-references)
    rcache = load_jsonl(p_rg)
    with open(p_rg, "a", encoding="utf-8") as fh:
        todo = [v["mbid"] for v in picks.values() if v["mbid"] not in rcache]
        for i, mbid in enumerate(todo):
            js = get(f"{MB}/release-group", {"artist": mbid, "limit": 100, "fmt": "json"}, 1.05)
            if js is not None:
                groups = [{"id": g.get("id", ""), "t": g.get("title", ""), "d": g.get("first-release-date", ""), "p": g.get("primary-type") or "",
                           "s": g.get("secondary-types") or []} for g in js.get("release-groups", [])]
                o = {"key": mbid, "n": js.get("release-group-count", len(groups)), "groups": groups}
                fh.write(json.dumps(o, ensure_ascii=False) + "\n")
                fh.flush()
                rcache[mbid] = o
            if i % 100 == 0:
                print(f"mb release groups {i}/{len(todo)}", flush=True)
    for bid, v in picks.items():
        gs = (rcache.get(v["mbid"]) or {}).get("groups", [])
        own = [g for g in gs if g["p"] in ("Album", "EP", "Single") and not set(g["s"]) & {"Compilation", "Live", "Remix", "DJ-mix"}]
        ys = sorted(y for y in (year_of(g["d"]) for g in own) if y)
        v["mb_first_release"] = ys[0] if ys else ""
        v["mb_last_release"] = ys[-1] if ys else ""
        v["mb_albums"] = sum(1 for g in own if g["p"] == "Album")

    if "--mb-only" in sys.argv:
        # Wikimedia refuses anonymous API calls from cloud addresses: steps 3 and 4 run on the laptop instead
        # (fetch_wiki_local.py), from this table of MusicBrainz results.
        cols = ["band_id", "band", "category", "genre", "subgenre", "first_year", "mbid", "mb_name", "mb_score", "mb_margin",
                "mb_candidates", "mb_titles_matched", "mb_titles_owned", "mb_identity_note", "mb_type", "mb_country", "mb_area", "mb_begin", "mb_first_release", "mb_last_release", "mb_albums",
                "mb_disamb", "mb_tags", "mb_genres", "wikidata", "wikipedia_url", "metal_archives", "allmusic", "discogs", "lastfm"]
        with open(out / "band_entities_mb.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for b in bands:
                row = dict(b)
                row.update(picks.get(b["band_id"], {}))
                w.writerow(row)
        print(f"MB-DONE bands {len(bands)}  musicbrainz {len(picks)}  wikidata {sum(1 for v in picks.values() if v.get('wikidata'))}  "
              f"metal-archives {sum(1 for v in picks.values() if v.get('metal_archives'))}", flush=True)
        return

    # ---- 3. Wikidata entities ---------------------------------------------------------------------------
    p_wd = out / "wikidata.jsonl"
    wcache = load_jsonl(p_wd)
    qids = sorted({v["wikidata"] for v in picks.values() if v.get("wikidata") and v["wikidata"] not in wcache})
    with open(p_wd, "a", encoding="utf-8") as fh:
        for i in range(0, len(qids), 50):
            js = get(WD, {"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "format": "json",
                          "props": "labels|aliases|claims|sitelinks", "languages": "en", "sitefilter": "enwiki"}, 0.5)
            for q, e in ((js or {}).get("entities") or {}).items():
                claims = e.get("claims", {})

                def vals(pid):
                    outv = []
                    for c in claims.get(pid, []):
                        dv = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                        if isinstance(dv, dict) and "id" in dv:
                            outv.append(dv["id"])
                        elif isinstance(dv, dict) and "time" in dv:
                            outv.append(dv["time"][1:5])
                    return outv
                o = {"key": q, "label": ((e.get("labels") or {}).get("en") or {}).get("value", ""),
                     "enwiki": ((e.get("sitelinks") or {}).get("enwiki") or {}).get("title", ""),
                     "influenced_by": vals("P737"), "genres": vals("P136"), "inception": vals("P571"),
                     "country": vals("P495"), "instance_of": vals("P31")}
                fh.write(json.dumps(o, ensure_ascii=False) + "\n")
                wcache[q] = o
            fh.flush()
            print(f"wikidata {i}/{len(qids)}", flush=True)

    # labels for the Q-ids used as genres / influences
    need = set()
    for o in wcache.values():
        need |= set(o.get("influenced_by", [])) | set(o.get("genres", [])) | set(o.get("country", []))
    p_lab = out / "wikidata_labels.json"
    labels = json.load(open(p_lab, encoding="utf-8")) if p_lab.exists() else {}
    need = sorted(q for q in need if q not in labels)
    for i in range(0, len(need), 50):
        js = get(WD, {"action": "wbgetentities", "ids": "|".join(need[i:i + 50]), "format": "json",
                      "props": "labels|sitelinks", "languages": "en", "sitefilter": "enwiki"}, 0.5)
        for q, e in ((js or {}).get("entities") or {}).items():
            labels[q] = {"label": ((e.get("labels") or {}).get("en") or {}).get("value", ""),
                         "enwiki": ((e.get("sitelinks") or {}).get("enwiki") or {}).get("title", "")}
    json.dump(labels, open(p_lab, "w", encoding="utf-8"), ensure_ascii=False)

    # ---- 4. English Wikipedia wikitext ------------------------------------------------------------------
    titles = {}
    for bid, v in picks.items():
        t = (wcache.get(v.get("wikidata", "")) or {}).get("enwiki", "")
        if not t and v.get("wikipedia_url", "").startswith("https://en.wikipedia.org/wiki/"):
            t = requests.utils.unquote(v["wikipedia_url"].rsplit("/wiki/", 1)[-1]).replace("_", " ")
        if t:
            v["enwiki"] = t
            titles[t] = bid

    def wp_file(t):
        return out / "wikipedia" / (re.sub(r"[^A-Za-z0-9._-]+", "_", t)[:120] + ".json")
    todo = [t for t in titles if not wp_file(t).exists()]
    for i, t in enumerate(todo):
        js = get(WP, {"action": "query", "prop": "revisions|pageprops|info", "rvprop": "content|ids", "rvslots": "main",
                      "titles": t, "redirects": 1, "format": "json", "formatversion": 2}, 0.2)
        pages = ((js or {}).get("query") or {}).get("pages") or []
        if pages and "revisions" in pages[0]:
            pg = pages[0]
            json.dump({"title": pg.get("title", t), "asked": t, "revid": pg["revisions"][0].get("revid"),
                       "length": pg.get("length"), "wikitext": pg["revisions"][0]["slots"]["main"]["content"]},
                      open(wp_file(t), "w", encoding="utf-8"), ensure_ascii=False)
        if i % 100 == 0:
            print(f"wikipedia {i}/{len(todo)}", flush=True)

    # ---- 5. table ---------------------------------------------------------------------------------------
    cols = ["band_id", "band", "category", "genre", "subgenre", "first_year", "mbid", "mb_name", "mb_score", "mb_margin",
            "mb_candidates", "mb_titles_matched", "mb_titles_owned", "mb_identity_note", "mb_type", "mb_country", "mb_area", "mb_begin", "mb_first_release", "mb_last_release", "mb_albums",
            "mb_disamb", "mb_tags", "mb_genres", "wikidata",
            "enwiki", "metal_archives", "allmusic", "discogs", "lastfm"]
    with open(out / "band_entities.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for b in bands:
            row = dict(b)
            row.update(picks.get(b["band_id"], {}))
            w.writerow(row)
    n = len(bands)
    print(f"RESOLVE-DONE bands {n}  musicbrainz {len(picks)}  wikidata {sum(1 for v in picks.values() if v.get('wikidata'))}  "
          f"enwiki {sum(1 for v in picks.values() if v.get('enwiki'))}  "
          f"metal-archives {sum(1 for v in picks.values() if v.get('metal_archives'))}", flush=True)


if __name__ == "__main__":
    main()
