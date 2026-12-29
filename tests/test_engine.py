"""Tests for engine.py, analytics.py and charts.py. Run: python -m unittest tests.test_engine"""

import base64
import unittest

import matplotlib.pyplot as plt
import numpy as np

from simulator.analytics import summary_stats, to_csv, yearly_dataframe
from simulator.charts import render_dashboard
from simulator.engine import (
    DebtFund,
    EquityFund,
    HybridFund,
    InvestmentScheme,
    Portfolio,
)
from simulator.exceptions import (
    AllocationMismatchError,
    InvalidHorizonError,
    InvalidInputError,
    NegativeInvestmentError,
)

NAN = float("nan")  # "Not a number"
INF = float("inf")


def make_portfolio(**changes):
    """Build a valid portfolio, replacing only the values a test cares about."""
    values = {
        "monthly_sip": 10000,
        "step_up": 0.10,
        "horizon_years": 10,
        "target_goal": 2500000,
        "inflation": 0.06,
        "allocations": [
            (EquityFund("Equity A", 0.10, 0.14, 0.18, 0.01), 0.6),
            (DebtFund("Debt A", 0.04, 0.08, 0.04, 0.005), 0.4),
        ],
    }
    values.update(changes)
    return Portfolio(**values)


class TestFunds(unittest.TestCase):
    def test_base_class_cannot_be_created(self):
        with self.assertRaises(TypeError):
            InvestmentScheme("Any", 0.10, 0.20, 0.15, 0.01)

    def test_expected_return_of_each_fund(self):
        band = ("Fund", 0.10, 0.20, 0.15, 0.01)
        self.assertAlmostEqual(EquityFund(*band).expected_return(), 0.15)
        self.assertAlmostEqual(HybridFund(*band).expected_return(), 0.14)
        self.assertAlmostEqual(DebtFund(*band).expected_return(), 0.125)

    def test_net_return_subtracts_fee(self):
        fund = EquityFund("Fund", 0.10, 0.20, 0.15, 0.01)
        self.assertAlmostEqual(fund.net_return(), 0.14)


class TestValidation(unittest.TestCase):
    def test_bad_sip(self):
        for sip in (-500, 0):
            with self.assertRaises(NegativeInvestmentError):
                make_portfolio(monthly_sip=sip)

    def test_sip_outside_limits_or_not_a_number(self):
        for sip in (499, 200001, NAN, INF, "10000"):
            with self.subTest(sip=sip), self.assertRaises(InvalidInputError):
                make_portfolio(monthly_sip=sip)

    def test_bad_step_up(self):
        # 10 is what we get if someone forgets to divide 10% by 100.
        for step_up in (-0.5, 0.26, 10, NAN):
            with self.subTest(step_up=step_up), self.assertRaises(InvalidInputError):
                make_portfolio(step_up=step_up)

    def test_bad_goal(self):
        for goal in (-1, 0, 99999, 50000001, NAN):
            with self.subTest(goal=goal), self.assertRaises(InvalidInputError):
                make_portfolio(target_goal=goal)

    def test_bad_inflation(self):
        for inflation in (-1, 0.02, 0.13, 6, NAN):
            with self.subTest(inflation=inflation), self.assertRaises(InvalidInputError):
                make_portfolio(inflation=inflation)

    def test_edge_limits_are_allowed(self):
        # Percentages are divided by 100 here, as the Flask/database layer must do.
        make_portfolio(monthly_sip=500, step_up=0 / 100, target_goal=100000,
                       inflation=3 / 100)
        make_portfolio(monthly_sip=200000, step_up=25 / 100, target_goal=50000000,
                       inflation=12 / 100)

    def test_bad_num_paths(self):
        for num_paths in (0, -1):
            with self.subTest(num_paths=num_paths), self.assertRaises(InvalidInputError):
                make_portfolio().run_simulation(num_paths=num_paths)

    def test_fund_min_return_above_max(self):
        with self.assertRaises(InvalidInputError):
            EquityFund("Fund", 0.20, 0.10, 0.15, 0.01)

    def test_bad_horizon(self):
        for years in (4, 26, 7.5, NAN):
            with self.assertRaises(InvalidHorizonError):
                make_portfolio(horizon_years=years)

    def test_edge_horizons_are_allowed(self):
        for years in (5, 25):
            self.assertEqual(make_portfolio(horizon_years=years).horizon_years, years)

    def test_bad_allocations(self):
        fund = EquityFund("Fund", 0.10, 0.20, 0.15, 0.01)
        # The fourth one adds up to 100%, but a share can never be negative.
        for allocations in ([], [(fund, 0.9)], [(fund, 1.1)],
                            [(fund, 1.5), (fund, -0.5)], [(fund, NAN)]):
            with self.subTest(allocations=allocations), self.assertRaises(AllocationMismatchError):
                make_portfolio(allocations=allocations)


