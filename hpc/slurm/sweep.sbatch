#!/bin/bash
# University Tycoon batch simulation as a SLURM job array.
# Cluster-ready, NOT yet run on a cluster: adapt partition/account to your site.
#
#   sbatch hpc/slurm/sweep.sbatch           # 16 array tasks x 16 cores
#   bash hpc/slurm/merge.sh                 # after all tasks finished
#
# Every array task runs its own slice of (strategy x seed) and writes one
# JSON-lines file; sim/merge combines them. Same code as the laptop demo.

#SBATCH --job-name=tycoon-sweep
#SBATCH --array=0-15
#SBATCH --cpus-per-task=16
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --output=hpc/slurm/logs/%x-%A_%a.out
##SBATCH --partition=cpu
##SBATCH --account=your-project

set -euo pipefail
module load python/3.12 2>/dev/null || true
source .venv/bin/activate

mkdir -p hpc/slurm/out
python -m sim run \
  --executor slurm \
  --workers "${SLURM_CPUS_PER_TASK}" \
  --strategies random,greedy-cheapest,coffee-first,research-rush,rollout-planner \
  --seeds 0-999 \
  --out "hpc/slurm/out/part-${SLURM_ARRAY_TASK_ID}.jsonl"
