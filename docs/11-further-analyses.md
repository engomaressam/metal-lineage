# 11. Further analyses

Eleven analyses added after the main run. They use the measurements and the public knowledge that were already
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

## The dream band search

**The question.** A line-up names someone for each of five parts: vocals, guitars, bass, drums, and the atmosphere, which
is the whole recording. Which real bands come closest to the combination, and with which songs should one start? The
measurements are those of the separated tracks: 14,979 songs of the 1,210 bands that have at least three.

**One measure for each part.** An instrument is described by the embedding of its separated track and by its own named
descriptors, equal in weight; the atmosphere by those of the whole recording. Such a description mixes what belongs to
the band with what changes from song to song and from one album's production to the next. For each part a linear
discriminant analysis therefore looks for the 32 directions in which bands differ most, compared with how much the songs
and the albums of one band differ among themselves. A band is the average direction of its songs. A singer is the average
of the songs on which that singer alone held the vocals, in whichever band. Closeness is the cosine between two of them.

**Combining the parts.** On each part that counts, all bands are ranked by how close they are to the chosen name. The
place becomes a value of the normal distribution, so that 1st instead of 20th weighs far more than 501st instead of 520th,
and no part decides alone because its similarities happen to be spread wider. The average of these values, weighted by
the faders, orders the bands. The chosen bands, and every band the chosen singer sang in, are left out: they are what was
put in. Within a band, the songs that point the same way as the line-up come first.

**Test 1: does a part recognise its band?** The albums of a band, in the order of their years, are dealt in turn into two
halves. One half is compared with the other half and with every other band. The directions were learned without the band:
five rounds, each leaving out a fifth of the bands, and bands that share a musician are left out together.

| Part | Bands | Middle place of the other half, among 1,210 | First | Among the first ten |
|---|---:|---:|---:|---:|
| Vocals | 727 | 5 | 35 % | 59 % |
| Guitars | 776 | 11 | 25 % | 49 % |
| Bass | 776 | 26 | 16 % | 37 % |
| Drums | 776 | 20.5 | 17 % | 42 % |
| Atmosphere | 776 | 6 | 31 % | 59 % |

By luck the middle place would be about 605.

**Test 2: does it follow the musician?** Pairs of bands that share one musician and nobody else, again unseen while
learning. The number is the share of all other bands that are less close; luck gives 50 %.

| Shared musician | Pairs | On the own instrument | On the other three | Difference (95 % interval) |
|---|---:|---:|---:|---:|
| Singer | 43 | 81 % | 67 % | 14 points (6 to 22) |
| Drummer | 75 | 76 % | 63 % | 12 points (7 to 16) |
| Guitarist | 43 | 74 % | 70 % | 4 points (-4 to 12) |
| Bassist | 24 | 66 % | 66 % | 0.5 points (-11 to 10) |

The test inside one band, in the section above, asks the same in another way. Singers pass both. Drummers and guitarists
pass one each, bassists neither. That is why the page offers singers by name and, for every other part, bands only: the
drums of Slayer, not Dave Lombardo.

**Test 3: dream bands that exist.** Metal has many line-ups with a known answer. For 57 bands, musicians of at least two
parts also recorded with at least two other bands of the data. The search was given only the recordings of those other
bands, from the years in which the musician was a member, and had to find the real band.

| What the search was given | Middle place of the real band | Among the first ten | Among the first fifty |
|---|---:|---:|---:|
| All known parts together | 38 (95 % interval 14 to 70) | 33 % (19 of 57) | 60 % |
| One part alone | 121 | 14 % | |
| The whole sound of the same bands | 36 | 21 % (12 of 57) | 53 % |
| Luck | 605 | under 1 % | 4 % |

Combining parts is clearly better than one part. Taking the bands apart, rather than averaging their whole sound, helps at
the top of the list and not in the middle, and 19 against 12 of 57 is too few cases to be sure of it. Rainbow, Armored
Saint, Anthrax and Helloween came out first. Metallica came 84th and Motörhead 1,157th: the guitars of Fastway and the
drums of King Diamond do not lead there.

**What to keep in mind.**

- The parts overlap. The closeness of two bands on the guitars and on the atmosphere correlates at 0.70, on the drums and
  the atmosphere at 0.60, the other pairs between 0.28 and 0.49. A line-up with one band on the guitars and another on the
  atmosphere asks for a compromise.
- Production is part of what is measured. Bands recorded in the same years come out closer than their playing alone.
- No band comes out for everything. In 5,000 random line-ups the most frequent band was among the first ten in 2.4 % of them.
- The public line-ups have gaps. Lead singers that they lack or have wrong were corrected by hand for the better known
  bands. In years with two lead singers the songs count for neither, because the data does not say who sings which.
- The year beside a song is that of the record the recording was taken from. A compilation or a concert gives no year,
  unless the same song is also on a record of the band's own.

## Musical fingerprints

**The question.** Can a band be recognised without its singer, or from its bass alone? 4,382 albums of 799 bands were each
played once to a recogniser that knew the band only from its other albums. It had to find the right band among 1,110 to
1,129. In the middle an album is three songs, one minute of each.

**What is one album.** Records of a band that share a song, or nearly the same sound, or a name count as one. Otherwise a
song could be known from a compilation when its album is heard. The albums of each band, in the order of their years, are
dealt in turn into five rounds; in each round everything is learned again without that round's albums. Every band with at
least three known songs is a possible answer.

**The recogniser.** One each for the voice, the guitars, the bass and the drums, built like the measure of the dream band
search above: the separated track's embedding and its named descriptors, and the directions in which bands differ most,
compared with how much the songs and albums of one band differ. Here all directions are kept. A band is the average
direction of its known songs, an album that of its songs. How close an album is to each band is expressed in standard
deviations over all bands, and for a combination of parts these values are added with fixed weights: voice 1.05, guitars
0.81, drums 0.53, bass 0.46. The weights were learned on the other rounds and came out the same, within 0.01, in all five.
Keyboards are on the same track as the guitars.

| What is heard | Named at once (95 % interval) | Among the first ten | Middle place |
|---|---:|---:|---:|
| All four parts | 44.0 % (41.6 to 46.4) | 69.8 % | 2 |
| Without the bass | 42.1 % (39.7 to 44.5) | 68.1 % | 3 |
| Without the drums | 40.9 % (38.5 to 43.4) | 67.2 % | 3 |
| Without the guitars | 37.4 % (35.0 to 39.7) | 64.0 % | 4 |
| Without the singer | 31.1 % (28.8 to 33.6) | 57.8 % | 6 |
| Voice alone | 24.0 % (21.9 to 26.1) | 49.7 % | 11 |
| Guitars alone | 18.3 % (16.4 to 20.1) | 44.0 % | 16 |
| Drums alone | 11.7 % (10.2 to 13.4) | 31.3 % | 36 |
| Bass alone | 7.9 % (6.8 to 9.2) | 26.7 % | 47.5 |
| The whole recording, not separated | 27.3 % (25.1 to 29.6) | 54.7 % | 8 |

Luck names 0.1 % at once and has 0.9 % among the first ten. The intervals come from resampling whole bands 1,000 times.

**Is it the band, or its style and its years?** The right band was placed once more among the bands of the same style only,
as far as they have known songs from within five years of the album: 81 bands in the middle, so luck names 2.1 % at once.
The voice names 40 %, the guitars 31 %, the drums 23 %, the bass 20 %, everything but the singer 42 %, all four parts 54 %.
Style and years explain a part, not the result.

**Does the voice leak into the other tracks?** No separation is perfect. 244 albums have both sung songs and songs without
singing. If a leaking voice gave the band away, the instruments would do worse on the songs without singing. Together they
do not: the typical place is 1.15 times as far back, with an interval from 0.91 to 1.45. The bass alone does a little worse
there (1.35 times, 1.07 to 1.7).

**After a change of singer.** 74 bands were learned from the albums with one singer only, the one with the most albums, and
then heard on 210 albums with others. An album from other years is harder in any case, so the comparison is 197 bands that
kept one singer, their careers cut in two at a random point, at the same distance in years. Among the first ten:

| What is heard | A new singer | The same singer | Difference (95 % interval) |
|---|---:|---:|---:|
| Voice | 11.9 % | 36.9 % | -25 points (-32 to -18) |
| Guitars | 24.8 % | 24.9 % | 0 points (-9 to 9) |
| Bass | 12.4 % | 14.9 % | -3 points (-9 to 5) |
| Drums | 7.6 % | 16.5 % | -9 points (-15 to -2) |
| Without the singer | 32.4 % | 32.9 % | -0.5 points (-10 to 9) |
| All four parts | 28.6 % | 46.1 % | -17.5 points (-27 to -8) |

