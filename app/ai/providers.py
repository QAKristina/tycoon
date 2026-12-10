"""Decision providers for the AI Rector (Strategy pattern, chosen in configuration).

* ``PlannerRector`` - picks the best planner action and writes the diary from
  templates. Zero cost, fully offline, deterministic. Default and fallback.
* ``OllamaRector`` - a small open-weights model served by Ollama on the demo
  laptop, asked for structured JSON output.
* ``GuardedRector`` - a **Proxy** around a language-model provider: timeout,
  validation, one retry, content rules, a circuit breaker, and automatic fallback
  to the planner. The rest of the application only ever talks to the proxy.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from pydantic import ValidationError

from app.ai.content import clean, invented_number, violation
from app.ai.observation import Observation
from app.ai.schemas import DECISION_JSON_SCHEMA, RectorDecision
from app.ai.templates import diary_line, expected_effect, template_key

PROMPT_VERSION = "rector-v2"

SYSTEM_PROMPT = """You are the AI Rector of a FICTIONAL university in a cheerful management game.
You receive the game state as JSON (observation_version 2). Choose exactly ONE action from
"legal_actions" and copy its "id" exactly into "action_id".
How the game works: buildings, staff and faculties have LEVELS. "unlock:" builds or opens
something (level 1), "hire:" hires a staff role, "upgrade:<id>:+<n>" adds n levels. At
milestone levels (10, 25, 50, 100...) output doubles ("reaches_milestone": true). Staff
cost an upkeep per second. An action with "time_to_afford_s" is not affordable yet:
choosing it means saving up for it. Prefer a high "projected_10min.score".
If "pending_choice" is not null, a crisis needs an answer: you MUST pick one of the
"resolve_event:" actions (they are the only ones listed then).
Write "reasoning" as one short, funny, kind diary entry (max 2 sentences, max 200
characters) that starts with "Day <day>." and may mention levels or milestones.
Write "expected_effect" in max 12 words.
Rules: everything is fictional. Never mention real people, real universities, countries,
nationalities, religions or politics. No insults, no crude language. Never write numbers
or amounts of money except the day. Reply with JSON only."""


class ProviderError(Exception):
    """A provider produced no usable decision (e.g. JSON that does not fit the schema)."""


class ProviderUnavailable(ProviderError):
    """The provider cannot be reached at all (network error, server down)."""


class RectorProvider(Protocol):
    name: str
    model: str

    def decide(self, observation: Observation) -> RectorDecision: ...


# --------------------------------------------------------------------------- planner


class PlannerRector:
    name = "planner"
    model = "rollout-planner"

    def decide(self, observation: Observation) -> RectorDecision:
        if not observation.ranked:
            raise ProviderError("No legal actions.")
        action = observation.ranked[0].action
        projected: dict[str, Any] = {}
        for entry in observation.payload["legal_actions"]:
            if entry["id"] == action.id:
                projected = entry.get("projected_10min", {})
        key = template_key(
            action.kind, action.category, action.reaches_milestone, saving=not action.valid
        )
        return RectorDecision(
            action_id=action.id,
            reasoning=diary_line(key, action.label, observation.day, observation.digest),
            expected_effect=expected_effect(key, projected),
        )


# --------------------------------------------------------------------------- ollama


class OllamaRector:
    """Calls ``POST /api/chat`` of a local Ollama server with a JSON schema."""

    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 10.0,
        client: httpx.Client | None = None,
        cpu_only: bool = False,
        threads: int | None = None,
        gpu_layers: int | None = None,
    ) -> None:
        self._gpu_layers = gpu_layers
        self.model = model
        self._cpu_only = cpu_only
        self._threads = threads
        self._url = base_url.rstrip("/") + "/api/chat"
        self._tags_url = base_url.rstrip("/") + "/api/tags"
        self._timeout = timeout
        self._client = client or httpx.Client(timeout=timeout)

    def request_body(self, observation: Observation) -> dict[str, Any]:
        options: dict[str, Any] = {"temperature": 0.7, "num_predict": 120, "num_ctx": 2048}
        if self._cpu_only:
            options["num_gpu"] = 0  # no layers on the GPU: it stays free for the screen
        elif self._gpu_layers is not None:
            options["num_gpu"] = self._gpu_layers
        if self._threads:
            options["num_thread"] = self._threads
        return {
            "model": self.model,
            "stream": False,
            "format": DECISION_JSON_SCHEMA,
            # A small context window keeps the model's memory footprint low on a laptop.
            "options": options,
            "keep_alive": "30m",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": observation.text},
            ],
        }

    def decide(self, observation: Observation) -> RectorDecision:
        try:
            response = self._client.post(
                self._url, json=self.request_body(observation), timeout=self._timeout
            )
            response.raise_for_status()
            content = response.json()["message"]["content"]
            return RectorDecision.model_validate_json(content)
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Ollama unreachable ({exc.__class__.__name__})") from exc
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ProviderError("Ollama returned an unexpected response.") from exc
        except ValidationError as exc:
            raise ProviderError("Ollama returned JSON that does not match the schema.") from exc

    def health(self) -> tuple[bool, str]:
        """Is Ollama reachable, and is the configured model pulled?"""
        try:
            response = self._client.get(self._tags_url, timeout=2.0)
            response.raise_for_status()
            names = {m.get("name", "") for m in response.json().get("models", [])}
        except (httpx.HTTPError, ValueError, AttributeError):
            return False, "Ollama is not reachable."
        if self.model in names or f"{self.model}:latest" in names:
            return True, f"Ollama is up, model '{self.model}' is available."
        return False, f"Ollama is up, but model '{self.model}' is not pulled."


# --------------------------------------------------------------------------- proxy


@dataclass(frozen=True, slots=True)
class GuardedDecision:
    decision: RectorDecision
    provider: str
    model: str
    latency_ms: float
    fallback_reason: str | None = None

    @property
    def offline_brain(self) -> bool:
        return self.fallback_reason is not None


class GuardedRector:
    """Proxy: "the AI decides, the engine owns the numbers"."""

    def __init__(
        self,
        primary: RectorProvider | None,
        fallback: PlannerRector | None = None,
        timeout: float = 10.0,
        retries: int = 1,
        cooldown: float = 60.0,
        clock: Any = time.monotonic,
    ) -> None:
        self.primary = primary
        self.fallback = fallback or PlannerRector()
        self._timeout = timeout
        self._retries = retries
        self._cooldown = cooldown
        self._clock = clock
        self._down_until = 0.0
        self.last_error: str | None = None
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="rector-llm")

    @property
    def name(self) -> str:
        return self.primary.name if self.primary else self.fallback.name

    @property
    def model(self) -> str:
        return self.primary.model if self.primary else self.fallback.model

    @property
    def online(self) -> bool:
        """False while the circuit breaker keeps the language model switched off."""
        return self.primary is not None and self._clock() >= self._down_until

    def decide(self, observation: Observation) -> GuardedDecision:
        started = time.perf_counter()
        if self.primary is None:
            return self._planner(observation, started, None)
        if not self.online:
            return self._planner(observation, started, f"offline brain: {self.last_error}")

        reason = "unknown error"
        for _attempt in range(1 + self._retries):
            try:
                decision = self._call_with_timeout(observation)
            except FutureTimeout:
                reason = f"timeout after {self._timeout:g}s"
                self._trip(reason)
                break  # a slow model will be slow again: do not retry
            except ProviderUnavailable as exc:
                reason = str(exc)
                self._trip(reason)  # no point in retrying a server that is down
                break
            except ProviderError as exc:
                reason = str(exc)
                continue  # bad output: one more try
            problem = self._check(decision, observation)
            if problem is None:
                cleaned = decision.model_copy(
                    update={
                        "reasoning": clean(decision.reasoning),
                        "expected_effect": clean(decision.expected_effect, 160),
                    }
                )
                return GuardedDecision(cleaned, self.primary.name, self.primary.model, _ms(started))
            reason = problem
        return self._planner(observation, started, reason)

    # ------------------------------------------------------------------ helpers

    def _call_with_timeout(self, observation: Observation) -> RectorDecision:
        if self.primary is None:  # checked by the caller; keeps mypy and bandit happy
            raise ProviderUnavailable("No language model configured.")
        future = self._pool.submit(self.primary.decide, observation)
        return future.result(timeout=self._timeout)

    @staticmethod
    def _check(decision: RectorDecision, observation: Observation) -> str | None:
        if decision.action_id not in observation.legal_ids:
            return f"illegal action '{decision.action_id[:40]}'"
        bad = violation(decision.reasoning) or violation(decision.expected_effect)
        if bad:
            return f"content rule: '{bad}'"
        number = invented_number(decision.reasoning)
        if number:
            return f"invented a number: '{number}'"
        return None

    def _trip(self, reason: str) -> None:
        self.last_error = reason
        self._down_until = self._clock() + self._cooldown

    def _planner(
        self, observation: Observation, started: float, reason: str | None
    ) -> GuardedDecision:
        decision = self.fallback.decide(observation)
        return GuardedDecision(
            decision, self.fallback.name, self.fallback.model, _ms(started), reason
        )


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)
