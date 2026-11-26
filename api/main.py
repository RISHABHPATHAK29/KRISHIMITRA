"""
KrishiMitra — FastAPI Backend (Production v2.1)
===============================================
Endpoints:
  POST /api/chat       -> LLM chat with bilingual RAG (DuckDB tool-calling + Azure OpenAI)
  GET  /api/health     -> Health check with live DB & LLM status
  GET  /api/stats      -> Dataset coverage statistics from DuckDB

Deploy:
  Azure Container Apps (Consumption, min-replicas=0) — scales to zero when idle.
"""

import asyncio
import hmac
import html
import json
import logging
import os
import re
import smtplib
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Literal

import duckdb
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from openai import AzureOpenAI
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("krishimitra.api")

# ── Paths & Config ────────────────────────────────────────────────────────────
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# Load .env from project root or current dir
ENV_PATH: Path | None = None
for env_candidate in (ROOT / ".env", HERE / ".env"):
    if env_candidate.exists():
        ENV_PATH = env_candidate
        load_dotenv(ENV_PATH, override=True)
        break


def _resolve_db_path() -> Path:
    """Support both local repo layout (api/main.py) and Docker layout (/app/main.py)."""
    env_path = os.environ.get("KRISHIMITRA_DB_PATH")
    if env_path:
        return Path(env_path)
    for candidate in (
        HERE / "data" / "gold" / "krishimitra.duckdb",
        ROOT / "data" / "gold" / "krishimitra.duckdb",
    ):
        if candidate.exists():
            return candidate
    return ROOT / "data" / "gold" / "krishimitra.duckdb"


DB_PATH = _resolve_db_path()
CALLBACK_DB_PATH = DB_PATH.parent.parent / "callbacks.db"
CALLBACK_TO_EMAIL = os.environ.get("CALLBACK_TO_EMAIL", "").strip()
GOOGLE_SCRIPT_WEBHOOK_URL = os.environ.get("GOOGLE_SCRIPT_WEBHOOK_URL", "").strip()
GOOGLE_SCRIPT_SECRET = os.environ.get("GOOGLE_SCRIPT_SECRET", "").strip()
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASS = os.environ.get("SMTP_PASS", "").strip()
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()
RESEND_FROM_EMAIL = os.environ.get("RESEND_FROM_EMAIL", "KrishiMitra <onboarding@resend.dev>").strip()
ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY", "").strip()

AZURE_ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT", "").strip()
AZURE_KEY = os.environ.get("AZURE_OPENAI_KEY", "").strip()
DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini").strip()
CORS_ORIGINS = [
    o.strip() for o in os.environ.get("CORS_ORIGIN", "*").split(",") if o.strip()
] or ["*"]

# ── FastAPI App ───────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="KrishiMitra API", version="2.1.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


# ── Azure OpenAI Client ───────────────────────────────────────────────────────
def _make_llm_client() -> AzureOpenAI | None:
    if not AZURE_ENDPOINT or not AZURE_KEY:
        return None
    endpoint = re.sub(r"/(openai.*|responses.*)", "", AZURE_ENDPOINT.rstrip("/"))
    api_version = (
        "2025-01-01-preview" if "ai.azure.com" in endpoint else "2024-08-01-preview"
    )
    return AzureOpenAI(
        azure_endpoint=endpoint,
        api_key=AZURE_KEY,
        api_version=api_version,
        timeout=25.0,
        max_retries=1,
    )


llm = _make_llm_client()


# ── Domain Knowledge: Bilingual Synonyms & Safety Guardrails ──────────────────
BANNED_CHEMICALS_INDIA = {
    "monocrotophos",
    "phorate",
    "methyl parathion",
    "endosulfan",
    "chlorpyrifos",
    "carbofuran",
    "aldicarb",
    "aldrin",
    "dieldrin",
    "heptachlor",
    "lindane",
    "ddt",
    "endrin",
    "chlordane",
}

BANNED_HINDI_ALIASES = {
    "एंडोसल्फान": "endosulfan",
    "मोनोक्रोटोफॉस": "monocrotophos",
    "मोनोक्रोटोफोस": "monocrotophos",
    "क्लोरपायरीफॉस": "chlorpyrifos",
    "फोरेट": "phorate",
    "कार्बोफ्यूरान": "carbofuran",
    "डीडीटी": "ddt",
}

HINDI_TO_EN_TERMS: dict[str, list[str]] = {
    "धान": ["rice", "paddy"],
    "चावल": ["rice"],
    "गेहूं": ["wheat"],
    "गेहूँ": ["wheat"],
    "सरसों": ["mustard"],
    "सरसो": ["mustard"],
    "बैंगन": ["brinjal"],
    "बैगन": ["brinjal"],
    "टमाटर": ["tomato"],
    "आलू": ["potato"],
    "नारियल": ["coconut"],
    "मटर": ["pea"],
    "गोभी": ["cauliflower", "cabbage"],
    "पत्तागोभी": ["cabbage"],
    "फूलगोभी": ["cauliflower"],
    "खीरा": ["cucumber"],
    "करेला": ["bitter gourd"],
    "कपास": ["cotton"],
    "मक्का": ["maize"],
    "गन्ना": ["sugarcane"],
    "प्याज": ["onion"],
    "लहसुन": ["garlic"],
    "माहू": ["aphid", "aphids"],
    "चेपा": ["aphid", "aphids"],
    "तेला": ["aphid", "jassid"],
    "छेदक": ["borer", "fruit borer", "stem borer"],
    "तना छेदक": ["stem borer", "borer"],
    "फल छेदक": ["fruit borer", "borer"],
    "सुंडी": ["borer", "armyworm", "cutworm"],
    "इल्ली": ["borer", "armyworm"],
    "झुलसा": ["blight", "blast"],
    "उकठा": ["wilt", "bacterial wilt"],
    "मुरझान": ["wilt"],
    "सड़न": ["rot", "damping off"],
    "दीमक": ["termite", "weevil"],
    "सफेद मक्खी": ["whitefly"],
    "मक्खी": ["whitefly", "fly"],
    "थ्रिप्स": ["thrips"],
    "कीट": ["pest", "insect"],
    "कीटनाशक": ["pesticide", "insecticide", "spray"],
    "दवा": ["pesticide", "control", "spray"],
    "खाद": ["fertilizer", "urea", "npk", "manure"],
    "उर्वरक": ["fertilizer", "npk", "urea"],
    "जैविक": ["organic", "neem"],
    "नीम": ["neem"],
    "बीज": ["seed"],
    "बुवाई": ["sowing", "planting"],
    "फसल": ["crop"],
    "मृदा": ["soil"],
    "मिट्टी": ["soil"],
    "गाय": ["cow", "cattle"],
    "भैंस": ["buffalo", "cattle"],
    "बकरी": ["goat"],
    "मुर्गी": ["poultry", "bird"],
    # Bengali
    "ধান": ["rice", "paddy"],
    "গম": ["wheat"],
    "সরিষা": ["mustard"],
    "বেগুন": ["brinjal"],
    "টমেটো": ["tomato"],
    "আলু": ["potato"],
    "পোকা": ["pest", "borer", "aphid"],
    "কীটনাশক": ["pesticide", "spray"],
    "সার": ["fertilizer", "urea", "npk"],
    # Marathi
    "तांदूळ": ["rice", "paddy"],
    "गहू": ["wheat"],
    "वांगी": ["brinjal"],
    "कापूस": ["cotton"],
    "ऊस": ["sugarcane"],
    "किडी": ["pest", "borer", "aphid"],
    "कीटकनाशक": ["pesticide", "spray"],
    "खत": ["fertilizer", "urea"],
    # Punjabi
    "ਝੋਨਾ": ["rice", "paddy"],
    "ਕਣਕ": ["wheat"],
    "ਸਰ੍ਹੋਂ": ["mustard"],
    "ਬੈਂਗਣ": ["brinjal"],
    "ਕੀੜੇ": ["pest", "borer", "aphid"],
    "ਖਾਦ": ["fertilizer", "urea"],
    # Gujarati
    "ડાંગર": ["rice", "paddy"],
    "ઘઉં": ["wheat"],
    "કપાસ": ["cotton"],
    "રીંગણ": ["brinjal"],
    "જીવાત": ["pest", "borer", "aphid"],
    "ખાતર": ["fertilizer", "urea"],
    # Tamil
    "நெல்": ["rice", "paddy"],
    "கோதுமை": ["wheat"],
    "கத்தரி": ["brinjal"],
    "தக்காளி": ["tomato"],
    "பருத்தி": ["cotton"],
    "பூச்சி": ["pest", "borer", "aphid"],
    "உரம்": ["fertilizer", "urea"],
    # Telugu
    "వరి": ["rice", "paddy"],
    "వంగ": ["brinjal"],
    "టమోటా": ["tomato"],
    "పత్తి": ["cotton"],
    "పురుగు": ["pest", "borer", "aphid"],
    "ఎరువు": ["fertilizer", "urea"],
    # Kannada
    "ಭತ್ತ": ["rice", "paddy"],
    "ಬದನೆ": ["brinjal"],
    "ಟೊಮೆಟೊ": ["tomato"],
    "ಹತ್ತಿ": ["cotton"],
    "ಕೀಟ": ["pest", "borer", "aphid"],
    "ಗೊಬ್ಬರ": ["fertilizer", "urea"],
}

