# 3. Full-mix analysis

Every analysed window gets two kinds of measurement: a learned **embedding** (a point in a space where similar-sounding
music is close together) and a set of **named descriptors** that a person can read.

## Embeddings

The embeddings come from Essentia's Discogs-EffNet models: an EfficientNet trained on about four million tracks with
editorial metadata from Discogs.

| Embedding | Trained to | Used for |
|---|---|---|
| Style | predict 400 Discogs styles (Doom Metal, Speed Metal, NWOBHM-era Heavy Metal, Stoner Rock, ...) | overall sound, and the style activations used in [7. Style origins](07-style-origins.md) |
| Artist | place two tracks by the same artist close together (contrastive learning) | "sounds like this band" similarity |

Each window is cut into two-second patches, each patch gives a 1,280-dimensional vector, and the patch vectors of a
track are averaged. Before bands are compared, each embedding family is standardised, reduced to 64 dimensions with
PCA and centred, so that what every track shares (it is all loud guitar music) does not dominate the similarity.

Small classifier heads on the same embedding add: the 400 style activations, voice or instrumental, aggressive or
not, bright or dark timbre, instrument tags, and mood tags.

## Named descriptors

About 130 numbers per window, in four groups.

### Rhythm

| Descriptor | Meaning |
|---|---|
| `tempo`, `tempo2`, `tempo_ratio` | The strongest pulse in beats per minute, the second strongest, and how close they are in strength (half-time and double-time feels) |
| `pulse_clarity` | How regular the pulse is (a drum machine is high, rubato doom is low) |
| `onset_rate`, `onset_sd` | Note attacks per second, and how uneven they are |
| `beat_cv` | Variation of the time between beats |
| `beatspec00..23` | The strength of every pulse rate from 30 to 480 per minute, on a logarithmic scale: a fingerprint of the rhythm that does not depend on picking one tempo |
| `perc_ratio` | Share of the energy that is percussive rather than sustained |

### Harmony and riffs

| Descriptor | Meaning |
|---|---|
| `deg00..11` | How much each of the twelve scale degrees is used, relative to the estimated key (so E minor and A minor songs compare directly) |
| `minor`, `key_clarity` | Major or minor, and how clearly the music sits in one key |
| `rootdeg00..11` | Share of time the low register (the riff) spends on each degree relative to its main note |
| `rootmove01..11` | How the riff root moves: by a semitone (01), a minor third (03), a fourth (05), a **tritone (06)**, a fifth (07), ... |
| `root_change_rate`, `root_entropy` | How often the riff changes note, and how many different notes it uses |
| `harm_change` | How fast the overall pitch content changes |
| `low_note`, `low_centroid` | The lowest strongly present note and the centre of the bass register: a view of tuning |

The riff descriptors are the ones closest to the opening example. A Black Sabbath riff moves by tritones and
semitones at a slow rate; a thrash riff moves by semitones very fast; a NWOBHM gallop sits on one root and changes
with the chords.

### Timbre

`mfcc00..19` and their variation, spectral centroid, roll-off, bandwidth, flatness, contrast in seven bands, spectral
flux, zero-crossing rate, and the share of energy in five bands from sub-bass to high treble. Together they describe
how distorted, bright, thick or thin the recording sounds.

### Production

`rms_db` (loudness), `loud_range` (difference between loud and quiet passages) and `crest` (peak to average).
These mostly track the **decade**: average loudness rises by about 7 dB between the 1960s and the 2010s recordings in
the data set, and the loudness range halves. They are kept in a separate group so the model can be tested with and
without them, and never counted as style.

## From windows to bands

Window values are averaged per track, and tracks are averaged into band profiles in a time-aware way that is
described in [6. Model and evaluation](06-model-and-evaluation.md): what a band had released before a given year.
