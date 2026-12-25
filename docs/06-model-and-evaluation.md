# 6. Model and evaluation

*Status: the main run of 18 November 2026 is complete, and the model was trained again on 15 December 2026 with the
albums added since then, on 17 December 2026 once the rest of their sample was separated into instruments, and on 25
December 2026 with more albums and with corrected identities, years and documented influences (1,305 bands, 410 test
bands, 825,919 pairs, 17,294 tracks with separated instruments). The results below are from the run of 25 December. The
account of the earlier runs, and the two checks by hand, are as they happened: the second check belongs to the list of
22 December.*

## The unit: an ordered pair

The model looks at an ordered pair (A, B) where A's first release is earlier than B's, and answers: does B's music show
A's influence? There are 825,919 such pairs among the 1,305 bands with measured audio.

## Time-aware band profiles

A band changes, and an influence can only come from what already existed. So the two sides of a pair are not the
bands' whole catalogues:

- **B, the later band,** is represented by its formative period: its first release year and the four years after.
- **A, the earlier band,** is represented by what it had released **before B's first release**. For Candlemass
  (1986), Black Sabbath means the albums up to 1983, not the 1990s ones.

If the data set holds nothing of A from before B's start, A's earliest release stands in and the pair is flagged.

## Pair features

Every family of measurements gives two numbers for a pair, each also expressed relative to the two bands' usual
level (some later bands resemble everything before them, and some early bands resemble everything after them).

| Number | Question it answers |
|---|---|
| Profile similarity | Is B's average early sound close to A's average sound at the time? |
| Track match | Do B's individual early tracks each have a close counterpart among A's earlier tracks? (A band can borrow one side of another band, the ballads or the fast songs, without resembling it on average.) |

The track match is **not** the best match over all of A's tracks. That number grows with the size of A's catalogue,
so a band with three hundred tracks would look like an influence on everybody (see "What went wrong along the way").
It is the expected best match among five of A's tracks drawn at random, computed exactly from the sorted
similarities, which does not depend on how many tracks A has.

The families:

| Group | Families |
|---|---|
| Overall sound | style embedding, artist embedding, the 400 style activations, timbre descriptors |
| Rhythm and drums | rhythm descriptors, drum-stem embedding, drum descriptors |
| Riffs and guitars | harmony and riff descriptors, guitar-stem embedding, guitar descriptors |
| Lead guitar | lead descriptors |
| Bass | bass-stem embedding, bass descriptors |
| Vocals | vocal-stem embedding, vocal descriptors |
| Production | loudness and dynamics (kept separate: it tracks the decade, not the style) |
| Context (not audio) | years between the two first releases, the later band's first year, same country, same genre family |

## Learning

Gradient-boosted trees (LightGBM) are trained to separate documented pairs from undocumented ones.

- **Positives:** the documented pairs with firm evidence (1,473 of them join two bands with measured audio in the right
  order, the earlier band first).
- **Negatives:** forty undocumented pairs for every documented one, drawn at random from all pairs whose later band has
  at least one documented influence. They are *unlabeled*, not known negatives, since a missing statement does not mean
  no influence. This is the standard positive-and-unlabeled setting, and it is why the evaluation uses ranking measures.
- **One draw or ten:** every model in the results table below is trained on one such draw of undocumented pairs. The
  model that proposes links is trained ten times, each time on another draw, and a pair's score is the mean of the ten
  (the reason is under "How often proposals come back").

## Evaluation

**Protocol.** Five-fold cross-validation grouped by the later band: all pairs of a given later band are in the same
fold, so every band whose influences are ranked was never seen in training. For each of the 410 held-out bands that have
a documented influence, all earlier bands (about 550 on average) are ranked by score, and the documented influences
should come out near the top.

**Measures.**

| Measure | Meaning |
|---|---|
| Mean average precision | Overall quality of the ranking |
| Recall at 10 and at 50 | Share of a band's documented influences found among the top 10 and top 50 candidates |
| AUC per later band | Chance that a documented influence is scored above an undocumented earlier band |
| AUC per earlier band | For one much-cited band at a time: are its documented followers scored above the other later bands? Fame cannot help here, because the source is the same for every pair compared |

## Results

