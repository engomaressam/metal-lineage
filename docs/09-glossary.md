# 9. Glossary

**AUC.** Area under the ROC curve: the chance that a true example is scored above a false one. 0.5 is guessing, 1.0
is perfect.

**Baseline.** A deliberately simple method used for comparison. A result means something only next to its baseline.

**Beat spectrum.** The strength of every pulse rate in a recording, from slow to fast. A fingerprint of the rhythm
that avoids choosing a single tempo.

**Blast beat.** Very fast alternating kick and snare, typical of black and death metal.

**Constant-Q transform.** A way of turning sound into a picture of pitch over time in which every semitone has its
own row, as on a piano. The riff and lead-guitar descriptors are read from it.

**Cross-validation, grouped.** The data are split into parts; the model is trained on some and tested on the rest,
in rotation. "Grouped by band" means all pairs of one band stay in the same part, so the model is always tested on
bands it has not seen.

**Demucs.** A neural network that separates a recording into drums, bass, vocals and the rest.

**Descriptor.** A named number that describes one aspect of a recording, such as tempo or share of time with singing.

**Double-bass drumming.** Fast, continuous kick-drum hits played with two pedals.

**Embedding.** A list of numbers produced by a neural network such that recordings that sound alike get similar
lists. Not readable by a person, but good at similarity.

**Formative period.** Here: a band's first release year and the four years after it.

**Gradient-boosted trees.** A machine-learning method that combines many small decision trees. Reliable on tables
of mixed features and easy to inspect.

**Inherited influence.** A resemblance between A and a later band B that is explained by an intermediate band C,
who resembles A and whom B resembles.

**MusicBrainz.** An open music encyclopedia with stable identifiers for artists and releases.

**NWOBHM.** The New Wave of British Heavy Metal, about 1979 to 1983: Iron Maiden, Saxon, Diamond Head, Angel Witch
and hundreds of smaller bands.

**Ordered pair.** Two bands with a direction: (earlier, later). The model scores ordered pairs.

**Out-of-fold score.** A score given to an example by a model that was not trained on it.

**Palm muting.** Resting the picking hand on the strings to get a short, percussive "chug".

**PCA.** Principal component analysis: a way of reducing many correlated numbers to a few that keep most of the
variation.

**Positive and unlabeled.** A learning setting with known true examples and many examples of unknown status, as
opposed to known true and known false.

**Recall at 10.** Of the true answers, the share that appear among the top ten suggestions.

**Riff root.** The lowest note of a guitar riff at a given moment. How the root moves (by a semitone, a minor third,
a tritone) is one of the most characteristic things about a metal riff.

**Stem.** One separated part of a recording: the drum stem, the vocal stem.

**Tremolo picking.** Very fast repeated picking of one note, typical of black metal and of thrash.

**Tritone.** The interval of six semitones, three whole tones. The opening of the song "Black Sabbath" is the
textbook example.

**Wikidata.** The structured database behind Wikipedia. Its property P737 means "influenced by".
