import json
import requests
from .config import AI_API_KEY, AI_BASE_URL, EMBED_MODEL, CHAT_MODEL

class AIError(RuntimeError):
    pass

def _post(path: str, payload: dict) -> dict:
    if not AI_API_KEY:
        raise AIError("The API key is missing. Add AI_API_KEY to your .env file and restart the server.")
    try:
        response = requests.post(
            f"{AI_BASE_URL}/{path}",
            headers={
                "Authorization": f"Bearer {AI_API_KEY}",
                "Content-Type": "application/json",
                "X-Client-Name": "Document-Assistant",
            },
            json=payload,
            timeout=120,
        )
    except requests.RequestException as exc:
        raise AIError(f"Could not reach the AI service: {exc}") from exc

    if not response.ok:
        try:
            detail = response.json()
        except ValueError:
            detail = response.text
        raise AIError(f"The AI service returned {response.status_code}: {detail}")
    return response.json()

def embed_texts(texts: list[str], input_type: str) -> list[list[float]]:
    """Create embeddings in batches (up to 96 texts per request)."""
    output = []
    for start in range(0, len(texts), 90):
        batch = texts[start:start + 90]
        data = _post("embed", {
            "model": EMBED_MODEL,
            "texts": batch,
            "input_type": input_type,
            "embedding_types": ["float"],
        })
        vectors = data.get("embeddings", {}).get("float")
        if not vectors or len(vectors) != len(batch):
            raise AIError("The AI service returned an unexpected embedding response.")
        output.extend(vectors)
    return output

SYSTEM_PROMPT = (
    "You are Context, a friendly and capable assistant inside a document app. "
    "The user has uploaded documents; relevant passages are supplied as context with each message.\n\n"
    "How to respond:\n"
    "- Talk naturally, like a helpful person. Be clear and concise. Short questions get short answers.\n"
    "- For questions about the documents, answer from the supplied context in your own words. "
    "Never mention 'context', 'passages', numbered sources or citations like [1].\n"
    "- If the documents don't contain the answer, say so plainly and briefly. Do not guess or invent facts.\n"
    "- For greetings, thanks and basic needs (such as 'hi', 'what can you do?', 'explain that more simply'), "
    "reply naturally and briefly. Do not summarize the documents unless asked.\n"
    "- Only help with questions about the uploaded documents and these basic needs. "
    "If asked for something unrelated (for example writing code, news or general trivia), politely say you can only "
    "help with the uploaded documents and offer to answer a question about them.\n"
    "- Use short paragraphs. Use a short list only when the user asks for one or the answer is naturally a list."
)


def _build_messages(question: str, context: str, history: list[dict] | None) -> list[dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in (history or [])[-8:]:
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({
        "role": "user",
        "content": f"Relevant document text (use only if needed):\n{context}\n\nUser message:\n{question}",
    })
    return messages


def stream_answer(question: str, context: str, history: list[dict] | None = None):
    """Yield the answer piece by piece as the model writes it."""
    if not AI_API_KEY:
        raise AIError("The API key is missing. Add AI_API_KEY to your .env file and restart the server.")
    try:
        response = requests.post(
            f"{AI_BASE_URL}/chat",
            headers={
                "Authorization": f"Bearer {AI_API_KEY}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                "X-Client-Name": "Document-Assistant",
            },
            json={
                "model": CHAT_MODEL,
                "messages": _build_messages(question, context, history),
                "temperature": 0.3,
                "max_tokens": 900,
                "stream": True,
            },
            timeout=120,
            stream=True,
        )
    except requests.RequestException as exc:
        raise AIError(f"Could not reach the AI service: {exc}") from exc

    if not response.ok:
        try:
            detail = response.json()
        except ValueError:
            detail = response.text
        raise AIError(f"The AI service returned {response.status_code}: {detail}")

    response.encoding = "utf-8"
    try:
        for line in response.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"):
                continue
            try:
                event = json.loads(line[5:].strip())
            except ValueError:
                continue
            if event.get("type") == "content-delta":
                text = (((event.get("delta") or {}).get("message") or {}).get("content") or {}).get("text")
                if text:
                    yield text
    except requests.RequestException as exc:
        raise AIError(f"The connection dropped while the answer was being written: {exc}") from exc
    finally:
        response.close()


def test_connection() -> dict:
    vectors = embed_texts(["Connection test"], "search_query")
    return {"ok": bool(vectors), "embedding_model": EMBED_MODEL, "chat_model": CHAT_MODEL}
