#!/usr/bin/env python3
"""Laptop side of the label collection: Wikidata and English Wikipedia for the bands MusicBrainz identified.

Wikimedia refuses anonymous API calls from cloud addresses, so this part runs on the laptop: small text only
(a few megabytes, gzip-compressed), one polite request at a time. Standard library only.

Usage: python fetch_wiki_local.py <band_entities_mb.csv> <out_dir> [--genres] [--releases <covered.txt>]
Writes into out_dir: wikidata.jsonl, wikidata_labels.json, wikipedia/<title>.json, genres/<title>.json, band_entities.csv
With --releases: wikidump/<title>.json, the articles about albums and songs of every band whose own article is not named in
covered.txt (one title a line: the "band_title" of the pages that exist). parse_wiki_dump.py took them from the database dump
for all bands of that time; for a few new ones the categories of Wikipedia do ("Category:Kate Bush albums").
"""
import csv
import gzip
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "metal-influence-study/0.1 (non-commercial music research; low volume)"
WP = "https://en.wikipedia.org/w/api.php"
SPARQL = "https://query.wikidata.org/sparql"
# as in parse_wiki_dump.py: what makes a page an article about a release or a song, and whose it is
BOXES = ("Infobox album", "Infobox song", "Infobox single", "Infobox EP", "Infobox extended play")
ARTIST = re.compile(r"\|\s*artist\s*=\s*(.+)")
LINK = re.compile(r"\[\[([^\]\[|#]+)(?:#[^\]\[|]*)?(?:\|[^\]\[]*)?\]\]")
GENRES = [
    "Heavy metal music", "Traditional heavy metal", "New wave of British heavy metal", "New wave of traditional heavy metal",
    "Doom metal", "Epic doom metal", "Stoner rock", "Sludge metal", "Funeral doom", "Death-doom", "Drone metal", "Gothic metal",
    "Black metal", "Viking metal", "Folk metal", "Pagan metal", "Symphonic black metal", "Death metal", "Thrash metal",
    "Speed metal", "Crossover thrash", "Teutonic thrash metal", "Power metal", "Progressive metal", "Symphonic metal",
    "Neoclassical metal", "Glam metal", "Hard rock", "Progressive rock", "Psychedelic rock", "Blues rock", "Acid rock",
    "Occult rock", "Hardcore punk", "Punk rock", "Bay Area thrash metal", "Groove metal", "Alternative metal",
    "Extreme metal", "Avant-garde metal", "Christian metal", "Industrial metal", "Grindcore", "Melodic death metal",
    "Technical death metal", "Post-metal", "Krautrock", "Garage rock", "Arena rock", "Southern rock",
]
BYTES = 0
PACE = 6.1          # seconds from one request to the next: Wikimedia allows a client without a contact address ten a minute
LAST = 0.0          # (mediawiki.org/wiki/Wikimedia_APIs/Rate_limits, November 2026)


def http(url, params=None, data=None, accept="application/json", tries=6):
    global BYTES, LAST
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        time.sleep(max(0.0, LAST + PACE - time.time()))
        LAST = time.time()
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                BYTES += len(raw)
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            wait = e.headers.get("Retry-After", "")
            time.sleep((int(wait) + 1 if wait.isdigit() else 5) + 5 * i)
        except Exception:
            time.sleep(2 + 2 * i)
    return None


def sparql(query):
    js = http(SPARQL, data=urllib.parse.urlencode({"query": query, "format": "json"}).encode(),
              accept="application/sparql-results+json")
    return (js or {}).get("results", {}).get("bindings", [])


def qid(uri):
    return uri.rsplit("/", 1)[-1]


def fname(title):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", title)[:120] + ".json"


