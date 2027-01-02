"""The JSON API behind the dashboard: simulate, save, list, compare, merge, undo, export.

Every route needs a logged-in user, and every database call is given
current_user.id, so a user can only ever reach their own portfolios.
Percentages arrive as 12.5 (like the database) and become 0.125 for the engine.
"""

import math
from datetime import date, datetime
from decimal import Decimal

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from core import storage
from db import repository
from routes.auth import _json_body
from simulator import analytics, charts
from simulator.ds import UndoStack, merge_sort
from simulator.engine import DebtFund, EquityFund, HybridFund, Portfolio

api_bp = Blueprint("api", __name__, url_prefix="/api")

# Fixed seed and path count, so the same plan always gives the same answer.
SEED = 42
NUM_PATHS = 1000

FUND_CLASSES = {"Equity": EquityFund, "Hybrid": HybridFund, "Debt": DebtFund}

# Fields the portfolio list may be sorted by (from v_user_portfolio_summary).
SORT_FIELDS = ["created_at", "name", "monthly_sip", "nominal_median", "success_rate"]

# Kept in server memory, one per user id. Both reset when the server restarts.
_undo_stacks = {}    # user id -> UndoStack of earlier plans
_current_plans = {}  # user id -> the plan shown on screen now


# Cap fund rows per plan to prevent oversized requests.
MAX_ALLOCATIONS = 20

# ---------- reading input ----------

def _number(data, key, label):
    """Return data[key] if it is a finite number, else raise ValueError with a clear message."""
    value = data.get(key)
    # True is an int in Python, and inf/nan break JSON & math, so reject them.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number.")
    return value


def _read_plan(data, need_name=False):
    """Check the plan sent by the browser and return it as a dict, or raise ValueError."""
    name = data.get("name")
    name = name.strip() if isinstance(name, str) else ""
    if need_name and not 1 <= len(name) <= 100:
        raise ValueError("Name must be 1 to 100 characters.")

    rows = data.get("allocations")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Pick at least one fund.")
    if len(rows) > MAX_ALLOCATIONS:
        raise ValueError(f"You can pick at most {MAX_ALLOCATIONS} funds.")
    allocations = []
    picked = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each allocation needs a scheme_id and a percentage.")
        scheme_id = row.get("scheme_id")
        if isinstance(scheme_id, bool) or not isinstance(scheme_id, int):
            raise ValueError("Each allocation needs a scheme_id and a percentage.")
        if scheme_id in picked:
            raise ValueError("Each fund can be picked only once.")
        picked.append(scheme_id)
        allocations.append({
            "scheme_id": scheme_id,
            "percentage": _number(row, "percentage", "Allocation"),
        })

    # Range checks are left to the engine, which has one rule for each field.
    return {
        "name": name,
        "monthly_sip": _number(data, "monthly_sip", "Monthly SIP"),
        "step_up_pct": _number(data, "step_up_pct", "Step-up"),
        "horizon_years": _number(data, "horizon_years", "Horizon"),
        "target_goal": _number(data, "target_goal", "Target goal"),
        "inflation_pct": _number(data, "inflation_pct", "Inflation"),
        "allocations": allocations,
    }


def _read_two_ids(data):
    """Return the two portfolio ids in data["ids"], or raise ValueError."""
    ids = data.get("ids")
    if not isinstance(ids, list) or len(ids) != 2:
        raise ValueError("Send exactly two portfolio ids.")
    for portfolio_id in ids:
        if isinstance(portfolio_id, bool) or not isinstance(portfolio_id, int):
            raise ValueError("Portfolio ids must be whole numbers.")
    return ids


# ---------- building engine objects ----------

def _make_fund(scheme):
    """Turn a scheme row into the right fund object (Equity, Hybrid or Debt)."""
    fund_class = FUND_CLASSES[scheme["category"]]
    return fund_class(
        scheme["name"],
        repository.to_fraction(scheme["min_return"]),
        repository.to_fraction(scheme["max_return"]),
        repository.to_fraction(scheme["volatility"]),
        repository.to_fraction(scheme["expense_ratio"]),
    )


def _all_schemes():
    """Return every scheme in a dict keyed by its id."""
    return {scheme["id"]: scheme for scheme in repository.list_schemes()}


def _build_portfolio(plan, schemes_by_id):
    """Turn a plan into an engine Portfolio. Raises ValueError for bad values."""
    funds = []
    for item in plan["allocations"]:
        scheme = schemes_by_id.get(item["scheme_id"])
        if scheme is None:
            raise ValueError("A chosen fund does not exist.")
        funds.append((_make_fund(scheme), repository.to_fraction(item["percentage"])))

    return Portfolio(
        plan["monthly_sip"],
        repository.to_fraction(plan["step_up_pct"]),
        plan["horizon_years"],
        plan["target_goal"],
        repository.to_fraction(plan["inflation_pct"]),
        funds,
    )


