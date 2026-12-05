"""Small immutable value objects used by the economy."""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True, slots=True)
class Cost:
    """Price of something. Most things cost Budget; academic things also cost Knowledge."""

    budget: float = 0.0
    knowledge: float = 0.0

    def __add__(self, other: Cost) -> Cost:
        return Cost(self.budget + other.budget, self.knowledge + other.knowledge)

    def __mul__(self, factor: float) -> Cost:
        return Cost(self.budget * factor, self.knowledge * factor)

    __rmul__ = __mul__

    @property
    def is_free(self) -> bool:
        return self.budget <= 0 and self.knowledge <= 0


@dataclass(frozen=True, slots=True)
class Rates:
    """Production per second. ``attraction`` is new students per second."""

    budget: float = 0.0
    knowledge: float = 0.0
    reputation: float = 0.0
    attraction: float = 0.0

    def __add__(self, other: Rates) -> Rates:
        return Rates(
            self.budget + other.budget,
            self.knowledge + other.knowledge,
            self.reputation + other.reputation,
            self.attraction + other.attraction,
        )

    def scaled(self, factor: float) -> Rates:
        return Rates(
            self.budget * factor,
            self.knowledge * factor,
            self.reputation * factor,
            self.attraction * factor,
        )

    def scale_component(self, component: str, factor: float) -> Rates:
        """Return a copy where only one component (e.g. ``"knowledge"``) is multiplied."""
        values = {f.name: getattr(self, f.name) for f in fields(self)}
        if component not in values:
            raise ValueError(f"Unknown rate component: {component}")
        values[component] *= factor
        return Rates(**values)

    @property
    def is_zero(self) -> bool:
        return not (self.budget or self.knowledge or self.reputation or self.attraction)


RATE_COMPONENTS: tuple[str, ...] = ("budget", "knowledge", "reputation", "attraction")
