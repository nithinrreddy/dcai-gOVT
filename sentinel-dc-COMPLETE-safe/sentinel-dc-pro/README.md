# 🛡️ SENTINEL DC — AI Operational Intelligence Platform
### xAI Grok-3 · RAG (ChromaDB) · opendata.dc.gov · FBI UCR · Python FastAPI

---

## QUICK START

```bash
# 1. Clone / unzip
cd sentinel-dc-pro

# 2. Automated setup
bash setup.sh

# 3. Run
source venv/bin/activate
python run.py

# 4. Open browser
http://localhost:8000
```

---

## COMPLETE SYSTEM ARCHITECTURE

```
┌──────────────────────────────────────────────────────────────────────┐
│                        DATA SOURCES (LIVE)                           │
│                                                                      │
│  opendata.dc.gov ArcGIS REST APIs:                                  │
│  ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐       │
│  │ Crime Incidents │ │ 311 Service Reqs│ │ Police Sectors  │       │
│  │ 2025 / 2024     │ │ 2024            │ │ MPD PSA Dataset │       │
│  │ (MPD ASAP DB)   │ │ (Unified Comms) │ │ police-sectors  │       │
│  └────────┬────────┘ └────────┬────────┘ └────────┬────────┘       │
│           │                   │                    │                 │
│  FBI UCR API:                 │                    │                 │
│  ┌─────────────────┐          │                    │                 │
│  │ cde.ucr.cjis.gov│          │                    │                 │
│  │ National crime  │          │                    │                 │
│  │ trends 2019-23  │          │                    │                 │
│  └────────┬────────┘          │                    │                 │
└───────────┼───────────────────┼────────────────────┼─────────────────┘
            │                   │                    │
            └───────────────────┴────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│                  PYTHON BACKEND (FastAPI)                             │
│                  backend/main.py                                      │
│                                                                      │
│  backend/data_fetcher.py                                             │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │ async fetch_crime_incidents()  → tries 2025, 2024, 30-day     │ │
│  │ async fetch_311()              → 311 service requests          │ │
│  │ async fetch_police_sectors()   → PSA boundary data             │ │
│  │ async fetch_ucr_national_context() → FBI UCR trends            │ │
│  │ aggregate_crime(records)       → ward/offense/shift breakdowns │ │
│  └────────────────────────────────────────────────────────────────┘ │
│                                │                                     │
│                                ▼                                     │
│  rag/rag_engine.py  ─────────────────────────────────────────────── │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │ ChromaDB (persistent vector store)                             │ │
│  │ Embedding model: sentence-transformers/all-MiniLM-L6-v2       │ │
│  │   (runs locally, no API needed for embeddings)                 │ │
│  │                                                                │ │
│  │ Static knowledge docs (8 documents):                          │ │
│  │   - DC ward geography & demographics                          │ │
│  │   - MPD district/sector structure                             │ │
│  │   - UCR offense definitions                                   │ │
│  │   - Shift patterns & peak hours                               │ │
│  │   - Known crime hotspots                                      │ │
│  │   - Deployment recommendations framework                      │ │
│  │   - National UCR context                                      │ │
│  │   - Bias & fairness policy                                    │ │
│  │                                                                │ │
│  │ Live ingested docs (refreshed on each data load):             │ │
│  │   - crime_summary_{year}: ward/offense/shift aggregates       │ │
│  │   - 311_summary: service request categories                   │ │
│  │   - ucr_national: FBI UCR trend data                          │ │
│  │                                                                │ │
│  │ retrieve(query, n=4) → returns top-n relevant chunks          │ │
│  └────────────────────────────────────────────────────────────────┘ │
│                                │                                     │
│                                ▼                                     │
│  backend/llm_service.py ─────────────────────────────────────────── │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │ xAI Grok-3 via OpenAI-compatible API (api.x.ai/v1)            │ │
│  │                                                                │ │
│  │ async generate(prompt, context) → single completion           │ │
│  │ async stream_generate(prompt, context) → SSE token stream     │ │
│  │                                                                │ │
│  │ Prompt builders:                                               │ │
│  │   build_command_insight_prompt(agg)                           │ │
│  │   build_briefing_prompt(agg, shift, district, focus)          │ │
│  │   build_sector_analysis_prompt(agg, sector_count)             │ │
│  │   build_query_prompt(question, agg)                           │ │
│  └────────────────────────────────────────────────────────────────┘ │
│                                │                                     │
│  FastAPI Routes:                                                     │
│  GET  /                        → serves frontend HTML               │
│  GET  /api/status              → system status + model info         │
│  GET  /api/crime               → aggregated crime data + coords     │
│  GET  /api/sectors             → police sectors/PSAs                │
│  GET  /api/311                 → 311 aggregates                     │
│  GET  /api/ucr                 → FBI UCR national data              │
│  GET  /api/recent-incidents    → last N incidents                   │
│  POST /api/refresh             → force re-fetch all data            │
│  GET  /api/ai/command-insight  → AI dashboard analysis              │
│  POST /api/ai/briefing         → full shift briefing (sync)         │
│  POST /api/ai/briefing/stream  → full shift briefing (SSE stream)   │
│  GET  /api/ai/sector-analysis  → sector deployment guidance         │
│  POST /api/ai/query            → free-form Q&A                      │
└──────────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────────┐
│                   BROWSER FRONTEND (Jinja2 template)                  │
│                   frontend/templates/index.html                       │
│                                                                      │
│  7 TABS:                                                             │
│  ① Command Center  — metrics, ward bars, recent incidents, charts   │
│  ② Live Map        — Leaflet.js with incident markers + ward labels │
│  ③ AI Shift Briefing — streaming Grok-3 briefing generator          │
│  ④ Police Sectors  — PSA table + district risk chart + AI analysis  │
│  ⑤ Gov Dashboard   — trend chart, funnel, ward policy analytics     │
│  ⑥ UCR National Data — FBI crime trends, DC vs national context     │
│  ⑦ Ask AI          — free-form Q&A powered by Grok-3 + RAG          │
└──────────────────────────────────────────────────────────────────────┘
```