<!-- site:omit -->
| | MAP | Top 10 | Top 50 | AUC per later band | AUC per earlier band |
|---|---:|---:|---:|---:|---:|
| **Baselines** | | | | | |
| Context alone (same genre family, era, country) | 0.089 | 16 % | 42 % | 0.697 | 0.619 |
| Raw sound similarity, no training | 0.081 | 13 % | 40 % | 0.691 | 0.700 |
| Fame alone (the most-cited earlier bands) | 0.234 | 36 % | 72 % | 0.860 | not applicable |
| **Models** | | | | | |
| Full recordings | 0.119 | 21 % | 51 % | 0.778 | 0.718 |
| Recordings and separated instruments | 0.149 | 24 % | 57 % | 0.800 | 0.714 |
| Audio and context | 0.184 | 31 % | 63 % | 0.833 | **0.738** |
| Audio, context and production | 0.204 | 32 % | 64 % | 0.836 | 0.735 |
| Fame and the audio model, combined | **0.293** | **42 %** | **79 %** | **0.900** | 0.685 |
| **One part at a time** | | | | | |
| Separated instruments only | 0.124 | 20 % | 48 % | 0.757 | 0.673 |
| Guitars only | 0.089 | 15 % | 41 % | 0.711 | 0.659 |
| Drums only | 0.079 | 12 % | 39 % | 0.700 | 0.621 |
| Vocals only | 0.065 | 10 % | 34 % | 0.650 | 0.606 |
| Bass only | 0.077 | 12 % | 34 % | 0.664 | 0.590 |
<!-- /site:omit -->

How to read it:

1. **The sound carries the family tree.** For a band it has never seen, the audio-and-context model places a documented
   influence above an undocumented earlier band 83 times in 100, and finds 31 % of the documented influences in its
   first ten guesses out of about 550 candidates.
2. **Fame is a strong rival.** Ranking earlier bands by how often they are cited, with no audio at all, scores 86. This
   says more about the labels than about music: what gets written down is mostly about famous bands.
3. **The audio adds to fame.** A combination of the two (a logistic regression on the fame count and the audio model's
   score) reaches 90 and finds 42 % in the first ten, against 36 % for fame alone.
4. **With fame taken out, the audio still works.** Looking at one much-cited band at a time, where fame is the same for
   every pair, the model separates that band's documented followers from other later bands at 0.74.
5. **Where the signal is.** The embedding of the full recording carries most of it. Of the separated instruments, the
   guitars tell the most (0.66 on the fame-free measure), then drums (0.62), vocals (0.61) and bass (0.59). All four
   together reach 0.67, short of the full recording's 0.72, and adding them to it does not raise the fame-free score.
   The instruments matter more for explaining a link than for finding it.
6. **The scores rose by a point or so in December.** The program is the same. The labels were read and corrected, and
   there are more albums. Which of the two did it cannot be told from one run, and a step of one point is no more than
   chance can make.

<!-- site:omit -->
**Does the measured similarity agree with listeners?** A separate check that uses no influence labels: are pairs of
bands that listeners treat as similar measured as closer than pairs they do not?

| Measurement | ListenBrainz (21,042 pairs) | Deezer (3,299) | Last.fm (19,674) |
|---|---:|---:|---:|
| Overall style of the recording | 0.741 | 0.826 | 0.787 |
| Artist embedding of the recording | 0.734 | 0.839 | 0.809 |
| Guitars, separated | 0.702 | 0.756 | 0.720 |
| Drums, separated | 0.677 | 0.712 | 0.672 |
| Vocals, separated | 0.620 | 0.634 | 0.603 |
| Timbre descriptors | 0.707 | 0.696 | 0.662 |
| Riff and harmony descriptors | 0.640 | 0.669 | 0.654 |
| Rhythm descriptors | 0.603 | 0.650 | 0.642 |
<!-- /site:omit -->

## What went wrong along the way

Three flaws were found by the fame-free measure and by testing every feature on its own, and fixed before these
numbers. They are worth recording because each one made the model look better than it was.

1. **A hidden fame feature in the context.** The first version let the model see the earlier band's first year and
   catalogue size. It learned "this is Black Sabbath" from them. Both were removed.
2. **Catalogue size inside the track match.** The best match over all of a band's tracks rises with the number of
   tracks. Single-feature test: the instrument track-match features ranked earlier bands for a later band at 0.76 to
   0.81, but ranked later bands for an earlier band at chance. The models then proposed the same few
   large-catalogue bands for everybody. The match was redefined as the expected best of five random tracks.
