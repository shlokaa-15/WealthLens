-- WealthLens schema: the only definition of the database (3NF).
-- Run: psql -U postgres -d wealthlens -f db/schema.sql
-- Safe to run twice: tables are created only if missing.
-- Percentages are stored as 12.50 (not 0.125); the app divides by 100.

-- One row per person who can log in.
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(30)  NOT NULL UNIQUE
                  CHECK (username ~ '^[A-Za-z0-9_]{3,30}$'),
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- One row per mutual fund a user can pick.
CREATE TABLE IF NOT EXISTS schemes (
    id            SERIAL PRIMARY KEY,
    name          VARCHAR(100) NOT NULL UNIQUE,
    category      VARCHAR(10)  NOT NULL
                  CHECK (category IN ('Equity', 'Hybrid', 'Debt')),
    min_return    NUMERIC(5, 2) NOT NULL,
    max_return    NUMERIC(5, 2) NOT NULL,
    volatility    NUMERIC(5, 2) NOT NULL,
    expense_ratio NUMERIC(4, 2) NOT NULL,
    amfi_code     VARCHAR(20),
    last_nav      NUMERIC(12, 4),
    last_nav_date DATE,
    CHECK (min_return <= max_return)
);

-- One row per saved plan. Plans are never edited; a change saves a new one.
CREATE TABLE IF NOT EXISTS portfolios (
    id            SERIAL PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name          VARCHAR(100) NOT NULL,
    monthly_sip   NUMERIC(10, 2) NOT NULL CHECK (monthly_sip BETWEEN 500 AND 200000),
    step_up_pct   NUMERIC(5, 2)  NOT NULL CHECK (step_up_pct BETWEEN 0 AND 25),
    horizon_years INTEGER        NOT NULL CHECK (horizon_years BETWEEN 5 AND 25),
    target_goal   NUMERIC(12, 2) NOT NULL CHECK (target_goal BETWEEN 100000 AND 50000000),
    inflation_pct NUMERIC(5, 2)  NOT NULL CHECK (inflation_pct BETWEEN 3 AND 12),
    created_at    TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, name)
);

-- Which funds a plan uses and how much of each.
-- "All rows add up to 100" spans rows, so the app checks it in the save transaction.
CREATE TABLE IF NOT EXISTS portfolio_allocations (
    portfolio_id INTEGER NOT NULL REFERENCES portfolios (id) ON DELETE CASCADE,
    scheme_id    INTEGER NOT NULL REFERENCES schemes (id) ON DELETE RESTRICT,
    percentage   NUMERIC(5, 2) NOT NULL CHECK (percentage > 0 AND percentage <= 100),
    PRIMARY KEY (portfolio_id, scheme_id)
);

-- A snapshot of one simulation, with the seed and path count to repeat it.
CREATE TABLE IF NOT EXISTS simulation_runs (
    id             SERIAL PRIMARY KEY,
    portfolio_id   INTEGER NOT NULL REFERENCES portfolios (id) ON DELETE CASCADE,
    seed           INTEGER NOT NULL,
    num_paths      INTEGER NOT NULL CHECK (num_paths >= 1),
    total_invested NUMERIC(15, 2) NOT NULL,
    nominal_median NUMERIC(15, 2) NOT NULL,
    real_median    NUMERIC(15, 2) NOT NULL,
    p10_corpus     NUMERIC(15, 2) NOT NULL,
    p90_corpus     NUMERIC(15, 2) NOT NULL,
    success_rate   NUMERIC(5, 2)  NOT NULL CHECK (success_rate BETWEEN 0 AND 100),
    goal_month     INTEGER,
    run_at         TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Each plan with its newest run. LEFT JOIN keeps a plan even if it has no run.
-- r.id DESC breaks a tie when two runs share the same time.
CREATE OR REPLACE VIEW v_user_portfolio_summary AS
SELECT DISTINCT ON (p.id)
    p.id AS portfolio_id,
    p.user_id,
    p.name,
    p.monthly_sip,
    p.step_up_pct,
    p.horizon_years,
    p.target_goal,
    p.inflation_pct,
    p.created_at,
    r.id AS run_id,
    r.total_invested,
    r.nominal_median,
    r.real_median,
    r.p10_corpus,
    r.p90_corpus,
    r.success_rate,
    r.goal_month,
    r.run_at
FROM portfolios p
LEFT JOIN simulation_runs r ON r.portfolio_id = p.id
ORDER BY p.id, r.run_at DESC, r.id DESC;
