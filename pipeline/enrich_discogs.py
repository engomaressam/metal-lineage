#!/usr/bin/env python3
"""Knowledge-base enrichment from the Discogs monthly data files (CC0): line-ups, shared members, styles.

A band is joined to its Discogs artist through the Discogs link that MusicBrainz records for it. The join is then
checked like the MusicBrainz identity: how many of the release titles held for the band appear among the artist's
master releases.

Usage: enrich_discogs.py <discogs_..._artists.xml.gz> <discogs_..._masters.xml.gz> <catalog dir> <labels dir>
Writes into the labels dir:
  discogs_artists.csv          one row per band: Discogs id and name, real name, profile text, name variants, aliases,
                               number of members and groups, master releases, titles matched
  discogs_members.csv          who is listed as a member of each band (and, for a solo artist, the groups they were in)
  discogs_shared_members.csv   pairs of bands of the data set that share a member
  discogs_styles.csv           the styles of each band's master releases, with counts
  discogs_masters.csv          the master releases of each band: title, year, genres, styles, held or not
"""
import csv
import gzip
import re
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)).strip()


def records(path, tag):
    """Every direct child <tag> of the root element, one at a time, without keeping the file in memory."""
    with gzip.open(path, "rb") as fh:
        ctx = ET.iterparse(fh, events=("start", "end"))
        _, root = next(ctx)
        depth = 0
        for ev, el in ctx:
            if ev == "start":
                depth += 1
            else:
                depth -= 1
                if depth == 0:
                    if el.tag == tag:
                        yield el
                    root.clear()


def named(parent):
    """<members>, <groups>, <aliases>: [(id, name)] in both layouts of the files (id as attribute, or as a sibling)."""
    out, last_id = [], ""
    if parent is None:
        return out
    for ch in parent:
        if ch.tag == "id":
            last_id = (ch.text or "").strip()
        elif ch.tag == "name":
            out.append((ch.get("id") or last_id, (ch.text or "").strip()))
            last_id = ""
    return out


def clean_name(n):
    return re.sub(r"\s*\(\d+\)$", "", n or "")           # Discogs numbers its namesakes: "Pentagram (2)"