Without the singer, the band is found as often as one that kept its singer. The drums lose something, perhaps because other
members change with the singer; the test does not look at that.

**Where the voice leads.** 30 singers are heard in two or more bands of the data. On an album of one of them, the singer's other band
stands in place 83 (in the middle of 209 albums) by the voice, and in places 319 to 383 by the guitars, the drums and the bass.

**Years.** The bands that kept one singer also show what time does. Share of albums with the band among the first ten, by the
distance in years between the album and those the band was known from:

| Years between | Albums | All four parts | Without the singer | Voice |
|---|---:|---:|---:|---:|
| 0 to 2 | 589 | 63 % | 50 % | 48 % |
| 3 to 5 | 569 | 55 % | 38 % | 45 % |
| 6 to 10 | 511 | 44 % | 31 % | 33 % |
| 11 or more | 956 | 19 % | 11 % | 19 % |

**Wrong answers.** Of the 2,455 wrong answers with all four parts, 62 name a band that shares a musician with the right one:
2.5 % (1.8 to 3.3). A wrong answer taken from any other album would do so in 0.2 % of the cases, one from an album of the same
style in 0.45 %, one from an album of the same style and within five years in 0.52 %. The recogniser was never told who played
where.

**One band at a time.** The page gives each band a typical place for each part: the geometric mean of the places of its albums.
That is a mean of few albums, so it was tested on two halves of a band's albums that never met, for the 310 bands with six or
more. Both halves name the same best part for 45 % of these bands (luck: about a third). The page names a best part only
where it stays the best in nearly all resampled sets of the band's albums (91 of 799 bands), and there the halves agree in 85 %.
For the three lists: of the first 15 of one half, 93 % stand in the best third of the other half for the rhythm section, 73 % for
the voice, 57 % for "everything but the voice" (luck: 33 %). The last list is the least certain one.

**What to keep in mind.**

- What is recognised is the recording: the playing, and with it the studio, the producer and the years. A band that kept its
  producer may have a clearer print for that reason alone.
- That the bass says least about a band is a result about these measurements, not a judgement of bassists.
- The prints on the page are drawings. The 16 directions that tell bands apart best on an instrument set the shape and the course of the
  ridges, so bands that are close get prints that look alike, and the typical place sets how worn the print is.

## The essential collection

**The question.** How few albums cover all of metal, as far as it can be heard? Any of 3,938 studio albums by 879 bands can
be chosen: those of the metal styles that MusicBrainz lists as an album, not as a compilation or a concert, and of which at
least three songs were measured. To be covered are 3,200 songs, 400 from each of eight styles: proto-metal, traditional
heavy metal, doom, thrash, power, progressive, death, and black together with folk and Viking metal. Within a style every
band gives the same number of songs, or all it has, so neither a large style nor a large catalogue counts more. Pieces under
90 seconds, covers, live and demo versions are not asked for.

**When a song is covered.** The whole recording is compared, not the separated parts. The measure is built like that of the
dream band search above, from two embeddings and the named descriptors, with the 24 directions in which bands differ most. A
song is covered when an album on the shelf holds a song so close to it that the two could be from one album: as close as the
middle value of all pairs of songs that share an album. That limit is taken for each style by itself. It decides every
percentage below, so the page offers two more: a loose one, which three quarters of the pairs of one album reach, and a fine
one, which one quarter reaches.

**Does "close" mean anything?** This was tested with songs of bands the measure had never seen. Of all pairs of songs by two
different bands 0.63 % are close. Among those, pairs from the same scene, such as the American thrash of the eighties, are
6.6 times as frequent as among all pairs, and pairs of bands that ListenBrainz or Deezer list as similar 3.2 times. With the
loose limit it is 4.8 and 2.5 times, with the fine one 8.4 and 3.7.

**Choosing.** The shelf grows one album at a time, in one of three ways.

- *Essentials.* An album gets two points for each song it newly covers and five for each band that names the album's band as
  an influence and has none of its influences on the shelf yet. Many albums add nearly the same, so of all that reach seven
  tenths of the best score, the one that most people have played on ListenBrainz is taken.
- *Most songs.* The album that adds the most songs, whoever made it.
- *Hidden.* The same, among the 1,895 albums that fewer than 100 people have played there.

| Share of the songs covered by | 1 album | 10 | 25 | 50 | 100 | Albums for half |
|---|---:|---:|---:|---:|---:|---:|
| Essentials | 3.2 % | 32.4 % | 49.3 % | 63.8 % | 79.0 % | 26 |
| Most songs | 11.4 % | 40.4 % | 56.4 % | 69.3 % | 82.2 % | 18 |
| Hidden | 8.9 % | 36.6 % | 52.8 % | 66.7 % | 80.0 % | 22 |
| The best known, one per band | 0.5 % | 8.3 % | 27.8 % | 47.4 % | 61.2 % | 58 |
| The best known | 0.5 % | 10.4 % | 14.5 % | 32.4 % | 45.6 % | 131 |
| Drawn at random | 2.2 % | 16.8 % | 31.4 % | 45.1 % | 59.0 % | 64 |

The last line is the mean of 200 draws; nine in ten of them cover between 26.2 and 36.5 % with 25 albums. The 25 best known
albums come from only 11 bands. All 3,938 albums together cover 98.8 %. With the loose limit 25 essentials cover 94.2 %, with
the fine one 18.6 %; half takes 4 albums and 170.

**History.** 225 bands of these styles name an influence that is among them too ([document 5](05-documented-influences.md)).
With the 25 essentials 79 % of them find one of theirs on the shelf, with the 25 albums that add the most songs 19 %, with the
25 hidden ones 0.4 %, a single band.

**Lists of the greatest albums.** Three published lists, as far as their albums are in the data:

| List | Albums | In the data | They cover | As many essentials | As many at random |
|---|---:|---:|---:|---:|---:|
| Rolling Stone, 2017 | 100 | 45 | 39.3 % | 61.8 % | 43.1 % |
| Consequence, 2025 | 76 | 30 | 27.1 % | 53.8 % | 35.1 % |
| SPIN, 2002 | 40 | 17 | 15.4 % | 41.0 % | 24.4 % |

They were made to name the best albums, not to cover the most, so the comparison says nothing against them. It says that the
greatest albums and the widest shelf are two different things.

**Is it the songs that were drawn?** The share is not. 41,986 other songs had no say in the choice, and the 25 essentials cover
46.6 % of them, every band of a style counting the same. When half of the bands chooses from its own albums and the songs of the
other half are to be covered, 25 essentials reach 44.0 %, 25 random albums of the same bands 30.8 %. The names are another
matter. In ten further draws two shelves of 25 share 43 % of their albums on average. Only Paranoid by Black Sabbath is on all
ten, and 88 albums are on at least one.

**Is it the measure?** The data hold far more heavy metal than death metal, and a measure tells best apart what it has heard
most of. It was learned again, six times, from the same number of bands and songs of every style. Judged that way the 25
essentials cover 40.5 %, its own best 25 cover 45.9 % and random ones 29.0 %; a quarter of the albums are the same. A first
version of this analysis had one limit for all styles, and death metal came out as by far the most uniform one: 9.9 % of the
pairs of songs by two of its bands were close, in no other style more than 5.8 %. With the evenly taught measure it was 2 %, and
doom and proto-metal had more. The finding was dropped, and the limit is now taken for each style by itself.

**How good can a list be?** No 25 albums can cover more than 71.5 %; that is an upper bound, not a list that exists. The list by
most songs covers 56.4 %, and exchanging single albums for as long as anything is gained adds 0.3 points.

**Style by style.** The number of albums that cover half of a style, and its widest album, counted over all its songs:

| Style | Albums for half | In twelve other tests | Widest album | It covers |
|---|---:|---:|---|---:|
| Proto-metal | 3 | 3 to 4 | Captain Beyond, Captain Beyond | 37.6 % |
| Traditional heavy metal | 13 | 8 to 14 | Wild Dogs, Wild Dogs | 6.6 % |
| Doom metal | 7 | 6 to 8 | Apostle of Solitude, Of Woe and Wounds | 31.2 % |
| Thrash metal | 9 | 8 to 17 | Excel, The Joke's on You | 14.9 % |
| Power metal | 3 | 3 to 4 | Helloween, Rabbit Don't Come Easy | 35.0 % |
| Progressive metal | 3 | 3 to 4 | Avantasia, The Metal Opera | 30.6 % |
| Death metal | 11 | 11 to 19 | Bolt Thrower, War Master | 16.8 % |
| Black, folk and Viking metal | 2 | 2 to 4 | Enslaved, Isa | 39.1 % |

