"""Shared setup for database tests: a throwaway wealthlens_test database.

Import this BEFORE anything from db/, because config.py reads DATABASE_URL
when it is first imported. The real wealthlens database is never touched.

Connecting uses TEST_ADMIN_URL (default: postgres user on localhost, with the
password taken from pgpass.conf). If Postgres cannot be reached, the
database tests are skipped instead of failing.
"""

import os
import unittest

import psycopg2
from psycopg2 import sql

TEST_DB_NAME = "wealthlens_test"
ADMIN_URL = os.environ.get("TEST_ADMIN_URL", "postgresql://postgres@localhost:5432/postgres")
TEST_URL = ADMIN_URL.rsplit("/", 1)[0] + "/" + TEST_DB_NAME

# Point the app at the test database. A real .env never overrides this,
# because load_dotenv does not replace settings that are already set.
os.environ["DATABASE_URL"] = TEST_URL
os.environ.setdefault("SECRET_KEY", "test-only-secret")

import config  # noqa: E402  (must come after the settings above)

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_FILE = os.path.join(PROJECT_DIR, "db", "schema.sql")
SEED_FILE = os.path.join(PROJECT_DIR, "db", "seed.sql")


def _read(path):
    """Return the text of a .sql file."""
    with open(path, "r", encoding="utf-8") as file:
        return file.read()


def _admin_execute(statement):
    """Run one CREATE/DROP DATABASE statement (these cannot run inside a transaction)."""
    conn = psycopg2.connect(ADMIN_URL)
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(statement)
    finally:
        conn.close()


def create_test_database():
    """Make a fresh wealthlens_test with the schema and seed loaded. Skip if Postgres is down."""
    # Safety: refuse to run unless the app is really pointed at the test database.
    if config.DATABASE_URL != TEST_URL or not TEST_URL.endswith("/" + TEST_DB_NAME):
        raise RuntimeError("Tests are not pointed at wealthlens_test; refusing to continue.")
    try:
        _admin_execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(TEST_DB_NAME)))
    except psycopg2.OperationalError as error:
        raise unittest.SkipTest(f"PostgreSQL not reachable: {error}")
    _admin_execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB_NAME)))
    run_sql(_read(SCHEMA_FILE))
    run_sql(_read(SEED_FILE))


def drop_test_database():
    """Delete wealthlens_test when the tests are finished."""
    _admin_execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(TEST_DB_NAME)))


def reset_tables():
    """Empty every table, restart the ids and reload the preset schemes, so each test starts clean."""
    run_sql(
        "TRUNCATE simulation_runs, portfolio_allocations, portfolios, schemes, users "
        "RESTART IDENTITY CASCADE"
    )
    run_sql(_read(SEED_FILE))


def run_sql(statement, params=None):
    """Run SQL on the test database and commit. Return the rows if it gives any, else None.

    Raises the psycopg2 error if the database refuses the statement.
    """
    conn = psycopg2.connect(TEST_URL)
    try:
        with conn.cursor() as cur:
            cur.execute(statement, params)
            rows = cur.fetchall() if cur.description else None
        conn.commit()
        return rows
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def count_rows(table):
    """Return how many rows a table has (table names here are fixed by the tests)."""
    return run_sql(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))[0][0]


def sample_result(success_rate=80.0):
    """Return a small made-up engine result, shaped like Portfolio.run_simulation()."""
    return {
        "total_invested": 600000.0,
        "nominal_median": 900000.0,
        "real_median": 700000.0,
        "p10_corpus": 750000.0,
        "p90_corpus": 1100000.0,
        "success_rate": success_rate,
        "goal_month": 48,
    }


def sample_portfolio(name="Plan A"):
    """Return valid portfolio settings, with percentages written as 12.50 style."""
    return {
        "name": name,
        "monthly_sip": 10000,
        "step_up_pct": 10,
        "horizon_years": 10,
        "target_goal": 2500000,
        "inflation_pct": 6,
    }
