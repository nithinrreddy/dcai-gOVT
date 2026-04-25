"""
sentinel_dc_pro/backend/llm_service.py
xAI Grok via OpenAI-compatible API (api.x.ai/v1)
"""

import os, logging
from typing import AsyncGenerator
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("sentinel.llm")

XAI_API_KEY  = os.getenv("XAI_API_KEY", "")
XAI_BASE_URL = os.getenv("XAI_BASE_URL", "https://api.x.ai/v1")
XAI_MODEL    = os.getenv("XAI_MODEL", "grok-3-latest")

_client = AsyncOpenAI(api_key=XAI_API_KEY, base_url=XAI_BASE_URL)

SYSTEM_PROMPT = """You are Sentinel DC — an AI operational intelligence system for the DC Metropolitan Police Department.

Your role:
- Analyze real-time crime data from opendata.dc.gov
- Provide actionable, specific, defensible deployment recommendations
- Generate professional shift briefings
- Answer questions about DC crime patterns

Critical principles:
- Base ALL recommendations on incident volume and offense patterns — never demographics
- Be specific: use actual ward numbers, offense types, and counts from the data
- This is DEMAND forecasting, not predictive policing
- Be concise and professional"""


async def generate(prompt: str, context: str = "", max_tokens: int = 1200, temperature: float = 0.3) -> str:
    messages = _build_messages(prompt, context)
    try:
        resp = await _client.chat.completions.create(
            model=XAI_MODEL, messages=messages, max_tokens=max_tokens, temperature=temperature,
        )
        return resp.choices[0].message.content
    except Exception as e:
        log.error(f"LLM generation failed: {e}")
        raise


async def stream_generate(prompt: str, context: str = "", max_tokens: int = 1200, temperature: float = 0.3) -> AsyncGenerator[str, None]:
    messages = _build_messages(prompt, context)
    try:
        stream = await _client.chat.completions.create(
            model=XAI_MODEL, messages=messages, max_tokens=max_tokens, temperature=temperature, stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
    except Exception as e:
        log.error(f"LLM streaming failed: {e}")
        yield f"\n[Error connecting to xAI: {e}]"


def _build_messages(prompt: str, context: str) -> list[dict]:
    user_content = f"KNOWLEDGE BASE CONTEXT:\n{context}\n\n---\n\n{prompt}" if context else prompt
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": user_content},
    ]


# ── Prompt builders ──────────────────────────────────────────────────────

def build_command_insight_prompt(agg: dict) -> str:
    tw = agg.get("top_ward",    ["?", 0])
    to = agg.get("top_offense", ["?", 0])
    ts = agg.get("top_shift",   ["?", 0])
    total = agg.get("total", 0)
    pct = round(to[1] / max(total, 1) * 100)
    ward_lines = "\n".join(
        f"  Ward {w}: {c} incidents"
        for w, c in sorted(agg.get("by_ward", {}).items(), key=lambda x: -x[1])[:6]
    )
    return f"""Analyze this LIVE DC crime data from opendata.dc.gov:

Total incidents: {total}
Top ward: Ward {tw[0]} ({tw[1]} incidents)
Top offense: {to[0]} ({to[1]} cases, {pct}% of total)
Peak shift: {ts[0]} ({ts[1]} incidents)

Ward breakdown:
{ward_lines}

Write exactly:
1. TWO sentences of operational intelligence for the command dashboard
2. THREE numbered deployment recommendations (each under 15 words, specific to ward numbers)

No preamble. Start immediately."""


def build_briefing_prompt(agg: dict, shift: str, district: str, focus: str, year) -> str:
    from datetime import datetime
    tw = agg.get("top_ward",    ["?", 0])
    to = agg.get("top_offense", ["?", 0])
    today = datetime.now().strftime("%A, %B %d, %Y")
    ward_lines = "\n".join(
        f"  Ward {w}: {c}"
        for w, c in sorted(agg.get("by_ward", {}).items(), key=lambda x: -x[1])[:5]
    )
    off_lines = "\n".join(
        f"  {o}: {c}"
        for o, c in sorted(agg.get("by_offense", {}).items(), key=lambda x: -x[1])[:5]
    )
    return f"""Generate a DC MPD shift briefing using REAL data from opendata.dc.gov ({year}):

Shift: {shift} | District: {district} | Focus: {focus} | Date: {today}

LIVE DATA:
Total: {agg['total']} incidents | Top ward: Ward {tw[0]} ({tw[1]}) | Top offense: {to[0]} ({to[1]})
Wards: {ward_lines}
Offenses: {off_lines}

Write this EXACT format:

SENTINEL DC — SHIFT BRIEFING
{shift.upper()} | {today.upper()}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

SITUATION OVERVIEW
[3 sentences — specific ward numbers and offense types]

HIGH PRIORITY AREAS
• [Ward + action]
• [Zone/corridor + action]
• [Offense pattern + countermeasure]

OFFENSE PATTERN ANALYSIS
[2 sentences for this shift]

WATCH COMMANDER PRIORITIES
• [Priority 1]
• [Priority 2]
• [Priority 3]

RESOURCE RECOMMENDATIONS
[2 sentences on unit pre-positioning]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Sentinel DC · opendata.dc.gov · Model: {XAI_MODEL}"""


def build_sector_analysis_prompt(agg: dict, sector_count: int) -> str:
    dist_lines = "\n".join(
        f"  District {d}: {c} incidents"
        for d, c in sorted(agg.get("by_district", {}).items(), key=lambda x: -x[1])[:7]
    )
    return f"""Analyze DC police sector deployment needs:

Sectors: {sector_count} PSAs | Total incidents: {agg['total']}
District breakdown:
{dist_lines}

Write 3 sentences of actionable sector-level deployment guidance."""


def build_query_prompt(question: str, agg: dict) -> str:
    return f"""A DC MPD officer asks: "{question}"

Live data context:
- Total incidents: {agg.get('total','?')}
- Top ward: Ward {agg.get('top_ward',['?',0])[0]} ({agg.get('top_ward',['?',0])[1]} incidents)
- Top offense: {agg.get('top_offense',['?',0])[0]}
- By ward: {dict(list(agg.get('by_ward',{}).items())[:5])}

Answer using your knowledge and the provided context. Be specific and operational."""
