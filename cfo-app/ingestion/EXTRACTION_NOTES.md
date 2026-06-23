# EXTRACTION_NOTES.md — RBC statement parsing

Hand-validated logic for turning RBC PDFs into reconciled transactions. The
ingestion pipeline (`ingest.py`) implements this. **Reconcile every statement to
the penny before committing.** Never invent a transaction; flag and stop instead.

## Statement types

### 1. RBC chequing / savings (bank statement)

- Layout: a running "Details of your account activity" table with columns
  `Date | Description | Withdrawals ($) | Deposits ($) | Balance ($)`.
- Dates have no year on the row; the year comes from the statement period in the
  header ("From October 1, 2025 to October 31, 2025"). Roll the year forward when
  the month wraps (Dec → Jan).
- Sign: `Deposits` → positive amount, `Withdrawals` → negative amount.
- **Control total:** `opening balance + Σ deposits − Σ withdrawals = closing balance`.
  Both balances are printed in the header/footer. Must match within $0.005.

### 2. RBC Visa / Mastercard (credit-card statement)

- Layout: `Transaction date | Posting date | Description | Amount ($)`.
- Card charges are positive on the statement but are **expenses** → store negative.
- Payments/credits show `CR` or a minus → store positive.
- Header carries: Previous balance, Payments & credits, Purchases, Cash advances,
  Interest, Fees, New balance.
- **Control total:** `previous − payments/credits + purchases + cash advances +
  interest + fees = new balance`. Plus the three sub-totals (interest, fees,
  payments) must each match the summary box.

## Categorization

1. Normalize the description (uppercase, strip card-network noise like `SQ *`,
   `TST-`, `IC*`, trailing reference numbers).
2. Match against `merchant_rules` by **cleaned merchant name** (longest match in
   the description wins). A match sets `merchant`, `category`, `subcategory`,
   `fixed_variable`, `recurring`, `cadence`, `values_tag`, `essential`,
   `tax_relevant`, and `notes`.
3. No match → `category = 'Uncategorized'`, `values_tag = 'Review'`, `flagged = 1`.
   A `values_tag = 'Review'` match is also flagged for a human look.

> Raw bank strings are messy (`INTUIT *QBOOKS ONLINE` vs rule `Intuit QuickBooks`).
> The matcher is substring-based and deliberately conservative — when in doubt it
> flags for review rather than guessing. Tune the normalization/aliases against
> your real statements.

## Book (entity) assignment

- One statement maps to one default book by `entity_code` (`LIM`/`MV`/`HH`),
  passed at import time (`--book`). A matched rule's `default_entity` documents
  the expected book; reclassify per transaction when a card is shared.

## Edge cases (validated against the seed statements)

- Multi-line descriptions: join continuation lines until the next dated row.
- Foreign currency: keep the CAD posted amount; note original in description.
- Cheque images / e-transfers: description is the memo line.
- Reversed/duplicate postings: keep both; reconciliation will still balance.
- Unreadable page (scan/OCR failure): **flag the whole statement, do not load it.**
