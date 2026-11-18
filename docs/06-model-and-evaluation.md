# 6. Model and evaluation

*Status: the main run of 18 November 2026 is complete. The numbers below are from that run.*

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
- **Hand check.** A sample of thirty proposed links (the fourteen strongest and sixteen at random) is being checked
  against interviews, reviews and reference works; the share that holds up will be reported here with the examples
  that do not.

A proposed link is a hypothesis: two bands that sound alike in the way documented influences do. It is shown as a
proposal everywhere, never as a fact.