def fetch_pages(titles, folder, batch_size=40):
    """Wikitext of the given titles, many per request. Returns {asked title: final title}."""
    folder.mkdir(parents=True, exist_ok=True)
    final = {}
    todo = [t for t in titles if not (folder / fname(t)).exists()]
    for t in titles:
        if (folder / fname(t)).exists():
            final[t] = json.load(open(folder / fname(t), encoding="utf-8")).get("title", t)
    n_all, tried = len(todo), {}
    while todo:
        batch, todo = todo[:batch_size], todo[batch_size:]
        js = http(WP, {"action": "query", "prop": "revisions", "rvprop": "content|ids", "rvslots": "main",
                       "titles": "|".join(batch), "redirects": 1, "format": "json", "formatversion": 2})
        if not js:
            continue
        q = js.get("query", {})
        back = {}
        for n in q.get("normalized", []):
            back[n["to"]] = n["from"]
        for rd in q.get("redirects", []):
            back[rd["to"]] = back.get(rd["from"], rd["from"])
        for pg in q.get("pages", []):
            asked = back.get(pg["title"], pg["title"])
            if asked not in batch:
                asked = next((b for b in batch if b.replace("_", " ") == pg["title"]), asked)
            if "revisions" not in pg:
                # an answer has a largest size; what no longer fitted in is asked for again
                if not pg.get("missing") and asked in batch and tried.setdefault(asked, 0) < 3:
                    tried[asked] += 1
                    todo.append(asked)
                continue
            page = {"title": pg["title"], "asked": asked, "revid": pg["revisions"][0].get("revid"),
                    "wikitext": pg["revisions"][0]["slots"]["main"]["content"]}
            json.dump(page, open(folder / fname(asked), "w", encoding="utf-8"), ensure_ascii=False)
            final[asked] = pg["title"]
        print(f"  pages {n_all - len(todo)}/{n_all}  ({BYTES / 1e6:.1f} MB received so far)", flush=True)
    return final


def page_name(link):
    """The article a link leads to: "[[the Beatles]]" is "The Beatles"."""
    t = link.strip().replace("_", " ")
    return t[:1].upper() + t[1:]


def existing(categories):
    """Those of the given categories that exist and hold something, fifty a request."""
    good = []
    for i in range(0, len(categories), 50):
        js = http(WP, {"action": "query", "prop": "categoryinfo", "titles": "|".join("Category:" + c for c in categories[i:i + 50]),
                       "format": "json", "formatversion": 2})
        good += [p["title"].split(":", 1)[1] for p in ((js or {}).get("query") or {}).get("pages", [])
                 if (p.get("categoryinfo") or {}).get("size")]
        print(f"  categories {min(i + 50, len(categories))}/{len(categories)}: {len(good)} exist", flush=True)
    return good


def members(name, depth=1):
    """Titles of the articles in a category and in its sub-categories ("... live albums")."""
    pages, more = [], {}
    while True:
        js = http(WP, dict({"action": "query", "list": "categorymembers", "cmtitle": "Category:" + name, "cmtype": "page|subcat",
                            "cmlimit": 500, "format": "json", "formatversion": 2}, **more))
        for m in ((js or {}).get("query") or {}).get("categorymembers", []):
            if m["ns"] == 0:
                pages.append(m["title"])
            elif m["ns"] == 14 and depth and re.search(r"(?:albums|songs|EPs|singles)$", m["title"]):
                pages += members(m["title"].split(":", 1)[1], depth - 1)
        more = (js or {}).get("continue") or {}
        if not more:
            return pages


