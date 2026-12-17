# 11. Further analyses

Three analyses added after the main run. They use the measurements and the public knowledge that were already
collected; no recording was analysed again. Each was designed around the two traps the main run fell into (a number
that grows with the size of a catalogue or of an era, and a cue that only says who is famous), and each was read
critically before it was published. What did not hold up is said here.

## How the sound changed over the years

**What is counted.** Studio releases (albums, EPs, singles, demos) of the eight metal families: 5,029 of them. The
background artists are left out, since most are held as best-of collections whose year says nothing.

**One value per release.** A measurement is averaged over the analysed tracks of a release first. A band with thirty
albums therefore weighs thirty times a band with one, but a release with fourteen tracks does not outweigh a
three-track EP.

**Windows.** For every year from 1970 to 2022 the releases of that year and the two years on each side form a window.
The chart shows the median of the window with its middle half (25th to 75th percentile). A window with fewer than
twelve releases (eight for a single family) is not drawn.

**Filters.** A lowest note of "nothing strong found" is dropped. Vocal measures use only tracks where a voice is
present at least 15 % of the time, so instrumental passages say nothing about how a band sings.

**What to keep in mind.**

- Recordings are measured as held. A 1975 album in a 2010 remaster is louder and brighter than its first pressing,
  which makes the measured loudness gap between decades smaller than the real one.
- The measures separate styles the way a listener would (around 2006: death metal sings with a clear pitch 10 % of the
  time, doom 68 %; thrash plays about 4.7 notes a second, doom just over three), which is the evidence that they measure
  something. As absolute values they are rougher: double-bass drumming reads about 33 % in the 1970s, which is too
  high, so that chart is useful for comparing styles and not for dating the technique.
- The tuning result is weak. One semitone for the guitars and three for the bass is all the data shows, because the
  data set holds little of the down-tuned modern styles.

## Novelty and legacy

Two numbers per band, both from the overall sound of the recordings (the style and artist embeddings).

- **Novelty.** The band's first years (first release year and the four after) are compared with every earlier band as
  that band sounded at the time. The number is the similarity at the 95th percentile of those comparisons: how close
  the closest twentieth of earlier bands is. Low closeness is high novelty.
- **Legacy.** The band's first years are compared with the first years of every later band. Again the 95th
  percentile: how close the closest twentieth of later bands comes. First records are compared with first records,
  because a band that changed over thirty years is followed for what it sounded like at the start. An earlier version
  compared later bands with the whole catalogue the band had by then, and Black Sabbath's 1970s sound was diluted by
  its 1980s and 1990s albums.
- **A percentile, not a maximum.** The closest single band would favour eras with many bands in the data set, the
  same mistake as the track match in the main model.
- **Ranked within its time.** Each number is turned into a rank from 0 to 100 among the bands whose first release
  falls within four years of the band's own. Similarity levels drift with how crowded an era is in the collection;
  ranking inside the era removes that.
- At least forty earlier bands are needed for novelty and forty later ones for legacy, so the very first and the most
  recent bands have only one of the two.

**The check.** There is one outside yardstick, the number of bands that name a band as an influence. Among the 845
bands that started before 2001, legacy and that count have a rank correlation of 0.20, novelty 0.18. The 38 bands
named by five or more others sit at a median of 74 for legacy and 68 for novelty. So the numbers carry signal, and
not much.

**Where it is wrong.** Black Sabbath comes out at 54 for novelty and 63 for legacy, in the middle. Candlemass (98 and
20) and Pentagram (99 and 3) come out as new but not followed. Anyone who knows doom metal knows better. Two reasons: the embeddings hear a
whole recording, where the voice and the production weigh as much as the riffs, so the closest later bands to
Candlemass are power metal bands and not doom bands; and a follower counts only if it is in the data set.

**What holds.** Grouped by style and starting year the picture is steadier than any single band: the thrash bands of
1981 to 1984 are the most novel group in the data set (median 91), power metal breaks away in 1982 and 1983, doom
is at its most novel twice (its first bands in the early 1980s, the stoner sound around 1990), black metal around
1989 to 1991. That is the finding. A single
band's position is a reason to listen.

## Does the sound follow the musician?

**Line-ups.** MusicBrainz lists who played in a band, in which role and in which years: 6,922 memberships of 4,936
musicians in the November data, with a starting year for four fifths of them. A solo artist of the data set counts as that person, in the
role the person holds in other bands. Roles are reduced to four: lead vocals, guitar, bass, drums.

**Two bands that share a musician.** For every such pair the closeness on each separated instrument is expressed in
standard deviations above the average pair of bands. Pairs that share only one kind of musician (426 of 555) are
compared: is the shared instrument closer than the other three? Clearly only for drummers (0.16, interval 0.01 to
0.30); guitarists come close (0.16, interval -0.02 to 0.34). The
larger fact is that such pairs are closer on nearly every instrument, by half to one standard deviation: bands that
exchange members come from the same time, place and style.

**Inside one band.** The cleaner test. For a musician who played in bands A and B with known years in B, B's
separated tracks are split into those recorded while the musician was a member and those recorded otherwise (at
least two on each side). Both halves are compared with A (A's recordings from the musician's own years there, where
known) on each instrument. If the sound follows the musician, the half with the musician is closer to A on the
musician's own instrument, and more so than on the other three. The other three instruments are the control for
everything that changes with time: a band's records from 1980 resemble another band's 1980 records more than its 1995
records do, whoever plays on them.

| Musician's role | Cases | With minus without, own instrument | Other instruments | Difference (95 % interval) | Cases the expected way |
|---|---:|---:|---:|---:|---:|
| Singer | 87 | 0.058 | -0.041 | 0.10 (0.02 to 0.17) | 60 % |
| Guitarist | 122 | 0.124 | 0.044 | 0.08 (0.02 to 0.14) | 64 % |
| Drummer | 251 | 0.024 | 0.004 | 0.02 (-0.02 to 0.05) | 52 % |
| Bassist | 100 | -0.058 | -0.032 | -0.03 (-0.09 to 0.03) | 45 % |
| All with one role | 560 | 0.036 | -0.001 | 0.04 (0.01 to 0.06) | 55 % |

Similarities are cosines between band profiles of the reduced stem embeddings, so they run from -1 to 1. The
intervals come from resampling the cases 2,000 times.

**What it says.** A measurable part of a guitarist's and a singer's sound moves with them. It is small, and single
cases go either way: it holds for Ronnie James Dio between Dio and Black Sabbath (0.46 with him, 0.04 without) and
fails for Cozy Powell between Rainbow and Black Sabbath (0.13 with him, 0.71 without). For drummers as a group the
shift is too small to be sure of, and for bassists there is none. A band's half "with the
musician" is often one release, three tracks in the sample, so no single case should be read as a result.

**The family tree.** Bands are joined when MusicBrainz or Discogs lists the same musician in both: 973 links among
550 bands. The page finds the shortest chain between two bands; it is a lookup, not a statistic.

## Private part

A fourth product of the same data, the gaps of the collection and recommendations for it, is private and is not part
of the website or of the public repository.
