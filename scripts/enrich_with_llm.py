"""
KrishiMitra Data Pipeline — Stage 2: LLM Enrichment
-----------------------------------------------------
Uses Azure OpenAI (gpt-4o-mini) to:
  1. Fix vague / incomplete answers in the dataset
  2. Generate Hindi translations for English Q&A pairs
  3. Add PHI (Pre-Harvest Interval) and safety notes where missing

Cost estimate (gpt-4o-mini):
  ~200 vague answers × ~300 tokens each = ~60K tokens ≈ $0.01 total

Run:
    python scripts/enrich_with_llm.py

Requires env vars (see .env.example):
    AZURE_OPENAI_ENDPOINT
    AZURE_OPENAI_KEY
    AZURE_OPENAI_DEPLOYMENT   (e.g. gpt-4o-mini)
"""

import os
import time
import json
import duckdb
import pandas as pd
from pathlib import Path
from openai import AzureOpenAI

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "gold" / "krishimitra.duckdb"

# ── Azure OpenAI client ───────────────────────────────────────────────────────
client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_KEY"],
    api_version="2024-08-01-preview",
)
DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")


# ── Prompts ───────────────────────────────────────────────────────────────────
FIX_VAGUE_SYSTEM = """You are an expert Indian agricultural scientist specializing in crop protection,
pesticides, and sustainable farming for Indian farmers.

A farmer asked a question via an agricultural helpline, but the recorded answer is incomplete or vague.
Your task: provide a clear, accurate, helpful answer IN ENGLISH.

Rules:
- Be specific: mention chemical names, dosage, timing, and application method when relevant.
- If a pesticide is banned in India (e.g., monocrotophos, endosulfan, chlorpyrifos), say so and suggest a legal alternative.
- Include Pre-Harvest Interval (PHI) if a pesticide is recommended.
- If the topic is animal/veterinary, give a sensible answer or recommend a licensed vet.
- Keep answers under 150 words. Plain text, no markdown.
- If you truly cannot answer, respond: INSUFFICIENT_CONTEXT"""

TRANSLATE_SYSTEM = """You are a bilingual Indian agricultural expert.
Translate the given English agricultural Q&A pair into natural, conversational Hindi (Devanagari script).
Use simple words a rural farmer would understand — avoid overly technical Sanskrit-heavy Hindi.
Return JSON: {"question_hi": "...", "answer_hi": "..."}"""


# ── LLM calls ─────────────────────────────────────────────────────────────────
def fix_vague_answer(question: str, vague_answer: str) -> str:
    """Call LLM to generate a better answer for vague records."""
    prompt = f"""Farmer question: {question}

Original (incomplete) answer: {vague_answer}

Provide a helpful, accurate answer for this Indian farmer:"""

    try:
        resp = client.chat.completions.create(
            model=DEPLOYMENT,
            messages=[
                {"role": "system", "content": FIX_VAGUE_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            max_tokens=200,
            temperature=0.2,
        )
        result = resp.choices[0].message.content.strip()
        return "" if result == "INSUFFICIENT_CONTEXT" else result
    except Exception as e:
        print(f"   ⚠️  LLM error: {e}")
        return ""


def translate_to_hindi(question: str, answer: str) -> dict:
    """Translate an English Q&A pair to Hindi."""
    prompt = f"""English Question: {question}
English Answer: {answer}

Translate to Hindi:"""

    try:
        resp = client.chat.completions.create(
            model=DEPLOYMENT,
            messages=[
                {"role": "system", "content": TRANSLATE_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            max_tokens=300,
            temperature=0.1,
            response_format={"type": "json_object"},
        )
        return json.loads(resp.choices[0].message.content)
    except Exception as e:
        print(f"   ⚠️  Translation error: {e}")
        return {"question_hi": "", "answer_hi": ""}


# ── Main pipeline ─────────────────────────────────────────────────────────────
def main():
    print("=" * 60)
    print("  KrishiMitra — LLM Enrichment Pipeline")
    print("=" * 60)

    con = duckdb.connect(str(DB_PATH))

    # ── Step 1: Fix vague answers ─────────────────────────────────────────────
    vague = con.execute(
        "SELECT id, question, answer FROM needs_enrichment LIMIT 200"
    ).fetchdf()
    print(f"\n[1/2] Fixing {len(vague)} vague answers...")

    fixed = []
    for i, row in vague.iterrows():
        new_answer = fix_vague_answer(row["question"], row["answer"])
        if new_answer:
            fixed.append({"id": row["id"], "answer_enriched": new_answer})
            print(f"   [{i+1}/{len(vague)}] ✅ Fixed: {row['question'][:60]}...")
        else:
            print(f"   [{i+1}/{len(vague)}] ⏭️  Skipped (insufficient context)")
        time.sleep(0.3)  # Rate limit: ~3 req/sec

    if fixed:
        # Add enriched answers column if not exists
        try:
            con.execute("ALTER TABLE qna ADD COLUMN answer_enriched TEXT DEFAULT ''")
        except Exception:
            pass  # Column already exists

        fix_df = pd.DataFrame(fixed)
        con.register("fix_df", fix_df)
        con.execute("""
            UPDATE qna
            SET answer_enriched = fix_df.answer_enriched
            FROM fix_df
            WHERE qna.id = fix_df.id
        """)
        print(f"\n   ✅ Updated {len(fixed)} answers in DuckDB")

    # ── Step 2: Add Hindi translations ───────────────────────────────────────
    # Translate a sample of English Q&As (first 100 farmer helpline records)
    english_qas = con.execute("""
        SELECT id, question, answer
        FROM qna
        WHERE language = 'en'
          AND category = 'farmer_helpline'
          AND is_vague_answer = false
        LIMIT 100
    """).fetchdf()

    print(f"\n[2/2] Translating {len(english_qas)} Q&As to Hindi...")

    try:
        con.execute("ALTER TABLE qna ADD COLUMN question_hi TEXT DEFAULT ''")
        con.execute("ALTER TABLE qna ADD COLUMN answer_hi TEXT DEFAULT ''")
    except Exception:
        pass  # Columns already exist

    for i, row in english_qas.iterrows():
        translation = translate_to_hindi(row["question"], row["answer"])
        if translation.get("question_hi"):
            trans_df = pd.DataFrame([{
                "id": row["id"],
                "q_hi": translation["question_hi"],
                "a_hi": translation["answer_hi"],
            }])
            con.register("trans_df", trans_df)
            con.execute("""
                UPDATE qna
                SET question_hi = trans_df.q_hi,
                    answer_hi   = trans_df.a_hi
                FROM trans_df
                WHERE qna.id = trans_df.id
            """)
            print(f"   [{i+1}/{len(english_qas)}] ✅ Translated: {row['question'][:55]}...")
        time.sleep(0.3)

    con.close()
    print("\n✅ Enrichment complete! Database updated at:", DB_PATH)
    print("   Next step: start the API → cd api && uvicorn main:app --reload")


if __name__ == "__main__":
    main()
