#!/usr/bin/env bash
# End-to-end smoke test of stages A-D on a handful of local test files, in a throw-away root.
# Usage: smoke_test.sh <folder with audio files>
set -euo pipefail
SRC="$1"
R="$HOME/metal-lineage/work/smoke"
rm -rf "$R"; mkdir -p "$R"/{cache,features,out}
ln -s "$HOME/metal-lineage/models" "$R/models"
export LINEAGE_ROOT="$R" TF_CPP_MIN_LOG_LEVEL=3
PY="$HOME/metal-lineage/venv/bin/python"
S="$HOME/metal-lineage/scripts"
cd "$S"
$PY - "$SRC" "$R" <<'PY'
import sys, hashlib
from pathlib import Path
sys.path.insert(0, ".")
import stage_a_excerpts as A
src, R = Path(sys.argv[1]), Path(sys.argv[2])
files = sorted(p for p in src.rglob("*") if p.suffix.lower() in (".mp3", ".flac"))[:4]
for i, f in enumerate(files):
    row = dict(md5=hashlib.md5(f.name.encode()).hexdigest(), path=f.name, is_image=False, stems=(i < 2))
    for rec in A.process(row, f, R / "cache"):
        print(rec)
PY
touch "$R/cache/stage_a.done"
echo "--- B1 embed"; $PY stage_b_embed.py 2>&1 | grep -v -E "INFO|cudart|dso_loader" | tail -3
echo "--- B2 handcrafted"; $PY stage_b_handcrafted.py --workers 2 | tail -2
echo "--- C stems"; $PY stage_c_stems.py --threads 4 --batch 2 2>&1 | tail -2
touch "$R/cache/stage_c.done"
echo "--- B1 embed stems"; $PY stage_b_embed.py --stems 2>&1 | grep -v -E "INFO|cudart|dso_loader" | tail -2
echo "--- D stem features"; $PY stage_d_stemfeat.py --workers 2 | tail -2
du -sh "$R"/cache/* "$R"/features/*
$PY - "$R" <<'PY'
import sys, glob
import numpy as np, pandas as pd
R = sys.argv[1]
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 60)
m = pd.concat(pd.read_parquet(f) for f in glob.glob(R + "/features/handcrafted_mix/*.parquet"))
print("mix rows", m.shape, "errors", int(m.get("error", pd.Series(dtype=object)).notna().sum()))
print(m[["tid", "win", "tempo", "tempo2", "pulse_clarity", "onset_rate", "perc_ratio", "centroid", "low_note", "minor", "key_clarity", "rootmove06", "rootmove01", "rootmove03", "root_change_rate"]].round(3).to_string())
s = pd.concat(pd.read_parquet(f) for f in glob.glob(R + "/features/handcrafted_stems/*.parquet"))
print("stem rows", s.shape, "errors", int(s.get("error", pd.Series(dtype=object)).notna().sum()))
if "error" in s: print(s["error"].dropna().tolist())
cols = [c for c in ["tid", "kick_rate", "kick_fast_share", "blast_index", "drums_tempo", "swing_pos", "bass_pitch_low", "bass_pitch_med", "gtr_low_note", "gtr_rootmove06", "gtr_trem_share", "lead_share", "lead_share_w1", "lead_share_w2", "lead_note_rate", "vox_presence", "vox_pitched", "vox_pitch_med", "vox_high_share"] if c in s]
print(s[cols].round(3).to_string())
for f in glob.glob(R + "/features/effnet_*/*.npz"):
    z = np.load(f)
    print(f.split("/")[-2], {k: z[k].shape for k in z.files})
PY
echo SMOKE-DONE