---

## RAG PIPELINE EXPLAINED

**What is RAG here?**
Instead of relying solely on Grok's training data, every AI prompt is augmented with retrieved knowledge chunks from ChromaDB. This means:

1. When you ask "What deployment actions for Ward 8?" — the system retrieves chunks about Ward 8 geography, DC crime hotspots, and the live crime summary for Ward 8
2. Those chunks are injected into the Grok-3 prompt as context
3. Grok answers using both its training AND the real-time DC data

**Embedding model:** `all-MiniLM-L6-v2` from sentence-transformers. Runs 100% locally — no API key needed for embeddings. Fast (30ms per query), accurate for police/crime domain text.

**Vector store:** ChromaDB persistent store at `./rag/chroma_db`. Survives restarts. Re-ingests live data on every refresh.

---

## FILE STRUCTURE

```
sentinel-dc-pro/
├── run.py                    ← Start the app (one command)
├── setup.sh                  ← Automated setup
├── requirements.txt          ← Python dependencies
├── .env                      ← API keys & config (xAI key pre-filled)
├── README.md                 ← This file
│
├── backend/
│   ├── __init__.py
│   ├── main.py               ← FastAPI server + all routes + startup
│   ├── data_fetcher.py       ← DC Open Data + UCR API fetchers
│   └── llm_service.py        ← xAI Grok client + prompt builders
│
├── rag/
│   ├── __init__.py
│   └── rag_engine.py         ← ChromaDB + sentence-transformers RAG
│
├── frontend/
│   ├── templates/
│   │   └── index.html        ← Complete single-page frontend
│   └── static/               ← (reserved for additional assets)
│
└── data/                     ← (reserved for cached data exports)
```

---

## API KEYS & CONFIGURATION

The `.env` file is pre-configured with:
- **xAI API key** — your key is already in `.env`
- **Model** — `grok-3-latest`
- **All DC Open Data endpoints** — pre-configured
- **FBI UCR endpoint** — pre-configured (no key required for public data)

---

## THE PITCH IN ONE SENTENCE

> *"Sentinel DC turns raw DC government data into real-time operational intelligence — Grok-3 reads live crime incidents from opendata.dc.gov, reasons over a RAG knowledge base of DC geography and FBI UCR context, and tells your shift commander exactly where to be and why."*
