from __future__ import annotations
import re
import sys
import textwrap
from pathlib import Path
import requests

from .config import OLLAMA_URL, OLLAMA_MODEL, SIMILARITY_THRESHOLD, TOP_K
from .store import SmartBoxStore

_SYSTEM_PROMPT = (
    "You are a document assistant. Answer the question using ONLY the provided "
    "document excerpts below. Do not use any knowledge outside of these excerpts. "
    "Do NOT mention document names, file names, or source references in your answer — "
    "just provide the answer directly. "
    "If the excerpts contain partial or indirect information, summarize what they do say "
    "rather than refusing to answer. "
    "Only respond with 'The provided documents do not contain this information.' if the "
    "excerpts have no relevant content whatsoever."
)


def _call_ollama(context: str, question: str) -> str:
    prompt = f"Document excerpts:\n\n{context}\n\nQuestion: {question}"
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": OLLAMA_MODEL,
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
            },
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"].strip()
    except requests.ConnectionError:
        print(f"Error: Cannot connect to Ollama at {OLLAMA_URL}. Is it running?", file=sys.stderr)
        sys.exit(1)
    except requests.HTTPError as e:
        print(f"Error from Ollama: {e}", file=sys.stderr)
        sys.exit(1)


def _format_source(hit: dict) -> str:
    abs_path = hit["filename"]
    page = hit["page"]
    section = hit["section"]
    page_str = f" — Page {page}" if page != -1 else ""
    return f"{abs_path}{page_str} | Section: \"{section}\""


def run_query(question: str, store: SmartBoxStore) -> None:
    if store.count() == 0:
        print("Knowledge base is empty. Add documents with: smartbox add <file>")
        return

    hits = store.query_chunks(question, top_k=TOP_K)
    if not hits:
        print("Knowledge base is empty. Add documents with: smartbox add <file>")
        return

    best_score = hits[0]["score"]

    if best_score < SIMILARITY_THRESHOLD:
        print("No relevant document found.")
        print(
            f"Best match: {Path(hits[0]['filename']).name} (score: {best_score:.2f}) "
            f"— below threshold {SIMILARITY_THRESHOLD:.2f}"
        )
        return

    # Use top-3 for context to keep prompt focused
    top_hits = [h for h in hits if h["score"] >= SIMILARITY_THRESHOLD][:3]

    context_parts = []
    for i, h in enumerate(top_hits, 1):
        context_parts.append(
            f"[Excerpt {i} — {_format_source(h)}]\n{h['text']}"
        )
    context = "\n\n".join(context_parts)

    answer = _call_ollama(context, question)

    print("\nAnswer:")
    for line in textwrap.wrap(answer, width=80):
        print(f"  {line}")

    print("\nSources:")
    for h in top_hits:
        print(f"  {_format_source(h)}  (score: {h['score']:.2f})")
        raw = h["text"].lstrip()
        # Strip leading URL fragment (e.g. "&gbpv=0 ") that results from mid-URL chunk splits
        raw = re.sub(r"^(&\S+=\S+\s*)+", "", raw)
        excerpt = raw[:160].replace("\n", " ")
        if len(raw) > 160:
            excerpt += "..."
        print(f"  \"{excerpt}\"")
        print()
