# SmartBox

A local-first CLI tool for building a queryable document knowledge base. Add PDFs, Word docs, and text files — ask questions in plain English — get answers grounded strictly in your documents with source pointers.

No cloud API keys required. All embeddings and inference run locally.

## How it works

1. Documents are parsed and split into chunks with page/section metadata
2. Chunks are embedded using `sentence-transformers` and stored in a local ChromaDB vector store
3. Queries are embedded and matched against stored chunks by cosine similarity
4. If a match is found above the confidence threshold, a locally-running Ollama model synthesizes an answer from the matched passages
5. If no relevant document is found, SmartBox fails explicitly — it never guesses

## Requirements

- Python 3.10+
- [Ollama](https://ollama.com) installed and running (`ollama serve`)
- A pulled Ollama model — recommended: `phi3:instruct` or `qwen2.5:7b`

## Installation

```bash
git clone git@github.com:AshwinKTyagi/SmartBox.git
cd SmartBox
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Usage

### Starting Ollama

Ollama must be running before you can query. Start it in a terminal:

```bash
ollama serve
```

If you don't have a model yet, pull one (only needed once):

```bash
ollama pull phi3:instruct    # 2.2 GB, fast, good instruction following
ollama pull qwen2.5:7b       # 4.7 GB, best for staying within document context
```

---

### `smartbox add` — Index documents

```bash
smartbox add <file> [<file> ...]
```

Parses and indexes one or more documents. Supported formats: `.pdf`, `.docx`, `.txt`, `.md`.

```bash
# Index a single PDF
smartbox add paper.pdf

# Index multiple files at once
smartbox add paper.pdf report.docx notes.md

# Re-indexing the same file is safe — old chunks are replaced automatically
smartbox add paper.pdf
```

Output:
```
Indexing paper.pdf...
  Added 104 chunks from paper.pdf.
```

---

### `smartbox query` — Ask a question

```bash
smartbox query "<question>"
```

Searches the knowledge base and returns an answer synthesized from the most relevant document passages, along with source pointers.

```bash
smartbox query "What is the attention mechanism?"
smartbox query "What are the training hyperparameters used?"
smartbox query "How does the model handle long sequences?"
```

Output when a match is found:
```
Answer:
  An attention function maps a query and a set of key-value pairs to an output.
  The output is computed as a weighted sum of the values, where the weight for
  each value is computed by a compatibility function of the query with the
  corresponding key...

Sources:
  paper.pdf — Page 3 | Section: "Attention"  (score: 0.89)
  "An attention function can be described as mapping a query and a set of key..."

  paper.pdf — Page 4 | Section: "Multi-Head Attention"  (score: 0.74)
  "Instead of performing a single attention function with dmodel-dimensional..."
```

Output when no relevant document is found:
```
No relevant document found.
Best match: paper.pdf (score: 0.18) — below threshold 0.40
```

The model only answers from your documents. If the documents don't contain enough information, it says so rather than hallucinating.

---

### `smartbox list` — Show indexed documents

```bash
smartbox list
```

Lists all documents currently in the knowledge base:

```
3 document(s) in knowledge base:

  Attention is All You Need.pdf
  quarterly_report.docx
  meeting_notes.md
```

---

### `smartbox remove` — Remove a document

```bash
smartbox remove <filename>
```

Removes all indexed chunks for the given document. Use just the filename, not the full path.

```bash
smartbox remove "Attention is All You Need.pdf"
smartbox remove quarterly_report.docx
```

Output:
```
Removed 104 chunks for 'Attention is All You Need.pdf'.
```

---

## Configuration

All settings are controlled via environment variables:

| Variable | Default | Description |
|---|---|---|
| `SMARTBOX_OLLAMA_MODEL` | `qwen2.5:7b` | Ollama model for answer synthesis |
| `SMARTBOX_OLLAMA_URL` | `http://localhost:11434` | Ollama server URL |
| `SMARTBOX_EMBED_MODEL` | `all-MiniLM-L6-v2` | sentence-transformers embedding model |
| `SMARTBOX_DATA_DIR` | `~/.smartbox/db` | ChromaDB storage path |
| `SMARTBOX_THRESHOLD` | `0.40` | Minimum similarity score to return a result |
| `SMARTBOX_TOP_K` | `5` | Number of chunks retrieved per query |

To set a permanent default model, add this to your `~/.zshrc` or `~/.bashrc`:

```bash
export SMARTBOX_OLLAMA_MODEL=phi3:instruct
```

Or override per-command:

```bash
SMARTBOX_OLLAMA_MODEL=mistral smartbox query "Summarise the key findings"
```

## Supported file types

| Format | Metadata extracted |
|---|---|
| PDF | Page number, section heading (detected from bold/large text) |
| DOCX | Heading hierarchy |
| TXT / MD | Markdown headers, paragraph breaks |
