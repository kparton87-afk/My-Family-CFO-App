#!/usr/bin/env python3
"""Generate synthetic-but-realistic seed CSVs for the Family CFO app.

This stands in for the real RBC-statement-derived seed data (not shipped here).
Output is deterministic (fixed RNG seed) so the DB is reproducible. Replace the
generated CSVs with your real exports — same columns — to load real numbers.

Writes: entities.csv, merchant_rules.csv, seed_transactions.csv, seed_networth.csv
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent
RNG = random.Random(42)  # deterministic

# ── Books ────────────────────────────────────────────────────────────────────
ENTITIES = [
    # id, name, kind, description
    (1, "Liminal Health & Wellness", "business", "Wellness practice — clients, space, supplies"),
    (2, "Mindful Entrepreneur", "business", "Coaching / courses / content business"),
    (3, "Vela Wealth", "business", "Advisory & investment services"),
    (4, "Household", "household", "Personal family finances"),
]

# ── Merchant rules: (pattern, merchant, category, entity_hint) ────────────────
MERCHANT_RULES = [
    ("LOBLAWS", "Loblaws", "Groceries", "Household"),
    ("SOBEYS", "Sobeys", "Groceries", "Household"),
    ("COSTCO WHOLESALE", "Costco", "Groceries", "Household"),
    ("WHOLE FOODS", "Whole Foods", "Groceries", "Household"),
    ("FARM BOY", "Farm Boy", "Groceries", "Household"),
    ("STARBUCKS", "Starbucks", "Coffee", "Household"),
    ("TIM HORTONS", "Tim Hortons", "Coffee", "Household"),
    ("UBER EATS", "Uber Eats", "Dining", "Household"),
    ("DOORDASH", "DoorDash", "Dining", "Household"),
    ("THE KEG", "The Keg", "Dining", "Household"),
    ("PETRO-CANADA", "Petro-Canada", "Fuel", "Household"),
    ("SHELL", "Shell", "Fuel", "Household"),
    ("ESSO", "Esso", "Fuel", "Household"),
    ("PRESTO", "Presto Transit", "Transport", "Household"),
    ("UBER TRIP", "Uber", "Transport", "Household"),
    ("ENBRIDGE", "Enbridge Gas", "Utilities", "Household"),
    ("HYDRO", "Hydro One", "Utilities", "Household"),
    ("ROGERS", "Rogers", "Phone/Internet", "Household"),
    ("BELL CANADA", "Bell", "Phone/Internet", "Household"),
    ("TELUS", "Telus", "Phone/Internet", "Household"),
    ("NETFLIX", "Netflix", "Subscriptions", "Household"),
    ("SPOTIFY", "Spotify", "Subscriptions", "Household"),
    ("DISNEY PLUS", "Disney+", "Subscriptions", "Household"),
    ("AMAZON", "Amazon", "Shopping", "Household"),
    ("SHOPPERS DRUG", "Shoppers Drug Mart", "Health/Wellness", "Household"),
    ("CANADIAN TIRE", "Canadian Tire", "Home Maintenance", "Household"),
    ("HOME DEPOT", "Home Depot", "Home Maintenance", "Household"),
    ("RBC MORTGAGE", "RBC Mortgage", "Mortgage", "Household"),
    ("INTACT INSURANCE", "Intact Insurance", "Insurance", "Household"),
    ("SUN LIFE", "Sun Life", "Insurance", "Household"),
    ("YMCA", "YMCA", "Health/Wellness", "Household"),
    ("INDIGO", "Indigo", "Education", "Household"),
    ("DAYCARE", "Bright Path Daycare", "Childcare", "Household"),
    # Business-leaning
    ("STRIPE", "Stripe Payout", "Client Revenue", None),
    ("SQUARE INC", "Square Payout", "Client Revenue", None),
    ("E-TRANSFER", "Client e-Transfer", "Client Revenue", None),
    ("ADOBE", "Adobe", "Software/SaaS", "Mindful Entrepreneur"),
    ("GOOGLE WORKSPACE", "Google Workspace", "Software/SaaS", None),
    ("NOTION LABS", "Notion", "Software/SaaS", "Mindful Entrepreneur"),
    ("ZOOM.US", "Zoom", "Software/SaaS", None),
    ("CANVA", "Canva", "Software/SaaS", "Mindful Entrepreneur"),
    ("MAILCHIMP", "Mailchimp", "Marketing", "Mindful Entrepreneur"),
    ("META PLATFORMS", "Meta Ads", "Marketing", "Mindful Entrepreneur"),
    ("GOOGLE ADS", "Google Ads", "Marketing", "Mindful Entrepreneur"),
    ("STAPLES", "Staples", "Office Supplies", None),
    ("WEWORK", "WeWork", "Rent/Lease", "Vela Wealth"),
    ("LCBO", "LCBO", "Entertainment", "Household"),
    ("CRA", "Canada Revenue Agency", "Taxes", None),
    ("WAVE PAYROLL", "Wave Payroll", "Payroll", None),
    ("RBC MONTHLY FEE", "RBC", "Bank Fees", None),
    ("INTEREST CHARGE", "RBC", "Bank Fees", None),
]

CATEGORY_BUDGETS = {
    # recurring monthly expense templates per category (min, max)
    "Groceries": (90, 320),
    "Dining": (25, 140),
    "Coffee": (6, 22),
    "Fuel": (45, 95),
    "Transport": (8, 60),
    "Utilities": (80, 240),
    "Phone/Internet": (75, 180),
    "Subscriptions": (10, 35),
    "Shopping": (20, 260),
    "Health/Wellness": (25, 180),
    "Home Maintenance": (30, 400),
    "Software/SaaS": (12, 95),
    "Marketing": (60, 600),
    "Office Supplies": (15, 120),
    "Entertainment": (20, 90),
    "Insurance": (110, 240),
    "Childcare": (600, 600),
}


def two(n: float) -> float:
    return round(n, 2)


def daterange_months(start: date, n: int):
    y, m = start.year, start.month
    for _ in range(n):
        yield date(y, m, 1)
        m += 1
        if m > 12:
            m = 1
            y += 1


def month_day(first: date, day: int) -> date:
    # clamp day to month length
    import calendar
    last = calendar.monthrange(first.year, first.month)[1]
    return date(first.year, first.month, min(day, last))


def rule_for_category(category: str):
    matches = [r for r in MERCHANT_RULES if r[2] == category]
    return RNG.choice(matches) if matches else None


def gen_transactions():
    """~324 transactions across 4 books over 12 months."""
    rows = []
    tid = 0
    start = date(2025, 6, 1)  # 12 months ending May 2026
    months = list(daterange_months(start, 12))

    # Per-book monthly recurring profiles
    household_recurring = ["Groceries", "Groceries", "Dining", "Coffee", "Fuel",
                           "Utilities", "Phone/Internet", "Subscriptions",
                           "Health/Wellness", "Childcare"]
    biz_profiles = {
        2: {  # Mindful Entrepreneur — content/coaching
            "income": (2200, 7800),
            "expenses": ["Software/SaaS", "Marketing", "Software/SaaS", "Office Supplies"],
        },
        1: {  # Liminal Health & Wellness
            "income": (3200, 9400),
            "expenses": ["Office Supplies", "Software/SaaS", "Health/Wellness", "Marketing"],
        },
        3: {  # Vela Wealth — advisory
            "income": (4800, 15200),
            "expenses": ["Rent/Lease", "Software/SaaS", "Office Supplies"],
        },
    }

    def add(entity_id, d, category, amount, account, source, merchant=None, desc=None):
        nonlocal tid
        tid += 1
        if merchant is None or desc is None:
            rule = rule_for_category(category)
            if rule:
                merchant = merchant or rule[1]
                desc = desc or f"{rule[0]} #{RNG.randint(1000, 9999)}"
        merchant = merchant or category
        desc = desc or f"{category} purchase"
        rows.append({
            "id": tid, "entity_id": entity_id, "txn_date": d.isoformat(),
            "description": desc, "merchant": merchant, "category": category,
            "amount": two(amount), "account": account, "source": source, "flagged": 0,
        })

    for first in months:
        src_bank = f"RBC_Chequing_{first.strftime('%Y_%m')}.pdf"
        src_visa = f"RBC_Visa_{first.strftime('%Y_%m')}.pdf"

        # ── Household ──
        # Income: two paycheques
        for day in (15, 30):
            add(4, month_day(first, day), "Income",
                two(RNG.uniform(2600, 3300)), "RBC Chequing", src_bank,
                merchant="Employer Payroll", desc="PAYROLL DEPOSIT")
        # Mortgage
        add(4, month_day(first, 1), "Mortgage", -two(RNG.uniform(2150, 2150)),
            "RBC Chequing", src_bank, merchant="RBC Mortgage", desc="RBC MORTGAGE PYMT")
        # Recurring expenses
        for category in household_recurring:
            lo, hi = CATEGORY_BUDGETS.get(category, (20, 120))
            if RNG.random() < 0.85:
                add(4, month_day(first, RNG.randint(2, 27)), category,
                    -two(RNG.uniform(lo, hi)),
                    "RBC Visa" if category not in ("Utilities", "Childcare") else "RBC Chequing",
                    src_visa)
        # A few discretionary
        for _ in range(RNG.randint(2, 5)):
            category = RNG.choice(["Shopping", "Dining", "Entertainment", "Home Maintenance", "Coffee"])
            lo, hi = CATEGORY_BUDGETS.get(category, (15, 120))
            add(4, month_day(first, RNG.randint(2, 27)), category,
                -two(RNG.uniform(lo, hi)), "RBC Visa", src_visa)

        # ── Businesses ──
        for entity_id, prof in biz_profiles.items():
            # Revenue 1-3 deposits
            for _ in range(RNG.randint(1, 3)):
                lo, hi = prof["income"]
                add(entity_id, month_day(first, RNG.randint(3, 26)), "Client Revenue",
                    two(RNG.uniform(lo, hi)), "RBC Chequing", src_bank,
                    merchant=RNG.choice(["Stripe Payout", "Client e-Transfer", "Square Payout"]),
                    desc="DEPOSIT")
            # Expenses
            for category in prof["expenses"]:
                if RNG.random() < 0.8:
                    lo, hi = CATEGORY_BUDGETS.get(category, (20, 200))
                    add(entity_id, month_day(first, RNG.randint(2, 27)), category,
                        -two(RNG.uniform(lo, hi)), "RBC Visa", src_visa)
            # Bank fee
            add(entity_id, month_day(first, 28), "Bank Fees", -two(RNG.uniform(6, 16)),
                "RBC Chequing", src_bank, merchant="RBC", desc="MONTHLY ACCOUNT FEE")
            # Quarterly tax remittance
            if first.month in (6, 9, 12, 3):
                add(entity_id, month_day(first, 20), "Taxes", -two(RNG.uniform(800, 3200)),
                    "RBC Chequing", src_bank, merchant="Canada Revenue Agency",
                    desc="CRA TAX INSTALMENT")

    # Flag a couple as needs-review to exercise the UI
    for r in RNG.sample(rows, 3):
        r["flagged"] = 1
    return rows


def gen_networth():
    """Monthly snapshots per book, trending up over 12 months."""
    rows = []
    nid = 0
    start = date(2025, 6, 1)
    months = list(daterange_months(start, 12))

    # (entity_id, account_name, type, start_balance, monthly_drift, volatility)
    accounts = [
        (4, "RBC Chequing", "asset", 9500, 250, 1200),
        (4, "RBC Savings", "asset", 42000, 900, 1500),
        (4, "Investments (RRSP/TFSA)", "asset", 168000, 2600, 6000),
        (4, "Home (market est.)", "asset", 720000, 1500, 4000),
        (4, "RBC Visa", "liability", 3200, -40, 900),
        (4, "Mortgage", "liability", 415000, -1300, 0),
        (1, "Liminal Operating", "asset", 18500, 700, 2500),
        (1, "Liminal Visa", "liability", 2100, -10, 600),
        (2, "Mindful Operating", "asset", 26800, 1100, 3200),
        (2, "Mindful Visa", "liability", 1500, -5, 500),
        (3, "Vela Operating", "asset", 51200, 1800, 5000),
        (3, "Vela Investments", "asset", 96000, 1500, 7000),
        (3, "Vela LOC", "liability", 12000, -350, 800),
    ]

    for i, first in enumerate(months):
        snap = month_day(first, 28)
        for (eid, name, atype, base, drift, vol) in accounts:
            nid += 1
            bal = base + drift * i + RNG.uniform(-vol, vol) * 0.4
            bal = max(0, bal)
            rows.append({
                "id": nid, "entity_id": eid, "snapshot_date": snap.isoformat(),
                "account_name": name, "account_type": atype, "balance": two(bal),
            })
    return rows


def write_csv(path: Path, fieldnames, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"  wrote {path.name:24s} {len(rows):4d} rows")


def main():
    print("Generating seed CSVs (deterministic)...")
    write_csv(HERE / "entities.csv",
              ["id", "name", "kind", "description"],
              [{"id": e[0], "name": e[1], "kind": e[2], "description": e[3]} for e in ENTITIES])

    write_csv(HERE / "merchant_rules.csv",
              ["id", "pattern", "merchant", "category", "entity_hint"],
              [{"id": i + 1, "pattern": r[0], "merchant": r[1], "category": r[2],
                "entity_hint": r[3] or ""} for i, r in enumerate(MERCHANT_RULES)])

    txns = gen_transactions()
    write_csv(HERE / "seed_transactions.csv",
              ["id", "entity_id", "txn_date", "description", "merchant",
               "category", "amount", "account", "source", "flagged"], txns)

    nw = gen_networth()
    write_csv(HERE / "seed_networth.csv",
              ["id", "entity_id", "snapshot_date", "account_name",
               "account_type", "balance"], nw)

    print(f"Done. {len(txns)} transactions, {len(nw)} net-worth rows.")


if __name__ == "__main__":
    main()
