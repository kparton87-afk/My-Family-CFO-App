#!/usr/bin/env python3
"""Build db/cfo.db from schema.sql and load the seed CSVs in data/.

Idempotent: drops and recreates everything each run. Prints a reconciliation
summary so you can confirm the load.
"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "db" / "cfo.db"
SCHEMA = ROOT / "db" / "schema.sql"
DATA = ROOT / "data"


def load_csv(path: Path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def num(s, default=0.0):
    s = (s or "").strip().replace(",", "")
    try:
        return float(s)
    except ValueError:
        return default


def main():
    if not SCHEMA.exists():
        raise SystemExit(f"schema not found: {SCHEMA}")
    for required in ("entities.csv", "seed_transactions.csv", "seed_networth.csv", "merchant_rules.csv"):
        if not (DATA / required).exists():
            raise SystemExit(f"missing seed file: data/{required}")

    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA.read_text())
    cur = conn.cursor()

    # entities
    ents = load_csv(DATA / "entities.csv")
    cur.executemany(
        "INSERT INTO entities (entity_code, display_name, kind) VALUES (?,?,?)",
        [(e["entity_code"], e["display_name"], e["kind"]) for e in ents],
    )

    # merchant_rules
    rules = load_csv(DATA / "merchant_rules.csv")
    cur.executemany(
        """INSERT INTO merchant_rules
           (id, merchant, default_entity, category, subcategory, fixed_variable,
            recurring, cadence, values_tag, essential, tax_relevant, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(i + 1, r["merchant"], r.get("default_entity"), r.get("category"),
          r.get("subcategory"), r.get("fixed_variable"), r.get("recurring"),
          r.get("cadence"), r.get("values_tag"), r.get("essential"),
          r.get("tax_relevant"), r.get("notes")) for i, r in enumerate(rules)],
    )

    # transactions
    txns = load_csv(DATA / "seed_transactions.csv")
    cur.executemany(
        """INSERT INTO transactions
           (txn_id, txn_date, entity, account, description_raw, merchant, amount,
            direction, category, subcategory, fixed_variable, recurring, cadence,
            values_tag, essential, tax_relevant, notes, source_file, flagged)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(t["txn_id"], t["date"], t["entity"], t.get("account"),
          t.get("description_raw"), t.get("merchant"), num(t["amount"]),
          t["direction"], t.get("category") or "Other", t.get("subcategory"),
          t.get("fixed_variable"), t.get("recurring"), t.get("cadence"),
          t.get("values_tag"), t.get("essential"), t.get("tax_relevant"),
          t.get("notes"), t.get("source_file"),
          1 if (t.get("values_tag") == "Review" or not t.get("merchant")) else 0)
         for t in txns],
    )

    # networth
    nw = load_csv(DATA / "seed_networth.csv")
    cur.executemany(
        """INSERT INTO networth
           (id, snapshot_date, line_type, owner, item, item_kind, value)
           VALUES (?,?,?,?,?,?,?)""",
        [(i + 1, n["snapshot_date"], n["line_type"], n.get("owner"),
          n["item"], n.get("item_kind"), num(n["value"]))
         for i, n in enumerate(nw)],
    )

    conn.commit()

    # ── Reconciliation summary ──
    print(f"\nDatabase built: {DB_PATH.relative_to(ROOT)}")
    print(f"  {sum(1 for _ in txns)} transactions, {len(nw)} net-worth rows, "
          f"{len(rules)} merchant rules, {len(ents)} books\n")

    print("Entity summary (from v_entity_summary):")
    print(f"  {'Book':34s} {'Income':>12s} {'Expenses':>12s} {'Net':>12s} {'Txns':>6s}")
    for row in cur.execute(
        "SELECT entity_name, income, expenses, net, txn_count FROM v_entity_summary ORDER BY entity_code"
    ):
        print(f"  {row[0]:34s} {row[1]:12,.2f} {row[2]:12,.2f} {row[3]:12,.2f} {row[4]:6d}")

    print("\nNet worth over time (from v_networth_timeline):")
    print(f"  {'Date':12s} {'Assets':>14s} {'Liabilities':>14s} {'Net worth':>14s}")
    for row in cur.execute(
        "SELECT snapshot_date, assets, liabilities, net_worth FROM v_networth_timeline ORDER BY snapshot_date"
    ):
        print(f"  {row[0]:12s} {row[1]:14,.2f} {row[2]:14,.2f} {row[3]:14,.2f}")

    print("\nValues alignment (outflows, all books):")
    for row in cur.execute(
        """SELECT COALESCE(NULLIF(values_tag,''),'Untagged') tag,
                  ROUND(SUM(-amount),2), COUNT(*)
           FROM transactions WHERE direction='outflow'
           GROUP BY tag ORDER BY 2 DESC"""
    ):
        print(f"  {row[0]:12s} {row[1]:12,.2f}  ({row[2]} txns)")

    flagged = cur.execute("SELECT COUNT(*) FROM transactions WHERE flagged=1").fetchone()[0]
    print(f"\n  Transactions flagged for review: {flagged}")

    conn.close()


if __name__ == "__main__":
    main()
