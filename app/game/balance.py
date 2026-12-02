"""Global balancing constants. Change these to tune the whole economy."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Balance:
    # Clicking "Approve Another Administrative Document"
    base_click: float = 1.0
    max_clicks_per_second: float = 20.0  # anti auto-clicker limit (token bucket refill)
    click_burst: float = 40.0  # token bucket size

    # Students
    tuition_per_student: float = 0.08  # €/s per student
    knowledge_per_student: float = 0.04  # KP/s per student
    base_attraction: float = 0.25  # new students/s with zero reputation
    attraction_per_reputation: float = 0.04  # extra students/s per reputation point

    # Achievements and new games
    achievement_bonus: float = 0.01  # +1% to all production per achievement
    starting_budget: float = 10.0

    # Simulation
    offline_cap_seconds: float = 8 * 3600
    tick_seconds: float = 1.0
    max_slices: int = 600  # caps CPU work for very long absences

    # Random events
    event_min_interval: float = 45.0
    event_max_interval: float = 110.0
    event_choice_timeout: float = 90.0
    history_limit: int = 30
