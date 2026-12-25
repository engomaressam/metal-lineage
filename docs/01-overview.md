# 1. Overview

## The question

Black Sabbath set down the sound of traditional doom around 1970. When a band from 1984 plays slow, down-tuned,
tritone-heavy riffs under a wailing clean voice, most listeners say "that band was influenced by Black Sabbath".
This project asks whether a computer can make that judgement from the recordings, for every pair of bands in a large
metal data set, and whether it can then point at influences that nobody has written down.

## What goes in

- **Audio:** a data set of about 1,300 bands and 6,400 releases, from the 1960s to the 2020s: metal in all its families
  (heavy, doom, thrash, power, black, progressive), the proto-metal and hard rock that came before, and a small group of
  unrelated artists that serves as a control.
- **Public knowledge:** MusicBrainz for each band's identity, country, dates and discography; Wikidata and the English
  Wikipedia for statements of influence; Wikipedia's genre articles for the written history of each style.

## What comes out

- A profile of every band's sound, overall and per instrument, as numbers that can be compared.
- A graph of **documented** influences, each edge with its source.
- A model that scores any ordered pair (earlier band, later band), tested on bands it never saw.
- A list of **proposed** influences: pairs the model scores highly that no source documents, with the reason
  (riffs, rhythm, vocals, overall sound) and a hand check of a sample.

## The pipeline

```
 catalog ──> excerpts ──> full-mix embeddings ──────────────┐
                 │                                          ├──> band profiles ──> pair features ──> model ──> graph
                 ├──────> full-mix descriptors ─────────────┤        (time-aware)        │
                 └──────> stem separation ──> per-instrument│                            │
                              embeddings and descriptors ───┘                            │
 band identities (MusicBrainz) ──> Wikidata, Wikipedia ──> documented influences ────────┘ (labels and test set)
```

| Stage | What it does | Page |
|---|---|---|
| Data set | Decides which recordings are analysed, and which window of each | [2. The data set](02-data-set.md) |
| Full-mix analysis | Embeddings and about 130 named descriptors per window | [3. Full-mix analysis](03-full-mix-analysis.md) |
| Instruments | Separates drums, bass, guitars and vocals and measures each | [4. Instrument separation](04-instrument-separation.md) |
| Documented influences | Collects the labelled pairs, with sources | [5. Documented influences](05-documented-influences.md) |
| Model | Scores pairs, is evaluated on unseen bands, proposes new links | [6. Model and evaluation](06-model-and-evaluation.md) |
| Style origins | Traces each style back to where it first appears | [7. Style origins](07-style-origins.md) |

Also: [8. Limitations](08-limitations.md), [9. Glossary](09-glossary.md), [10. References](10-references.md).

## Three rules the whole project follows

1. **Time runs forward.** A band can only be influenced by music that existed before its own first release. Every
   comparison is between a band's early sound and what other bands had released by then.
2. **Measured on unseen bands.** No number is reported from bands the model was trained on, and every number sits
   next to a simple baseline.
3. **Only derived numbers leave the analysis.** Features, scores and figures are published. Audio is not.