The other tests are eight more draws of songs and four measures taught evenly. What holds in all of them is the division: two to
four albums for four of the styles, six to eight for doom, eight or more for the other three. The name of the widest album often
changes, because others are close behind it: the second by about one point at most, in death metal by 2.4.

**What to keep in mind.**

- This is about sound. It says nothing about how good an album is, nor about its lyrics.
- An album stands for the songs that were measured: ten in the middle case and 27 at most, bonus tracks of the edition included.
- "Metal" is the data set. Bands that belong in any such list are missing from it, among them Death, Morbid Angel, Opeth and
  Pantera, and nu metal, metalcore and grindcore hardly appear.
- How well known an album is comes from one service, read on 23 December 2026. Its users are not a cross-section of all listeners.

## The two halves of a song

**The question.** How much does a song change on its way? Every track is measured in two windows of 30 seconds, one near
30 % of its length, where the first verse usually sits, and one near 65 %, where bridges and solos usually sit. Everywhere
else in this project the two are averaged. Here they are compared, for 58,244 songs by 1,304 bands: studio recordings of two
minutes or more. Live recordings, demos and other versions of a song are left out.

**The measure.** The two windows are compared in the 51 descriptors of the timbre of the full recording: how the energy
is spread over the frequency bands, the centre, width and roll-off of the spectrum, its flatness, contrast and flux, and
the cepstral coefficients with their spread. Each descriptor is put on the scale of its usual spread over all windows, no
single one counts for more than four spreads, and the distance is the root mean square of the differences. The
descriptors of rhythm, harmony and production were tried as well. In the second test below they did worse, alone (0.63
to 0.65) and together with the timbre (0.71 to 0.74), against 0.79 for the timbre alone.

**Long songs travel further.** The windows of a long song lie further apart in time, and they differ more. The distance
is given here as a share of the way to another song: the middle distance between a window of one song and a window of
another song of the same release.

| Length in minutes | Songs | Seconds between the windows | Of the way to another song |
|---|---|---|---|
| 2 to 3 | 4,302 | 56 | 66 % |
| 3 to 4 | 15,115 | 76 | 70 % |
| 4 to 5 | 18,726 | 94 | 76 % |
| 5 to 6 | 10,687 | 113 | 82 % |
| 6 to 8 | 6,806 | 139 | 91 % |
| 8 to 10 | 1,597 | 183 | 99 % |
| 10 and more | 1,011 | 247 | 116 % |

From about eight minutes on, the two windows of a song are as far apart as two different songs of its album. So a song is
never compared with all songs. It is placed among the twentieth of the songs whose windows are as far apart as its own:
0 for the least change, 100 for the most. A band's place is the mean of its songs, and 50 is the middle.

**Is it a measure of change?** Three tests.

- *A song against its neighbours.* In 80 of 100 songs (80 to 81 when the bands are drawn again) the second window is closer to the first window of
  its own song than to the first window of another song of the same release.
- *Known changes.* For the songs whose instruments were separated, the share of each window with singing and with lead
  guitar is known (next paragraph). 1,283 songs in which both stay nearly the same, singing within 10 points and lead
  guitar within 5, were set against 5,767 in which one changes much, singing by more than 40 points or lead guitar by
  more than 30. Of a changed song and an unchanged one, the measure gives the changed one the larger distance in 79 of
  100 cases (50 would be luck), in every style between 71 (doom) and 83 (thrash and speed).
- *Songs many know.* 45 songs were written down before the result of any song was looked at; 40 of them are in the data set.
  Their places, from the most change: Bohemian Rhapsody 96, Gutter Ballet 95, Victim of Changes 94, War Pigs 90, Black
  Sabbath 89, Beyond The Realms of Death 88, Solitude 87, Black Metal 85, One 80, Orion (Instrumental) 78, Stairway To
  Heaven 77, Thunderstruck 76, Holy Diver 72, Halloween 67, Raining Blood 64, Hangar 18 53, The Trooper 50, Highway Star 50,
  Battle Hymn 47, Master of Puppets 46, Painkiller 43, Ace of Spades 37, One Rode To Asa Bay 37, Heaven And Hell 36, Rime of
  The Ancient Mariner 31, Angel of Death 29, 2112 28, Keeper of The Seven Keys 26, Satan's Fall 25, Holy Wars...The
  Punishment Due 24, Pleasure To Kill 24, Paranoid 15, Fade To Black 14, Welcome Home (Sanitarium) 14, Forever My Queen 12,
  Born Too Late 6, Hallowed Be Thy Name 5, Stargazer 5, Xanadu 2, Funeralopolis 2.
  The first window of Bohemian Rhapsody falls
  in the ballad and the second in the opera; the second window of Victim of Changes is 12 dB quieter than the first. Fade
  to Black and Welcome Home (Sanitarium) are misses: both go from clean verses to a heavy finale, and both stand at 14. A
  clean guitar and a distorted one, played by the same band at the same loudness, are close in timbre.

**Singing and lead guitar.** For up to three songs of a release the instruments were separated ([document 4](04-instrument-separation.md)). The
share of singing is the share of a window in which the separated voice is louder than 15 % of its loudest moments. The
share of lead guitar is the share of a window in which more than 35 % of the energy of the part with the guitars lies at
E4 or above and one pitch stands out. Keyboards are in the same part. *The voice leaves* means: it sang for 30 % of the
first window or more and for less than 10 % of the second. *The lead guitar comes in* means: its share rises by 20
points or more. A voice that seems to sing for 99 % of a window is nearly always an instrument that leaked into the
separated voice (736 songs): those are left out of the figures for the voice, and 13,282 songs remain.

**By style and by decade.** Every band counts once, with the mean of its songs, so a large catalogue weighs no more than a
small one. The ranges say where 95 of 100 means lie when the bands are drawn again.

| Style | Bands | Place (50 is the middle) | Singing, first to second window, % | Lead guitar, first to second, % | The voice leaves, in 100 songs | The lead guitar comes in, in 100 songs |
|---|---|---|---|---|---|---|
| Progressive | 48 | 59.2 (56.4 to 62.0) | 58 to 40 | 25 to 32 | 21 (16 to 27) | 24 (20 to 28) |
| Power | 87 | 52.6 (50.7 to 54.4) | 67 to 37 | 21 to 32 | 27 (23 to 32) | 28 (24 to 32) |
| Proto-metal and hard rock | 25 | 50.9 (47.0 to 55.2) | 50 to 36 | 32 to 36 | 16 (10 to 22) | 18 (11 to 25) |
| Heavy metal | 634 | 50.0 (49.1 to 50.7) | 63 to 35 | 24 to 34 | 26 (24 to 28) | 24 (22 to 25) |
| Black, folk, Viking | 53 | 49.8 (46.4 to 53.2) | 55 to 46 | 21 to 23 | 11 (8 to 14) | 14 (11 to 17) |
| Doom | 111 | 49.1 (47.0 to 51.1) | 51 to 35 | 20 to 24 | 22 (20 to 25) | 17 (15 to 20) |
| Thrash and speed | 114 | 47.0 (45.1 to 49.0) | 55 to 32 | 14 to 21 | 26 (22 to 30) | 15 (12 to 18) |
| Death | 48 | 46.0 (42.7 to 49.4) | 51 to 35 | 14 to 17 | 18 (14 to 23) | 10 (7 to 14) |
| **All eight** | 1,120 | 50.0 | 60 to 36 | 22 to 30 | 24 (23 to 26) | 21 (20 to 23) |

| Decade of the record | Bands | Lead guitar in the second window, % | The same, heavy metal alone | Place |
|---|---|---|---|---|
| 1970s | 65 | 39 (36 to 43) | 42 (39 to 46) | 54.5 (51.4 to 57.6) |
| 1980s | 574 | 34 (33 to 35) | 37 (36 to 38) | 49.6 (48.5 to 50.5) |
| 1990s | 467 | 25 (23 to 26) | 29 (27 to 31) | 51.8 (50.8 to 52.9) |
| 2000s | 521 | 27 (26 to 28) | 31 (29 to 32) | 50.2 (49.1 to 51.3) |
| 2010s | 559 | 30 (29 to 32) | 33 (31 to 35) | 49.3 (48.3 to 50.3) |
| 2020s | 362 | 31 (29 to 33) | 36 (33 to 38) | 46.6 (45.1 to 47.9) |

