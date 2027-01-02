"""Simulation engine: funds, portfolios and the Monte Carlo run.

All rates are fractions, so 12.5% is written as 0.125. The database and the
web forms use 12.50, so the Flask/database layer must convert each percentage
with float(value) / 100 before calling the engine.
"""

import math
from abc import ABC, abstractmethod

import numpy as np

from simulator.ds import binary_search
from simulator.exceptions import (
    AllocationMismatchError,
    InvalidHorizonError,
    InvalidInputError,
    NegativeInvestmentError,
)

# Limits from ARCHITECTURE.md section 3, with percentages written as fractions.
MIN_SIP, MAX_SIP = 500, 200000
MIN_STEP_UP, MAX_STEP_UP = 0, 0.25
MIN_HORIZON_YEARS, MAX_HORIZON_YEARS = 5, 25
MIN_GOAL, MAX_GOAL = 100000, 50000000
MIN_INFLATION, MAX_INFLATION = 0.03, 0.12


def _is_number(value):
    """Return True for a finite int or float (rejecting bool, nan, inf, and text)."""
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def _check_range(name, value, low, high):
    """Raise InvalidInputError unless value is a number from low to high."""
    # nan fails every comparison, so "not low <= value" also catches nan.
    if not _is_number(value) or not low <= value <= high:
        raise InvalidInputError(f"{name} must be a number from {low} to {high}.")


class InvestmentScheme(ABC):
    """A mutual fund. Each fund type decides its own expected return."""

    def __init__(self, name, min_return, max_return, volatility, expense_ratio):
        if not min_return <= max_return:
            raise InvalidInputError("Minimum return cannot be above maximum return.")
        self.name = name
        self.min_return = min_return
        self.max_return = max_return
        self.volatility = volatility
        self.expense_ratio = expense_ratio

    @abstractmethod
    def expected_return(self):
        """Return the expected annual return before costs."""

    def net_return(self):
        """Return the expected annual return after the fund's fee."""
        return self.expected_return() - self.expense_ratio


class EquityFund(InvestmentScheme):
    def expected_return(self):
        """Middle of the return band."""
        return self.min_return + 0.50 * (self.max_return - self.min_return)


class HybridFund(InvestmentScheme):
    def expected_return(self):
        """40% of the way up the return band."""
        return self.min_return + 0.40 * (self.max_return - self.min_return)


class DebtFund(InvestmentScheme):
    def expected_return(self):
        """25% of the way up the return band."""
        return self.min_return + 0.25 * (self.max_return - self.min_return)


