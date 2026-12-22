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
  power metal; thin on death metal, on grindcore and on the down-tuned modern styles. An influence whose source is not in the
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
- **Rule-based extraction.** About nine in ten strong statements in hand-checked samples were right, for band
  articles and for album and song articles alike. Namesakes were the main source of error and are now checked
  against discographies; what remains is mostly a sentence about a third party, or contemporaries whose direction
  the wording decides wrongly (the labels have Exodus as an influence on Mercyful Fate, which is backwards).
- **Years.** A band's first year is its earliest known release, demos included, so a band can count as earlier
  than its first album suggests. For about a dozen bands the year is wrong, through a namesake or a misdated
  compilation.

## The model

- **Fame explains the labels better than sound does.** On the documented influences, a count of how often an earlier
  band is cited beats the audio model. The audio adds to it, and works when fame is taken out, but nobody should read
  the model as having rediscovered the canon by ear.
- **A proposal is a resemblance.** The proposed links are pairs that sound alike in the way documented pairs do, among
  bands that came in the right order. Contemporaries from one scene are proposed for each other, in whichever
  direction the first-release years happen to point.
- **Many proposals are wrong.** Thirty links of the current list were checked by hand: eight had written support and
  thirteen were probably wrong. A first check of thirty, on the November list, found seven and ten.
- **Four in ten proposals start from a band no source names as an influence.** These 469 links are marked on the map and
  on the band pages. None of the eleven I checked had written support, and seven were probably wrong. Little is written about small
  bands, so the missing support is partly missing writing; take the marked links with more doubt.
- **Single proposals are not stable.** With one training draw, only 35 % of the list returned after I added instrument
  measurements. The map now shows the average of ten draws, which raises that to 52 %. Each link says in how many of the
  ten it came out. That count shows how steady a link is; in the hand check it did not show which links were right. I use
  the list to find groups of similar bands and treat any one link as a lead to check
  (see [6. Model and evaluation](06-model-and-evaluation.md)).
- **Shared members are not removed.** Two bands with the same guitarist sound alike without either having influenced
  the other. The line-ups are collected (see [5. Documented influences](05-documented-influences.md)) but not yet used.
- **The first ten guesses miss most documented influences.** Three in ten are found there.
  The map is a way to look for candidates, not a ranking to quote.

## The measurements

- **Not every release has instrument measurements.** At most twelve releases of a band are sampled, so 92 % of the
  studio releases of the metal families are covered, and bands with long discographies only in part.
- **Source separation is imperfect** on dense, distorted music: guitars leak into the vocal stem, keyboards land in
  the guitar stem, and a growled voice can be taken for noise.
- **The lead-guitar and vocal descriptors are heuristics.** They were tuned on a handful of known recordings and are
  meant to be compared between bands, not read as absolute values.
- **The embeddings were trained on Discogs metadata**, whose style labels are themselves contested for metal
  subgenres, and whose training data probably contains many of the same famous recordings.
- **Tempo** is ambiguous by a factor of two in much of this music (half-time doom, double-time thrash). The beat
  spectrum is used alongside a single tempo value for that reason.

## What is not published

Only derived numbers are published: features aggregated per band, scores and figures. No audio, and no per-track
listing of the collection.
