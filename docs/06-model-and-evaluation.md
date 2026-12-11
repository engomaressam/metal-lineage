# 6. Model and evaluation

*Status: the main run of 18 November 2026 is complete. The numbers below are from that run. On 11 December 2026 the
model was trained again with the albums added since then (1,300 bands, 388 test bands, 819,274 pairs). Its results
are within a point of these: AUC 0.819 with audio, context and production, 0.861 for fame alone, 0.887 for fame and
audio stacked, and 0.74 for audio with fame taken out. The map and the band pages use the new run; the tables below
will be redone once the instruments of the new recordings are all separated.*

## The unit: an ordered pair

The model looks at an ordered pair (A, B) where A's first release is earlier than B's, and answers: does B's music
show A's influence? There are 724,713 such pairs among the 1,222 bands with measured audio.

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

- **Positives:** the documented pairs with strong evidence (1,389 of them fall between two bands with measured audio).
- **Negatives:** for every positive, forty pairs with the same later band and no documented link. They are
  *unlabeled*, not known negatives, since a missing statement does not mean no influence. This is the standard
  positive-and-unlabeled setting, and it is why the evaluation uses ranking measures.

## Evaluation

**Protocol.** Five-fold cross-validation grouped by the later band: all pairs of a given later band are in the same
fold, so every band whose influences are ranked was never seen in training. For each of the 374 held-out bands that
have a documented influence, all earlier bands (about 500 on average) are ranked by score, and the documented
influences should come out near the top.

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
| Context alone (same genre family, era, country) | 0.092 | 15 % | 40 % | 0.683 | 0.653 |
| Raw sound similarity, no training | 0.092 | 14 % | 41 % | 0.684 | 0.705 |
| Fame alone (the most-cited earlier bands) | 0.254 | 38 % | 74 % | 0.859 | not applicable |
| **Models** | | | | | |
| Full recordings | 0.118 | 19 % | 52 % | 0.752 | 0.728 |
| Recordings and separated instruments | 0.147 | 24 % | 57 % | 0.783 | 0.719 |
| Audio and context | 0.197 | 30 % | 62 % | 0.819 | **0.750** |
| Audio, context and production | 0.203 | 31 % | 64 % | 0.823 | 0.748 |
| Fame and the audio model, combined | **0.283** | **41 %** | **77 %** | **0.890** | 0.702 |
| **One part at a time** | | | | | |
| Separated instruments only | 0.115 | 17 % | 50 % | 0.761 | 0.690 |
| Guitars only | 0.102 | 14 % | 43 % | 0.720 | 0.681 |
| Drums only | 0.083 | 13 % | 39 % | 0.679 | 0.642 |
| Vocals only | 0.083 | 13 % | 39 % | 0.684 | 0.616 |
| Bass only | 0.071 | 11 % | 37 % | 0.650 | 0.609 |
<!-- /site:omit -->

How to read it:

1. **The sound carries the family tree.** For a band it has never seen, the audio-and-context model places a
   documented influence above an undocumented earlier band 82 times in 100, and finds 30 % of the documented
   influences in its first ten guesses out of about five hundred candidates.
2. **Fame is a strong rival.** Ranking earlier bands by how often they are cited, with no audio at all, scores 86.
   This says more about the labels than about music: what gets written down is mostly about famous bands.
3. **The audio adds to fame.** A combination of the two (a logistic regression on the fame count and the audio
   model's score) reaches 89 and finds 41 % in the first ten, against 38 % for fame alone.
4. **With fame taken out, the audio still works.** Looking at one much-cited band at a time, where fame is the same
   for every pair, the model separates that band's documented followers from other later bands at 0.75.
5. **Where the signal is.** The embedding of the full recording carries most of it. Of the separated instruments,
   the guitars tell the most (0.68 on the fame-free measure), then drums (0.64), vocals (0.62) and bass (0.61). All
   four together reach 0.69, short of the full recording's 0.73, and adding them to it does not raise the fame-free
   score. The instruments matter more for explaining a link than for finding it.

<!-- site:omit -->
**Does the measured similarity agree with listeners?** A separate check that uses no influence labels: are pairs of
bands that listeners treat as similar measured as closer than pairs they do not?

| Measurement | ListenBrainz (19,967 pairs) | Deezer (3,292) | Last.fm (24,375) |
|---|---:|---:|---:|
| Overall style of the recording | 0.738 | 0.824 | 0.773 |
| Artist embedding of the recording | 0.736 | 0.840 | 0.802 |
| Guitars, separated | 0.702 | 0.755 | 0.710 |
| Drums, separated | 0.680 | 0.714 | 0.663 |
| Vocals, separated | 0.623 | 0.628 | 0.589 |
| Timbre descriptors | 0.689 | 0.691 | 0.630 |
| Riff and harmony descriptors | 0.627 | 0.658 | 0.634 |
| Rhythm descriptors | 0.601 | 0.649 | 0.629 |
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

My own first test connection, Black Sabbath to Orchid, shows the effect: an early run ranked Black Sabbath first of
all earlier bands for Orchid, the run after the second fix ranked it fourth, and the final run eleventh of 1,112.
Top one per cent is the honest figure; first place was partly Black Sabbath's large catalogue.

## From scores to proposed links

- Every pair gets an **out-of-fold** score: the model that scores it was not trained on its later band.
- **The bar.** A pair is proposed only if no source documents it, it scores at least like the upper quarter of the
  documented pairs, and the earlier band is among the later band's 25 closest earlier bands by plain similarity of
  sound. At most three are proposed per band. This gives 1,650 proposed links for 761 bands.
- **Drivers.** The contribution of each feature to a score is summed per group, so a proposed link reads "riffs and
  guitars, then vocals" rather than a bare number.
- **Direct or inherited.** If B resembles A, and also resembles C who came between them and who itself resembles A,
  the A-to-B link is marked as inherited through C. Black Sabbath to a 1990s doom band through Candlemass is the
  typical case. 211 of the proposed links are inherited.
A proposed link is a hypothesis: two bands that sound alike in the way documented influences do. It is shown as a
proposal everywhere, never as a fact.

## Hand check of thirty proposed links

Thirty proposals (the fourteen with the highest scores and sixteen drawn at random) were checked against public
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

The practical reading: the proposals are a list of places to listen, and the documented links on the map are the
ones to rely on. Two rules would have removed seven of the ten misses in this sample, at the price of three
supported links (leave out pairs whose first releases are within two years of each other, and require that the
earlier band had some reach). Tuning the rules on thirty pairs and then quoting the same thirty would be circular,
so they are left for the next run with a fresh sample.