class Portfolio:
    """A monthly SIP split across funds. allocations: list of (scheme, fraction)."""

    def __init__(self, monthly_sip, step_up, horizon_years, target_goal,
                 inflation, allocations):
        if _is_number(monthly_sip) and monthly_sip <= 0:
            raise NegativeInvestmentError("Monthly SIP must be more than zero.")
        _check_range("Monthly SIP", monthly_sip, MIN_SIP, MAX_SIP)
        _check_range("Step-up", step_up, MIN_STEP_UP, MAX_STEP_UP)
        _check_range("Target goal", target_goal, MIN_GOAL, MAX_GOAL)
        _check_range("Inflation", inflation, MIN_INFLATION, MAX_INFLATION)

        if (isinstance(horizon_years, bool)
                or not isinstance(horizon_years, int)
                or not MIN_HORIZON_YEARS <= horizon_years <= MAX_HORIZON_YEARS):
            raise InvalidHorizonError("Horizon must be a whole number from 5 to 25.")

        # Shares above 0 that add up to 1 can never be more than 1 each.
        seen_names = set()
        for scheme, fraction in allocations:
            if scheme.name in seen_names:
                raise AllocationMismatchError("Each fund can be picked only once.")
            seen_names.add(scheme.name)
            if not _is_number(fraction) or not fraction > 0:
                raise AllocationMismatchError("Each allocation must be above 0%.")
        # Decimals are not exact (0.1 + 0.2 != 0.3), so allow a tiny gap.
        total = sum(fraction for _, fraction in allocations)
        if abs(total - 1) > 1e-6:
            raise AllocationMismatchError("Allocations must add up to 100%.")

        self.monthly_sip = monthly_sip
        self.step_up = step_up
        self.horizon_years = horizon_years
        self.target_goal = target_goal
        self.inflation = inflation
        self.allocations = allocations

    def annual_return(self):
        """Allocation-weighted average of the funds' net returns."""
        return sum(scheme.net_return() * fraction
                   for scheme, fraction in self.allocations)

    def annual_volatility(self):
        """Allocation-weighted average volatility (assumes funds move together)."""
        return sum(scheme.volatility * fraction
                   for scheme, fraction in self.allocations)

    def monthly_sips(self):
        """Return the SIP for every month. It steps up every 12 months."""
        months = np.arange(self.horizon_years * 12)
        years_completed = months // 12
        return self.monthly_sip * (1 + self.step_up) ** years_completed

    def fixed_projection(self):
        """Return month-end balances if the return were the same every month."""
        monthly_return = self.annual_return() / 12
        balance = 0.0
        balances = []
        for sip in self.monthly_sips():
            balance = (balance + sip) * (1 + monthly_return)
            balances.append(float(balance))
        return balances

    def find_goal_month(self):
        """Return the first month (from 1) the fixed projection meets the goal."""
        # Binary search needs rising values, and the fixed projection always rises.
        index = binary_search(self.fixed_projection(), self.target_goal)
        if index == -1:
            return None
        return index + 1  # Index 0 is month 1.

    def run_simulation(self, num_paths=1000, seed=42):
        """Run the Monte Carlo simulation and return a dict of results."""
        if num_paths < 1:
            raise InvalidInputError("Number of paths must be at least 1.")
        sips = self.monthly_sips()
        months = len(sips)
        mu = self.annual_return() / 12
        sigma = self.annual_volatility() / np.sqrt(12)

        # One row per path, one column per month. The seed makes it repeatable.
        rng = np.random.default_rng(seed)
        returns = rng.normal(mu, sigma, size=(num_paths, months))

        paths = np.zeros((num_paths, months))
        balance = np.zeros(num_paths)
        for month in range(months):
            balance = (balance + sips[month]) * (1 + returns[:, month])
            paths[:, month] = balance

        yearly = []
        for year in range(1, self.horizon_years + 1):
            year_end = paths[:, year * 12 - 1]
            nominal = float(np.median(year_end))
            yearly.append({
                "year": year,
                "invested": float(sips[:year * 12].sum()),
                "nominal_median": nominal,
                "real_median": nominal / (1 + self.inflation) ** year,
                "p10": float(np.percentile(year_end, 10)),
                "p90": float(np.percentile(year_end, 90)),
            })

        final = yearly[-1]
        return {
            "total_invested": final["invested"],
            "nominal_median": final["nominal_median"],
            "real_median": final["real_median"],
            "p10_corpus": final["p10"],
            "p90_corpus": final["p90"],
            # balance now holds the final corpus of every path.
            "success_rate": float(np.mean(balance >= self.target_goal) * 100),
            "goal_month": self.find_goal_month(),
            "yearly": yearly,
            "paths": paths,
        }

    def __add__(self, other):
        """Merge two portfolios that share the same plan settings."""
        if not isinstance(other, Portfolio):
            return NotImplemented
        for field in ("horizon_years", "target_goal", "step_up", "inflation"):
            if getattr(self, field) != getattr(other, field):
                raise ValueError(f"Cannot merge: {field} is different.")

        total_sip = self.monthly_sip + other.monthly_sip
        merged = {}  # fund name -> (scheme, fraction)
        for portfolio in (self, other):
            weight = portfolio.monthly_sip / total_sip
            for scheme, fraction in portfolio.allocations:
                _, already = merged.get(scheme.name, (scheme, 0))
                merged[scheme.name] = (scheme, already + fraction * weight)

        return Portfolio(total_sip, self.step_up, self.horizon_years,
                         self.target_goal, self.inflation, list(merged.values()))
