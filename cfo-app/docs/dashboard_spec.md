# Dashboard spec

The dashboard is a single page with four sections plus an AI query box. All data
comes from the API (`web/.env` → `VITE_API_BASE`).

## 1. Net worth over time (top, full width)

- Line/area chart of total net worth (assets − liabilities) by snapshot date.
- A book filter (All / Liminal / Mindful / Vela / Household) re-scopes the line.
- Show the latest value and the change vs. the first snapshot (absolute + %).
- Endpoint: `GET /api/networth?entity=<id|all>`

## 2. Entity summary (cards)

- One card per book showing: income, expenses, net, and current net worth.
- Net is colored green/red. Cards link-filter the transactions table.
- Endpoint: `GET /api/summary`

## 3. Spending by category

- Horizontal bar (or donut) of expense totals by category for the selected book
  and date range.
- Endpoint: `GET /api/categories?entity=<id|all>`

## 4. Transactions

- Filterable, sortable table: date, book, description, merchant, category,
  amount. Filter by book, category, text search, and flagged-only.
- Flagged rows (unreconciled / unreadable source) are visually marked.
- Endpoint: `GET /api/transactions?entity=&category=&q=&flagged=`

## 5. Ask box (AI)

- A free-text box: "How much did Household spend on groceries in Q1?"
- Posts to `POST /api/ask` with `{question}`; renders the answer and, when
  present, the supporting figure/table.
- Uses the Claude API when `ANTHROPIC_API_KEY` is set; otherwise falls back to a
  deterministic rule-based answerer over the same aggregates.

## Visual

- Clean, calm, "CFO briefing" feel. Neutral background, one accent color.
- Currency formatted as `$1,234.56`, CAD.
- Responsive down to tablet width.
