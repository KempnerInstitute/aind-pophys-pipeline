#!/bin/bash
set -euo pipefail

: "${BENCHMARK_PATH:?set BENCHMARK_PATH in kempner_run.env}"
REPEATS="${BENCHMARK_REPEATS:-10}"
BENCH_DIR="$PIPELINE_PATH/benchmark"

TAG="${CONTAINER_TAG:-$(sed -n 's/.*PIPELINE_VERSION = "\([^"]*\)".*/\1/p' "$PIPELINE_PATH/nextflow.config" | head -1)}"
IMAGE="$NXF_SINGULARITY_LIBRARYDIR/ghcr.io-allenneuraldynamics-pophys-classifier-${TAG}.img"
LIBRARY_REPO="$(sed -n 's/^CLASSIFIER_LIBRARY_REPO=//p' "$PIPELINE_PATH/process_versions.env")"
LIBRARY_COMMIT="$(sed -n 's/^CLASSIFIER_LIBRARY_COMMIT=//p' "$PIPELINE_PATH/process_versions.env")"
[[ -f "$IMAGE" ]] || { echo "image not found: $IMAGE" >&2; exit 1; }

mapfile -t CLASSIFIER_ARGS < <(python3 -I -c '
import json, sys
params = json.load(open(sys.argv[1]))
print("--border_size")
print(params.get("border-size") or "10")
for key, flag in (("soma-classifier-path", "--soma_classifier_path"),
                  ("dendrite-classifier-path", "--dendrite_classifier_path"),
                  ("model-name", "--model_name")):
    if params.get(key):
        print(flag)
        print(params[key])
' "$PARAMS_FILE")

LOCAL="/scratch/$USER/$SLURM_JOB_ID"
OUT="$BENCHMARK_PATH/${SLURM_JOB_PARTITION}-${SLURM_JOB_ID}"
INPUT="$LOCAL/input"
LIB="$LOCAL/lib"
FUNCTIONS="$LOCAL/functions.sh"
mkdir -p "$OUT" "$INPUT/session" "$INPUT/planes" "$LOCAL/data" "$LIB"
trap 'kill "${SAMPLER_PID:-}" 2>/dev/null || true; rm -rf "$LOCAL"' EXIT

# Use the pipeline's own shell functions, so the benchmark runs the same task code as main.nf.
extract_block() { sed -n "/^def $1 = '''\$/,/^'''\$/p" "$PIPELINE_PATH/main.nf" | sed '1d;$d'; }
{ extract_block libraryFunctions; extract_block classifierModelFunction; } > "$FUNCTIONS"
for name in install_library run_library stage_roinet; do
    grep -q "^${name}()" "$FUNCTIONS" || { echo "main.nf has no ${name}()" >&2; exit 1; }
done

cp "$SESSIONS_DIR/$SESSION"/*.json "$INPUT/session/"
cp -r "$DATA_PATH/2p_roi_classifier" "$DATA_PATH/roinet" "$LOCAL/data/"
PLANES=()
for extraction in "$RESULTS_PATH"/*/extraction; do
    [[ -d "$extraction" ]] || continue
    plane="$(basename "$(dirname "$extraction")")"
    mkdir -p "$INPUT/planes/$plane"
    cp -r "$extraction" "$INPUT/planes/$plane/"
    PLANES+=("$plane")
done
(( ${#PLANES[@]} )) || { echo "no */extraction folder in $RESULTS_PATH" >&2; exit 1; }

CO_MEMORY=$(( ${SLURM_MEM_PER_NODE:-61440} * 1048576 ))
GPU_INDEX="${CUDA_VISIBLE_DEVICES:-0}"
run_in_image() {
    env - PATH="$PATH" \
        ${CUDA_VISIBLE_DEVICES:+SINGULARITYENV_CUDA_VISIBLE_DEVICES="$CUDA_VISIBLE_DEVICES"} \
        SINGULARITYENV_HDF5_USE_FILE_LOCKING=FALSE \
        SINGULARITYENV_PYTHONNOUSERSITE=1 \
        SINGULARITYENV_CO_CPUS="${SLURM_CPUS_PER_TASK:-16}" \
        SINGULARITYENV_CO_MEMORY="$CO_MEMORY" \
        singularity exec --no-home --pid -B /n -B "$LOCAL" --writable-tmpfs --nv \
        --bind "$LOCAL/data:/tmp/data" "$IMAGE" "$@"
}
now() { date +%s.%N; }
stamp() { while IFS= read -r line; do printf '%s %s\n' "$(now)" "$line"; done; }

{
    echo "host=$(hostname)"
    echo "partition=$SLURM_JOB_PARTITION"
    echo "job_id=$SLURM_JOB_ID"
    echo "cpu_model=$(lscpu | sed -n 's/^Model name: *//p' | head -1)"
    echo "billing=$(scontrol show job "$SLURM_JOB_ID" | grep -o 'billing=[0-9.]*' | head -1 | cut -d= -f2)"
    echo "cuda_visible_devices=${CUDA_VISIBLE_DEVICES:-}"
    echo "visible_gpus=$(nvidia-smi --query-gpu=uuid --format=csv,noheader | wc -l)"
    nvidia-smi -i "$GPU_INDEX" --query-gpu=name,driver_version,compute_cap,memory.total --format=csv,noheader |
        awk -F', ' '{print "gpu_name="$1; print "gpu_driver="$2; print "gpu_cc="$3; print "gpu_memory="$4}'
    echo "image=$IMAGE"
    echo "library_commit=$LIBRARY_COMMIT"
    echo "planes=${PLANES[*]}"
    echo "repeats=$REPEATS"
} > "$OUT/env.txt"
run_in_image python -I -c '
import torch
print("torch=" + torch.__version__)
print("torch_cuda=" + str(torch.version.cuda))
print("cudnn=" + str(torch.backends.cudnn.version()))
print("torch_device=" + torch.cuda.get_device_name(0))
print("torch_cc=sm_%d%d" % torch.cuda.get_device_capability(0))
print("torch_arch_list=" + " ".join(torch.cuda.get_arch_list()))
' >> "$OUT/env.txt"

start=$(now)
run_in_image bash -c 'set -e; cd "$1"; source "$2"; install_library "$3" "$4"' install \
    "$LIB" "$FUNCTIONS" "$LIBRARY_REPO" "$LIBRARY_COMMIT" > "$OUT/install.log" 2>&1
echo "install_s=$(awk -v a="$start" -v b="$(now)" 'BEGIN {printf "%.2f", b - a}')" >> "$OUT/env.txt"
cat "$OUT/env.txt"

sample_gpu() {
    while :; do
        printf '%s,%s\n' "$(now)" "$(nvidia-smi -i "$GPU_INDEX" --query-gpu=utilization.gpu,memory.used,power.draw \
            --format=csv,noheader,nounits)"
        sleep 0.25
    done
}
# Logs stay on node-local disk until the run ends: netscratch write stalls of up to 21 s delayed the line stamps.
sample_gpu > "$LOCAL/gpu.csv" &
SAMPLER_PID=$!

TASK_SCRIPT='
set -e
cd "$1"
source "$2"
export PYTHONPATH="$3/capsule/library${PYTHONPATH:+:${PYTHONPATH}}"
shift 3
mkdir -p capsule/data capsule/results capsule/scratch capsule/code
ln -s /tmp/data/2p_roi_classifier capsule/data/2p_roi_classifier
ln -s /tmp/data/roinet capsule/data/roinet
cd capsule/code
stage_roinet
run_library aind_ophys_classifier_library.job "${ROINET_ARGS[@]}" \
    --input_dir ../data --output_dir ../results --tmp_dir ../scratch "$@"
'

# Repetition 0 is the cold run: image pages, CUDA context and cuDNN set-up are not cached yet.
for (( i = 0; i <= REPEATS; i++ )); do
    rep="$OUT/rep-$i"
    task="$LOCAL/task-$i"
    mkdir -p "$rep" "$task/capsule/data"
    ln -s "$INPUT/session/"*.json "$LOCAL/data/2p_roi_classifier/"* "$task/capsule/data/"
    for plane in "${PLANES[@]}"; do ln -s "$INPUT/planes/$plane" "$task/capsule/data/$plane"; done
    ln -s "$LOCAL/data/roinet/"* "$task/"

    start=$(now)
    if ! run_in_image bash -c "$TASK_SCRIPT" task "$task" "$FUNCTIONS" "$LIB" "${CLASSIFIER_ARGS[@]}" 2>&1 |
        stamp > "$LOCAL/run.log"; then
        cp "$LOCAL/run.log" "$rep/run.log"
        echo "repetition $i failed; see $rep/run.log" >&2
        exit 1
    fi
    echo "$start $(now)" > "$rep/timing.txt"
    cp "$LOCAL/run.log" "$rep/run.log"

    if ! run_in_image python -I "$BENCH_DIR/compare_classification.py" "$task/capsule/results" "$RESULTS_PATH" \
        > "$rep/compare.json" 2> "$rep/compare.err"; then
        echo '{"planes": 0, "mismatched": ["compare failed, see compare.err"], "max_float_diff": 0.0}' > "$rep/compare.json"
    fi
    rm -rf "$task"
    echo "repetition $i: $(cat "$rep/compare.json")"
done

kill "$SAMPLER_PID" 2>/dev/null || true
wait "$SAMPLER_PID" 2>/dev/null || true
cp "$LOCAL/gpu.csv" "$OUT/gpu.csv"
python3 -I "$BENCH_DIR/summarize.py" "$OUT"
