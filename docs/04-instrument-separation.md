# 4. Instrument separation

Two bands can sound alike for different reasons: the same kind of riffs, the same kind of drumming, or a singer in
the same mould. To tell these apart, a sample of each band's tracks is separated into four stems with Demucs
(the hybrid transformer model `htdemucs`): **drums, bass, vocals** and **other**, which in this music is the guitars
(rhythm and lead), sometimes with keyboards.

Each stem gets its own Discogs-EffNet style embedding and its own named descriptors.

## Drums

| Descriptor | Meaning |
|---|---|
| `kick_rate`, `snare_rate`, `hat_rate` | Hits per second in the kick, snare and cymbal bands |
| `kick_fast_share`, `kick_fast_run` | Share of kick hits less than 160 ms apart, and the longest such run in seconds: **double-bass drumming** |
| `kick_ioi_median`, `kick_ioi_cv` | Typical time between kick hits and how regular it is |
| `blast_index` | High when kick and snare are both dense: blast beats |
| `swing_pos`, `subdivision` | Where the off-beat falls between two beats (0.5 straight, 0.67 shuffle) and how many hits per beat |
| `drums_tempo`, `drums_pulse_clarity`, `drums_beatspec..` | The rhythm descriptors of page 3, on the drums alone |
| `drums_low_share`, `drums_cymbal_share`, `drums_level` | Balance of the kit and how loud the drums are in the mix |

## Bass

`bass_pitch_med`, `bass_pitch_low`, `bass_pitch_range` (register), `bass_note_rate`, `bass_onset_rate` (how busy the
line is), `bass_voiced` and `bass_level` (how present the bass is).

## Guitars

| Descriptor | Meaning |
|---|---|
| `gtr_rootmove..`, `gtr_rootdeg..`, `gtr_root_change_rate` | The riff descriptors of page 3, on the guitars alone, which is far cleaner than on the full mix |
| `gtr_low_note`, `gtr_low_centroid` | Register: down-tuned guitars show here |
| `gtr_perc_ratio` | Palm-muted chugging against sustained chords |
| `gtr_trem_share`, `gtr_trem_peak_hz` | Fast, even picking (tremolo picking, gallops) and its rate |
| `gtr_onset_rate`, `gtr_tempo`, `gtr_beatspec..` | How busy the rhythm guitar is |
| `gtr_centroid`, `gtr_flatness`, `gtr_mfcc..` | Tone: how bright and how distorted |

## Lead guitar

Lead playing is found in the guitar stem as frames where the register above E4 carries a large share of the energy
and a single pitch dominates it.

| Descriptor | Meaning |
|---|---|
| `lead_share`, `lead_share_w1`, `lead_share_w2` | Share of time with lead playing, overall and in each window (window 2 is where solos usually sit) |
| `lead_note_rate`, `lead_step_med` | Notes per second while leading, and the typical step between them (scale runs against wide arpeggios) |
| `lead_pitch_med`, `lead_pitch_range`, `lead_longest_run`, `lead_pc_entropy` | Register, range, the longest unbroken passage, and how many different notes are used |

## Vocals

| Descriptor | Meaning |
|---|---|
| `vox_presence`, `vox_presence_w1/w2` | Share of time with singing (instrumental passages are low) |
| `vox_pitched` | Share of the singing that has a clear pitch: clean singing is high, growls and shrieks are low |
| `vox_pitch_med`, `vox_pitch_range` | Register and range of the pitched singing |
| `vox_high_share`, `vox_low_share` | Share at or above A4 (high tenor, falsetto) and at or below D3 (baritone and lower) |
| `vox_wobble`, `vox_note_rate` | Vibrato and slides inside held notes; how fast the melody moves |
| `vox_flatness`, `vox_centroid`, `vox_level` | How noisy the voice is, how bright, and how loud in the mix |

## Why a sample and not everything

Separation costs about three seconds of computing for every second of audio, more than every other stage together. Up to
three tracks per release and at most twelve releases per band (always the first six), 40 seconds each, come to 13,038
tracks and about 145 hours of audio in the first run. After the December updates, the last of them on 25 December,
17,294 tracks of the data set have separated instruments, which covers 5,387 of the 5,900 studio releases of the metal
families (91 %). The separated stems are kept, so new descriptors can be added later without separating again.

## Known weaknesses

- Separation is imperfect. Heavily distorted guitars leak into the vocal stem, and a growled voice can leak into
  "other". Descriptors are therefore compared between bands, never read as absolute truth.
- The pitch tracker places a bass guitar's low E an octave too high in some recordings. Register is used relatively.
- Keyboards land in the guitar stem. In symphonic and progressive bands the "guitar" descriptors are a mixture.