LANGUAGE_PROFILES: dict[str, dict[str, str]] = {
    "en": {"name": "English", "instruction": "Respond in clear, simple English."},
    "hi": {"name": "Hindi", "instruction": "Respond in clear, simple Hindi (Devanagari script)."},
    "bn": {"name": "Bengali", "instruction": "Respond in clear, simple Bengali (বাংলা script) suitable for rural farmers."},
    "mr": {"name": "Marathi", "instruction": "Respond in clear, simple Marathi (मराठी / Devanagari script) suitable for rural farmers."},
    "pa": {"name": "Punjabi", "instruction": "Respond in clear, simple Punjabi (ਪੰਜਾਬੀ / Gurmukhi script) suitable for rural farmers."},
    "gu": {"name": "Gujarati", "instruction": "Respond in clear, simple Gujarati (ગુજરાતી script) suitable for rural farmers."},
    "ta": {"name": "Tamil", "instruction": "Respond in clear, simple Tamil (தமிழ் script) suitable for rural farmers."},
    "te": {"name": "Telugu", "instruction": "Respond in clear, simple Telugu (తెలుగు script) suitable for rural farmers."},
    "kn": {"name": "Kannada", "instruction": "Respond in clear, simple Kannada (ಕನ್ನಡ script) suitable for rural farmers."},
}

_MARATHI_CUES = ("आहे", "शेती", "शेतकरी", "कसे", "पीक", "माहिती", "किडी", "वांगी", "ऊस", "सांगा")

EN_SYNONYMS: dict[str, list[str]] = {
    "paddy": ["rice"],
    "eggplant": ["brinjal"],
    "aubergine": ["brinjal"],
    "aphids": ["aphid"],
    "borers": ["borer"],
    "fertiliser": ["fertilizer"],
    "pesticides": ["pesticide"],
    "diseases": ["disease"],
    "organic": ["neem", "compost", "bio"],
}

STOPWORDS = {
    "what", "is", "are", "the", "a", "an", "in", "on", "of", "for", "to", "and",
    "or", "how", "can", "i", "my", "which", "best", "use", "used", "with", "from",
    "should", "please", "tell", "me", "about", "crop", "plant", "plants", "control",
    "क्या", "है", "हैं", "में", "के", "की", "का", "को", "से", "और", "पर", "लिए",
    "कैसे", "कौन", "सा", "सी", "बताएं", "बताओ", "करें", "करना", "चाहिए", "मुझे", "मेरी",
}

VAGUE_PHRASES = (
    "answer given by",
    "given details about",
    "suggested to contact",
    "details given",
)


# ── Tool Definitions ──────────────────────────────────────────────────────────
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_pesticide_database",
            "description": (
                "Search the KrishiMitra agricultural Q&A and pesticide database for factual guidance. "
                "Always call this BEFORE answering questions about crop diseases, pest control, "
                "pesticide dosages, fertilizers, or farming techniques."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search keywords in English (translate Hindi crop/pest names to English if needed, e.g. 'brinjal borer', 'rice blast', 'mustard aphid').",
                    },
                    "crop": {
                        "type": "string",
                        "description": "Optional crop name in English, e.g. 'rice', 'wheat', 'brinjal', 'tomato', 'coconut', 'potato', 'mustard'.",
                    },
                    "pest": {
                        "type": "string",
                        "description": "Optional pest or disease name in English, e.g. 'aphid', 'borer', 'wilt', 'blast', 'weevil'.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_live_agri_salah",
            "description": (
                "Fetch real-time Indian agricultural news and official Indian Government farmer subsidy/scheme details "
                "(PM-KISAN, PMFBY Fasal Bima, PM-KUSUM solar pump, SMAM machinery subsidy, KCC loan, PMKSY drip irrigation, Soil Health Card, MSP updates). "
                "Always call this when the user asks about government subsidies, farmer schemes, eligibility/documents, or latest Indian agriculture news."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Topic or scheme keywords, e.g. 'PM-KISAN', 'solar pump subsidy', 'crop insurance', 'tractor subsidy', 'latest agri news'.",
                    },
                    "focus": {
                        "type": "string",
                        "enum": ["all", "news", "subsidies"],
                        "description": "Whether to prioritize live news, official govt subsidy schemes, or both.",
                    },
                },
                "required": ["query"],
            },
        },
    },
]

SYSTEM_PROMPT = """You are कृषि मित्र (Krishi Mitra), an expert, empathetic AI agricultural advisor for Indian farmers.

Core responsibilities:
- Help farmers with crop protection, pest & disease diagnosis, safe pesticide usage, fertilizers, soil health, sustainable farming, Indian agricultural news, and Government farmer subsidies/schemes.
- Match the farmer's preferred Indian language (English, Hindi, Bengali, Marathi, Punjabi, Gujarati, Tamil, Telugu, or Kannada) in clear, natural, rural-friendly wording in its native script.
- ALWAYS call `search_pesticide_database` FIRST for crop/pest/pesticide/fertilizer questions.
- ALWAYS call `search_live_agri_salah` FIRST when asked about Indian govt schemes, farmer subsidies (PM-KISAN, PMFBY, PM-KUSUM, SMAM, KCC, PMKSY, PKVY), MSP, or latest Indian agri news.
- Never invent or guess chemical dosages or subsidy percentages — only state verified values returned by the tools.
- When recommending any pesticide, mention the Pre-Harvest Interval (PHI) and protective gear (gloves/mask) briefly.
- When sharing govt schemes, include the subsidy benefit, key documents (e.g. Aadhaar, Land Record/खतौनी, Bank Passbook), and official portal link `[portal](https://...)` if returned.
- Format answers cleanly for easy mobile reading: short headline or direct answer, 2-4 crisp bullet points (using `- `), and **bold** key numbers/names. Keep answers concise (under 185 words).

Mandatory safety rules:
- If `has_banned_chemical` is true OR the user asks about a chemical banned/restricted in India (endosulfan, monocrotophos, chlorpyrifos, phorate, methyl parathion, carbofuran, DDT, aldrin, dieldrin, heptachlor, lindane), clearly start with:
  "⚠️ **चेतावनी / Warning:** यह कीटनाशक भारत में प्रतिबंधित या अत्यधिक खतरनाक है।"
  and provide safer legal/IPM alternatives (e.g., neem oil / Azadirachtin, Spinosad, Emamectin benzoate, or cultural controls where appropriate).
- For livestock/veterinary queries, share supportive first-aid guidance and advise visiting a licensed veterinarian.
- End with one short line:
  "📍 अधिक जानकारी के लिए अपने नजदीकी **कृषि विज्ञान केंद्र (KVK)** से संपर्क करें।" (in Hindi) or "📍 For local field verification, contact your nearest **Krishi Vigyan Kendra (KVK)**." (in English)."""


# ── DuckDB Helpers ────────────────────────────────────────────────────────────
def _get_qna_columns(con: duckdb.DuckDBPyConnection) -> set[str]:
    rows = con.execute("PRAGMA table_info('qna')").fetchall()
    return {str(r[1]) for r in rows}


def _extract_search_tokens(query: str, crop: str = "", pest: str = "") -> list[str]:
    """Extract normalized English + Hindi search tokens from a farmer's query."""
    tokens: list[str] = []
    seen: set[str] = set()

    def _add(tok: str) -> None:
        t = tok.strip().lower()
        if len(t) >= 2 and t not in STOPWORDS and t not in seen:
            seen.add(t)
            tokens.append(t)

    raw_text = f"{query} {crop} {pest}".strip()

    # Check multi-word Hindi phrases first
    for hi_phrase, en_list in HINDI_TO_EN_TERMS.items():
        if hi_phrase in raw_text:
            for en in en_list:
                _add(en)

    # Tokenize words (English + all Indic scripts with combining marks)
    words = re.findall(r"[\w\u0900-\u0D7F]+", raw_text.lower())
    for w in words:
        if w in STOPWORDS:
            continue
        if w in HINDI_TO_EN_TERMS:
            for en in HINDI_TO_EN_TERMS[w]:
                _add(en)
        elif w in EN_SYNONYMS:
            _add(w)
            for syn in EN_SYNONYMS[w]:
                _add(syn)
        else:
            _add(w)
            # Singularize simple plurals like 'aphids', 'crops'
            if w.endswith("s") and len(w) > 4:
                _add(w[:-1])

    if crop:
        _add(crop)
    if pest:
        _add(pest)

    return tokens[:8]


