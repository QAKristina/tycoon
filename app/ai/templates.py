"""Funny, kind diary lines for the planner Rector (no language model needed).

A template is picked deterministically from the observation hash, so the same
situation always produces the same text (reproducible demos and tests).
"""

from __future__ import annotations

from typing import Any

TEMPLATES: dict[str, tuple[str, ...]] = {
    "build": (
        "Day {day}. Built a {what}. The architects wanted marble; I said 'spreadsheet says no'.",
        "Day {day}. A new {what}! Students will need a map. And a coffee. Mostly the coffee.",
        "Day {day}. Approved the {what}. The rollouts liked it, and so did my lanyard.",
        "Day {day}. Ordered a {what}. Ten simulated futures agreed. The eleventh was napping.",
    ),
    "hire": (
        "Day {day}. Hired a {what}. Onboarding took four forms and one very long sigh.",
        "Day {day}. Welcome, new {what}! Your desk is next to the printer. Courage.",
        "Day {day}. Another {what} joins the team. The coffee machine has been notified.",
    ),
    "faculty": (
        "Day {day}. Expanded the {what}. Somebody has to teach the people who teach.",
        "Day {day}. The {what} grows. New letterhead is already being designed.",
    ),
    "research": (
        "Day {day}. Funded '{what}'. Science is expensive, but ignorance invoices later.",
        "Day {day}. Research project '{what}' approved. The lab coats are ironed.",
    ),
    "event": (
        "Day {day}. Crisis! I chose '{what}'. Painful, but the simulations were clear.",
        "Day {day}. Responded to the chaos with '{what}'. Calm Rector, calm campus.",
    ),
    "wait": (
        "Day {day}. Did nothing on purpose. Saving up is also a strategy. A boring one.",
        "Day {day}. Waited. Every great purchase starts with an empty shopping cart.",
        "Day {day}. Watched the budget grow. It is like a garden, but with invoices.",
    ),
}

EFFECTS: dict[str, str] = {
    "build": "More {gain} for the campus over the next ten minutes.",
    "hire": "More {gain} from day one (after the coffee break).",
    "faculty": "University-wide bonus: more {gain}.",
    "research": "A permanent boost: more {gain}.",
    "event": "Damage control: the best of the available options.",
    "wait": "Budget grows so the next big purchase becomes affordable.",
}


def _short_label(kind: str, label: str) -> str:
    # Event labels look like "Internet down: Call the IT admin" - keep the answer only.
    return label.split(": ", 1)[-1] if kind == "event" else label


def diary_line(kind: str, label: str, day: int, digest: str) -> str:
    options = TEMPLATES.get(kind, TEMPLATES["wait"])
    pick = int(digest[:8], 16) % len(options) if digest else 0
    return options[pick].format(day=day, what=_short_label(kind, label))


def expected_effect(kind: str, projected: dict[str, Any]) -> str:
    gains = []
    if projected.get("kp_rate_pct", 0) > 0:
        gains.append(f"knowledge (+{projected['kp_rate_pct']}% KP/s)")
    if projected.get("budget_rate_pct", 0) > 0:
        gains.append(f"money (+{projected['budget_rate_pct']}% €/s)")
    if projected.get("rank_progress_pct", 0) > 0:
        gains.append(f"progress to the next rank (+{projected['rank_progress_pct']}%)")
    gain = " and ".join(gains[:2]) or "momentum"
    return EFFECTS.get(kind, EFFECTS["wait"]).format(gain=gain)
