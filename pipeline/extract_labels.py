#!/usr/bin/env python3
"""Turn public statements into labelled influence pairs between bands of the catalog.

Sources, each kept with its citation:
  wikidata   the "influenced by" property (P737) of a band's Wikidata item
  wikipedia  sentences of a band's English Wikipedia article that state an influence and name another band
  cover      a cover version in the band's own releases (the title names the covered band)

Kinds of statement: "influence" (said outright), "name" (the band took its name from the other's song or album),
"cover" (recorded the other band's song), "comparison" (critics compare the two: weaker, kept apart).

Direction: an influence runs from the band that recorded first to the band that recorded later. The wording decides
only for contemporaries (first releases within two years of each other); pairs that stay ambiguous are kept apart.

Usage: extract_labels.py <catalog dir> <labels dir>
Writes: influence_candidates.csv (every statement), influence_edges.csv (one row per ordered pair), mentions_outside.csv
"""
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

# the article's band is the one influenced; (pattern, kind)
IN_CUES = [
    (r"influenced by", "influence"),
    (r"influences?\s+(?:include[sd]?|including|such as|like|were|was|are|is|from|range[sd]?|came|come|of)\b", "influence"),
    (r"(?:cite[sd]?|citing|name[sd]?|naming|list(?:s|ed|ing)?|credit(?:s|ed|ing)?|mention(?:s|ed|ing)?|acknowledge[sd]?)\b[^.;]{0,120}?"
     r"\b(?:as|among)\b[^.;]{0,40}?\b(?:influences?|inspirations?)", "influence"),
    (r"inspired by", "influence"), (r"inspirations? from", "influence"),
    (r"draw(?:s|ing|n)?\s+(?:\w+\s){0,3}(?:influences?|inspiration)\s+from", "influence"), (r"drew\s+(?:\w+\s){0,3}(?:influences?|inspiration)\s+from", "influence"),
    (r"(?:musical|main|primary|biggest|major|early|earliest|key|chief|prime|principal)\s+(?:musical\s+)?(?:influences?|inspirations?)", "influence"),
    (r"indebted to", "influence"), (r"taking cues from", "influence"), (r"borrow(?:s|ed|ing)? from", "influence"),
    (r"grew up listening to", "influence"), (r"(?:big|huge|great|avid|long-?time)\s+fans? of", "influence"), (r"worship", "influence"),
    (r"took (?:their|its|his|her|the) name from", "name"), (r"named (?:after|for)", "name"),
    (r"name (?:comes|came|is taken|was taken|derives|derived|is derived) from", "name"),
    (r"tribute (?:album |song |band |act )?to\b", "cover"),
    (r"cover versions? of", "cover"), (r"covers of (?:songs|tracks|material|classics)", "cover"),
    (r"(?:a|an|their|his|her|its|two|three|four|five|several|some|many|include[sd]?|including|featur\w+|record\w+|perform\w+|play\w+|releas\w+)\s+(?:\w+\s){0,2}covers? of", "cover"),
    (r"covered (?:the song|the track|songs|tracks|\"|a song)", "cover"),
    (r"in the vein of", "comparison"), (r"compar(?:ed|isons?|able) (?:to|with)", "comparison"), (r"reminiscent of", "comparison"),
    (r"in the style of", "comparison"), (r"similar (?:in style |in sound )?to", "comparison"), (r"sounds? like", "comparison"),
]
# the article's band is the influence
OUT_CUES = [
    (r"influence (?:on|upon|for|to)\b", "influence"),
    (r"influenced (?:bands|artists|acts|groups|many|numerous|countless|several|a generation|generations|the likes|later|subsequent|other|such|a number|a host)", "influence"),
    (r"(?:has|have|had|is|are|was|were)\s+(?:been\s+|often\s+|frequently\s+|widely\s+|also\s+|since\s+){0,3}(?:cited|named|credited|listed|acknowledged|mentioned|regarded|seen)\b[^.;]{0,80}?\b(?:influences?|inspirations?)", "influence"),
    (r"(?:cited|named|credited|listed|acknowledged)\s+(?:\w+\s){0,2}by\b", "influence"),
    (r"(?:have|has) cited (?:the band|them|the album|the group|it)\b", "influence"),
    (r"(?:has|have) (?:since )?been covered by", "cover"), (r"covered by", "cover"),
    (r"paved the way", "influence"), (r"went on to influence", "influence"), (r"would (?:later |go on to )?influence", "influence"),
    (r"influential (?:on|to|for)\b", "influence"), (r"(?:acts|bands|artists|groups) influenced by", "influence"),
    (r"inspired (?:bands|artists|acts|groups|many|numerous|countless|the likes|later|a generation)", "influence"),
]
IN_RX = [(re.compile(p, re.I), k) for p, k in IN_CUES]
OUT_RX = [(re.compile(p, re.I), k) for p, k in OUT_CUES]
LINK = re.compile(r"\[\[([^\]\[|#]+)(?:#[^\]\[|]*)?(?:\|([^\]\[]*))?\]\]")
SECTION = re.compile(r"^(={2,4})\s*(.*?)\s*\1\s*$", re.M)
SPLIT = re.compile(r"(?<=[.!?][\"')\]])\s+(?=[A-Z\[\"(])|(?<=[.!?])\s+(?=[A-Z\[\"(])")
NEG = re.compile(r"\b(?:denie[sd]|deny|denying|not|never|no longer|nor|rather than|without being|rejects?|rejected|dismiss(?:ed|es)?)\b[^.;,]*$|n't\b[^.;,]*$", re.I)
PRONOUN_OBJ = re.compile(r"\b(?:cit\w+|nam\w+|credit\w+|list\w+|mention\w+|acknowledg\w+)\s+(?:them|it|the band|the group|the album|this album)\b", re.I)
OBJ_CUE = re.compile(r"(?:influence (?:on|upon|for|to)|influential (?:on|to|for))$", re.I)
SEC_OUT = re.compile(r"legacy|influence on|impact|reception|tributes?", re.I)
SEC_IN = re.compile(r"influences$|style|artistry|sound", re.I)
SKIP_SEC = re.compile(r"discograph|members|personnel|references|external links|see also|awards|tours|videograph|bibliograph|notes|sources|line-?up|timeline", re.I)
GENERIC = {  # band names that are also ordinary words: only accepted as wiki links, never as bare text
    "rush", "dust", "hell", "angel", "legend", "wolf", "saint", "tank", "satan", "death", "trouble", "love", "free", "yes",
    "queen", "kiss", "heart", "journey", "europe", "asia", "america", "boston", "chicago", "kansas", "genesis", "camel",
    "focus", "sleep", "ghost", "cream", "traffic", "magnum", "riot", "raven", "warning", "attack", "killer", "bullet",
    "thor", "tyrant", "omen", "exciter", "anvil", "accept", "rage", "sinner", "warlock", "running wild", "savage",
    "gravestone", "pentagram", "witchcraft", "grief", "ahab", "dio", "who", "the who", "doors", "the doors", "sweet", "slade",
    "status quo", "foreigner", "survivor", "poison", "ratt", "dokken", "cinderella", "warrant", "extreme", "live", "bush",
    "venom", "possessed", "overkill", "testament", "exodus", "heathen", "forbidden", "sacrifice", "holocaust", "demon",
    "fist", "jaguar", "quartz", "samson", "trespass", "avenger", "virtue", "money", "prototype", "ranger", "malice",
    "breaker", "steeler", "jackal", "nightmare", "overdrive", "coven", "warlord", "griffin", "epitaph", "golem", "ultra",
    "hela", "cathedral", "anathema", "tool", "earth", "wind", "fire", "bang", "spirit", "stray", "lucifer", "salem",
    "obsession", "oracle", "paradox", "phantom", "predator", "prophet", "ritual", "sabbat", "scanner", "siren", "target",
    "titan", "torch", "trance", "vengeance", "victim", "viper", "virus", "vortex", "warrior", "wrath", "zero", "hammer",
    "helix", "icon", "leviathan", "medusa", "messiah", "mirage", "nemesis", "odin", "onslaught", "outrage", "panic",
    "pariah", "razor", "realm", "sanctuary", "saxon", "sodom", "tarot", "tension", "terror", "token", "turbo", "tyran",
    "unrest", "vicious rumors", "damien", "deathrow", "destruction", "destructor", "exumer", "flames", "fury", "hades",
    "havoc", "hexx", "impact", "intruder", "iron angel", "living death", "mania", "necronomicon", "poltergeist",
    "protector", "risk", "vendetta", "violent force", "angel dust", "assassin", "darkness", "deathwish", "minotaur",
    "apocalypse", "artillery", "blood", "bulldozer", "chariot", "crossfire", "cyclone", "empire", "enforcer", "evil",
    "gargoyle", "hawk", "hero", "high power", "hunter", "inferno", "invader", "jester", "justice", "loudness", "lynx",
    "mass", "mayhem", "mercy", "monument", "nasty savage", "noise", "nomad", "oz", "pandemonium", "portrait", "power",
    "rampage", "rapid", "recon", "revenge", "rock goddess", "rogue male", "rose", "ruffians", "sacred", "salute",
    "screamer", "shock", "shiva", "silver", "sorcery", "sparta", "stormwitch", "stress", "striker", "taurus", "tempest",
    "thunder", "tokyo blade", "trauma", "triumph", "trust", "tygers", "tyton", "veto", "vulcain", "war", "wild dogs",
    "winter", "witch", "wizard", "x", "zed", "epic", "pagan", "heavy load", "gotham", "bitch", "black death", "icecross",
}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)).strip()


