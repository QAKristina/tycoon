#!/bin/bash
# Combine the per-task files of hpc/slurm/sweep.sbatch into one summary.
set -euo pipefail
python -m sim merge hpc/slurm/out/part-*.jsonl --out hpc/results/cluster_sweep.json
