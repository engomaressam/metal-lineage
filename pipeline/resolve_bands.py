#!/usr/bin/env python3
"""Match every band in the catalog to its public identity: MusicBrainz -> Wikidata -> English Wikipedia.

Only band names and years leave the machine (as search queries to public APIs). Results are cached on disk, so
the script is resumable and polite: MusicBrainz at one request a second, Wikimedia in batches.

Identities settled by hand go into <out_dir>/identity_fixes.csv and overrule every search. Columns: band_id, band, mbid (empty:
MusicBrainz does not know the band), mb_name, country, begin, first (year of the first release), wikidata, matched, owned, note.

Usage: resolve_bands.py <bands.csv> <out_dir> [--mb-only]      (--mb-only: without the Wikimedia part, see fetch_wiki_local.py)
Writes: mb_search.jsonl, mb_artist.jsonl, wikidata.jsonl, wikipedia/<title>.json, band_entities.csv
"""
import csv
import json
import re
import sys
import time
import unicodedata
from collections import Counter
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

# the country in the name of a genre ("Greek heavy metal", "NWOBHM"); words that name no single country of today are left out
COUNTRY = {
    "albania": "AL", "argentina": "AR", "australia": "AU", "australian": "AU", "austria": "AT", "belgium": "BE", "bosnia": "BA", "brazil": "BR",
    "british": "GB", "bulgaria": "BG", "canada": "CA", "canadian": "CA", "chile": "CL", "colombia": "CO", "croatia": "HR", "cyprus": "CY",
    "czech": "CZ", "danish": "DK", "denmark": "DK", "dutch": "NL", "estonia": "EE", "finland": "FI", "finnish": "FI", "france": "FR", "french": "FR",
    "german": "DE", "germany": "DE", "greece": "GR", "greek": "GR", "hungary": "HU", "iceland": "IS", "ireland": "IE", "israel": "IL", "italian": "IT",
    "italy": "IT", "japan": "JP", "japanese": "JP", "korea": "KR", "luxembourg": "LU", "malta": "MT", "mexican": "MX", "mexico": "MX",
    "netherlands": "NL", "new zealand": "NZ", "norway": "NO", "norwegian": "NO", "nwobhm": "GB", "peru": "PE", "poland": "PL", "polish": "PL",
    "portugal": "PT", "romania": "RO", "russia": "RU", "russian": "RU", "serbia": "RS", "singapore": "SG", "slovakia": "SK", "slovenia": "SI",
    "south africa": "ZA", "spain": "ES", "spanish": "ES", "sweden": "SE", "swedish": "SE", "swiss": "CH", "switzerland": "CH", "turkey": "TR",
    "uk": "GB", "ukraine": "UA", "uruguay": "UY", "us": "US", "venezuela": "VE",
}
NOWHERE = {"XE", "XW", "XX"}                              # MusicBrainz: Europe, worldwide, unknown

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


def studio(groups):
    """The releases that say when a band recorded: no compilations, concerts or remixes."""
    return [g for g in groups if g["p"] in ("Album", "EP", "Single") and not set(g["s"]) & {"Compilation", "Live", "Remix", "DJ-mix"}]


def genre_country(b):
    """The country the genre of a band names, if it names one."""
    for part in (b.get("subgenre"), b.get("genre")):
        for w in re.findall(r"new zealand|south africa|[a-z]+", (part or "").lower()):
            if w in COUNTRY:
                return COUNTRY[w]
    return ""


