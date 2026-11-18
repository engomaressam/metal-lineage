#!/usr/bin/env python3
"""Laptop side of the label collection: Wikidata and English Wikipedia for the bands MusicBrainz identified.

Wikimedia refuses anonymous API calls from cloud addresses, so this part runs on the laptop: small text only
(a few megabytes, gzip-compressed), one polite request at a time. Standard library only.

Usage: python fetch_wiki_local.py <band_entities_mb.csv> <out_dir> [--genres]
Writes into out_dir: wikidata.jsonl, wikidata_labels.json, wikipedia/<title>.json, genres/<title>.json, band_entities.csv
"""
import csv
import gzip
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "metal-influence-study/0.1 (non-commercial music research; low volume)"
WP = "https://en.wikipedia.org/w/api.php"
SPARQL = "https://query.wikidata.org/sparql"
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


def http(url, params=None, data=None, accept="application/json", tries=5):
    global BYTES
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                BYTES += len(raw)
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except Exception as e:
            code = getattr(e, "code", None)
            time.sleep(4 + 6 * i if code in (429, 503) else 2 + 2 * i)
    return None


def sparql(query):
    js = http(SPARQL, data=urllib.parse.urlencode({"query": query, "format": "json"}).encode(),
              accept="application/sparql-results+json")
    time.sleep(1.0)
    return (js or {}).get("results", {}).get("bindings", [])


def qid(uri):
    return uri.rsplit("/", 1)[-1]


def fname(title):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", title)[:120] + ".json"


def fetch_pages(titles, folder):
    """Wikitext of the given titles, 20 per request. Returns {asked title: final title}."""
    folder.mkdir(parents=True, exist_ok=True)
    final = {}
    todo = [t for t in titles if not (folder / fname(t)).exists()]
    for t in titles:
        if (folder / fname(t)).exists():
            final[t] = json.load(open(folder / fname(t), encoding="utf-8")).get("title", t)
    for i in range(0, len(todo), 20):
        batch = todo[i:i + 20]
        js = http(WP, {"action": "query", "prop": "revisions", "rvprop": "content|ids", "rvslots": "main",
                       "titles": "|".join(batch), "redirects": 1, "format": "json", "formatversion": 2})
        time.sleep(0.5)
        if not js:
            continue
        q = js.get("query", {})
        back = {}
        for n in q.get("normalized", []):
            back[n["to"]] = n["from"]
        for rd in q.get("redirects", []):
            back[rd["to"]] = back.get(rd["from"], rd["from"])
        for pg in q.get("pages", []):
            if "revisions" not in pg:
                continue
            asked = back.get(pg["title"], pg["title"])
            if asked not in batch:
                asked = next((b for b in batch if b.replace("_", " ") == pg["title"]), asked)
            page = {"title": pg["title"], "asked": asked, "revid": pg["revisions"][0].get("revid"),
                    "wikitext": pg["revisions"][0]["slots"]["main"]["content"]}
            json.dump(page, open(folder / fname(asked), "w", encoding="utf-8"), ensure_ascii=False)
            final[asked] = pg["title"]
        print(f"  pages {min(i + 20, len(todo))}/{len(todo)}  ({BYTES / 1e6:.1f} MB received so far)", flush=True)
    return final


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    if "--genres" in sys.argv:
        got = fetch_pages(GENRES, out / "genres")
        print(f"genre articles: {len(got)} of {len(GENRES)}")
    rows = list(csv.DictReader(open(src, encoding="utf-8")))
    qids = sorted({r["wikidata"] for r in rows if r.get("wikidata", "").startswith("Q")})
    print(f"bands {len(rows)}, with a Wikidata id {len(qids)}")

    # ---- Wikidata through SPARQL: only the few facts needed ------------------------------------------------
    p_wd = out / "wikidata.jsonl"
    have = {}
    if p_wd.exists():
        for line in open(p_wd, encoding="utf-8"):
            o = json.loads(line)
            have[o["key"]] = o
    labels = json.load(open(out / "wikidata_labels.json", encoding="utf-8")) if (out / "wikidata_labels.json").exists() else {}
    todo = [q for q in qids if q not in have]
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
    n_inf = sum(len(e["influenced_by"]) for e in have.values())
    print(f"WIKI-DONE wikidata items {len(have)}, with an English article {len(want)}, articles saved {len(final)}, "
          f"P737 statements {n_inf}, received {BYTES / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
