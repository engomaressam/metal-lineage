# 5. Documented influences

The model needs examples of real influence to learn from and to be tested against. They are collected from public
sources only, and every one keeps its citation.

## Step 1: who is this band?

A name is not an identity. The data set has three bands called Wolf, two called Pentagram, a 1968 Coven and a 1980s
Coven. Each band is therefore matched to a MusicBrainz artist in two passes:

1. **Search by name**, scoring each candidate on the name (and its aliases), whether it is a group, whether it
   started before the band's earliest release in the data set, and whether its tags are metal or rock.
2. **Verify by discography.** The release titles held in the data set are compared with the discographies of the
   best candidates. The candidate whose discography contains the most of them is the band. A match with no shared
   title is flagged as unverified.

From MusicBrainz come the country, the start year, the tags, the full discography with first-release dates, and the
links to Wikidata and other databases. From Wikidata come the English Wikipedia article and a few structured facts.

| | Bands |
|---|---|
| In the data set | 1,248 |
| Matched to MusicBrainz | 1,207 |
| With a Wikidata item | 815 |
| With an English Wikipedia article | 676 |

About half the bands have no Wikipedia article: the obscure 1980s bands are exactly the ones nobody has written
about, which is where proposed influences are most interesting.

## Step 2: what do the sources say?

Three kinds of evidence are collected.

| Source | What counts | Example |
|---|---|---|
| Wikidata | The property "influenced by" (P737) on the band's item | Motörhead: influenced by Led Zeppelin |
| Wikipedia | A sentence in the band's article, or in the article of one of its albums or songs, that states an influence and names another band of the data set | "Their main influences were Black Sabbath, Judas Priest, Blue Cheer, Blue Öyster Cult and Alice Cooper." (Saint Vitus) |
| Cover versions | A cover in the band's own releases, or one reported in its article | Metallica recording Diamond Head's "Am I Evil?" |

Statements are sorted into four kinds: **influence** (said outright), **name** (the band took its name from the
other's song or album, as Electric Wizard did from two Black Sabbath songs), **cover**, and **comparison** ("often
compared to", "reminiscent of"). Comparisons are kept apart as weak evidence: a critic's comparison says two bands
sound alike, not that one learned from the other.

### Reading a sentence

The extraction is rule-based, so that every label can be traced to its sentence.

- **Cue.** The sentence must contain an influence phrase: "influenced by", "cites ... as an influence", "drew
  inspiration from", "took their name from", "a cover of", and about sixty more.
- **Who is named.** Bands are recognised by their links in the article; a band without a link counts only when its
  name has two words or more ("Black Sabbath" yes, "Rush" or "Stone" no, since those are also ordinary words).
- **Distance.** A named band must stand close to the cue, or continue a list that starts close to it ("influenced by
  A, B, C and D").
- **Negation.** "Quorthon denied being influenced by them" is not an influence.
- **Which way.** Passive wording ("has been cited as an influence by ...") and wording about the article's own band
  ("acts influenced by Venom") point outward. In a legacy section, "X was inspired by this band and others" makes X the
  one influenced.

### Direction

An influence runs from the band that recorded first to the band that recorded later. The wording of the sentence
decides the direction only for contemporaries, whose first releases are within two years of each other. A sentence
that contradicts itself is settled by its section (a legacy section points outward), or dropped.

### Album and song articles

A band's own article is mostly about the band. The articles about its albums and songs (12,041 of them, taken from
the public Wikipedia database dump in one pass) are different: many of their sentences are about somebody else, such
as a list of artists who covered the song, a reviewer, or a tour partner. A first run with the band-article rules was
checked by hand and only about two thirds of its statements were right. These articles therefore get stricter rules:

- **Position decides the roles.** "A covered the song" makes A the one influenced by the article's band; "a cover of
  A's ..." makes A the influence, on the article's band or on the band named just before the phrase. A band named
  before "influenced by" or "similar to" is not taken as the influence.
- **The direction is never turned by time order.** A late-career album shaped by younger artists is a true
  statement, but it is not lineage: a statement whose source started more than two years after its target is left
  out instead of being reversed.
- **A link must point at the band.** A link to "Animals (Pink Floyd album)" or to the ordinary word behind a band
  name ("Neurosis", "Riff") is not a mention of the band.

Two further hand checks of these statements (48 and 18 at random) found about nine in ten right, the same level as
the band articles. The errors that remain are a sentence about a third party and a band name inside a longer title.

## What came out

| | |
|---|---|
| Articles read | 12,701 (690 about bands, 7,004 about albums, 5,007 about songs) |
| Statements found | 2,734 |
| Ordered pairs | 1,795 |
| ... with strong evidence (influence, name or cover) | 1,565 |
| By source | Wikipedia 2,493 statements, Wikidata 152, covers in the data set 89 |
| By kind | influence 1,420, cover version 860, comparison 430, name 24 |

The table is the December update of 10 December 2026; the two paragraphs below are from the first run.

The band articles alone gave 1,185 pairs; the album and song articles added about half as many again, mostly cover
versions and "inspired by" statements about single records.

The bands named most often as an influence: Black Sabbath (73 bands), Judas Priest (69), The Beatles (54),
Iron Maiden (47), Led Zeppelin (44), Motörhead (37), David Bowie (35), Bob Dylan (34), Deep Purple (31), Queen (29),
Scorpions (29), Pink Floyd (28).

## How good are the labels?

A random sample of 48 statements from band articles was read by hand. Of the 44 with strong evidence, 40 were right. The four errors:

- two came from one wrongly identified band (a namesake), which is why the discography check was added;
- one attributed a singer's own influences to his band;
- one named a band that the sentence did not present as influenced.

Of the four weak "comparison" statements in the sample, only one was usable (one was backwards, two were not about
influence at all), which confirms keeping comparisons out of the training labels.

Two limits matter more than these errors. **The labels are incomplete:** no article lists every influence, and half
the bands have no article. And **they favour the famous:** Black Sabbath is named by 60 bands partly because it
influenced them and partly because it is the name everyone reaches for. Both are handled in the evaluation
([6. Model and evaluation](06-model-and-evaluation.md)).

## Other knowledge about the bands

More was collected than the model trains on. None of it is used as a label; it serves as an independent check and
as reference material.

| Source | What | Size |
|---|---|---|
| ListenBrainz, Deezer | Bands that listeners and catalogues treat as similar | 30,478 pairs inside the data set |
| Last.fm | Similar artists with a match strength, tags, listener counts | 37,560 pairs inside the data set; 1,244 of 1,248 bands found |
| MusicBrainz line-ups | Who played in each band, with years | 4,936 musicians; 610 pairs of bands share one |
| Discogs data files | Line-ups, name variants, and the styles of each band's releases | 1,124 bands joined, 857 confirmed by a shared title; 976 pairs share a member |

The similar-artist lists answer a simple question about the measurements: do bands that listeners treat as similar
come out close in the audio analysis? They do; the numbers are on the model page. Shared members matter for a
different reason: two bands with the same guitarist sound alike without either having influenced the other.

## The genres' own histories

Fifty Wikipedia genre articles (heavy metal, doom, thrash, speed, power, black, death, progressive, and the rock
styles before them) were read for their stated origins: stylistic origins, time and place, derivative styles, and
which bands of the data set the article names when it talks about pioneers. This is the yardstick for
[7. Style origins](07-style-origins.md).
