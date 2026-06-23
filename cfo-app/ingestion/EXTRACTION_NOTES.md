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

1. Normalize the description (uppercase, strip card-network noise, store numbers).
2. Match against `merchant_rules` (substring/regex). First match wins; it sets
   `merchant` + `category` and may hint the book via `entity_hint`.
3. No rule match → `category = 'Uncategorized'`, `flagged = 1`.

## Book (entity) assignment

- One statement maps to one default book (the account it belongs to — configured
  per import). A matched rule's `entity_hint` can override per transaction
  (e.g. a personal charge on a business card).

## Edge cases (validated against the seed statements)

- Multi-line descriptions: join continuation lines until the next dated row.
- Foreign currency: keep the CAD posted amount; note original in description.
- Cheque images / e-transfers: description is the memo line.
- Reversed/duplicate postings: keep both; reconciliation will still balance.
- Unreadable page (scan/OCR failure): **flag the whole statement, do not load it.**
