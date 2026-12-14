# Planning Horizon Experiment

## Goal

Test how the rollout planner's planning horizon affects the time to reach Dean, Vice Rector and Rector, and the computational cost of simulation.

## Setup

- Balance profile: `balance_v1`
- Simulation duration: 4 game hours
- Strategies: Random, Greedy and rollout planner (5, 10, 20, 30 and 60 game minutes)
- Seeds: 0-99 for each strategy (700 runs total)
- Environment: Windows 11, Python 3.13.15, 8 logical CPUs, 6 local workers
- Total execution time: 56 minutes 51 seconds

## Results

All strategies reached all three ranks in 100% of runs. Rank times are in game minutes; wall time is in real seconds. Rector time differences are paired by seed against Planner 10, with 95% bootstrap intervals based on 5,000 resamples.

| Strategy | Dean median (min) | Vice Rector median (min) | Rector median (min) | Rector mean capped (min) | Difference vs Planner 10 (min) | 95% bootstrap CI (min) | Median wall time (s) |
|---|---:|---:|---:|---:|---:|---|---:|
| Random | 17.0 | 43.0 | 77.0 | 77.22 | -25.96 | [-29.12, -22.95] | 0.47 |
| Greedy | 14.0 | 44.0 | 99.0 | 98.86 | -4.32 | [-7.17, -1.54] | 0.91 |
| Planner 5 | 11.0 | 36.0 | 63.0 | 63.68 | -39.50 | [-42.57, -36.50] | 9.39 |
| Planner 10 | 13.0 | 57.5 | 101.5 | 103.18 | 0.00 | [0.00, 0.00] | 18.47 |
| Planner 20 | 13.0 | 53.0 | 101.0 | 102.89 | -0.29 | [-3.76, 3.25] | 32.53 |
| Planner 30 | 13.0 | 51.0 | 103.0 | 104.35 | 1.17 | [-2.13, 4.46] | 46.54 |
| Planner 60 | 14.0 | 46.0 | 97.0 | 100.40 | -2.78 | [-7.22, 1.97] | 93.67 |

## Key findings

- Planner 5 reached Rector in 63.68 game minutes on average, 38.3% less than Planner 10 (103.18 minutes).
- Planner 5 also reduced median execution time from 18.47 to 9.39 seconds (49%).
- Longer horizons increased execution time without a clear improvement in Rector progression compared with Planner 10.
- Random and Greedy also reached Rector faster on average than Planner 10.

For the tested settings, a 5-minute horizon offers the best progression speed among the evaluated strategies.

## Run the experiment

From the project root, with the project dependencies installed:

```bash
python -m scripts.horizon_experiment
```

Settings can be edited in `scripts/horizon_experiment.py`. The script writes to `horizon_results/` by default. Use a new output directory for repeat runs to avoid overwriting existing results.

## Result files

Archived results in `hpc/results/horizon/`:

- `runs.jsonl` – individual simulation runs
- `summary.csv` – summary metrics by strategy
- `summary.json` – summary metrics, settings and environment

The exact source revision was not recorded. Results apply to the tested balance profile and settings; execution times depend on hardware.
