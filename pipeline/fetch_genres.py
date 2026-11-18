#!/usr/bin/env python3
"""Fetch the English Wikipedia articles of the metal genres (and their rock ancestors) and pull out what the
articles say about origins: the infobox fields and the sentences that name pioneers.

Usage: fetch_genres.py <labels dir> [catalog bands.csv]
Writes: genres/<title>.json (wikitext), genres_digest.txt (compact, for reading), genres_raw.json
"""
import csv
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import requests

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
S = requests.Session()
S.headers["User-Agent"] = "MetalInfluenceStudy/0.1 (research script; python-requests)"
LINK = re.compile(r"\[\[([^\]\[|#]+)(?:#[^\]\[|]*)?(?:\|([^\]\[]*))?\]\]")
ORIGIN = re.compile(r"pioneer|progenitor|forerunner|precursor|originat|earliest|first (?:wave|band|album|true|example|doom|thrash|black|power|"
                    r"speed|death|heavy)|credited|invent|laid the (?:groundwork|foundation)|blueprint|prototype|proto-|coined|"
                    r"began|emerged|origins? |rooted|developed (?:in|from|out)|influenced by|drew (?:on|from)|inspired by|spearhead|"
                    r"godfathers?|fathers? of|defin(?:ed|ing|itive)|established|popular(?:ised|ized)", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)).strip()


def clean(t):
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<ref[^>/]*/>", " ", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", " ", t, flags=re.S)
    for _ in range(6):
        t2 = re.sub(r"\{\{[^{}]*\}\}", " ", t)
        if t2 == t:
            break
        t = t2
    t = re.sub(r"\[\[(?:File|Image|Category):[^\]]*\]\]", " ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"'{2,}", "", t)


def plain(s):
    return re.sub(r"\s+", " ", LINK.sub(lambda m: m.group(2) or m.group(1), s)).strip()


def infobox(wt):
    m = re.search(r"\{\{Infobox music genre(.*?)\n\}\}", wt, flags=re.S | re.I)
    out = {}
    if not m:
        return out
    for key in ("stylistic_origins", "cultural_origins", "derivatives", "subgenres", "fusiongenres", "regional_scenes", "other_names"):
        k = re.search(r"\|\s*" + key + r"\s*=\s*(.*?)(?=\n\s*\|\s*\w+\s*=|\Z)", m.group(1), flags=re.S)
        if k:
            val = plain(clean(re.sub(r"\{\{(?:hlist|flatlist|plainlist|ubl|unbulleted list)\s*\|?", " ", k.group(1), flags=re.I)).replace("*", ";").replace("|", ";").replace("}}", " "))
            out[key] = re.sub(r"(\s*;\s*)+", "; ", val).strip("; ")[:500]
    return out


def main():
    lab = Path(sys.argv[1])
    (lab / "genres").mkdir(parents=True, exist_ok=True)
    known = set()
    if len(sys.argv) > 2:
        known = {norm(r["band"]) for r in csv.DictReader(open(sys.argv[2], encoding="utf-8"))}
    raw, digest = {}, []
    for g in GENRES:
        f = lab / "genres" / (re.sub(r"[^A-Za-z0-9._-]+", "_", g) + ".json")
        if f.exists():
            page = json.load(open(f, encoding="utf-8"))
        else:
            r = S.get("https://en.wikipedia.org/w/api.php", params={"action": "query", "prop": "revisions", "rvprop": "content|ids",
                      "rvslots": "main", "titles": g, "redirects": 1, "format": "json", "formatversion": 2}, timeout=40)
            pages = r.json().get("query", {}).get("pages", [])
            time.sleep(0.3)
            if not pages or "revisions" not in pages[0]:
                print("missing:", g)
                continue
            page = {"asked": g, "title": pages[0]["title"], "revid": pages[0]["revisions"][0]["revid"],
                    "wikitext": pages[0]["revisions"][0]["slots"]["main"]["content"]}
            json.dump(page, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        wt = page["wikitext"]
        ib = infobox(wt)
        text = clean(wt)
        sents = re.split(r"(?<=[.!?])\s+(?=[A-Z\[\"(])", text)
        picked, bands = [], {}
        for s in sents:
            if len(s) < 40 or len(s) > 700 or not ORIGIN.search(s):
                continue
            names = [m.group(1).strip() for m in LINK.finditer(s)]
            inlib = [n for n in names if norm(re.sub(r"\s*\([^)]*\)$", "", n)) in known]
            if not inlib:
                continue
            for n in inlib:
                bands[n] = bands.get(n, 0) + 1
            picked.append(plain(s))
        lead = plain(text.split("==")[0])[-1500:] if "==" in text else plain(text)[:1500]
        raw[g] = {"title": page["title"], "revid": page.get("revid"), "infobox": ib, "origin_sentences": picked,
                  "bands_in_library": bands, "url": "https://en.wikipedia.org/wiki/" + page["title"].replace(" ", "_")}
        digest.append(f"### {g}" + (f" (article: {page['title']})" if page["title"] != g else ""))
        for k, v in ib.items():
            digest.append(f"  {k}: {v[:260]}")
        top = sorted(bands.items(), key=lambda kv: -kv[1])[:18]
        digest.append("  bands of the library named in origin sentences: " + ", ".join(f"{n} ({c})" for n, c in top))
        budget = 1300
        for s in picked:
            if budget <= 0:
                break
            digest.append("  - " + s[:330])
            budget -= min(len(s), 330)
        digest.append("")
    json.dump(raw, open(lab / "genres_raw.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    (lab / "genres_digest.txt").write_text("\n".join(digest), encoding="utf-8")
    print("GENRES-DONE", len(raw), "articles;", sum(len(v["origin_sentences"]) for v in raw.values()), "origin sentences")


if __name__ == "__main__":
    main()