class TestMaths(unittest.TestCase):
    def test_weighted_averages(self):
        portfolio = make_portfolio()
        # Net returns: equity 0.12 - 0.01 = 0.11, debt 0.05 - 0.005 = 0.045
        self.assertAlmostEqual(portfolio.annual_return(), 0.6 * 0.11 + 0.4 * 0.045)
        self.assertAlmostEqual(portfolio.annual_volatility(), 0.6 * 0.18 + 0.4 * 0.04)

    def test_sip_steps_up_after_12_months(self):
        sips = make_portfolio().monthly_sips()
        self.assertEqual(len(sips), 120)
        self.assertAlmostEqual(sips[11], 10000)
        self.assertAlmostEqual(sips[12], 11000)
        self.assertAlmostEqual(sips[24], 12100)

    def test_fixed_projection_by_hand(self):
        # 12% a year is 1% a month.
        fund = EquityFund("Fund", 0.12, 0.12, 0.0, 0.0)
        balances = make_portfolio(allocations=[(fund, 1.0)]).fixed_projection()
        self.assertAlmostEqual(balances[0], 10100)   # 10000 * 1.01
        self.assertAlmostEqual(balances[1], 20301)   # (10100 + 10000) * 1.01


class TestSimulation(unittest.TestCase):
    def test_result_keys_and_shapes(self):
        result = make_portfolio().run_simulation()
        self.assertEqual(set(result), {
            "total_invested", "nominal_median", "real_median", "p10_corpus",
            "p90_corpus", "success_rate", "goal_month", "yearly", "paths",
        })
        self.assertEqual(result["paths"].shape, (1000, 120))
        self.assertEqual(len(result["yearly"]), 10)

    def test_seed_controls_the_result(self):
        portfolio = make_portfolio()
        first = portfolio.run_simulation(seed=1)["paths"]
        again = portfolio.run_simulation(seed=1)["paths"]
        other = portfolio.run_simulation(seed=2)["paths"]
        self.assertTrue(np.array_equal(first, again))
        self.assertFalse(np.array_equal(first, other))

    def test_no_volatility_matches_fixed_projection(self):
        fund = EquityFund("Calm", 0.10, 0.14, 0.0, 0.01)
        portfolio = make_portfolio(allocations=[(fund, 1.0)])
        paths = portfolio.run_simulation(num_paths=3)["paths"]
        for path in paths:
            self.assertTrue(np.allclose(path, portfolio.fixed_projection()))

    def test_summary_numbers(self):
        result = make_portfolio().run_simulation()
        invested = sum(10000 * 12 * 1.10 ** year for year in range(10))
        self.assertAlmostEqual(result["total_invested"], invested, places=2)
        self.assertLessEqual(result["p10_corpus"], result["nominal_median"])
        self.assertLessEqual(result["nominal_median"], result["p90_corpus"])
        self.assertAlmostEqual(result["real_median"],
                               result["nominal_median"] / 1.06 ** 10, places=2)