The lead guitar's dip in the 1990s is there within heavy metal alone, so it is not only the arrival of styles that use it
less. The place of the songs falls a little from the 1970s to the 2020s. That may be the writing, and it may be the
mastering: a recording pressed to one loudness leaves less room for two windows to differ in timbre.

Between the two windows the loudness itself hardly moves: in 67 of 100 songs it differs by less than 1 dB, and in
8 of 100 by 3 dB or more.

**A band's place.** Bands with ten songs or more are placed. Is the place a trait of the band? Its releases were put in
order and every second one set aside: across 810 bands with six songs or more on each side the two halves agree with a
correlation of 0.48 (0.45 when each band is compared with its own style only). That separates the ends, Motörhead or
Electric Wizard from Pink Floyd or Queen, and does not rank neighbours. For "the voice leaves" and "the lead guitar comes in"
the same test gives 0.34 and 0.27: too little to say much about one band, so the page shows them as plain counts.

**What to keep in mind.**

- Two windows are a sample. What happens outside them is not heard, and a song that is back where it began by two thirds
  counts as unchanged.
- The place rests on timbre alone. A new riff, key or tempo in the same timbre is missed.
- The styles differ in how steady their descriptors are, not only in their songs: with the groups of descriptors that were
  not chosen the order of the styles comes out differently. The comparison of styles by singing and lead guitar does not
  depend on that choice.
- Recordings are measured as they are held, some of them remasters. A remaster treats both windows alike, so it matters
  less here than for the trends over the years.

## The risk penalty

**The question.** When a band leaves the sound of its first albums, do its listeners follow? Fans say no, and name the
albums: Turbo, Cold Lake, Load, Risk. Here it is measured for 4,873 studio albums by 978 bands. 627 bands have three
studio albums or more, 4,380 albums together, and those are shown on the page.

**The measure.** An audio model (the classifier of 400 styles of Discogs, [document 3](03-full-mix-analysis.md)) names the styles it
hears in every song. Of a song the six strongest are kept, and an album is the mean of its songs: a mix such as "Hard
Rock 28, Heavy Metal 19, Arena Rock 17". A band's *early sound* is the mean of its first two studio albums. From the
third album on, the *distance* of an album is the Hellinger distance between its mix and the early one: 0 for the same
mix, 100 for nothing in common. The *step* is the same distance from the album before. 3,126 albums have a distance.

Two figures give the scale. Two albums by different bands of the same style stand 67 points apart (the middle value).
When the songs of one album are split into two halves, the halves stand 33 apart, so a third of the scale is the noise
of measuring an album through ten songs. The middle later album stands 50 from its band's early sound, and 44 from the
album before it.

**Is it a measure of a change of sound?** Three tests.

- *Two halves of every album.* The distance was computed twice, each time from one half of the songs of every album.
  The two agree with a correlation of 0.82.
- *The styles people give.* The users of Discogs put an album under styles of their own choosing. Of 1,898 later albums
  whose styles all appear on the band's first two albums, and 149 of whose styles none does, the measure gives the
  second kind the larger distance in 66 of 100 pairs (50 would be luck). The styles that the people give an album get 27 %
  of the mix the model hears in it, against 15 % of the mix of another album drawn by chance. It is a coarse
  measure, and it hears the same change that people name.
- *Albums many know.* 20 albums were written down before the result of any album was looked at: 17 that are said to
  leave their band's sound and 3 that are said to stay. 18 are in the data set (Host by Paradise Lost and A Blaze in the
  Northern Sky by Darkthrone are not), and all of them are shown. Their places among all later albums, from the furthest
  (100) to the nearest (0); said to leave: Perdition City 99, Turbo 98, St. Anger 94, Seventh Star 94, Roots 93,
  Hammerheart 91, Risk 85, Load 78, Hear in the Now Frontier 75, Endorama 72, Judgement 59, The X Factor 50, Cold Lake
  41, Diabolus in Musica 41, Chameleon 39; said to stay: 1916 48, Black Ice 43, Victory 10. Eleven of the fifteen stand
  above the middle and nine in the top quarter; the three that stay are all below the middle. Cold Lake, Diabolus in
  Musica and Chameleon are misses. What the Wikipedia article of each album says about its sound is listed in
  [document 10](10-references.md); for Cold Lake it says that the album was sold as glam metal and sounds more like
  traditional heavy metal, which is what the model hears as well.

**What is usual for an album.** Listeners are the people who have played an album on ListenBrainz, read on 23 and 24
December 2026. They cannot be compared between bands, and inside a band not without care, because an early album has had
more years to be found and stands first wherever the band is introduced. So an album is compared with what is usual:
from the logarithm of its listeners the band's own mean is taken out, then the mean of all albums at the same place in
a catalogue (first to ninth, tenth and later), then the mean of all albums of the same years of release, in turn until
nothing moves. This is done for the 382 bands with four studio albums or more whose middle album has 20 listeners or
more: 3,287 albums.

| Place in the catalogue | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 and later |
|---|---|---|---|---|---|---|---|---|---|---|
| Listeners against the band's average album | +32 % | +34 % | +25 % | +7 % | -6 % | -4 % | -20 % | -12 % | -14 % | -28 % |

The place decides far more than the sound. With place and years taken out, the albums of one band still spread by a
factor of 1.95 up or down (one standard deviation).

**The result: no penalty.** For 2,523 later albums, what is left of the listeners was set against the distance from the
early sound. Because every band drifts with the years (below), the distance is counted against the mean of the albums as
many years after the band's first one. An album that stands 20 points further than the band's other albums has 2.2 %
more listeners (between 4.3 % fewer and 8.8 % more when the bands are drawn again); the correlation is 0.02.

| Fifth of the albums, by the distance from the early sound | 38 | 46 | 51 | 56 | 64 |
|---|---|---|---|---|---|
| Listeners against the usual | -2 % | -5 % | 0 % | +4 % | +3 % |
| Where 95 of 100 values lie | -7 to +3 | -10 to 0 | -5 to +5 | -1 to +9 | -2 to +8 |

Asked in other ways, the answer is the same: with plays instead of listeners +5.2 % for 20 points, for the 154 bands whose
middle album has 200 listeners or more +0.4 %, and without counting against the years since the first album +0.2 %.

**The step from the album before.** For 2,905 albums the same was done with the step. 20 points more go with 5.6 %
fewer listeners (between 10.5 % and 1.0 % fewer). With the distance from the early sound counted beside it, the figure is
the same and the range reaches zero (11.1 % to 0.0 % fewer). The correlation is -0.05: a sudden turn costs a little, and
explains almost nothing of how many people play an album.

| Fifth of the albums, by the step from the album before | 31 | 38 | 43 | 49 | 61 |
|---|---|---|---|---|---|
| Listeners against the usual | +3 % | +5 % | +1 % | -3 % | -5 % |
| Where 95 of 100 values lie | -2 to +9 | 0 to +9 | -4 to +5 | -8 to +2 | -9 to -1 |

**Bands drift.** The middle distance from the early sound, by the years since the band's first album:

| Years since the first album | 0 to 4 | 5 to 7 | 8 to 10 | 11 to 15 | 16 to 20 | 21 to 30 | 31 and more |
|---|---|---|---|---|---|---|---|
| Albums | 459 | 497 | 341 | 465 | 391 | 566 | 407 |
| Distance | 39 | 43 | 47 | 49 | 54 | 56 | 61 |

After thirty years a band stands nearly as far from its own beginning (61) as two bands of one style stand from each
other (67). Part of this is the recording and not the writing: the model takes a modern production for a modern style.

**With the times or against them.** For every later album the move of its band (from the early sound to the album) was
compared with the move of its style over the same years: the mean mix of the albums of the style within two years of
the album, against the same around the band's first albums, in both cases from other bands only (eight albums or more).
The cosine between the two moves is above 0.2 for 70 of 100 albums ("with its style") and below -0.2 for 4 of 100
("against it"); 2,434 albums could be compared. 44 of 100 albums are closer to the sound of their style at the time than
the band's early sound is. Listeners do not tell the two kinds apart: among the albums that moved with their style a
distance 20 points longer goes with 2.8 % more listeners (-5.1 to +10.8), among the rest with 1.4 % fewer (-16.5 to
+12.7).

The step from the album before, for albums that came at most three years after it, by the years of release:

