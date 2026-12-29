"""Tests for db/schema.sql, db/connection.py and db/repository.py.

Needs PostgreSQL (see tests/db_helpers.py). Skipped if it is not running.
Run: python -m unittest tests.test_db
"""

import unittest
from unittest import mock
from decimal import Decimal

import psycopg2

from tests import db_helpers as h  # must come before any db import

from db import connection
from db import repository as repo
from simulator.engine import EquityFund, Portfolio
from simulator.exceptions import InvalidInputError


def setUpModule():
    h.create_test_database()


def tearDownModule():
    h.drop_test_database()


class DbTestCase(unittest.TestCase):
    """Starts every test with clean tables and one user, plus small insert helpers."""

    def setUp(self):
        h.reset_tables()
        self.user_id = self.insert_user("alice", "alice@example.com")

    def insert_user(self, username, email):
        """Insert a user straight into the table and return the id."""
        return h.run_sql(
            "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s) RETURNING id",
            (username, email, "hash"),
        )[0][0]

    def insert_scheme(self, **changes):
        """Insert a scheme; changes replace the valid default values."""
        row = {"name": "Test Fund", "category": "Equity", "min_return": 10,
               "max_return": 14, "volatility": 16, "expense_ratio": 1}
        row.update(changes)
        return h.run_sql(
            "INSERT INTO schemes (name, category, min_return, max_return, volatility, expense_ratio) "
            "VALUES (%(name)s, %(category)s, %(min_return)s, %(max_return)s, "
            "%(volatility)s, %(expense_ratio)s) RETURNING id",
            row,
        )[0][0]

    def insert_portfolio(self, **changes):
        """Insert a portfolio for alice; changes replace the valid default values."""
        row = dict(h.sample_portfolio(), user_id=self.user_id)
        row.update(changes)
        return h.run_sql(
            "INSERT INTO portfolios (user_id, name, monthly_sip, step_up_pct, horizon_years, "
            "target_goal, inflation_pct) VALUES (%(user_id)s, %(name)s, %(monthly_sip)s, "
            "%(step_up_pct)s, %(horizon_years)s, %(target_goal)s, %(inflation_pct)s) RETURNING id",
            row,
        )[0][0]

    def insert_allocation(self, portfolio_id, scheme_id=1, percentage=100):
        """Insert one allocation row."""
        h.run_sql(
            "INSERT INTO portfolio_allocations (portfolio_id, scheme_id, percentage) VALUES (%s, %s, %s)",
            (portfolio_id, scheme_id, percentage),
        )

    def insert_run(self, portfolio_id, run_at=None, **changes):
        """Insert a run; changes replace the valid default values. Returns the run id."""
        row = dict(h.sample_result(), portfolio_id=portfolio_id, seed=42, num_paths=1000)
        row.update(changes)
        row["run_at"] = run_at
        return h.run_sql(
            "INSERT INTO simulation_runs (portfolio_id, seed, num_paths, total_invested, "
            "nominal_median, real_median, p10_corpus, p90_corpus, success_rate, goal_month, run_at) "
            "VALUES (%(portfolio_id)s, %(seed)s, %(num_paths)s, %(total_invested)s, "
            "%(nominal_median)s, %(real_median)s, %(p10_corpus)s, %(p90_corpus)s, "
            "%(success_rate)s, %(goal_month)s, COALESCE(%(run_at)s, CURRENT_TIMESTAMP)) RETURNING id",
            row,
        )[0][0]


# ---------- schema ----------

