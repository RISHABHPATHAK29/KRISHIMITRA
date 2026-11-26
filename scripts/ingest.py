"""
KrishiMitra Data Pipeline — Stage 1: Ingest & Clean
----------------------------------------------------
Reads raw QnA Excel from data/raw/, cleans and validates it,
and writes a structured Parquet to data/processed/.

Run:
    python scripts/ingest.py

Requirements:
    pip install openpyxl pandas pandera duckdb
"""

import re
import pandas as pd
import pandera as pa
from pandera import Column, DataFrameSchema, Check
import duckdb
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
GOLD_DIR = ROOT / "data" / "gold"
DB_PATH = GOLD_DIR / "krishimitra.duckdb"

EXCEL_FILE = RAW_DIR / "krishilang_qnas.xlsx"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
GOLD_DIR.mkdir(parents=True, exist_ok=True)


# ── Pesticide / chemical keyword lists for extraction ─────────────────────────
BANNED_CHEMICALS_INDIA = {
    "monocrotophos", "phorate", "methyl parathion", "endosulfan",
    "chlorpyrifos", "malathion", "carbofuran", "aldicarb", "aldrin",
    "dieldrin", "heptachlor", "lindane", "ddt",
}

# Map common trade names → active ingredient for normalization
TRADE_TO_ACTIVE = {
    "rogor": "dimethoate",
    "machete": "butachlor",
    "dithane m-45": "mancozeb",
    "dithane m45": "mancozeb",
    "charge": "chlorpyrifos",    # Note: restricted in India — flagged
    "rhodomil": "metalaxyl-mancozeb",
    "bordeaux mixture": "copper sulfate + lime",
    "planofix": "naphthalene acetic acid (naa)",
    "tracel": "trace elements",
    "enrox": "enrofloxacin",
    "ambiplex": "multivitamin supplement",
    "ranmix total": "mineral mixture",
}

KNOWN_CROPS = [
    "rice", "wheat", "mustard", "brinjal", "tomato", "coconut",
    "blackgram", "cotton", "maize", "potato", "onion", "garlic",
    "bitter gourd", "cucumber", "sugarcane", "soybean", "groundnut",
    "arhar", "moong", "pea", "cauliflower", "cabbage", "carrot",
    "ahu", "sali", "boro",  # Assamese rice varieties
]

KNOWN_PESTS = [
    "aphid", "aphids", "borer", "fruit borer", "stem borer", "wilt",
    "bacterial wilt", "damping off", "yellow vein mosaic", "rust",
    "blast", "brown spot", "leaf folder", "whitefly", "thrips",
    "mealybug", "scale insect", "red spider mite", "nematode",
    "weevil", "cutworm", "armyworm", "jassid",
]


# ── Helper functions ──────────────────────────────────────────────────────────
def clean_text(text: str) -> str:
    """Lowercase strip, remove extra whitespace, fix unicode quirks."""
    if not isinstance(text, str):
        return ""
    text = text.replace("\xa0", " ").strip()
    text = re.sub(r"\s+", " ", text)
    return text


def extract_crop(text: str) -> str:
    """Extract the first matching crop mention from text."""
    t = text.lower()
    for crop in KNOWN_CROPS:
        if crop in t:
            return crop
    return ""


def extract_pest(text: str) -> str:
    """Extract the first matching pest/disease mention from text."""
    t = text.lower()
    for pest in KNOWN_PESTS:
        if pest in t:
            return pest
    return ""


def extract_chemicals(text: str) -> list[str]:
    """Extract chemical/pesticide names mentioned in text."""
    t = text.lower()
    found = []
    for trade, active in TRADE_TO_ACTIVE.items():
        if trade in t:
            found.append(active)
    return found


def flag_banned(chemicals: list[str]) -> bool:
    """Flag if any extracted chemical is on India's banned list."""
    return any(c in BANNED_CHEMICALS_INDIA for c in chemicals)


def is_vague_answer(answer: str) -> bool:
    """Detect answers that are essentially empty/unhelpful."""
    vague_patterns = [
        r"^answer given by",
        r"^given details about",
        r"^suggested to contact",
        r"^details given",
    ]
    a = answer.strip().lower()
    return any(re.match(p, a) for p in vague_patterns) or len(a) < 30