| Years of release | to 1979 | 1980-84 | 1985-89 | 1990-94 | 1995-99 | 2000-04 | 2005-09 | 2010-14 | 2015-19 | 2020 on |
|---|---|---|---|---|---|---|---|---|---|---|
| Albums | 109 | 170 | 402 | 319 | 309 | 310 | 328 | 357 | 243 | 202 |
| Step | 47 | 41 | 34 | 40 | 43 | 42 | 44 | 44 | 44 | 44 |

Bands changed least from one album to the next in the late 1980s. The steps of the mid-1990s (43) are larger than those
of the late 1980s and no larger than those of the years since.

**Far and still heard.** Of the fifth of the albums that stands furthest from its band's early sound (64 points or
more; bands whose middle album has 300 listeners or more), the page lists the twelve with the most listeners against
the usual and the twelve with the fewest. Crazy World by Scorpions has 8.0 times the usual, Roots by Sepultura 5.0, Love
at First Sting 4.2; at the other end stand Ave Maria – En plein air by Tarja Turunen (0.07), Acoustic Adventures, Vol. 1
by Sonata Arctica (0.12), and Seventh Star (0.48) and Born Again (0.49) by Black Sabbath. Several of the albums at the
low end are special projects, an album of sacred songs or an acoustic one, that MusicBrainz lists as studio albums.

**What to keep in mind.**

- Listeners are those of today on one open service, a small and uneven sample. They say nothing about what an album
  sold when it was new, and a band's listeners of today are not the ones it had then: those who left and those who came
  cannot be told apart.
- A band may change its sound because its audience was already leaving. Nothing here says what causes what.
- The measure is coarse (66 of 100 against the styles people give, a third of the scale is noise), and noise in a
  measure pulls every slope towards zero. A small penalty could hide in it. A large one could not: the fifth of the
  albums that moved furthest has no fewer listeners than the fifth that moved least.
- The early sound is the first two studio albums in the collection. For 602 of the 627 bands they include the band's
  real first album by MusicBrainz.
- Only studio albums of the eight styles count, as in the essential collection, with three songs or more measured.

## The science of heaviness

**The question.** What makes metal heavy? Slow doom and fast death metal can both feel crushing. The usual suspects are
low tuning and distortion, the bass, speed and double-bass drumming, harsh singing, dissonance, and a loud, compressed
production. To test them one needs to know which music people call heavy, and nobody was asked here: there are no
ratings by listeners. The ground truth is what has been written.

**The judgments.** In the English Wikipedia articles of the albums and bands of the collection, every sentence with one
of the words heavier, heaviest, softer, lighter, less heavy or mellower was collected: 393 sentences. Each was read. A
sentence counts when it is about a whole album and says against what: "heavier than its predecessor", "the band's
heaviest album", "a softer sound than on previous releases". A heavier song, a heavier mix, "one of their heaviest" and
"heavier than Metallica" do not count. 111 albums of 72 bands remained: 63 called heavier than the album before (or
than a named album), 25 softer, 11 the band's heaviest, and 12 the band's heaviest up to then. Some of the sentences
quote the band about its own new album. For 107 of them, from 69 bands, the albums that the judgment compares are
among the measured studio albums; the album before is the one before it in MusicBrainz, and a judgment is left out when
that album is not in the collection.

A judgment becomes pairs of albums of one band, the one called heavier first: one pair for "heavier" and "softer", one
pair with every other album of the band for "the heaviest", one with every earlier album for "the heaviest up to
then". Every judgment weighs the same, however many pairs it makes: 325 pairs.

**The measures.** 5,206 studio albums of 1,025 bands, each the mean of its songs, both analysis windows of a song
together. Every measure is taken against the middle album of the same years (eleven periods), in units of its usual
spread, so that loud means loud for its time. This matters: the album called heavier is the later one in 72 of 100
pairs, and recordings grew louder by about 5 dB between the 1970s and the 2000s. A measure that only follows the
calendar would look like a cause of heaviness. For the same reason the count below is balanced: the pairs in which the
album called heavier is the later one and those in which it is the earlier one weigh the same, and a measure that only
follows the calendar gets 50.

**Every suspect alone.** For each measure, the direction was set from the question before the judgments were compared
(lower is heavier for the lowest note, more is heavier for loudness). The table gives the number of pairs of 100 in
which the album called heavier has more of what was expected; 50 is luck. The ranges say where 95 of 100 values lie
when the bands are drawn again. The measures of the last four groups come from the separated instruments, which 70 of
the 107 judgments have for both albums.

| Group | Measure | Expected | Right of 100 |
|---|---|---|---|
| Low end | Energy in the bass | more | 62.0 (53.5 to 70.4) |
|  | Centre of the low end | less | 59.9 (50.2 to 69.1) |
|  | Energy in the sub-bass | more | 50.0 (40.0 to 59.7) |
|  | Lowest note of the riffs | less | 48.6 (39.9 to 58.6) |
| Notes and tempo | Notes a second | more | 68.7 (60.4 to 76.4) |
|  | Tempo | more | 50.8 (41.2 to 59.9) |
| Wall of sound | Contrast inside the spectrum | less | 61.9 (52.3 to 71.0) |
|  | Likeness of the spectrum to noise | more | 61.1 (51.2 to 69.9) |
| Dark harmony | Steps of a semitone | more | 63.7 (55.4 to 72.5) |
|  | Clarity of the key | less | 60.5 (50.3 to 69.8) |
|  | Minor key | more | 56.3 (46.6 to 65.8) |
|  | Steps of a tritone | more | 42.8 (33.4 to 53.4) |
| Loud and pressed | Peaks above the mean level | less | 59.0 (49.8 to 68.2) |
|  | Range of loudness | less | 56.1 (46.0 to 67.3) |
|  | Loudness | more | 55.5 (45.8 to 65.4) |
| Top end | Brightness | more | 61.1 (52.0 to 70.0) |
|  | Energy in the highs | more | 59.4 (49.5 to 69.2) |
| Guitars | Tremolo picking | more | 63.7 (55.2 to 72.3) |
|  | Level in the mix | more | 56.5 (44.2 to 70.6) |
|  | Lowest note | less | 55.4 (44.6 to 66.2) |
|  | Notes a second | more | 55.2 (44.2 to 67.8) |
| Bass | Lowest note | less | 54.7 (43.0 to 64.9) |
|  | Level in the mix | more | 50.7 (40.1 to 62.5) |
| Drums | Fast runs of the kick drum | more | 60.2 (49.7 to 70.4) |
|  | Hits of the kick drum a second | more | 51.0 (40.0 to 63.1) |
|  | Blast beats | more | 47.2 (36.4 to 57.9) |
| Voice | Likeness to noise | more | 56.6 (44.1 to 69.6) |
|  | Sung, not harsh | less | 49.3 (37.8 to 61.9) |
|  | Pitch | less | 48.6 (37.1 to 61.4) |

An album called heavier has more notes a second, and its tempo is no higher: a band gets heavier by putting more notes
into the bar. Its riffs move by a semitone more often, it has more bass and more top end at once, and its spectrum is
filled more evenly. Lower tuning, harsh singing, blast beats and the tritone do not separate the albums of one band in
these judgments. With 29 measures tried, one or two would pass the mark of 50 by luck alone, so a single row near its
limit proves little.

**All together.** The measures of the full recording were put into six characteristics (the first six groups of the
table), each the mean of its measures. Counted the same, with nothing taught, their sum names the album called heavier
in 70.5 of 100 pairs (62.8 to 77.5). It is better at the albums called softer (83 of 100, 23 judgments) than at those
called heavier (62, 61 judgments), the heaviest (69, 11) and the heaviest up to then (61, 12). A turn to the softer is
usually a large one, an album of ballads or an acoustic one; "heavier" is often what a band says about a new album that
differs little from the last.

Two things were tried to improve on it, and neither did.

- *Teaching the weights.* A logistic regression on the differences of the pairs, tested on bands it had not seen,
  reaches 64.2 of 100 (54.9 to 72.1). 107 judgments are too few to learn six weights from.
- *The separated instruments.* On the 70 judgments whose albums both have them, the six characteristics reach 70.8 and
  the six with the four instrument groups 65.4.

**Albums many know.** 33 pairs of one band's albums, of which nearly every listener would name the same one as the
heavier, were written down before the score of any album was looked at. Both albums of 20 pairs are in the collection
(of the other 13, one or both albums are missing; most are by bands that are not in it at all, among them Opeth, Paradise Lost and Amorphis), and all 20 are shown on the page.
The sum of the six gets 16 right, among them Painkiller over Turbo, Master of Puppets over Load, Pleasure to Kill over
Endorama, To Mega Therion over Cold Lake and Nattens madrigal over Perdition City. It misses Vol 4 against Never Say
Die!, Operation: Mindcrime against Hear in the Now Frontier and Serenades against Judgement, and puts Ride the
Lightning and Reload level. With the taught weights 18 of the 20 come out right.