class TestSchemaShape(DbTestCase):
    def test_tables_and_view_exist(self):
        rows = h.run_sql(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
        names = {row[0] for row in rows}
        expected = {"users", "schemes", "portfolios", "portfolio_allocations",
                    "simulation_runs", "v_user_portfolio_summary"}
        self.assertEqual(names, expected)

    def test_money_and_percentages_are_numeric(self):
        columns = ["monthly_sip", "step_up_pct", "target_goal", "inflation_pct",
                   "percentage", "min_return", "expense_ratio", "success_rate", "nominal_median"]
        rows = h.run_sql(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name = ANY(%s)",
            (columns,),
        )
        for column, data_type in rows:
            with self.subTest(column=column):
                self.assertEqual(data_type, "numeric")


class TestCheckConstraints(DbTestCase):
    def test_values_outside_limits_are_rejected(self):
        portfolio_id = self.insert_portfolio()
        cases = [
            ("username with a space", lambda: self.insert_user("a b", "x1@example.com")),
            ("username too short", lambda: self.insert_user("ab", "x2@example.com")),
            ("category Gold", lambda: self.insert_scheme(category="Gold")),
            ("min above max", lambda: self.insert_scheme(min_return=15, max_return=10)),
            ("sip 499.99", lambda: self.insert_portfolio(name="a", monthly_sip=499.99)),
            ("sip 200001", lambda: self.insert_portfolio(name="b", monthly_sip=200001)),
            ("step-up -1", lambda: self.insert_portfolio(name="c", step_up_pct=-1)),
            ("step-up 26", lambda: self.insert_portfolio(name="d", step_up_pct=26)),
            ("horizon 4", lambda: self.insert_portfolio(name="e", horizon_years=4)),
            ("horizon 26", lambda: self.insert_portfolio(name="f", horizon_years=26)),
            ("goal 99999", lambda: self.insert_portfolio(name="g", target_goal=99999)),
            ("goal 50000001", lambda: self.insert_portfolio(name="h", target_goal=50000001)),
            ("inflation 2.99", lambda: self.insert_portfolio(name="i", inflation_pct=2.99)),
            ("inflation 12.01", lambda: self.insert_portfolio(name="j", inflation_pct=12.01)),
            ("allocation 0", lambda: self.insert_allocation(portfolio_id, percentage=0)),
            ("allocation 100.01", lambda: self.insert_allocation(portfolio_id, percentage=100.01)),
            ("success rate -0.01", lambda: self.insert_run(portfolio_id, success_rate=-0.01)),
            ("success rate 100.01", lambda: self.insert_run(portfolio_id, success_rate=100.01)),
            ("num_paths 0", lambda: self.insert_run(portfolio_id, num_paths=0)),
        ]
        for label, insert in cases:
            with self.subTest(label):
                with self.assertRaises(psycopg2.errors.CheckViolation):
                    insert()

    def test_values_on_limits_are_accepted(self):
        self.insert_user("abc", "x3@example.com")
        self.insert_user("u" * 30, "x4@example.com")
        low = self.insert_portfolio(name="low", monthly_sip=500, step_up_pct=0, horizon_years=5,
                                    target_goal=100000, inflation_pct=3)
        self.insert_portfolio(name="high", monthly_sip=200000, step_up_pct=25, horizon_years=25,
                              target_goal=50000000, inflation_pct=12)
        self.insert_allocation(low, percentage=100)
        self.insert_run(low, success_rate=0, num_paths=1)
        self.insert_run(low, success_rate=100)
        self.assertEqual(h.count_rows("portfolios"), 2)
        self.assertEqual(h.count_rows("simulation_runs"), 2)


class TestUniqueAndForeignKeys(DbTestCase):
    def test_duplicates_are_rejected(self):
        portfolio_id = self.insert_portfolio()
        self.insert_allocation(portfolio_id, scheme_id=1, percentage=50)
        cases = [
            ("same username", lambda: self.insert_user("alice", "new@example.com")),
            ("same email", lambda: self.insert_user("alice2", "alice@example.com")),
            ("same scheme name", lambda: self.insert_scheme(name="Large Cap Equity Fund")),
            ("same portfolio name for one user", lambda: self.insert_portfolio()),
            ("same fund twice in one portfolio",
             lambda: self.insert_allocation(portfolio_id, scheme_id=1, percentage=50)),
        ]
        for label, insert in cases:
            with self.subTest(label):
                with self.assertRaises(psycopg2.errors.UniqueViolation):
                    insert()

    def test_two_users_may_use_the_same_portfolio_name(self):
        bob = self.insert_user("bob", "bob@example.com")
        self.insert_portfolio()
        self.insert_portfolio(user_id=bob)
        self.assertEqual(h.count_rows("portfolios"), 2)

    def test_deleting_a_user_deletes_their_data(self):
        portfolio_id = self.insert_portfolio()
        self.insert_allocation(portfolio_id)
        self.insert_run(portfolio_id)
        h.run_sql("DELETE FROM users WHERE id = %s", (self.user_id,))
        for table in ["portfolios", "portfolio_allocations", "simulation_runs"]:
            with self.subTest(table=table):
                self.assertEqual(h.count_rows(table), 0)

    def test_a_scheme_in_use_cannot_be_deleted(self):
        self.insert_allocation(self.insert_portfolio(), scheme_id=1)
        with self.assertRaises(psycopg2.errors.RestrictViolation):
            h.run_sql("DELETE FROM schemes WHERE id = %s", (1,))
        # A scheme nobody uses can still be deleted.
        h.run_sql("DELETE FROM schemes WHERE id = %s", (2,))
        self.assertEqual(h.count_rows("schemes"), 5)


class TestSummaryView(DbTestCase):
    def test_shows_the_newest_run(self):
        portfolio_id = self.insert_portfolio()
        self.insert_run(portfolio_id, run_at="2026-06-01", seed=2)
        self.insert_run(portfolio_id, run_at="2026-01-01", seed=1)
        rows = repo.list_portfolios(self.user_id)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["run_at"].month, 6)

    def test_same_time_goes_to_the_later_run(self):
        portfolio_id = self.insert_portfolio()
        self.insert_run(portfolio_id, run_at="2026-01-01")
        later_id = self.insert_run(portfolio_id, run_at="2026-01-01")
        self.assertEqual(repo.list_portfolios(self.user_id)[0]["run_id"], later_id)

    def test_portfolio_without_a_run_is_still_listed(self):
        self.insert_portfolio()
        rows = repo.list_portfolios(self.user_id)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["run_id"])


