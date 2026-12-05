"""Play one simulated university from the first classroom to Rector (or a time limit).

``run_game`` is a pure function of its ``RunSpec`` (plus the strategy's seed), so
it can run anywhere: a laptop core, a process pool, a SLURM array task or an MPI
rank. Same spec = same result.
"""

from __future__ import annotations

import contextlib
import copy
import time
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from app.domain.enums import RankId
from app.domain.errors import GameError
from app.game.actions import PURCHASE_KINDS, WAIT
from app.game.balance import Balance
from app.game.catalog import Catalog
from app.game.catalog_data import ALL_ITEMS
from app.game.engine import GameEngine
from app.game.profiles import DEFAULT_PROFILE, _v2_specs, get_profile
from app.game.progression import rank_state
from app.game.rng import SeededRandom
from sim.strategies import SIM_PLANNER, LLMRectorStrategy, make_strategy

RANK_KEYS: tuple[str, ...] = tuple(r.value for r in RankId)
CURVE_EVERY = 600.0  # sample the resource curves every 10 game-minutes


@dataclass(frozen=True, slots=True)
class BalanceSet:
    """A named variant of the economy: global ``Balance`` overrides and per-item multipliers."""

    name: str = "current"
    profile: str = DEFAULT_PROFILE  # base economy the overrides apply to
    balance: tuple[tuple[str, float], ...] = ()
    cost_mult: tuple[tuple[str, float], ...] = ()  # item id -> base cost multiplier
    production_mult: tuple[tuple[str, float], ...] = ()  # item id -> production multiplier

    def build(self) -> tuple[Balance, Catalog]:
        base = get_profile(self.profile)
        overrides: dict[str, Any] = dict(self.balance)
        balance = replace(base.balance, **overrides)
        if not self.cost_mult and not self.production_mult:
            return balance, base.catalog
        costs, prods = dict(self.cost_mult), dict(self.production_mult)
        specs = copy.deepcopy(ALL_ITEMS if self.profile == "balance_v1" else _v2_specs())
        for spec in specs:
            item_id = spec["id"]
            if item_id in costs:
                spec["cost"] = {k: v * costs[item_id] for k, v in spec.get("cost", {}).items()}
            if item_id in prods and "production" in spec:
                spec["production"] = {k: v * prods[item_id] for k, v in spec["production"].items()}
        return balance, Catalog.from_specs(specs)


@dataclass(frozen=True, slots=True)
class RunSpec:
    strategy: str
    seed: int
    hours: float = 4.0  # stop after this much game time ...
    stop_rank: str = RankId.RECTOR.value  # ... or when this rank is reached
    decide_every: float = 60.0  # game-seconds between decision points
    actions_per_step: int = 10  # at most this many actions per decision point
    clicks_per_second: float = 2.0  # every bot gets the same diligent intern clicking
    sim_step: float = 30.0  # simulation slice (coarser than the web game's 1 s)
    stall_minutes: float = 5.0  # "stalled" = nothing affordable for this long
    balance_set: BalanceSet = field(default_factory=BalanceSet)
    llm_url: str = "http://127.0.0.1:11434"
    llm_model: str = "llama3.2:3b"
    planner: tuple[tuple[str, float], ...] = ()  # PlannerConfig overrides for experiments