def fetch_releases(bands, out):
    """bands: {title of the band's article: band id}. The same files parse_wiki_dump.py writes."""
    folder, raw = out / "wikidump", out / "wikidump_raw"
    folder.mkdir(parents=True, exist_ok=True)
    of = {}                                              # category -> the band's article
    for title in sorted(bands):
        for name in dict.fromkeys((title, re.sub(r"\s*\([^)]*\)$", "", title))):
            for kind in ("albums", "songs", "EPs"):
                of.setdefault(f"{page_name(name)} {kind}", title)
    asked_by = {}                                        # article -> the bands in whose categories it stands
    for c in existing(list(of)):
        found = members(c)
        print(f"  {c}: {len(found)} articles", flush=True)
        for t in found:
            asked_by.setdefault(t, set()).add(of[c])
    count = dict.fromkeys(bands, 0)
    for asked, final in fetch_pages(sorted(asked_by), raw).items():
        text = json.load(open(raw / fname(asked), encoding="utf-8"))["wikitext"]
        who = ARTIST.search(text[:6000])
        if not who or not any(b in text[:6000] for b in BOXES):
            continue
        named = {page_name(x) for x in LINK.findall(who.group(1))}
        title = next((t for t in sorted(asked_by[asked]) if page_name(t) in named), None)
        if not title:
            continue
        kind = "song" if ("Infobox song" in text[:3000] or "Infobox single" in text[:3000]) else "release"
        json.dump({"title": final, "band_title": title, "band_id": bands[title], "kind": kind, "wikitext": text},
                  open(folder / fname(final), "w", encoding="utf-8"), ensure_ascii=False)
        count[title] += 1
    print(f"RELEASES-DONE {len(bands)} bands, {sum(count.values())} articles; "
          + "; ".join(f"{t} {n}" for t, n in sorted(count.items(), key=lambda x: -x[1]) if n), flush=True)


