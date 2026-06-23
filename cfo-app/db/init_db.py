"""
init_db.py — Create the SQLite database and load all seed CSVs.

Usage:
    python db/init_db.py

Creates data/cfo.db from db/schema.sql, then loads:
    data/entities.csv, data/seed_transactions.csv,
    data/merchant_rules.csv, data/seed_networth.csv

Safe to re-run: drops and recreates tables from the seed CSVs
(the CSVs are the source of truth, not the .db file).
"""
import sqlite3, csv, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "cfo.db"
SCHEMA = ROOT / "db" / "schema.sql"
DATA = ROOT / "data"

def load_csv(cur, table, filename, columns):
    path = DATA / filename
    with open(path, newline='') as f:
        reader = csv.DictReader(f)
        rows = [[r[c] for c in columns] for r in reader]
    placeholders = ",".join("?" for _ in columns)
    cur.executemany(
        f"INSERT OR REPLACE INTO {table} ({','.join(columns)}) VALUES ({placeholders})",
        rows,
    )
    return len(rows)

def main():
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.executescript(SCHEMA.read_text())

    n = load_csv(cur, "entities", "entities.csv",
                 ["entity_code", "display_name", "kind"])
    print(f"entities: {n}")

    txn_cols = ["txn_id","date","entity","account","description_raw","merchant",
                "amount","direction","category","subcategory","fixed_variable",
                "recurring","cadence","values_tag","essential","tax_relevant",
                "notes","source_file"]
    n = load_csv(cur, "transactions", "seed_transactions.csv", txn_cols)
    print(f"transactions: {n}")

    rule_cols = ["merchant","default_entity","category","subcategory","fixed_variable",
                 "recurring","cadence","values_tag","essential","tax_relevant","notes"]
    n = load_csv(cur, "merchant_rules", "merchant_rules.csv", rule_cols)
    print(f"merchant_rules: {n}")

    nw_cols = ["snapshot_date","line_type","owner","item","item_kind","value"]
    n = load_csv(cur, "networth_snapshots", "seed_networth.csv", nw_cols)
    print(f"networth_snapshots: {n}")

    con.commit()

    # quick sanity check
    for row in cur.execute("SELECT snapshot_date, net_worth FROM v_networth ORDER BY snapshot_date"):
        print(f"  net worth {row[0]}: ${row[1]:,.0f}")
    con.close()
    print(f"\nDatabase created at {DB}")

if __name__ == "__main__":
    main()
