#!/usr/bin/env python3
"""RBC statement ingestion pipeline.

Implements EXTRACTION_NOTES.md: parse an RBC chequing or Visa PDF, categorize via
merchant_rules, reconcile against the statement's control totals, and (only if it
balances) insert into the DB. Unreadable or unbalanced statements are flagged and
NOT loaded — we never invent transactions.

Usage:
    python ingestion/ingest.py STATEMENT.pdf --book LIM --type bank
    python ingestion/ingest.py STATEMENT.pdf --book HH  --type visa --dry-run

Requires: pdfplumber (see requirements.txt). The PDF text-extraction regexes here
are the documented starting point — tune them against your real statements one
type at a time, always reconciling before committing. Categorization matches the
cleaned merchant names in merchant_rules; raw bank descriptions that don't map are
left Uncategorized + flagged for review (never guessed).
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "cfo.db"

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], start=1)}


@dataclass
class Txn:
    txn_date: str
    description_raw: str
    amount: float                       # signed: + inflow, - outflow
    merchant: str | None = None
    category: str = "Uncategorized"
    subcategory: str | None = None
    fixed_variable: str | None = None
    recurring: str | None = None
    cadence: str | None = None
    values_tag: str | None = None
    essential: str | None = None
    tax_relevant: str | None = None
    notes: str | None = None
    flagged: int = 1

    @property
    def direction(self) -> str:
        return "inflow" if self.amount > 0 else "outflow"


@dataclass
class ParsedStatement:
    book: str
    account: str
    source: str
    txns: list[Txn] = field(default_factory=list)
    opening: float | None = None
    closing: float | None = None
    reconciled: bool = False
    notes: list[str] = field(default_factory=list)


# ── PDF text ──────────────────────────────────────────────────────────────────

def read_pdf_text(path: Path) -> str:
    try:
        import pdfplumber
    except ImportError:
        sys.exit("pdfplumber not installed — `pip install -r requirements.txt`")
    out = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            out.append(page.extract_text() or "")
    return "\n".join(out)


def statement_year(text: str) -> int:
    m = re.search(r"to\s+[A-Za-z]+\s+\d{1,2},\s*(\d{4})", text)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d{4})", text)
    return int(m.group(1)) if m else 1900


def to_iso(month_name: str, day: str, year: int) -> str:
    key = month_name.strip().lower()
    mon = MONTHS.get(key)
    if mon is None:
        for full, idx in MONTHS.items():
            if full.startswith(key[:3]):
                mon = idx
                break
    return f"{year:04d}-{(mon or 1):02d}-{int(day):02d}"


def money(s: str) -> float:
    return float(s.replace(",", "").replace("$", "").strip())


# ── Parsers (documented starting regexes — tune to your statements) ───────────

BANK_ROW = re.compile(
    r"(?P<mon>[A-Za-z]{3,9})\s+(?P<day>\d{1,2})\s+(?P<desc>.+?)\s+"
    r"(?P<wd>[\d,]+\.\d{2})?\s*(?P<dep>[\d,]+\.\d{2})?\s+(?P<bal>[\d,]+\.\d{2})\s*$")

VISA_ROW = re.compile(
    r"(?P<mon>[A-Za-z]{3})\s+(?P<day>\d{1,2})\s+[A-Za-z]{3}\s+\d{1,2}\s+"
    r"(?P<desc>.+?)\s+(?P<amt>-?\$?[\d,]+\.\d{2})(?P<cr>\s*CR)?\s*$")


def parse_bank(text: str) -> tuple[list[Txn], float | None, float | None]:
    year = statement_year(text)
    txns: list[Txn] = []
    for line in text.splitlines():
        m = BANK_ROW.search(line.strip())
        if not m:
            continue
        dep, wd = m.group("dep"), m.group("wd")
        amount = None
        if dep and not wd:
            amount = money(dep)
        elif wd and not dep:
            amount = -money(wd)
        elif wd and dep:
            amount = money(dep) - money(wd)
        if amount is None:
            continue
        txns.append(Txn(to_iso(m.group("mon"), m.group("day"), year),
                        m.group("desc").strip(), round(amount, 2)))
    op = re.search(r"[Oo]pening balance[^\d-]*([\d,]+\.\d{2})", text)
    cl = re.search(r"[Cc]losing balance[^\d-]*([\d,]+\.\d{2})", text)
    return txns, (money(op.group(1)) if op else None), (money(cl.group(1)) if cl else None)


def parse_visa(text: str) -> tuple[list[Txn], dict]:
    year = statement_year(text)
    txns: list[Txn] = []
    for line in text.splitlines():
        m = VISA_ROW.search(line.strip())
        if not m:
            continue
        raw = money(m.group("amt"))
        is_credit = bool(m.group("cr")) or raw < 0
        amount = abs(raw) if is_credit else -abs(raw)  # charges are expenses
        txns.append(Txn(to_iso(m.group("mon"), m.group("day"), year),
                        m.group("desc").strip(), round(amount, 2)))

    def grab(label):
        m = re.search(label + r"[^\d-]*(-?[\d,]+\.\d{2})", text, re.I)
        return money(m.group(1)) if m else None

    summary = {
        "previous": grab(r"previous balance"),
        "payments": grab(r"payments?\s*&?\s*credits?"),
        "purchases": grab(r"purchases"),
        "cash": grab(r"cash advances?"),
        "interest": grab(r"interest"),
        "fees": grab(r"fees"),
        "new": grab(r"new balance"),
    }
    return txns, summary


# ── Categorization (match cleaned merchant names from merchant_rules) ─────────

def load_rules(conn) -> list[dict]:
    cur = conn.execute(
        """SELECT merchant, default_entity, category, subcategory, fixed_variable,
                  recurring, cadence, values_tag, essential, tax_relevant, notes
           FROM merchant_rules""")
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9 ]", " ", s.upper())


def categorize(txn: Txn, rules: list[dict]) -> Txn:
    desc = _norm(txn.description_raw)
    # Prefer the longest merchant name that appears in the description.
    best = None
    for r in rules:
        name = _norm(r["merchant"])
        if name and name in desc:
            if best is None or len(name) > len(_norm(best["merchant"])):
                best = r
    if best:
        txn.merchant = best["merchant"]
        txn.category = best["category"] or "Other"
        txn.subcategory = best["subcategory"]
        txn.fixed_variable = best["fixed_variable"]
        txn.recurring = best["recurring"]
        txn.cadence = best["cadence"]
        txn.values_tag = best["values_tag"]
        txn.essential = best["essential"]
        txn.tax_relevant = best["tax_relevant"]
        txn.notes = best["notes"]
        # 'Review' tagged or no clear values tag => still wants a human look.
        txn.flagged = 1 if (best["values_tag"] == "Review") else 0
    else:
        txn.category, txn.values_tag, txn.flagged = "Uncategorized", "Review", 1
    return txn


# ── Reconciliation ────────────────────────────────────────────────────────────

TOL = 0.005


def reconcile_bank(stmt: ParsedStatement) -> bool:
    if stmt.opening is None or stmt.closing is None:
        stmt.notes.append("Missing opening/closing balance — cannot reconcile.")
        return False
    net = sum(t.amount for t in stmt.txns)
    derived = round(stmt.opening + net, 2)
    ok = abs(derived - stmt.closing) <= TOL
    stmt.notes.append(
        f"opening {stmt.opening:.2f} + net {net:.2f} = {derived:.2f} "
        f"vs closing {stmt.closing:.2f} → {'OK' if ok else 'MISMATCH'}")
    return ok


def reconcile_visa(stmt: ParsedStatement, summary: dict) -> bool:
    s = summary
    if any(s[k] is None for k in ("previous", "new")):
        stmt.notes.append("Missing previous/new balance — cannot reconcile.")
        return False
    charges = sum(s.get(k) or 0 for k in ("purchases", "cash", "interest", "fees"))
    derived = round(s["previous"] - (s.get("payments") or 0) + charges, 2)
    ok = abs(derived - s["new"]) <= TOL
    stmt.notes.append(
        f"previous {s['previous']:.2f} − payments {(s.get('payments') or 0):.2f} "
        f"+ charges {charges:.2f} = {derived:.2f} vs new {s['new']:.2f} "
        f"→ {'OK' if ok else 'MISMATCH'}")
    return ok


# ── Orchestration ─────────────────────────────────────────────────────────────

def ingest(pdf: Path, book: str, kind: str, dry_run: bool = False) -> ParsedStatement:
    if not DB_PATH.exists():
        sys.exit("DB not built — run db/init_db.py first.")
    conn = sqlite3.connect(DB_PATH)
    rules = load_rules(conn)

    ent = conn.execute(
        "SELECT entity_code FROM entities WHERE entity_code = ? OR display_name = ?",
        (book, book)).fetchone()
    if not ent:
        sys.exit(f"Unknown book: {book!r}. Use an entity_code (LIM/MV/HH) or display name.")
    entity_code = ent[0]

    text = read_pdf_text(pdf)
    if not text.strip():
        stmt = ParsedStatement(book, "?", pdf.name)
        stmt.notes.append("No extractable text (scanned/OCR?). FLAGGED — not loaded.")
        print("  ✗", stmt.notes[-1])
        return stmt

    account = "RBC Chequing" if kind == "bank" else "RBC Visa"
    stmt = ParsedStatement(book, account, pdf.name)

    if kind == "bank":
        txns, op, cl = parse_bank(text)
        stmt.txns, stmt.opening, stmt.closing = txns, op, cl
        stmt.reconciled = reconcile_bank(stmt)
    elif kind == "visa":
        txns, summary = parse_visa(text)
        stmt.txns = txns
        stmt.reconciled = reconcile_visa(stmt, summary)
    else:
        sys.exit("--type must be 'bank' or 'visa'")

    for t in stmt.txns:
        categorize(t, rules)

    print(f"\nParsed {len(stmt.txns)} transactions from {pdf.name} → book '{entity_code}'")
    for n in stmt.notes:
        print(f"  · {n}")
    print(f"  · {sum(t.flagged for t in stmt.txns)} uncategorized/review (flagged)")

    if not stmt.reconciled:
        print("  ✗ DID NOT RECONCILE — statement flagged, nothing loaded.")
        conn.close()
        return stmt
    if dry_run:
        print("  ✓ reconciled (dry-run: not writing to DB)")
        conn.close()
        return stmt

    # Generate stable txn_ids: YYYY-MM-<ENTITY>-NNNN within the statement month.
    prefix_counts: dict[str, int] = {}
    for t in stmt.txns:
        ym = t.txn_date[:7]
        prefix = f"{ym}-{entity_code}"
        prefix_counts[prefix] = prefix_counts.get(prefix, 0) + 1
        txn_id = f"{prefix}-{prefix_counts[prefix]:04d}"
        conn.execute(
            """INSERT INTO transactions
               (txn_id, txn_date, entity, account, description_raw, merchant, amount,
                direction, category, subcategory, fixed_variable, recurring, cadence,
                values_tag, essential, tax_relevant, notes, source_file, flagged)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (txn_id, t.txn_date, entity_code, account, t.description_raw, t.merchant,
             t.amount, t.direction, t.category, t.subcategory, t.fixed_variable,
             t.recurring, t.cadence, t.values_tag, t.essential, t.tax_relevant,
             t.notes, pdf.name, t.flagged))
    conn.commit()
    conn.close()
    print(f"  ✓ reconciled and loaded {len(stmt.txns)} transactions.")
    return stmt


def main():
    ap = argparse.ArgumentParser(description="Ingest an RBC PDF statement.")
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--book", required=True, help="entity_code (LIM/MV/HH) or display name")
    ap.add_argument("--type", dest="kind", required=True, choices=["bank", "visa"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not args.pdf.exists():
        sys.exit(f"File not found: {args.pdf}")
    ingest(args.pdf, args.book, args.kind, args.dry_run)


if __name__ == "__main__":
    main()