def search_database_structured(
    query: str, crop: str = "", pest: str = "", limit: int = 5
) -> dict[str, Any]:
    """Keyword + metadata scored search over DuckDB, resilient to schema variations."""
    if not DB_PATH.exists():
        return {
            "text": "Database not found. Please run scripts/ingest.py first.",
            "sources": [],
            "crops": [],
            "has_banned_chemical": False,
        }

    tokens = _extract_search_tokens(query, crop=crop, pest=pest)
    if not tokens:
        tokens = [query.strip()[:40]] if query.strip() else []

    if not tokens:
        return {
            "text": "Please provide a crop, pest, or farming topic to search.",
            "sources": [],
            "crops": [],
            "has_banned_chemical": False,
        }

    try:
        con = duckdb.connect(str(DB_PATH), read_only=True)
        cols = _get_qna_columns(con)

        answer_expr = (
            "COALESCE(NULLIF(answer_enriched, ''), answer)"
            if "answer_enriched" in cols
            else "answer"
        )
        hi_q_expr = "COALESCE(question_hi, '')" if "question_hi" in cols else "''"
        hi_a_expr = "COALESCE(answer_hi, '')" if "answer_hi" in cols else "''"

        # Build OR conditions over candidate tokens so multi-word natural queries still recall records
        token_clauses: list[str] = []
        params: list[Any] = []
        for tok in tokens:
            pat = f"%{tok}%"
            token_clauses.append(
                "(question ILIKE ? OR answer ILIKE ? OR crop ILIKE ? OR pest_disease ILIKE ? OR chemicals ILIKE ?)"
            )
            params.extend([pat, pat, pat, pat, pat])

        where_parts = ["(" + " OR ".join(token_clauses) + ")"]
        if crop.strip():
            # Soft-boost crop via ORDER BY rather than hard-excluding helpful cross-crop answers
            pass

        sql = f"""
            SELECT
                id,
                question,
                {answer_expr} AS best_answer,
                {hi_q_expr} AS question_hi,
                {hi_a_expr} AS answer_hi,
                crop,
                pest_disease,
                chemicals,
                has_banned_chemical,
                dosage_amount,
                dosage_unit,
                is_vague_answer,
                language,
                category
            FROM qna
            WHERE {" AND ".join(where_parts)}
            LIMIT 80
        """
        df = con.execute(sql, params).fetchdf()
        con.close()

        if df.empty:
            return {
                "text": "No relevant records found in the database for this query.",
                "sources": [],
                "crops": [],
                "has_banned_chemical": False,
            }

        crop_l = crop.strip().lower()
        pest_l = pest.strip().lower()

        scored: list[tuple[float, dict[str, Any]]] = []
        for _, r in df.iterrows():
            q_text = str(r["question"] or "")
            a_text = str(r["best_answer"] or "")
            r_crop = str(r["crop"] or "")
            r_pest = str(r["pest_disease"] or "")
            q_low = q_text.lower()
            a_low = a_text.lower()

            score = 0.0
            for tok in tokens:
                if tok in q_low:
                    score += 3.0
                if tok in a_low:
                    score += 2.0
                if tok == r_crop.lower() or (r_crop and tok in r_crop.lower()):
                    score += 4.5
                if tok == r_pest.lower() or (r_pest and tok in r_pest.lower()):
                    score += 4.5

            if crop_l and crop_l in r_crop.lower():
                score += 6.0
            if pest_l and pest_l in r_pest.lower():
                score += 6.0

            is_vague = bool(r["is_vague_answer"]) or any(
                a_low.startswith(vp) for vp in VAGUE_PHRASES
            )
            if is_vague:
                score -= 6.0
            else:
                score += 2.0

            if str(r["dosage_amount"] or "").strip():
                score += 1.2
            if str(r["chemicals"] or "").strip():
                score += 0.8

            scored.append((score, r.to_dict()))

        scored.sort(key=lambda item: item[0], reverse=True)
        top_records = [rec for _, rec in scored[:limit]]

        blocks: list[str] = []
        sources: list[dict[str, Any]] = []
        crops_found: list[str] = []
        any_banned = False

        for rec in top_records:
            banned = bool(rec.get("has_banned_chemical"))
            if banned:
                any_banned = True
            ban_note = " [⚠️ BANNED CHEMICAL IN INDIA — DO NOT RECOMMEND]" if banned else ""
            dosage_amt = str(rec.get("dosage_amount") or "").strip()
            dosage_unit = str(rec.get("dosage_unit") or "").strip()
            dosage_txt = f" | Dosage: {dosage_amt} {dosage_unit}".strip() if dosage_amt else ""
            crop_name = str(rec.get("crop") or "").strip()
            pest_name = str(rec.get("pest_disease") or "").strip()
            chem_name = str(rec.get("chemicals") or "").strip()

            if crop_name and crop_name not in crops_found:
                crops_found.append(crop_name)

            blocks.append(
                f"Q: {rec['question']}\n"
                f"A: {rec['best_answer']}{ban_note}\n"
                f"Crop: {crop_name or 'General'} | Pest/Disease: {pest_name or 'N/A'}"
                f"{f' | Chemical: {chem_name}' if chem_name else ''}"
                f"{dosage_txt}"
            )
            sources.append(
                {
                    "id": int(rec["id"]) if rec.get("id") is not None else None,
                    "question": str(rec["question"])[:140],
                    "crop": crop_name or None,
                    "pest": pest_name or None,
                    "has_banned_chemical": banned,
                }
            )

        return {
            "text": "\n\n---\n\n".join(blocks),
            "sources": sources,
            "crops": crops_found,
            "has_banned_chemical": any_banned,
        }

    except Exception as exc:
        logger.exception("DuckDB search failed")
        return {
            "text": f"Database search error: {exc}",
            "sources": [],
            "crops": [],
            "has_banned_chemical": False,
        }


def search_database(query: str, crop: str = "", pest: str = "") -> str:
    """Backwards-compatible string helper."""
    return search_database_structured(query=query, crop=crop, pest=pest)["text"]


# ── Real-Time Indian Agri News & Govt Subsidies (Krishi Salah) ────────────────
IST_TZ = timezone(timedelta(hours=5, minutes=30))
_SALAH_CACHE_TTL = 900  # 15 minutes
_SALAH_LOCK = threading.Lock()
_SALAH_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}