3. **Missing instruments as a cue.** The non-metal artists kept as background (The Beatles, David Bowie, Bob Dylan
   and about 140 more) had been left out of instrument separation to save computing. They are half of the hundred
   most-cited sources, so "no instrument values" told the model who is widely cited, and the instrument-only models
   scored exactly chance on the fame-free measure. Their tracks were separated as well, and the instrument models
   went from 0.51 to 0.69.

My own first test connection, Black Sabbath to Orchid, shows the effect: an early run ranked Black Sabbath first of all
earlier bands for Orchid, the run after the second fix ranked it fourth, the final November run eleventh of 1,112, the
run of 15 December third of 1,189, and the run of 17 December eighth. Averaged over ten training draws it comes
thirteenth. The ten draws on their own put it anywhere from 8th to 26th, so the eighth place was a lucky one. In the run
of 25 December it is second of 1,192, again the average of ten. Black Sabbath is by now also a documented influence on
Orchid, but a band's own documented influences are never used to score that band. About the top one per cent is the
honest figure; first place was partly Black Sabbath's large catalogue.

## From scores to proposed links

- Every pair gets an **out-of-fold** score: the models that score it were not trained on its later band. The score is
  the mean of ten, one for each training draw.
- **The bar.** For each later band I check the 60 highest-scoring eligible earlier bands. I keep undocumented pairs that
  reach the upper quarter of documented scores and rank in the closest 25 by either style or artist similarity. I take
  up to three matches before merging duplicate band records. This gives 1,300 proposals for 637 bands.
- **The count.** Each proposed link says in how many of the ten training runs it would have come out alone, from 1 to
  10. That shows how steady a link is, not whether it is true (see the second hand check below).
- **The mark.** 605 of the 1,300 links start from a band that no documented link starts from: none of my sources names
  it as an influence on anyone. These links stay in the list and carry a mark, a dotted line on the map and a line of
  text beside the link. The second hand check says why.
- **Drivers.** The contribution of each feature to a score is summed per group, so a proposed link reads "riffs and
  guitars, then vocals" rather than a bare number.
- **Direct or inherited.** If B resembles A, and also resembles C who came between them and who itself resembles A, the
  A-to-B link is marked as inherited through C. Black Sabbath to a 1990s doom band through Candlemass is the typical
  case. 183 of the proposed links are inherited.

### How often proposals come back

Until 22 December the published list came from a single training draw, and it changed a lot from run to run.
Of the 1,587 links proposed on 15 December, 558 (35 %) returned on 17 December, including 56 of the strongest 100.
Only 340 appeared in all three December runs. Scores on documented pairs were steadier, with a rank correlation
of 0.85 between the last two runs.

I reconstructed the earlier run by leaving out the instrument measurements added for 3,504 tracks. I trained
both versions with the same held-out bands and the same sampled pairs in each fold. This reproduced both lists
and every displayed proposal score. Using only the full recordings gave the same 1,875 proposals both times.
The extra measurements alone could reproduce the change. The original runs kept no record of the draws.

Most losses were more than a close call. Of 1,029 missing links, 901 fell below the score threshold and
128 cleared it but ranked outside the first three eligible matches. Only 35 passed the rank tests and missed
the score by at most 0.01. Another 52 passed the score test and came fourth.

**Even with the same recordings, the training sample matters.** On the 17 December data I changed only
which undocumented pairs I drew for training. Four alternative draws kept between 589 and 666 of the
original 1,417 proposals. Just 227 appeared in all five lists.

I then averaged each pair's scores across the five draws before applying the same selection rules on
each date. The earlier list shrank to 1,223 proposals and the later one to 1,205. They shared 590 links
(48 % of the earlier list), compared with 558 (35 %) using a single draw.

**Since 22 December the map shows the average of ten draws.** With ten, the list was 1,128 links on the earlier data and
1,167 on the later, and they shared 591: 52 % of the earlier list. Links that came out in at least eight of the ten runs
on the earlier data stayed in 71 % of cases (317 of 445), the others in 40 % (274 of 683). The average also ranks the
documented influences a little better than one draw does: 27 % of them are among its first ten candidates, against 25 %.

The change had a price. Of the 1,417 links shown before, 774 were still there, 643 were gone and 393 were new, and 110
fewer bands had a proposal. The list also leaned more on the famous: the twenty bands proposed most often as a source
held 31 % of the links, against 26 % before.

