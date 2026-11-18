# 6. Model and evaluation

*Status: the code is written and the features are being computed. This page describes the design; numbers will be
added when the first evaluation has run.*

## The unit: an ordered pair

The model looks at an ordered pair (A, B) where A's first release is earlier than B's, and answers: does B's music
show A's influence? There are about 750,000 such pairs among 1,248 bands.

## Time-aware band profiles

A band changes, and an influence can only come from what already existed. So the two sides of a pair are not the
bands' whole catalogues:

- **B, the later band,** is represented by its formative period: its first release year and the four years after.
- **A, the earlier band,** is represented by what it had released **before B's first release**. For Candlemass
  (1986), Black Sabbath means the albums up to 1983, not the 1990s ones.

If the data set holds nothing of A from before B's start, A's earliest release stands in and the pair is flagged.

## Pair features

Every family of measurements gives two numbers for a pair.

| Number | Question it answers |
|---|---|
| Profile similarity | Is B's average early sound close to A's average sound at the time? |
| Track match | Do B's individual early tracks each have a close counterpart among A's earlier tracks? (A band can borrow one side of another band, the ballads or the fast songs, without resembling it on average.) |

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
| Context (not audio) | years between the two first releases, same country, same genre family |

## Learning

Gradient-boosted trees (LightGBM) are trained to separate documented pairs from undocumented ones.

- **Positives:** the documented pairs with strong evidence.
- **Negatives:** for every positive, forty pairs with the same later band and no documented link. They are
  *unlabeled*, not known negatives, since a missing statement does not mean no influence. This is the standard
  positive-and-unlabeled setting, and it is why the evaluation uses ranking measures.

## Evaluation

**Protocol.** Five-fold cross-validation grouped by the later band: all pairs of a given later band are in the same
fold, so every band whose influences are ranked was never seen in training. For each held-out band, all earlier bands
are ranked by score, and the documented influences should come out near the top.

**Measures.**

| Measure | Meaning |
|---|---|
| Mean average precision | Overall quality of the ranking |
| Recall at 10 and at 50 | Share of a band's documented influences found among the top 10 and top 50 candidates (out of several hundred) |
| AUC | Chance that a documented influence is scored above an undocumented candidate |
| Per-source AUC | For one famous band at a time: are its documented followers scored above the other later bands? Fame cannot help here, because the source is the same for every pair compared |

**Baselines.** Every number is reported next to:

1. **Fame only:** rank earlier bands by how often they are cited as an influence in the training folds. Because the
   labels favour the famous, this baseline is strong, and a model that only matches it has learned nothing from audio.
2. **Context only:** same genre family, same country, years apart.
3. **Raw similarity:** the style-embedding track match with no training.

**Ablations.** The model is trained on full-mix features only, on instrument features only, and on each instrument
alone, to see where the signal is.

## From scores to proposed links

- Every pair gets an **out-of-fold** score: the model that scores it was not trained on its later band.
- **Drivers.** The contribution of each feature to a score is summed per group, so a proposed link reads "riffs and
  guitars, then vocals" rather than a bare number.
- **Direct or inherited.** If B resembles A, and also resembles C who came between them and who itself resembles A,
  the A-to-B link is marked as inherited through C. Black Sabbath to a 1990s doom band through Candlemass is the
  typical case.
- **Hand check.** A sample of the top proposed links (not documented anywhere in the sources used) is checked
  against interviews and reviews, and the share that holds up is reported with the examples that do not.