def parse_dosage(text: str) -> dict:
    """
    Extract dosage info from text.
    Returns dict with 'amount', 'unit', 'per_unit'.
    E.g. 'rogor@2ml/lit' → {'amount': '2', 'unit': 'ml', 'per_unit': 'L'}
    """
    # Pattern: chemical@amount unit/per_unit
    pattern = r"@\s*(\d+(?:\.\d+)?)\s*(ml|g|gm|kg|teaspoon(?:ful)?|lit|liter|litre)\s*(?:/\s*(lit(?:re?)?|litre|liter|acre|bigha|plant|bird|kg))?"\
              r"|(\d+(?:\.\d+)?)\s*(ml|g|gm|kg)\s*(?:per|\/)\s*(lit(?:re?)?|litre|liter|acre|bigha|plant)"
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        g = match.groups()
        return {
            "amount": g[0] or g[3] or "",
            "unit": g[1] or g[4] or "",
            "per_unit": g[2] or g[5] or "",
        }
    return {"amount": "", "unit": "", "per_unit": ""}


# ── Main pipeline ─────────────────────────────────────────────────────────────
def load_and_clean() -> pd.DataFrame:
    print(f"[1/4] Loading {EXCEL_FILE} ...")
    df = pd.read_excel(EXCEL_FILE, sheet_name="QnAs")

    # Rename to cleaner column names
    df = df.rename(columns={
        "Question": "question_raw",
        "Answer": "answer_raw",
        "Source": "source",
        "QnaId": "qna_id",
    })

    # Keep only needed columns
    df = df[["qna_id", "question_raw", "answer_raw", "source"]]

    print(f"   Loaded {len(df)} rows from {df['source'].nunique()} sources")

    # Clean text
    df["question"] = df["question_raw"].apply(clean_text)
    df["answer"] = df["answer_raw"].apply(clean_text)

    # Drop rows with no question or answer
    before = len(df)
    df = df.dropna(subset=["question", "answer"])
    df = df[df["question"].str.len() > 5]
    df = df[df["answer"].str.len() > 5]
    print(f"   Dropped {before - len(df)} empty rows → {len(df)} remaining")

    # Deduplicate on (question, answer)
    before = len(df)
    df = df.drop_duplicates(subset=["question", "answer"])
    print(f"   Dropped {before - len(df)} duplicates → {len(df)} remaining")

    return df


def enrich(df: pd.DataFrame) -> pd.DataFrame:
    print("[2/4] Enriching with structured fields ...")

    combined = df["question"] + " " + df["answer"]
    df["crop"] = combined.apply(extract_crop)
    df["pest_disease"] = combined.apply(extract_pest)
    df["chemicals"] = combined.apply(lambda t: extract_chemicals(t))
    df["chemicals_str"] = df["chemicals"].apply(lambda c: "; ".join(c))
    df["has_banned_chemical"] = df["chemicals"].apply(flag_banned)
    df["dosage_info"] = df["answer"].apply(parse_dosage)
    df["dosage_amount"] = df["dosage_info"].apply(lambda d: d["amount"])
    df["dosage_unit"] = df["dosage_info"].apply(lambda d: d["unit"])
    df["is_vague_answer"] = df["answer"].apply(is_vague_answer)

    # Detect language (simple heuristic — Hindi Unicode range)
    def detect_lang(text: str) -> str:
        hindi_chars = sum(1 for c in text if "\u0900" <= c <= "\u097F")
        return "hi" if hindi_chars > 3 else "en"

    df["language"] = df["question"].apply(detect_lang)

    # Category from source
    df["category"] = df["source"].map({
        "data1000.xlsx": "farmer_helpline",
        "Project query.xlsx": "general_agriculture",
        "Editorial": "editorial",
    }).fillna("other")

    print(f"   Crops extracted: {df['crop'].ne('').sum()} rows")
    print(f"   Pests extracted: {df['pest_disease'].ne('').sum()} rows")
    print(f"   Chemicals found: {df['chemicals_str'].ne('').sum()} rows")
    print(f"   Banned chemical flags: {df['has_banned_chemical'].sum()} rows")
    print(f"   Vague answers: {df['is_vague_answer'].sum()} rows (need LLM enrichment)")
    print(f"   Hindi Q&As: {(df['language'] == 'hi').sum()} rows")

    return df.drop(columns=["chemicals", "dosage_info"])


