import pytest

from app.domain.errors import InsufficientResources
from app.domain.models import Wallet
from app.domain.values import Cost, Rates
from app.game.economy import ExponentialCost, FlatCost, LinearProduction, MilestoneProduction


@pytest.mark.parametrize(("owned", "quantity"), [(0, 1), (0, 10), (5, 1), (12, 7), (40, 25)])
def test_exponential_cost_matches_sum_of_individual_prices(owned: int, quantity: int) -> None:
    strategy = ExponentialCost(1.15)
    base = Cost(budget=100, knowledge=10)
    expected = sum(100 * 1.15 ** (owned + i) for i in range(quantity))
    total = strategy.total_cost(base, owned, quantity)
    assert total.budget == pytest.approx(expected)
    assert total.knowledge == pytest.approx(expected / 10)


@pytest.mark.parametrize("budget", [0, 14.99, 15, 100, 1234.5, 1e9])
def test_max_affordable_is_the_largest_affordable_quantity(budget: float) -> None:
    strategy = ExponentialCost(1.15)
    base = Cost(budget=15)
    wallet = Wallet(budget=budget)
    quantity = strategy.max_affordable(base, owned=3, wallet=wallet, cap=500)
    if quantity:
        assert wallet.can_afford(strategy.total_cost(base, 3, quantity))
    if quantity < 500:
        assert not wallet.can_afford(strategy.total_cost(base, 3, quantity + 1))


def test_max_affordable_respects_both_currencies_and_cap() -> None:
    strategy = ExponentialCost(2.0)
    wallet = Wallet(budget=1e12, knowledge=3)  # knowledge is the bottleneck: 1 + 2 = 3
    assert strategy.max_affordable(Cost(budget=1, knowledge=1), 0, wallet, cap=100) == 2
    assert strategy.max_affordable(Cost(budget=1), 0, Wallet(budget=1e12), cap=5) == 5


def test_exponential_cost_rejects_growth_below_one() -> None:
    with pytest.raises(ValueError, match="growth"):
        ExponentialCost(1.0)


def test_flat_cost() -> None:
    strategy = FlatCost()
    assert strategy.total_cost(Cost(10, 5), owned=7, quantity=3) == Cost(30, 15)
    assert strategy.max_affordable(Cost(10), 0, Wallet(budget=25), cap=1) == 1
    assert strategy.max_affordable(Cost(10), 0, Wallet(budget=5), cap=1) == 0


@pytest.mark.parametrize(
    ("count", "factor"),
    [(0, 0), (1, 1), (9, 9), (10, 20), (24, 48), (25, 100), (50, 400)],
)
def test_milestone_production_doubles_at_milestones(count: int, factor: float) -> None:
    assert MilestoneProduction().output_factor(count) == factor


def test_milestone_next_and_linear_strategy() -> None:
    assert MilestoneProduction().next_milestone(0) == 10
    assert MilestoneProduction().next_milestone(10) == 25
    assert MilestoneProduction().next_milestone(10_000) is None
    assert LinearProduction().output_factor(3) == 3
    assert LinearProduction().next_milestone(3) is None


def test_wallet_pay_never_goes_negative() -> None:
    wallet = Wallet(budget=10, knowledge=5)
    wallet.pay(Cost(10, 5))
    assert (wallet.budget, wallet.knowledge) == (0, 0)
    with pytest.raises(InsufficientResources):
        wallet.pay(Cost(budget=0.01))


def test_rates_arithmetic() -> None:
    r = Rates(1, 2, 3, 4) + Rates(1, 1, 1, 1)
    assert r == Rates(2, 3, 4, 5)
    assert r.scaled(2) == Rates(4, 6, 8, 10)
    assert r.scale_component("knowledge", 0) == Rates(2, 0, 4, 5)
    assert Rates().is_zero and not r.is_zero
    with pytest.raises(ValueError, match="Unknown"):
        r.scale_component("happiness", 2)
    assert (Cost(1, 2) + Cost(3, 4)) * 2 == Cost(8, 12)
    assert Cost().is_free
