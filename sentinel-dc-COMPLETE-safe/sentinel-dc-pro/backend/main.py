"""
sentinel_dc_pro/backend/main.py
FastAPI server for Sentinel DC.
Run: python run.py
"""

import os, sys, json, logging, asyncio
from pathlib import Path
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from backend.data_fetcher import (
    fetch_crime_incidents, fetch_311, fetch_police_sectors,
    fetch_ucr_national_context, aggregate_crime, aggregate_311,
)
from backend.llm_service import (
    generate, stream_generate,
    build_command_insight_prompt, build_briefing_prompt,
    build_sector_analysis_prompt, build_query_prompt,
    XAI_MODEL,
)
from rag.rag_engine import rag_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("sentinel.main")

# ── In-memory cache ──────────────────────────────────────────────────────
_cache = {
    "crime": None, "crime_agg": None, "data_311": None,
    "agg_311": None, "sectors": None, "ucr": None,
    "year": None, "last_refresh": None,
}


async def load_all_data():
    log.info("Loading all data sources...")
    crime_result, data_311, sectors, ucr = await asyncio.gather(
        fetch_crime_incidents(limit=2000),
        fetch_311(limit=500),
        fetch_police_sectors(),
        fetch_ucr_national_context(),
    )
    _cache["crime"]        = crime_result["data"]
    _cache["year"]         = crime_result["year"]
    _cache["crime_agg"]    = aggregate_crime(crime_result["data"])
    _cache["data_311"]     = data_311
    _cache["agg_311"]      = aggregate_311(data_311)
    _cache["sectors"]      = sectors
    _cache["ucr"]          = ucr
    _cache["last_refresh"] = datetime.now().isoformat()
    log.info(f"Data loaded: {len(_cache['crime'])} incidents, {len(data_311)} 311, {len(sectors)} sectors")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Sentinel DC starting up...")
    await load_all_data()
    log.info("Sentinel DC ready ✓  →  http://localhost:8000")
    asyncio.create_task(_init_rag_background())
    yield
    log.info("Sentinel DC shutting down")


async def _init_rag_background():
    await asyncio.sleep(3)
    log.info("RAG: Starting background init...")
    try:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, rag_engine.initialize)
        log.info("RAG: Initialized ✓")
        if _cache.get("crime_agg"):
            rag_engine.ingest_crime_summary(_cache["crime_agg"], _cache["year"])
        if _cache.get("agg_311") and _cache["agg_311"].get("total", 0) > 0:
            rag_engine.ingest_311_summary(_cache["agg_311"])
        if _cache.get("ucr"):
            rag_engine.ingest_ucr_context(_cache["ucr"])
        log.info("RAG: Knowledge base populated ✓")
    except Exception as e:
        log.warning(f"RAG background init failed (app works without it): {e}")


# ── App ──────────────────────────────────────────────────────────────────
app = FastAPI(title="Sentinel DC", version="1.0.0", lifespan=lifespan)

FRONTEND = ROOT / "frontend"
STATIC   = FRONTEND / "static"
TMPL_DIR = FRONTEND / "templates"

if STATIC.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

templates = Jinja2Templates(directory=str(TMPL_DIR))


# ── HTML ─────────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


# ── Data API ─────────────────────────────────────────────────────────────
@app.get("/api/status")
async def status():
    agg = _cache.get("crime_agg") or {}
    return {
        "status":        "live" if _cache["year"] not in (None, "demo") else "demo",
        "data_year":     _cache["year"],
        "incident_count": agg.get("total", 0),
        "sectors_count": len(_cache.get("sectors") or []),
        "data_311_count": len(_cache.get("data_311") or []),
        "rag_ready":     rag_engine._initialized,
        "last_refresh":  _cache["last_refresh"],
        "model":         XAI_MODEL,
    }


@app.get("/api/crime")
async def get_crime():
    agg = _cache.get("crime_agg")
    if not agg:
        raise HTTPException(503, "Data not loaded yet")
    return {"year": _cache["year"], "aggregates": agg, "coords": agg.get("coords", [])}


@app.get("/api/sectors")
async def get_sectors():
    return {"sectors": _cache.get("sectors") or [], "count": len(_cache.get("sectors") or [])}


@app.get("/api/311")
async def get_311():
    return {"aggregates": _cache.get("agg_311") or {}, "count": len(_cache.get("data_311") or [])}


