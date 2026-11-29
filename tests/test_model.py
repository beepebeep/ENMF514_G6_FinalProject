"""Tests for the plant expansion optimizer. Run from the project root:  python -m pytest tests -v"""

import itertools
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from Department_Optimization_Core import (  # noqa: E402
    Department,
    baseline_equal_split,
    optimize_expansion,
    validate_inputs,
)

DEFAULTS = [
    Department("Cutting", 120, "new machine", 50_000.0, 20),
    Department("Assembly", 100, "new workstation", 30_000.0, 15),
    Department("Painting", 140, "new booth", 40_000.0, 25),
]

# Small case solved by hand (see test_hand_verified_case).
SMALL = [
    Department("A", 10, "unit", 20.0, 5),
    Department("B", 20, "unit", 30.0, 10),
]


def brute_force(capital, departments, max_units=40):
    """Enumerate every purchase plan; return the best throughput."""
    best = -1
    for plan in itertools.product(range(max_units + 1), repeat=len(departments)):
        spend = sum(d.cost_per_unit * u for d, u in zip(departments, plan))
        if spend <= capital:
            best = max(best, min(d.base_flow + d.gain_per_unit * u
                                 for d, u in zip(departments, plan)))
    return best


# ---- Correctness on cases with independently known answers ----

def test_hand_verified_case():
    # capital 100: z=25 needs A x=3 ($60) + B x=1 ($30) = $90; z=30 needs $110 > $100.
    r = optimize_expansion(100, SMALL)
    assert r.status == "Optimal"
    assert r.throughput_after == 25
    assert [d.units_bought for d in r.departments] == [3, 1]
    assert r.total_spent == 90
    assert r.unspent_capital == 10


def test_matches_brute_force_on_default_case():
    r = optimize_expansion(1_000_000, DEFAULTS)
    assert r.throughput_after == brute_force(1_000_000, DEFAULTS)


def test_returned_decisions_are_feasible():
    r = optimize_expansion(1_000_000, DEFAULTS)
    assert r.total_spent <= 1_000_000 + 1e-6
    assert all(float(d.units_bought).is_integer() and d.units_bought >= 0
               for d in r.departments)
    assert r.throughput_after == min(d.new_flow for d in r.departments)


def test_no_money_wasted_on_non_bottleneck():
    # Second solve: spend is the minimum that achieves the optimal throughput.
    r = optimize_expansion(100, SMALL)
    assert r.total_spent == 90  # not 100 even though 100 is available


def test_failed_second_solve_is_reported(monkeypatch):
    import pulp
    original = pulp.LpProblem.solve
    calls = []

    def fake_solve(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        calls.append(1)
        if len(calls) == 2:          # second solve (minimize spend)
            self.status = pulp.LpStatusNotSolved
        return result

    monkeypatch.setattr(pulp.LpProblem, "solve", fake_solve)
    r = optimize_expansion(100, SMALL)
    assert r.throughput_after == 25
    assert any("second solve" in n for n in r.notes)


def test_no_notes_on_normal_run():
    assert optimize_expansion(100, SMALL).notes == []


# ---- Baseline comparison ----

def test_baseline_is_feasible_and_not_better_than_optimum():
    opt = optimize_expansion(1_000_000, DEFAULTS)
    base = baseline_equal_split(1_000_000, DEFAULTS)
    assert base.total_spent <= 1_000_000
    assert base.throughput_after <= opt.throughput_after


def test_baseline_hand_case():
    # $50 each: A buys 2 ($40) -> 20, B buys 1 ($30) -> 30; throughput 20.
    base = baseline_equal_split(100, SMALL)
    assert [d.units_bought for d in base.departments] == [2, 1]
    assert base.throughput_after == 20


def test_no_improvement_outcome():
    # One department: baseline equals optimum, so there is nothing to gain.
    one = [Department("Only", 10, "unit", 10.0, 5)]
    assert (baseline_equal_split(100, one).throughput_after
            == optimize_expansion(100, one).throughput_after)


# ---- Scenario variations (base case vs changed inputs) ----

def test_more_capital_never_reduces_throughput():
    low = optimize_expansion(500_000, DEFAULTS).throughput_after
    high = optimize_expansion(1_500_000, DEFAULTS).throughput_after
    assert high >= low


def test_higher_costs_never_increase_throughput():
    pricey = [Department(d.name, d.base_flow, d.unit_label, d.cost_per_unit * 2,
                         d.gain_per_unit) for d in DEFAULTS]
    base = optimize_expansion(1_000_000, DEFAULTS).throughput_after
    assert optimize_expansion(1_000_000, pricey).throughput_after <= base


def test_zero_capital_keeps_current_throughput():
    r = optimize_expansion(0, DEFAULTS)
    assert r.throughput_after == r.throughput_before == 100
    assert all(d.units_bought == 0 for d in r.departments)


def test_capital_below_cheapest_unit_buys_nothing():
    r = optimize_expansion(10_000, DEFAULTS)  # cheapest unit costs 30,000
    assert r.throughput_after == r.throughput_before


# ---- Invalid inputs are rejected with a clear message ----

@pytest.mark.parametrize("capital, depts, fragment", [
    (-1, DEFAULTS, "capital"),
    (math.nan, DEFAULTS, "capital"),
    (1000, [], "At least one department"),
    (1000, [Department("X", 10, "u", -5.0, 5)], "cost per unit must be > 0"),
    (1000, [Department("X", 10, "u", 5.0, 0)], "flow increase per unit must be > 0"),
    (1000, [Department("X", -1, "u", 5.0, 5)], "base flow rate must be >= 0"),
    (1000, [Department("X", 10.5, "u", 5.0, 5)], "whole number"),
    (1000, [Department("X", math.nan, "u", 5.0, 5)], "must be a number"),
    (1000, [Department("", 10, "u", 5.0, 5)], "name cannot be empty"),
    (1000, [Department("X", 10, "u", 5.0, 5), Department("x", 10, "u", 5.0, 5)],
     "used more than once"),
])
def test_invalid_inputs(capital, depts, fragment):
    assert any(fragment in e for e in validate_inputs(capital, depts))
    with pytest.raises(ValueError, match=fragment):
        optimize_expansion(capital, depts)
    with pytest.raises(ValueError):
        baseline_equal_split(capital, depts)