def _plan_from_saved(saved):
    """Turn a saved portfolio from the database into a plan and its schemes by id."""
    # Money comes back as Decimal, which the engine refuses, so float() it.
    plan = {
        "name": saved["name"],
        "monthly_sip": float(saved["monthly_sip"]),
        "step_up_pct": float(saved["step_up_pct"]),
        "horizon_years": saved["horizon_years"],
        "target_goal": float(saved["target_goal"]),
        "inflation_pct": float(saved["inflation_pct"]),
        "allocations": [
            {"scheme_id": row["scheme_id"], "percentage": float(row["percentage"])}
            for row in saved["allocations"]
        ],
    }
    # Each allocation row already carries its scheme's details.
    schemes_by_id = {row["scheme_id"]: row for row in saved["allocations"]}
    return plan, schemes_by_id


def _load_saved(portfolio_id):
    """Return (saved row, Portfolio) for one of the user's portfolios, or None if not theirs."""
    saved = repository.get_portfolio(current_user.id, portfolio_id)
    if saved is None:
        return None
    plan, schemes_by_id = _plan_from_saved(saved)
    return saved, _build_portfolio(plan, schemes_by_id)


# ---------- building replies ----------

def _for_json(row):
    """Copy a database row, turning Decimal into float and dates into text, for JSON."""
    clean = {}
    for key, value in row.items():
        if isinstance(value, Decimal):
            value = float(value)
        elif isinstance(value, date):  # a datetime is also a date
            value = value.isoformat()
        clean[key] = value
    return clean


def _result_for_json(result):
    """Return the simulation result without "paths", a big NumPy array JSON cannot hold."""
    return {key: value for key, value in result.items() if key != "paths"}


def _dashboard(portfolio):
    """Run the simulation and return the result, extra stats and the chart picture/data."""
    result = portfolio.run_simulation(num_paths=NUM_PATHS, seed=SEED)
    final_corpus = [round(float(value), 2) for value in result["paths"][:, -1]]
    allocations = [
        {"name": scheme.name, "percentage": round(float(fraction * 100), 2)}
        for scheme, fraction in portfolio.allocations
    ]
    return {
        "result": _result_for_json(result),
        "summary": analytics.summary_stats(result),
        "chart": charts.render_dashboard(result, portfolio.allocations),
        "chart_data": {
            "final_corpus": final_corpus,
            "allocations": allocations,
        },
    }


def _remember(plan):
    """Make plan the one on screen, and put the one before it on the user's undo stack."""
    user_id = current_user.id
    if user_id not in _undo_stacks:
        _undo_stacks[user_id] = UndoStack()
    if user_id in _current_plans:
        _undo_stacks[user_id].push(_current_plans[user_id])
    _current_plans[user_id] = plan


def _report_text(title, portfolio, result):
    """Write the plain-text report: plan, results, extra stats and the yearly CSV table."""
    summary = analytics.summary_stats(result)
    funds = ", ".join(f"{scheme.name} {fraction * 100:.2f}%"
                      for scheme, fraction in portfolio.allocations)
    if result["goal_month"] is None:
        goal_text = "not reached at the expected return"
    else:
        goal_text = f"month {result['goal_month']} at the expected return"

    safe_title = str(title).replace("\r", " ").replace("\n", " ")[:100]
    lines = [
        f"WealthLens report: {safe_title}",
        f"Seed {SEED}, {NUM_PATHS} paths. Illustrative only, not financial advice.",
        "",
        f"Monthly SIP: Rs {portfolio.monthly_sip:,.2f}, step-up {portfolio.step_up * 100:.2f}% a year",
        f"Horizon: {portfolio.horizon_years} years, goal Rs {portfolio.target_goal:,.2f}, "
        f"inflation {portfolio.inflation * 100:.2f}%",
        f"Funds: {funds}",
        "",
        f"Total invested: Rs {result['total_invested']:,.2f}",
        f"Median corpus: Rs {result['nominal_median']:,.2f} "
        f"(Rs {result['real_median']:,.2f} in today's money)",
        f"10th to 90th percentile: Rs {result['p10_corpus']:,.2f} to Rs {result['p90_corpus']:,.2f}",
        f"Chance of reaching the goal: {result['success_rate']:.1f}%",
        f"Goal reached: {goal_text}",
        f"Mean Rs {summary['mean']:,.2f}, std dev Rs {summary['std_dev']:,.2f}, "
        f"worst Rs {summary['worst']:,.2f}, best Rs {summary['best']:,.2f}",
        "",
        "Year by year (CSV):",
        analytics.to_csv(analytics.yearly_dataframe(result)),
    ]
    return "\n".join(lines)


# ---------- routes ----------

@api_bp.route("/schemes")
@login_required
def schemes():
    """List every fund the user can pick."""
    return jsonify(schemes=[_for_json(row) for row in repository.list_schemes()])


@api_bp.route("/simulate", methods=["POST"])
@login_required
def simulate():
    """Simulate the plan on screen without saving it. The old plan goes on the undo stack."""
    data = _json_body()
    if data is None:
        return jsonify(error="Please send the plan as JSON."), 415
    try:
        plan = _read_plan(data)
        reply = _dashboard(_build_portfolio(plan, _all_schemes()))
    except ValueError as error:
        return jsonify(error=str(error)), 400

    _remember(plan)  # Only after it worked, so undo never brings back a broken plan.
    return jsonify(reply)