GOVT_SUBSIDIES: list[dict[str, Any]] = [
    {
        "id": "pm-kisan",
        "code": "PM-KISAN",
        "category": "income",
        "name_en": "PM Kisan Samman Nidhi",
        "name_hi": "पीएम किसान सम्मान निधि योजना",
        "benefit": "₹6,000 / Year DBT",
        "ministry": "Ministry of Agriculture & Farmers Welfare",
        "summary_en": "Direct income support of ₹6,000 per year in three equal ₹2,000 installments directly into farmers' Aadhaar-linked bank accounts.",
        "summary_hi": "भूमिधारक किसान परिवारों को हर वर्ष ₹6,000 (तीन ₹2,000 की किस्तों में) सीधे बैंक खाते में मिलते हैं।",
        "eligibility": "Cultivable landholding farmer families across India with completed e-KYC and Aadhaar bank seeding.",
        "documents": ["Aadhaar Card", "Land Record (खतौनी)", "Aadhaar-linked Bank Account"],
        "portal_url": "https://pmkisan.gov.in/",
        "helpline": "155261 / 011-24300606",
        "keywords": ["pm-kisan", "pm kisan", "kisan samman", "पीएम किसान", "सम्मान निधि", "किस्त"],
    },
    {
        "id": "pmfby",
        "code": "PMFBY",
        "category": "insurance",
        "name_en": "Pradhan Mantri Fasal Bima Yojana",
        "name_hi": "प्रधानमंत्री फसल बीमा योजना",
        "benefit": "1.5%–2% Low Premium",
        "ministry": "Ministry of Agriculture & Farmers Welfare",
        "summary_en": "Comprehensive crop insurance covering yield loss from drought, flood, hailstorm, pests, and post-harvest damage at capped 2% Kharif / 1.5% Rabi farmer premium.",
        "summary_hi": "सूखा, बाढ़, ओलावृष्टि, कीट प्रकोप व कटाई उपरांत नुकसान पर फसल सुरक्षा — खरीफ 2%, रबी 1.5% प्रीमियम।",
        "eligibility": "Both loanee (KCC) and non-loanee farmers cultivating notified crops in notified areas.",
        "documents": ["Aadhaar Card", "Sowing Certificate / बुवाई प्रमाण", "Land Record & Bank Passbook"],
        "portal_url": "https://pmfby.gov.in/",
        "helpline": "14447",
        "keywords": ["pmfby", "fasal bima", "crop insurance", "फसल बीमा", "बीमा योजना"],
    },
    {
        "id": "pm-kusum",
        "code": "PM-KUSUM",
        "category": "solar",
        "name_en": "PM-KUSUM Solar Pump Subsidy",
        "name_hi": "पीएम कुसुम सोलर पंप सब्सिडी",
        "benefit": "60%–90% Solar Subsidy",
        "ministry": "Ministry of New & Renewable Energy (MNRE)",
        "summary_en": "Subsidized standalone off-grid solar agriculture pumps (up to 7.5 HP) and grid-connected pump solarization with 30% Central + 30%+ State subsidy.",
        "summary_hi": "सिंचाई के लिए 3 से 7.5 HP तक सोलर पंप पर केंद्र व राज्य सरकार की 60%–90% तक सब्सिडी व अतिरिक्त बिजली बिक्री आय।",
        "eligibility": "Individual farmers, Farmer Producer Organizations (FPOs), and water user associations.",
        "documents": ["Aadhaar Card", "Land Ownership Papers", "Bank Passbook", "Water Source Proof"],
        "portal_url": "https://pmkusum.mnre.gov.in/",
        "helpline": "1800-180-3333",
        "keywords": ["kusum", "pm-kusum", "solar pump", "सोलर पंप", "कुसुम", "urjadata"],
    },
    {
        "id": "smam",
        "code": "SMAM",
        "category": "machinery",
        "name_en": "Krishi Yantra & Kisan Drone Subsidy",
        "name_hi": "कृषि यंत्र एवं ड्रोन सब्सिडी (SMAM)",
        "benefit": "40%–80% Machinery Aid",
        "ministry": "Dept. of Agriculture & Farmers Welfare",
        "summary_en": "Financial assistance of 40%–50% for individual farmers (and up to 80% for Custom Hiring Centres / FPOs) on tractors, power tillers, sprayers, and Kisan Drones.",
        "summary_hi": "ट्रैक्टर, रोटावेटर, पावर टिलर, स्प्रेयर और किसान ड्रोन की खरीद पर 40% से 80% तक सब्सिडी।",
        "eligibility": "Small/marginal farmers, SC/ST/women farmers (higher slab), and registered FPOs via state DBT portals.",
        "documents": ["Aadhaar Card", "Land Record", "Caste Certificate (if applicable)", "Dealer Quotation"],
        "portal_url": "https://agrimachinery.nic.in/",
        "helpline": "1800-180-1551",
        "keywords": ["smam", "machinery", "tractor", "drone", "कृषि यंत्र", "यंत्र", "सब्सिडी", "ड्रोन"],
    },
    {
        "id": "pmksy",
        "code": "PMKSY",
        "category": "irrigation",
        "name_en": "Per Drop More Crop (Micro-Irrigation)",
        "name_hi": "प्रति बूंद अधिक फसल (ड्रिप/स्प्रिंकलर)",
        "benefit": "45%–55%+ Irrigation Aid",
        "ministry": "Ministry of Agriculture & Farmers Welfare",
        "summary_en": "Subsidy of 55% for small/marginal farmers and 45% for others (plus state top-ups up to 75%–90%) on drip and sprinkler irrigation systems.",
        "summary_hi": "ड्रिप और स्प्रिंकलर सिंचाई सिस्टम लगवाने पर छोटे किसानों को 55% और राज्यों द्वारा अतिरिक्त सब्सिडी।",
        "eligibility": "Farmers with reliable irrigation water source and registered agricultural land.",
        "documents": ["Aadhaar Card", "Land Record (7/12 or Khatauni)", "Bank Passbook", "Quotation"],
        "portal_url": "https://pmksy.gov.in/",
        "helpline": "1800-180-1551",
        "keywords": ["pmksy", "micro-irrigation", "drip", "sprinkler", "सिंचाई", "ड्रिप", "स्प्रिंकलर"],
    },
    {
        "id": "kcc",
        "code": "KCC",
        "category": "credit",
        "name_en": "Kisan Credit Card (4% Crop Loan)",
        "name_hi": "किसान क्रेडिट कार्ड (4% ब्याज ऋण)",
        "benefit": "4% Effective Interest",
        "ministry": "Ministry of Finance / Agriculture",
        "summary_en": "Collateral-free short-term crop credit up to ₹2 lakh (total KCC subvention up to ₹3 lakh) at 7% minus 3% prompt repayment incentive = 4% net interest.",
        "summary_hi": "समय पर भुगतान करने वाले किसानों को ₹3 लाख तक का फसल, पशुपालन व मत्स्य ऋण मात्र 4% वार्षिक ब्याज पर।",
        "eligibility": "Owner cultivators, tenant farmers, oral lessees, SHGs, dairy & fisheries farmers.",
        "documents": ["KCC Form", "Aadhaar & PAN", "Land/Lease Proof", "Passport Photos"],
        "portal_url": "https://www.myscheme.gov.in/schemes/kcc",
        "helpline": "1800-180-1551",
        "keywords": ["kcc", "kisan credit card", "crop loan", "किसान क्रेडिट कार्ड", "क्रेडिट कार्ड", "ऋण"],
    },
    {
        "id": "pkvy",
        "code": "PKVY / SHC",
        "category": "organic",
        "name_en": "Soil Health Card & Organic Farming",
        "name_hi": "मृदा स्वास्थ्य कार्ड एवं जैविक खेती (PKVY)",
        "benefit": "Free Soil Test + ₹50,000/ha",
        "ministry": "Ministry of Agriculture & Farmers Welfare",
        "summary_en": "Free NPK/micronutrient soil testing with crop-wise fertilizer prescriptions, plus ₹50,000/ha cluster support over 3 years under PKVY organic farming.",
        "summary_hi": "निःशुल्क मिट्टी जांच व उर्वरक सलाह, तथा जैविक खेती समूहों के लिए ₹50,000 प्रति हेक्टेयर सहायता।",
        "eligibility": "All farmers via local KVK / state agriculture department; cluster groups of 20+ ha for PKVY.",
        "documents": ["Aadhaar Card", "Soil Sample Details / Land Record"],
        "portal_url": "https://soilhealth.dac.gov.in/",
        "helpline": "1800-180-1551",
        "keywords": ["soil health", "pkvy", "organic", "मृदा स्वास्थ्य", "जैविक खेती", "मिट्टी जांच"],
    },
    {
        "id": "nbs-dbt",
        "code": "Fertilizer DBT",
        "category": "fertilizer",
        "name_en": "Urea, DAP & Nano-Urea DBT Subsidy",
        "name_hi": "उर्वरक डीबीटी सब्सिडी (यूरिया / डीएपी)",
        "benefit": "Subsidized PoS Rate",
        "ministry": "Department of Fertilizers",
        "summary_en": "Statutory subsidized retail rates on Neem-coated Urea, DAP, MOP, and NPK fertilizers purchased through Aadhaar-authenticated PoS dealers.",
        "summary_hi": "पीओएस मशीन पर आधार सत्यापन से नीम-लेपित यूरिया, डीएपी और एनपीके उर्वरक सरकारी सब्सिडी दर पर उपलब्ध।",
        "eligibility": "All farmers purchasing fertilizers from licensed PACS / retail PoS centers.",
        "documents": ["Aadhaar Authentication at PoS Retailer"],
        "portal_url": "https://urvarak.nic.in/",
        "helpline": "1800-115-501",
        "keywords": ["fertilizer", "urea", "dap", "nano urea", "उर्वरक", "यूरिया", "डीएपी", "खाद"],
    },
]

RSS_SOURCES: list[dict[str, str]] = [
    {
        "id": "subsidy_en",
        "category": "subsidy",
        "lang": "en",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote('(PM-KISAN OR PMFBY OR PM-KUSUM OR "agriculture subsidy" OR "Kisan Credit Card" OR "Krishi Yantra") India when:14d')
        + "&hl=en-IN&gl=IN&ceid=IN:en",
    },
    {
        "id": "subsidy_hi",
        "category": "subsidy",
        "lang": "hi",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote("पीएम किसान OR फसल बीमा योजना OR कृषि यंत्र सब्सिडी OR सोलर पंप योजना OR किसान सम्मान निधि when:14d")
        + "&hl=hi&gl=IN&ceid=IN:hi",
    },
    {
        "id": "news_en",
        "category": "news",
        "lang": "en",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote("Indian agriculture OR MSP OR ICAR OR Kharif OR Rabi farmer India when:7d")
        + "&hl=en-IN&gl=IN&ceid=IN:en",
    },
    {
        "id": "news_hi",
        "category": "news",
        "lang": "hi",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote("भारतीय कृषि OR किसान समाचार OR एमएसपी OR रबी फसल OR खरीफ फसल when:10d")
        + "&hl=hi&gl=IN&ceid=IN:hi",
    },
    {
        "id": "krishijagran",
        "category": "news",
        "lang": "en",
        "url": "https://krishijagran.com/feeds/rss/",
    },
]

REGIONAL_NEWS_SPECS: dict[str, dict[str, str]] = {
    "bn": {
        "id": "news_bn", "category": "news", "lang": "bn",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote("কৃষি OR কৃষক OR ধান OR ফসল বিমা when:30d") + "&hl=bn&gl=IN&ceid=IN:bn",
    },
    "mr": {
        "id": "news_mr", "category": "news", "lang": "mr",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote("शेती OR शेतकरी OR पीक विमा OR कृषी अनुदान when:30d") + "&hl=mr&gl=IN&ceid=IN:mr",
    },
    "pa": {
        "id": "news_pa", "category": "news", "lang": "pa",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote("ਖੇਤੀਬਾੜੀ OR ਕਿਸਾਨ OR ਫਸਲ OR ਸਬਸਿਡੀ when:30d") + "&hl=pa&gl=IN&ceid=IN:pa",
    },
    "gu": {
        "id": "news_gu", "category": "news", "lang": "gu",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote('ખેતી OR ખેડૂત OR કૃષિ OR "પાક વીમો" OR સબસીડી when:30d') + "&hl=gu&gl=IN&ceid=IN:gu",
    },
    "ta": {
        "id": "news_ta", "category": "news", "lang": "ta",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote("விவசாயம் OR விவசாயிகள் OR பயிர் காப்பீடு OR மானியம் when:30d") + "&hl=ta&gl=IN&ceid=IN:ta",
    },
    "te": {
        "id": "news_te", "category": "news", "lang": "te",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote("వ్యవసాయం OR రైతులు OR పంట బీమా OR సబ్సిడీ when:30d") + "&hl=te&gl=IN&ceid=IN:te",
    },
    "kn": {
        "id": "news_kn", "category": "news", "lang": "kn",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote("ರೈತ OR ಕೃಷಿ OR ಬೆಳೆ") + "&hl=kn&gl=IN&ceid=IN:en",
    },
}

_REGIONAL_CACHE: dict[str, dict[str, Any]] = {}


def fetch_regional_news(lang_code: str, force: bool = False) -> list[dict[str, Any]]:
    """Fetch & cache real-time agricultural headlines for regional Indian languages."""
    spec = REGIONAL_NEWS_SPECS.get(lang_code)
    if not spec:
        return []
    now = time.time()
    with _SALAH_LOCK:
        entry = _REGIONAL_CACHE.get(lang_code)
        if not force and entry and (now - float(entry.get("ts", 0.0))) < _SALAH_CACHE_TTL:
            return list(entry.get("items", []))
    items = _fetch_single_rss(spec)
    items.sort(key=lambda x: x["published_ts"], reverse=True)
    with _SALAH_LOCK:
        _REGIONAL_CACHE[lang_code] = {"ts": now, "items": items}
    return items


