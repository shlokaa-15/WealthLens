# WealthLens

A Monte Carlo SIP, inflation and risk portfolio simulator.
You plan a monthly SIP across mutual fund types, and WealthLens runs 1000 random
market paths to show how your money may grow, what inflation takes away, and your chance of reaching a goal.

## Features

- Register, log in and log out (passwords are hashed).
- Pick from six preset fund types (Equity, Hybrid, Debt) and split your SIP between them.
- Set monthly SIP, yearly step-up, horizon (5 to 25 years), target goal and inflation.
- Simulate: 1000 paths with a fixed seed (42), so the same plan always gives the same answer.
- Results: total invested, median corpus, corpus in today's money, 10th to 90th percentile,
  chance of reaching the goal, and the month the goal is reached at the expected return.
- Four charts in one picture: growth, inflation effect, final corpus spread, fund split.
- Save a plan (plan, funds and first run are saved in one database transaction).
- List saved plans and sort them by date, name, SIP, median corpus or success rate (merge sort).
- Compare two saved plans side by side.
- Merge two saved plans into one (they must share horizon, goal, step-up and inflation).
- Undo back to the plan you simulated before.
- Export a plan as a `.txt` report, and keep a per-user audit log, both in `reports/<username>/`.

## Tech stack

- Python 3, Flask, Flask-Login
- PostgreSQL with plain psycopg2 (no ORM)
- NumPy (simulation), Pandas (yearly table and stats), Matplotlib with the Agg backend (charts)
- Bootstrap 5 and plain JavaScript in the browser

## Folder structure

```
app.py, config.py   start the app; read settings from .env
simulator/          funds, portfolio, Monte Carlo engine, stack, merge sort, binary search, charts
db/                 schema.sql, seed.sql, connection and all SQL queries
core/storage.py     .txt reports and audit log
routes/             auth (register, login, logout) and the JSON API
templates/, static/ HTML pages, CSS and JavaScript
tests/              unit tests
```

## Setup

You need Python 3 and PostgreSQL installed. Commands are for Windows; on Mac or Linux use
`source venv/bin/activate` and `cp` instead of `copy`.

1. Create and turn on a virtual environment:
   ```
   python -m venv venv
   venv\Scripts\activate
   ```
2. Install the packages:
   ```
   pip install -r requirements.txt
   ```
3. Make your settings file and fill in your own values:
   ```
   copy .env.example .env
   ```
   - `DATABASE_URL`: your PostgreSQL user, password and database name.
   - `SECRET_KEY`: a long random value, e.g. from `python -c "import secrets; print(secrets.token_hex(32))"`.
   - `ENABLE_NAV`: leave it `false`.
   Never commit `.env`.
4. Create the database, then load the tables and the preset funds (in this order):
   ```
   createdb -U postgres wealthlens
   psql -U postgres -d wealthlens -f db/schema.sql
   psql -U postgres -d wealthlens -f db/seed.sql
   ```
5. Start the app and open http://127.0.0.1:5000 in your browser:
   ```
   python app.py
   ```

## Running tests

Tests that do not need a database:
```
python -m unittest tests.test_engine tests.test_ds tests.test_storage tests.test_rules
```

Database tests:
```
python -m unittest tests.test_db
```
- These make their own throwaway database, `wealthlens_test`, load `schema.sql` and `seed.sql`,
  and drop it at the end. Your real `wealthlens` database is never touched.
- They connect as the `postgres` user on localhost. To use another login, set `TEST_ADMIN_URL`
  (e.g. `postgresql://USER:PASSWORD@localhost:5432/postgres`); this user must be allowed to create databases.
- If PostgreSQL is not running, these tests are skipped, not failed.

`python -m unittest discover` does not work yet, because `tests/` has no `__init__.py`.
Name the test modules as shown above.

## Simulation assumptions and limitations

**All returns are illustrative. WealthLens is a learning project, not financial advice.**

- The six funds are generic fund types, not real funds. Their return bands, volatility and
  fees are our own assumptions.
- Expected return: Equity uses the middle of its band, Hybrid 40% up the band, Debt 25% up the band.
  The fund's fee is taken off this return.
- Portfolio return and volatility are weighted averages of the funds. This assumes the funds
  move together, which is a cautious simplification.
- Each month's return is drawn from a normal distribution. Real markets have crashes and
  long bad runs that this does not fully capture.
- No taxes, exit loads or missed SIPs are included.
- "Today's money" divides by `(1 + inflation) ^ years`, with one fixed inflation rate.
- Success rate compares the final corpus (not adjusted for inflation) with the goal.
- The goal month uses a steady fixed-return projection, not the random paths.
- Undo history is kept in server memory, so it is lost when the server restarts.
- Live fund prices (NAV) are not built yet; the `ENABLE_NAV` setting currently does nothing.

## Team

- Aary Desai
- Yash Kalani
- Shloka Patel
