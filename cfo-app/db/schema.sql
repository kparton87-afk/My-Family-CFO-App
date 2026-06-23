-- Family CFO — SQLite schema (4 tables + 2 views)
-- Money stored as REAL dollars, rounded to 2dp. Dates ISO YYYY-MM-DD.

PRAGMA foreign_keys = ON;

-- ── Tables ──────────────────────────────────────────────────────────────────

DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS networth;
DROP TABLE IF EXISTS merchant_rules;
DROP TABLE IF EXISTS entities;

CREATE TABLE entities (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    kind        TEXT NOT NULL CHECK (kind IN ('business', 'household')),
    description TEXT,
    currency    TEXT NOT NULL DEFAULT 'CAD'
);

CREATE TABLE transactions (
    id          INTEGER PRIMARY KEY,
    entity_id   INTEGER NOT NULL REFERENCES entities(id),
    txn_date    TEXT NOT NULL,                 -- YYYY-MM-DD
    description TEXT NOT NULL,
    merchant    TEXT,
    category    TEXT NOT NULL DEFAULT 'Uncategorized',
    amount      REAL NOT NULL,                 -- signed: + income, - expense
    account     TEXT,                          -- e.g. 'RBC Chequing', 'RBC Visa'
    source      TEXT,                          -- statement file it came from
    flagged     INTEGER NOT NULL DEFAULT 0     -- 1 = needs review / unreconciled
);

CREATE INDEX idx_txn_entity ON transactions(entity_id);
CREATE INDEX idx_txn_date   ON transactions(txn_date);
CREATE INDEX idx_txn_cat    ON transactions(category);

CREATE TABLE merchant_rules (
    id          INTEGER PRIMARY KEY,
    pattern     TEXT NOT NULL,                 -- substring/regex matched on description
    merchant    TEXT NOT NULL,                 -- normalized merchant name
    category    TEXT NOT NULL,
    entity_hint TEXT                           -- optional book name hint
);

CREATE TABLE networth (
    id           INTEGER PRIMARY KEY,
    entity_id    INTEGER NOT NULL REFERENCES entities(id),
    snapshot_date TEXT NOT NULL,               -- YYYY-MM-DD (month end)
    account_name TEXT NOT NULL,
    account_type TEXT NOT NULL CHECK (account_type IN ('asset', 'liability')),
    balance      REAL NOT NULL                 -- always stored positive
);

CREATE INDEX idx_nw_entity ON networth(entity_id);
CREATE INDEX idx_nw_date   ON networth(snapshot_date);

-- ── Views ───────────────────────────────────────────────────────────────────

-- Income / expense / net per book.
DROP VIEW IF EXISTS v_entity_summary;
CREATE VIEW v_entity_summary AS
SELECT
    e.id                                              AS entity_id,
    e.name                                            AS entity_name,
    e.kind                                            AS kind,
    ROUND(COALESCE(SUM(CASE WHEN t.amount > 0 THEN t.amount END), 0), 2) AS income,
    ROUND(COALESCE(SUM(CASE WHEN t.amount < 0 THEN -t.amount END), 0), 2) AS expenses,
    ROUND(COALESCE(SUM(t.amount), 0), 2)              AS net,
    COUNT(t.id)                                       AS txn_count
FROM entities e
LEFT JOIN transactions t ON t.entity_id = e.id
GROUP BY e.id, e.name, e.kind;

-- Net worth (assets − liabilities) per book per snapshot date.
DROP VIEW IF EXISTS v_networth_timeline;
CREATE VIEW v_networth_timeline AS
SELECT
    n.entity_id                                       AS entity_id,
    e.name                                            AS entity_name,
    n.snapshot_date                                   AS snapshot_date,
    ROUND(SUM(CASE WHEN n.account_type = 'asset'     THEN n.balance ELSE 0 END), 2) AS assets,
    ROUND(SUM(CASE WHEN n.account_type = 'liability' THEN n.balance ELSE 0 END), 2) AS liabilities,
    ROUND(SUM(CASE WHEN n.account_type = 'asset' THEN n.balance ELSE -n.balance END), 2) AS net_worth
FROM networth n
JOIN entities e ON e.id = n.entity_id
GROUP BY n.entity_id, e.name, n.snapshot_date;
