#!/usr/bin/env python3
"""RBC statement ingestion pipeline.

Implements EXTRACTION_NOTES.md: parse an RBC chequing or Visa PDF, categorize via
merchant_rules, reconcile against the statement's control totals, and (only if it
balances) insert into the DB. Unreadable or unbalanced statements are flagged and
NOT loaded — we never invent transactions.

Usage:
    python ingestion/ingest.py STATEMENT.pdf --book "Household" --type bank
    python ingestion/ingest.py STATEMENT.pdf --book "Vela Wealth" --type visa --dry-run

Requires: pdfplumber (see requirements.txt). The PDF text-extraction regexes here
are the documented starting point — tune them against your real statements one
type at a time, always reconciling before committing.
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
    description: str
    amount: float            # signed: + in, - out
    merchant: str | None = None
    category: str = "Uncategorized"
    flagged: int = 0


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
    mon = MONTHS.get(month_name.strip().lower()[:9].rstrip("."), None)
    if mon is None:
        mon = MONTHS.get(month_name.strip().lower()[:3] + "", None)
        # fall back: try 3-letter
        for full, idx in MONTHS.items():
            if full.startswith(month_name.strip().lower()[:3]):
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
        # Heuristic: if only one amount before balance, decide by description later;
        # here we trust column capture. Deposits positive, withdrawals negative.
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


# ── Categorization ────────────────────────────────────────────────────────────

def load_rules(conn) -> list[tuple]:
    return conn.execute(
        "SELECT pattern, merchant, category, entity_hint FROM merchant_rules").fetchall()


def categorize(txn: Txn, rules) -> Txn:
    desc_u = txn.description.upper()
    for pattern, merchant, category, _hint in rules:
        try:
            hit = re.search(pattern.upper(), desc_u)
        except re.error:
            hit = pattern.upper() in desc_u
        if hit:
            txn.merchant, txn.category, txn.flagged = merchant, category, 0
            return txn
    txn.category, txn.flagged = "Uncategorized", 1
    return txn


# ── Reconciliation ────────────────────────────────────────────────────────────

TOL = 0.005


def reconcile_bank(stmt: ParsedStatement) -> bool:
    if stmt.opening is None or stmt.closing is None:
        stmt.notes.append("Missing opening/closing balance — cannot reconcile.")
        return False
    derived = round(stmt.opening + sum(t.amount for t in stmt.txns), 2)
    ok = abs(derived - stmt.closing) <= TOL
    stmt.notes.append(
        f"opening {stmt.opening:.2f} + net {sum(t.amount for t in stmt.txns):.2f} "
        f"= {derived:.2f} vs closing {stmt.closing:.2f} → {'OK' if ok else 'MISMATCH'}")
    return ok


def reconcile_visa(stmt: ParsedStatement, summary: dict) -> bool:
    s = summary
    if any(s[k] is None for k in ("previous", "new")):
        stmt.notes.append("Missing previous/new balance — cannot reconcile.")
        return False
    parts = [s.get("purchases") or 0, s.get("cash") or 0,
             s.get("interest") or 0, s.get("fees") or 0]
    derived = round(s["previous"] - (s.get("payments") or 0) + sum(parts), 2)
    ok = abs(derived - s["new"]) <= TOL
    stmt.notes.append(
        f"previous {s['previous']:.2f} − payments {(s.get('payments') or 0):.2f} "
        f"+ charges {sum(parts):.2f} = {derived:.2f} vs new {s['new']:.2f} "
        f"→ {'OK' if ok else 'MISMATCH'}")
    return ok


# ── Orchestration ─────────────────────────────────────────────────────────────

def ingest(pdf: Path, book: str, kind: str, dry_run: bool = False) -> ParsedStatement:
    if not DB_PATH.exists():
        sys.exit("DB not built — run db/init_db.py first.")
    conn = sqlite3.connect(DB_PATH)
    rules = load_rules(conn)

    ent = conn.execute("SELECT id FROM entities WHERE name = ?", (book,)).fetchone()
    if not ent:
        sys.exit(f"Unknown book: {book!r}. See entities.csv.")
    entity_id = ent[0]

    text = read_pdf_text(pdf)
    if not text.strip():
        stmt = ParsedStatement(book, "?", pdf.name)
        stmt.notes.append("No extractable text (scanned/OCR?). FLAGGED — not loaded.")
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

    print(f"\nParsed {len(stmt.txns)} transactions from {pdf.name} → book '{book}'")
    for n in stmt.notes:
        print(f"  · {n}")
    flagged = sum(t.flagged for t in stmt.txns)
    print(f"  · {flagged} uncategorized/flagged")

    if not stmt.reconciled:
        print("  ✗ DID NOT RECONCILE — statement flagged, nothing loaded.")
        conn.close()
        return stmt
    if dry_run:
        print("  ✓ reconciled (dry-run: not writing to DB)")
        conn.close()
        return stmt

    # Insert
    next_id = (conn.execute("SELECT COALESCE(MAX(id),0) FROM transactions").fetchone()[0])
    for i, t in enumerate(stmt.txns, start=1):
        conn.execute(
            """INSERT INTO transactions
               (id, entity_id, txn_date, description, merchant, category, amount, account, source, flagged)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (next_id + i, entity_id, t.txn_date, t.description, t.merchant,
             t.category, t.amount, account, pdf.name, t.flagged))
    conn.commit()
    conn.close()
    print(f"  ✓ reconciled and loaded {len(stmt.txns)} transactions.")
    return stmt


def main():
    ap = argparse.ArgumentParser(description="Ingest an RBC PDF statement.")
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--book", required=True, help="entity/book name, e.g. 'Household'")
    ap.add_argument("--type", dest="kind", required=True, choices=["bank", "visa"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not args.pdf.exists():
        sys.exit(f"File not found: {args.pdf}")
    ingest(args.pdf, args.book, args.kind, args.dry_run)


if __name__ == "__main__":
    main()
