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
| With a Wikidata item | 811 |
| With an English Wikipedia article | 649 |

About half the bands have no Wikipedia article: the obscure 1980s bands are exactly the ones nobody has written
about, which is where proposed influences are most interesting.

## Step 2: what do the sources say?

Three kinds of evidence are collected.

| Source | What counts | Example |
|---|---|---|
| Wikidata | The property "influenced by" (P737) on the band's item | Motörhead: influenced by Led Zeppelin |
| Wikipedia | A sentence in the band's article that states an influence and names another band of the data set | "Their main influences were Black Sabbath, Judas Priest, Blue Cheer, Blue Öyster Cult and Alice Cooper." (Saint Vitus) |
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

## What came out

First full run (before the discography check of step 1 was added; the numbers will move slightly):

| | |
|---|---|
| Articles read | 669 |
| Statements found | 1,490 |
| Ordered pairs | 1,183 |
| ... with strong evidence (influence, name or cover) | 1,099 |
| By source | Wikipedia 1,301 statements, Wikidata 143, covers in the data set 46 |

The bands named most often as an influence: Judas Priest (64 bands), Black Sabbath (60), Iron Maiden (40),
Led Zeppelin (35), Motörhead (30), Deep Purple (29), The Beatles (28), Scorpions (24), Rush (22), Pink Floyd (21).

## How good are the labels?

A random sample of 48 statements was read by hand. Of the 44 with strong evidence, 40 were right. The four errors:

- two came from one wrongly identified band (a namesake), which is why the discography check was added;
- one attributed a singer's own influences to his band;
- one named a band that the sentence did not present as influenced.

Of the four weak "comparison" statements in the sample, only one was usable (one was backwards, two were not about
influence at all), which confirms keeping comparisons out of the training labels.

Two limits matter more than these errors. **The labels are incomplete:** no article lists every influence, and half
the bands have no article. And **they favour the famous:** Black Sabbath is named by 60 bands partly because it
influenced them and partly because it is the name everyone reaches for. Both are handled in the evaluation
([6. Model and evaluation](06-model-and-evaluation.md)).

## The genres' own histories

Fifty Wikipedia genre articles (heavy metal, doom, thrash, speed, power, black, death, progressive, and the rock
styles before them) were read for their stated origins: stylistic origins, time and place, derivative styles, and
which bands of the data set the article names when it talks about pioneers. This is the yardstick for
[7. Style origins](07-style-origins.md).
