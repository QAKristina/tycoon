"""Funny, kind diary lines for the planner Rector (no language model needed).

A template is picked deterministically from the observation hash, so the same
situation always produces the same text (reproducible demos and tests).
Keys are action kinds; "unlock" is split by category, upgrades mention levels.
"""

from __future__ import annotations

from typing import Any

TEMPLATES: dict[str, tuple[str, ...]] = {
    "build": (
        "Day {day}. Built a {what}. The architects wanted marble; I said 'spreadsheet says no'.",
        "Day {day}. A brand new {what}! Students will need a map. And a coffee.",
    ),
    "faculty": (
        "Day {day}. Opened the {what}. New letterhead is already being designed.",
        "Day {day}. The {what} opens its doors. Somebody has to teach the teachers.",
    ),
    "research": (
        "Day {day}. Funded '{what}'. Science is expensive, but ignorance invoices later.",
        "Day {day}. Research project '{what}' approved. The lab coats are ironed.",
    ),
    "hire": (
        "Day {day}. Hired a {what}. Onboarding took four forms and one very long sigh.",
        "Day {day}. Welcome, {what}! Your desk is next to the printer. Courage.",
    ),
    "upgrade": (
        "Day {day}. {what}. A little bigger, a little better, a little more paperwork.",
        "Day {day}. {what}. Nobody noticed the new floor except the elevator.",
    ),
    "milestone": (
        "Day {day}. {what}. Milestone reached, output doubled, the staff are suspicious.",
        "Day {day}. {what}! A milestone: twice the output for the same coffee budget.",
    ),
    "resolve_event": (
        "Day {day}. Crisis! I chose '{what}'. Painful, but the simulations were clear.",
        "Day {day}. Responded to the chaos with '{what}'. Calm Rector, calm campus.",
    ),
    "save": (
        "Day {day}. Saving up for {what}. Patience is also a management strategy.",
        "Day {day}. Not buying anything yet: {what} is worth the wait.",
    ),
    "wait": (
        "Day {day}. Did nothing on purpose. Saving up is also a strategy. A boring one.",
        "Day {day}. Watched the budget grow. It is like a garden, but with invoices.",
    ),
}

EFFECTS: dict[str, str] = {
    "build": "More {gain} for the campus over the next ten minutes.",
    "faculty": "University-wide bonus: more {gain}.",
    "research": "A permanent boost: more {gain}.",
    "hire": "More {gain} from day one (minus a modest salary).",
    "upgrade": "More {gain} from the next level.",
    "milestone": "Output doubles at the milestone: more {gain}.",
    "resolve_event": "Damage control: the best of the available options.",
    "save": "Money grows until the bigger purchase is affordable.",
    "wait": "Budget grows so the next big purchase becomes affordable.",
}


def template_key(kind: str, category: str | None, milestone: bool, saving: bool) -> str:
    if saving:
        return "save"
    if kind == "unlock":
        return {"faculty": "faculty", "research": "research"}.get(category or "", "build")
    if kind == "upgrade" and milestone:
        return "milestone"
    return kind if kind in TEMPLATES else "wait"


def _short_label(key: str, label: str) -> str:
    # Event labels look like "Internet down: Call the IT admin" - keep the answer only.
    return label.split(": ", 1)[-1] if key == "resolve_event" else label


def diary_line(key: str, label: str, day: int, digest: str) -> str:
    options = TEMPLATES.get(key, TEMPLATES["wait"])
    pick = int(digest[:8], 16) % len(options) if digest else 0
    return options[pick].format(day=day, what=_short_label(key, label))


def expected_effect(key: str, projected: dict[str, Any]) -> str:
    gains = []
    if (projected.get("kp_pct") or 0) > 0:
        gains.append(f"knowledge (+{projected['kp_pct']}% KP/s)")
    if (projected.get("budget_pct") or 0) > 0:
        gains.append(f"money (+{projected['budget_pct']}% €/s)")
    if (projected.get("rank_progress_pct") or 0) > 0:
        gains.append(f"progress to the next rank (+{projected['rank_progress_pct']}%)")
    gain = " and ".join(gains[:2]) or "momentum"
    return EFFECTS.get(key, EFFECTS["wait"]).format(gain=gain)