def iso(area):
    """The country code of a MusicBrainz area: its own, or the beginning of its region's code ("US-VA")."""
    one = [c for c in area.get("iso-3166-1-codes") or [] if c not in NOWHERE]
    two = area.get("iso-3166-2-codes") or []
    return one[0] if one else two[0].split("-")[0] if two else ""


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
    # script or differs from ours is not found by a search for its name, and a namesake may be found in its place.
    # A row without an mbid says that MusicBrainz does not know the band: it keeps its name and gets no public identity.
    p_fix = out / "identity_fixes.csv"
    ids = {b["band_id"]: b["band"] for b in bands}
    known_country, country_of, known_first, known_item = {}, {}, {}, {}
    for r in csv.DictReader(open(p_fix, encoding="utf-8")) if p_fix.exists() else []:
        if ids.get(r["band_id"]) == r["band"]:
            if r["country"]:
                known_country[r["band_id"]] = r["country"]
            if r.get("first"):                           # MusicBrainz counts a demo or a home recording as the first release
                known_first[r["band_id"]] = int(r["first"])
            if r.get("wikidata"):                        # neither database names the other, the article is about the band all the same
                known_item[r["band_id"]] = r["wikidata"]
            if not r["mbid"]:
                picks.pop(r["band_id"], None)
                continue
            picks[r["band_id"]] = dict(mbid=r["mbid"], mb_name=r["mb_name"], mb_score=100.0, mb_margin=99, mb_candidates=1,
                                       mb_titles_matched=int(r["matched"] or 0), mb_titles_owned=int(r["owned"] or 0), mb_identity_note="checked by hand",
                                       mb_type="Group", mb_country=r["country"], mb_begin=r["begin"], mb_disamb="")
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
        if v["mb_identity_note"] == "checked by hand":    # the list names the artist, MusicBrainz knows the rest
            v.update(mb_name=v["mb_name"] or a.get("name", ""), mb_type=a.get("type") or v["mb_type"], mb_disamb=a.get("disambiguation") or "",
                     mb_country=v["mb_country"] or a.get("country") or "", mb_begin=v["mb_begin"] or (a.get("life-span") or {}).get("begin") or "")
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
        if bid in known_item:
            v["wikidata"] = known_item[bid]
        v["mb_tags"] = "; ".join(f"{t['name']}:{t.get('count', 0)}" for t in sorted(a.get("tags", []) or [], key=lambda t: -t.get("count", 0))[:12])
        v["mb_genres"] = "; ".join(g["name"] for g in sorted(a.get("genres", []) or [], key=lambda t: -t.get("count", 0))[:8])
        v["mb_area"] = (a.get("area") or {}).get("name", "")

    # ---- 2a. the country ---------------------------------------------------------------------------------
    # MusicBrainz names it for an artist whose area is a country. For a city or a state it is the code of the region, or of
    # the region the city is part of; the name of the genre fills the rest.
    p_area = out / "mb_area.jsonl"
    areas = load_jsonl(p_area)
    with open(p_area, "a", encoding="utf-8") as fh:
        def area_country(area):
            for _ in range(6):
                if not area or area.get("iso-3166-1-codes") or iso(area):
                    return iso(area or {})
                if area["id"] not in areas:
                    js = get(f"{MB}/area/{area['id']}", {"inc": "area-rels", "fmt": "json"}, 1.05)
                    if js is None:
                        return ""
                    up = [{k: r["area"].get(k) for k in ("id", "name", "iso-3166-1-codes", "iso-3166-2-codes")}
                          for r in js.get("relations", []) or [] if r.get("type") == "part of" and r.get("direction") == "backward" and r.get("area")]
                    areas[area["id"]] = {"key": area["id"], "name": area.get("name", ""), "up": up}
                    fh.write(json.dumps(areas[area["id"]], ensure_ascii=False) + "\n")
                    fh.flush()
                up = areas[area["id"]]["up"]
                area = next((u for u in up if iso(u)), up[0] if up else None)
            return ""

        n_country = Counter()
        for b in bands:
            v = picks.get(b["band_id"], {})
            a = (acache.get(v.get("mbid")) or {}).get("artist") or {}
            genre_says = genre_country(b)
            c, how = known_country.get(b["band_id"], ""), "by hand"
            if not c:
                c, how = (v.get("mb_country") or "") if v.get("mb_country") not in NOWHERE else "", "MusicBrainz"
            if not c and v:
                c, how = area_country(a.get("area")) or area_country(a.get("begin-area")), "MusicBrainz, from the area"
            if v and c and genre_says and c != genre_says and not int(v.get("mb_titles_matched") or 0) and v["mb_identity_note"] != "checked by hand":
                print(f"no public identity for {b['band']!r}: no title of ours confirms {v['mb_name']!r} ({c}), and the genre says {genre_says}", flush=True)
                picks.pop(b["band_id"])                  # a namesake from another country
                c = ""
            if not c:
                c, how = genre_says, "the genre's name"
            country_of[b["band_id"]] = c
            n_country[how if c else "unknown"] += 1
        print("countries:", dict(n_country), flush=True)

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
    # The list above holds a hundred releases at most. For the bands with more, one search asks for what came out before the
    # first year in it: without that, Elvis Presley begins in 1956 and the Beatles in 1963. Official releases only (no home
    # recording of 1956 for Bob Dylan), and none from before the band was founded or the singer was fourteen.
    p_early = out / "mb_early.jsonl"
    early = load_jsonl(p_early)
    first_of = {m: min((y for y in map(year_of, (g["d"] for g in studio(r["groups"]))) if y), default=0) for m, r in rcache.items()}
    with open(p_early, "a", encoding="utf-8") as fh:
        todo = [m for m in dict.fromkeys(v["mbid"] for v in picks.values())
                if m in rcache and rcache[m]["n"] > len(rcache[m]["groups"]) and first_of[m] and m not in early]
        for i, mbid in enumerate(todo):
            js = get(f"{MB}/release-group", {"query": f"arid:{mbid} AND firstreleasedate:[1900 TO {first_of[mbid] - 1}] AND primarytype:(album OR ep OR single) AND status:official",
                                             "limit": 100, "fmt": "json"}, 1.05)
            if js is not None:
                groups = [{"id": g.get("id", ""), "t": g.get("title", ""), "d": g.get("first-release-date", ""), "p": g.get("primary-type") or "",
                           "s": g.get("secondary-types") or [], "by": "".join(c.get("name", "") + c.get("joinphrase", "") for c in g.get("artist-credit") or [])}
                          for g in js.get("release-groups", [])]
                early[mbid] = {"key": mbid, "before": first_of[mbid], "groups": groups}
                fh.write(json.dumps(early[mbid], ensure_ascii=False) + "\n")
                fh.flush()
            if i % 50 == 0:
                print(f"mb early releases {i}/{len(todo)}", flush=True)
    mine = {}
    p_albums = bands_csv.parent / "albums.csv"
    for a in csv.DictReader(open(p_albums, encoding="utf-8")) if p_albums.exists() else []:
        mine.setdefault(a["band_id"], set()).add(norm(re.sub(r"\s*[\(\[].*?[\)\]]", "", a["album"])) or norm(a["album"]))
    for bid, v in picks.items():
        gs = (rcache.get(v["mbid"]) or {}).get("groups", [])
        if v["mb_identity_note"] == "checked by hand":
            titles = {norm(g["t"]) for g in gs}
            v["mb_titles_owned"] = len(mine.get(bid, ()))
            v["mb_titles_matched"] = max(v["mb_titles_matched"], sum(t in titles for t in mine.get(bid, ())))
        own = studio(gs)
        since = (year_of(v["mb_begin"]) or 0) + (14 if v["mb_type"] == "Person" else 0)
        before = [g for g in studio((early.get(v["mbid"]) or {}).get("groups", [])) if (year_of(g["d"]) or 0) >= since]
        ys = sorted(y for y in (year_of(g["d"]) for g in own + before) if y)
        v["mb_first_release"] = known_first.get(bid) or (ys[0] if ys else "")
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
                row.update(picks.get(b["band_id"], {}), mb_country=country_of[b["band_id"]])
                row["wikidata"] = row.get("wikidata") or known_item.get(b["band_id"], "")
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
            row.update(picks.get(b["band_id"], {}), mb_country=country_of[b["band_id"]])
            w.writerow(row)
    n = len(bands)
    print(f"RESOLVE-DONE bands {n}  musicbrainz {len(picks)}  wikidata {sum(1 for v in picks.values() if v.get('wikidata'))}  "
          f"enwiki {sum(1 for v in picks.values() if v.get('enwiki'))}  "
          f"metal-archives {sum(1 for v in picks.values() if v.get('metal_archives'))}", flush=True)


if __name__ == "__main__":
    main()
