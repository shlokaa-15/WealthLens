# WealthLens: A Monte Carlo-Based SIP, Inflation, and Risk Portfolio Simulator

Stack: Flask, Flask-Login, PostgreSQL (pure psycopg2), NumPy, Pandas, Matplotlib (Agg), Bootstrap 5, Vanilla JS.

## 1. System flow

```mermaid
flowchart LR
  B[Browser: Bootstrap + JS] -->|fetch JSON| R[Flask routes]
  R --> S[Core services: engine, ds, analytics, charts]
  R --> D[db/repository.py]
  D -->|psycopg2| P[(PostgreSQL: live data)]
  R --> F[core/storage.py]
  F --> T[reports/username/*.txt: exports and audit log]
  R -.optional, display only.-> N[core/nav_api.py: MFAPI.in]
  N -.cache last NAV.-> D
```

Rules: `simulator/` never imports Flask or psycopg2. Only `db/` contains SQL. `.txt` files are never read back to rebuild app state.

## 2. File tree

```
wealthlens/
  app.py                  # create_app(), login manager, entry point
  config.py               # reads .env: DATABASE_URL, SECRET_KEY, ENABLE_NAV
  requirements.txt        # dependencies
  .env.example            # sample settings (real .env is ignored)
  .gitignore              # .env, reports/, __pycache__/, venv/
  .gitattributes          # Reasons.txt merge=union
  ARCHITECTURE.md  CLAUDE.md  README.md  Reasons.txt
  simulator/
    __init__.py
    exceptions.py         # NegativeInvestmentError, InvalidHorizonError, AllocationMismatchError, InvalidInputError
    engine.py             # InvestmentScheme (ABC), EquityFund, HybridFund, DebtFund, Portfolio
    ds.py                 # UndoStack, merge_sort, binary_search
    analytics.py          # Pandas yearly DataFrame, summary stats, CSV
    charts.py             # 2x2 Matplotlib figure -> Base64 PNG
  db/
    schema.sql            # single source of truth: tables, constraints, view
    seed.sql              # preset schemes
    connection.py         # psycopg2 connection and transaction helper
    repository.py         # all parameterized queries
  core/
    storage.py            # .txt reports and audit log (w, a, r, seek, tell, os)
    nav_api.py            # optional NAV lookup with fallback
  routes/
    auth.py               # register, login, logout
    api.py                # simulate, save, list, compare, merge, undo, export
  templates/  base.html, auth.html, dashboard.html
  static/     style.css, app.js
  tests/      test_engine.py, test_ds.py, test_storage.py, test_db.py, test_rules.py, db_helpers.py
```

## 3. Database (3NF)

| Table | Columns | Keys and constraints |
|---|---|---|
| users | id, username, email, password_hash, created_at | PK id; UNIQUE username, email; username CHECK `^[A-Za-z0-9_]{3,30}$` |
| schemes | id, name, category, min_return, max_return, volatility, expense_ratio, amfi_code, last_nav, last_nav_date | UNIQUE name; CHECK category IN (Equity, Hybrid, Debt); CHECK min_return <= max_return; amfi/nav columns nullable |
| portfolios | id, user_id, name, monthly_sip, step_up_pct, horizon_years, target_goal, inflation_pct, created_at | FK users CASCADE; UNIQUE(user_id, name); CHECK sip 500-200000, step_up 0-25, horizon 5-25, goal 100000-50000000, inflation 3-12 |
| portfolio_allocations | portfolio_id, scheme_id, percentage | PK (portfolio_id, scheme_id); FK portfolios CASCADE, schemes RESTRICT; CHECK > 0 and <= 100 |
| simulation_runs | id, portfolio_id, seed, num_paths, total_invested, nominal_median, real_median, p10_corpus, p90_corpus, success_rate, goal_month, run_at | FK portfolios CASCADE; num_paths >= 1; success_rate 0-100; goal_month nullable |

