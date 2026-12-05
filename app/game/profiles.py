"""Balance profiles: every economy number in one place, selectable in configuration.

* ``balance_v1`` - the economy exactly as it was before the level rework
  (``catalog_data.py`` + ``Balance()``). Characterization tests pin it.
* ``balance_v2`` - the same catalogue with documented overrides: staff upkeep,
  happiness, tuned mid/late-game numbers. Tuned with ``python -m sim economy``;
  see ``docs/economy-v2-report.md``.

Rank thresholds and event magnitudes are shared by both profiles (they live in
``progression.py`` and ``event_data.py`` as data).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace
from functools import cache
from typing import Any

from app.game.balance import Balance
from app.game.catalog import Catalog
from app.game.catalog_data import ALL_ITEMS
from app.game.economy import ExponentialCost

DEFAULT_PROFILE = "balance_v1"


@dataclass(frozen=True)
class BalanceProfile:
    name: str
    balance: Balance
    catalog: Catalog
    description: str


# --------------------------------------------------------------------------- v2 data

V2_BALANCE: dict[str, Any] = {
    "profile": "balance_v2",
    "tuition_per_student": 0.10,  # v1: 0.08 - students pay for the staff upkeep
    "happiness_enabled": True,
}

# Level price growth per level (v1: 1.15 for buildings and staff). Gentler for the mid
# and late game (items from €1,000 up), so the Vice-Rector -> Rector stretch moves on;
# cheap early items, faculties (x4.0), coffee (x1.3) and research (flat) keep theirs.
V2_GROWTH = 1.13
V2_GROWTH_FROM_COST = 1_000

# Item overrides: keys replace the v1 spec values.
V2_ITEMS: dict[str, dict[str, Any]] = {
    # Coffee still boosts all production and now also makes people happy (KP + attraction).
    "coffee_machine": {"bonuses": [("all", 0.02, "add"), ("happiness", 0.02, "add")]},
    # More seats in the mid game: the Vice-Rector -> Rector plateau was seat-bound.
    "lecture_hall": {"capacity": 220},
}

# Staff salaries: upkeep per level = hiring price / 10,000 per second.
V2_UPKEEP_DIVISOR = 10_000


def _v2_specs() -> list[dict[str, Any]]:
    specs = copy.deepcopy(ALL_ITEMS)
    for spec in specs:
        spec.update(V2_ITEMS.get(spec["id"], {}))
        if (
            spec["category"] in ("building", "staff")
            and "cost_strategy" not in spec
            and spec["cost"]["budget"] >= V2_GROWTH_FROM_COST
        ):
            spec["cost_strategy"] = ExponentialCost(V2_GROWTH)
        if spec.get("category") == "staff":
            spec["upkeep"] = round(spec["cost"]["budget"] / V2_UPKEEP_DIVISOR, 4)
    return specs


@cache
def get_profile(name: str) -> BalanceProfile:
    if name == "balance_v1":
        return BalanceProfile(
            name, Balance(), Catalog.from_specs(ALL_ITEMS), "The original economy."
        )
    if name == "balance_v2":
        return BalanceProfile(
            name,
            replace(Balance(), **V2_BALANCE),
            Catalog.from_specs(_v2_specs()),
            "Levels with milestones, staff upkeep, happiness, tuned pacing.",
        )
    raise ValueError(f"Unknown balance profile '{name}' (balance_v1, balance_v2)")


PROFILE_NAMES: tuple[str, ...] = ("balance_v1", "balance_v2")