class TestPercentConversion(DbTestCase):
    def test_12_50_is_stored_as_written_and_converts_to_0_125(self):
        plan = dict(h.sample_portfolio(), step_up_pct=12.50)
        portfolio_id = repo.save_portfolio_with_run(
            self.user_id, plan, [(1, 12.50), (5, 87.50)], 42, 1000, h.sample_result())
        saved = repo.get_portfolio(self.user_id, portfolio_id)
        self.assertEqual(saved["step_up_pct"], Decimal("12.50"))
        self.assertEqual(repo.to_fraction(saved["step_up_pct"]), 0.125)
        fractions = [repo.to_fraction(a["percentage"]) for a in saved["allocations"]]
        self.assertAlmostEqual(sum(fractions), 1.0)

    def test_engine_needs_converted_values(self):
        scheme = repo.list_schemes()[0]
        # Straight from the database (Decimal) the engine refuses it.
        with self.assertRaises(InvalidInputError):
            Portfolio(Decimal("10000.00"), 0.1, 10, 2500000, 0.06, [])
        fund = EquityFund(scheme["name"], repo.to_fraction(scheme["min_return"]),
                          repo.to_fraction(scheme["max_return"]),
                          repo.to_fraction(scheme["volatility"]),
                          repo.to_fraction(scheme["expense_ratio"]))
        portfolio = Portfolio(float(Decimal("10000.00")), repo.to_fraction(Decimal("10.00")), 10,
                              float(Decimal("2500000.00")), repo.to_fraction(Decimal("6.00")),
                              [(fund, 1.0)])
        result = portfolio.run_simulation(num_paths=50, seed=1)
        self.assertTrue(0 <= result["success_rate"] <= 100)


# ---------- repository and transactions ----------

