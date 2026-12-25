# Metal lineage

**Which metal bands influenced which, measured from the audio.**

Black Sabbath set down the sound of traditional doom around 1970. When a band from 1984 plays slow, down-tuned,
tritone-heavy riffs under a wailing clean voice, most listeners say it was influenced by Black Sabbath. This project
asks whether a computer can reach that conclusion from the recordings alone, for every pair of bands in a large
metal data set, and whether it can then point at influences that nobody has written down.

Project page with the lineage map, a page for every band, and the results:
**https://omaressam.web.app/metal-lineage/**

> Status: the main run is finished (18 November 2026) and was brought up to date three times in December 2026; the
> numbers below are from the last run, of 25 December. The tracing of each style to its first recordings is still
> open. The stage tracker is in [`status/stages.json`](status/stages.json).

## Results in short

Tested on bands the model never saw (five folds grouped by the later band; 410 bands with a documented influence, about
550 earlier candidates each):

| | AUC per later band | AUC per earlier band (fame cannot help) | Documented influences in the first 10 |
|---|---:|---:|---:|
| Context alone (genre family, era, country) | 0.697 | 0.619 | 16 % |
| Raw sound similarity, no training | 0.691 | 0.700 | 13 % |
| Audio and context | 0.833 | 0.738 | 31 % |
| Fame alone (the most-cited earlier bands) | 0.860 | not applicable | 36 % |
| Fame and the audio model, combined | 0.900 | 0.685 | 42 % |

- The sound carries the family tree, fame explains the written record even better, and the two together do best.
- With fame taken out of the test, the audio still works (0.74). Of the separated instruments, guitars carry the most
  signal (0.66), then drums (0.62), vocals (0.61) and bass (0.59); together 0.67, short of the full recording.
- The proposed links are weaker than the ranking numbers suggest: of thirty checked by hand on 22 December against
  interviews and reviews, eight had written support, nine were plausible but unverified, and thirteen were probably
  wrong. The list has been drawn up again since, and the new one has not been checked.
- Each proposed link is the average of ten training runs and says in how many of them it came out. Averaging makes the
  list steadier (after the same small update of the data 52 % of the links stayed, against 35 % for a single run), not
  more accurate. After the larger update of 25 December 41 % came back.
- 605 of the 1,300 proposals start from a band that no source names as an influence on anyone. They are marked on the
  map and the band pages, not removed: of the eleven I checked on 22 December, none had written support and seven were
  probably wrong.
- Three flaws that flattered the model were found and removed on the way (a fame proxy in the context features, a
  track-match number that grew with catalogue size, and missing instrument values that gave away who is widely cited).
  They are written up in [`docs/06-model-and-evaluation.md`](docs/06-model-and-evaluation.md), with the full table.

## Further analyses

Fourteen more results from the same measurements, each with its own page on the site and its method in
[`docs/11-further-analyses.md`](docs/11-further-analyses.md):

- **What would your dream band sound like?** Pick a singer, and a band for the guitars, the bass, the drums and the
  atmosphere, set how much each counts, and the page finds the real bands closest to the combination, and songs to start
  with. Tested on 71 bands whose members also recorded with other bands: given only those other bands, the search puts
  the real one among the first ten of about 1,200 in 22 cases. Luck would manage less than one.
- **Can AI recognise a band without its singer?** 5,291 albums, each played once to a recogniser that knew the band only
  from its other albums, with about 1,170 bands to choose from. It names the right band for 43 % of them from the
  separated voice, guitars, bass and drums together, for 30 % without the singer, and for 23 % from the voice alone.
  When a band changes its singer, its voice finds it far less often (15 albums of 100 against 40), its instruments as
  often as before. The page draws every band as four fingerprints and lets you take them away one by one.
- **How few albums cover all of metal?** Any of 4,873 studio albums can go on the shelf. To be covered are 3,200 songs,
  400 from each of eight styles; a song counts when an album on the shelf sounds as close to it as the songs of one
  album do to each other. 25 chosen albums cover about half, 25 drawn at random 33 %, the 25 best known 15 %. The page
  builds the shelf, takes in the albums you own, and names the one that would add the most.
- **Do the two halves of a song sound alike?** Every track is measured in two windows, near one third and near two
  thirds of its length; here the two are compared, for 58,244 songs. In four songs of five they are closer to each other
  than to another song of the same album, and from about eight minutes on a song is as far from itself as from its
  neighbours. In the separated recordings singing falls from 60 % of the first window to 36 % of the second and lead
  guitar rises from 22 % to 30 %; the lead guitar dipped in the 1990s and came back. Tested against changes known from
  the separated instruments (right in 79 of 100 pairs) and on 40 well-known songs written down beforehand, misses
  included.
- **When a band changes its sound, do listeners follow?** Every studio album is described by the mix of styles a model
  hears in it and set against the band's first two albums, for 4,380 albums by 627 bands. Inside a band, an album that
  stands further from the early sound has no fewer listeners today (+2 % for 20 points of 100, between 4 % fewer and 9 %
  more). What decides is the album's place in the catalogue: the first three have a quarter to a third more listeners
  than the band's average album. A large step from the album before goes with about 6 % fewer. Tested against the styles
  that people give the albums (right in 66 of 100 pairs) and on 18 well-known albums written down beforehand, misses
  included.
