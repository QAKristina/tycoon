"""Background loop that lets AI Rectors think without blocking web requests.

A daemon thread wakes up every ``period`` seconds and hands each university with
the AI switched on to a small worker pool. A slow language model therefore only
delays its own university's next decision - never the game or other players.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from app.ai.service import RectorService

log = logging.getLogger("tycoon.ai")


class RectorRunner:
    def __init__(self, service: RectorService, period: float = 1.0, workers: int = 2) -> None:
        self._service = service
        self._period = period
        self._stop = threading.Event()
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="rector")
        self._thread = threading.Thread(target=self._loop, name="rector-runner", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _loop(self) -> None:
        while not self._stop.wait(self._period):
            try:
                for player_id in self._service.due_players():
                    self._pool.submit(self._safe_turn, player_id)
            except Exception:  # pragma: no cover - keep the loop alive no matter what
                log.exception("AI runner tick failed")

    def _safe_turn(self, player_id: str) -> None:
        try:
            self._service.run_turn(player_id)
        except Exception:
            log.exception("AI turn failed for %s…", player_id[:6])
