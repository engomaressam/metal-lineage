#!/usr/bin/env python3
"""Print a random sample of extracted statements for a review by hand.

Usage: sample_labels.py <labels dir> [n per article kind] [seed] [article kinds, comma separated]
"""
import sys
from pathlib import Path

import pandas as pd

lab = Path(sys.argv[1])
n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 7
kinds = sys.argv[4].split(",") if len(sys.argv) > 4 else ["release", "song"]
c = pd.read_csv(lab / "influence_candidates.csv", dtype=str).fillna("")
print(len(c), "statements;", c.article_kind.replace("", "(none)").value_counts().to_dict())
for ak in kinds:
    part = c[c.article_kind == ak]
    print("=====", ak, len(part), "kinds", part.kind.value_counts().to_dict(), "direction", part.direction_by.value_counts().to_dict())
    for r in part.sample(min(n, len(part)), random_state=seed).itertuples():
        print(f"{r.source} ({r.source_year}) -> {r.target} ({r.target_year}) | {r.kind} / {r.wording} / cue {r.cue} | art: {r.article}")
        print("    ", r.snippet[:260].replace(chr(10), " "))
