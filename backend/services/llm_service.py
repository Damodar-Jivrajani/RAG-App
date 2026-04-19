"""
LLM streaming service.
Primary: OpenAI gpt-4o
Fallback: Google Gemini 1.5 Pro

Yields Server-Sent Event (SSE) formatted strings for FastAPI StreamingResponse.
"""
from __future__ import annotations
import json
import asyncio
from typing import AsyncGenerator

from config import settings


def _system_prompt(context: str) -> str:
    return f"""You are a helpful AI assistant that answers questions based on provided document context.

INSTRUCTIONS:
- Answer using ONLY the information from the document context below.
- If the answer is not in the context, say: "I couldn't find that information in the document."
- Be concise and accurate. Cite relevant excerpts when helpful.
- Format your response with markdown when it improves readability.
- Never fabricate information not present in the context.

DOCUMENT CONTEXT:
{context}"""


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


# ── OpenAI streaming ──────────────────────────────────────────────────────────

async def _stream_openai(
    messages: list[dict],
) -> AsyncGenerator[str, None]:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    stream = await client.chat.completions.create(
        model=settings.OPENAI_CHAT_MODEL,
        messages=messages,
        stream=True,
        temperature=0.1,
        max_tokens=2048,
    )
    async for chunk in stream:
        delta = chunk.choices[0].delta.content or ""
        if delta:
            yield _sse({"content": delta, "provider": "openai"})


# ── Gemini streaming ──────────────────────────────────────────────────────────

async def _stream_gemini(
    messages: list[dict],
) -> AsyncGenerator[str, None]:
    import google.generativeai as genai

    genai.configure(api_key=settings.GEMINI_API_KEY)

    # Convert OpenAI message format → Gemini
    system_parts = [m["content"] for m in messages if m["role"] == "system"]
    non_system   = [m for m in messages if m["role"] != "system"]

    history = [
        {
            "role": "model" if m["role"] == "assistant" else "user",
            "parts": [m["content"]],
        }
        for m in non_system[:-1]
    ]
    last_user = non_system[-1]["content"] if non_system else ""

    if system_parts:
        last_user = "\n\n".join(system_parts) + "\n\nUser question: " + last_user

    model = genai.GenerativeModel(
        settings.GEMINI_CHAT_MODEL,
        generation_config={"temperature": 0.1, "max_output_tokens": 2048},
    )
    chat = model.start_chat(history=history)

    # Gemini SDK is sync — run in thread + stream manually
    def _sync_stream():
        response = chat.send_message(last_user, stream=True)
        for chunk in response:
            yield chunk.text

    loop = asyncio.get_event_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def _producer():
        try:
            for text in _sync_stream():
                loop.call_soon_threadsafe(queue.put_nowait, text)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)  # sentinel

    import threading
    threading.Thread(target=_producer, daemon=True).start()

    while True:
        text = await queue.get()
        if text is None:
            break
        if text:
            yield _sse({"content": text, "provider": "gemini"})


# ── Public streaming API ──────────────────────────────────────────────────────

async def stream_answer(
    context: str,
    question: str,
    history: list[dict],
) -> AsyncGenerator[str, None]:
    """
    Retrieve context for the question then stream an LLM answer.
    Automatically falls back from OpenAI to Gemini if needed.
    Returns an async generator of SSE strings.
    """
    system = _system_prompt(context)
    messages = (
        [{"role": "system", "content": system}]
        + [{"role": m["role"], "content": m["content"]} for m in history]
        + [{"role": "user", "content": question}]
    )

    # Try OpenAI first (only if key is valid)
    if settings.has_openai:
        try:
            print("[LLM] 🔄 Trying OpenAI (gpt-4o)...")
            async for chunk in _stream_openai(messages):
                yield chunk
            print("[LLM] ✅ OpenAI streaming successful")
            return
        except Exception as exc:
            print(f"[LLM] ⚠️  OpenAI failed: {type(exc).__name__}: {str(exc)[:100]}")
            yield _sse({"providerSwitch": "gemini"})

    # Fallback to Gemini (only if key is valid)
    if settings.has_gemini:
        try:
            print("[LLM] 🔄 Falling back to Gemini (gemini-1.5-pro)...")
            async for chunk in _stream_gemini(messages):
                yield chunk
            print("[LLM] ✅ Gemini streaming successful (using fallback)")
            return
        except Exception as exc:
            print(f"[LLM] ⚠️  Gemini also failed: {type(exc).__name__}: {str(exc)[:100]}")
            error_msg = f"Gemini failed: {type(exc).__name__}"
            yield _sse({"error": error_msg})
            return

    # Both failed or neither is configured
    error_msg = (
        "❌ No LLM provider available!\n"
        f"   OpenAI configured: {settings.has_openai}\n"
        f"   Gemini configured: {settings.has_gemini}\n"
        "   Please add at least one valid API key to .env"
    )
    print(error_msg)
    yield _sse({"error": error_msg})


# ── Non-streaming helper ──────────────────────────────────────────────────────

async def complete(prompt: str) -> str:
    """Single non-streamed completion (for internal use)."""
    try:
        if settings.has_openai:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            resp = await client.chat.completions.create(
                model=settings.OPENAI_CHAT_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=256,
            )
            return resp.choices[0].message.content.strip()
    except Exception:
        pass

    if settings.has_gemini:
        import google.generativeai as genai
        genai.configure(api_key=settings.GEMINI_API_KEY)
        model = genai.GenerativeModel(settings.GEMINI_CHAT_MODEL)
        resp = await asyncio.to_thread(model.generate_content, prompt)
        return resp.text.strip()

    raise RuntimeError("No LLM provider available")