def items_by_mbid(rows, have):
    """MusicBrainz does not know every item of Wikidata, but the item often names the MusicBrainz id: ask the other way round.
    A band gets an item it did not have, or one with an English article instead of the one without that MusicBrainz names."""
    ids, found, n = sorted({r["mbid"] for r in rows if r.get("mbid")}), {}, 0
    for i in range(0, len(ids), 350):
        vals = " ".join(f'"{m}"' for m in ids[i:i + 350])
        for b in sparql(f"""SELECT ?m ?item ?article WHERE {{ VALUES ?m {{ {vals} }} ?item wdt:P434 ?m .
              OPTIONAL {{ ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . }} }}"""):
            found.setdefault(b["m"]["value"], {})[qid(b["item"]["value"])] = "article" in b
    for r in rows:
        got = found.get(r.get("mbid", ""), {})
        best = next((q for q in sorted(got) if got[q]), min(got, default=""))
        if best and best != r.get("wikidata") and (not r.get("wikidata") or (got[best] and not have.get(r["wikidata"], {}).get("enwiki"))):
            r["wikidata"], n = best, n + 1
    return n


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    if "--genres" in sys.argv:
        got = fetch_pages(GENRES, out / "genres")
        print(f"genre articles: {len(got)} of {len(GENRES)}")
    rows = list(csv.DictReader(open(src, encoding="utf-8")))

    # ---- Wikidata through SPARQL: only the few facts needed ------------------------------------------------
    p_wd = out / "wikidata.jsonl"
    have = {}
    if p_wd.exists():
        for line in open(p_wd, encoding="utf-8"):
            o = json.loads(line)
            have[o["key"]] = o
    labels = json.load(open(out / "wikidata_labels.json", encoding="utf-8")) if (out / "wikidata_labels.json").exists() else {}

    def items():
        """What Wikidata says about the items of the bands, as far as it is not here yet."""
        todo = sorted({r["wikidata"] for r in rows if r.get("wikidata", "").startswith("Q")} - set(have))
        for i in range(0, len(todo), 120):
            batch = todo[i:i + 120]
            vals = " ".join("wd:" + q for q in batch)
            ent = {q: {"key": q, "label": "", "enwiki": "", "influenced_by": [], "influenced": [], "genres": [], "inception": [],
                       "country": [], "sitelinks": 0} for q in batch}
            for b in sparql(f"""SELECT ?item ?itemLabel ?article ?links ?inception WHERE {{ VALUES ?item {{ {vals} }}
                  OPTIONAL {{ ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . }}
                  OPTIONAL {{ ?item wikibase:sitelinks ?links . }} OPTIONAL {{ ?item wdt:P571 ?inception . }}
                  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
                e = ent[qid(b["item"]["value"])]
                e["label"] = b.get("itemLabel", {}).get("value", "")
                if "article" in b:
                    e["enwiki"] = urllib.parse.unquote(b["article"]["value"].rsplit("/wiki/", 1)[-1]).replace("_", " ")
                if "links" in b:
                    e["sitelinks"] = int(b["links"]["value"])
                if "inception" in b and b["inception"]["value"][:4].isdigit():
                    e["inception"] = sorted(set(e["inception"]) | {b["inception"]["value"][:4]})
            for prop, key in (("P737", "influenced_by"), ("P136", "genres"), ("P495", "country")):
                for b in sparql(f"""SELECT ?item ?v ?vLabel ?varticle WHERE {{ VALUES ?item {{ {vals} }} ?item wdt:{prop} ?v .
                      OPTIONAL {{ ?varticle schema:about ?v ; schema:isPartOf <https://en.wikipedia.org/> . }}
                      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
                    e = ent[qid(b["item"]["value"])]
                    v = qid(b["v"]["value"])
                    if v not in e[key]:
                        e[key].append(v)
                    labels[v] = {"label": b.get("vLabel", {}).get("value", ""),
                                 "enwiki": urllib.parse.unquote(b["varticle"]["value"].rsplit("/wiki/", 1)[-1]).replace("_", " ") if "varticle" in b else ""}
            # the reverse statement: someone else's item says "influenced by <our band>"
            for b in sparql(f"""SELECT ?item ?other ?otherLabel WHERE {{ VALUES ?item {{ {vals} }} ?other wdt:P737 ?item .
                  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}"""):
                e = ent[qid(b["item"]["value"])]
                o = qid(b["other"]["value"])
                if o not in e["influenced"]:
                    e["influenced"].append(o)
                labels.setdefault(o, {"label": b.get("otherLabel", {}).get("value", ""), "enwiki": ""})
            with open(p_wd, "a", encoding="utf-8") as fh:
                for e in ent.values():
                    fh.write(json.dumps(e, ensure_ascii=False) + "\n")
                    have[e["key"]] = e
            json.dump(labels, open(out / "wikidata_labels.json", "w", encoding="utf-8"), ensure_ascii=False)
            print(f"wikidata {min(i + 120, len(todo))}/{len(todo)}  ({BYTES / 1e6:.1f} MB)", flush=True)

    items()
    n_new = items_by_mbid(rows, have)
    print(f"bands {len(rows)}, with a Wikidata id {sum(bool(r.get('wikidata')) for r in rows)}; {n_new} of them named by Wikidata only", flush=True)
    items()

    # ---- English Wikipedia articles ------------------------------------------------------------------------
    want = {}
    for r in rows:
        t = (have.get(r.get("wikidata", "")) or {}).get("enwiki", "")
        u = r.get("wikipedia_url", "")
        if not t and u.startswith("https://en.wikipedia.org/wiki/"):
            t = urllib.parse.unquote(u.rsplit("/wiki/", 1)[-1]).replace("_", " ")
        if t:
            want[r["band_id"]] = t
    final = fetch_pages(sorted(set(want.values())), out / "wikipedia")
    cols = list(rows[0].keys()) + ["enwiki", "sitelinks"]
    with open(out / "band_entities.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            r = dict(r)
            r["enwiki"] = want.get(r["band_id"], "")
            r["sitelinks"] = (have.get(r.get("wikidata", "")) or {}).get("sitelinks", "")
            w.writerow(r)
    if "--releases" in sys.argv:
        covered = set(open(sys.argv[sys.argv.index("--releases") + 1], encoding="utf-8").read().split("\n"))
        fetch_releases({t: b for b, t in want.items() if t not in covered}, out)
    n_inf = sum(len(e["influenced_by"]) for e in have.values())
    print(f"WIKI-DONE wikidata items {len(have)}, with an English article {len(want)}, articles saved {len(final)}, "
          f"P737 statements {n_inf}, received {BYTES / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
