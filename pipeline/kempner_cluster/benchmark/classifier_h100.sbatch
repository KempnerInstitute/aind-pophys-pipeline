#!/bin/bash
#SBATCH --job-name=nf-bench
#SBATCH --account=kempner_dev
#SBATCH --partition=kempner_h100
#SBATCH --gres=gpu:1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=60G
#SBATCH --time=01:00:00
#SBATCH --output=bench-%j.out
#SBATCH --error=bench-%j.err

set -euo pipefail

CONFIG_FILE="${SLURM_SUBMIT_DIR:-.}/kempner_run.env"

set -a
source "$CONFIG_FILE"
set +a

exec bash "$PIPELINE_PATH/benchmark/run_classifier_benchmark.sh"
