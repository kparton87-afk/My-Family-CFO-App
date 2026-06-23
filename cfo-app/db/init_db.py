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


def main():
    if not SCHEMA.exists():
        raise SystemExit(f"schema not found: {SCHEMA}")

    # Ensure seed CSVs exist; generate if missing.
    if not (DATA / "seed_transactions.csv").exists():
        print("Seed CSVs missing — generating...")
        import subprocess
        import sys
        subprocess.run([sys.executable, str(DATA / "generate_seed.py")], check=True)

    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA.read_text())
    cur = conn.cursor()

    # entities
    ents = load_csv(DATA / "entities.csv")
    cur.executemany(
        "INSERT INTO entities (id, name, kind, description) VALUES (?,?,?,?)",
        [(int(e["id"]), e["name"], e["kind"], e["description"]) for e in ents],
    )

    # merchant_rules
    rules = load_csv(DATA / "merchant_rules.csv")
    cur.executemany(
        "INSERT INTO merchant_rules (id, pattern, merchant, category, entity_hint) VALUES (?,?,?,?,?)",
        [(int(r["id"]), r["pattern"], r["merchant"], r["category"],
          r["entity_hint"] or None) for r in rules],
    )

    # transactions
    txns = load_csv(DATA / "seed_transactions.csv")
    cur.executemany(
        """INSERT INTO transactions
           (id, entity_id, txn_date, description, merchant, category, amount, account, source, flagged)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        [(int(t["id"]), int(t["entity_id"]), t["txn_date"], t["description"],
          t["merchant"], t["category"], float(t["amount"]), t["account"],
          t["source"], int(t["flagged"])) for t in txns],
    )

    # networth
    nw = load_csv(DATA / "seed_networth.csv")
    cur.executemany(
        """INSERT INTO networth
           (id, entity_id, snapshot_date, account_name, account_type, balance)
           VALUES (?,?,?,?,?,?)""",
        [(int(n["id"]), int(n["entity_id"]), n["snapshot_date"], n["account_name"],
          n["account_type"], float(n["balance"])) for n in nw],
    )

    conn.commit()

    # ── Reconciliation summary ──
    print(f"\nDatabase built: {DB_PATH.relative_to(ROOT)}")
    print("\nEntity summary (from v_entity_summary):")
    print(f"  {'Book':28s} {'Income':>12s} {'Expenses':>12s} {'Net':>12s} {'Txns':>6s}")
    for row in cur.execute(
        "SELECT entity_name, income, expenses, net, txn_count FROM v_entity_summary ORDER BY entity_id"
    ):
        print(f"  {row[0]:28s} {row[1]:12,.2f} {row[2]:12,.2f} {row[3]:12,.2f} {row[4]:6d}")

    print("\nLatest net worth (from v_networth_timeline):")
    for row in cur.execute(
        """SELECT entity_name, snapshot_date, assets, liabilities, net_worth
           FROM v_networth_timeline
           WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM networth)
           ORDER BY entity_id"""
    ):
        print(f"  {row[0]:28s} {row[1]}  assets {row[2]:12,.2f}  liab {row[3]:12,.2f}  NW {row[4]:12,.2f}")

    total_nw = cur.execute(
        """SELECT ROUND(SUM(CASE WHEN account_type='asset' THEN balance ELSE -balance END),2)
           FROM networth WHERE snapshot_date=(SELECT MAX(snapshot_date) FROM networth)"""
    ).fetchone()[0]
    print(f"\n  Consolidated net worth (latest): {total_nw:,.2f} CAD")

    flagged = cur.execute("SELECT COUNT(*) FROM transactions WHERE flagged=1").fetchone()[0]
    print(f"  Flagged transactions needing review: {flagged}")

    conn.close()


if __name__ == "__main__":
    main()
