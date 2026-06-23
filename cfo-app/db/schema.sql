-- Family CFO — SQLite schema (4 tables + 3 views)
-- The seed CSVs in data/ are the source of truth; db/init_db.py loads them with
-- INSERT OR REPLACE. Column names match the CSV headers exactly.
-- Money in REAL dollars; dates ISO YYYY-MM-DD.

PRAGMA foreign_keys = ON;

-- ── Tables ──────────────────────────────────────────────────────────────────

DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS networth_snapshots;
DROP TABLE IF EXISTS merchant_rules;
DROP TABLE IF EXISTS entities;

-- The books. entity_code is the join key used everywhere (LIM, MV, HH).
CREATE TABLE entities (
    entity_code  TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('corporate', 'household'))
);

-- One row per posted transaction. amount is signed (+ inflow, - outflow);
-- direction is inflow | outflow | transfer (transfers excluded from spend/net).
CREATE TABLE transactions (
    txn_id          TEXT PRIMARY KEY,
    date            TEXT NOT NULL,                 -- YYYY-MM-DD
    entity          TEXT NOT NULL REFERENCES entities(entity_code),
    account         TEXT,
    description_raw TEXT,
    merchant        TEXT,
    amount          REAL NOT NULL,
    direction       TEXT NOT NULL CHECK (direction IN ('inflow', 'outflow', 'transfer')),
    category        TEXT NOT NULL DEFAULT 'Other',
    subcategory     TEXT,
    fixed_variable  TEXT,                          -- Fixed / Variable
    recurring       TEXT,                          -- Recurring / One-off
    cadence         TEXT,                          -- Monthly / Bi-weekly / Annual / ''
    values_tag      TEXT,                          -- Aligned / Review / Misaligned
    essential       TEXT,                          -- Need / Want / n/a
    tax_relevant    TEXT,                          -- Yes / No
    notes           TEXT,
    source_file     TEXT
);

CREATE INDEX idx_txn_entity ON transactions(entity);
CREATE INDEX idx_txn_date   ON transactions(date);
CREATE INDEX idx_txn_cat    ON transactions(category);
CREATE INDEX idx_txn_values ON transactions(values_tag);

-- Auto-categorization rules, keyed by cleaned merchant name.
CREATE TABLE merchant_rules (
    merchant       TEXT PRIMARY KEY,
    default_entity TEXT,
    category       TEXT,
    subcategory    TEXT,
    fixed_variable TEXT,
    recurring      TEXT,
    cadence        TEXT,
    values_tag     TEXT,
    essential      TEXT,
    tax_relevant   TEXT,
    notes          TEXT
);

-- Net-worth snapshots: one row per item per snapshot date (family-level).
CREATE TABLE networth_snapshots (
    snapshot_date TEXT NOT NULL,                   -- YYYY-MM-DD
    line_type     TEXT NOT NULL CHECK (line_type IN ('asset', 'liability')),
    owner         TEXT,                            -- Kevin / Amy / Kevin & Amy
    item          TEXT NOT NULL,
    item_kind     TEXT,                            -- Corporate / Personal
    value         REAL NOT NULL,                   -- stored positive
    PRIMARY KEY (snapshot_date, owner, item)
);

CREATE INDEX idx_nw_date ON networth_snapshots(snapshot_date);

-- ── Views ───────────────────────────────────────────────────────────────────

-- Income / expenses / net per book (transfers excluded from both sides).
DROP VIEW IF EXISTS v_entity_summary;
CREATE VIEW v_entity_summary AS
SELECT
    e.entity_code                                                             AS entity_code,
    e.display_name                                                            AS entity_name,
    e.kind                                                                    AS kind,
    ROUND(COALESCE(SUM(CASE WHEN t.direction='inflow'  THEN t.amount END),0),2)  AS income,
    ROUND(COALESCE(SUM(CASE WHEN t.direction='outflow' THEN -t.amount END),0),2) AS expenses,
    ROUND(COALESCE(SUM(CASE WHEN t.direction IN ('inflow','outflow') THEN t.amount END),0),2) AS net,
    COUNT(t.txn_id)                                                           AS txn_count
FROM entities e
LEFT JOIN transactions t ON t.entity = e.entity_code
GROUP BY e.entity_code, e.display_name, e.kind;

-- Family net worth over time, with a Personal / Corporate split.
DROP VIEW IF EXISTS v_networth;
CREATE VIEW v_networth AS
SELECT
    snapshot_date,
    ROUND(SUM(CASE WHEN line_type='asset'     THEN value ELSE 0 END), 2)  AS assets,
    ROUND(SUM(CASE WHEN line_type='liability' THEN value ELSE 0 END), 2)  AS liabilities,
    ROUND(SUM(CASE WHEN line_type='asset' THEN value ELSE -value END), 2) AS net_worth,
    ROUND(SUM(CASE WHEN item_kind='Personal'  AND line_type='asset' THEN value
                   WHEN item_kind='Personal'  AND line_type='liability' THEN -value ELSE 0 END), 2) AS personal_nw,
    ROUND(SUM(CASE WHEN item_kind='Corporate' AND line_type='asset' THEN value
                   WHEN item_kind='Corporate' AND line_type='liability' THEN -value ELSE 0 END), 2) AS corporate_nw
FROM networth_snapshots
GROUP BY snapshot_date;

-- Spending split by values alignment (Aligned / Review / Misaligned), outflows only.
DROP VIEW IF EXISTS v_values_alignment;
CREATE VIEW v_values_alignment AS
SELECT
    entity,
    COALESCE(NULLIF(values_tag,''), 'Untagged') AS values_tag,
    ROUND(SUM(-amount), 2) AS total,
    COUNT(*)               AS count
FROM transactions
WHERE direction = 'outflow'
GROUP BY entity, COALESCE(NULLIF(values_tag,''), 'Untagged');
