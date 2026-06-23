"""Family CFO API — FastAPI over the SQLite DB.

The web app only ever talks to this layer (never the DB directly), which is what
keeps the eventual swap to hosted Postgres contained.

Run:  uvicorn ingestion.api:app --reload --port 8000
"""
from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("CFO_DB", ROOT / "db" / "cfo.db"))

app = FastAPI(title="Family CFO API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # local-first; tighten when hosted
    allow_methods=["*"],
    allow_headers=["*"],
)


def db() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise HTTPException(503, f"Database not built. Run db/init_db.py (looked at {DB_PATH}).")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def rows(cur) -> list[dict[str, Any]]:
    return [dict(r) for r in cur.fetchall()]


def resolve_entity(conn, entity: Optional[str]) -> Optional[int]:
    """Accept an entity id or 'all'/None. Returns int id or None for all."""
    if entity in (None, "", "all"):
        return None
    if str(entity).isdigit():
        return int(entity)
    row = conn.execute("SELECT id FROM entities WHERE name = ?", (entity,)).fetchone()
    if not row:
        raise HTTPException(404, f"Unknown entity: {entity}")
    return row["id"]


# ── Meta ──────────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    ok = DB_PATH.exists()
    return {"status": "ok" if ok else "no-db", "db": str(DB_PATH), "db_exists": ok}


@app.get("/api/entities")
def entities():
    conn = db()
    try:
        return rows(conn.execute("SELECT id, name, kind, description, currency FROM entities ORDER BY id"))
    finally:
        conn.close()


# ── Section 2: entity summary ─────────────────────────────────────────────────

@app.get("/api/summary")
def summary():
    """Per-book income / expenses / net + current net worth."""
    conn = db()
    try:
        summ = rows(conn.execute("SELECT * FROM v_entity_summary ORDER BY entity_id"))
        nw = {r["entity_id"]: r for r in conn.execute(
            """SELECT entity_id, net_worth FROM v_networth_timeline
               WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM networth)"""
        )}
        for s in summ:
            s["net_worth"] = round(nw.get(s["entity_id"], {"net_worth": 0})["net_worth"], 2) \
                if s["entity_id"] in nw else 0.0
        totals = {
            "income": round(sum(s["income"] for s in summ), 2),
            "expenses": round(sum(s["expenses"] for s in summ), 2),
            "net": round(sum(s["net"] for s in summ), 2),
            "net_worth": round(sum(s["net_worth"] for s in summ), 2),
        }
        return {"books": summ, "totals": totals}
    finally:
        conn.close()


# ── Section 1: net worth timeline ─────────────────────────────────────────────

@app.get("/api/networth")
def networth(entity: Optional[str] = Query(None)):
    conn = db()
    try:
        eid = resolve_entity(conn, entity)
        if eid is None:
            series = rows(conn.execute(
                """SELECT snapshot_date,
                          ROUND(SUM(assets),2)      AS assets,
                          ROUND(SUM(liabilities),2) AS liabilities,
                          ROUND(SUM(net_worth),2)   AS net_worth
                   FROM v_networth_timeline GROUP BY snapshot_date ORDER BY snapshot_date"""))
        else:
            series = rows(conn.execute(
                """SELECT snapshot_date, assets, liabilities, net_worth
                   FROM v_networth_timeline WHERE entity_id = ? ORDER BY snapshot_date""", (eid,)))
        change = None
        if len(series) >= 2:
            first, last = series[0]["net_worth"], series[-1]["net_worth"]
            change = {
                "first": first, "latest": last,
                "abs": round(last - first, 2),
                "pct": round((last - first) / first * 100, 2) if first else None,
            }
        return {"series": series, "change": change}
    finally:
        conn.close()


# ── Section 3: spending by category ───────────────────────────────────────────

@app.get("/api/categories")
def categories(entity: Optional[str] = Query(None),
               start: Optional[str] = Query(None),
               end: Optional[str] = Query(None)):
    conn = db()
    try:
        eid = resolve_entity(conn, entity)
        where = ["amount < 0"]
        params: list[Any] = []
        if eid is not None:
            where.append("entity_id = ?"); params.append(eid)
        if start:
            where.append("txn_date >= ?"); params.append(start)
        if end:
            where.append("txn_date <= ?"); params.append(end)
        clause = " AND ".join(where)
        return rows(conn.execute(
            f"""SELECT category, ROUND(SUM(-amount),2) AS total, COUNT(*) AS count
                FROM transactions WHERE {clause}
                GROUP BY category ORDER BY total DESC""", params))
    finally:
        conn.close()


# ── Section 4: transactions ───────────────────────────────────────────────────

