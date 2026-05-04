import os
from pathlib import Path

DATA_DIR = Path(os.getenv("SMARTBOX_DATA_DIR", Path.home() / ".smartbox" / "db"))
MANIFEST_PATH = DATA_DIR.parent / "paths.json"
EMBED_MODEL = os.getenv("SMARTBOX_EMBED_MODEL", "all-MiniLM-L6-v2")
OLLAMA_URL = os.getenv("SMARTBOX_OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("SMARTBOX_OLLAMA_MODEL", "phi3:instruct")
SIMILARITY_THRESHOLD = float(os.getenv("SMARTBOX_THRESHOLD", "0.40"))
TOP_K = int(os.getenv("SMARTBOX_TOP_K", "5"))
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100