**The update of 25 December moved the list more than that.** Of the 1,167 links, 473 came back (41 %), 694 are gone and
827 are new. This time everything changed at once: 10,360 more songs, 37 more bands on the map, corrected identities and
years, and one in ten of the documented pairs the model learns from. Links that had come out in at least eight of the
ten runs stayed in 58 % of cases (225 of 391), the others in 32 % (248 of 776). The twenty bands proposed most often as
a source hold 29 % of the links. Averaging takes the chance out of the training draw. It does not make the list
independent of the data, and a link that keeps returning can still be wrong.

A proposed link is a hypothesis: two bands that sound alike in the way documented influences do. It is shown as a
proposal everywhere, never as a fact.

## First hand check: thirty links of the November list

Thirty proposals of the first run (the fourteen with the highest scores and sixteen drawn at random) were checked against public
sources: interviews, official biographies, reviews and reference works, three or four searches per pair. The check
was done by a separate research pass that was asked to measure, not to confirm.

| Verdict | Meaning | Strongest 14 | Random 16 | All 30 |
|---|---|---:|---:|---:|
| Stated | A source states the influence, or the later band covered the earlier one | 3 | 2 | 5 |
| Compared | Reviewers describe the later band with reference to the earlier one | 1 | 1 | 2 |
| Plausible | Same style and scene, timing fits, nothing written | 5 | 7 | 12 |
| Unlikely | Style, scene or dates do not fit, or a source contradicts it | 5 | 5 | 10 |
| Unclear | The band could not be identified | 0 | 1 | 1 |

So about one proposal in four has written support, four in ten are believable but unverified, and one in three is
probably wrong. The model's score did not separate the good from the bad in this sample: the strongest fourteen did
no better than the random sixteen.

What held up, and what did not:

- **Held up:** a well-known forerunner and a later band in the same lineage. Riot recorded Deep Purple's "Burn" and
  their guitarist named Ritchie Blackmore; Thanatos name Venom among their main early influences; a Dark Angel
  guitarist names Venom among the bands that shaped him.
- **Did not hold up: contemporaries of one scene.** Deep Purple and Black Sabbath, Witchfynde and Blitzkrieg,
  Necrophobic and General Surgery, Lethal and Mystic-Force do sound alike, but the sources describe peers, or a
  shared third influence, and in several cases the dates undercut the direction (General Surgery formed before
  Necrophobic released anything).
- **Did not hold up: an obscure earlier band from another country.** No support at all for six such pairs. An
  influence has to have been heard, and the model does not know how far a record travelled.
- **Contradicted outright:** The Beatles as an influence on High Tide; a reissue review says the band "evinced little
  influence of The Beatles or of pop in general".

| Proposed link (earlier to later) | Verdict | Note |
|---|---|---|
| Deep Purple to Riot | Stated | Riot covered "Burn" (1993); Blackmore among Mark Reale's influences |
| The Beatles to Led Zeppelin | Stated | Jimmy Page on "The Rain Song" quoting "Something"; one song, not the band's sound |
| The Beatles to Van der Graaf Generator | Stated | Peter Hammill: "We were all into the Beatles and Hendrix"; a general remark |
| Venom to Thanatos | Stated | Stephan Gebédi names Venom among the main early influences |
| Venom to Dark Angel | Stated | Eric Meyer names Venom among bands that "had a big impact" on him; one member |
| Deep Purple to Black Sabbath | Compared | Named together as peers; no Sabbath member cites Purple |
| Lethal to Mystic-Force | Compared | A reviewer: "in the vein of Queensrÿche, Fates Warning and Lethal"; near-exact contemporaries |
| Black Sabbath to Mystery Blue | Plausible | Only the general Sabbath lineage |
| Witchfynde to Blitzkrieg | Plausible | Same scene; Blitzkrieg name Blackmore, Zeppelin, Priest |
| Scorpions to Pagan Altar | Plausible | Sources say "Sabbath-school" only |
| Stray to Pagan Altar | Plausible | Both London bands; nothing written |
| Traffic to Black Sabbath | Plausible | Same region; Sabbath cite Cream, Mayall, Jethro Tull |
| Saint Vitus to Hands of Orlac | Plausible | Reviews name Black Sabbath, Mercyful Fate, Uriah Heep |
| Iron Maiden to Witchfinder General | Plausible | Same scene; Phil Cope names only Black Sabbath |
| Anthrax to Patriarch | Plausible | No source names influences |
| Iron Angel to Ranger | Plausible | Ranger praise "Teutonic thrash" but do not name Iron Angel |
| Merciless to Carbonized | Plausible | Same early Swedish scene |
| Exciter to Skelator | Plausible | Members name Manowar, Judas Priest, Iron Maiden |
| Kreator to Desecrator | Plausible | Reviews compare Desecrator to Autopsy, Death, Morgoth |
| The Beatles to High Tide | Unlikely | Contradicted by a reissue review |
| Pÿlon to High Priest of Saturn | Unlikely | The singer names Acid King and Om |
| Lucifer's Friend to Bang | Unlikely | The earlier album was not released in the US until 1973 |
| Necrophobic to General Surgery | Unlikely | General Surgery formed first; a Carcass-inspired project |
| Axxis to Alianza | Unlikely | Different continents; Alianza's models are Dio and Gillan |
| Tvangeste to Dethklok | Unlikely | Dethklok's creator names Metallica, King Diamond, Exodus |
| Jex Thoth to Iron Griffin | Unlikely | Different styles; Iron Griffin cite Judas Priest and 1970s progressive rock |
| Anathema to Rivendell | Unlikely | A one-man epic black and folk metal project |
| DBC to Pariah | Unlikely | Pariah are the renamed Satan, active since 1979 |
| Axe Witch to Turbo | Unlikely | Turbo's founders were inspired by Iron Maiden before Axe Witch formed |
| Battleaxe to Randy | Unclear | The later band could not be identified with confidence |

