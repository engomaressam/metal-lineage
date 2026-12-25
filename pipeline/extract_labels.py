#!/usr/bin/env python3
"""Turn public statements into labelled influence pairs between bands of the catalog.

Sources, each kept with its citation:
  wikidata   the "influenced by" property (P737) of a band's Wikidata item
  wikipedia  sentences of a band's English Wikipedia article that state an influence and name another band
  cover      a cover version in the band's own releases (the title names the covered band)

Kinds of statement: "influence" (said outright), "name" (the band took its name from the other's song or album),
"cover" (recorded the other band's song), "comparison" (critics compare the two: weaker, kept apart).

Direction: the wording decides, and the years confirm it. An influence runs from the band that recorded first to the
band that recorded later, so a statement whose source started more than two years after its target is misread, or true
but no lineage: it is left out. Until December 2026 the years turned such statements of band articles round, which made
wrong links out of misread sentences. Between contemporaries (first releases within two years of each other) the wording
stands alone; pairs that stay ambiguous are kept apart.

Sentences read by hand overrule both: statements_by_hand.csv lists the false ones and those the rules would lose.

Usage: extract_labels.py <catalog dir> <labels dir> [statements_by_hand.csv] [--out <folder>]
Writes: influence_candidates.csv (every statement), influence_edges.csv (one row per ordered pair), mentions_outside.csv,
        statements_against_years.csv (what the years left out: read it, and add the right ones to the hand list)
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
    (r"(?:cite[sd]?|citing|name[sd]?|list(?:s|ed|ing)?|mention(?:s|ed|ing)?|acknowledge[sd]?)\s+(?:\w+\s){0,2}influences by\b", "influence"),
    (r"draw(?:s|ing|n)?\s+(?:\w+\s){0,3}(?:influences?|inspiration)\s+from", "influence"), (r"drew\s+(?:\w+\s){0,3}(?:influences?|inspiration)\s+from", "influence"),
    (r"(?:musical|main|primary|biggest|major|early|earliest|key|chief|prime|principal)\s+(?:musical\s+)?(?:influences?|inspirations?)", "influence"),
    (r"indebted to", "influence"), (r"taking cues from", "influence"), (r"borrow(?:s|ed|ing)? from", "influence"),
    (r"grew up listening to", "influence"), (r"(?:big|huge|great|avid|long-?time)\s+fans? of", "influence"), (r"worship", "influence"),
    (r"took (?:their|its|his|her|the) name from", "name"), (r"named (?:after|for)", "name"),
    (r"name (?:comes|came|is taken|was taken|derives|derived|is derived) from", "name"),
    (r"tribute (?:album |song |band |act )?to\b", "cover"),
    (r"cover versions? of", "cover"), (r"covers of (?:songs|tracks|material|classics)", "cover"),
    # not "featured on the cover of" a magazine
    (r"(?:a|an|this|with|their|his|her|its|two|three|four|five|several|some|many|include[sd]?|including|featur\w+|record\w+|perform\w+|play\w+|releas\w+)\s+(?:(?!on\s)\w+\s){0,2}covers? of", "cover"),
    (r"covered (?:the song|the track|songs|tracks|\"|a song)", "cover"),
    (r"in the vein of", "comparison"), (r"compar(?:ed|isons?|able) (?:to|with)", "comparison"), (r"reminiscent of", "comparison"),
    (r"in the style of", "comparison"), (r"similar (?:in style |in sound )?to", "comparison"), (r"sounds? like", "comparison"),
]
# the article's band is the influence
OUT_CUES = [
    (r"influence (?:on|upon|for|to)\b", "influence"),
    (r"influenced (?:bands|artists|acts|groups|many|numerous|countless|several|a generation|generations|the likes|later|subsequent|other|such|a number|a host)", "influence"),
    (r"(?:has|have|had|is|are|was|were)\s+(?:been\s+|often\s+|frequently\s+|widely\s+|also\s+|since\s+){0,3}(?:cited|named|credited|listed|acknowledged|mentioned|regarded|seen)\b[^.;]{0,80}?\b(?:influences?|inspirations?)", "influence"),
    (r"(?:cited|named|credited|listed|acknowledged)\s+(?!influences\b)(?:\w+\s){0,2}by\b", "influence"),
    (r"(?:have|has) cited (?:the band|them|the album|the group|it)\b", "influence"),
    (r"(?:has|have) (?:since )?been covered by", "cover"), (r"covered by", "cover"),
    (r"paved the way", "influence"), (r"went on to influence", "influence"), (r"would (?:later |go on to )?influence", "influence"),
    (r"influential (?:on|to|for)\b", "influence"), (r"(?:acts|bands|artists|groups) influenced by", "influence"),
    (r"inspired (?:bands|artists|acts|groups|many|numerous|countless|the likes|later|a generation)", "influence"),
]
# every cue begins at the beginning of a word: "covered by" is not in "discovered by", nor "tribute to" in "contribute to"
IN_RX = [(re.compile(r"(?<!\w)(?:" + p + ")", re.I), k) for p, k in IN_CUES]
OUT_RX = [(re.compile(r"(?<!\w)(?:" + p + ")", re.I), k) for p, k in OUT_CUES]
# "they have cited A and B as influences" (active) against "they have been cited as an influence by A and B"
ACTIVE = re.compile(r"(?:has|have|had)\s+(?:(?:often|frequently|widely|also|since)\s+){0,3}(?:cited|named|credited|listed|acknowledged|mentioned|regarded|seen)\b", re.I)
SAID = re.compile(r"\b(?:cit(?:e[sd]?|ing)|nam(?:e[sd]?|ing)|list(?:s|ed|ing)?|credit(?:s|ed|ing)?|mention(?:s|ed|ing)?|acknowledge[sd]?|regarded|seen)\b(.*)$", re.I)
# the article's own band, not "inspired by the band Venom"
THE_BAND = re.compile(r"\s*(?:(?:them|it)\b|(?:the|this) (?:band|group)\b(?!\s+(?-i:[A-Z])))", re.I)
# what may stand between two bands of one list: commas, "and", and names that are not in the data set
BETWEEN = re.compile(r"(?:\s*\([^)]*\))?\s*(?:,|;|&|\band\b)(?:[\s,;&]|\band\b|\bthe\b|\([^)]*\)"
                     r"|(?<![\w.'\u2019/-])(?:\d|[^\W\d_a-z])[\w.'\u2019/-]*(?![\w.'\u2019/-]))*")
LINK = re.compile(r"\[\[([^\]\[|#]+)(?:#[^\]\[|]*)?(?:\|([^\]\[]*))?\]\]")
SECTION = re.compile(r"^(={2,4})\s*(.*?)\s*\1\s*$", re.M)
SPLIT = re.compile(r"(?<=[.!?][\"')\]])\s+(?=[A-Z\[\"(])|(?<=[.!?])\s+(?=[A-Z\[\"(])")
NEG = re.compile(r"\b(?:denie[sd]|deny|denying|not|never|no longer|nor|rather than|without being|rejects?|rejected|dismiss(?:ed|es)?)\b[^.;,]*$|n't\b[^.;,]*$", re.I)
PRONOUN_OBJ = re.compile(r"\b(?:cit\w+|nam\w+|credit\w+|list\w+|mention\w+|acknowledg\w+)\s+(?:them|it|(?:the|this) (?:band|group|album|song|track|record)"
                         r"(?!\s+(?:[\"\u201c]|(?-i:[A-Z]))))\b", re.I)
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
    # two words, and more often a title or part of a longer name: "Heaven and Hell" the album, "Bow Wow Wow", the film "Mad Max"
    "heaven and hell", "bow wow", "black hole", "mad max", "the ring", "after dark", "now or never", "the almighty", "black rose",
    "dead end", "the heat",
    # films, books, songs, places and people: "2001: A Space Odyssey", the US Air Force, "Wanted Dead or Alive", the critic Robert Palmer
    "space odyssey", "snow white", "first blood", "holy grail", "grim reaper", "ice age", "quo vadis", "call of the wild", "bleak house",
    "dead calm", "dead horse", "dead or alive", "danger zone", "borrowed time", "blood money", "memento mori", "high tide", "mother earth",
    "air force", "tower hill", "santa lucia", "cutty sark", "black hawk", "black knight", "black mask", "black steel", "dark lord", "dark age",
    "robert palmer", "marquis de sade", "max planck", "rigor mortis", "toxic shock", "magic circle", "inner strength", "future tense",
    "no return", "world below", "the order", "the beyond", "the skull", "the last things", "the unjust", "eternal champion",
}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)).strip()


def song(title):
    """A track title without its notes: "Wizard's Vengeance (Legend Cover)" -> "wizard s vengeance"."""
    t = str(title or "")
    return norm(re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", " ", t)) or norm(t)


WORD = re.compile(r"[^\W_]+|&")
QUOTES = ('"', "\u201c", "\u201d")
ITALIC = re.compile(r"(?<!')'{2}(?!')([^'\n]{2,80}?)(?<!')'{2}(?!')|(?<!')'{5}(?!')([^'\n]{2,80}?)'{5}")
SMALL = {"the", "of", "and", "in", "a", "an", "to", "for", "with", "on", "at", "or", "by", "from", "n", "s", "t"}


def bare_names(plain, by_first, alone=False):
    """Band names that stand in a sentence without a link: (start, end, name). They must be written as names, "the Police"
    and not "the police", "No Doubt" and not "no doubt". by_first: first word -> names as lists of words, the longest first.
    alone: for short names, which must not be a piece of a longer name ("Death Angel", "Kiss Alive") or of a title in quotes."""
    words = [(m.start(), m.end(), m.group(0)[0]) for m in WORD.finditer(plain)]
    low = [norm(plain[a:b]) for a, b, _ in words]
    found, i = [], 0
    while i < len(words):
        for name in by_first.get(low[i], ()):
            n = len(name)
            if low[i:i + n] == name and all(w in SMALL or not c.islower() for (_, _, c), w in zip(words[i:i + n], name)):
                a, b = words[i][0], words[i + n - 1][1]
                if alone:
                    j = i + n                            # the word behind, over "for", "of" and "the": "Bullet for My Valentine"
                    while j < len(words) and low[j] in ("for", "of", "the") and plain[words[j - 1][1]:words[j][0]] == " ":
                        j += 1
                    before = i > 1 and plain[words[i - 1][1]:a].strip() in ("", "-", "/", "'", "\u2019") and words[i - 1][2].isupper()
                    behind = j < len(words) and plain[words[j - 1][1]:words[j][0]].strip() in ("", "-", "/") and words[j][2].isupper()
                    if before or behind or plain[a:a + 1].islower() or plain[a - 1:a] in QUOTES or plain[b:b + 1] in QUOTES:
                        continue
                found.append((a, b, " ".join(name)))
                i += n - 1
                break
        i += 1
    return found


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
    args = sys.argv[1:]
    out = None
    if "--out" in args:
        i = args.index("--out")
        out = Path(args[i + 1])
        out.mkdir(parents=True, exist_ok=True)
        del args[i:i + 2]
    cat, lab = Path(args[0]), Path(args[1])
    out = out or lab
    hand_csv = Path(args[2]) if len(args) > 2 else lab / "statements_by_hand.csv"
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
            if base != name:
                # "Doro (musician)" is ours, whose article is called "Doro Pesch"; "Sacrifice (band)" is a namesake when
                # our Sacrifice has no article at all
                return title_to.get(n) or {i for i in name_to.get(n, ()) if by_id[i]["enwiki"]}
            # "Druid" links to the page about druids when our Druid has no article
            return title_to.get(n) or ({i for i in name_to.get(n, ()) if by_id[i]["enwiki"]} if n not in GENERIC else set())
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
    # Names without a link. Names of two words or more ("Black Sabbath") are trusted everywhere; shorter ones, and names that
    # are ordinary words ("Stone", "Rush"), only in three cases (Wikipedia links a band once in an article, not every time):
    #   1. Wikipedia's article under exactly this word is the band: "Metallica", but not "Rush (band)"
    #   2. this article links the band somewhere else
    #   3. the name stands in a list right beside a band already recognised
    def table(names):
        """first word -> names as lists of words, the longest first"""
        t = defaultdict(list)
        for n in sorted(names, key=lambda n: (-len(n), n)):
            if n:
                t[n.split()[0]].append(n.split())
        return t

    def one_band(n):
        """The band meant by a short name: the only one of that name, or the only one of them that has an article."""
        ids = name_to.get(n, set()) | title_to.get(n, set())
        if len(ids) > 1:
            ids = {i for i in ids if by_id[i]["enwiki"]}
        return ids if len(ids) == 1 else set()

    long_names = {n for n in name_to if n not in GENERIC and len(n) >= 7 and " " in n}
    by_first = table(long_names)
    primary = {norm(r.enwiki): {r.band_id} for r in ents.itertuples()
               if r.enwiki and "(" not in r.enwiki and len(norm(r.enwiki)) >= 5 and norm(r.enwiki) not in long_names | GENERIC}
    short = {n: one_band(n) for n in name_to if n not in long_names and len(n) >= 2}
    short = {n: ids for n, ids in short.items() if ids}
    short_first = table(short)
    routes = Counter()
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
            owners = title_full.get(norm(page.get("band_title", "")), set())
            if not owners:
                continue                                 # its band has another article since (identity_fixes.csv)
            bid = page["band_id"] if page.get("band_id") in owners else max(
                owners, key=lambda i: (pd.to_numeric(by_id[i].get("mb_titles_matched", ""), errors="coerce") or 0, i))
            r = SimpleNamespace(band_id=bid, band=by_id[bid]["band"])
            akind = page.get("kind", "release")
        n_articles += 1
        n_by_kind[akind] += 1
        url = "https://en.wikipedia.org/wiki/" + page["title"].replace(" ", "_")
        own = {norm(r.band), norm(re.sub(r"\s*\([^)]*\)$", "", page["title"]))}
        titles = {norm(x or y) for x, y in ITALIC.findall(page["wikitext"])}      # "Overkill" the album, not the band
        here, linked = dict(primary), set()
        for m in LINK.finditer(page["wikitext"]):
            ids = resolve(m.group(1).strip(), True)
            if len(ids) == 1:
                for n in {norm(re.sub(r"\s*\([^)]*\)$", "", m.group(1))), norm(m.group(2)), *(norm(by_id[i][c]) for i in ids for c in ("band", "mb_name"))}:
                    if n and n not in long_names and ids <= name_to.get(n, set()) | title_to.get(n, set()):
                        here[n] = ids
                        linked.add(n)
        here = {n: ids for n, ids in here.items() if n not in titles and n not in own}
        here_first = table(here)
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
                for a, b_, n in bare_names(plain, by_first):
                    if not any(abs(a - m_[0]) < 12 or m_[0] < b_ and a < m_[1] for m_ in ment):
                        ment.append((a, b_, name_to.get(n, set())))

                def free(a, b_):
                    return not any(a < m_[1] and m_[0] < b_ for m_ in ment)

                def other(a, n):
                    """ "the Killers" are not our Killers"""
                    return bool(re.search(r"\b[Tt]he $", plain[:a])) and "the " + n not in name_to and "the " + n not in title_to

                for a, b_, n in bare_names(plain, here_first, alone=True):
                    if free(a, b_) and (n in linked or not other(a, n)):
                        ment.append((a, b_, here[n]))
                        routes["linked elsewhere" if n in linked else "article of that name"] += 1
                if ment:
                    known = list(ment)
                    for a, b_, n in bare_names(plain, short_first, alone=True):
                        if not free(a, b_) or n in titles or n in own or other(a, n) or plain[b_:b_ + 1] in ("'", "\u2019"):
                            continue                     # "Destiny's Child"
                        if any(BETWEEN.fullmatch(plain[m_[1]:a]) if m_[1] <= a else BETWEEN.fullmatch(plain[b_:m_[0]]) for m_ in known):
                            ment.append((a, b_, short[n]))
                            routes["in a list"] += 1
                ment = [(a, b_, {i for i in ids if i != r.band_id}) for a, b_, ids in sorted(ment, key=lambda x: x[0])]
                ment = [m_ for m_ in ment if m_[2]]
                if not ment:
                    continue
                low_plain = plain.lower()
                legacy = bool(SEC_OUT.search(sec))
                rel = akind != "band"
                toks = norm(r.band).split()
                own_short = own | ({toks[-1]} if len(toks) > 1 and len(toks[-1]) >= 5 else set())
                own_any = own | ({toks[-1]} if len(toks) > 1 and len(toks[-1]) >= 4 else set())

                def chained(acc):
                    """The rest of a list ("A, B, C and D") after the bands already accepted."""
                    if acc:
                        last = max(m_[1] for m_ in acc)
                        for m_ in ment:
                            if m_[0] > last and m_[0] - last <= 60:
                                acc.append(m_)
                                last = m_[1]
                    return acc

                def together(c0):
                    """The bands of the list that ends before a cue, the last one first: "A, B and C have covered the song"."""
                    got = []
                    # "their Abba-esque EP" names nobody who plays
                    for m_ in sorted((m_ for m_ in ment if m_[0] < c0 and not re.match(r"-\w", plain[m_[1]:m_[1] + 2])), key=lambda m_: -m_[0]):
                        if not got and m_[0] < c0 - 120:
                            break
                        if got and m_[1] > got[-1][0]:
                            continue                     # the same words once more
                        if got and not BETWEEN.fullmatch(plain[m_[1]:got[-1][0]]):
                            break
                        got.append(m_)
                    return got if len(got) > 1 and re.search(r"\b(?:and|both|among)\b|&", plain[got[-1][0]:c0]) else got[:1]

                for c0, c1, way, kind, ctext in cs:
                    # "denied being influenced by", "not influenced by": no statement
                    if NEG.search(low_plain[max(0, c0 - 45):c0]):
                        continue
                    # "acts influenced by <this band>", "citing them as an influence": the wording points outward
                    after_raw = low_plain[c1:c1 + 45]
                    after = norm(after_raw)
                    own_after = any(o and after.startswith(o) for o in own)
                    if not own_after and re.match(r"\s*(?:the\s+)?[A-Z]", plain[c1:c1 + 8]) and not any(c1 <= m_[0] <= c1 + 6 for m_ in ment):
                        # "inspired by the Spoonful's performance"
                        own_after = any(o and re.match(rf"(?:the )?{re.escape(o)}\b", after) for o in own_short)
                    if own_after and re.search(r"\bof$", ctext) and re.match(r"(?:\w+ ){1,5}?(?:were|are|include[sd]?)\b", after):
                        own_after = False                # "prime influences of <this band> were A, B and C"
                    if own_after and re.match(r"(?:\w+ ){1,4}s (?:old|former|previous|earlier|first|other) (?:band|group)\b", after):
                        own_after = False                # "reminiscent of Osbourne's old band, Black Sabbath"
                    # what is cited: the words between the verb and "as an influence", or the rest of the sentence
                    said = SAID.search(ctext)
                    said = said.group(1) if said else ""
                    cut = re.search(r"\b(?:as|among)\b", said, re.I)
                    said = " " + norm(said[:cut.start()] if cut else said + " " + after_raw) + " "
                    own_said = bool(PRONOUN_OBJ.search(ctext)) or (bool(cut) and any(o and f" {o} " in said and f" {o} s " not in said for o in own_any))
                    flipped = False
                    if way == "in" and (own_after or own_said or THE_BAND.match(plain[c1:c1 + 40])):
                        way = "out"
                    elif way == "out" and OBJ_CUE.match(ctext) and (any(o and after.startswith(o) for o in own_short)
                                                                    or THE_BAND.match(plain[c1:c1 + 40]) or re.match(r"\s*(?:him|her)\b", after_raw)) \
                            and not (rel and PRONOUN_OBJ.search(plain[max(0, c0 - 60):c0])):
                        way, flipped = "in", True        # "a major influence on <this band>": the bands named are the influences
                    # "they have cited A and B": who is cited stands after the verb, who cites before it, unless the one
                    # cited is this article's band ("A and B have cited them", "have acknowledged the influence of <this band>")
                    active = (way == "out" and bool(ACTIVE.match(ctext)) and not own_said
                              and not any(o and f" {o} " in said for o in own_any))
                    if rel and ctext == "tribute to":
                        if way == "out":
                            continue                     # "a tribute to the band's live sound engineer"
                        kind = "influence"               # a song written in homage; "A Tribute to ..." is the title of a compilation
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
                            nb = [m_[2] for m_ in together(c0)] if before else []      # the nearest band named before the cue, with its list
                            near = [m_ for m_ in follow if m_[0] <= c1 + 80]
                            told = low_plain[c1:follow[0][0]] if follow else ""
                            by_them = obj_own and not nb and (                   # "a cover of the song was recorded by A", "covers of it include A's"
                                re.search(r"\b(?:was|were|recorded|performed|released|made|done|sung|played|produced|contributed)\b[^.;]{0,60}\bby\b", told)
                                or re.search(r"\b(?:including|include[sd]?|such as)\b", told) or (c0 <= 12 and re.search(r"\bby\b", told)))
                            if way == "out" or by_them:                        # "covered by A and B"
                                pairs = [(me, m_[2]) for m_ in follow]
                            elif nb and (obj_own or not near):                 # "A covered the song", "A's cover of it"
                                pairs = [(me, ids) for ids in nb]
                            elif near:                                         # "a cover of A's ...", by this band or by the one named before
                                if nb and near[0][0] > c1 + 40:
                                    continue                                   # two other bands and no clear object: leave it
                                pairs = [(m_[2], ids) for m_ in follow for ids in nb or [me]]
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
                            acc = before + follow if SAID.search(ctext) else follow
                        for a, b_, ids in acc:
                            for other in ids:
                                cands.append(dict(base, a=other, b=r.band_id, wording="in" if active and a >= c0 else way))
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
                    if way == "out" and own_said:
                        acc = [m_ for m_ in acc if not c0 <= m_[0] < c1]     # "A cited them and B as influences": B is cited too
                    if not acc:
                        continue
                    for a, b_, ids in acc:
                        for other in ids:
                            cands.append(dict(a=other, b=r.band_id, source="wikipedia", kind=kind, cue=ctext.lower()[:60],
                                              wording="in" if active and a >= c0 else way,
                                              snippet=plain.strip()[:420], url=url, article=page["title"], section=sec, article_kind=akind))

    # ---- cover versions in the band's own releases ------------------------------------------------------------
    if (cat / "tracks.parquet").exists():
        tr = pd.read_parquet(cat / "tracks.parquet", columns=["band_id", "band", "title", "cover_of", "is_cover", "selected", "album", "year"])
        cv = tr[tr["is_cover"] & tr["selected"]].drop_duplicates(["band_id", "title"])
        own_songs = {b: set(g.map(song)) for b, g in tr["title"].groupby(tr["band_id"])}
    else:
        cv = pd.DataFrame(columns=["band_id", "band", "title", "cover_of", "album", "year"])
        own_songs = {}
    for r in cv.itertuples():
        if r.band_id not in by_id:
            continue
        ids = name_to.get(norm(r.cover_of), set())
        if len(ids) > 1:                                 # two bands called Legend: the one that has the song is meant
            ids = {i for i in ids if song(r.title) in own_songs.get(i, ())} or ids
        if not ids:
            outside[("cover", r.cover_of)] += 1
            outside_by[("cover", r.cover_of)].add(r.band)
        for s in ids:
            if s != r.band_id:
                cands.append(dict(a=s, b=r.band_id, source="cover", kind="cover", cue="recorded a cover", wording="in",
                                  snippet=f"{r.band} recorded \"{r.title}\" ({r.album}, {r.year})", url="", article="", section=""))

    # ---- sentences read by hand -----------------------------------------------------------------------------
    hand = defaultdict(list)
    if hand_csv and hand_csv.exists():
        for h in csv.DictReader(open(hand_csv, encoding="utf-8")):
            hand[(norm(h["article"]), frozenset((norm(h["source"]), norm(h["target"]))))].append(dict(h, used=0))

    def by_hand(c):
        pair = frozenset((norm(by_id[c["a"]]["band"]), norm(by_id[c["b"]]["band"])))
        for h in hand.get((norm(c.get("article", "")), pair), []):
            if h["words"].lower() in c["snippet"].lower():
                h["used"] += 1
                return h
        return None

    # ---- direction ------------------------------------------------------------------------------------------
    rows, against = [], []
    # a sentence that names the same band with both wordings contradicts itself: the section decides, or nobody does
    seen = defaultdict(set)
    for c in cands:
        seen[(c.get("article", ""), c["snippet"], c["a"])].add(c["wording"])
    n_late = n_against = n_dropped = 0

    def against_row(src, dst, c, w):
        return [by_id[src]["band"], start_year(src), by_id[dst]["band"], start_year(dst), c["source"], c["kind"], w, c["cue"],
                c.get("article", ""), c.get("article_kind", ""), c.get("section", ""), c["snippet"]]

    for c in cands:
        ya, yb = start_year(c["a"]), start_year(c["b"])       # a = the other band, b = the article's band
        w = c["wording"]
        clash = len(seen[(c.get("article", ""), c["snippet"], c["a"])]) > 1
        h = by_hand(c)
        if h and h["verdict"] == "drop":
            n_dropped += 1
            continue
        if h:
            src, dst = (c["a"], c["b"]) if norm(by_id[c["a"]]["band"]) == norm(h["source"]) else (c["b"], c["a"])
            c = dict(c, kind=h["kind"] or c["kind"])
            how = "read by hand"
        elif c.get("rel"):
            # album and song articles: the wording decides, and a statement whose source started more than two years
            # after its target is left out (a late-career album shaped by younger artists is true, but not lineage)
            src, dst = (c["a"], c["b"]) if w == "in" else (c["b"], c["a"])
            ys, yd = (ya, yb) if w == "in" else (yb, ya)
            if clash or (ys is not None and yd is not None and ys > yd + 2):
                n_late += 1
                against.append(against_row(src, dst, c, w))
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
        else:
            src, dst = (c["a"], c["b"]) if w == "in" else (c["b"], c["a"])
            how = "wording and years"
            if (w == "in") != (ya < yb):
                n_against += 1
                against.append(against_row(src, dst, c, w))
                continue
        rows.append(dict(source_id=src, target_id=dst, source=by_id[src]["band"], target=by_id[dst]["band"],
                         source_year=start_year(src), target_year=start_year(dst), evidence=c["source"], kind=c["kind"],
                         direction_by=how, wording=w, cue=c["cue"], article=c.get("article", ""), article_kind=c.get("article_kind", ""),
                         section=c.get("section", ""),
                         url=c["url"], snippet=c["snippet"]))
    cd = pd.DataFrame(rows).drop_duplicates(["source_id", "target_id", "evidence", "kind", "snippet"]) if rows else pd.DataFrame()
    # contemporaries stated in both directions by different sentences stay as stated; a pair whose only support
    # contradicts itself inside one sentence is marked ambiguous
    cd.to_csv(out / "influence_candidates.csv", index=False, quoting=csv.QUOTE_MINIMAL)
    with open(out / "statements_against_years.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "source_year", "target", "target_year", "evidence", "kind", "wording", "cue", "article", "article_kind", "section", "snippet"])
        w.writerows(sorted({tuple(map(str, x)) for x in against}))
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
        edges.to_csv(out / "influence_edges.csv", index=False)
    else:
        edges = cd
    with open(out / "mentions_outside.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "name", "count", "named_by"])
        for (s, n), k in outside.most_common():
            w.writerow([s, n, k, "; ".join(sorted(outside_by[(s, n)]))])
    print(f"articles read {n_articles} {dict(n_by_kind)}; statements {len(cd)}; ordered pairs {len(edges)} "
          f"(strong {int(edges['strong'].sum()) if len(edges) else 0}); "
          f"by evidence {dict(Counter(cd['evidence'])) if len(cd) else {}}; by kind {dict(Counter(cd['kind'])) if len(cd) else {}}; "
          f"direction {dict(Counter(cd['direction_by'])) if len(cd) else {}}; "
          f"left out of album and song articles (source later than target, or self-contradicting) {n_late}; "
          f"left out of band articles and Wikidata (against the years) {n_against}; dropped by hand {n_dropped}")
    idle = [h for hs in hand.values() for h in hs if not h["used"]]
    if hand:
        print(f"hand list: {sum(len(x) for x in hand.values())} rows, {len(idle)} without a statement",
              [f"{h['source']} -> {h['target']} ({h['article']})" for h in idle][:20])
    if len(edges):
        st = edges[edges["strong"]]
        print("most-cited sources:", st.groupby("source").size().sort_values(ascending=False).head(25).to_dict())
        print("targets with most documented influences:", st.groupby("target").size().sort_values(ascending=False).head(10).to_dict())
    print("names without a link:", dict(routes))
    print("EXTRACT-DONE")


if __name__ == "__main__":
    main()