@app.get("/api/transactions")
def transactions(entity: Optional[str] = Query(None),
                 category: Optional[str] = Query(None),
                 q: Optional[str] = Query(None),
                 flagged: Optional[bool] = Query(None),
                 start: Optional[str] = Query(None),
                 end: Optional[str] = Query(None),
                 limit: int = Query(500, le=5000),
                 offset: int = Query(0)):
    conn = db()
    try:
        eid = resolve_entity(conn, entity)
        where: list[str] = []
        params: list[Any] = []
        if eid is not None:
            where.append("t.entity_id = ?"); params.append(eid)
        if category:
            where.append("t.category = ?"); params.append(category)
        if q:
            where.append("(t.description LIKE ? OR t.merchant LIKE ?)")
            params += [f"%{q}%", f"%{q}%"]
        if flagged is not None:
            where.append("t.flagged = ?"); params.append(1 if flagged else 0)
        if start:
            where.append("t.txn_date >= ?"); params.append(start)
        if end:
            where.append("t.txn_date <= ?"); params.append(end)
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        total = conn.execute(
            f"SELECT COUNT(*) FROM transactions t {clause}", params).fetchone()[0]
        data = rows(conn.execute(
            f"""SELECT t.id, t.txn_date, e.name AS entity, t.entity_id, t.description,
                       t.merchant, t.category, t.amount, t.account, t.source, t.flagged
                FROM transactions t JOIN entities e ON e.id = t.entity_id
                {clause}
                ORDER BY t.txn_date DESC, t.id DESC
                LIMIT ? OFFSET ?""", params + [limit, offset]))
        return {"total": total, "limit": limit, "offset": offset, "transactions": data}
    finally:
        conn.close()


# ── Section 5: AI ask box ─────────────────────────────────────────────────────

class AskRequest(BaseModel):
    question: str


def collect_context(conn) -> dict:
    """Compact aggregates the answerer can reason over."""
    return {
        "books": rows(conn.execute("SELECT * FROM v_entity_summary ORDER BY entity_id")),
        "net_worth_latest": rows(conn.execute(
            """SELECT entity_name, net_worth FROM v_networth_timeline
               WHERE snapshot_date=(SELECT MAX(snapshot_date) FROM networth)""")),
        "top_categories": rows(conn.execute(
            """SELECT category, ROUND(SUM(-amount),2) total FROM transactions
               WHERE amount<0 GROUP BY category ORDER BY total DESC LIMIT 15""")),
        "by_book_category": rows(conn.execute(
            """SELECT e.name entity, category, ROUND(SUM(-amount),2) total
               FROM transactions t JOIN entities e ON e.id=t.entity_id
               WHERE amount<0 GROUP BY e.name, category ORDER BY total DESC LIMIT 40""")),
    }


def rule_based_answer(question: str, ctx: dict) -> dict:
    """Deterministic fallback when no ANTHROPIC_API_KEY is set."""
    qll = question.lower()

    def fmt(n): return f"${n:,.2f}"

    # net worth
    if "net worth" in qll or "networth" in qll:
        total = sum(r["net_worth"] for r in ctx["net_worth_latest"])
        lines = [f"- {r['entity_name']}: {fmt(r['net_worth'])}" for r in ctx["net_worth_latest"]]
        return {"answer": f"Consolidated net worth is {fmt(total)}.\n" + "\n".join(lines),
                "table": ctx["net_worth_latest"]}

    # category spend, optionally per book
    book = next((b["entity_name"] for b in ctx["books"]
                 if b["entity_name"].lower().split()[0] in qll), None)
    cat = next((c["category"] for c in ctx["top_categories"]
                if c["category"].lower().split("/")[0] in qll), None)
    if cat:
        if book:
            match = [r for r in ctx["by_book_category"]
                     if r["entity"] == book and r["category"] == cat]
            tot = sum(r["total"] for r in match)
            return {"answer": f"{book} spent {fmt(tot)} on {cat}.", "table": match}
        tot = next((c["total"] for c in ctx["top_categories"] if c["category"] == cat), 0)
        return {"answer": f"Total {cat} spending across all books is {fmt(tot)}.",
                "table": [r for r in ctx["by_book_category"] if r["category"] == cat]}

    # income / expenses for a book
    if book and ("income" in qll or "revenue" in qll or "expense" in qll or "spend" in qll or "net" in qll):
        b = next(x for x in ctx["books"] if x["entity_name"] == book)
        return {"answer": f"{book}: income {fmt(b['income'])}, expenses {fmt(b['expenses'])}, "
                          f"net {fmt(b['net'])}.", "table": [b]}

    # biggest category
    if "biggest" in qll or "most" in qll or "top" in qll:
        top = ctx["top_categories"][:5]
        return {"answer": "Top spending categories: " +
                ", ".join(f"{c['category']} ({fmt(c['total'])})" for c in top),
                "table": top}

    # default overview
    total_net = sum(b["net"] for b in ctx["books"])
    return {"answer": "I can answer questions about net worth, income/expenses per book, "
                      "and category spending. Overview: net across all books is "
                      f"{fmt(total_net)}.", "table": ctx["books"]}


@app.post("/api/ask")
def ask(req: AskRequest):
    conn = db()
    try:
        ctx = collect_context(conn)
    finally:
        conn.close()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        out = rule_based_answer(req.question, ctx)
        out["mode"] = "rule-based"
        return out

    try:
        import anthropic
        import json
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-opus-4-8",
            max_tokens=700,
            system=(
                "You are the analyst for a family-office finance dashboard. Answer the user's "
                "question using ONLY the JSON aggregates provided. Amounts are CAD. Be concise, "
                "lead with the number, and never invent figures not present in the data."
            ),
            messages=[{
                "role": "user",
                "content": f"Data:\n{json.dumps(ctx, indent=2)}\n\nQuestion: {req.question}",
            }],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        return {"answer": text.strip(), "table": None, "mode": "claude"}
    except Exception as e:  # graceful fallback on any API error
        out = rule_based_answer(req.question, ctx)
        out["mode"] = f"rule-based (claude unavailable: {type(e).__name__})"
        return out