def main():
    artists_p, masters_p, cat, lab = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
    ents = pd.read_csv(lab / "band_entities_mb.csv", dtype=str).fillna("")      # as the other steps of that stage: band_entities.csv is renewed after them
    did_of = {}
    for r in ents.itertuples():
        m = re.search(r"discogs\.com/artist/(\d+)", r.discogs)
        if m:
            did_of[r.band_id] = m.group(1)
    bands_of = defaultdict(list)                          # one Discogs artist may stand for two band folders
    for b, d in did_of.items():
        bands_of[d].append(b)
    name_of = dict(zip(ents.band_id, ents.band))
    albums = pd.read_csv(cat / "albums.csv", dtype=str).fillna("")
    owned = defaultdict(set)
    for a in albums.itertuples():
        owned[a.band_id].add(norm(re.sub(r"\s*[\[(][^\])]*[\])]\s*$", "", a.album)))
    print(f"bands {len(ents)}; with a Discogs link {len(did_of)}", flush=True)

    # ---- artists ---------------------------------------------------------------------------------------------
    t0 = time.time()
    art = {}
    n = 0
    for el in records(artists_p, "artist"):
        n += 1
        if n % 2000000 == 0:
            print(f"{n / 1e6:.0f}M artists, {(time.time() - t0) / 60:.0f} min", flush=True)
        d = (el.findtext("id") or "").strip()
        if d not in bands_of:
            continue
        art[d] = dict(name=el.findtext("name") or "", realname=el.findtext("realname") or "",
                      profile=re.sub(r"\s+", " ", el.findtext("profile") or "").strip(),
                      variants=[x.text or "" for x in el.findall("namevariations/name")],
                      aliases=named(el.find("aliases")), members=named(el.find("members")), groups=named(el.find("groups")),
                      urls=[x.text or "" for x in el.findall("urls/url")])
    print(f"artists read {n:,}; ours found {len(art)} of {len(bands_of)} in {(time.time() - t0) / 60:.0f} min", flush=True)

    # ---- masters ---------------------------------------------------------------------------------------------
    t0 = time.time()
    masters = defaultdict(list)
    n = 0
    for el in records(masters_p, "master"):
        n += 1
        if n % 500000 == 0:
            print(f"{n / 1e6:.1f}M masters, {(time.time() - t0) / 60:.0f} min", flush=True)
        ids = [(a.findtext("id") or "").strip() for a in el.findall("artists/artist")]
        mine = [d for d in ids if d in bands_of]
        if not mine:
            continue
        rec = dict(master_id=el.get("id") or "", title=el.findtext("title") or "", year=el.findtext("year") or "",
                   genres=[g.text or "" for g in el.findall("genres/genre")], styles=[s.text or "" for s in el.findall("styles/style")],
                   shared=len(ids) > 1)
        for d in mine:
            masters[d].append(rec)
    print(f"masters read {n:,}; of our bands {sum(len(v) for v in masters.values()):,} in {(time.time() - t0) / 60:.0f} min", flush=True)

    # ---- tables ----------------------------------------------------------------------------------------------
    def w(name, header):
        fh = open(lab / name, "w", newline="", encoding="utf-8")
        wr = csv.writer(fh)
        wr.writerow(header)
        return fh, wr

    fa, wa = w("discogs_artists.csv", ["band_id", "band", "discogs_id", "discogs_name", "real_name", "members", "groups", "masters",
                                       "titles_matched", "titles_owned", "name_variants", "aliases", "profile"])
    fm, wm = w("discogs_members.csv", ["band_id", "band", "discogs_id", "relation", "person_or_group_id", "person_or_group"])
    fs, ws = w("discogs_styles.csv", ["band_id", "band", "kind", "style", "masters", "share"])
    fr, wr_ = w("discogs_masters.csv", ["band_id", "band", "master_id", "title", "year", "genres", "styles", "in_library"])
    people = defaultdict(set)            # Discogs id of a person -> bands of the data set they belong to
    verified = 0
    for d, a in sorted(art.items(), key=lambda kv: kv[1]["name"].lower()):
        ms = masters.get(d, [])
        titles = {norm(m["title"]) for m in ms}
        for b in bands_of[d]:
            hit = len(owned[b] & titles)
            verified += hit > 0
            wa.writerow([b, name_of[b], d, a["name"], a["realname"], len(a["members"]), len(a["groups"]), len(ms), hit, len(owned[b]),
                         "; ".join(a["variants"][:12]), "; ".join(clean_name(x[1]) for x in a["aliases"][:12]), a["profile"][:1500]])
            for pid, pname in a["members"]:
                wm.writerow([b, name_of[b], d, "member", pid, clean_name(pname)])
                if pid:
                    people[pid].add(b)
            for gid, gname in a["groups"]:
                wm.writerow([b, name_of[b], d, "member of", gid, clean_name(gname)])
            if a["groups"] or (a["realname"] and not a["members"]):
                people[d].add(b)                                   # a solo artist is a person too
            own = [m for m in ms if not m["shared"]] or ms
            for kind in ("genres", "styles"):
                c = Counter(s for m in own for s in m[kind])
                for s, k in c.most_common():
                    ws.writerow([b, name_of[b], kind[:-1], s, k, round(k / max(len(own), 1), 3)])
            for m in sorted(ms, key=lambda m: (m["year"], m["title"])):
                wr_.writerow([b, name_of[b], m["master_id"], m["title"], m["year"], "; ".join(m["genres"]), "; ".join(m["styles"]),
                              int(norm(m["title"]) in owned[b])])
    for fh in (fa, fm, fs, fr):
        fh.close()

    # a solo artist of the data set who is listed as a member of a band of the data set
    for d, a in art.items():
        for gid, _ in a["groups"]:
            if gid in bands_of:
                for b in bands_of[gid]:
                    people[d].add(b)
    pname = {}
    for a in art.values():
        for pid, nm in a["members"]:
            pname[pid] = clean_name(nm)
    for d, a in art.items():
        pname.setdefault(d, clean_name(a["name"]))
    pairs = set()
    fh, wr2 = w("discogs_shared_members.csv", ["band_a", "band_a_id", "band_b", "band_b_id", "member", "member_discogs_id"])
    for pid, bs in sorted(people.items(), key=lambda kv: pname.get(kv[0], "")):
        bs = sorted(bs, key=lambda b: name_of[b].lower())
        for i, x in enumerate(bs):
            for y in bs[i + 1:]:
                if name_of[x] != name_of[y]:
                    wr2.writerow([name_of[x], x, name_of[y], y, pname.get(pid, ""), pid])
                    pairs.add((x, y))
    fh.close()
    print(f"DISCOGS-DONE bands with a Discogs artist {sum(len(bands_of[d]) for d in art)}; verified by a shared title {verified}; "
          f"with members {sum(1 for a in art.values() if a['members'])}; pairs of bands sharing a member {len(pairs)}", flush=True)


if __name__ == "__main__":
    main()