@app.get("/api/ucr")
async def get_ucr():
    return _cache.get("ucr") or {}


@app.get("/api/recent-incidents")
async def recent_incidents(limit: int = 20):
    return {"incidents": (_cache.get("crime") or [])[:limit]}


@app.post("/api/refresh")
async def refresh_data():
    await load_all_data()
    return {"ok": True, "incident_count": (_cache.get("crime_agg") or {}).get("total", 0)}


# ── AI API ───────────────────────────────────────────────────────────────
@app.get("/api/ai/command-insight")
async def command_insight():
    agg = _cache.get("crime_agg")
    if not agg:
        raise HTTPException(503, "Data not loaded")
    prompt  = build_command_insight_prompt(agg)
    context = rag_engine.get_context_for_prompt("DC crime operational deployment ward offense")
    try:
        text  = await generate(prompt, context=context, max_tokens=500, temperature=0.3)
        lines = [l for l in text.strip().split("\n") if l.strip()]
        insight = " ".join(l for l in lines if not (l.strip() and l.strip()[0].isdigit()))
        recs    = [l.lstrip("0123456789.) ").strip() for l in lines if l.strip() and l.strip()[0].isdigit()]
        return {"insight": insight, "recommendations": recs[:3], "raw": text}
    except Exception as e:
        tw = agg.get("top_ward",    ["?", 0])
        to = agg.get("top_offense", ["?", 0])
        ts = agg.get("top_shift",   ["?", 0])
        return {
            "insight": f"Ward {tw[0]} carries {tw[1]} incidents — highest in dataset. {to[0]} is the dominant offense type.",
            "recommendations": [
                f"Increase patrol in Ward {tw[0]} during {str(ts[0]).lower()} hours",
                "Deploy anti-theft resources along transit and commercial corridors",
                "Monitor 311 spikes as community stress leading indicators",
            ],
            "raw": str(e),
        }


class BriefingRequest(BaseModel):
    shift:    str = "Evening (2PM–10PM)"
    district: str = "All Districts"
    focus:    str = "All Offenses"


@app.post("/api/ai/briefing")
async def generate_briefing(req: BriefingRequest):
    agg = _cache.get("crime_agg")
    if not agg:
        raise HTTPException(503, "Data not loaded")
    prompt  = build_briefing_prompt(agg, req.shift, req.district, req.focus, _cache["year"])
    context = rag_engine.get_context_for_prompt(f"DC MPD shift briefing {req.shift} {req.district}")
    try:
        text = await generate(prompt, context=context, max_tokens=1400, temperature=0.25)
        return {"briefing": text, "model": XAI_MODEL}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/ai/briefing/stream")
async def stream_briefing(req: BriefingRequest):
    agg = _cache.get("crime_agg")
    if not agg:
        raise HTTPException(503, "Data not loaded")
    prompt  = build_briefing_prompt(agg, req.shift, req.district, req.focus, _cache["year"])
    context = rag_engine.get_context_for_prompt(f"DC MPD {req.shift} briefing deployment")

    async def event_stream():
        async for chunk in stream_generate(prompt, context=context, max_tokens=1400):
            yield f"data: {json.dumps({'chunk': chunk})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/ai/sector-analysis")
async def sector_analysis():
    agg     = _cache.get("crime_agg")
    sectors = _cache.get("sectors") or []
    if not agg:
        raise HTTPException(503, "Data not loaded")
    prompt  = build_sector_analysis_prompt(agg, len(sectors))
    context = rag_engine.get_context_for_prompt("DC police districts sectors PSA deployment")
    try:
        text = await generate(prompt, context=context, max_tokens=400, temperature=0.3)
        return {"analysis": text}
    except Exception as e:
        return {"analysis": f"Based on {agg['total']} incidents, reinforce highest-load districts. Error: {e}"}


class QueryRequest(BaseModel):
    question: str


@app.post("/api/ai/query")
async def query(req: QueryRequest):
    agg = _cache.get("crime_agg")
    if not agg:
        raise HTTPException(503, "Data not loaded")
    prompt  = build_query_prompt(req.question, agg)
    context = rag_engine.get_context_for_prompt(req.question)
    try:
        text = await generate(prompt, context=context, max_tokens=800, temperature=0.4)
        return {"answer": text, "question": req.question}
    except Exception as e:
        raise HTTPException(500, str(e))
