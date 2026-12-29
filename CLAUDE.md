# WealthLens rules

Read ARCHITECTURE.md before coding. It is the contract. Ask before changing it.

## Scope
- The user is a 2nd-year student who must defend every line in a viva. Prefer simple, readable code.
- Work only on files owned by the current branch (ARCHITECTURE.md section 7).
- One file at a time. Show a short plan, wait for approval, then stop after the file.
- No new dependencies or features without asking.

## Database
- Pure psycopg2. No SQLAlchemy or any ORM.
- `db/schema.sql` is the only schema definition.
- SQL lives only in `db/`. Always use `%s` parameters, never f-strings or concatenation.
- Multi-table writes use one transaction (commit or rollback). Always close connections.

## Code
- `simulator/` has no Flask or database imports.
- Pandas only in `simulator/analytics.py`. External calls only in `core/nav_api.py`.
- No built-in `sorted()` or `bisect` where `merge_sort` or `binary_search` is meant to be shown.
- Matplotlib: `Agg` backend, close every figure.
- `.txt` files are exports and logs only, never app state.
- Add or update a test for engine, ds and storage code; run it before committing.

## Reasons.txt (mandatory)
- For every code file written or changed, update `Reasons.txt` in the same step.
- Append under a heading `## <file path>`; for each function, class or method add one line, in words a 5-year-old would follow: what it does and why we need it.
- For changed code, fix the old line instead of adding a duplicate. Remove lines for deleted code.
- Keep it short. No code in Reasons.txt.

## Git
- Never commit on `main`. Never push, merge, rebase or force anything unless asked.
- One commit per file, containing that file plus its Reasons.txt lines (a test may go with its file).
- Stage by name, never `git add .`.
- Messages: `feat(engine): ...`, `fix(db): ...`, `docs: ...`.
- Show the diff and ask before committing.
- Never commit `.env`, `reports/` or passwords.
