"""
sentinel_dc_pro/rag/rag_engine.py
RAG (Retrieval-Augmented Generation) engine for Sentinel DC.

- Embeds crime data summaries, policy docs, UCR context into ChromaDB
- Retrieves relevant context chunks for LLM prompts
- Uses sentence-transformers for embeddings (runs locally, no API needed)
"""

import os, json, logging, hashlib
from typing import Optional
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("sentinel.rag")

CHROMA_DIR   = os.getenv("CHROMA_PERSIST_DIR", "./rag/chroma_db")
EMBED_MODEL  = os.getenv("EMBED_MODEL", "all-MiniLM-L6-v2")
COLLECTION   = os.getenv("RAG_COLLECTION", "sentinel_dc_knowledge")

# ── Knowledge base: static docs about DC policing, crime types, etc. ──
STATIC_KNOWLEDGE = [
    {
        "id": "dc_wards_overview",
        "text": """DC has 8 wards. Ward 1: Columbia Heights, Mount Pleasant, Adams Morgan. 
Ward 2: Downtown, Georgetown, Dupont Circle. Ward 3: Upper NW, Tenleytown, Cleveland Park. 
Ward 4: Petworth, Brightwood, 16th St Heights. Ward 5: Brookland, Edgewood, Brentwood. 
Ward 6: Capitol Hill, Navy Yard, Near Southeast. Ward 7: Deanwood, Capitol Heights. 
Ward 8: Congress Heights, Anacostia, Bellevue. Wards 7 and 8 east of Anacostia River 
historically have higher violent crime rates and lower economic indicators.""",
        "category": "geography",
    },
    {
        "id": "dc_mpd_districts",
        "text": """DC MPD operates 7 police districts. Each district has multiple Police Service Areas (PSAs). 
District 1 covers downtown/central. District 2 covers NW/Georgetown. District 3 covers Columbia Heights/U St. 
District 4 covers upper NW/Brightwood. District 5 covers NE/Brookland. District 6 covers Capitol Hill/SE. 
District 7 covers Anacostia/far SE and SW. Each district has a commander and multiple sector officers. 
PSAs are the smallest operational unit — typically 2-4 per sector, 7-8 sectors per district.""",
        "category": "operations",
    },
    {
        "id": "dc_offense_definitions",
        "text": """DC MPD tracks these offense categories per UCR classification:
THEFT/OTHER: shoplifting, pickpocketing, fraud. Most common offense in DC.
THEFT F/AUTO: items stolen from vehicles. High in tourist/commercial areas.
MOTOR VEHICLE THEFT: entire vehicle stolen. Concentrated near transit hubs.
ASSAULT W/DANGEROUS WEAPON: ADW — felony assault involving weapon (gun, knife, other).
BURGLARY: unlawful entry of structure. Residential and commercial.
ROBBERY: theft with force or threat. Street robbery, carjacking.
SEX ABUSE: sexual offenses.
HOMICIDE: murder and non-negligent manslaughter. Tracked separately by MPD.
ARSON: intentional fire setting.""",
        "category": "offenses",
    },
    {
        "id": "dc_shift_patterns",
        "text": """DC MPD operates three shifts: DAY (6AM-2PM), EVENING (2PM-10PM), MIDNIGHT (10PM-6AM). 
Evening shift typically sees highest incident volume, especially for violent crime and robbery. 
Midnight shift has highest rate of motor vehicle theft and certain assault types. 
Day shift is highest for theft/other (shoplifting, commercial theft). 
Weekend evenings (Friday/Saturday 8PM-2AM) are the highest-risk windows across all offense types.""",
        "category": "operations",
    },
    {
        "id": "ucr_national_context",
        "text": """National crime context from FBI UCR Crime Data Explorer (cde.ucr.cjis.gov):
Violent crime in the US peaked in 2021 at ~1.33M offenses nationally, then declined.
Property crime has been declining since 2019. Motor vehicle theft bucked this trend, rising 2020-2023.
DC has historically had higher violent crime rates than the national average per 100k population.
The FBI UCR uses Part I offenses (murder, rape, robbery, aggravated assault, burglary, 
larceny-theft, motor vehicle theft, arson) as primary crime indicators.
DC MPD submits data to UCR annually. Real-time data comes from ASAP (DC's crime reporting system).""",
        "category": "national_context",
    },
    {
        "id": "sentinel_recommendations",
        "text": """Operational recommendations framework for DC MPD Sentinel platform:
HIGH risk wards/districts: Deploy additional patrol units, increase foot patrol presence, 
pre-position mental health co-responders for disturbance calls. Notify neighboring sectors.
MEDIUM risk: Standard deployment + heightened situational awareness. 
Monitor 311 volume as leading indicator.
LOW risk: Standard patrol. Use capacity for community policing and problem-oriented strategies.
Shift-specific: Evening shift — increase mobile patrol. Midnight — focus on vehicle theft prevention.
Day shift — coordinate with business improvement districts for commercial theft.
All shifts: Cross-reference 311 spikes with crime hotspots for early warning.""",
        "category": "operations",
    },
    {
        "id": "dc_crime_hotspots",
        "text": """Known DC crime hotspot patterns:
Downtown/Penn Quarter (Ward 2/District 1): High theft/pickpocketing, tourist targeting.
H Street Corridor (Ward 6): Weekend night robbery and assault.
Columbia Heights (Ward 1/District 3): Theft, assault, drug-related.
Anacostia/Congress Heights (Ward 8/District 7): Highest violent crime concentration.
Deanwood/Benning Road (Ward 7/District 6): Motor vehicle theft, robbery.
Georgia Avenue corridor (Wards 1,4): Assault, theft.
Navy Yard/Southeast (Ward 6): Rapid gentrification area, mixed patterns.
Rhode Island Ave NE (Ward 5): Motor vehicle theft corridor.""",
        "category": "geography",
    },
    {
        "id": "bias_and_fairness",
        "text": """Sentinel DC operational intelligence principles:
1. No demographic targeting — deployment recommendations based solely on incident data, not race/ethnicity.
2. Data source: Objective incident reports from MPD ASAP system (victim-reported crimes).
3. This is DEMAND forecasting, not predictive policing — same as hospital staffing for busy nights.
4. All recommendations use ward/district/offense data, never zip code as racial proxy.
5. System should be reviewed quarterly for disparate impact by civil rights office.
6. Officers retain full discretion — AI provides context, not mandates.""",
        "category": "policy",
    },
]


