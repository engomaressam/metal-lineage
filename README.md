# Metal lineage

**Which metal bands influenced which, measured from the audio.**

Black Sabbath set down the sound of traditional doom around 1970. When a band from 1984 plays slow, down-tuned,
tritone-heavy riffs under a wailing clean voice, most listeners say it was influenced by Black Sabbath. This project
asks whether a computer can reach that conclusion from the recordings alone, for every pair of bands in a large
metal data set, and whether it can then point at influences that nobody has written down.

Project page with the live status, the album timeline and the results as they arrive:
**https://omaressam.web.app/projects/metal-lineage/**

> Status: work in progress. The data set, the audio pipeline and the collection of documented influences are done or
> running; the model's first evaluation is next. Nothing here is a result yet. The stage tracker is in
> [`status/stages.json`](status/stages.json).

## The idea

1. **Listen to every band.** Two 30-second windows of every track (one where the first riff and verse usually sit,
   one where the solo usually sits) get a pretrained music embedding and about 130 named descriptors: tempo and pulse,
   how the riff roots move (tritones, semitone steps, minor thirds), register and tuning, brightness, dynamics.
2. **Take the band apart.** A sample of tracks from every release is separated into drums, bass, guitars and vocals.
   Each instrument is measured on its own: double-bass drumming, riff movement and picking rate, lead-guitar activity,
   vocal register and how pitched or harsh the voice is.
3. **Learn from what is documented.** Each band is matched to MusicBrainz, Wikidata and Wikipedia. Statements of
   influence ("their main influences were Black Sabbath, Judas Priest ..."), names taken from another band's songs,
   and recorded cover versions are collected with their sources: more than a thousand cited pairs.
4. **Score ordered pairs, honestly.** A model scores (earlier band, later band) from the audio measurements. It is
   trained on the documented pairs, evaluated on bands it has never seen, and reported next to simple baselines
   (fame alone; same genre and era). Only then does it rank the undocumented pairs, and a sample of its proposals is
   checked by hand.

One rule runs through everything: **time only runs forward.** A band is compared with what other bands had released
before its own first record, never with what came later.

## The data set

| | |
|---|---|
| Bands | 1,248 |
| Releases analysed | 4,642 |
| Years | 1960s to 2020s |
| Bands matched to MusicBrainz | 1,207 |
| Documented influence pairs (first run) | about 1,100 with strong evidence |

It is drawn from my own collection, so it follows one listener's taste: deep on traditional heavy metal, the New Wave
of British Heavy Metal, doom, thrash and power metal. **No audio is in this repository, and none is published
anywhere by this project.** The repository holds the code, the method and, as they are produced, derived numbers.

## What is in this repository

| Path | What |
|---|---|
| [`docs/`](docs/01-overview.md) | The method in ten pages: data set, full-mix analysis, instrument separation, documented influences, model and evaluation, style origins, limitations, glossary, references |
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
