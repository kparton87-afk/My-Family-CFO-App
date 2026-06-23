"""Family CFO API — FastAPI over the SQLite DB.

The web app only ever talks to this layer (never the DB directly), which is what
keeps the eventual swap to hosted Postgres contained.

Run:  uvicorn ingestion.api:app --reload --port 8000
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("CFO_DB", ROOT / "data" / "cfo.db"))

app = FastAPI(title="Family CFO API", version="2.1")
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


def resolve_entity(conn, entity: Optional[str]) -> Optional[str]:
    """Accept an entity_code or display name or 'all'/None. Returns code or None."""
    if entity in (None, "", "all"):
        return None
    row = conn.execute(
        "SELECT entity_code FROM entities WHERE entity_code = ? OR display_name = ?",
        (entity, entity)).fetchone()
    if not row:
        raise HTTPException(404, f"Unknown entity: {entity}")
    return row["entity_code"]


# "Needs review" is derived from the data, not a stored flag.
REVIEW_EXPR = "(CASE WHEN t.values_tag = 'Review' OR t.category = 'Uncategorized' THEN 1 ELSE 0 END)"


# ── Meta ──────────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    ok = DB_PATH.exists()
    return {"status": "ok" if ok else "no-db", "db": str(DB_PATH), "db_exists": ok}


@app.get("/api/entities")
def entities():
    conn = db()
    try:
        return rows(conn.execute(
            "SELECT entity_code, display_name, kind FROM entities ORDER BY entity_code"))
    finally:
        conn.close()


# ── Section 2: entity summary ─────────────────────────────────────────────────

@app.get("/api/summary")
def summary():
    """Per-book income / expenses / net, plus family net worth + date range."""
    conn = db()
    try:
        books = rows(conn.execute(
            "SELECT * FROM v_entity_summary ORDER BY entity_code"))
        align = {}
        for r in conn.execute(
            """SELECT entity, COALESCE(NULLIF(values_tag,''),'Untagged') tag,
                      ROUND(SUM(-amount),2) total FROM transactions
               WHERE direction='outflow' GROUP BY entity, tag"""):
            align.setdefault(r["entity"], {})[r["tag"]] = r["total"]
        for b in books:
            b["alignment"] = align.get(b["entity_code"], {})

        nw = conn.execute(
            """SELECT net_worth, assets, liabilities FROM v_networth
               WHERE snapshot_date=(SELECT MAX(snapshot_date) FROM networth_snapshots)""").fetchone()
        rng = conn.execute(
            "SELECT MIN(date) a, MAX(date) b FROM transactions").fetchone()
        totals = {
            "income": round(sum(b["income"] for b in books), 2),
            "expenses": round(sum(b["expenses"] for b in books), 2),
            "net": round(sum(b["net"] for b in books), 2),
            "net_worth": round(nw["net_worth"], 2) if nw else 0.0,
            "assets": round(nw["assets"], 2) if nw else 0.0,
            "liabilities": round(nw["liabilities"], 2) if nw else 0.0,
            "period_start": rng["a"], "period_end": rng["b"],
        }
        return {"books": books, "totals": totals}
    finally:
        conn.close()


# ── Section 1: net worth timeline (family-level, Corporate vs Personal) ────────

@app.get("/api/networth")
def networth(view: str = Query("all")):
    conn = db()
    try:
        series = rows(conn.execute(
            """SELECT snapshot_date, assets, liabilities, net_worth,
                      personal_nw, corporate_nw
               FROM v_networth ORDER BY snapshot_date"""))
        key = {"personal": "personal_nw", "corporate": "corporate_nw"}.get(view, "net_worth")
        for s in series:
            s["value"] = s[key]
        change = None
        if len(series) >= 2:
            first, last = series[0]["value"], series[-1]["value"]
            change = {"first": first, "latest": last, "abs": round(last - first, 2),
                      "pct": round((last - first) / first * 100, 2) if first else None}
        latest = conn.execute("SELECT MAX(snapshot_date) m FROM networth_snapshots").fetchone()["m"]
        holdings = rows(conn.execute(
            """SELECT line_type, owner, item, item_kind, value FROM networth_snapshots
               WHERE snapshot_date=? ORDER BY line_type DESC, value DESC""", (latest,)))
        return {"series": series, "change": change, "view": view,
                "latest_date": latest, "holdings": holdings}
    finally:
        conn.close()


# ── Section 3: spending by category ───────────────────────────────────────────

@app.get("/api/categories")
def categories(entity: Optional[str] = Query(None)):
    conn = db()
    try:
        code = resolve_entity(conn, entity)
        where = ["direction='outflow'"]
        params: list[Any] = []
        if code:
            where.append("entity = ?"); params.append(code)
        clause = " AND ".join(where)
        return rows(conn.execute(
            f"""SELECT category, ROUND(SUM(-amount),2) AS total, COUNT(*) AS count
                FROM transactions WHERE {clause}
                GROUP BY category ORDER BY total DESC""", params))
    finally:
        conn.close()


# ── Values alignment + Need/Want ──────────────────────────────────────────────

@app.get("/api/alignment")
def alignment(entity: Optional[str] = Query(None)):
    conn = db()
    try:
        code = resolve_entity(conn, entity)
        base = "FROM transactions WHERE direction='outflow'"
        params: list[Any] = []
        if code:
            base += " AND entity = ?"; params.append(code)
        values = rows(conn.execute(
            f"""SELECT COALESCE(NULLIF(values_tag,''),'Untagged') AS values_tag,
                       ROUND(SUM(-amount),2) total, COUNT(*) count
                {base} GROUP BY values_tag ORDER BY total DESC""", params))
        needwant = rows(conn.execute(
            f"""SELECT COALESCE(NULLIF(essential,''),'n/a') AS essential,
                       ROUND(SUM(-amount),2) total, COUNT(*) count
                {base} GROUP BY essential ORDER BY total DESC""", params))
        flagged = rows(conn.execute(
            f"""SELECT txn_id, date AS txn_date, entity, merchant, category, subcategory,
                       ROUND(-amount,2) amount, values_tag, notes
                {base} AND values_tag IN ('Misaligned','Review')
                ORDER BY -amount DESC LIMIT 25""", params))
        return {"by_values": values, "by_need_want": needwant, "flagged": flagged}
    finally:
        conn.close()


# ── Section 4: transactions ───────────────────────────────────────────────────

@app.get("/api/transactions")
def transactions(entity: Optional[str] = Query(None),
                 category: Optional[str] = Query(None),
                 values_tag: Optional[str] = Query(None),
                 essential: Optional[str] = Query(None),
                 q: Optional[str] = Query(None),
                 flagged: Optional[bool] = Query(None),
                 limit: int = Query(1000, le=5000),
                 offset: int = Query(0)):
    conn = db()
    try:
        code = resolve_entity(conn, entity)
        where: list[str] = []
        params: list[Any] = []
        if code:
            where.append("t.entity = ?"); params.append(code)
        if category:
            where.append("t.category = ?"); params.append(category)
        if values_tag:
            where.append("t.values_tag = ?"); params.append(values_tag)
        if essential:
            where.append("t.essential = ?"); params.append(essential)
        if q:
            where.append("(t.description_raw LIKE ? OR t.merchant LIKE ?)")
            params += [f"%{q}%", f"%{q}%"]
        if flagged is not None:
            where.append(f"{REVIEW_EXPR} = ?"); params.append(1 if flagged else 0)
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        total = conn.execute(
            f"SELECT COUNT(*) FROM transactions t {clause}", params).fetchone()[0]
        data = rows(conn.execute(
            f"""SELECT t.txn_id, t.date AS txn_date, e.display_name AS entity_name, t.entity,
                       t.account, t.description_raw, t.merchant, t.category, t.subcategory,
                       t.amount, t.direction, t.values_tag, t.essential, t.recurring,
                       t.tax_relevant, t.notes, t.source_file, {REVIEW_EXPR} AS flagged
                FROM transactions t JOIN entities e ON e.entity_code = t.entity
                {clause}
                ORDER BY t.date DESC, t.txn_id DESC
                LIMIT ? OFFSET ?""", params + [limit, offset]))
        return {"total": total, "limit": limit, "offset": offset, "transactions": data}
    finally:
        conn.close()


# ── Section 5: AI ask box ─────────────────────────────────────────────────────

class AskRequest(BaseModel):
    question: str


def collect_context(conn) -> dict:
    return {
        "period": dict(conn.execute(
            "SELECT MIN(date) start, MAX(date) end FROM transactions").fetchone()),
        "books": rows(conn.execute("SELECT * FROM v_entity_summary ORDER BY entity_code")),
        "net_worth_timeline": rows(conn.execute(
            "SELECT snapshot_date, assets, liabilities, net_worth FROM v_networth ORDER BY snapshot_date")),
        "values_alignment": rows(conn.execute(
            """SELECT COALESCE(NULLIF(values_tag,''),'Untagged') values_tag,
                      ROUND(SUM(-amount),2) total, COUNT(*) count FROM transactions
               WHERE direction='outflow' GROUP BY values_tag ORDER BY total DESC""")),
        "need_want": rows(conn.execute(
            """SELECT COALESCE(NULLIF(essential,''),'n/a') essential,
                      ROUND(SUM(-amount),2) total FROM transactions
               WHERE direction='outflow' GROUP BY essential""")),
        "top_categories": rows(conn.execute(
            """SELECT category, ROUND(SUM(-amount),2) total FROM transactions
               WHERE direction='outflow' GROUP BY category ORDER BY total DESC LIMIT 15""")),
        "by_book_category": rows(conn.execute(
            """SELECT e.display_name entity, category, ROUND(SUM(-amount),2) total
               FROM transactions t JOIN entities e ON e.entity_code=t.entity
               WHERE direction='outflow' GROUP BY e.display_name, category
               ORDER BY total DESC LIMIT 50""")),
        "misaligned": rows(conn.execute(
            """SELECT merchant, category, ROUND(-amount,2) amount, notes FROM transactions
               WHERE values_tag='Misaligned' ORDER BY -amount DESC""")),
    }


def rule_based_answer(question: str, ctx: dict) -> dict:
    qll = question.lower()

    def fmt(n): return f"${n:,.2f}"

    if "net worth" in qll or "networth" in qll:
        last = ctx["net_worth_timeline"][-1]
        first = ctx["net_worth_timeline"][0]
        delta = round(last["net_worth"] - first["net_worth"], 2)
        return {"answer": f"Family net worth is {fmt(last['net_worth'])} as of "
                          f"{last['snapshot_date']} (assets {fmt(last['assets'])} − liabilities "
                          f"{fmt(last['liabilities'])}). That's {fmt(delta)} since {first['snapshot_date']}.",
                "table": ctx["net_worth_timeline"]}

    if "misalign" in qll or "waste" in qll or "avoid" in qll:
        tot = sum(m["amount"] for m in ctx["misaligned"])
        return {"answer": f"Misaligned spending totals {fmt(tot)} across "
                          f"{len(ctx['misaligned'])} items — e.g. "
                          + ", ".join(f"{m['merchant']} ({fmt(m['amount'])})" for m in ctx["misaligned"][:5]),
                "table": ctx["misaligned"]}

    if "align" in qll or "values" in qll:
        return {"answer": "Spending by values alignment: " +
                ", ".join(f"{v['values_tag']} {fmt(v['total'])}" for v in ctx["values_alignment"]),
                "table": ctx["values_alignment"]}

    if "need" in qll or "want" in qll or "essential" in qll:
        return {"answer": "Need vs Want (outflows): " +
                ", ".join(f"{n['essential']} {fmt(n['total'])}" for n in ctx["need_want"]),
                "table": ctx["need_want"]}

    book = next((b["entity_name"] for b in ctx["books"]
                 if b["entity_name"].lower().split()[0] in qll), None)
    cat = next((c["category"] for c in ctx["top_categories"]
                if c["category"].lower().split("/")[0].split("&")[0].strip() in qll), None)
    if cat:
        if book:
            match = [r for r in ctx["by_book_category"]
                     if r["entity"] == book and r["category"] == cat]
            tot = sum(r["total"] for r in match)
            return {"answer": f"{book} spent {fmt(tot)} on {cat}.", "table": match}
        tot = next((c["total"] for c in ctx["top_categories"] if c["category"] == cat), 0)
        return {"answer": f"Total {cat} spending across all books is {fmt(tot)}.",
                "table": [r for r in ctx["by_book_category"] if r["category"] == cat]}

    if book:
        b = next(x for x in ctx["books"] if x["entity_name"] == book)
        return {"answer": f"{book}: income {fmt(b['income'])}, expenses {fmt(b['expenses'])}, "
                          f"net {fmt(b['net'])} over {ctx['period']['start']}–{ctx['period']['end']}.",
                "table": [b]}

    if "biggest" in qll or "most" in qll or "top" in qll:
        top = ctx["top_categories"][:5]
        return {"answer": "Top spending categories: " +
                ", ".join(f"{c['category']} ({fmt(c['total'])})" for c in top), "table": top}

    total_net = sum(b["net"] for b in ctx["books"])
    return {"answer": "Ask me about net worth, spending by book/category, values alignment "
                      "(Aligned/Review/Misaligned), or Need vs Want. Quick read: combined net "
                      f"across books is {fmt(total_net)} for {ctx['period']['start']}–{ctx['period']['end']}.",
            "table": ctx["books"]}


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
        import json
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-opus-4-8",
            max_tokens=800,
            system=(
                "You are the analyst for a family-office finance dashboard tracking three books "
                "(Liminal Health & Wellness, Mindful Entrepreneur / Vela, Household). Answer using "
                "ONLY the JSON aggregates provided. Amounts are CAD. The data is tagged with a values "
                "alignment (Aligned/Review/Misaligned) and Need/Want — use these when the user asks "
                "about values, alignment, or behaviour change. Be concise, lead with the number, and "
                "never invent figures not present in the data."
            ),
            messages=[{"role": "user",
                       "content": f"Data:\n{json.dumps(ctx, indent=2, default=str)}\n\nQuestion: {req.question}"}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        return {"answer": text.strip(), "table": None, "mode": "claude"}
    except Exception as e:
        out = rule_based_answer(req.question, ctx)
        out["mode"] = f"rule-based (claude unavailable: {type(e).__name__})"
        return out
