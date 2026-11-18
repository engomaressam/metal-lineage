#!/usr/bin/env python3
"""Knowledge-base enrichment, part 3: who played in which band (MusicBrainz artist relations).

Musicians carry a sound from band to band: Ronnie James Dio went from Elf to Rainbow to Black Sabbath to Dio.
For every band of the data set this collects its members, then every other group each member belonged to, and
lists the pairs of bands in the data set that share a musician. Also kept: tribute and "supporting musician" relations.

One request a second, cached and resumable.
Usage: enrich_members.py <labels dir>
Writes: labels/mb_rels.jsonl (raw), labels/band_members.csv, labels/shared_members.csv
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import resolve_bands as R


def rels_of(js):
    out = []
    for r in js.get("relations", []) or []:
        a = r.get("artist") or {}
        if not a:
            continue
        out.append({"type": r.get("type", ""), "dir": r.get("direction", ""), "id": a.get("id", ""), "name": a.get("name", ""),
                    "atype": a.get("type", ""), "begin": r.get("begin") or "", "end": r.get("end") or "",
                    "attrs": r.get("attributes") or []})
    return out


def main():
    lab = Path(sys.argv[1])
    ents = [e for e in csv.DictReader(open(lab / "band_entities_mb.csv", encoding="utf-8")) if e.get("mbid")]
    by_mbid = {e["mbid"]: e for e in ents}
    p = lab / "mb_rels.jsonl"
    cache = R.load_jsonl(p)

    def fetch(mbid, fh):
        if mbid in cache:
            return cache[mbid]
        js = R.get(f"{R.MB}/artist/{mbid}", {"inc": "artist-rels", "fmt": "json"}, 1.05)
        if js is None:
            return None
        o = {"key": mbid, "name": js.get("name", ""), "type": js.get("type", ""), "rels": rels_of(js)}
        fh.write(json.dumps(o, ensure_ascii=False) + "\n")
        fh.flush()
        cache[mbid] = o
        return o

    with open(p, "a", encoding="utf-8") as fh:
        for i, e in enumerate(ents):
            fetch(e["mbid"], fh)
            if i % 100 == 0:
                print(f"bands {i}/{len(ents)}", flush=True)
        # the people behind the bands: members of groups, and the person behind a solo artist entry
        people = {}
        for e in ents:
            o = cache.get(e["mbid"]) or {}
            if o.get("type") == "Person":
                people[e["mbid"]] = o.get("name", e["band"])
            for r in o.get("rels", []):
                if r["type"] == "member of band" and r["atype"] == "Person":
                    people[r["id"]] = r["name"]
        todo = [m for m in people if m not in cache]
        for i, m in enumerate(todo):
            fetch(m, fh)
            if i % 200 == 0:
                print(f"people {i}/{len(todo)}", flush=True)

    # ---- tables ------------------------------------------------------------------------------------------
    member_rows = []
    groups_of = defaultdict(dict)          # person -> {band_id: (begin, end, role)}
    for e in ents:
        o = cache.get(e["mbid"]) or {}
        if o.get("type") == "Person":
            groups_of[e["mbid"]][e["band_id"]] = ("", "", "solo")
        for r in o.get("rels", []):
            if r["type"] == "member of band" and r["atype"] == "Person":
                role = "; ".join(r["attrs"])
                member_rows.append([e["band"], e["band_id"], e["mbid"], r["name"], r["id"], role, r["begin"], r["end"]])
                groups_of[r["id"]][e["band_id"]] = (r["begin"], r["end"], role)
    # memberships recorded on the person's side (groups we hold whose own entry lists nobody)
    for pid in people:
        for r in (cache.get(pid) or {}).get("rels", []):
            if r["type"] == "member of band" and r["id"] in by_mbid:
                b = by_mbid[r["id"]]
                if b["band_id"] not in groups_of[pid]:
                    role = "; ".join(r["attrs"])
                    groups_of[pid][b["band_id"]] = (r["begin"], r["end"], role)
                    member_rows.append([b["band"], b["band_id"], b["mbid"], people[pid], pid, role, r["begin"], r["end"]])
    with open(lab / "band_members.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["band", "band_id", "band_mbid", "member", "member_mbid", "role", "begin", "end"])
        w.writerows(sorted(member_rows))
    name = {e["band_id"]: e["band"] for e in ents}
    shared = []
    for pid, gs in groups_of.items():
        ids = sorted(gs)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                shared.append([name[a], a, name[b], b, people.get(pid, ""), pid, gs[a][0], gs[a][1], gs[b][0], gs[b][1]])
    with open(lab / "shared_members.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["band_a", "band_a_id", "band_b", "band_b_id", "member", "member_mbid", "a_begin", "a_end", "b_begin", "b_end"])
        w.writerows(sorted(shared))
    pairs = {(r[1], r[3]) for r in shared}
    print(f"MEMBERS-DONE bands {len(ents)}; people {len(people)}; memberships {len(member_rows)}; "
          f"pairs of bands in the data set sharing a musician {len(pairs)} ({len(shared)} links)")


if __name__ == "__main__":
    main()
