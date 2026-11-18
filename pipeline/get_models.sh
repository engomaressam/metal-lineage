#!/usr/bin/env bash
# Downloads the pretrained models the feature stages use, into ~/metal-lineage/models.
# Essentia models: https://essentia.upf.edu/models.html (CC BY-NC-SA 4.0, research use).
set -uo pipefail
M="$HOME/metal-lineage/models"
mkdir -p "$M/essentia"
cd "$M/essentia"
B=https://essentia.upf.edu/models
get() { [ -s "$(basename "$1")" ] || curl -fsSL -O "$1" || echo "FAILED $1"; }
for f in \
  feature-extractors/discogs-effnet/discogs-effnet-bs64-1 \
  feature-extractors/discogs-effnet/discogs_artist_embeddings-effnet-bs64-1 \
  feature-extractors/discogs-effnet/discogs_track_embeddings-effnet-bs64-1 \
  classification-heads/genre_discogs400/genre_discogs400-discogs-effnet-1 \
  classification-heads/voice_instrumental/voice_instrumental-discogs-effnet-1 \
  classification-heads/mood_aggressive/mood_aggressive-discogs-effnet-1 \
  classification-heads/timbre/timbre-discogs-effnet-1 \
  classification-heads/mtg_jamendo_instrument/mtg_jamendo_instrument-discogs-effnet-1 \
  classification-heads/mtg_jamendo_moodtheme/mtg_jamendo_moodtheme-discogs-effnet-1 ; do
  get "$B/$f.pb"; get "$B/$f.json"
done
ls -la
# Demucs weights (htdemucs) are fetched on first use into the torch hub cache
cd "$HOME/metal-lineage"
venv/bin/python - <<'PY'
from demucs.pretrained import get_model
m = get_model("htdemucs")
print("demucs htdemucs sources:", m.sources, "samplerate", m.samplerate)
PY
echo MODELS-DONE
