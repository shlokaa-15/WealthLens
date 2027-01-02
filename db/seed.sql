-- WealthLens preset schemes. Run after schema.sql:
-- psql -U postgres -d wealthlens -f db/seed.sql
-- Names are generic fund types, not real funds. Numbers are our own
-- illustrative assumptions, stored as percentages (12.50 means 12.5%).
-- Safe to run twice: a name that already exists is skipped.

INSERT INTO schemes (name, category, min_return, max_return, volatility, expense_ratio)
VALUES
    ('Large Cap Equity Fund',       'Equity', 10.00, 14.00, 16.00, 1.00),
    ('Mid Cap Equity Fund',         'Equity', 11.00, 17.00, 22.00, 1.20),
    ('Multi Cap Equity Fund',       'Equity', 10.50, 15.50, 18.50, 1.10),
    ('Aggressive Hybrid Fund',      'Hybrid',  9.00, 13.00, 13.00, 1.00),
    ('Balanced Advantage Fund',     'Hybrid',  8.00, 12.00, 10.00, 0.90),
    ('Multi Asset Allocation Fund', 'Hybrid',  8.50, 12.50, 11.00, 0.95),
    ('Short Duration Debt Fund',    'Debt',    6.00,  8.00,  3.00, 0.50),
    ('Corporate Bond Fund',         'Debt',    6.50,  8.50,  4.00, 0.40)
ON CONFLICT (name) DO NOTHING;