**Where it fails: between styles.** The sum can be read inside a band. Across styles it fails. The table gives the
middle album of every style in each characteristic, in spreads above or below the albums of the same years, and the
place of the sum among all albums (0 the lightest, 100 the heaviest).

| Style | Albums | Low end | Notes and tempo | Wall of sound | Dark harmony | Loud and pressed | Top end | Guitars | Bass | Drums | Voice | Place |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Thrash and speed | 556 | +0.2 | +0.7 | +0.9 | +0.7 | +0.1 | +0.3 | +0.2 | -0.1 | +0.4 | +0.6 | 83 |
| Death | 212 | +0.3 | +0.5 | +0.8 | +0.5 | +0.2 | +0.3 | +0.3 | +0.3 | +0.8 | +1.6 | 82 |
| Power | 590 | +0.1 | +0.3 | 0.0 | +0.1 | 0.0 | +0.2 | +0.1 | -0.1 | +0.5 | +0.1 | 58 |
| Heavy metal | 2,379 | -0.1 | 0.0 | 0.0 | 0.0 | 0.0 | +0.1 | -0.1 | -0.1 | -0.1 | -0.1 | 50 |
| Black, folk, Viking | 339 | +0.1 | 0.0 | +0.1 | +0.1 | -0.1 | -0.1 | +0.2 | -0.2 | +0.6 | +0.6 | 49 |
| Proto-metal and hard rock | 99 | -0.2 | -0.1 | -0.1 | -0.1 | +0.1 | 0.0 | -0.1 | -0.2 | -0.2 | +0.1 | 42 |
| Rock | 184 | -0.2 | -0.2 | -0.2 | -0.2 | -0.7 | -0.1 | -0.3 | 0.0 | -0.2 | +0.2 | 31 |
| Doom | 476 | 0.0 | -0.6 | -0.4 | -0.1 | -0.2 | -0.9 | -0.1 | +0.4 | -0.5 | -0.1 | 24 |
| Progressive | 289 | 0.0 | -0.2 | -0.7 | -0.1 | -0.7 | -0.4 | -0.1 | +0.1 | -0.3 | 0.0 | 24 |
| Other | 80 | -0.1 | -0.6 | -0.8 | -0.4 | -0.5 | -0.5 | -0.1 | +0.1 | -0.7 | -0.6 | 20 |

The styles are heavy in different ways: death metal by its voice and drums, thrash by its speed and its dense, dark
riffs, doom by its bass and by what it leaves out, being the slowest style and the one with the least top end. The sum
puts the middle doom album at 24 of 100, below hard rock. No listener would sign that. The judgments compare the albums
of one band, and inside a band heavier means more of something. They do not say why slow music is heavy. Even in the 11
judgments about doom and black metal bands, the album called heavier is the one with more notes a second in 75 of 100
pairs; 11 judgments settle nothing.

**The page.** The page is a laboratory: six sliders set how much each characteristic counts, and it shows at once in how
many of 100 pairs the setting names the album called heavier, and one band's albums in the order the setting makes of
them. Only one setting was fixed before the judgments were compared, all six the same. A visitor who moves the sliders
until the count is highest has fitted six numbers to 107 judgments, and the count of that setting says less than it
seems to.

**What to keep in mind.**

- Nobody rated anything blind. The judgments are sentences from Wikipedia: some by critics, some by the bands, each
  read by one person. Every one is listed on the page with its words and its article.
- 107 judgments from 69 bands are few. The ranges are wide.
- The six characteristics and the directions of their measures follow the question and were set before the judgments
  were compared. Their grouping was changed once after a first look at the single measures: the first grouping mixed
  the full recording with the separated instruments and lost the judgments about albums without them. So the 70.5 is
  not a clean forecast. The bands left out and the pairs written down beforehand are.
- Everything is taken against the albums of the same years. A listener of today hears a record of 1975 beside one of
  2015; the measures do not.
- An album is heard through two windows of thirty seconds in each of its songs, and its instruments through three
  separated songs at most.

## The anatomy of an album

**The question.** Is there a formula behind a running order? Where do the hard, the soft, the short and the long songs
of an album stand, did the two sides of a vinyl record leave a mark, and can a model put the shuffled songs of an album
back in their order?

**The albums.** 4,064 studio albums of 966 bands, 40,596 songs. An album counts when it is a studio album that
MusicBrainz knows, on one disc, with its songs numbered from 1 without a gap, every song measured, and 6 to 16 songs;
the middle album has 10. Songs at the end that are marked as bonus tracks, live or demo recordings are cut off first.
The orders are those of the copies in the collection.

**How hard a song is.** A song is set against the other songs of its own album. In each of four measures (notes a
second, loudness, brightness, and how evenly the spectrum is filled) its distance from the album's average is taken in
units of the usual distance of that album's songs, and the four are averaged. So nothing here says how hard an album
is; only its shape counts. In the middle case the hardest song of an album stands at +0.98 and the softest at −1.34.
The four measures were chosen by the meaning of the word, before any order was looked at, and nothing was taught. The
ranges say where 95 of 100 values lie when the bands are drawn again. A blind pick names the song at one place in 10.4
of 100 albums.

**The shape.**

| Place | Against the album | Minutes, middle value |
|---|---|---|
| First song | +0.03 (−0.01 to +0.06) | 4.39 |
| First song, albums with an intro left aside | +0.14 (+0.12 to +0.17) | |
| Second song | +0.20 (+0.18 to +0.22) | 4.42 |
| Songs in between | +0.01 (+0.01 to +0.02) | 4.47 |
| Song before the last | −0.06 (−0.08 to −0.03) | 4.57 |
| Last song | −0.27 (−0.30 to −0.24) | 4.89 |

The second song is the hardest place of an album and the last the softest. The first looks average, and is not: 268
albums, one in fifteen, open with a song under two minutes, an intro, and an intro is by far the softest thing on its
album (−1.62; the song after it stands at +0.43). On the other 3,796 albums the first song stands at +0.14 and the
second at +0.19. The second is the harder by 0.05 (0.01 to 0.08).

**Where the extreme songs stand**, of 100 albums:

| Of an album | Is its first | Is its second | Is its last |
|---|---|---|---|
| The longest song | 8.5 (7.6 to 9.5) | 5.2 (4.5 to 5.9) | 24.7 (23.1 to 26.4) |
| The shortest song | 16.5 (15.1 to 18.0) | 9.3 (8.4 to 10.2) | 10.7 (9.7 to 11.7) |
| The softest song | 11.4 (10.0 to 12.8) | 4.6 (4.0 to 5.3) | 19.3 (17.9 to 20.8) |
| The hardest song | 13.2 (12.1 to 14.3) | 13.0 (12.0 to 14.0) | 7.7 (6.9 to 8.6) |

The longest song is the last in one album of four and almost never the second. The last song is also the softest of
its album twice as often as luck would have it, and seldom the hardest. The shortest song is the first in 16.5 of 100:
the intros.

**Two sides.** A vinyl record is turned over, and its second side begins with a song chosen for that. Which song stood
on which side is not in the data, so the second half of the songs stands in for the second side: on albums with an
even number of songs, the first song of the second half is set against the song before it. As a control the same step
is taken one place earlier and one place later.

| Years | Albums with an even number of songs | Step into the second half | One place earlier | One place later | Heavy metal alone |
|---|---|---|---|---|---|
| To 1979 | 137 | +0.27 (+0.06 to +0.48) | −0.12 (−0.36 to +0.10) | −0.25 (−0.44 to −0.07) | +0.53 (+0.22 to +0.87), 52 albums |
| 1980s | 429 | +0.24 (+0.14 to +0.34) | −0.05 (−0.15 to +0.06) | −0.06 (−0.15 to +0.04) | +0.24 (+0.12 to +0.35), 305 albums |
| 1990s | 429 | +0.06 (−0.05 to +0.17) | −0.06 (−0.16 to +0.04) | +0.03 (−0.07 to +0.13) | +0.08 (−0.07 to +0.22), 197 albums |
| 2000s | 490 | +0.03 (−0.07 to +0.12) | −0.08 (−0.17 to +0.01) | +0.02 (−0.07 to +0.11) | +0.09 (−0.04 to +0.22), 201 albums |
| Since 2010 | 745 | +0.10 (+0.02 to +0.17) | −0.09 (−0.17 to −0.01) | −0.04 (−0.11 to +0.04) | +0.09 (−0.02 to +0.20), 329 albums |