@dataclass(slots=True)
class RunResult:
    strategy: str
    seed: int
    balance_set: str
    rank_seconds: dict[str, float | None]
    final_rank: str
    reached_stop: bool
    game_seconds: float
    wall_seconds: float
    decisions: int
    purchases: int
    stalls: int
    stalled_minutes: float
    longest_stall_minutes: float
    decision_ms_mean: float
    fallbacks: int
    final: dict[str, float]
    curve: list[list[float]]  # [minute, €/s, KP/s, reputation, students]
    first_purchase_s: float | None = None
    first_faculty_s: float | None = None
    spend: dict[str, float] = field(default_factory=dict)  # € + KP spent per item

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def run_game(spec: RunSpec) -> RunResult:  # noqa: PLR0912, PLR0915 - one readable game loop
    started = time.perf_counter()
    balance, catalog = spec.balance_set.build()
    balance = replace(balance, tick_seconds=spec.sim_step)
    engine = GameEngine(catalog, balance, SeededRandom(spec.seed))
    planner_overrides: dict[str, Any] = dict(spec.planner)
    planner = replace(SIM_PLANNER, **planner_overrides)
    strategy = make_strategy(
        spec.strategy, spec.seed, balance, catalog, (spec.llm_url, spec.llm_model), planner
    )
    state = engine.new_game(f"{spec.seed:032x}", f"Sim U {spec.seed}", now=0.0)

    reached: dict[str, float | None] = dict.fromkeys(RANK_KEYS)
    reached[state.rank.value] = 0.0
    stop_order = RankId(spec.stop_rank).order
    curve: list[list[float]] = []
    next_sample = 0.0
    decisions = purchases = stalls = 0
    decision_seconds = 0.0
    stall_start: float | None = None
    stalled = longest = 0.0
    now = 0.0
    end = spec.hours * 3600
    first_purchase: float | None = None
    first_faculty: float | None = None
    spend: dict[str, float] = {}

    while now < end:
        now += spec.decide_every
        clicks = int(spec.clicks_per_second * spec.decide_every)
        engine.sync(state, now)
        while clicks > 0:  # the intern clicks in batches (200 is the API maximum)
            engine.click(state, min(200, clicks), now)
            clicks -= 200

        affordable = False
        # A language model needs seconds per answer: like in the live game it decides
        # once per decision point instead of up to ``actions_per_step`` times.
        limit = 1 if isinstance(strategy, LLMRectorStrategy) else spec.actions_per_step
        for _ in range(limit):
            actions = engine.legal_actions(state, now)
            affordable = affordable or any(a.kind in PURCHASE_KINDS for a in actions)
            t0 = time.perf_counter()
            choice = strategy.choose(engine, state, now, actions)
            decision_seconds += time.perf_counter() - t0
            decisions += 1
            if choice == WAIT or choice not in {a.id for a in actions}:
                break  # waiting, or saving up for something not affordable yet
            before = state.wallet.budget + state.wallet.knowledge
            with contextlib.suppress(GameError):
                engine.apply(state, choice, now)
                verb, _, rest = choice.partition(":")
                if verb in PURCHASE_KINDS:
                    purchases += 1
                    item_id = rest.split(":")[0]
                    spent = max(0.0, before - state.wallet.budget - state.wallet.knowledge)
                    spend[item_id] = spend.get(item_id, 0.0) + spent
                    first_purchase = now if first_purchase is None else first_purchase
                    category = engine.catalog.get(item_id).category.value
                    if first_faculty is None and category == "faculty":
                        first_faculty = now

        # Stall tracking: long stretches with nothing to buy are "dead zones".
        if affordable:
            if stall_start is not None:
                length = (now - stall_start) / 60
                if length >= spec.stall_minutes:
                    stalls += 1
                    stalled += length
                    longest = max(longest, length)
                stall_start = None
        elif stall_start is None:
            stall_start = now

        if state.rank.value and reached.get(state.rank.value) is None:
            for rank in RankId:  # promotions can skip a rank within one step
                if rank.order <= state.rank.order and reached[rank.value] is None:
                    reached[rank.value] = now
        if now >= next_sample:
            rates = engine.calculator.rates(state, now)
            w = state.wallet
            curve.append([round(now / 60, 1), round(rates.budget, 2), round(rates.knowledge, 2),
                          round(w.reputation, 1), round(w.students, 1)])  # fmt: skip
            next_sample += CURVE_EVERY
        if state.rank.order >= stop_order:
            break

    w = state.wallet
    fallbacks = strategy.fallbacks if isinstance(strategy, LLMRectorStrategy) else 0
    return RunResult(
        strategy=spec.strategy,
        seed=spec.seed,
        balance_set=spec.balance_set.name,
        rank_seconds=reached,
        final_rank=state.rank.value,
        reached_stop=state.rank.order >= stop_order,
        game_seconds=now,
        wall_seconds=round(time.perf_counter() - started, 4),
        decisions=decisions,
        purchases=purchases,
        stalls=stalls,
        stalled_minutes=round(stalled, 1),
        longest_stall_minutes=round(longest, 1),
        decision_ms_mean=round(decision_seconds * 1000 / max(1, decisions), 3),
        fallbacks=fallbacks,
        final={
            "budget": round(w.budget, 1),
            "knowledge": round(w.knowledge, 1),
            "reputation": round(w.reputation, 1),
            "students": round(w.students, 1),
            "items": float(sum(state.items.values())),
            "achievements": float(len(state.achievements)),
            "rank_index": float(rank_state(state.rank).index),
        },
        curve=curve,
        first_purchase_s=first_purchase,
        first_faculty_s=first_faculty,
        spend={k: round(v) for k, v in spend.items()},
    )