class RAGEngine:
    """Manages the ChromaDB vector store and retrieval for Sentinel DC."""

    def __init__(self):
        self.collection = None
        self._initialized = False

    def initialize(self):
        """Initialize ChromaDB and load static knowledge. Call at startup."""
        try:
            import chromadb
            from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

            os.makedirs(CHROMA_DIR, exist_ok=True)

            ef = SentenceTransformerEmbeddingFunction(model_name=EMBED_MODEL)
            client = chromadb.PersistentClient(path=CHROMA_DIR)
            self.collection = client.get_or_create_collection(
                name=COLLECTION,
                embedding_function=ef,
                metadata={"hnsw:space": "cosine"},
            )
            log.info(f"ChromaDB initialized at {CHROMA_DIR}")

            # Load static knowledge
            self._load_static_knowledge()
            self._initialized = True
            log.info(f"RAG engine ready. Collection has {self.collection.count()} docs.")

        except Exception as e:
            log.error(f"RAG initialization failed: {e}")
            self._initialized = False

    def _load_static_knowledge(self):
        """Upsert static knowledge docs into ChromaDB."""
        if not self.collection:
            return
        ids = [doc["id"] for doc in STATIC_KNOWLEDGE]
        texts = [doc["text"] for doc in STATIC_KNOWLEDGE]
        metas = [{"category": doc["category"], "source": "static"} for doc in STATIC_KNOWLEDGE]
        self.collection.upsert(ids=ids, documents=texts, metadatas=metas)
        log.info(f"Loaded {len(STATIC_KNOWLEDGE)} static knowledge docs into RAG")

    def ingest_crime_summary(self, aggregates: dict, year: str | int):
        """Build a text summary from crime aggregates and upsert into RAG."""
        if not self._initialized or not self.collection:
            return

        by_ward = aggregates.get("by_ward", {})
        by_offense = aggregates.get("by_offense", {})
        by_shift = aggregates.get("by_shift", {})
        top_w = aggregates.get("top_ward", ("?", 0))
        top_o = aggregates.get("top_offense", ("?", 0))

        ward_lines = "\n".join(f"  Ward {w}: {c} incidents" for w, c in
                               sorted(by_ward.items(), key=lambda x: -x[1])[:8])
        offense_lines = "\n".join(f"  {o}: {c}" for o, c in
                                  sorted(by_offense.items(), key=lambda x: -x[1])[:8])
        shift_lines = "\n".join(f"  {s}: {c}" for s, c in by_shift.items())

        text = f"""LIVE DC CRIME DATA SUMMARY — {year} (fetched {datetime.now().strftime('%Y-%m-%d %H:%M')})
Total incidents: {aggregates['total']}
Highest risk ward: Ward {top_w[0]} with {top_w[1]} incidents
Top offense type: {top_o[0]} with {top_o[1]} cases ({round(top_o[1]/max(aggregates['total'],1)*100)}% of total)

Incidents by ward:
{ward_lines}

Incidents by offense type:
{offense_lines}

Incidents by shift:
{shift_lines}
"""
        doc_id = f"crime_summary_{year}"
        self.collection.upsert(
            ids=[doc_id],
            documents=[text],
            metadatas=[{"category": "live_data", "source": "dc_opendata", "year": str(year)}],
        )
        log.info(f"Ingested crime summary for {year} into RAG ({len(text)} chars)")

    def ingest_311_summary(self, aggregates: dict):
        """Ingest 311 summary into RAG."""
        if not self._initialized or not self.collection:
            return
        by_cat = aggregates.get("by_category", {})
        lines = "\n".join(f"  {c}: {n}" for c, n in sorted(by_cat.items(), key=lambda x: -x[1])[:8])
        text = f"""DC 311 SERVICE REQUEST SUMMARY — {datetime.now().strftime('%Y-%m-%d')}
Total 311 requests: {aggregates['total']}
Top categories:
{lines}
Note: 311 volume spikes are a leading indicator of community stress. Correlate with crime data for pre-positioning decisions."""
        self.collection.upsert(
            ids=["311_summary"],
            documents=[text],
            metadatas=[{"category": "live_data", "source": "dc_311"}],
        )
        log.info("Ingested 311 summary into RAG")

    def ingest_ucr_context(self, ucr_data: dict):
        """Ingest UCR national context into RAG."""
        if not self._initialized or not self.collection:
            return
        text = f"""FBI UCR NATIONAL CRIME CONTEXT — fetched {datetime.now().strftime('%Y-%m-%d')}
Source: cde.ucr.cjis.gov (FBI Crime Data Explorer)

National violent crime trend (recent years): {json.dumps(ucr_data.get('national_violent', {}).get('data', []), indent=2)}
National property crime trend: {json.dumps(ucr_data.get('national_property', {}).get('data', []), indent=2)}

DC context: DC submits UCR data annually. Compare DC incident rates against national baseline for operational planning.
Note: {ucr_data.get('national_violent', {}).get('note', 'Live UCR data')}"""
        self.collection.upsert(
            ids=["ucr_national"],
            documents=[text],
            metadatas=[{"category": "national_context", "source": "fbi_ucr"}],
        )
        log.info("Ingested UCR context into RAG")

    def retrieve(self, query: str, n_results: int = 4) -> list[str]:
        """Retrieve top-n relevant chunks for a query."""
        if not self._initialized or not self.collection:
            return []
        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=min(n_results, self.collection.count()),
            )
            docs = results.get("documents", [[]])[0]
            log.debug(f"RAG retrieved {len(docs)} chunks for: {query[:60]}")
            return docs
        except Exception as e:
            log.warning(f"RAG retrieval failed: {e}")
            return []

    def get_context_for_prompt(self, query: str, n: int = 4) -> str:
        """Return a formatted context block for injecting into LLM prompts."""
        chunks = self.retrieve(query, n)
        if not chunks:
            return ""
        return "\n\n---\n".join(chunks)


# Singleton
rag_engine = RAGEngine()