On albums up to 1989 the step is +0.24 (+0.15 to +0.33; 566 albums), on albums from 1990 to 2009 it is +0.04 (−0.03 to
+0.11; 919 albums). The fall is 0.21 (0.10 to 0.32). The places beside it show no such step in the 1980s. Heavy metal
alone, the one style with enough albums in every span, shows the same fall, so newer styles are not the reason. What
is not shown is that bands changed their habit: for the 140 bands with such albums in both spans the step is +0.16
before and +0.11 after, a fall of 0.05 with a range from a fall of 0.24 to a rise of 0.14. Newer bands may simply have
had another habit. Since 2010 a small step is back (+0.10, +0.02 to +0.17); no reason is offered for it.

**The first two songs.** Which of the two is the harder one, on albums that do not open with an intro, and how often an
album does:

| Style | Albums | First song | Second song | First minus second | Open with an intro, of 100 | Last song | Longest song is last, of 100 | Last song and the others, minutes |
|---|---|---|---|---|---|---|---|---|
| Rock | 128 | +0.27 | −0.04 | +0.31 (+0.12 to +0.49) | 1.6 | −0.06 (−0.22 to +0.12) | 25.0 | 4.39 and 3.91 |
| Proto-metal and hard rock | 75 | +0.26 | +0.07 | +0.18 (+0.01 to +0.34) | 1.3 | −0.22 (−0.37 to −0.06) | 17.3 | 4.92 and 4.47 |
| Heavy metal | 1,961 | +0.20 | +0.18 | +0.01 (−0.03 to +0.06) | 6.4 | −0.28 (−0.33 to −0.24) | 23.8 | 4.73 and 4.34 |
| Doom | 385 | +0.16 | +0.16 | 0.00 (−0.11 to +0.11) | 5.7 | −0.30 (−0.39 to −0.21) | 32.5 | 6.60 and 5.41 |
| Progressive | 202 | +0.16 | +0.21 | −0.05 (−0.20 to +0.10) | 5.9 | −0.27 (−0.41 to −0.14) | 27.7 | 5.71 and 5.02 |
| Thrash and speed | 398 | +0.12 | +0.19 | −0.07 (−0.17 to +0.03) | 4.0 | −0.09 (−0.17 to −0.02) | 21.6 | 4.63 and 4.39 |
| Death | 164 | +0.01 | +0.13 | −0.12 (−0.34 to +0.10) | 9.1 | −0.35 (−0.51 to −0.17) | 22.6 | 4.49 and 4.25 |
| Power | 432 | +0.03 | +0.29 | −0.26 (−0.38 to −0.15) | 11.3 | −0.29 (−0.38 to −0.20) | 26.6 | 5.15 and 4.67 |
| Black, folk, Viking | 258 | −0.07 | +0.23 | −0.30 (−0.47 to −0.15) | 8.9 | −0.36 (−0.45 to −0.27) | 22.9 | 5.03 and 4.76 |
| Other | 61 | −0.13 | +0.35 | −0.48 (−0.73 to −0.24) | 4.9 | −0.34 (−0.61 to −0.09) | 23.0 | 4.83 and 4.50 |

| Years | Albums | First song | Second song | First minus second | Open with an intro, of 100 | Last song longer than the others by, seconds |
|---|---|---|---|---|---|---|
| To 1979 | 241 | +0.22 | +0.03 | +0.19 (+0.08 to +0.29) | 1.2 | 36 |
| 1980s | 830 | +0.22 | +0.17 | +0.05 (−0.01 to +0.11) | 3.3 | 25 |
| 1990s | 774 | +0.10 | +0.22 | −0.12 (−0.20 to −0.04) | 7.6 | 13 |
| 2000s | 882 | +0.10 | +0.20 | −0.10 (−0.17 to −0.02) | 8.6 | 25 |
| Since 2010 | 1,337 | +0.13 | +0.20 | −0.08 (−0.14 to −0.02) | 7.7 | 35 |

In rock and in proto-metal and hard rock the first song is the harder one. In power metal and in black, folk and
Viking metal it is the second, and these are also the styles of intros. In heavy metal, doom, thrash, progressive and
death metal no difference can be measured. Before 1980 the first song leads the second by 0.19; since 1990 it trails by
0.09. That looks like a change of habit and mostly is not one. With every album given the mean of its style, the mix of
styles alone makes a lead of 0.14 before 1980 and a deficit of 0.07 since 1990: about three quarters of the
difference. And for the 269 bands with albums on both sides of 1990 the lead moved by +0.03 (−0.07 to +0.13).

Nearly every style ends softly. Thrash ends only a little softer than it runs, and for rock no softer end can be
measured. Doom keeps the long last song most: it is the longest of the album in a third of the albums.

**Can a model order an album?** A model learns, from four fifths of the bands, three things about a song from how it
stands inside its album: whether it is the first, whether it is the last, and where among the others it stands. It
knows seven measures of a song against its album (the four above, tempo, the peaks above the mean level and the
length), the figure of hardness, whether the song is the album's hardest, softest, longest or shortest, and whether it
is shorter than two minutes. All of it is given a second time for albums up to 1989, so that the years of the record
can have habits of their own. For an album of a band it has not seen, it takes the pair of songs it likes best as
first and last, and orders the others by the place it expects.

| Years | Albums | Names the first song, of 100 | Names the last song, of 100 | Agreement of the order |
|---|---|---|---|---|
| To 1979 | 241 | 13.7 | 22.8 | 0.09 |
| 1980s | 830 | 17.2 | 23.6 | 0.12 |
| 1990s | 774 | 15.0 | 22.5 | 0.13 |
| 2000s | 882 | 18.6 | 26.1 | 0.17 |
| Since 2010 | 1,337 | 17.8 | 28.3 | 0.17 |
| All | 4,064 | 17.1 (15.8 to 18.5) | 25.4 (23.8 to 27.1) | 0.15 (0.14 to 0.16) |

It names the last song in 25.4 of 100 albums and the first in 17.1, both in 4.4; a blind pick names one in 10.4. Its
order agrees with the album's with a rank correlation of 0.15, and it puts 34.1 of 100 songs within one place of where
they stand, where shuffling puts 28.7. The end of an album can be heard in its songs, the beginning a little, and the
order in between hardly at all. By style, the last song of a doom album is found most often (31.9 of 100) and the order
of a thrash album least (0.07).

**Albums many know.** Among the 770 albums of eight songs or more that at least 500 people have played on ListenBrainz
(bands filed under rock or under no metal style left aside), the model's order comes closest to Voivod, War and Pain
(+0.87), Ulver, Liminal Animals (+0.82), Powerwolf, Return in Bloodred (+0.82), Korpiklaani, Ukon wacka (+0.81),
Coroner, Mental Vortex (+0.79) and Deep Purple, Come Taste the Band (+0.78). It runs most against AC/DC, Flick of the
Switch (−0.82), Electric Wizard, Time to Die (−0.78), Saxon, Destiny (−0.77), Destruction, Eternal Devastation (−0.76),
Iron Maiden, Iron Maiden (−0.74) and Enslaved, Utgard (−0.70). The page shows twelve of each. The second list is no
list of faults: those albums are put together differently.

**The page.** The page is an album sequencer. It draws one album as bars along its playing time, each as wide as the
song is long and as high as it is hard against the others, in the order of the album or in the order the model gives
its shuffled songs, for every album of every band.

**What to keep in mind.**

- The orders are those of the copies in the collection. A later edition can add songs at the end or change the order.
  Songs at the end that are marked as bonus tracks, live or demo recordings were cut off; others cannot be told from
  the album's own.
- An intro is taken to be a first song under two minutes. A longer intro is not recognised, and a short first song that
  is no intro is taken for one.
- A song is heard through two windows of thirty seconds, so a short intro is heard whole and a long song is sampled.
- The second half of the songs stands in for the second side of a record.
- A difference between spans of years is first of all a difference between other bands and other styles. Where a
  change is claimed here, it was looked for inside heavy metal alone and inside the same bands, and the text says where
  it could not be shown.
- Five spans of years, ten styles and several places make many comparisons. A single row near its limit proves little.

## The ship of Theseus

**The question.** A band replaces its members one by one. Is it still the same band? And what moves its sound further:
new people, or the years?

**The albums.** 3,911 studio albums of 978 bands that have separated songs: three songs an album in most cases, in the
sample of 17 December. An album is the mean of its separated songs, two or more, on the whole recording and on each of
four separated instruments (voice, guitars, bass, drums). Every two albums of one band are a pair: 11,250 pairs.

