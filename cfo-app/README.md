# Family CFO

A local-first app for tracking income, expenses, assets, liabilities, net worth,
and **values alignment** across three books — **Liminal Health & Wellness** (LIM),
**Mindful Entrepreneur / Vela** (MV), and the **Household** (HH) — by ingesting RBC
bank and credit-card PDF statements.

It answers not just *what* you spent, but whether it was **Aligned**, needs
**Review**, or is **Misaligned** with your values — and whether each dollar was a
**Need** or a **Want**.

> **Data:** `data/` contains real exported data — 324 transactions (Apr–Jun 2026)
> and net-worth snapshots (Oct 2025 – Jun 2026). Add more by dropping in CSVs with
> the same columns or running the ingestion pipeline on new RBC PDFs.

## Stack

```
RBC PDFs ─► ingestion/ingest.py ─► SQLite (data/cfo.db) ─► ingestion/api.py (FastAPI) ─► web/ (React + Vite)
```

The web app only ever talks to the API — never the DB — so moving to hosted
Postgres later is contained to the API layer.

## Quick start

```bash
cd cfo-app

# 0. Python deps (FastAPI, uvicorn, anthropic, pdfplumber)
pip install -r requirements.txt

# 1. Build the database (schema + seed CSVs)
python db/init_db.py

# 2. Run the API  → http://localhost:8000  (docs at /docs)
uvicorn ingestion.api:app --reload --port 8000

# 3. Run the dashboard (separate terminal) → http://localhost:5173
cd web && npm install && npm run dev
```

Or just `./run.sh`.

## What's in the box

| Path | What |
|------|------|
| `CLAUDE.md` | Project guide / rules (read first) |
| `docs/dashboard_spec.md` | What each dashboard section shows |
| `db/schema.sql` | SQLite schema — 4 tables + 3 views |
| `db/init_db.py` | Builds the DB, loads CSVs, prints a reconciliation summary |
| `data/*.csv` | Real data (entities, transactions, merchant rules, net worth) |
| `ingestion/api.py` | FastAPI: `/summary` `/networth` `/categories` `/alignment` `/transactions` `/ask` |
| `ingestion/ingest.py` | RBC PDF → reconciled, categorized transactions |
| `ingestion/EXTRACTION_NOTES.md` | Hand-validated parsing + reconciliation rules |
| `web/` | React + Vite dashboard |

## Dashboard

1. **Net worth over time** — Total / Personal / Corporate, with latest holdings.
2. **Books** — income / expenses / net + a values-alignment bar per book.
3. **Values alignment** — Aligned/Review/Misaligned and Need/Want donuts, plus the
   biggest items to revisit.
4. **Spending by category** and **Transactions** — cross-filtered by book, tag, category.
5. **Ask** — natural-language questions over the books.

## The AI "Ask" box

`POST /api/ask` answers questions over the DB aggregates. With
`ANTHROPIC_API_KEY` set it uses Claude (`claude-opus-4-8`); otherwise it falls
back to a deterministic rule-based answerer — so it works offline too.

```bash
export ANTHROPIC_API_KEY=sk-ant-...   # optional
```

## Loading more data

**Option A — CSVs.** Add rows to the files in `data/` (keep the columns) and
re-run `python db/init_db.py`.

**Option B — RBC PDFs.** One statement at a time, reconciling each:

```bash
python ingestion/ingest.py statement.pdf --book LIM --type bank --dry-run
python ingestion/ingest.py statement.pdf --book HH  --type visa
```

A statement that doesn't reconcile to the penny is flagged and **not** loaded —
the pipeline never invents transactions. Transactions whose merchant can't be
matched to a rule are loaded as `Uncategorized` and flagged for review.

## Going hosted (later)

Swap SQLite for Postgres in the API layer, deploy the API + a static `web` build,
and add auth. Nothing in `web/` hardcodes `localhost` outside `web/.env`.