class TestGoal(unittest.TestCase):
    def test_easy_goal(self):
        # The smallest goal allowed. At 1% a month the balance is about 94,622
        # after month 9 and 105,668 after month 10, so 100,000 is met in month 10.
        fund = EquityFund("Calm", 0.12, 0.12, 0.0, 0.0)
        portfolio = make_portfolio(target_goal=100000, allocations=[(fund, 1.0)])
        result = portfolio.run_simulation()
        self.assertEqual(result["success_rate"], 100)
        self.assertEqual(result["goal_month"], 10)

    def test_hard_goal(self):
        # The largest goal allowed, 5 crore, is far too much for this SIP.
        result = make_portfolio(target_goal=50000000).run_simulation()
        self.assertEqual(result["success_rate"], 0)
        self.assertIsNone(result["goal_month"])


class TestAdd(unittest.TestCase):
    def test_merge_weights_by_sip_and_combines_shared_funds(self):
        equity = EquityFund("Equity A", 0.10, 0.14, 0.18, 0.01)
        debt = DebtFund("Debt A", 0.04, 0.08, 0.04, 0.005)
        first = make_portfolio(monthly_sip=10000, allocations=[(equity, 1.0)])
        second = make_portfolio(monthly_sip=30000,
                                allocations=[(equity, 0.5), (debt, 0.5)])
        merged = first + second
        fractions = {scheme.name: part for scheme, part in merged.allocations}
        self.assertEqual(merged.monthly_sip, 40000)
        self.assertEqual(len(merged.allocations), 2)
        # Equity: 1.0 * 1/4 + 0.5 * 3/4. Debt: 0.5 * 3/4.
        self.assertAlmostEqual(fractions["Equity A"], 0.625)
        self.assertAlmostEqual(fractions["Debt A"], 0.375)

    def test_different_settings_cannot_merge(self):
        changes = ({"horizon_years": 15}, {"target_goal": 999999},
                   {"step_up": 0.05}, {"inflation": 0.04})
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                make_portfolio() + make_portfolio(**change)


class TestAnalytics(unittest.TestCase):
    def test_yearly_table(self):
        result = make_portfolio().run_simulation()
        df = yearly_dataframe(result)
        self.assertEqual(len(df), 10)
        last = result["yearly"][-1]
        self.assertAlmostEqual(df["gain"].iloc[-1],
                               last["nominal_median"] - last["invested"])

    def test_stats_with_no_volatility(self):
        fund = EquityFund("Calm", 0.10, 0.14, 0.0, 0.01)
        portfolio = make_portfolio(allocations=[(fund, 1.0)])
        stats = summary_stats(portfolio.run_simulation())
        final = portfolio.fixed_projection()[-1]
        for name in ("mean", "worst", "best"):
            self.assertAlmostEqual(stats[name], final, places=2)
        self.assertAlmostEqual(stats["std_dev"], 0, places=2)

    def test_csv_text(self):
        df = yearly_dataframe(make_portfolio().run_simulation())
        lines = to_csv(df).splitlines()
        self.assertEqual(
            lines[0], "year,invested,nominal_median,real_median,p10,p90,gain")
        self.assertEqual(len(lines), 11)  # Header plus 10 years.


class TestCharts(unittest.TestCase):
    def test_output_is_a_png(self):
        portfolio = make_portfolio()
        text = render_dashboard(portfolio.run_simulation(), portfolio.allocations)
        self.assertIsInstance(text, str)
        # Every PNG file starts with these 8 bytes.
        self.assertTrue(base64.b64decode(text).startswith(b"\x89PNG\r\n\x1a\n"))

    def test_figure_is_closed(self):
        portfolio = make_portfolio()
        render_dashboard(portfolio.run_simulation(), portfolio.allocations)
        self.assertEqual(plt.get_fignums(), [])

    def test_figure_is_closed_after_an_error(self):
        with self.assertRaises(KeyError):
            render_dashboard({}, [])
        self.assertEqual(plt.get_fignums(), [])


if __name__ == "__main__":
    unittest.main()
