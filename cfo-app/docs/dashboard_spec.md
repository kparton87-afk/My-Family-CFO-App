# Dashboard spec

A single page. All data comes from the API (`web/.env` → `VITE_API_BASE`).
A selected book (LIM / MV / HH / All) and a selected values tag/category cross-
filter the lower sections.

## 1. Net worth over time (top, full width)

- Area chart of family net worth (assets − liabilities) by snapshot date.
- Toggle: **Total / Personal / Corporate** (from `item_kind`).
- Show the latest value and the change vs. the first snapshot (absolute + %).
- Expandable "latest holdings" list (assets and liabilities by owner).
- Endpoint: `GET /api/networth?view=all|personal|corporate`

## 2. Books (cards)

- One card per book: income, expenses, net, and a values-alignment mini-bar.
- Clicking a card filters sections 3–5 to that book.
- Endpoint: `GET /api/summary`

## 3. Values alignment

- Two donuts — **Aligned / Review / Misaligned** and **Need vs Want** — plus a
  ranked list of the biggest Review/Misaligned items (the behaviour-change list).
- Clicking the alignment donut cross-filters the transactions table.
- Endpoint: `GET /api/alignment?entity=<code|all>`

## 4. Spending by category

- Horizontal bars of expense totals by category for the selected book.
- Clicking a bar filters the transactions table.
- Endpoint: `GET /api/categories?entity=<code|all>`

## 5. Transactions

- Filterable, sortable table: date, book, merchant, category, values tag, amount.
- Filters: book, category, values tag, text search, needs-review.
- Rows flagged for review are visually marked.
- Endpoint: `GET /api/transactions?entity=&category=&values_tag=&q=&flagged=`

## 6. Ask box (AI)

- Free-text → `POST /api/ask`. Understands net worth, per-book figures, category
  spend, values alignment, and Need/Want.
- Uses Claude when `ANTHROPIC_API_KEY` is set; deterministic rule-based fallback
  otherwise (works offline).

## Visual

- Calm "CFO briefing" feel, neutral dark background, teal accent.
- Alignment colors: Aligned = green, Review = amber, Misaligned = red.
- Currency `$1,234.56` CAD. Responsive down to tablet width.
