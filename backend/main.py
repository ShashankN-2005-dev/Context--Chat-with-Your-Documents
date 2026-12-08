import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import ROOT, UPLOAD_DIR, MAX_FILE_MB, CHUNK_SIZE, CHUNK_OVERLAP, TOP_K
from .document_processor import extract_pages, chunk_text, SUPPORTED, OCRUnavailable
from .ai_client import embed_texts, test_connection, AIError
from .store import (initialize, add_document, list_documents, delete_document, get_stored_name,
                    find_by_filename, create_chat, chat_exists, list_chats, get_chat,
                    get_chat_messages, add_exchange, delete_chat)
from .rag import answer_stream


@asynccontextmanager
async def lifespan(_app):
    initialize()
    yield


app = FastAPI(title="Context", version="1.2.0", lifespan=lifespan)


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=TOP_K, ge=1, le=10)
    chat_id: str | None = None


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "Context"}


@app.get("/api/status")
def service_status():
    try:
        return test_connection()
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/documents")
def documents():
    return {"documents": list_documents()}


def _index_document(path: Path, doc_id: str, stored_name: str, original_name: str):
    """Runs in a worker thread: reading (and OCR) can take a while."""
    pages = extract_pages(path)
    chunk_rows = []
    for page_number, text in pages:
        chunks = chunk_text(text, CHUNK_SIZE, CHUNK_OVERLAP)
        if chunks:
            vectors = embed_texts(chunks, "search_document")
            chunk_rows.extend(
                (page_number, i, chunk, vector)
                for i, (chunk, vector) in enumerate(zip(chunks, vectors), 1)
            )
    if not chunk_rows:
        raise ValueError("No readable text was found in this file.")
    old_copies = find_by_filename(original_name)
    add_document(doc_id, original_name, stored_name, chunk_rows)
    for old in old_copies:  # re-uploading the same file replaces it
        delete_document(old["id"])
        (UPLOAD_DIR / old["stored_name"]).unlink(missing_ok=True)
    return len(chunk_rows)


@app.post("/api/upload")
async def upload_document(file: UploadFile = File(...)):
    original_name = Path(file.filename or "upload").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in SUPPORTED:
        raise HTTPException(status_code=400, detail="Only PDF, DOCX, TXT, PNG and JPG files are supported.")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(raw) > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds the {MAX_FILE_MB} MB limit.")

    doc_id = str(uuid.uuid4())
    stored_name = f"{doc_id}{suffix}"
    path = UPLOAD_DIR / stored_name
    path.write_bytes(raw)
    try:
        chunks = await run_in_threadpool(_index_document, path, doc_id, stored_name, original_name)
        return {"message": "Document processed and indexed successfully.",
                "document": {"id": doc_id, "filename": original_name, "chunks": chunks}}
    except (AIError, OCRUnavailable, ValueError) as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Could not process document: {exc}")


def _line(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False) + "\n"


@app.post("/api/ask")
def ask(request: QuestionRequest):
    question = request.question.strip()
    if request.chat_id and not chat_exists(request.chat_id):
        raise HTTPException(status_code=404, detail="That chat no longer exists.")
    history = get_chat_messages(request.chat_id) if request.chat_id else []

    try:
        pieces = answer_stream(question, request.top_k, history)
        first = next(pieces, None)   # surfaces API errors as a normal error before streaming starts
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    chat_id = request.chat_id or create_chat(question[:48] + ("…" if len(question) > 48 else ""))

    def events():
        yield _line({"chat_id": chat_id})
        parts = []
        try:
            if first is not None:
                parts.append(first)
                yield _line({"t": first})
            for piece in pieces:
                parts.append(piece)
                yield _line({"t": piece})
        except AIError as exc:
            yield _line({"error": str(exc)})
            return
        answer = "".join(parts).strip()
        if answer:
            add_exchange(chat_id, question, answer)
        yield _line({"done": True})

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/chats")
def chats():
    return {"chats": list_chats()}


@app.get("/api/chats/{chat_id}")
def chat_detail(chat_id: str):
    chat = get_chat(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found.")
    return chat


@app.delete("/api/chats/{chat_id}")
def remove_chat(chat_id: str):
    delete_chat(chat_id)
    return {"message": "Chat deleted."}


@app.delete("/api/documents/{doc_id}")
def remove_document(doc_id: str):
    stored_name = get_stored_name(doc_id)
    if not stored_name:
        raise HTTPException(status_code=404, detail="Document not found.")
    delete_document(doc_id)
    (UPLOAD_DIR / stored_name).unlink(missing_ok=True)
    return {"message": "Document deleted."}


FRONTEND = ROOT / "frontend"
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
