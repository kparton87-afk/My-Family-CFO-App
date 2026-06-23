# My-Family-CFO-App
App and Dashboard to help track household and business spending, using AI to check for alignment, patterns, make projections and modify behaviours so align with core values. This also tracks assets, liabilities and net worth over time, providing commentary on what is happening over time.

## The app lives in [`cfo-app/`](./cfo-app)

A local-first, full-stack build: SQLite + FastAPI backend, React + Vite dashboard,
RBC PDF-statement ingestion, and an AI "ask" box over your finances. It tracks
three books (Liminal Health & Wellness, Mindful Entrepreneur / Vela, Household),
net worth over time, and whether spending is **aligned with your values**
(Aligned / Review / Misaligned, Need / Want) — loaded from your real exported data.

```bash
cd cfo-app
pip install -r requirements.txt
python db/init_db.py                          # build the database
uvicorn ingestion.api:app --reload --port 8000   # API  → http://localhost:8000
cd web && npm install && npm run dev          # dashboard → http://localhost:5173
```

See [`cfo-app/README.md`](./cfo-app/README.md) and [`cfo-app/CLAUDE.md`](./cfo-app/CLAUDE.md) for details.
