# 2. The data set

## Size

| | |
|---|---|
| Bands | 1,248 |
| Releases selected for analysis | 4,642 |
| First releases span | 1960s to 2020s (most bands start in the 1980s) |
| Bands matched to MusicBrainz | 1,207 (97 %) |
| ... of which on Wikidata | 811 |
| ... of which with an English Wikipedia article | 649 |

The data set comes from one private collection, so it reflects one listener's taste: strong on traditional heavy
metal, the New Wave of British Heavy Metal, doom, thrash and power metal, lighter on death metal and on everything
after 2000. That bias is discussed in [8. Limitations](08-limitations.md).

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
  nothing, and the background makes that visible.

## Which part of a recording is analysed

Analysing every second of every track would cost far more than it adds. Two 30-second windows are taken from each
track:

- **Window 1** is centred at 30 % of the track: after the intro, where the first riff and verse usually are.
- **Window 2** is centred at 65 %: where the solo and the middle section usually are.

Tracks shorter than 40 seconds (intros, interludes) are skipped. A release held as one continuous recording is cut
into evenly spaced pseudo-tracks and treated the same way.

For instrument separation, which is the expensive step, a sample is taken: up to three tracks per release (spread
over the running order, skipping intros and covers), from up to twelve releases per band with the six earliest always
included. From each of those tracks the middle 20 seconds of both windows are separated.

## Years

The year of a release is the year in the collection, corrected by MusicBrainz: when a release group with the same
title exists there, the earlier of the two years is used (collections often carry the year of a reissue). A band's
first year is the earliest release known to MusicBrainz or held in the data set, whichever is earlier. These years
decide who can have influenced whom.