**The measure.** The measure of the dream band and of the fingerprints: on every part, the directions in which bands
differ. It is always taught on other bands than the one it is used on (the bands are dealt into five parts, and bands
that share a musician stay together). The distance between two albums is 1 minus the cosine of their vectors. It is
read on a scale of its own for every part. 0 is where two albums of one band stand that came out a year apart at most
with the same player (0.428 for the whole recording). 100 is where two albums of different bands of one style stand,
from within three years of each other and measured with the same taught measure (0.750). Two albums of different bands
sixteen years apart stand at 165 on this scale, so the 100 is a band of the same day.

**Who played.** MusicBrainz lists the members of a band with their instruments and years. 2,616 musicians in 492 of
the bands hold one of four roles: lead vocals, guitar, bass, drums. A member belongs to an album when the album's year
lies between the member's first and last year in the band. Between two albums a role *stayed* when the same people
hold it on both and none of them joined or left in one of the two years; it *changed* when nobody holds it on both;
everything between is *partly*, and counts half. A guest is no member. A member without an instrument gets the one the
same person holds in other bands, when that is one only. All four roles are known for 4,136 pairs of 154 bands. As a
stricter reading, only the 205 bands count in whose list every member has an instrument and a first year.

**The years and the people.** How far two albums stand apart, by the years between them and by how many of the four
roles were replaced (pairs in brackets; empty where there are fewer than 20):

| Replaced | 0 to 1 years | 2 to 3 | 4 to 6 | 7 to 10 | 11 to 15 | 16 and more | Added at equal years apart |
|---|---|---|---|---|---|---|---|
| Nobody | 0.0 (127) | −0.7 (241) | 22.0 (201) | 24.9 (119) | 39.4 (61) | 110.9 (61) |  |
| One role | 6.5 (116) | 19.0 (237) | 26.0 (238) | 41.1 (162) | 66.2 (150) | 98.8 (223) | +9.1 (−4.8 to +23.1) |
| Two roles | 4.3 (46) | 37.1 (135) | 43.6 (196) | 55.9 (204) | 80.6 (207) | 112.5 (418) | +20.7 (+6.7 to +34.0) |
| Three or four |  | 12.2 (49) | 35.1 (98) | 59.9 (139) | 83.7 (159) | 121.0 (494) | +19.8 (+3.9 to +35.0) |

The last column sets every pair against the pairs of the same span of years in which nobody was replaced. Two or more
roles replaced, taken together: +20.3 (+7.5 to +31.5). With their ranges:

| Years apart | Pairs | Bands | Nobody replaced | Two or more replaced |
|---|---|---|---|---|
| 0 to 1 | 127 and 50 | 62 and 29 | 0.0 (−15.5 to 16.0) | 1.2 (−26.3 to 34.8) |
| 2 to 3 | 241 and 184 | 94 and 77 | −0.7 (−13.8 to 13.1) | 30.5 (12.6 to 49.1) |
| 4 to 6 | 201 and 294 | 62 and 90 | 22.0 (6.9 to 39.1) | 40.7 (27.1 to 53.8) |
| 7 to 10 | 119 and 343 | 41 and 85 | 24.9 (−0.7 to 50.5) | 57.5 (45.2 to 70.9) |
| 11 to 15 | 61 and 366 | 20 and 75 | 39.4 (−0.5 to 75.2) | 81.9 (66.5 to 97.4) |
| 16 and more | 61 and 912 | 11 and 78 | 110.9 (53.8 to 144.9) | 117.1 (100.3 to 132.9) |

A band that keeps its people does not move for three years, then moves slowly, and after sixteen years stands where
another band of its old day stands. Replacing two or more of the four adds about 20 points at any of these distances,
which is what four to ten years add to a band that replaced nobody. After sixteen years the rows no longer differ.
Few bands keep all four for sixteen years (61 pairs of 11 bands), so that one figure is wide.

The same inside bands, with all pairs at once: the distance on the logarithm of the years and on the share of the four
roles replaced, every band against its own mean. One unit of the logarithm is worth 36.9 points (31.0 to 42.6); all
four replaced against none, 44.3 (23.2 to 66.3). With the lists read strictly: 37.4 and 48.4 (21.6 to 72.5).

**Which change is heard.** Pairs between which the holders of one role changed while at least one other role stayed.
The role's own separated instrument is set against the instruments of the roles that stayed, both against pairs of the
same years apart in which the holders stayed. The four instruments are compared in the distances as they are (their
spreads are the same, 0.255 to 0.257) and written in points of the role's own scale. The difference is taken against
the same difference in pairs where the role stayed, which is what the two instruments differ by without any change.

| Who changed | Pairs | Bands | Own instrument | Instruments of those who stayed | Difference | The same, lists read strictly | Bands, read strictly |
|---|---|---|---|---|---|---|---|
| Singer | 610 | 56 | +38.3 (+25.0 to +52.6) | +13.8 (−1.1 to +28.8) | +29.0 (+11.8 to +44.6) | +24.2 (+4.1 to +41.0) | 40 |
| Guitarists | 515 | 42 | +14.7 (−8.0 to +33.2) | −0.7 (−13.2 to +13.0) | +11.3 (−5.8 to +26.8) | +11.7 (−8.8 to +29.4) | 30 |
| Bassist | 936 | 70 | +23.6 (+9.2 to +37.4) | +13.2 (−2.8 to +27.9) | +7.1 (−6.5 to +20.9) | +9.5 (−5.8 to +25.7) | 49 |
| Drummer | 1,461 | 89 | +21.1 (+8.6 to +32.3) | +11.3 (−1.0 to +22.2) | +10.9 (+0.4 to +20.9) | +6.3 (−4.3 to +16.4) | 65 |

Only the singer's change is heard on the singer's own part beyond doubt. The drummer's passes by a hair and fails with
the strict lists; the guitarists' and the bassist's do not pass. This agrees with the study of musicians above, which
asked the opposite question (does the sound follow the musician into the next band?) and found it for singers and
guitarists.

**Those who stay.** The instrument of a role that stayed, in pairs where at least one other role changed, against pairs
of the same years apart without that:

| Who stayed | Pairs | Bands | Own instrument, beyond what the years do |
|---|---|---|---|
| Singer | 1,333 | 96 | +2.8 (−9.4 to +14.6) |
| Guitarists | 867 | 86 | +3.6 (−12.0 to +19.4) |
| Bassist | 1,191 | 82 | +6.1 (−10.8 to +22.4) |
| Drummer | 767 | 84 | +8.9 (−5.2 to +21.4) |

No range clears none: when somebody leaves, the instruments of the others stay where they were.

**Single bands.** The page shows every album of a band against the band's first two albums. How far can one such
value be trusted? An album was read twice, against the band's first album and against its second: the two readings
agree with a correlation of 0.72 (2,215 albums), and their mean, which the page shows, is good to about 0.84. A band was
read twice as well, its first against its last album and its second against the one before the last: 0.58 (394
bands), and about 0.85 for the mean of the four pairs the page uses.

70 bands with an album that at least 500 people have played on ListenBrainz have all four roles on record and eight
years or more between their first and their last album. 23 of them replaced three or four of the four roles. Between
their first two and their last two albums they stand 0.3 points further than is usual for their years (−29.3 to
+27.8); the 11 that replaced one role at most, 2.6 points less (−45.3 to +34.1). AC/DC replaced three of four and
stands at 37 where 108 is usual; Rush replaced its drummer only and stands at 153.

**The page.** One band along its years: its albums as dots, how far each stands from the band's first two, on the
whole recording or on one instrument; a dashed line of what is usual after that many years; and under them the members
as bars on their years in the band, role by role. For 537 bands with three studio albums or more; the members' years
are there for 298 of them.

**What to keep in mind.**

- Who played is a list of members by years, not the credits of an album. A change in the year of an album can fall on
  the wrong side. The lists are complete for some bands only, and those are the better known ones.
- Guests are left out, and so is every instrument but the four. Keyboards are heard in the part called guitars.
- An album is heard through three songs. A single pair of albums has a spread of about 80 points on the scale.
- A year holds everything that changes with time: the people grow older, and so do the studio, the producer and the
  fashion. A new member often comes with a new producer, and the two cannot be told apart here.
- The measure was taught to tell bands apart. What a band changes without becoming less itself, it does not see.
- The separated instruments are those of 17 December; the albums added since then come with the next data update.

## Private part

Another product of the same data, the gaps of the collection and recommendations for it, is private and is not part
of the website or of the public repository.
