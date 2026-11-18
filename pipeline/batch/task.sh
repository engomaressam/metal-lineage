#!/usr/bin/env bash
# One batch task: separate this task's shard(s) of the stereo excerpts into stems, then measure the stems.
# The storage bucket is mounted at /data; everything already there is skipped, so a retried task resumes.
# The stage scripts are read from APP_DIR (the image's /app, or /data to use the copies in the bucket).
# A task may take several shards in turn: shard = SHARD_OFFSET + task index + j * SHARD_STEP, j < SHARDS_PER_TASK.
# Or an explicit plan in SHARD_LIST: tasks separated by ":", one task's shards by "-" (1-15:3-16:18 gives task 0
# the shards 1 then 15, task 1 the shards 3 then 16, task 2 the shard 18).
set -u
# DATA_ROOT: where cache/ and features/ live inside the bucket (a sub-folder keeps an extra batch apart from the main one)
export LINEAGE_ROOT=${DATA_ROOT:-/data}
APP=${APP_DIR:-/app}
BASE=$(( ${SHARD_OFFSET:-0} + ${CLOUD_RUN_TASK_INDEX:-0} ))
K=${TOTAL_SHARDS:-30}
SLICE=${SLICE:-3:20:20}
N=$(nproc)
W=${D_WORKERS:-2}        # descriptor workers: two fit in 8 GiB (five were killed in the first test)
export PYTHONUNBUFFERED=1 TQDM_DISABLE=1
mkdir -p /data/out/logs "$LINEAGE_ROOT/cache/stems" "$LINEAGE_ROOT/features/handcrafted_stems"
fail=0
if [ -n "${SHARD_LIST:-}" ]; then
  MINE=$(echo "$SHARD_LIST" | cut -d: -f$(( ${CLOUD_RUN_TASK_INDEX:-0} + 1 )) | tr '-' ' ')
else
  MINE=""
  for j in $(seq 0 $(( ${SHARDS_PER_TASK:-1} - 1 ))); do MINE="$MINE $(( BASE + j * ${SHARD_STEP:-0} ))"; done
fi
echo "task ${CLOUD_RUN_TASK_INDEX:-0} takes the shards:$MINE"
for IDX in $MINE; do
  [ "$IDX" -ge "$K" ] && continue
  export PART_TAG="task-${REGION_TAG:-x}-$(printf '%02d' "$IDX")"
  export NUMBA_CACHE_DIR=/tmp/numba-$IDX
  mkdir -p "$NUMBA_CACHE_DIR"
  LOG=/data/out/logs/$PART_TAG.log
  {
    echo "$(date -u '+%F %T') START shard $IDX/$K slice $SLICE on $N vCPUs: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2), $(free -g | awk 'NR==2{print $2}') GiB"
    cd "$APP"
    python scripts/stage_c_stems.py --slice "$SLICE" --shard "$IDX/$K" --threads "$N" --batch 2 ${LIMIT:+--limit $LIMIT}
    rc1=$?
    echo "$(date -u '+%F %T') separation ended with exit $rc1"
    python scripts/stage_d_stemfeat.py --slice "$SLICE" --shard "$IDX/$K" --workers "$W" --chunk 30 ${LIMIT:+--limit $LIMIT}
    rc2=$?
    if [ $rc2 -ne 0 ]; then
      echo "$(date -u '+%F %T') descriptors failed with $W workers (exit $rc2); once more with one worker"
      python scripts/stage_d_stemfeat.py --slice "$SLICE" --shard "$IDX/$K" --workers 1 --chunk 20 ${LIMIT:+--limit $LIMIT}
      rc2=$?
    fi
    echo "$(date -u '+%F %T') END shard $IDX/$K separation exit $rc1, descriptors exit $rc2"
  } >> "$LOG" 2>&1
  tail -2 "$LOG"
  fail=$(( fail + rc1 + rc2 ))
done
exit $fail