- **What makes metal heavy?** Nobody was asked: the ground truth is 107 albums that their Wikipedia articles call
  heavier or softer than another album of the same band, each sentence read by hand. An album called heavier has more
  notes a second (69 of 100 pairs) and no higher tempo (51), more bass, more top end and riffs that move by a semitone
  more often. Six such characteristics, counted the same, name the heavier album in 70 of 100 pairs (63 to 78), and in
  16 of 20 well-known pairs written down beforehand. Weights taught from the judgments do worse on bands not seen (64).
  The sum works inside a band and fails between styles: it calls doom light. The page is a laboratory where a visitor
  sets the six and sees how many judgments the setting gets right.
- **Is there a formula behind a running order?** 4,064 studio albums, song by song in their order, each song set against
  the other songs of its own album. An album is hardest in its first two songs and softest at its last, and the longest
  song is the last in one album of four. On albums up to 1989 the first song of the second half is harder than the song
  before it (+0.24, between +0.15 and +0.33): the second side of a record beginning. From 1990 to 2009 that step is
  gone. Which of the first two songs is the harder one depends on the style, and what looks like a change over the years
  is mostly the mix of styles; the same bands did not change. A model that has learned these habits names the last song
  of an album by a band it has not heard in 25 of 100 albums and the first in 17, where a blind pick gets 10. Of the
  order in between it knows almost nothing. The page draws any album as bars along its playing time, in its own order
  and in the model's.
- **Is it still the same band?** Every two albums of one band: how far apart they sound, how many years lie between
  them, and who of the singer, the guitarists, the bassist and the drummer was replaced in between (MusicBrainz's lists
  of members; all four roles known for 170 bands). On a scale where 0 is two albums a year apart with the same players
  and 100 another band of the same style and time, a band that replaced two or more of the four stands 18 points further
  from its earlier album (7 to 29), which is what four to ten years do to a band that replaced nobody. After sixteen
  years a band stands at about 94, whoever plays. Only a change of singer is clearly heard on its own separated part (31
  points more than the instruments of those who stayed, 16 to 45). The page lays a band out along its years: its albums
  as dots, its members as bars.
- **How much of each style lives inside a band?** A model learned from the sound of an album which style words the users
  of Discogs give it, and was then asked about 1,025 bands it had never heard. For 77 of 100 albums the style it hears
  most is one that people gave; always saying heavy metal would be right for 54. Its shares can be taken at their word:
  where it says 25 per cent, people say 28. Of an album that people call death, black or doom metal and one they do not,
  it picks the right one in 96 or 97 of 100 pairs; for progressive metal in 80 and for speed metal in 81, because by ear
  both are mostly heavy metal. The page is a report for every band and each of its albums: by ear, by the people's word,
  and what is usual.
- **When did metal lose the blues?** A blues shuffle has a beat that divides in three, and a blues riff stands on the
  notes of the blues scale. A small model learned to hear the first from made-up drum parts and well-known songs, and
  was right for 123 of 132 songs it had not learned from; the second is read from the separated bass and guitars. The
  beat went first: from 25 of 100 rock and heavy metal songs in the early seventies to 10 in the late eighties, with
  half of the fall over by 1975. The notes stayed: a heavy metal riff still spends 58 per cent of its time away from
  home on them, and only thrash and death metal moved to darker ones. The shuffle found a new home in stoner doom,
  with 32 of 100 songs. The page draws the riffs of every band on the neck of a guitar.
- **Can you hear where a band comes from?** Two metal bands of one style and one time, from two countries, and a model
  that has heard neither has to say which is which. A coin is right 50 times in 100. Around 1981 the model is right 82
  times, around 1990 it is 63, and since 2015 it can no longer be told from the coin. It is not only that new bands
  sound alike: the bands of the early eighties lost their own accent as well. Part of it was the singing, high in
  America, and the drums, with a clearer beat in Germany. The page draws the US, the UK and Germany as a map with
  borders as thick as they can be heard, and lets you follow 956 bands across it, album by album.
- **How the sound changed.** Across 5,900 studio releases, the typical release of the 2000s is about 5 dB louder than
  one of the 1970s; high singing tripled in the 1980s; clean singing fell from 75 % to 52 % by the 1990s; lead guitar
  dipped in the 1990s and came back.
- **Novelty and legacy.** How new each band sounded against what came before, and how much of what came later sounds
  like it. Clear by style and starting year (the thrash bands of 1981 to 1984 are the most novel group); unreliable for
  single bands, and the page says so.
- **Does the sound follow the musician?** Inside one band, recordings with a musician against recordings without,
  compared with the musician's other band, on the separated instruments, over 612 cases: a small, measurable effect for
  guitarists, nearly as large but not certain for singers, too small to be sure of for drummers, none for bassists.

## The idea

1. **Listen to every band.** Two 30-second windows of every track (one where the first riff and verse usually sit, one
   where the solo usually sits) get a pretrained music embedding and about 130 named descriptors: tempo and pulse, how
   the riff roots move (tritones, semitone steps, minor thirds), register and tuning, brightness, dynamics.