_JUNK_TITLE_PATTERNS = (
    r"^press note details",
    r"^\d{1,2}/\d{1,2}/\d{2,4}\s*\|",
    r"^pib$",
)

_SUBSIDY_KEYWORDS = (
    "pm-kisan", "pm kisan", "pmfby", "fasal bima", "kusum", "subsidy", "scheme",
    "yojana", "kcc", "kisan credit", "smam", "pmksy", "msp", "dbt", "grant",
    "सब्सिडी", "योजना", "बीमा", "किस्त", "पीएम किसान", "सम्मान निधि", "अनुदान", "ऋण",
)


def _clean_rss_text(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def _format_time_ago(pub_dt: datetime | None) -> str:
    if not pub_dt:
        return "Recent"
    now = datetime.now(timezone.utc)
    diff = now - pub_dt.astimezone(timezone.utc)
    secs = max(0, int(diff.total_seconds()))
    if secs < 3600:
        return f"{max(1, secs // 60)}m ago"
    if secs < 86400:
        return f"{secs // 3600}h ago"
    days = secs // 86400
    if days <= 7:
        return f"{days}d ago"
    return pub_dt.astimezone(IST_TZ).strftime("%d %b")


def _match_scheme_code(text: str) -> str | None:
    low = text.lower()
    for sch in GOVT_SUBSIDIES:
        if any(kw in low for kw in sch["keywords"]):
            return sch["code"]
    return None


def _fetch_single_rss(spec: dict[str, str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        req = urllib.request.Request(
            spec["url"],
            headers={"User-Agent": "Mozilla/5.0 (compatible; KrishiMitra/2.1)"},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            payload = resp.read()
        root = ET.fromstring(payload)
        for node in root.findall(".//item")[:14]:
            raw_title = _clean_rss_text(node.findtext("title", ""))
            link = (node.findtext("link") or "").strip()
            source = _clean_rss_text(node.findtext("source", ""))
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = _clean_rss_text(node.findtext("description", ""))

            # Strip trailing " - SourceName" from Google News titles
            if " - " in raw_title and source:
                title = raw_title.rsplit(" - ", 1)[0].strip()
            elif spec["id"] != "krishijagran" and " - " in raw_title:
                parts = raw_title.rsplit(" - ", 1)
                title, source = parts[0].strip(), parts[1].strip()
            else:
                title = raw_title
                if not source and spec["id"] == "krishijagran":
                    source = "Krishi Jagran"

            if len(title) < 18:
                continue
            if any(re.match(pat, title, re.IGNORECASE) for pat in _JUNK_TITLE_PATTERNS):
                continue

            # Avoid duplicating title inside summary
            if not desc or desc.lower().startswith(title[:28].lower()):
                summary = ""
            else:
                summary = (desc[:165].rsplit(" ", 1)[0] + "...") if len(desc) > 165 else desc

            pub_dt: datetime | None = None
            pub_ts = 0.0
            if pub_raw:
                try:
                    pub_dt = parsedate_to_datetime(pub_raw)
                    if pub_dt.tzinfo is None:
                        pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                    pub_ts = pub_dt.timestamp()
                except Exception:
                    pub_dt = None

            combined_low = f"{title} {summary}".lower()
            is_subsidy = spec["category"] == "subsidy" or any(
                kw in combined_low for kw in _SUBSIDY_KEYWORDS
            )
            scheme_code = _match_scheme_code(combined_low)
            is_official = any(
                dom in (source or "").lower()
                for dom in ("pib.gov.in", "dd news", "icar", "agricoop", "gov.in")
            )

            items.append(
                {
                    "title": title,
                    "summary": summary,
                    "source": source or "India Agri Desk",
                    "url": link,
                    "lang": spec["lang"],
                    "category": "subsidy" if is_subsidy else "news",
                    "scheme_code": scheme_code,
                    "is_official": is_official,
                    "published_ts": pub_ts,
                    "published_label": _format_time_ago(pub_dt),
                }
            )
    except Exception as exc:
        logger.warning("RSS feed %s failed: %s", spec["id"], exc)
    return items


def fetch_krishi_salah_feed(force: bool = False) -> dict[str, Any]:
    """Fetch & cache real-time Indian agriculture news and government scheme updates."""
    now = time.time()
    with _SALAH_LOCK:
        cached = _SALAH_CACHE.get("data")
        if (
            not force
            and cached is not None
            and (now - float(_SALAH_CACHE.get("ts", 0.0))) < _SALAH_CACHE_TTL
        ):
            return cached

    all_items: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for batch in pool.map(_fetch_single_rss, RSS_SOURCES):
            all_items.extend(batch)

    # Deduplicate by normalized prefix & sort newest first
    deduped: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    all_items.sort(key=lambda x: x["published_ts"], reverse=True)
    for item in all_items:
        norm = re.sub(r"[^a-z0-9\u0900-\u097F]+", "", item["title"].lower())[:52]
        if norm and norm not in seen_keys:
            seen_keys.add(norm)
            deduped.append(item)

    now_ist = datetime.now(IST_TZ).strftime("%d %b %Y, %I:%M %p IST")
    live_ok = len(deduped) > 0

    # Fallback curated advisories only if all live RSS requests fail
    if not deduped:
        deduped = [
            {
                "title": "Check PM-KISAN e-KYC & Land Seeding Status Before Next Installment",
                "summary": "Verify Aadhaar bank seeding and e-KYC on pmkisan.gov.in to prevent installment holds.",
                "source": "KrishiMitra Advisory Desk",
                "url": "https://pmkisan.gov.in/",
                "lang": "en",
                "category": "subsidy",
                "scheme_code": "PM-KISAN",
                "is_official": True,
                "published_ts": now,
                "published_label": "Verified Guide",
            },
            {
                "title": "रबी एवं खरीफ फसलों के लिए PM फसल बीमा (PMFBY) समय-सीमा जांचें",
                "summary": "अधिसूचित फसलों के लिए 1.5% से 2% प्रीमियम पर फसल बीमा सुरक्षा प्राप्त करें।",
                "source": "KrishiMitra Advisory Desk",
                "url": "https://pmfby.gov.in/",
                "lang": "hi",
                "category": "subsidy",
                "scheme_code": "PMFBY",
                "is_official": True,
                "published_ts": now - 60,
                "published_label": "Verified Guide",
            },
        ]

    # Attach live news count & latest headline to each govt subsidy card
    enriched_subsidies: list[dict[str, Any]] = []
    for sch in GOVT_SUBSIDIES:
        matched = [
            it for it in deduped
            if it.get("scheme_code") == sch["code"]
            or any(kw in it["title"].lower() for kw in sch["keywords"])
        ]
        enriched_subsidies.append(
            {
                **sch,
                "live_updates": matched[:2],
            }
        )

    result = {
        "updated_at_ist": now_ist,
        "live_status": "live" if live_ok else "fallback",
        "total_items": len(deduped),
        "news_items": deduped[:36],
        "subsidies": enriched_subsidies,
    }

    with _SALAH_LOCK:
        _SALAH_CACHE["ts"] = now
        _SALAH_CACHE["data"] = result

    return result


def search_live_agri_salah(query: str, focus: str = "all") -> str:
    """Format live Indian news + govt subsidies context for LLM tool calling."""
    data = fetch_krishi_salah_feed(force=False)
    tokens = [
        t for t in re.findall(r"[\w\u0900-\u097F-]+", (query or "").lower())
        if len(t) >= 2
    ]

    parts: list[str] = [f"Live Data Snapshot ({data['updated_at_ist']}):"]

    if focus in ("all", "subsidies"):
        matched_sch = []
        for sch in data["subsidies"]:
            hay = f"{sch['code']} {sch['name_en']} {sch['name_hi']} {sch['summary_en']} {sch['summary_hi']} {' '.join(sch['keywords'])}".lower()
            score = sum(1 for t in tokens if t in hay)
            if score > 0 or not tokens:
                matched_sch.append((score, sch))
        matched_sch.sort(key=lambda x: x[0], reverse=True)
        top_sch = [s for _, s in matched_sch[:3]] or data["subsidies"][:3]

        parts.append("VERIFIED INDIAN GOVT FARMER SCHEMES:")
        for s in top_sch:
            parts.append(
                f"- {s['code']} ({s['name_en']} / {s['name_hi']}): {s['benefit']} | "
                f"{s['summary_en']} | Eligibility: {s['eligibility']} | "
                f"Docs: {', '.join(s['documents'])} | Official Portal: {s['portal_url']} | Helpline: {s['helpline']}"
            )

    if focus in ("all", "news"):
        matched_news = []
        for it in data["news_items"]:
            hay = f"{it['title']} {it['summary']} {it['source']} {it.get('scheme_code') or ''}".lower()
            score = sum(1 for t in tokens if t in hay)
            matched_news.append((score, it))
        matched_news.sort(key=lambda x: (x[0], x[1]["published_ts"]), reverse=True)
        top_news = [n for _, n in matched_news[:5]]
        parts.append("LATEST REAL-TIME INDIAN AGRI & SCHEME NEWS:")
        for n in top_news:
            parts.append(
                f"- [{n['published_label']} | {n['source']}] {n['title']}"
                + (f" — {n['summary']}" if n["summary"] else "")
            )

    return "\n".join(parts)


def _detect_banned_mention(text: str) -> list[str]:
    low = text.lower()
    found = [chem for chem in sorted(BANNED_CHEMICALS_INDIA) if chem in low]
    for hi_name, en_name in BANNED_HINDI_ALIASES.items():
        if hi_name in text and en_name not in found:
            found.append(en_name)
    return found


def _detect_language_code(text: str) -> str:
    """Detect user's Indian language from Unicode script blocks + Marathi cues."""
    counts = {
        "dev": sum(1 for c in text if "\u0900" <= c <= "\u097F"),
        "bn": sum(1 for c in text if "\u0980" <= c <= "\u09FF"),
        "pa": sum(1 for c in text if "\u0A00" <= c <= "\u0A7F"),
        "gu": sum(1 for c in text if "\u0A80" <= c <= "\u0AFF"),
        "ta": sum(1 for c in text if "\u0B80" <= c <= "\u0BFF"),
        "te": sum(1 for c in text if "\u0C00" <= c <= "\u0C7F"),
        "kn": sum(1 for c in text if "\u0C80" <= c <= "\u0CFF"),
    }
    best_code, best_cnt = max(counts.items(), key=lambda kv: kv[1])
    if best_cnt < 2:
        return "en"
    if best_code == "dev":
        return "mr" if any(cue in text for cue in _MARATHI_CUES) else "hi"
    return best_code


def _build_followups(crops: list[str], lang_code: str, has_banned: bool) -> list[str]:
    crop_label = crops[0].title() if crops else ""
    if lang_code == "hi":
        items = (
            [f"{crop_label} में जैविक और सुरक्षित कीट नियंत्रण कैसे करें?", f"{crop_label} के लिए खाद और सिंचाई का सही समय क्या है?"]
            if crop_label
            else ["बैंगन में फल छेदक कीट का सुरक्षित इलाज बताएं", "PM-KISAN और सोलर पंप सब्सिडी की जानकारी दें"]
        )
        if has_banned:
            items.append("प्रतिबंधित कीटनाशकों के सुरक्षित और कानूनी विकल्प क्या हैं?")
        return items[:3]
    if lang_code == "bn":
        return [
            "জৈব পদ্ধতিতে নিম তেল দিয়ে পোকা দমন কীভাবে করব?",
            "PM-KISAN ও শস্য বিমা (PMFBY) যোজনার সুবিধা কীভাবে পাব?",
            "নিষিদ্ধ কীটনাশকের নিরাপদ বিকল্প কী কী?",
        ]
    if lang_code == "mr":
        return [
            "सेंद्रिय पद्धतीने निंबोळी तेलाचा वापर कसा करावा?",
            "PM-KISAN व पीक विमा (PMFBY) योजनेसाठी पात्रता काय आहे?",
            "बंदी असलेल्या कीटकनाशकांना सुरक्षित पर्याय कोणते?",
        ]
    if lang_code == "pa":
        return [
            "ਜੈਵਿਕ ਤਰੀਕੇ ਨਾਲ ਨਿੰਮ ਦੇ ਤੇਲ ਦੀ ਵਰਤੋਂ ਕਿਵੇਂ ਕਰੀਏ?",
            "PM-KISAN ਅਤੇ PM-KUSUM ਸੋਲਰ ਪੰਪ ਸਬਸਿਡੀ ਦੀ ਜਾਣਕਾਰੀ ਦਿਓ",
            "ਪਾਬੰਦੀਸ਼ੁਦਾ ਕੀਟਨਾਸ਼ਕਾਂ ਦੇ ਸੁਰੱਖਿਅਤ ਬਦਲ ਕੀ ਹਨ?",
        ]
    if lang_code == "gu":
        return [
            "ઓર્ગેનિક ખેતીમાં લીમડાના તેલનો ઉપયોગ કેવી રીતે કરવો?",
            "PM-KISAN અને પાક વીમા યોજનાની પાત્રતા અને લાભ જણાવો",
            "પ્રતિબંધિત જંતુનાશકોના સુરક્ષિત વિકલ્પો કયા છે?",
        ]
    if lang_code == "ta":
        return [
            "இயற்கை முறையில் வேப்ப எண்ணெய் பூச்சி கட்டுப்பாடு எப்படி செய்வது?",
            "PM-KISAN மற்றும் பயிர் காப்பீட்டுத் திட்டம் (PMFBY) விவரம் என்ன?",
            "தடைசெய்யப்பட்ட பூச்சிக்கொல்லிகளுக்கு பாதுகாப்பான மாற்றுகள் எவை?",
        ]
    if lang_code == "te":
        return [
            "సేంద్రీయ పద్ధతిలో వేప నూనెతో పురుగుల నివారణ ఎలా చేయాలి?",
            "PM-KISAN మరియు పంట బీమా (PMFBY) పథకం వివరాలు చెప్పండి",
            "నిషేధిత పురుగుమందులకు సురక్షితమైన ప్రత్యామ్నాయాలు ఏవి?",
        ]
    if lang_code == "kn":
        return [
            "ಸಾವಯವ ಕೃಷಿಯಲ್ಲಿ ಬೇವಿನ ಎಣ್ಣೆಯಿಂದ ಕೀಟ ನಿಯಂತ್ರಣ ಹೇಗೆ ಮಾಡುವುದು?",
            "PM-KISAN ಮತ್ತು ಬೆಳೆ ವಿಮೆ (PMFBY) ಯೋಜನೆಯ ವಿವರಗಳನ್ನು ತಿಳಿಸಿ",
            "ನಿಷೇಧಿತ ಕೀಟನಾಶಕಗಳಿಗೆ ಸುರಕ್ಷಿತ ಪರ್ಯಾಯಗಳು ಯಾವುವು?",
        ]

    items = []
    if crop_label:
        items.append(f"What are safe organic controls for {crop_label}?")
        items.append(f"Best fertilizer schedule and irrigation tips for {crop_label}?")
    else:
        items.append("Safe legal alternatives to banned pesticides in India?")
        items.append("How to apply for PM-KISAN and solar pump subsidy?")
    if has_banned:
        items.append("List legal alternatives to banned pesticides in India")
    return items[:3]


# ── Request / Response Models ─────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    history: list[dict[str, str]] = Field(default_factory=list)
    language: Literal["auto", "en", "hi", "bn", "mr", "pa", "gu", "ta", "te", "kn", "bilingual"] = "auto"


class ChatSource(BaseModel):
    id: int | None = None
    question: str
    crop: str | None = None
    pest: str | None = None
    has_banned_chemical: bool = False


class ChatResponse(BaseModel):
    reply: str
    sources_used: bool
    sources: list[ChatSource] = Field(default_factory=list)
    crop_detected: str | None = None
    has_banned_warning: bool = False
    suggested_followups: list[str] = Field(default_factory=list)
    mode: str = "rag-llm"
    latency_ms: int = 0


def _sanitize_history(raw_history: list[dict[str, str]]) -> list[dict[str, str]]:
    clean: list[dict[str, str]] = []
    for item in raw_history[-8:]:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            clean.append({"role": role, "content": content.strip()[:800]})
    return clean


def _format_fallback_reply(db_res: dict[str, Any], is_hindi: bool) -> str:
    """Format a clean user-facing answer from DuckDB when LLM is unavailable."""
    raw = db_res["text"]
    if "No relevant records" in raw or "Database not found" in raw:
        if is_hindi:
            return (
                "क्षमा करें, मुझे इस प्रश्न से जुड़ा सटीक रिकॉर्ड डेटाबेस में नहीं मिला।\n\n"
                "- कृपया फसल का नाम और समस्या (जैसे: **धान ब्लास्ट**, **बैंगन छेदक**, **सरसों माहू**) लिखकर दोबारा पूछें।\n"
                "- 📍 अधिक जानकारी के लिए अपने नजदीकी **कृषि विज्ञान केंद्र (KVK)** से संपर्क करें।"
            )
        return (
            "I couldn't find an exact match in the knowledge base for that query.\n\n"
            "- Try naming the specific crop and issue (for example: **brinjal borer**, **rice blast**, or **mustard aphid**).\n"
            "- 📍 For local field verification, contact your nearest **Krishi Vigyan Kendra (KVK)**."
        )

    first = raw.split("---")[0].strip()
    lines = [ln.strip() for ln in first.splitlines() if ln.strip()]
    q_line = next((ln[2:].strip() for ln in lines if ln.startswith("Q:")), "")
    a_line = next((ln[2:].strip() for ln in lines if ln.startswith("A:")), first)
    meta_line = next((ln for ln in lines if ln.startswith("Crop:")), "")

    warning = ""
    if db_res["has_banned_chemical"]:
        warning = "⚠️ **चेतावनी / Warning:** इस रिकॉर्ड में भारत में प्रतिबंधित कीटनाशक का उल्लेख है। कृपया सुरक्षित कानूनी विकल्प के लिए KVK से सलाह लें।\n\n"

    return (
        f"{warning}**संबंधित कृषि सलाह / Advisory Match:**\n"
        f"{f'*({q_line})*\n\n' if q_line else ''}"
        f"{a_line}\n\n"
        f"{f'📌 {meta_line}\n\n' if meta_line else ''}"
        "📍 अधिक जानकारी के लिए अपने नजदीकी **कृषि विज्ञान केंद्र (KVK)** से संपर्क करें।"
    )


def _run_chat_sync(body: ChatRequest) -> ChatResponse:
    started = time.perf_counter()
    user_msg = body.message.strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    detected_lang = _detect_language_code(user_msg)
    target_lang = detected_lang if body.language == "auto" else ("hi" if body.language == "bilingual" else body.language)
    prefer_hindi = target_lang == "hi"
    banned_in_query = _detect_banned_mention(user_msg)

    if not llm:
        db_res = search_database_structured(user_msg)
        has_banned = db_res["has_banned_chemical"] or bool(banned_in_query)
        reply = _format_fallback_reply(db_res, prefer_hindi)
        return ChatResponse(
            reply=reply,
            sources_used=bool(db_res["sources"]),
            sources=[ChatSource(**s) for s in db_res["sources"][:3]],
            crop_detected=db_res["crops"][0] if db_res["crops"] else None,
            has_banned_warning=has_banned,
            suggested_followups=_build_followups(db_res["crops"], target_lang, has_banned),
            mode="db-fallback",
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    lang_instruction = ""
    if body.language == "bilingual":
        lang_instruction = "\n\n[User preference: Give a concise Hindi summary followed by an English summary.]"
    elif target_lang in LANGUAGE_PROFILES:
        lang_instruction = f"\n\n[User preference: {LANGUAGE_PROFILES[target_lang]['instruction']}]"

    messages: list[Any] = [
        {"role": "system", "content": SYSTEM_PROMPT + lang_instruction}
    ]
    messages.extend(_sanitize_history(body.history))
    messages.append({"role": "user", "content": user_msg})

    sources_used = False
    collected_sources: list[dict[str, Any]] = []
    crops_detected: list[str] = []
    has_banned = bool(banned_in_query)
    mode = "rag-llm"

    try:
        first_resp = llm.chat.completions.create(
            model=DEPLOYMENT,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            max_tokens=450,
            temperature=0.25,
        )
        msg = first_resp.choices[0].message

        if msg.tool_calls:
            sources_used = True
            tool_messages: list[dict[str, Any]] = []
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {"query": user_msg}

                if tc.function.name == "search_live_agri_salah":
                    salah_ctx = search_live_agri_salah(
                        query=str(args.get("query") or user_msg),
                        focus=str(args.get("focus") or "all"),
                    )
                    collected_sources.append(
                        {
                            "id": None,
                            "question": "Live Indian Agri News & Govt Subsidies (krishimitra/live)",
                            "crop": "Govt Schemes & News",
                            "pest": str(args.get("focus") or "live"),
                            "has_banned_chemical": False,
                        }
                    )
                    tool_content = salah_ctx
                else:
                    db_res = search_database_structured(
                        query=str(args.get("query") or user_msg),
                        crop=str(args.get("crop") or ""),
                        pest=str(args.get("pest") or ""),
                    )
                    collected_sources.extend(db_res["sources"])
                    for c in db_res["crops"]:
                        if c not in crops_detected:
                            crops_detected.append(c)
                    if db_res["has_banned_chemical"]:
                        has_banned = True
                    tool_content = db_res["text"]

                tool_messages.append(
                    {
                        "tool_call_id": tc.id,
                        "role": "tool",
                        "content": tool_content,
                    }
                )

            messages.append(msg)
            messages.extend(tool_messages)

            final_resp = llm.chat.completions.create(
                model=DEPLOYMENT,
                messages=messages,
                max_tokens=420,
                temperature=0.25,
            )
            reply = (final_resp.choices[0].message.content or "").strip()
        else:
            reply = (msg.content or "").strip()

        if not reply:
            raise ValueError("Empty reply from LLM")

        if "⚠️" in reply or "प्रतिबंधित" in reply or "banned in india" in reply.lower():
            has_banned = True

    except Exception as exc:
        logger.warning("Azure OpenAI call failed, falling back to DuckDB: %s", exc)
        mode = "db-fallback"
        db_res = search_database_structured(user_msg)
        collected_sources = db_res["sources"]
        crops_detected = db_res["crops"]
        has_banned = has_banned or db_res["has_banned_chemical"]
        sources_used = bool(collected_sources)
        reply = _format_fallback_reply(db_res, prefer_hindi)

    # Deduplicate sources by ID
    dedup_sources: list[ChatSource] = []
    seen_ids: set[Any] = set()
    for src in collected_sources:
        sid = src.get("id")
        if sid not in seen_ids:
            seen_ids.add(sid)
            dedup_sources.append(ChatSource(**src))

    return ChatResponse(
        reply=reply,
        sources_used=sources_used,
        sources=dedup_sources[:3],
        crop_detected=crops_detected[0] if crops_detected else None,
        has_banned_warning=has_banned,
        suggested_followups=_build_followups(crops_detected, target_lang, has_banned),
        mode=mode,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )


# ── API Endpoints ─────────────────────────────────────────────────────────────
@app.post("/api/chat", response_model=ChatResponse)
@limiter.limit("25/minute")
async def chat(request: Request, body: ChatRequest):
    return await asyncio.to_thread(_run_chat_sync, body)


@app.get("/api/health")
async def health():
    db_ok = DB_PATH.exists()
    record_count = 0
    if db_ok:
        try:
            con = duckdb.connect(str(DB_PATH), read_only=True)
            record_count = int(con.execute("SELECT COUNT(*) FROM qna").fetchone()[0])
            con.close()
        except Exception as exc:
            logger.warning("Health check DuckDB query failed: %s", exc)
            db_ok = False

    llm_ok = llm is not None
    cfg = _get_callback_config()
    return {
        "status": "ok",
        "database": "connected" if db_ok else "missing — run scripts/ingest.py",
        "record_count": record_count,
        "llm": "connected" if llm_ok else "not configured — set AZURE_OPENAI_* env vars",
        "deployment": DEPLOYMENT if llm_ok else None,
        "callback_mode": cfg["delivery_mode"],
        "version": "2.1.0",
    }


@app.get("/api/stats")
async def stats():
    """Return high-level agricultural knowledge base metrics for UI badges."""
    if not DB_PATH.exists():
        return {"available": False, "total_qna": 0, "top_crops": [], "top_pests": []}

    def _query_stats() -> dict[str, Any]:
        con = duckdb.connect(str(DB_PATH), read_only=True)
        total, crops_cnt, pests_cnt, banned_cnt = con.execute("""
            SELECT
                COUNT(*),
                COUNT(DISTINCT NULLIF(crop, '')),
                COUNT(DISTINCT NULLIF(pest_disease, '')),
                SUM(CASE WHEN has_banned_chemical THEN 1 ELSE 0 END)
            FROM qna
        """).fetchone()
        top_crops = con.execute("""
            SELECT crop, COUNT(*) AS cnt
            FROM qna
            WHERE crop != ''
            GROUP BY crop
            ORDER BY cnt DESC
            LIMIT 8
        """).fetchall()
        top_pests = con.execute("""
            SELECT pest_disease, COUNT(*) AS cnt
            FROM qna
            WHERE pest_disease != ''
            GROUP BY pest_disease
            ORDER BY cnt DESC
            LIMIT 8
        """).fetchall()
        con.close()
        return {
            "available": True,
            "total_qna": int(total),
            "distinct_crops": int(crops_cnt),
            "distinct_pests": int(pests_cnt),
            "banned_flags_monitored": int(banned_cnt or 0),
            "top_crops": [{"name": c, "count": int(n)} for c, n in top_crops],
            "top_pests": [{"name": p, "count": int(n)} for p, n in top_pests],
        }

    return await asyncio.to_thread(_query_stats)


@app.get("/api/krishi-salah")
async def krishi_salah(
    category: Literal["all", "news", "subsidy"] = "all",
    lang: Literal["all", "en", "hi", "bn", "mr", "pa", "gu", "ta", "te", "kn"] = "all",
    q: str = "",
    force: bool = False,
):
    """Real-time Indian agriculture news and Government farmer subsidies directory."""
    data = await asyncio.to_thread(fetch_krishi_salah_feed, force)
    q_low = q.strip().lower()

    if lang in REGIONAL_NEWS_SPECS:
        news = await asyncio.to_thread(fetch_regional_news, lang, force)
        if category == "subsidy":
            subsidy_only = [it for it in news if it["category"] == "subsidy"]
            news = subsidy_only or news
    else:
        news = data["news_items"]
        if category != "all":
            news = [it for it in news if it["category"] == category]
        if lang != "all":
            news = [it for it in news if it["lang"] == lang]
    if q_low:
        news = [
            it for it in news
            if q_low in it["title"].lower()
            or q_low in it["summary"].lower()
            or q_low in it["source"].lower()
            or q_low in (it.get("scheme_code") or "").lower()
        ]

    subsidies = data["subsidies"]
    if q_low:
        subsidies = [
            s for s in subsidies
            if q_low in s["code"].lower()
            or q_low in s["name_en"].lower()
            or q_low in s["name_hi"].lower()
            or q_low in s["summary_en"].lower()
            or q_low in s["summary_hi"].lower()
            or any(q_low in kw for kw in s["keywords"])
        ]

    return {
        "updated_at_ist": data["updated_at_ist"],
        "live_status": data["live_status"],
        "news_count": len(news),
        "subsidy_count": len(subsidies),
        "news": news[:18],
        "subsidies": subsidies,
    }


@app.get("/api/subsidies")
async def subsidies_list(category: str = "all", q: str = ""):
    """Official Indian government farmer subsidies with matched live updates."""
    data = await asyncio.to_thread(fetch_krishi_salah_feed, False)
    items = data["subsidies"]
    if category != "all":
        items = [s for s in items if s["category"] == category]
    if q.strip():
        ql = q.strip().lower()
        items = [
            s for s in items
            if ql in s["code"].lower()
            or ql in s["name_en"].lower()
            or ql in s["name_hi"].lower()
            or ql in s["summary_en"].lower()
        ]
    return {
        "updated_at_ist": data["updated_at_ist"],
        "count": len(items),
        "subsidies": items,
    }


# ── Instant Callback Requests (SQLite + Non-Blocking Email Relay) ─────────────
_CALLBACK_LOCK = threading.Lock()


def _init_callback_db() -> None:
    CALLBACK_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(CALLBACK_DB_PATH)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS callbacks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference_id TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                message TEXT NOT NULL,
                page TEXT DEFAULT '',
                created_at_ist TEXT NOT NULL,
                email_status TEXT DEFAULT 'queued'
            )
            """
        )
        conn.commit()


_init_callback_db()


class CallbackRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=10, max_length=24)
    message: str = Field(..., min_length=3, max_length=2000)
    page: str = Field(default="", max_length=200)
    honey: str = Field(default="", max_length=100)


class CallbackResponse(BaseModel):
    status: str
    reference_id: str
    delivery_mode: str
    created_at_ist: str
    message: str


def _update_callback_email_status(reference_id: str, email_status: str) -> None:
    with _CALLBACK_LOCK, sqlite3.connect(str(CALLBACK_DB_PATH)) as conn:
        conn.execute(
            "UPDATE callbacks SET email_status = ? WHERE reference_id = ?",
            (email_status, reference_id),
        )
        conn.commit()


def _get_callback_config() -> dict[str, Any]:
    """Read callback delivery settings dynamically so .env updates take effect immediately."""
    if ENV_PATH and ENV_PATH.exists():
        load_dotenv(ENV_PATH, override=True)
    to_email = os.environ.get("CALLBACK_TO_EMAIL", "").strip()
    gs_url = os.environ.get("GOOGLE_SCRIPT_WEBHOOK_URL", "").strip()
    gs_secret = os.environ.get("GOOGLE_SCRIPT_SECRET", "").strip()
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    resend_from = os.environ.get("RESEND_FROM_EMAIL", "KrishiMitra <onboarding@resend.dev>").strip()
    mode = (
        "google_apps_script" if gs_url
        else "smtp" if (smtp_user and smtp_pass)
        else "resend" if resend_key
        else "background_relay"
    )
    return {
        "to_email": to_email,
        "gs_url": gs_url,
        "gs_secret": gs_secret,
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
        "smtp_user": smtp_user,
        "smtp_pass": smtp_pass,
        "resend_key": resend_key,
        "resend_from": resend_from,
        "delivery_mode": mode,
    }


def _dispatch_callback_email(record: dict[str, str]) -> None:
    """Send callback alert in background via Google Apps Script, SMTP, Resend, or FormSubmit."""
    cfg = _get_callback_config()
    ref_id = record["reference_id"]
    to_email = cfg["to_email"]
    subject = f"[KrishiMitra] Callback Request {ref_id} — {record['name']}"
    body_text = (
        f"New KrishiMitra Callback Request\n"
        f"================================\n"
        f"Reference : {ref_id}\n"
        f"Time (IST): {record['created_at_ist']}\n"
        f"Name      : {record['name']}\n"
        f"Phone     : {record['phone']}\n"
        f"Page      : {record['page'] or 'website'}\n\n"
        f"Message:\n{record['message']}\n"
    )

    # 0. Google Apps Script Web App (zero-password direct Gmail delivery)
    if cfg["gs_url"]:
        try:
            gs_payload = json.dumps(
                {
                    "secret": cfg["gs_secret"],
                    "to": to_email,
                    "subject": subject,
                    "body": body_text,
                    "reference_id": ref_id,
                    "name": record["name"],
                    "phone": record["phone"],
                    "message": record["message"],
                    "page": record["page"] or "website",
                    "created_at_ist": record["created_at_ist"],
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                cfg["gs_url"],
                data=gs_payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw_resp = resp.read().decode("utf-8", errors="ignore")
                parsed = {}
                try:
                    parsed = json.loads(raw_resp)
                except json.JSONDecodeError:
                    parsed = {}
                if 200 <= resp.status < 300 and parsed.get("status") == "ok":
                    _update_callback_email_status(ref_id, "sent_google_script")
                    return
                logger.warning("Google Apps Script non-ok response for %s: %s", ref_id, raw_resp[:180])
                _update_callback_email_status(ref_id, f"gs_error:{raw_resp[:80]}")
                return
        except Exception as exc:
            logger.warning("Google Apps Script dispatch failed for %s: %s", ref_id, exc)
            _update_callback_email_status(ref_id, f"gs_failed:{str(exc)[:80]}")
            return

    # 1. Direct SMTP (fastest & most reliable when SMTP_USER + SMTP_PASS are configured)
    if cfg["smtp_user"] and cfg["smtp_pass"] and to_email:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = cfg["smtp_user"]
            msg["To"] = to_email
            msg.set_content(body_text)
            with smtplib.SMTP(cfg["smtp_host"], cfg["smtp_port"], timeout=12) as server:
                server.starttls()
                server.login(cfg["smtp_user"], cfg["smtp_pass"])
                server.send_message(msg)
            _update_callback_email_status(ref_id, "sent_smtp")
            return
        except Exception as exc:
            logger.warning("SMTP dispatch failed for %s: %s", ref_id, exc)

    # 2. Resend HTTP API (if RESEND_API_KEY is configured)
    if cfg["resend_key"] and to_email:
        try:
            payload = json.dumps(
                {
                    "from": cfg["resend_from"],
                    "to": [to_email],
                    "subject": subject,
                    "text": body_text,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                "https://api.resend.com/emails",
                data=payload,
                headers={
                    "Authorization": f"Bearer {cfg['resend_key']}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    _update_callback_email_status(ref_id, "sent_resend")
                    return
        except Exception as exc:
            logger.warning("Resend dispatch failed for %s: %s", ref_id, exc)

    # 3. FormSubmit AJAX background relay fallback (non-blocking for user)
    if to_email:
        try:
            relay_url = f"https://formsubmit.co/ajax/{urllib.parse.quote(to_email)}"
            payload = json.dumps(
                {
                    "name": record["name"],
                    "phone": record["phone"],
                    "message": f"[Ref: {ref_id} | {record['created_at_ist']}]\n{record['message']}",
                    "_subject": subject,
                    "_template": "table",
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                relay_url,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "KrishiMitra-API/2.1",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                res_data = json.loads(resp.read().decode("utf-8") or "{}")
                if res_data.get("success") in ("true", True):
                    _update_callback_email_status(ref_id, "sent_formsubmit")
                    return
                _update_callback_email_status(
                    ref_id, f"relay_pending:{str(res_data.get('message', ''))[:80]}"
                )
                return
        except Exception as exc:
            logger.warning("Background relay failed for %s: %s", ref_id, exc)

    _update_callback_email_status(ref_id, "saved_db_only")


@app.post("/api/callback", response_model=CallbackResponse)
@limiter.limit("10/minute")
async def create_callback(
    request: Request, body: CallbackRequest, background_tasks: BackgroundTasks
):
    """Save farmer callback immediately (<50ms) and dispatch email asynchronously."""
    if body.honey.strip():
        raise HTTPException(status_code=400, detail="Invalid submission")

    digits = re.sub(r"\D", "", body.phone)
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Please provide a valid 10-digit phone number.")

    now_ist = datetime.now(IST_TZ).strftime("%d %b %Y, %I:%M %p IST")
    ref_id = f"KM-{datetime.now(IST_TZ).strftime('%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    record = {
        "reference_id": ref_id,
        "name": body.name.strip(),
        "phone": body.phone.strip(),
        "message": body.message.strip(),
        "page": body.page.strip(),
        "created_at_ist": now_ist,
    }

    def _save() -> None:
        with _CALLBACK_LOCK, sqlite3.connect(str(CALLBACK_DB_PATH)) as conn:
            conn.execute(
                """
                INSERT INTO callbacks (reference_id, name, phone, message, page, created_at_ist, email_status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["reference_id"],
                    record["name"],
                    record["phone"],
                    record["message"],
                    record["page"],
                    record["created_at_ist"],
                    "queued",
                ),
            )
            conn.commit()

    await asyncio.to_thread(_save)
    cfg = _get_callback_config()
    background_tasks.add_task(_dispatch_callback_email, record)

    return CallbackResponse(
        status="received",
        reference_id=ref_id,
        delivery_mode=cfg["delivery_mode"],
        created_at_ist=now_ist,
        message="धन्यवाद! आपका कॉल-बैक अनुरोध तुरंत दर्ज कर लिया गया है। / Callback request received.",
    )


@app.get("/api/callbacks")
async def list_callbacks(x_admin_key: str = Header(default="")):
    """Admin-only view of logged callback requests (requires ADMIN_API_KEY env var)."""
    if not ADMIN_API_KEY or not hmac.compare_digest(x_admin_key, ADMIN_API_KEY):
        raise HTTPException(status_code=403, detail="Unauthorized")

    def _fetch() -> list[dict[str, Any]]:
        with _CALLBACK_LOCK, sqlite3.connect(str(CALLBACK_DB_PATH)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT reference_id, name, phone, message, page, created_at_ist, email_status FROM callbacks ORDER BY id DESC LIMIT 50"
            ).fetchall()
            return [dict(r) for r in rows]

    return {"callbacks": await asyncio.to_thread(_fetch)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
