import json
import numpy as np
from .ai_client import embed_texts, stream_answer
from .store import get_all_chunks

def retrieve(question: str, top_k: int = 5):
    rows = get_all_chunks()
    if not rows:
        return []
    query_vector = np.asarray(embed_texts([question], "search_query")[0], dtype=np.float32)
    matrix = np.asarray([json.loads(row["embedding"]) for row in rows], dtype=np.float32)
    q_norm = np.linalg.norm(query_vector)
    norms = np.linalg.norm(matrix, axis=1)
    scores = (matrix @ query_vector) / np.maximum(norms * q_norm, 1e-12)
    order = np.argsort(scores)[::-1][:max(1, top_k)]
    results = []
    for index in order:
        row = rows[int(index)]
        results.append({
            "filename": row["filename"],
            "page": row["page_number"],
            "chunk": row["chunk_index"],
            "text": row["content"],
            "score": round(float(scores[index]), 4),
        })
    return results

def answer_stream(question: str, top_k: int = 4, history: list[dict] | None = None):
    """Search happens now (so errors surface early); the answer is returned as a generator."""
    search_text = question
    if history and len(question) < 50:
        # Short follow-ups like "tell me more" need the previous question to find the right passages.
        last_user = next((t["content"] for t in reversed(history) if t["role"] == "user"), "")
        search_text = f"{last_user} {question}".strip()
    matches = retrieve(search_text, top_k)
    if not matches:
        return iter(["Please upload a document first, then ask me anything about it."])
    context = "\n\n".join(f"From {m['filename']}:\n{m['text']}" for m in matches)
    return stream_answer(question, context, history)
