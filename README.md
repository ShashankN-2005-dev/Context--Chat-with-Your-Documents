# Context â€” Chat with Your Documents

A document Q&A app: upload PDFs, Word files, text files or scanned images, then ask questions and get answers grounded in your own documents.

![Python](https://img.shields.io/badge/python-3.10+-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688) ![License](https://img.shields.io/badge/license-MIT-green)

## Screenshots

| Upload | Ask |
| :---: | :---: |
| ![Upload documents](docs/screenshots/01-upload.png) | ![Ask a question](docs/screenshots/02-ask.png) |

![Answer from a document](docs/screenshots/03-answer.png)

## Features

- **Multiple formats:** PDF, DOCX, TXT, PNG and JPG, up to 15 MB each.
- **Reads scans:** built-in OCR for scanned PDFs and photos, no extra programs to install.
- **Retrieval-augmented answers:** your question is matched against the most relevant passages, and the model answers only from them.
- **Streaming responses:** answers appear as they are written.
- **Saved chats:** reopen or delete past conversations; follow-up questions like "tell me more" keep their context.
- **Document library:** drag and drop uploads, delete documents, re-upload a file to replace it.
- **Local storage:** documents, embeddings and chats live in a local SQLite database on your machine.

## How it works

```
Upload â†’ extract text (OCR if scanned) â†’ split into chunks â†’ embed â†’ SQLite
Question â†’ embed â†’ cosine similarity â†’ top-K chunks â†’ LLM â†’ streamed answer
```

**Stack:** FastAPI, SQLite, NumPy, RapidOCR, Cohere (embeddings and chat), vanilla JavaScript frontend.

## Setup

You need Python 3.10+ and a [Cohere](https://cohere.com) API key.

```bash
git clone https://github.com/<your-username>/document_assistant.git
cd Context--Chat-with-Your-Documents

python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env        # Windows: Copy-Item .env.example .env
```

Open `.env`, set `AI_API_KEY`, then run:

```bash
uvicorn backend.main:app --reload
```

Visit http://127.0.0.1:8000.

## Configuration

Optional settings in `.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `TOP_K` | 5 | Passages retrieved per question |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | 900 / 150 | Chunking in characters |
| `MAX_FILE_MB` | 15 | Upload size limit |
| `MAX_OCR_PAGES` | 40 | Max scanned pages OCR'd per file |
| `AI_CHAT_MODEL` / `AI_EMBED_MODEL` | command-a-03-2025 / embed-english-v3.0 | Models used |

## Project structure

```
backend/   FastAPI routes, retrieval, OCR and chunking, SQLite store, API client
frontend/  HTML, CSS and JS interface
data/      Local uploads and database (git-ignored)
```

## Limitations

- OCR works best on clear, printed text; handwriting is unreliable.
- DOCX files have no page numbers, so they are treated as one page.
- There is no login. Don't expose the app publicly as-is.

## License

MIT, see [LICENSE](LICENSE).
