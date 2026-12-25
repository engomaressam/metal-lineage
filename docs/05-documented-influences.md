# 5. Documented influences

The model needs examples of real influence to learn from and to be tested against. They are collected from public
sources only, and every one keeps its citation.

## Step 1: who is this band?

A name is not an identity. The data set has three bands called Wolf, two called Pentagram, a 1968 Coven and a 1980s
Coven. Each band is therefore matched to a MusicBrainz artist in three passes:

1. **Search by name**, scoring each candidate on the name (and its aliases), whether it is a group, whether it
   started before the band's earliest release in the data set, and whether its tags are metal or rock.
2. **Verify by discography.** The release titles held in the data set are compared with the discographies of the
   best candidates. The candidate whose discography contains the most of them is the band. A match with no shared
   title is flagged as unverified.
3. **Ask the other way round** (since December 2026). A band whose public name differs from the one in the data set is
   not found by its name, and a better-known namesake may be found in its place. For every band that no title had
   confirmed, MusicBrainz was asked who released these titles, and I read the answers. 61 bands got another artist or
   their first one; 19 lost a wrong one and keep only their name, because the database knows just a namesake. "The Eagles"
   had been matched to a vocal group of the 1950s, the Russian Arkona to a Polish band of the same name.

The country comes from the same record. Where MusicBrainz names only a city or a state, the country is the one that place
belongs to.

From MusicBrainz come the country, the start year, the tags, the full discography with first-release dates, and the
links to Wikidata and other databases. From Wikidata come the English Wikipedia article and a few structured facts.
The two databases do not link everything: 79 more items were found by asking Wikidata who carries the band's MusicBrainz
number, and 15 more articles by looking for the name and reading the first lines.

| | Bands |
|---|---|
| In the data set | 1,305 |
| Matched to MusicBrainz | 1,260 |
| With a Wikidata item | 935 |
| With an English Wikipedia article | 739 |

More than four in ten bands have no Wikipedia article: the obscure 1980s bands are exactly the ones nobody has written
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
- **Who is named.** Bands are recognised by their links in the article. Wikipedia links a band once in an article, not
  every time, so a name without a link counts too: always when it has two words or more ("Black Sabbath"); otherwise only
  when the article of exactly that name is the band ("Metallica", but not "Rush"), when the same article links the band
  somewhere else, or when it stands in a list beside a band already recognised. "Overkill" in italics is an album title.
- **Distance.** A named band must stand close to the cue, or continue a list that starts close to it ("influenced by
  A, B, C and D").
- **Negation.** "Quorthon denied being influenced by them" is not an influence.
- **Which way.** Passive wording ("has been cited as an influence by ...") and wording about the article's own band
  ("acts influenced by Venom") point outward. In a legacy section, "X was inspired by this band and others" makes X the
  one influenced.

### Direction

The wording of the sentence decides who influenced whom, and the years only confirm it. An influence runs from the band
that recorded first to the band that recorded later, so a statement whose source started more than two years after its
target is left out: it is misread, or it is true without being lineage, like a late album shaped by younger artists.

Until December 2026 the years had the last word in the bands' own articles, and turned such a statement round. Reading the
results showed what that did. The article on Rush says that their guitarist took ideas from Andy Summers of The Police:
turned round, that made Rush an influence on The Police. And a misread sentence became a wrong link: Saint Vitus were
"discovered by Black Flag", which had been read as "covered by".

### Album and song articles

A band's own article is mostly about the band. The articles about its albums and songs (14,291 of them, most taken from
the public Wikipedia database dump, the rest from Wikipedia itself) are different: many of their sentences are about
somebody else, such as a list of artists who covered the song, a reviewer, or a tour partner. A first run with the
band-article rules was checked by hand and only about two thirds of its statements were right. These articles therefore
get stricter rules:

- **Position decides the roles.** "A covered the song" makes A the one influenced by the article's band; "a cover of
  A's ..." makes A the influence, on the article's band or on the band named just before the phrase. A band named
  before "influenced by" or "similar to" is not taken as the influence.
