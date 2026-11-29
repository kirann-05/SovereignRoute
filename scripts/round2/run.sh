#!/bin/zsh
# Round 2 queue (docs/study/preregistration_round2_2026-11-29.md). One model job at a time, under a memory watchdog.
# Safe to rerun: finished builds and finished logs are skipped. "run.sh --check" only runs the start checks.
cd "${0:A:h}/../.." || exit 1
export HF_HUB_OFFLINE=1
OUT=.round2; RULES=docs/study/preregistration_round2_2026-11-29.md
mkdir -p $OUT .models
say(){ print "$(date '+%F %H:%M:%S') $*" | tee -a $OUT/queue.log }

swap=$(sysctl -n vm.swapusage | sed -E 's/.*used = ([0-9.]+)M.*/\1/')
free=$(memory_pressure | sed -nE 's/.*free percentage: ([0-9]+)%.*/\1/p')
others=$(pgrep -fl 'study\.collect|mlx_lm|uvicorn orchestration|ollama runner|llama-server')
print "swap used ${swap} MB (limit 1500), free memory ${free}% (minimum 50)"
(( swap > 1500 )) && { print "NOT STARTING: swap is high. Restart the Mac, close other apps, run this again."; exit 2 }
(( free < 50 )) && { print "NOT STARTING: free memory is low. Close other apps."; exit 2 }
[[ -n $others ]] && { print "NOT STARTING: another model or service process is running:\n$others"; exit 2 }
pmset -g batt | grep -q "AC Power" || { print "NOT STARTING: plug in the charger."; exit 2 }
[[ $1 == --check ]] && { print "start checks passed"; exit 0 }

hash=$(shasum -a 256 $RULES | cut -d' ' -f1)
[[ -f $OUT/rules.sha256 ]] || print $hash > $OUT/rules.sha256
[[ $(<$OUT/rules.sha256) == $hash ]] || { say "STOP: the rules file changed after the run began"; exit 3 }
say "rules sha256 $hash"

job(){ # name limit_gb command...
  local name=$1 limit=$2; shift 2
  say "START $name"
  caffeinate -dims .venv/bin/python scripts/round2/watch.py $limit $OUT/$name.log -- "$@"
  local rc=$?; say "END $name rc=$rc"
  (( rc == 99 )) && { say "STOP: memory watchdog. Nothing else will start."; exit 99 }
  sleep 20; return $rc
}

# id  H-config  recipe flags
for spec in "S_q3 S_bf16 --q-bits=3" "S_mix46 S_bf16 --quant-predicate=mixed_4_6" \
            "Q_q3 Q_bf16 --q-bits=3" "Q_mix46 Q_bf16 --quant-predicate=mixed_4_6"; do
  set -- ${=spec}; id=$1; high=$2; flag=$3
  if [[ ! -f .models/$id/config.json ]]; then
    src=$(.venv/bin/python -c "
import json, sys
from huggingface_hub import snapshot_download
e = json.load(open('runs/main/manifest.$high.json'))['engine']
print(snapshot_download(e['repo'], revision=e['revision'], local_files_only=True))") || { say "NOT RUN $id: BF16 snapshot missing"; continue }
    job build_$id 9 .venv/bin/python -m mlx_lm convert --hf-path $src --mlx-path .models/$id -q ${=flag/=/ } \
      || { say "NOT RUN $id: build failed"; continue }
  fi
  for pair in "mmlu main 2000" "arc_challenge arc 1165"; do
    set -- ${=pair}
    [[ -f runs/$2/manifest.$id.json ]] && continue
    job ${2}_$id 6 .venv/bin/python -u -m study.collect --engine mlx --config-id $id --repo .models/$id \
      --mmlu-dir data/mmlu/all --dataset $1 --n $3 --run-id $2 --duty 0.7 || say "NOT FINISHED $id on $2"
  done
done
say "QUEUE DONE. Score with: uv run python scripts/round2/score.py"