def strip_templates(t):
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<ref[^>/]*/>", " ", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", " ", t, flags=re.S)
    for _ in range(6):                                     # nested {{ }} from the inside out
        t2 = re.sub(r"\{\{[^{}]*\}\}", " ", t)
        if t2 == t:
            break
        t = t2
    t = re.sub(r"\{\|.*?\|\}", " ", t, flags=re.S)         # tables
    t = re.sub(r"\[\[(?:File|Image|Category):[^\]]*\]\]", " ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"'{2,}", "", t)
    return t


def to_plain(sentence):
    """Wikitext sentence -> (plain text, [(start, end, link target)])."""
    out, spans, pos = [], [], 0
    cur = 0
    for m in LINK.finditer(sentence):
        chunk = sentence[cur:m.start()]
        out.append(chunk)
        pos += len(chunk)
        shown = m.group(2) or m.group(1)
        spans.append((pos, pos + len(shown), m.group(1).strip()))
        out.append(shown)
        pos += len(shown)
        cur = m.end()
    out.append(sentence[cur:])
    return "".join(out), spans


def cues(text):
    """-> list of (start, end, 'in'|'out', kind, matched text); passive 'has been cited as' beats 'cited as'."""
    outs = [(m.start(), m.end(), "out", k, m.group(0)) for rx, k in OUT_RX for m in rx.finditer(text)]
    ins = [(m.start(), m.end(), "in", k, m.group(0)) for rx, k in IN_RX for m in rx.finditer(text)]
    ins = [c for c in ins if not any(c[0] < o[1] and o[0] < c[1] for o in outs)]
    return sorted(outs + ins)


def main():
    cat, lab = Path(sys.argv[1]), Path(sys.argv[2])
    ents = pd.read_csv(lab / "band_entities.csv", dtype=str).fillna("")
    ents["first_year"] = pd.to_numeric(ents["first_year"], errors="coerce")
    for col in ("mb_name", "mb_begin", "mb_first_release", "wikidata", "enwiki"):
        if col not in ents:
            ents[col] = ""
    by_id = ents.set_index("band_id").to_dict("index")

    def start_year(bid):
        """First year the band counts as recording: its earliest release known to MusicBrainz or held in the library."""
        e = by_id[bid]
        ys = [e["first_year"]] if pd.notna(e["first_year"]) else []
        m = re.match(r"(\d{4})", str(e.get("mb_first_release", "")))
        if m:
            ys.append(int(m.group(1)))
        if not ys:
            m = re.match(r"(\d{4})", str(e.get("mb_begin", "")))
            if m:
                ys.append(int(m.group(1)) + 1)
        return int(min(ys)) if ys else None

    qid_to, title_to, name_to = defaultdict(set), defaultdict(set), defaultdict(set)
    for r in ents.itertuples():
        if r.wikidata:
            qid_to[r.wikidata].add(r.band_id)
        if r.enwiki:
            title_to[norm(re.sub(r"\s*\([^)]*\)$", "", r.enwiki))].add(r.band_id)
            title_to[norm(r.enwiki)].add(r.band_id)
        for n in {r.band, r.mb_name}:
            if n:
                name_to[norm(n)].add(r.band_id)
    # a title claimed by an article is the strongest key; namesakes without an article do not share it
    labels = json.load(open(lab / "wikidata_labels.json", encoding="utf-8")) if (lab / "wikidata_labels.json").exists() else {}
    wd = {}
    if (lab / "wikidata.jsonl").exists():
        for line in open(lab / "wikidata.jsonl", encoding="utf-8"):
            o = json.loads(line)
            wd[o["key"]] = o

    cands = []
    outside = Counter()
    outside_by = defaultdict(set)          # which bands of the data set name it

    # "Neurosis (band)" is ours; a link to plain "Neurosis" or "Riff" is another article (the condition, the figure)
    title_full = defaultdict(set)
    for r in ents.itertuples():
        if r.enwiki:
            title_full[norm(r.enwiki)].add(r.band_id)
    blocked = {norm(re.sub(r"\s*\([^)]*\)$", "", r.enwiki)) for r in ents.itertuples() if r.enwiki and re.search(r"\([^)]*\)$", r.enwiki)}
    blocked -= set(title_full)

    def resolve(name, linked):
        base = re.sub(r"\s*\([^)]*\)$", "", name)
        n = norm(base)
        if linked:
            full = norm(name)
            if full in title_full:
                return title_full[full]
            if base == name and full in blocked:
                return set()
            if base != name and not re.search(r"band|group|musician|singer|duo|trio|artist|rapper|guitarist|composer", name, re.I):
                return set()                             # "Animals (Pink Floyd album)", "Venom (film)": not a band
            return title_to.get(n) or (name_to.get(n, set()) if re.search(r"band|group", name, re.I) or n not in GENERIC else set())
        if n in GENERIC or len(n) < 5:
            return set()
        return name_to.get(n, set())

    # ---- Wikidata P737 ----------------------------------------------------------------------------------
    for r in ents.itertuples():
        o = wd.get(r.wikidata)
        if not o:
            continue
        for q in o.get("influenced_by", []):
            src = qid_to.get(q, set())
            if not src:
                outside[("wikidata", labels.get(q, {}).get("label", q))] += 1
                outside_by[("wikidata", labels.get(q, {}).get("label", q))].add(r.band)
            for s in src:
                if s != r.band_id:
                    cands.append(dict(a=s, b=r.band_id, source="wikidata", kind="influence", cue="P737 influenced by", wording="in",
                                      snippet=f"{r.band}: influenced by {by_id[s]['band']} (Wikidata)",
                                      url=f"https://www.wikidata.org/wiki/{r.wikidata}#P737", article=r.enwiki, section=""))

    # ---- Wikipedia sentences ----------------------------------------------------------------------------
    # bare text is trusted only for names of two words or more ("Black Sabbath"); one-word names ("Stone", "Rush")
    # count only when the article links them
    names_sorted = sorted((n for n in name_to if n not in GENERIC and len(n) >= 7 and " " in n), key=len, reverse=True)
    name_rx = re.compile(r"(?<![\w])(" + "|".join(re.escape(n) for n in names_sorted) + r")(?![\w])") if names_sorted else None
    from types import SimpleNamespace
    # the band's own article, then (from the database dump) the articles of its releases and songs
    jobs = []
    for r in ents.itertuples():
        if r.enwiki:
            f = lab / "wikipedia" / (re.sub(r"[^A-Za-z0-9._-]+", "_", r.enwiki)[:120] + ".json")
            if f.exists():
                jobs.append((SimpleNamespace(band_id=r.band_id, band=r.band), f, "band"))
    if (lab / "wikidump").exists():
        jobs += [(None, f, "release") for f in sorted((lab / "wikidump").glob("*.json"))]
    n_articles = 0
    n_by_kind = Counter()
    for r, f, akind in jobs:
        page = json.load(open(f, encoding="utf-8"))
        if r is None:
            if page.get("band_id") not in by_id:
                continue
            r = SimpleNamespace(band_id=page["band_id"], band=by_id[page["band_id"]]["band"])
            akind = page.get("kind", "release")
        n_articles += 1
        n_by_kind[akind] += 1
        url = "https://en.wikipedia.org/wiki/" + page["title"].replace(" ", "_")
        own = {norm(r.band), norm(re.sub(r"\s*\([^)]*\)$", "", page["title"]))}
        text = strip_templates(page["wikitext"])
        sections = [(0, "Lead")] + [(m.start(), m.group(2)) for m in SECTION.finditer(text)]
        for si, (start, sec) in enumerate(sections):
            end = sections[si + 1][0] if si + 1 < len(sections) else len(text)
            if SKIP_SEC.search(sec):
                continue
            body = SECTION.sub(" ", text[start:end])
            # the items of a bulleted list are sentences of their own ("* A covered the song ... * B covered it ...")
            for sent in (s for item in re.split(r"\n\s*[*#:;]+\s*", body) for s in SPLIT.split(item)):
                if len(sent) < 25 or len(sent) > 1200:
                    continue
                plain, spans = to_plain(sent)
                plain = re.sub(r"\s+", " ", plain)
                cs = cues(plain)
                if not cs:
                    continue
                # every band named in the sentence, with its position
                ment = []
                _, spans = to_plain(re.sub(r"\s+", " ", sent))
                for a, b_, target in spans:
                    ids = resolve(target, True)
                    if ids:
                        ment.append((a, b_, ids))
                    elif re.search(r"band\)|group\)", target):
                        outside[("wikipedia", target)] += 1
                        outside_by[("wikipedia", target)].add(r.band)
                if name_rx:
                    low = norm(plain)
                    scale = len(plain) / max(len(low), 1)
                    for nm in name_rx.finditer(low):
                        a = int(nm.start() * scale)
                        if not any(abs(a - m_[0]) < 12 for m_ in ment):
                            ment.append((a, a + len(nm.group(1)), name_to.get(nm.group(1), set())))
                ment = [(a, b_, {i for i in ids if i != r.band_id}) for a, b_, ids in sorted(ment, key=lambda x: x[0])]
                ment = [m_ for m_ in ment if m_[2]]
                if not ment:
                    continue
                low_plain = plain.lower()
                legacy = bool(SEC_OUT.search(sec))
                rel = akind != "band"
                toks = norm(r.band).split()
                own_short = own | ({toks[-1]} if len(toks) > 1 and len(toks[-1]) >= 5 else set())

                def chained(acc):
                    """The rest of a list ("A, B, C and D") after the bands already accepted."""
                    if acc:
                        last = max(m_[1] for m_ in acc)
                        for m_ in ment:
                            if m_[0] > last and m_[0] - last <= 60:
                                acc.append(m_)
                                last = m_[1]
                    return acc

                for c0, c1, way, kind, ctext in cs:
                    # "denied being influenced by", "not influenced by": no statement
                    if NEG.search(low_plain[max(0, c0 - 45):c0]):
                        continue
                    # "acts influenced by <this band>", "citing them as an influence": the wording points outward
                    after_raw = low_plain[c1:c1 + 45]
                    after = norm(after_raw)
                    own_after = any(o and after.startswith(o) for o in own)
                    flipped = False
                    if way == "in" and (own_after or PRONOUN_OBJ.search(ctext)
                                        or re.match(r"\s*(?:them|the band|the group|it)\b", low_plain[c1:c1 + 14])):
                        way = "out"
                    elif way == "out" and OBJ_CUE.match(ctext) and (any(o and after.startswith(o) for o in own_short)
                                                                    or re.match(r"\s*(?:the band|the group|them|him|her)\b", after_raw)):
                        way, flipped = "in", True        # "a major influence on <this band>": the bands named are the influences
                    if rel:
                        # An album or song article: many sentences are about somebody else (a list of cover versions,
                        # a reviewer, a tour partner), so the position of each name around the cue decides its part.
                        before = [m_ for m_ in ment if c0 - 120 <= m_[0] < c0]
                        follow = chained([m_ for m_ in ment if c0 <= m_[0] <= c1 + 200])
                        base = dict(source="wikipedia", kind=kind, cue=ctext.lower()[:60], snippet=plain.strip()[:420], url=url,
                                    article=page["title"], section=sec, article_kind=akind, rel=True)
                        me = {r.band_id}
                        if kind == "cover":
                            obj_own = own_after or bool(re.search(r"the (?:song|track)$", ctext, re.I)) or bool(re.match(
                                r"\s*(?:of\s+)?(?:the|this|that|their|his|her|its)\s+(?:song|track|single|album|title track|record|ep)\b|\s*(?:it|them)\b", after_raw))
                            nb = max(before, key=lambda m_: m_[0])[2] if before else None      # the nearest band named before the cue
                            near = [m_ for m_ in follow if m_[0] <= c1 + 80]
                            if way == "out":                                   # "covered by A and B"
                                pairs = [(me, m_[2]) for m_ in follow]
                            elif nb and (obj_own or not near):                 # "A covered the song", "A's cover of it"
                                pairs = [(me, nb)]
                            elif near:                                         # "a cover of A's ...", by this band or by the one named before
                                if nb and near[0][0] > c1 + 40:
                                    continue                                   # two other bands and no clear object: leave it
                                pairs = [(m_[2], nb or me) for m_ in follow]
                            else:
                                continue
                            for covered, coverer in pairs:
                                for x in covered:
                                    for y in coverer:
                                        if x != y:
                                            cands.append(dict(base, a=x, b=y, wording="in"))
                            continue
                        if kind == "name":
                            acc = [m_ for m_ in ment if c1 <= m_[0] <= c1 + 70]
                        elif ctext.lower() == "worship":
                            acc = [m_ for m_ in ment if 0 <= c0 - m_[1] <= 3]      # "Black Sabbath worship" only
                        elif way == "in":
                            # "A, B and C were major influences": the names come first (not after "influenced by", "similar to")
                            listed_before = (not re.search(r"\b(?:by|from|of|to|with|like)$", ctext.strip(), re.I)
                                             and bool(re.search(r"\b(?:were|was|are|is|as|being|remain(?:s|ed)?)\s+(?:\w+\s){0,2}$", low_plain[max(0, c0 - 28):c0])))
                            acc = before + follow if (flipped or listed_before) else follow
                        else:
                            acc = before + follow if re.search(r"cited|named|credited|listed|acknowledged|mentioned|regarded|seen", ctext, re.I) else follow
                        for a, b_, ids in acc:
                            for other in ids:
                                cands.append(dict(base, a=other, b=r.band_id, wording=way))
                        continue
                    if way == "in" and legacy and not flipped:
                        # in a legacy section "X was inspired by <this band and others>": X, named before the cue,
                        # is the one influenced; the bands listed after the cue are not about this article's band
                        acc = [m_ for m_ in ment if c0 - 170 <= m_[0] < c0]
                        way = "out"
                    elif kind == "name":
                        acc = [m_ for m_ in ment if c1 <= m_[0] <= c1 + 70]
                    else:
                        # bands close to the cue, then the rest of a list ("A, B, C and D") chained from them
                        acc = [m_ for m_ in ment if c0 - 170 <= m_[0] <= c1 + 200]
                        if acc:
                            last = max(m_[1] for m_ in acc)
                            for m_ in ment:
                                if m_[0] > last and m_[0] - last <= 60:
                                    acc.append(m_)
                                    last = m_[1]
                    if not acc:
                        continue
                    for a, b_, ids in acc:
                        for other in ids:
                            cands.append(dict(a=other, b=r.band_id, source="wikipedia", kind=kind, cue=ctext.lower()[:60], wording=way,
                                              snippet=plain.strip()[:420], url=url, article=page["title"], section=sec, article_kind=akind))

    # ---- cover versions in the band's own releases ------------------------------------------------------------
    if (cat / "tracks.parquet").exists():
        tr = pd.read_parquet(cat / "tracks.parquet", columns=["band_id", "band", "title", "cover_of", "is_cover", "selected", "album", "year"])
        cv = tr[tr["is_cover"] & tr["selected"]].drop_duplicates(["band_id", "title"])
    else:
        cv = pd.DataFrame(columns=["band_id", "band", "title", "cover_of", "album", "year"])
    for r in cv.itertuples():
        if r.band_id not in by_id:
            continue
        ids = name_to.get(norm(r.cover_of), set())
        if not ids:
            outside[("cover", r.cover_of)] += 1
            outside_by[("cover", r.cover_of)].add(r.band)
        for s in ids:
            if s != r.band_id:
                cands.append(dict(a=s, b=r.band_id, source="cover", kind="cover", cue="recorded a cover", wording="in",
                                  snippet=f"{r.band} recorded \"{r.title}\" ({r.album}, {r.year})", url="", article="", section=""))

    # ---- direction ------------------------------------------------------------------------------------------
    rows = []
    # a sentence that names the same band with both wordings contradicts itself: the section decides, or nobody does
    seen = defaultdict(set)
    for c in cands:
        seen[(c.get("article", ""), c["snippet"], c["a"])].add(c["wording"])
    n_late = 0
    for c in cands:
        ya, yb = start_year(c["a"]), start_year(c["b"])       # a = the other band, b = the article's band
        w = c["wording"]
        clash = len(seen[(c.get("article", ""), c["snippet"], c["a"])]) > 1
        if c.get("rel"):
            # album and song articles: the wording decides, and a statement whose source started more than two years
            # after its target is left out (a late-career album shaped by younger artists is true, but not lineage)
            src, dst = (c["a"], c["b"]) if w == "in" else (c["b"], c["a"])
            ys, yd = (ya, yb) if w == "in" else (yb, ya)
            if clash or (ys is not None and yd is not None and ys > yd + 2):
                n_late += 1
                continue
            how = "wording (album or song article)"
        elif ya is None or yb is None or abs(ya - yb) <= 2:
            how = "wording (contemporaries)" if (ya is not None and yb is not None) else "wording"
            if clash:
                sec = c.get("section", "")
                if SEC_OUT.search(sec):
                    w, how = "out", "section context"
                elif SEC_IN.search(sec):
                    w, how = "in", "section context"
                else:
                    how = "ambiguous"
            src, dst = (c["a"], c["b"]) if w == "in" else (c["b"], c["a"])
        elif ya < yb:
            src, dst, how = c["a"], c["b"], "time order"
        else:
            src, dst, how = c["b"], c["a"], "time order"
        rows.append(dict(source_id=src, target_id=dst, source=by_id[src]["band"], target=by_id[dst]["band"],
                         source_year=start_year(src), target_year=start_year(dst), evidence=c["source"], kind=c["kind"],
                         direction_by=how, wording=w, cue=c["cue"], article=c.get("article", ""), article_kind=c.get("article_kind", ""),
                         section=c.get("section", ""),
                         url=c["url"], snippet=c["snippet"]))
    cd = pd.DataFrame(rows).drop_duplicates(["source_id", "target_id", "evidence", "kind", "snippet"]) if rows else pd.DataFrame()
    # contemporaries stated in both directions by different sentences stay as stated; a pair whose only support
    # contradicts itself inside one sentence is marked ambiguous
    cd.to_csv(lab / "influence_candidates.csv", index=False, quoting=csv.QUOTE_MINIMAL)
    if len(cd):
        ok = cd[cd["direction_by"] != "ambiguous"]
        rank = {"influence": 0, "name": 0, "cover": 1, "comparison": 2}
        ok = ok.assign(_r=ok["kind"].map(rank)).sort_values("_r")
        edges = (ok.groupby(["source_id", "target_id"], sort=False)
                 .agg(source=("source", "first"), target=("target", "first"), source_year=("source_year", "first"),
                      target_year=("target_year", "first"), n_statements=("snippet", "nunique"),
                      kinds=("kind", lambda s: "+".join(sorted(set(s)))), best_kind=("kind", "first"),
                      evidence=("evidence", lambda s: "+".join(sorted(set(s)))),
                      url=("url", lambda s: next((u for u in s if u), "")), snippet=("snippet", "first"))
                 .reset_index())
        edges["strong"] = edges["best_kind"].isin(["influence", "name", "cover"])
        edges.to_csv(lab / "influence_edges.csv", index=False)
    else:
        edges = cd
    with open(lab / "mentions_outside.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "name", "count", "named_by"])
        for (s, n), k in outside.most_common():
            w.writerow([s, n, k, "; ".join(sorted(outside_by[(s, n)]))])
    print(f"articles read {n_articles} {dict(n_by_kind)}; statements {len(cd)}; ordered pairs {len(edges)} "
          f"(strong {int(edges['strong'].sum()) if len(edges) else 0}); "
          f"by evidence {dict(Counter(cd['evidence'])) if len(cd) else {}}; by kind {dict(Counter(cd['kind'])) if len(cd) else {}}; "
          f"direction {dict(Counter(cd['direction_by'])) if len(cd) else {}}; "
          f"left out of album and song articles (source later than target, or self-contradicting) {n_late}")
    if len(edges):
        st = edges[edges["strong"]]
        print("most-cited sources:", st.groupby("source").size().sort_values(ascending=False).head(25).to_dict())
        print("targets with most documented influences:", st.groupby("target").size().sort_values(ascending=False).head(10).to_dict())
    print("EXTRACT-DONE")


if __name__ == "__main__":
    main()