- **A tribute counts one way only.** "Written as a tribute to A" is an influence. "A tribute to this band" is usually the
  title of a compilation, and says nothing about who learned from whom.
- **A link must point at the band.** A link to "Animals (Pink Floyd album)" or to the ordinary word behind a band
  name ("Neurosis", "Riff") is not a mention of the band.

## What came out

| | |
|---|---|
| Articles read | 15,030 (739 about bands, 8,098 about albums, 6,193 about songs) |
| Statements found | 2,954 |
| Ordered pairs | 1,836 |
| ... with firm evidence (influence, name or cover) | 1,562 |
| By source | Wikipedia 2,697 statements, Wikidata 147, covers in the data set 110 |
| By kind | influence 1,516, cover version 881, comparison 532, name 25 |

A third of the pairs (604) comes from album and song articles alone, mostly cover versions and "inspired by" statements
about single records. 418 bands have at least one documented influence.

The bands named most often as an influence: Black Sabbath (73 bands), Judas Priest (70), The Beatles (69),
Iron Maiden (46), Led Zeppelin (45), Motörhead (38), Bob Dylan (36), David Bowie (34), Deep Purple (33), Queen (31),
Scorpions (29), Pink Floyd (27).

## How good are the labels?

**By rule alone, 8 in 100 are wrong or of the wrong kind. Those were found by reading, and corrected.** In December 2026 I
read every firm statement that comes from a sentence: 2,285 of them. The rules had 6 in 100 wrong in band articles and 11
in 100 in the articles about albums and songs. The statements that the years contradict were read as well, because some
of them are true and only worded the other way round: 37 of 314 were taken back.

What the rules get wrong is mostly one of these:

- **The sentence is about somebody else.** The article on Persian Risk names Motörhead because their guitarist joined them.
- **The name is not the band.** The "Eternal Champion" in the article on Smoulder is the hero of a series of novels.
- **It points the other way.** Nightwish once played a song of the much younger Battle Beast.
- **It is something else.** Gamma Ray wrote a song in memory of Helloween's late drummer; a critic only compares two bands.

My corrections are kept in a list and applied to every new run. The rules were improved on these same sentences, so on
articles they have never seen they will do somewhat worse than 8 in 100. The version published until December 2026 had more
errors: one in ten of its firm pairs is gone, 26 of them because they point the other way now, and 174 are new.

Two limits matter more than these errors. **The labels are incomplete:** no article lists every influence, and more than
four in ten bands have no article. And **they favour the famous:** Black Sabbath is named by 73 bands partly because it
influenced them and partly because it is the name everyone reaches for. Both are handled in the evaluation
([6. Model and evaluation](06-model-and-evaluation.md)).

## Other knowledge about the bands

More was collected than the model trains on. None of it is used as a label; it serves as an independent check and
as reference material.

| Source | What | Size |
|---|---|---|
| ListenBrainz, Deezer | Bands that listeners and catalogues treat as similar | 31,693 pairs inside the data set |
| Last.fm (read in November 2026) | Similar artists with a match strength, tags, listener counts | 30,701 pairs inside the data set, for the 980 bands whose page is surely their own |
| MusicBrainz line-ups | Who played in each band, with years | 5,210 musicians; 620 pairs of bands share one |
| Discogs data files | Line-ups, name variants, and the styles of each band's releases | 1,172 bands joined, 1,072 confirmed by a shared title; 980 pairs share a member |

The similar-artist lists answer a simple question about the measurements: do bands that listeners treat as similar
come out close in the audio analysis? They do; the numbers are on the model page. Shared members matter for a
different reason: two bands with the same guitarist sound alike without either having influenced the other.

## The genres' own histories

Fifty Wikipedia genre articles (heavy metal, doom, thrash, speed, power, black, death, progressive, and the rock
styles before them) were read for their stated origins: stylistic origins, time and place, derivative styles, and
which bands of the data set the article names when it talks about pioneers. This is the yardstick for
[7. Style origins](07-style-origins.md).