class TestSavePortfolio(DbTestCase):
    def save(self, allocations, name="Plan A", result=None, **plan_changes):
        """Call save_portfolio_with_run for alice with valid defaults."""
        plan = dict(h.sample_portfolio(name), **plan_changes)
        return repo.save_portfolio_with_run(
            self.user_id, plan, allocations, 42, 1000, result or h.sample_result())

    def assert_nothing_saved(self):
        for table in ["portfolios", "portfolio_allocations", "simulation_runs"]:
            with self.subTest(table=table):
                self.assertEqual(h.count_rows(table), 0)

    def test_good_save_writes_all_three_tables(self):
        self.save([(1, 60), (5, 40)])
        self.assertEqual(h.count_rows("portfolios"), 1)
        self.assertEqual(h.count_rows("portfolio_allocations"), 2)
        self.assertEqual(h.count_rows("simulation_runs"), 1)

    def test_thirds_add_up_to_exactly_100(self):
        self.save([(1, 33.33), (3, 33.33), (5, 33.34)])
        self.assertEqual(h.count_rows("portfolio_allocations"), 3)

    def test_rule_breaks_save_nothing_and_give_value_error(self):
        cases = [
            ("total 90", lambda: self.save([(1, 50), (5, 40)])),
            ("total 110", lambda: self.save([(1, 55), (5, 55)])),
            ("no funds", lambda: self.save([])),
            ("same fund twice", lambda: self.save([(1, 50), (1, 50)])),
            ("unknown fund", lambda: self.save([(999, 100)])),
            ("sip out of range", lambda: self.save([(1, 100)], monthly_sip=100)),
            ("run fails after portfolio and allocations",
             lambda: self.save([(1, 100)], result=h.sample_result(success_rate=150))),
        ]
        for label, save in cases:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    save()
                self.assert_nothing_saved()

    def test_duplicate_name_has_its_own_message(self):
        self.save([(1, 100)])
        with self.assertRaisesRegex(ValueError, "already have a portfolio"):
            self.save([(1, 100)])


class TestOwnership(DbTestCase):
    def setUp(self):
        super().setUp()
        self.bob = self.insert_user("bob", "bob@example.com")
        self.portfolio_id = repo.save_portfolio_with_run(
            self.user_id, h.sample_portfolio(), [(1, 100)], 42, 1000, h.sample_result())

    def test_other_users_cannot_see_the_portfolio(self):
        self.assertEqual(repo.list_portfolios(self.bob), [])
        self.assertIsNone(repo.get_portfolio(self.bob, self.portfolio_id))

    def test_other_users_cannot_add_runs(self):
        self.assertIsNone(repo.add_run(self.bob, self.portfolio_id, 7, 500, h.sample_result()))
        self.assertEqual(h.count_rows("simulation_runs"), 1)

    def test_owner_can_read_and_add_runs(self):
        self.assertIsNotNone(repo.add_run(self.user_id, self.portfolio_id, 7, 500, h.sample_result()))
        saved = repo.get_portfolio(self.user_id, self.portfolio_id)
        self.assertEqual(saved["allocations"][0]["name"], "Large Cap Equity Fund")
        self.assertEqual(h.count_rows("simulation_runs"), 2)


class TestUsersAndSchemes(DbTestCase):
    def test_create_user_rejects_taken_name(self):
        self.assertIsInstance(repo.create_user("bob", "bob@example.com", "h"), int)
        with self.assertRaises(ValueError):
            repo.create_user("bob", "other@example.com", "h")

    def test_password_hash_only_comes_back_for_login(self):
        self.assertEqual(repo.get_user_by_username("alice")["password_hash"], "hash")
        self.assertNotIn("password_hash", repo.get_user_by_id(self.user_id))
        self.assertIsNone(repo.get_user_by_username("nobody"))

    def test_update_scheme_nav(self):
        repo.update_scheme_nav(1, 123.4567, "2026-12-29")
        scheme = {s["id"]: s for s in repo.list_schemes()}[1]
        self.assertEqual(scheme["last_nav"], Decimal("123.4567"))
        self.assertEqual(str(scheme["last_nav_date"]), "2026-12-29")


class TestConnections(DbTestCase):
    def test_every_call_closes_its_connection(self):
        opened = []
        real_connect = psycopg2.connect

        def recording_connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs)
            opened.append(conn)
            return conn

        with mock.patch.object(connection.psycopg2, "connect", recording_connect):
            repo.list_schemes()
            repo.create_user("bob", "bob@example.com", "h")
            with self.assertRaises(ValueError):
                repo.create_user("bob", "bob@example.com", "h")
            with self.assertRaises(ValueError):
                repo.save_portfolio_with_run(self.user_id, h.sample_portfolio(),
                                             [(1, 50)], 42, 1000, h.sample_result())
        self.assertEqual(len(opened), 4)
        for conn in opened:
            self.assertTrue(conn.closed)

    def test_python_error_rolls_back(self):
        with self.assertRaises(ZeroDivisionError):
            with connection.transaction() as cur:
                cur.execute("DELETE FROM users WHERE id = %s", (self.user_id,))
                1 / 0
        self.assertEqual(h.count_rows("users"), 1)


if __name__ == "__main__":
    unittest.main()
