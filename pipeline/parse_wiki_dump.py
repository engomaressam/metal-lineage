#!/usr/bin/env python3
"""Knowledge-base enrichment, part 2: every English Wikipedia article about a release or a song of our bands.

The band articles were fetched one by one. Album, EP, single and song articles say much more ("the album was
compared to early Black Sabbath", "a cover of ...", "inspired by ..."), and there are thousands of them, so they are
taken from the public database dump instead of the API: one streaming pass, no requests to Wikipedia.

Usage: parse_wiki_dump.py <enwiki-...-pages-articles-multistream.xml.bz2> <labels dir>
       parse_wiki_dump.py --index <labels dir>      only the index, from the articles that are there: after new ones came
                                                    from local/fetch_wiki_local.py, or after the bands changed
Writes: labels/wikidump/<title>.json  {title, band_title, band_id, kind, wikitext}  and labels/wikidump_index.csv
"""
import bz2
import csv
import html
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

BOXES = ("Infobox album", "Infobox song", "Infobox single", "Infobox EP", "Infobox extended play")
ARTIST = re.compile(r"\|\s*artist\s*=\s*(.+)")
LINK = re.compile(r"\[\[([^\]\[|#]+)(?:#[^\]\[|]*)?(?:\|[^\]\[]*)?\]\]")


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)).strip()


def page_name(link):
    """The article a link leads to: "[[the Beatles]]" is "The Beatles"."""
    t = link.strip().replace("_", " ")
    return t[:1].upper() + t[1:]


def write_index(lab, rows):
    with open(lab / "wikidump_index.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["title", "band", "band_id", "kind", "chars"])
        w.writerows(rows)


def main():
    dump, lab = Path(sys.argv[1]), Path(sys.argv[2])
    out = lab / "wikidump"
    out.mkdir(parents=True, exist_ok=True)
    ents = list(csv.DictReader(open(lab / "band_entities.csv", encoding="utf-8")))
    by_title = {}
    for e in ents:
        if e.get("enwiki"):
            by_title[page_name(e["enwiki"])] = e
    print(f"bands with an article: {len(by_title)}", flush=True)
    if sys.argv[1] == "--index":
        rows, nobody = [], 0
        for f in sorted(out.glob("*.json")):
            o = json.load(open(f, encoding="utf-8"))
            e = by_title.get(page_name(o["band_title"]))
            nobody += e is None
            if e:
                rows.append((o["title"], e["band"], e["band_id"], o["kind"], len(o["wikitext"])))
        write_index(lab, rows)
        print(f"INDEX-DONE {len(rows):,} articles of {len({r[2] for r in rows})} bands; {nobody} belong to no band of today")
        return
    t0 = time.time()
    n_pages = n_kept = 0
    index = []
    title, lines, flagged, in_text = "", [], False, False
    with bz2.open(dump, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if in_text:
                lines.append(line)
                if not flagged and "nfobox " in line and any(b in line for b in BOXES):
                    flagged = True
                if "</text>" in line:
                    in_text = False
                continue
            s = line.lstrip()
            if s.startswith("<title>"):
                title = html.unescape(s[7:s.find("</title>")])
                lines, flagged = [], False
            elif s.startswith("<text"):
                body = s[s.find(">") + 1:]
                lines = [body]
                flagged = any(b in body for b in BOXES)
                in_text = "</text>" not in body
            elif s.startswith("</page>"):
                n_pages += 1
                if flagged and ":" not in title[:12]:
                    text = html.unescape("".join(lines).replace("</text>", ""))
                    m = ARTIST.search(text[:6000])
                    if m:
                        hit = None
                        for lk in LINK.finditer(m.group(1)):
                            hit = by_title.get(page_name(lk.group(1)))
                            if hit:
                                break
                        if hit:
                            kind = "song" if ("Infobox song" in text[:3000] or "Infobox single" in text[:3000]) else "release"
                            fn = re.sub(r"[^A-Za-z0-9._-]+", "_", title)[:120] + ".json"
                            json.dump({"title": title, "band_title": hit["enwiki"], "band_id": hit["band_id"], "kind": kind, "wikitext": text},
                                      open(out / fn, "w", encoding="utf-8"), ensure_ascii=False)
                            index.append((title, hit["band"], hit["band_id"], kind, len(text)))
                            n_kept += 1
                if n_pages % 1_000_000 == 0:
                    print(f"{n_pages / 1e6:.0f}M pages, kept {n_kept:,}, {(time.time() - t0) / 60:.0f} min", flush=True)
    write_index(lab, index)
    print(f"DUMP-PARSED pages {n_pages:,}; release and song articles of our bands {n_kept:,} in {(time.time() - t0) / 60:.0f} min", flush=True)


if __name__ == "__main__":
    main()
