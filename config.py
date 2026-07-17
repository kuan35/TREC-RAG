import os

BASE_URL = "http://api.castorini.uwaterloo.ca"
INDEX_NAME = "climbmix-400b"
HITS = 100
RUN_ID = "bm25-narrative-top100"

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
TOPICS_PATH = os.path.join(ROOT_DIR, "data", "topics", "rag25-topics-dev.tsv")
QRELS_DIR = os.path.join(ROOT_DIR, "data", "qrels")
QRELS_FILES = [
    "rag25-climbmix-umbrela-codex-gpt5.5-medium-reasoning-v1.qrels",
    "rag25-climbmix-umbrela-qwen3.5-9b-v2.qrels",
    "rag25-climbmix-umbrela-ministral-3-14b-instruct-2512-v2.qrels",
]
RAW_CACHE_DIR = os.path.join(ROOT_DIR, "cache", "raw")
RUN_OUTPUT_PATH = os.path.join(ROOT_DIR, "runs", "retrieval", f"{RUN_ID}.tsv")

NCHC_API_BASE = "https://portal.genai.nchc.org.tw/api/v1"
RAG_RUN_ID = "rag-agentic-v1"
RAG_RUN_DESC = (
    "BM25-seeded iterative agent that searches and reads ClimbMix documents "
    "before writing evidence-grounded sentence-level answers."
)
RAG_OUTPUT_PATH = os.path.join(ROOT_DIR, "runs", "rag", f"{RAG_RUN_ID}.jsonl")