Two rules would have removed seven of the ten misses in this sample, at the price of three supported links (leave out
pairs whose first releases are within two years of each other, and require that the earlier band had some reach).
Tuning the rules on thirty pairs and then quoting the same thirty would be circular, so they were kept for a fresh
sample: the second check.

## Second hand check: thirty links of the averaged list

On 22 December thirty other links were checked in the same way, with the same five verdicts. They were drawn at random
from the averaged list, ten from each third by the number of training runs a link came out in. The sample and the
rules were fixed before the first search, and the verdicts were written down before the counts and scores were looked at.

| Verdict | Out in 2 to 5 runs | In 6 or 7 | In 8 to 10 | All 30 | First check |
|---|---:|---:|---:|---:|---:|
| Stated | 0 | 2 | 1 | 3 | 5 |
| Compared | 1 | 2 | 2 | 5 | 2 |
| Plausible | 4 | 3 | 2 | 9 | 12 |
| Unlikely | 5 | 3 | 5 | 13 | 10 |
| Unclear | 0 | 0 | 0 | 0 | 1 |

- **The averaged list is steadier, not more accurate.** Eight of the thirty have written support and thirteen are
  probably wrong, against seven and ten in the first check. The difference between the two checks is within chance. For the
  whole list, thirty links only say that between 14 % and 44 % have written support, and between 27 % and 61 % are
  probably wrong.
- **Coming out often does not make a link right.** Five of the ten most frequent links are probably wrong, and five of the
  ten least frequent. Ten links per group can only show a large difference; there was none.
- **Some of the support is thin.** One reviewer hears Blue Öyster Cult in a single song, one comparison is a shop text,
  and Rolling Stone reviewed The Pretty Things and Queen together as peers.
- **The two-year rule is not shown to help.** It would have left out five of these links, three of them wrong and one with
  support. Of the 25 that remain, ten are still wrong.
- **The reach rule looks better.** I took "some reach" to mean that the documented links name the earlier band as an influence on
  at least one other band. The rule would have left out eleven links, seven of them wrong and none with support. Of
  the nineteen that remain, eight have support and six are wrong. Part of that is built in: more is written about
  famous bands, so support for them is easier to find, and how far a record travelled was itself a reason for the
  verdict "unlikely". Used as a filter it would cut the list to 698 links for 434 bands, and it would silence the small
  bands that this project was meant to hear. So the 469 links it would have left out are marked, not removed.

