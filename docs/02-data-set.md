# 2. The data set

## Size

| | |
|---|---|
| Bands | 1,314 |
| Releases selected for analysis | 5,507 |
| Bands with measured audio | 1,300 |
| Tracks measured | 52,138, from 5,482 releases |
| Tracks separated into instruments | 14,991 |
| First releases span | 1960s to 2020s (most bands start in the 1980s) |
| Bands matched to MusicBrainz | 1,260 (96 %) |
| ... of which on Wikidata | 835 |
| ... of which with an English Wikipedia article | 690 |

*Updated 11 December 2026 with the albums added to the collection since the first run (17 November: 1,248 bands,
4,642 releases, 42,154 tracks, 13,038 of them separated). Recordings that changed since then, for example a better
copy of an album, were analysed again. Their instruments were first separated for at least three tracks of every band,
and by 17 December for the whole planned sample: up to three tracks of a release and at most twelve releases of a
band. The instrument measurements cover 4,625 of the 5,029 studio releases of the metal families (92 %). The rest of
this page describes the first run.*

The data set comes from one private collection, so it reflects one listener's taste: strong on traditional heavy
metal, the New Wave of British Heavy Metal, doom, thrash and power metal, lighter on death metal and on the down-tuned
modern styles. By decade it is even from the 1980s to the 2000s (about a thousand studio releases each) and thinner
before and after. That bias is discussed in [8. Limitations](08-limitations.md).

## What counts as a release

- A release held in more than one edition is analysed **once**.
- **Left out:** live albums, compilations, bonus discs and whole split releases. They repeat material, or sound
  different for reasons that have nothing to do with the band's style (a 1975 band recorded live in 2005).
- **Kept:** studio albums, EPs, singles, demos, and a band's own side of a split release. Early demos matter: a band's
  formative sound is often clearest there.
- **Cover versions** are recognised by their title and kept out of the band's own profile. They are used as labels
  instead (a band that records a Black Sabbath song has told us something).
- Bands that share a name (there are three bands called Wolf, two called Pentagram, and so on) are separate entities,
  told apart by country and era through MusicBrainz.
- About 150 non-metal artists are kept as **background**: a model that calls ABBA an influence on Slayer has learned
  nothing, and the background makes that visible. They are measured exactly like the metal bands, instruments
  included; leaving their instruments out at first distorted the model (see [6. Model and evaluation](06-model-and-evaluation.md)).
- A band filed in two places of the collection is analysed as filed, and shown once on the map.
- 26 bands have no readable recording and take no part in the model.

## Which part of a recording is analysed

Analysing every second of every track would cost far more than it adds. Two 30-second windows are taken from each
track:

- **Window 1** is centred at 30 % of the track: after the intro, where the first riff and verse usually are.
- **Window 2** is centred at 65 %: where the solo and the middle section usually are.

Tracks shorter than 40 seconds (intros, interludes) are skipped. A release held as one continuous recording is cut
into evenly spaced pseudo-tracks and treated the same way.

For instrument separation, which is the expensive step, a sample is taken: up to three tracks per release (spread
over the running order, skipping intros and covers), from up to twelve releases per band with the six earliest always
included. From each of those tracks the middle 20 seconds of both windows are separated. A background artist gets six
tracks.

## Years

The year of a release is the year in the collection, corrected by MusicBrainz: when a release group with the same
title exists there, the earlier of the two years is used (collections often carry the year of a reissue). A band's
first year is the earliest release known to MusicBrainz or held in the data set, whichever is earlier. These years
decide who can have influenced whom.
