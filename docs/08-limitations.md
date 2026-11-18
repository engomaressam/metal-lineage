# 8. Limitations

## What "influence" means here

The project measures **audible resemblance that respects time**, calibrated on documented influences. That is
narrower than influence as musicians mean it.

- A band can be influenced in ways that leave no trace in the sound: attitude, imagery, lyrics, how to run a band.
- Two bands can sound alike because both learned from a third, or because the same producer recorded them. The
  direct-or-inherited step reduces the first problem; nothing here addresses the second.
- A band can name an influence it does not sound like at all. Burzum citing Depeche Mode is in the labels, and no
  audio model should be expected to find it.

So a proposed link is a hypothesis with evidence attached, not a finding about what the musicians listened to.

## The data set

- **One collection.** It follows one listener's taste: deep on traditional heavy metal, NWOBHM, doom, thrash and
  power metal; thin on death metal, on grindcore and on most music after 2000. An influence whose source is not in the
  data set cannot be found, and its effect may be credited to a similar band that is.
- **Not every release.** A band is represented by the releases held, which may miss its formative ones. Years are
  corrected against MusicBrainz, but a missing debut album stays missing.
- **Two windows per track.** Long songs with many sections are under-sampled. A twenty-minute epic gets the same
  sixty seconds as a three-minute single.
- **Remasters.** A 1984 album in a 2010 remaster sounds louder and brighter than the original pressing. The
  production descriptors are kept apart for this reason, but the embeddings see it too.

## The labels

- **Incomplete.** Half the bands have no Wikipedia article, and no article lists every influence. Unlabeled pairs are
  treated as unknown, not as "no influence".
- **Biased towards the famous.** The best-known bands are named as influences more often than their sound alone
  would justify. The evaluation therefore reports a fame-only baseline and a measure that fame cannot help.
- **English only.** Statements in other languages, which matter for the German, Italian, Brazilian and Russian
  scenes, are not read yet.
- **Rule-based extraction.** About nine in ten strong statements in a hand-checked sample were right. Namesakes were
  the main source of error and are now checked against discographies.

## The measurements

- **Source separation is imperfect** on dense, distorted music: guitars leak into the vocal stem, keyboards land in
  the guitar stem, and a growled voice can be taken for noise.
- **The lead-guitar and vocal descriptors are heuristics.** They were tuned on a handful of known recordings and are
  meant to be compared between bands, not read as absolute values.
- **The embeddings were trained on Discogs metadata**, whose style labels are themselves contested for metal
  subgenres, and whose training data probably contains many of the same famous recordings.
- **Tempo** is ambiguous by a factor of two in much of this music (half-time doom, double-time thrash). The beat
  spectrum is used alongside a single tempo value for that reason.

## What is not published

Only derived numbers are published: features aggregated per band, scores and figures. No audio, no excerpts, and no
per-track listing of the collection.
