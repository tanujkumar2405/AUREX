import os
from dotenv import load_dotenv

load_dotenv()

NAME = os.getenv("AUREX_NAME", "AUREX")
HOST = os.getenv("AUREX_HOST", "0.0.0.0")
PORT = int(os.getenv("AUREX_PORT", "8765"))
PAIRING_TOKEN = os.getenv("AUREX_PAIRING_TOKEN", "")
LLM_MODE = os.getenv("AUREX_LLM_MODE", "ollama").lower()
OLLAMA_URL = os.getenv("AUREX_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("AUREX_OLLAMA_MODEL", "llama3.2:3b")
GREETING_ENABLED = os.getenv("AUREX_GREETING_ENABLED", "true").lower() == "true"
TIMEZONE = os.getenv("AUREX_TIMEZONE", "Asia/Kolkata")

if not PAIRING_TOKEN or PAIRING_TOKEN == "REPLACE_WITH_A_LONG_RANDOM_TOKEN":
    raise RuntimeError("Set a unique AUREX_PAIRING_TOKEN in your .env before starting AUREX.")
if len(PAIRING_TOKEN) < 24:
    raise RuntimeError("AUREX_PAIRING_TOKEN must be at least 24 characters.")

LEARNING_ENABLED = os.getenv("AUREX_LEARNING_ENABLED", "true").lower() == "true"
LEARNING_INTERVAL_HOURS = max(24, int(os.getenv("AUREX_LEARNING_INTERVAL_HOURS", "24")))
LEARNING_DOMAINS = ["technology", "cybersecurity", "science", "general knowledge", "personal projects", "programming", "electronics & hardware", "AI & machine learning"]

OLLAMA_EMBED_MODEL = os.getenv("AUREX_OLLAMA_EMBED_MODEL", "embeddinggemma")