- Money and percentages use NUMERIC. Percentages are stored as 12.50, the engine uses 0.125. The Flask/database layer must convert with `to_fraction(value)` (`float(value) / 100`, in `db/repository.py`) before calling the engine. Money values come back as Decimal too and need `float(value)`.
- "Allocations total 100" spans rows, so the app checks it inside the save transaction, not a CHECK.
- Saved portfolios are not edited; a change saves a new one, so old runs stay valid.
- Run results are a historical snapshot (with seed and path count), not a cached column that must stay in sync.
- One transaction: portfolio + allocations + first run. COMMIT or ROLLBACK.
- View `v_user_portfolio_summary`: each portfolio joined to its latest run (`DISTINCT ON (p.id) ... ORDER BY p.id, r.run_at DESC`).

## 4. Simulation rules

- Net annual return per scheme = `expected_return() - expense_ratio`.
- `expected_return()` is overridden: Equity = middle of band, Hybrid = 40% up the band, Debt = 25% up the band. These are our own illustrative assumptions.
- Portfolio return and volatility = allocation-weighted averages (assumes funds move together, a cautious simplification).
- Monthly: `mu = annual/12`, `sigma = annual_vol/sqrt(12)`; `balance = (balance + sip) * (1 + r)`; SIP steps up every 12 months.
- Monte Carlo: NumPy array `(1000, months)` using `np.random.normal`, seeded so a run can be repeated.
- Real value = `nominal / (1 + inflation) ** years`.
- Goal compares with nominal corpus. `success_rate` = % of paths ending >= goal.
- `goal_month` and binary search use the **fixed-return projection**, which only rises. Random paths can fall, so binary search is wrong on them.
- `Portfolio.__add__`: same horizon, goal, step-up and inflation required; SIPs add; allocations are weighted by SIP.

## 5. Interfaces (agree on these before parallel work)

```python
EquityFund(name, min_return, max_return, volatility, expense_ratio)  # same for Hybrid, Debt
Portfolio(monthly_sip, step_up, horizon_years, target_goal, inflation, allocations)
    # allocations: list of (scheme, fraction)
Portfolio.run_simulation(num_paths=1000, seed=42) -> dict
    # total_invested, nominal_median, real_median, p10_corpus, p90_corpus,
    # success_rate, goal_month, yearly (list of dicts), paths (ndarray)
merge_sort(items, key, reverse=False) -> list
binary_search(sorted_values, target) -> index of first value >= target, or -1
UndoStack.push(state); UndoStack.pop() -> state or None
yearly_dataframe(result) -> DataFrame
summary_stats(result) -> dict   # mean, std_dev, worst, best
to_csv(df) -> str
render_dashboard(result, allocations) -> base64 str
to_fraction(percentage) -> float   # Decimal("12.50") -> 0.125
save_report(username, title, text) -> filename
append_log(username, message); read_log(username) -> list of str
```

UndoStack is kept in server memory, one per logged-in user. It resets on restart.

## 6. Optional NAV add-on (build last)

- `GET https://api.mfapi.in/mf/{amfi_code}/latest` (free, no key, community-run). Find codes with `https://api.mfapi.in/mf/search?q=name`.
- Display only. It never changes simulation results.
- Standard-library `urllib`, 3 s timeout. Success: save `last_nav`, `last_nav_date`. Failure: show cached value labelled with its date, else "NAV unavailable".
- `ENABLE_NAV=false` by default. Enable only if faculty allow external APIs.

## 7. Git split

| Branch | Owns | Merge order |
|---|---|---|
| feat/oop-sim-engine | simulator/, tests/test_engine.py, tests/test_ds.py | 1 |
| feat/db-and-files | db/, core/storage.py, config.py, .env.example, tests/test_storage.py, tests/test_db.py, tests/test_rules.py, tests/db_helpers.py | 2 |
| feat/flask-ui | app.py, routes/, templates/, static/, core/nav_api.py, README.md | 3 |

`requirements.txt`: each branch adds only its own lines. The UI branch starts after 1 and 2 are merged.

## 8. Security basics

Werkzeug password hashing; `%s` query parameters only; every query filtered by the logged-in user_id; SameSite=Lax cookie and JSON-only POST; report filenames generated by the server.

## 9. Deliberately left out

SQLAlchemy, Queue, Linked List, Heap, DB log table, comparison table (comparisons are computed live and exported to .txt).