def validate(df: pd.DataFrame) -> pd.DataFrame:
    print("[3/4] Validating schema with Pandera ...")

    schema = DataFrameSchema({
        "qna_id": Column(object, nullable=True),
        "question": Column(str, Check(lambda s: s.str.len() > 0)),
        "answer": Column(str, Check(lambda s: s.str.len() > 0)),
        "source": Column(str, nullable=True),
        "crop": Column(str, nullable=False),
        "pest_disease": Column(str, nullable=False),
        "chemicals_str": Column(str, nullable=False),
        "has_banned_chemical": Column(bool, nullable=False),
        "is_vague_answer": Column(bool, nullable=False),
        "language": Column(str, Check.isin(["en", "hi"])),
        "category": Column(str, nullable=False),
    })

    try:
        schema.validate(df, lazy=True)
        print("   ✅ Schema validation passed")
    except pa.errors.SchemaErrors as e:
        print(f"   ⚠️  Validation warnings ({len(e.failure_cases)} issues) — continuing")
        print(e.failure_cases.head(5))

    return df


def save(df: pd.DataFrame):
    print("[4/4] Saving outputs ...")

    # Save processed CSV + Parquet
    csv_path = PROCESSED_DIR / "krishimitra_cleaned.csv"
    parquet_path = PROCESSED_DIR / "krishimitra_cleaned.parquet"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    df.to_parquet(parquet_path, index=False)
    print(f"   ✅ Saved CSV  → {csv_path}")
    print(f"   ✅ Saved Parquet → {parquet_path}")

    # Save to DuckDB
    con = duckdb.connect(str(DB_PATH))

    # Main QnA table
    con.execute("DROP TABLE IF EXISTS qna")
    con.execute("""
        CREATE TABLE qna AS
        SELECT
            CAST(qna_id AS INTEGER) AS id,
            question,
            answer,
            source,
            crop,
            pest_disease,
            chemicals_str AS chemicals,
            has_banned_chemical,
            dosage_amount,
            dosage_unit,
            is_vague_answer,
            language,
            category,
            question_raw,
            answer_raw
        FROM df
    """)

    # Safety-flagged view
    con.execute("DROP VIEW IF EXISTS flagged_chemicals")
    con.execute("""
        CREATE VIEW flagged_chemicals AS
        SELECT id, question, answer, chemicals, category
        FROM qna
        WHERE has_banned_chemical = true
    """)

    # Vague answers view (needs LLM enrichment)
    con.execute("DROP VIEW IF EXISTS needs_enrichment")
    con.execute("""
        CREATE VIEW needs_enrichment AS
        SELECT id, question, answer, category
        FROM qna
        WHERE is_vague_answer = true
    """)

    # Stats summary
    stats = con.execute("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN crop != '' THEN 1 ELSE 0 END) as has_crop,
            SUM(CASE WHEN pest_disease != '' THEN 1 ELSE 0 END) as has_pest,
            SUM(CASE WHEN chemicals != '' THEN 1 ELSE 0 END) as has_chemical,
            SUM(CASE WHEN has_banned_chemical THEN 1 ELSE 0 END) as banned_flags,
            SUM(CASE WHEN is_vague_answer THEN 1 ELSE 0 END) as vague_answers,
            SUM(CASE WHEN language = 'hi' THEN 1 ELSE 0 END) as hindi_rows
        FROM qna
    """).fetchone()

    print(f"\n   📊 DuckDB Stats:")
    print(f"      Total records  : {stats[0]}")
    print(f"      With crop tag  : {stats[1]}")
    print(f"      With pest tag  : {stats[2]}")
    print(f"      With chemical  : {stats[3]}")
    print(f"      Banned flags   : {stats[4]}")
    print(f"      Vague answers  : {stats[5]} (run enrich_with_llm.py next)")
    print(f"      Hindi Q&As     : {stats[6]}")

    con.close()
    print(f"   ✅ Saved DuckDB  → {DB_PATH}")


def main():
    print("=" * 60)
    print("  KrishiMitra Data Pipeline — Ingest & Clean")
    print("=" * 60)
    df = load_and_clean()
    df = enrich(df)
    df = validate(df)
    save(df)
    print("\n✅ Done! Next step: run scripts/enrich_with_llm.py to fix vague answers.")


if __name__ == "__main__":
    main()
