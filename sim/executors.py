"""Where simulations run (Strategy pattern): one code path, several back-ends.

* ``SerialExecutor`` - one core, for tests and debugging.
* ``LocalExecutor`` - a ``ProcessPoolExecutor`` on this machine (the live demo).
* ``SlurmArrayExecutor`` - inside one task of a SLURM job array: runs only its
  slice of the work (``task_id``-th of ``task_count``), using the cores SLURM
  gave the task. ``sim/merge.py`` combines the slices afterwards.
* ``MPIExecutor`` - scatter/gather with ``mpi4py`` across nodes (optional extra).

All of them are generators: results stream back as soon as they are ready, so
a progress bar (or the HPC Lab UI) can update live.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Any, Protocol, TypeVar

T = TypeVar("T")
R = TypeVar("R")


class Executor(Protocol):
    name: str
    workers: int

    def map(self, fn: Callable[[T], R], tasks: Sequence[T]) -> Iterator[R]: ...


class SerialExecutor:
    name = "serial"
    workers = 1

    def map(self, fn: Callable[[T], R], tasks: Sequence[T]) -> Iterator[R]:
        for task in tasks:
            yield fn(task)


class LocalExecutor:
    """Process pool on one machine. Results arrive in completion order."""

    name = "local-process-pool"

    def __init__(self, workers: int | None = None) -> None:
        self.workers = workers or max(1, (os.cpu_count() or 2) - 1)

    def map(self, fn: Callable[[T], R], tasks: Sequence[T]) -> Iterator[R]:
        if self.workers == 1:
            yield from SerialExecutor().map(fn, tasks)
            return
        with ProcessPoolExecutor(max_workers=self.workers) as pool:
            futures = [pool.submit(fn, task) for task in tasks]
            for future in as_completed(futures):
                yield future.result()


class SlurmArrayExecutor:
    """Runs the slice of ``tasks`` that belongs to this SLURM array task."""

    name = "slurm-array"

    def __init__(
        self,
        task_id: int | None = None,
        task_count: int | None = None,
        inner: Executor | None = None,
    ) -> None:
        env = os.environ
        self.task_id = task_id if task_id is not None else int(env.get("SLURM_ARRAY_TASK_ID", 0))
        self.task_count = (
            task_count if task_count is not None else int(env.get("SLURM_ARRAY_TASK_COUNT", 1))
        )
        if not 0 <= self.task_id < self.task_count:
            raise ValueError("task_id must be in [0, task_count)")
        cpus = int(env.get("SLURM_CPUS_PER_TASK", 0)) or None
        self.inner = inner or LocalExecutor(cpus)
        self.workers = self.inner.workers

    def my_slice(self, tasks: Sequence[T]) -> list[T]:
        return [t for i, t in enumerate(tasks) if i % self.task_count == self.task_id]

    def map(self, fn: Callable[[T], R], tasks: Sequence[T]) -> Iterator[R]:
        yield from self.inner.map(fn, self.my_slice(tasks))


class MPIExecutor:  # pragma: no cover - needs an MPI launcher (mpirun/srun) and mpi4py
    """Rank 0 scatters the tasks round-robin, every rank works, rank 0 gathers.

    Run with e.g. ``srun python -m sim run --executor mpi ...``. Only rank 0
    yields results; the other ranks yield nothing.
    """

    name = "mpi"

    def __init__(self) -> None:
        from mpi4py import MPI  # noqa: PLC0415 - optional dependency (pip install .[hpc])

        self._comm: Any = MPI.COMM_WORLD
        self.rank = int(self._comm.Get_rank())
        self.workers = int(self._comm.Get_size())

    def map(self, fn: Callable[[T], R], tasks: Sequence[T]) -> Iterator[R]:
        chunks = [list(tasks[i :: self.workers]) for i in range(self.workers)]
        mine = self._comm.scatter(chunks if self.rank == 0 else None, root=0)
        results = [fn(task) for task in mine]
        gathered = self._comm.gather(results, root=0)
        if self.rank == 0:
            for part in gathered:
                yield from part


def make_executor(name: str, workers: int | None = None) -> Executor:
    if name == "serial":
        return SerialExecutor()
    if name == "local":
        return LocalExecutor(workers)
    if name == "slurm":
        return SlurmArrayExecutor(inner=LocalExecutor(workers) if workers else None)
    if name == "mpi":
        return MPIExecutor()
    raise ValueError(f"Unknown executor '{name}' (serial, local, slurm, mpi)")
