"""Headless batch simulator: thousands of university futures, in parallel.

It reuses ``app.game`` directly (the same rules as the web game) and plugs in
bot strategies and executors (local process pool, SLURM job array, MPI).
Run ``python -m sim --help``.
"""