| Proposed link (earlier to later) | Verdict | Runs, of 10 | Note |
|---|---|---:|---|
| Venom to Messiah | Stated | 9 | The reissue label writes of the band's "own fascination with legendary acts like Venom" |
| Deep Purple to Night Sun | Stated | 7 | The guitarist names Ritchie Blackmore as a main influence and Deep Purple as the favourite sound |
| Slayer to Deathrow | Stated | 7 | A reviewer: "They were influenced a lot by Slayer, Venom and Iron Maiden" |
| Blue Öyster Cult to Legend (US, 1979) | Compared | 9 | A reviewer hears Blue Öyster Cult in one song, with three other bands |
| Pink Floyd to Golem | Compared | 8 | A reviewer hears early Pink Floyd, beside Guru Guru and Ash Ra Tempel |
| Deep Purple to Lucifer's Friend | Compared | 6 | Decibel magazine hears Deep Purple in three songs of the debut |
| Fates Warning to Crillson | Compared | 6 | The shop text of the reissue names Fates Warning among the influences the record evokes |
| The Pretty Things to Queen | Compared | 5 | Rolling Stone reviewed both bands together in 1975, as peers; nobody in Queen names them |
| Tygers of Pan Tang to H-Bomb | Plausible | 9 | Described as inspired by the NWOBHM; nobody names the Tygers |
| Spooky Tooth to Stray | Plausible | 8 | Stray opened for Spooky Tooth in London; the guitarist names The Beatles and Steve Winwood |
| Blitzkrieg (GB, 1980) to Dark Angel | Plausible | 7 | The guitarist calls NWOBHM bands the main influences and the band covered "Am I Evil?", but nobody names Blitzkrieg |
| Killer (CH, 1981) to Six Point Six | Plausible | 6 | Neighbouring scenes, similar hard rock and metal; nothing written |
| The Gates of Slumber to Purification | Plausible | 6 | Same style; the singer names Pagan Altar, Saint Vitus, Pentagram, Witchfinder General and Trouble |
| Raven to Znöwhite | Plausible | 5 | Znöwhite played with Raven; the band names Motörhead, Y&T, Saxon and Trust |
| Rivendell to Die Saat | Plausible | 4 | Both mix black metal and folk in the German-speaking underground; nothing written |
| Samson to Running Wild | Plausible | 4 | Running Wild are strongly shaped by the NWOBHM; the band names only Judas Priest |
| Saxon to Brainfever | Plausible | 2 | Reviews hear the NWOBHM in general, Judas Priest and Accept |
| Arcturus to Eluveitie | Unlikely | 8 | Different styles: Eluveitie join Celtic folk to Gothenburg melodic death metal |
| Blitzkrieg (GB, 1980) to Axe Witch | Unlikely | 8 | Axe Witch recorded their first EP in 1981, the year of Blitzkrieg's only early single; they played Trust, Judas Priest, Rush and UFO |
| Buffalo to Ethel the Frog | Unlikely | 8 | Reviews hear British 1970s rock; no sign that the Australian band was known in Hull |
| Excel to Hellbastard | Unlikely | 8 | Hellbastard formed in 1984 to join Crass's politics to Slayer's music, before the Californians were called Excel |
| Hell to Metalian | Unlikely | 8 | Metalian's singer names Judas Priest, Black Sabbath, Motörhead, Iron Maiden and Metallica; Hell's first album came nine years after Metalian formed |
| Loudness to Scatterbrain | Unlikely | 6 | Different styles: Scatterbrain play comic funk and thrash, out of a New York hardcore band |
| Pÿlon to Purification | Unlikely | 6 | The singer names other bands; no sign that the small Swiss band was known in Oregon |
| The Doors to Gentle Giant | Unlikely | 6 | Different styles; Gentle Giant's singer names classical music, jazz, early soul and R&B |
| Bitches Sin to Prowler | Unlikely | 5 | The label compares Prowler to Helstar, Omen, Vicious Rumors and Metal Church; no sign that the British band was known there |
| Death SS to Arkona | Unlikely | 5 | Different styles; Arkona's guitarist listens to Darkthrone, Immortal and Gorgoroth |
| Sarcofagus to Attack | Unlikely | 5 | Attack's founder was inspired by Jethro Tull, Led Zeppelin and Rush; Sarcofagus were little known even in Finland |
| Edguy to Andre Matos | Unlikely | 4 | The other way round: Edguy's singer names Andre Matos and Angra's first album as an inspiration |
| Expulsion to General Surgery | Unlikely | 4 | General Surgery formed in late 1988 under the influence of Carcass, before Expulsion's first recording |

**What became of the thirty.** The list of 25 December was drawn up without looking at these verdicts. Of the eight
links with support five are still in it, of the nine plausible ones five, of the thirteen that are probably wrong two.
That points the right way, but thirty links are too few to call it progress, and the new list has not been checked by
hand.

The practical reading of both checks: the proposals are a list of places to listen, and the documented links on the map
are the ones to rely on.