@api_bp.route("/save", methods=["POST"])
@login_required
def save():
    """Simulate the plan and save portfolio, funds and first run in one transaction."""
    data = _json_body()
    if data is None:
        return jsonify(error="Please send the plan as JSON."), 415
    try:
        plan = _read_plan(data, need_name=True)
        result = _build_portfolio(plan, _all_schemes()).run_simulation(
            num_paths=NUM_PATHS, seed=SEED)
        pairs = [(item["scheme_id"], item["percentage"]) for item in plan["allocations"]]
        portfolio_id = repository.save_portfolio_with_run(
            current_user.id, plan, pairs, SEED, NUM_PATHS, result)
    except ValueError as error:
        return jsonify(error=str(error)), 400

    storage.append_log(current_user.username, f"Saved portfolio {plan['name']}")
    return jsonify(id=portfolio_id), 201


@api_bp.route("/portfolios")
@login_required
def portfolios():
    """List the user's saved portfolios with their latest run, sorted with merge sort."""
    field = request.args.get("sort", "created_at")
    if field not in SORT_FIELDS:
        return jsonify(error="Unknown sort field."), 400
    descending = request.args.get("order", "desc") == "desc"

    def sort_key(row):
        """Return the value to sort by, using a matching empty fallback for None."""
        value = row[field]
        if value is None:
            if field == "name":
                return ""
            if field == "created_at":
                return datetime.min
            return 0
        return value

    rows = merge_sort(repository.list_portfolios(current_user.id), sort_key, reverse=descending)
    return jsonify(portfolios=[_for_json(row) for row in rows])


@api_bp.route("/compare", methods=["POST"])
@login_required
def compare():
    """Simulate two saved portfolios again and return both results side by side."""
    data = _json_body()
    if data is None:
        return jsonify(error="Please send the ids as JSON."), 415
    try:
        compared = []
        for portfolio_id in _read_two_ids(data):
            loaded = _load_saved(portfolio_id)
            if loaded is None:
                return jsonify(error="Portfolio not found."), 404
            saved, portfolio = loaded
            result = portfolio.run_simulation(num_paths=NUM_PATHS, seed=SEED)
            details = _for_json(saved)
            details["allocations"] = [_for_json(row) for row in saved["allocations"]]
            compared.append({
                "portfolio": details,
                "result": _result_for_json(result),
                "summary": analytics.summary_stats(result),
            })
    except ValueError as error:
        return jsonify(error=str(error)), 400
    return jsonify(portfolios=compared)


@api_bp.route("/merge", methods=["POST"])
@login_required
def merge():
    """Add two saved portfolios together (Portfolio + Portfolio) and simulate the result."""
    data = _json_body()
    if data is None:
        return jsonify(error="Please send the ids as JSON."), 415
    try:
        portfolios_found = []
        for portfolio_id in _read_two_ids(data):
            loaded = _load_saved(portfolio_id)
            if loaded is None:
                return jsonify(error="Portfolio not found."), 404
            portfolios_found.append(loaded[1])
        merged = portfolios_found[0] + portfolios_found[1]
        reply = _dashboard(merged)
    except ValueError as error:
        return jsonify(error=str(error)), 400

    reply["monthly_sip"] = merged.monthly_sip
    reply["allocations"] = [{"name": scheme.name, "percentage": round(fraction * 100, 2)}
                            for scheme, fraction in merged.allocations]
    return jsonify(reply)


@api_bp.route("/undo", methods=["POST"])
@login_required
def undo():
    """Go back to the plan simulated before the current one, and simulate it again."""
    if _json_body() is None:
        return jsonify(error="Please send the request as JSON."), 415
    stack = _undo_stacks.get(current_user.id)
    previous = None if stack is None else stack.pop()
    if previous is None:
        return jsonify(error="Nothing to undo."), 404

    try:
        reply = _dashboard(_build_portfolio(previous, _all_schemes()))
    except ValueError as error:
        return jsonify(error=str(error)), 400
    _current_plans[current_user.id] = previous
    reply["plan"] = previous  # So the page can fill the form back in.
    return jsonify(reply)


@api_bp.route("/export", methods=["POST"])
@login_required
def export():
    """Simulate the plan and save a .txt report. Only the server picks the filename."""
    data = _json_body()
    if data is None:
        return jsonify(error="Please send the plan as JSON."), 415
    try:
        plan = _read_plan(data)
        portfolio = _build_portfolio(plan, _all_schemes())
        result = portfolio.run_simulation(num_paths=NUM_PATHS, seed=SEED)
    except ValueError as error:
        return jsonify(error=str(error)), 400

    title = plan["name"] or "report"
    filename = storage.save_report(current_user.username, title,
                                   _report_text(title, portfolio, result))
    storage.append_log(current_user.username, f"Exported report {filename}")
    return jsonify(filename=filename), 201
