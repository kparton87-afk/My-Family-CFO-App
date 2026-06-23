# CLAUDE.md — Family CFO

Read this first every session. It tells you how the project is wired and the
rules that keep the data trustworthy.

## What this is

A local-first personal/business finance app. It tracks income, expenses, assets,
liabilities, net worth, and **values alignment** across three **books**:

| code | book | kind |
|------|------|------|
| `LIM` | Liminal Health & Wellness | corporate |
| `MV`  | Mindful Entrepreneur / Vela | corporate |
| `HH`  | Household | household |

Data originates from RBC bank and credit-card PDF statements, which are parsed by
the ingestion pipeline, categorized against `merchant_rules`, and stored in
SQLite. The web dashboard never touches the database directly — it only calls the
API.

The current `data/` holds **real exported data** — 324 transactions
(Apr–Jun 2026) and net-worth snapshots (Oct 2025 – Jun 2026).

## Architecture

```
RBC PDF statements
      │  ingestion/ingest.py  (parse + categorize + reconcile)
      ▼
SQLite (data/cfo.db)  ←  db/schema.sql  +  data/*.csv seed
      │  ingestion/api.py  (FastAPI)
      ▼
web/  (Vite + React dashboard)
```

Layering rule: **web → API → DB**. Nothing in `web/` knows SQL or `localhost`
outside `web/.env`. This is what makes the eventual move to hosted Postgres a
contained change.

## Data model (see db/schema.sql — 4 tables + 3 views)

- `entities` — the three books (`entity_code`, `display_name`, `kind`).
- `transactions` — one row per posted transaction. `amount` is **signed**
  (+ inflow / − outflow); `direction` is `inflow|outflow|transfer`. Each row also
  carries the rich tags from `merchant_rules`: `category`, `subcategory`,
  `fixed_variable`, `recurring`, `cadence`, **`values_tag`** (Aligned / Review /
  Misaligned), **`essential`** (Need / Want), and `tax_relevant`.
- `merchant_rules` — cleaned merchant → default book + category + all the tags
  above. Auto-applied during ingestion.
- `networth_snapshots` — periodic balance snapshots per item (`line_type` asset/liability,
  `owner`, `item`, `item_kind` Corporate/Personal, `value`). Family-level, not
  per-book.
- Views: `v_entity_summary` (income/expense/net per book),
  `v_networth` (assets − liabilities over time, split Personal/Corporate),
  `v_values_alignment` (spend by alignment tag).

## Why values alignment matters

The whole point of this app (see the repo description) is not just *what* was
spent but whether it **aligns with the family's values**. Surface the
`values_tag` and `essential` dimensions prominently; the "Misaligned" bucket
(e.g. credit-card interest, overlimit fees, unused subscriptions) is the
behaviour-change list.

## Data quality standard (non-negotiable)

- Data reconciles to source statements.
- **Never invent transactions.** Unreadable statement → flag and stop.
- Any new ingestion reconciles against control totals
  (opening + credits − debits = closing) before it is committed.

## Commands

```bash
python db/init_db.py                              # build data/cfo.db from schema + CSVs
uvicorn ingestion.api:app --reload --port 8000    # API  → http://localhost:8000
cd web && npm install && npm run dev              # dashboard → http://localhost:5173
```

## Conventions

- Money is REAL dollars rounded to 2dp; reconcile within 0.005.
- Dates are ISO `YYYY-MM-DD`.
- `values_tag` ∈ {Aligned, Review, Misaligned}; `essential` ∈ {Need, Want, n/a}.
  Keep these vocabularies closed — extend via `merchant_rules`, not ad hoc.
