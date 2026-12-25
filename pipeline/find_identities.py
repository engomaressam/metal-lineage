#!/usr/bin/env python3
"""Who released the titles we hold? For every band whose public identity is missing or that no title confirms.

resolve_bands.py looks a band up by its name, and verify_identities.py compares the titles of the artists it found. Both
fail when the public name differs from ours ("Shaman" of 1999 is filed under Korpiklaani, "Arkona" is written in Cyrillic) or
when a better known namesake hides the band. Here the question is turned round: MusicBrainz is asked for releases with our
titles by an artist of a similar name; when it knows none, for artists of that name.

The answers are read by a person: what is right goes into identity_fixes.csv in the labels folder, a band MusicBrainz does not
know gets a row without an mbid there, and resolve_bands.py takes the list over.

Usage: find_identities.py <catalog dir> <labels dir> [--show]
Writes: labels/identity_search.jsonl (one band a line, resumable), and prints it in readable form
"""
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import resolve_bands as R

NOTE = re.compile(r"\s*[\(\[].*?[\)\]]")


def quoted(s):
    return '"' + re.sub(r"\s+", " ", NOTE.sub("", s).replace('"', " ")).strip() + '"'


def search(b, albums):
    """-> (artists that released our titles, artists of the name, whether MusicBrainz answered)"""
    name = quoted(b["band"])
    # the longest titles say most, one that repeats the band's name says least
    titles = sorted({a["album"] for a in albums} - {""}, key=lambda t: (R.norm(t) == R.norm(b["band"]), -len(t)))[:4]
    hits, sure = {}, True
    if titles:
        js = R.get(f"{R.MB}/release-group", {"query": f"artist:{name} AND ({' OR '.join('releasegroup:' + quoted(t) for t in titles)})",
                                             "fmt": "json", "limit": 15}, 1.1, tries=40)
        sure = js is not None
        for g in (js or {}).get("release-groups", []):
            for a in (c.get("artist") or {} for c in g.get("artist-credit", [])):
                if a.get("id"):
                    h = hits.setdefault(a["id"], dict(name=a.get("name", ""), about=a.get("disambiguation", ""), titles=[]))
                    h["titles"].append([g.get("title", ""), g.get("first-release-date", "")[:4], g.get("score")])
    named = []
    if not hits:
        js = R.get(f"{R.MB}/artist", {"query": f"artist:{name} OR alias:{name}", "fmt": "json", "limit": 12}, 1.1, tries=40)
        sure &= js is not None
        named = [dict(id=a["id"], name=a.get("name", ""), about=a.get("disambiguation", ""), country=a.get("country", ""),
                      area=(a.get("area") or {}).get("name", ""), begin=(a.get("life-span") or {}).get("begin", ""), score=a.get("score"))
                 for a in (js or {}).get("artists", [])]
    return hits, named, sure


def show(o, e):
    print(f"\n{o['key']} {o['band']} [{e.get('genre', '')} {e.get('subgenre', '')}] now: "
          + (f"{e['mb_name']} {e['mb_country']} ({e['mb_disamb'][:60]}) {e['mb_begin'][:4]}, {e['mb_titles_matched'] or 0} of {e['mb_titles_owned'] or 0} titles"
             if e.get("mbid") else "nobody"))
    print("    ours:", "; ".join(f"{t} {y}" for t, y in o["titles"][:6]))
    for i, h in o["hits"].items():
        print("    released", "; ".join(f"{t} {y}" for t, y, _ in h["titles"][:4]), "|", i, h["name"], f"({h['about']})", "= now" if i == e.get("mbid") else "")
    for a in o["named"][:6]:
        print("    is called so |", a["id"], a["name"], f"({a['about']})", a["country"] or a["area"], a["begin"], "= now" if a["id"] == e.get("mbid") else "")


def main():
    cat, lab = Path(sys.argv[1]), Path(sys.argv[2])
    ents = {r["band_id"]: r for r in csv.DictReader(open(lab / "band_entities_mb.csv", encoding="utf-8"))}
    albums = {}
    for a in csv.DictReader(open(cat / "albums.csv", encoding="utf-8")):
        albums.setdefault(a["band_id"], []).append(a)
    # confirmed by a title of ours, or already read by hand
    open_cases = [b for b in ents.values() if b["mb_identity_note"] != "checked by hand" and not int(float(b["mb_titles_matched"] or 0))]
    path = lab / "identity_search.jsonl"
    done = {k: o for k, o in R.load_jsonl(path).items() if o["sure"]}
    print(f"{len(ents)} bands, {len(open_cases)} without a confirmed identity, {sum(b['band_id'] in done for b in open_cases)} looked up before", flush=True)
    with open(path, "a", encoding="utf-8") as fh:
        for b in open_cases:
            o = done.get(b["band_id"])
            if o is None and "--show" not in sys.argv:
                hits, named, sure = search(b, albums.get(b["band_id"], []))
                o = dict(key=b["band_id"], band=b["band"], titles=[[a["album"], a["year"]] for a in albums.get(b["band_id"], [])], hits=hits, named=named, sure=sure)
                fh.write(json.dumps(o, ensure_ascii=False) + "\n")
                fh.flush()
            if o:
                show(o, b)
                sys.stdout.flush()


if __name__ == "__main__":
    main()