2. **Take the band apart.** A sample of each band's tracks is separated into drums, bass, guitars and vocals. Each
   instrument is measured on its own: double-bass drumming, riff movement and picking rate, lead-guitar activity, vocal
   register and how pitched or harsh the voice is.
3. **Learn from what is documented.** Each band is matched to MusicBrainz, Wikidata and Wikipedia. Statements of
   influence ("their main influences were Black Sabbath, Judas Priest ..."), names taken from another band's songs, and
   recorded cover versions are collected with their sources, from the articles of the bands and of their albums and
   songs: about 1,500 cited pairs.
4. **Score ordered pairs, honestly.** A model scores (earlier band, later band) from the audio measurements. It is
   trained on the documented pairs, evaluated on bands it has never seen, and reported next to simple baselines (fame
   alone; same genre and era). Only then does it rank the undocumented pairs, and a sample of its proposals is checked
   by hand.

One rule runs through everything: **time only runs forward.** A band is compared with what other bands had released
before its own first record, never with what came later.

## The data set

| | |
|---|---|
| Bands with measured audio | 1,305 |
| Tracks measured | 62,498, from 6,434 releases |
| Tracks separated into instruments | 17,294 |
| Years | 1960s to 2020s |
| Bands matched to MusicBrainz | 1,260 |
| Documented influence pairs | 1,836, of which 1,562 with firm evidence |
| Proposed links | 1,300, for 637 bands |

It is drawn from my own collection, so it follows one listener's taste: deep on traditional heavy metal, the New Wave
of British Heavy Metal, doom, thrash and power metal. **No audio is in this repository, and none is published
anywhere by this project.** The repository holds the code, the method and, as they are produced, derived numbers.

## What is in this repository

| Path | What |
|---|---|
| [`docs/`](docs/01-overview.md) | The method in eleven pages: data set, full-mix analysis, instrument separation, documented influences, model and evaluation, style origins, limitations, glossary, references, further analyses |
| [`pipeline/`](pipeline/README.md) | The code: excerpts, embeddings, descriptors, stem separation, band identities, label extraction, model |
| `pipeline/audiofeat.py` | The named descriptors, full mix and per instrument |
| `pipeline/batch/` | A container recipe for running stem separation as batch tasks |
| `status/` | The stage tracker and project card that the website reads |

## Running it on your own library

You need a music library that the analysis machine can read (the excerpt stage fetches files through
[rclone](https://rclone.org), read-only), a Linux machine with ffmpeg, and one table of your own: the **catalog**,
which says which tracks belong to which band and release ([`pipeline/README.md`](pipeline/README.md) lists its
columns). How a library is organised is personal, so the catalog step is not part of this repository.

```bash
bash pipeline/setup_env.sh                      # Python environment: CPU torch, Demucs, Essentia, librosa
bash pipeline/get_models.sh                     # pretrained models
# write out/catalog/tracks.parquet, albums.csv and bands.csv for your library (see pipeline/README.md)
python pipeline/stage_a_excerpts.py             # two 30 s windows per track, cached; the source is never kept
python pipeline/stage_b_embed.py                # embeddings
python pipeline/stage_b_handcrafted.py          # named descriptors
python pipeline/stage_c_stems.py                # drums, bass, guitars, vocals
python pipeline/stage_d_stemfeat.py             # per-instrument descriptors
python pipeline/resolve_bands.py out/catalog/bands.csv labels  # MusicBrainz identities
python pipeline/verify_identities.py out/catalog labels        # checked against the titles you hold
python pipeline/fetch_wiki_local.py labels/band_entities_mb.csv labels
python pipeline/extract_labels.py out/catalog labels           # documented influences, with citations
python pipeline/model.py dataset && python pipeline/model.py pairs && python pipeline/model.py eval
python pipeline/feature_auc.py                  # what each single feature says, with and without fame
```

Every stage is resumable. On CPUs, separation costs about three seconds of computing per second of audio on one
core and is the bulk of the work; [`docs/04-instrument-separation.md`](docs/04-instrument-separation.md) explains the
sampling that keeps it affordable.

## Built with

Python, PyTorch, [Demucs](https://github.com/adefossez/demucs), [Essentia](https://essentia.upf.edu) Discogs-EffNet
models, [librosa](https://librosa.org), LightGBM, scikit-learn, pandas; MusicBrainz, Wikidata and Wikipedia for the
public knowledge. Full references are in [`docs/10-references.md`](docs/10-references.md).

## Limits, in one paragraph

Similar sound is evidence of influence, not proof: two bands can resemble each other because both learned from a
third, and a band can name an influence that left no trace in its sound. The documented pairs are incomplete and
favour famous bands. The evaluation is built around both problems, and
[`docs/08-limitations.md`](docs/08-limitations.md) lists the rest.

## Licence

Code: MIT, see [LICENSE](LICENSE). The pretrained Essentia models are licensed CC BY-NC-SA 4.0 by their authors.
Text from Wikipedia quoted in derived data is CC BY-SA 4.0 and keeps its source link.
