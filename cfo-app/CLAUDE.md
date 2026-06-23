# CLAUDE.md — Family CFO

Read this first every session. It tells you how the project is wired and the
rules that keep the data trustworthy.

## What this is

A local-first personal/business finance app. It tracks income, expenses,
assets, liabilities, and net worth across four **books**:

- **Liminal Health & Wellness** (business)
- **Mindful Entrepreneur** (business)
- **Vela Wealth** (business)
- **Household** (personal)

Data originates from RBC bank and credit-card PDF statements, which are parsed
by the ingestion pipeline and stored in SQLite. The web dashboard never touches
the database directly — it only ever calls the API.

## Architecture

```
RBC PDF statements
      │  ingestion/ingest.py  (parse + categorize + reconcile)
      ▼
SQLite (db/cfo.db)  ←  db/schema.sql  +  data/*.csv seed
      │  ingestion/api.py  (FastAPI)
      ▼
web/  (Vite + React dashboard)
```

Layering rule: **web → API → DB**. Nothing in `web/` knows SQL or `localhost`
outside `web/.env`. This is what makes the eventual move to hosted Postgres a
contained change.

## Data model (see db/schema.sql)

- `entities` — the four books.
- `transactions` — one row per posted transaction. `amount` is **signed**:
  positive = money in (income), negative = money out (expense).
- `merchant_rules` — regex/substring patterns that auto-assign merchant +
  category to incoming transactions.
- `networth` — periodic balance snapshots per account (assets and liabilities).
- Views: `v_entity_summary` (income/expense/net per book) and
  `v_networth_timeline` (assets − liabilities over time).

## Data quality standard (non-negotiable)

- Seed data reconciles to the penny against the source statements.
- **Never invent transactions.** If a statement is unreadable, flag it and
  stop — do not guess amounts.
- Any new ingestion must reconcile against the statement's control totals
  (opening balance + credits − debits = closing balance) before it is committed.

> Note: the seed data currently in `data/` is **synthetic sample data** generated
> by `data/generate_seed.py` so the app is fully runnable out of the box. Replace
> it with your real exported CSVs (same columns) to load real numbers.

## Commands

```bash
# 1. Build the database from schema + seed
python db/init_db.py                       # creates db/cfo.db

# 2. Run the API
uvicorn ingestion.api:app --reload --port 8000   # http://localhost:8000

# 3. Run the dashboard (separate terminal)
cd web && npm install && npm run dev        # http://localhost:5173
```

## Conventions

- Money is stored as REAL dollars (not cents) but always rounded to 2 dp on the
  way in. Compare with a 0.005 tolerance when reconciling.
- Dates are ISO `YYYY-MM-DD`.
- Categories are a closed vocabulary — see `data/merchant_rules.csv` for the set
  in use. Add new ones there, not ad hoc.
