"""Every SQL query in WealthLens. Values always go in as %s parameters.

Rows come back as dicts. Numbers come back as Decimal, which the engine
refuses: use to_fraction() for percentages and float() for money.
A ValueError means the user asked for something not allowed (for example
a taken username), so the route can show its message.
"""

import psycopg2

from db.connection import transaction


# ---------- conversion ----------

def to_fraction(percentage):
    """Turn a stored percentage such as Decimal("12.50") into the engine's 0.125."""
    return float(percentage) / 100


# ---------- users ----------

def create_user(username, email, password_hash):
    """Add a new user and return their id. Raise ValueError if the name or email is taken."""
    try:
        with transaction() as cur:
            cur.execute(
                "INSERT INTO users (username, email, password_hash) "
                "VALUES (%s, %s, %s) RETURNING id",
                (username, email, password_hash),
            )
            return cur.fetchone()["id"]
    except psycopg2.errors.UniqueViolation:
        raise ValueError("That username or email is already taken.")


def get_user_by_username(username):
    """Return the user with this username (including password_hash), or None."""
    with transaction() as cur:
        cur.execute(
            "SELECT id, username, email, password_hash FROM users WHERE username = %s",
            (username,),
        )
        return cur.fetchone()


def get_user_by_id(user_id):
    """Return the user with this id (no password_hash), or None."""
    with transaction() as cur:
        cur.execute(
            "SELECT id, username, email FROM users WHERE id = %s",
            (user_id,),
        )
        return cur.fetchone()


# ---------- schemes ----------

def list_schemes():
    """Return every scheme, grouped by category and then by name."""
    with transaction() as cur:
        cur.execute(
            "SELECT id, name, category, min_return, max_return, volatility, "
            "expense_ratio, amfi_code, last_nav, last_nav_date "
            "FROM schemes ORDER BY category, name"
        )
        return cur.fetchall()


def update_scheme_nav(scheme_id, last_nav, last_nav_date):
    """Save the latest NAV and its date for one scheme."""
    with transaction() as cur:
        cur.execute(
            "UPDATE schemes SET last_nav = %s, last_nav_date = %s WHERE id = %s",
            (last_nav, last_nav_date, scheme_id),
        )


# ---------- portfolios and runs ----------

def _insert_run(cur, portfolio_id, seed, num_paths, result):
    """Insert one simulation run using an open cursor, and return its id."""
    cur.execute(
        "INSERT INTO simulation_runs (portfolio_id, seed, num_paths, total_invested, "
        "nominal_median, real_median, p10_corpus, p90_corpus, success_rate, goal_month) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (
            portfolio_id, seed, num_paths,
            result["total_invested"], result["nominal_median"], result["real_median"],
            result["p10_corpus"], result["p90_corpus"],
            result["success_rate"], result["goal_month"],
        ),
    )
    return cur.fetchone()["id"]


def save_portfolio_with_run(user_id, portfolio, allocations, seed, num_paths, result):
    """Save a portfolio, its allocations and its first run as one transaction.

    portfolio:   dict with name, monthly_sip, step_up_pct, horizon_years,
                 target_goal, inflation_pct (percentages as 12.50).
    allocations: list of (scheme_id, percentage) pairs that must total 100.
    result:      the dict from Portfolio.run_simulation().
    Returns the new portfolio id. If anything fails, nothing is saved.
    """
    try:
        with transaction() as cur:
            cur.execute(
                "INSERT INTO portfolios (user_id, name, monthly_sip, step_up_pct, "
                "horizon_years, target_goal, inflation_pct) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    user_id, portfolio["name"], portfolio["monthly_sip"],
                    portfolio["step_up_pct"], portfolio["horizon_years"],
                    portfolio["target_goal"], portfolio["inflation_pct"],
                ),
            )
            portfolio_id = cur.fetchone()["id"]

            for scheme_id, percentage in allocations:
                cur.execute(
                    "INSERT INTO portfolio_allocations (portfolio_id, scheme_id, percentage) "
                    "VALUES (%s, %s, %s)",
                    (portfolio_id, scheme_id, percentage),
                )

            # The total spans rows, so a CHECK cannot do it. The database adds
            # the stored NUMERIC values, so 33.33 + 33.33 + 33.34 is exactly 100.
            cur.execute(
                "SELECT SUM(percentage) AS total FROM portfolio_allocations "
                "WHERE portfolio_id = %s",
                (portfolio_id,),
            )
            if cur.fetchone()["total"] != 100:
                raise ValueError("Allocations must add up to 100%.")

            _insert_run(cur, portfolio_id, seed, num_paths, result)
            return portfolio_id
    except psycopg2.errors.UniqueViolation as error:
        # Two rules can be broken here; the constraint name says which one.
        if error.diag.constraint_name == "portfolios_user_id_name_key":
            raise ValueError("You already have a portfolio with that name.")
        raise ValueError("Each fund can be picked only once.")
    except psycopg2.IntegrityError:
        # Any other broken rule: a value out of range (CHECK) or an unknown fund (foreign key).
        raise ValueError("A value is out of range or a fund does not exist.")


def add_run(user_id, portfolio_id, seed, num_paths, result):
    """Save a new run for a portfolio the user owns. Return the run id, or None if not theirs."""
    with transaction() as cur:
        cur.execute(
            "SELECT id FROM portfolios WHERE id = %s AND user_id = %s",
            (portfolio_id, user_id),
        )
        if cur.fetchone() is None:
            return None
        return _insert_run(cur, portfolio_id, seed, num_paths, result)


def list_portfolios(user_id):
    """Return the user's portfolios, newest first, each with its latest run."""
    with transaction() as cur:
        cur.execute(
            "SELECT * FROM v_user_portfolio_summary WHERE user_id = %s "
            "ORDER BY created_at DESC, portfolio_id DESC",
            (user_id,),
        )
        return cur.fetchall()


def get_portfolio(user_id, portfolio_id):
    """Return one of the user's portfolios with an "allocations" list, or None if not theirs.

    Each allocation has the scheme's details, so the caller can build fund objects.
    """
    with transaction() as cur:
        cur.execute(
            "SELECT id, user_id, name, monthly_sip, step_up_pct, horizon_years, "
            "target_goal, inflation_pct, created_at "
            "FROM portfolios WHERE id = %s AND user_id = %s",
            (portfolio_id, user_id),
        )
        portfolio = cur.fetchone()
        if portfolio is None:
            return None

        cur.execute(
            "SELECT a.scheme_id, a.percentage, s.name, s.category, s.min_return, "
            "s.max_return, s.volatility, s.expense_ratio "
            "FROM portfolio_allocations a JOIN schemes s ON s.id = a.scheme_id "
            "WHERE a.portfolio_id = %s ORDER BY s.name",
            (portfolio_id,),
        )
        portfolio["allocations"] = cur.fetchall()
        return portfolio
