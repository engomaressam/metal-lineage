#!/usr/bin/env bash
# Builds the project's own Python environment on the VM (~/metal-lineage/venv).
# CPU-only torch wheels: the project has no GPU quota.
# Safe to re-run: pip skips what is already installed.
set -euo pipefail
ROOT="$HOME/metal-lineage"
mkdir -p "$ROOT"/{scripts,work,out,cache,features,models,labels,logs}
cd "$ROOT"
if [ ! -x venv/bin/python ]; then
  python3 -m venv venv
fi
PIP="venv/bin/pip"
$PIP install --quiet --upgrade pip wheel
# torch first, from the CPU index, so nothing later pulls the 2 GB CUDA build
$PIP install --quiet --index-url https://download.pytorch.org/whl/cpu "torch==2.5.1" "torchaudio==2.5.1"
$PIP install --quiet \
  numpy scipy pandas pyarrow scikit-learn lightgbm numba \
  librosa soundfile audioread resampy \
  demucs \
  transformers \
  onnxruntime \
  requests tqdm mutagen unidecode rapidfuzz networkx \
  matplotlib
# Essentia with its TensorFlow runtime (Discogs-EffNet models). Optional: report and continue if no wheel fits.
if $PIP install --quiet essentia-tensorflow; then
  echo "essentia-tensorflow: installed"
else
  echo "essentia-tensorflow: NOT installed (no wheel for this Python?)"
fi
venv/bin/python - <<'PY'
import importlib, sys
print("python", sys.version.split()[0])
for m in ["torch", "torchaudio", "librosa", "demucs", "transformers", "onnxruntime", "sklearn", "lightgbm", "essentia"]:
    try:
        mod = importlib.import_module(m)
        print(f"{m:14s} {getattr(mod, '__version__', '?')}")
    except Exception as e:
        print(f"{m:14s} FAILED: {type(e).__name__}: {e}")
import torch
print("torch threads", torch.get_num_threads())
PY
du -sh venv
echo SETUP-DONE
