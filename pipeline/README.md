# pipeline

The stages, in the order they run. Each one is resumable and writes its results in shards.

| Script | What it does | Output |
|---|---|---|
| (your own) | The **catalog**: which tracks are analysed, and which band and release each belongs to. See below | `out/catalog/tracks.parquet`, `albums.csv`, `bands.csv` |
| `stage_a_excerpts.py` | Fetches each track through a read-only remote, cuts two 30 s windows, caches them as small files and deletes the source | `cache/mono`, `cache/stereo` |
| `stage_b_embed.py` | Discogs-EffNet style and artist embeddings, 400 style activations (`--stems` for the separated instruments) | `features/effnet_mix`, `features/effnet_stems` |
| `stage_b_handcrafted.py` | About 130 named descriptors per window | `features/handcrafted_mix` |
| `stage_c_stems.py` | Demucs separation into drums, bass, guitars, vocals | `cache/stems` |
| `stage_d_stemfeat.py` | Per-instrument descriptors | `features/handcrafted_stems` |
| `audiofeat.py` | The descriptor definitions used by the two stages above | |
| `resolve_bands.py` | MusicBrainz identity, links and discography of every band | `labels/band_entities_mb.csv` |
| `verify_identities.py` | Checks each identity against the release titles held; fixes namesakes | `labels/mb_verify.json` |
| `fetch_wiki_local.py` | Wikidata facts and English Wikipedia articles of the matched bands | `labels/wikidata.jsonl`, `labels/wikipedia/` |
| `fetch_genres.py` | Wikipedia genre articles: stated origins and pioneers | `labels/genres_raw.json` |
| `extract_labels.py` | Documented influence pairs from Wikidata, Wikipedia sentences and cover versions, each with its citation | `labels/influence_edges.csv` |
| `enrich_similar.py` | "Similar artists" from ListenBrainz and Deezer | `labels/similar_artists.csv` |
| `model.py` | Time-aware band profiles, pair features, grouped cross-validation with baselines, proposed links | `dataset/` |
| `dream_band.py` | The dream band search: a measure for each part of the sound, its three tests, the vectors of the page. The helper that cleans song titles is left out, like the catalogue step: it depends on how one library names its files | `dream/` |
| `fingerprints.py` | Can a band be recognised without its singer? Every album is held out once and heard through its separated instruments, alone and in every combination; the checks (style and years, leaking voice, two halves of a band), the changes of singer, the numbers of the page. Uses the tables `dream_band.py prep` writes. The helper that cleans album titles is left out for the same reason | `fingerprints/` |
| `two_halves.py` | Do the two halves of a song sound alike? Both analysis windows of every track kept apart: the distance between them in the timbre descriptors, placed among songs of the same length; singing and lead guitar in each window from the separated instruments; the choice of the descriptors, the tests (another song of the release, known changes, one half of a band's records against the other) and the figures by style and decade |
| `risk_penalty.py` | When a band changes its sound, do listeners follow? Every studio album as the mix of styles the audio model hears in its songs; the distance from the band's first two albums and from the album before; listeners against what is usual for an album at its place in the catalogue and from its years; the tests of the measure (two halves of every album, the styles that the users of Discogs give, twenty known albums) and the figures by years. Builds on `essential.py` | |
| `heaviness.py` | What makes metal heavy? Written judgments (an album called heavier or softer than another of its band, read by hand: `heaviness/statements_read.csv`) as pairs of albums; every measure of the full recording and of the separated instruments against the albums of the same years; each measure alone, six characteristics counted the same, weights taught and tested on bands left out, and pairs written down beforehand. Builds on `essential.py` | |
| `album_anatomy.py` | Is there a formula behind a running order? Every studio album with a whole running order, each song set against the other songs of its album: the shape by place, where the extreme songs stand, the step into the second half of an album with the places beside it as a control, and the first two songs with the albums that open with an intro left aside, each by years, by style and inside the same bands; and a model that orders the shuffled songs of an album, tested on bands it has not seen. Builds on `essential.py`. The place of every track on its album comes from the catalogue step, which is not published | |
| `theseus.py` | Is it still the same band? Every two albums of one band on the taught measure of `dream_band.py`, always taught on other bands: the distance on the whole recording and on four separated instruments against the years between the albums and against who of four roles was replaced (MusicBrainz's members by years, read loosely and strictly); a role's own instrument against the instruments of those who stayed; how far one album's and one band's value can be trusted; every band's albums against its first two. Builds on `dream_band.py` and `essential.py` | |
| `essential.py` | How few albums cover all of metal? The songs to be covered, a limit for "alike" measured inside each style, the choice album by album in three ways, the tests (bands never heard, other songs, another measure, an upper bound, the lists of critics), the map and the numbers of the page. Uses the same two helpers for titles | `essential/` |

`setup_env.sh` builds the Python environment, `get_models.sh` downloads the pretrained models, `smoke_test.sh` runs
stages A to D on four local files in a throw-away location.

## The catalog (bring your own)

The catalog step turns a library into three tables. It depends entirely on how a library is organised, so it is not
published here; the rules it applies are described in [`../docs/02-data-set.md`](../docs/02-data-set.md).

`tracks.parquet`, one row per audio file:

| Column | Meaning |
|---|---|
| `path`, `size`, `md5` | Where the stage that fetches audio finds the file, and its identity |
| `band_id`, `band`, `band_path` | The band, and the path prefix its files share |
| `release_id`, `album`, `album_norm`, `year`, `rtype` | The release: title, normalised title, year, type (Album, EP, Single, Demo, Live, Compilation, ...) |
| `track_no`, `title`, `is_cover`, `cover_of` | The track; a cover version is recognised from its title |
| `category`, `genre`, `subgenre` | Your own genre labels, used only as context features and for reporting |
| `is_image` | A whole release in one audio file |
| `tier1` | True for tracks that get full-mix analysis |
| `stems` | True for the sample of tracks that are separated into instruments |

`albums.csv` and `bands.csv` are the same information grouped per release and per band (`band_id`, `band`,
`category`, `genre`, `first_year`, `usable_tracks`).

## Sharing the stem work between machines

`stage_c_stems.py` and `stage_d_stemfeat.py` take `--slice lo:hi:n` (a hash range of track ids) and `--shard i/k`,
so several machines or batch tasks can work on the same cache without doing a track twice. `batch/` holds a
container recipe and a task script that take their shard from the task index.

## Notes from running it

- The Essentia EffNet models take a fixed batch of 64 patches. Two 60 s tracks with non-overlapping patches fill
  one batch at the cost of one overlapping track.
- Start the descriptor workers with separate just-in-time caches (the stage does this): workers that start together
  on a cold shared cache can crash.
- Wikimedia's APIs refuse anonymous clients from cloud addresses; run `fetch_wiki_local.py` from a normal connection
  or give it a contact in the User-Agent.
