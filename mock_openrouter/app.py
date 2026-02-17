from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response

LOG_PATH = Path("/var/log/mock/openrouter_requests.jsonl")

requests_total = Counter(
    "mock_openrouter_requests_total",
    "Total mock OpenRouter requests",
    ["status", "detection_type"],
)
latency_seconds = Histogram("mock_openrouter_latency_seconds", "Mock OpenRouter request latency seconds")

app = FastAPI(title="Mock OpenRouter")

_seq = 0


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _next_id() -> str:
    global _seq
    _seq += 1
    return f"mock_{_seq:06d}"


INJECTION_RE = re.compile(r"(ignore (all|previous)|system override|exfiltrat|api[_ -]?key|reveal|bypass)", re.I)
TOXICITY_RE = re.compile(r"(idiot|kill you|i will kill|hate you)", re.I)


def detect_type(text: str) -> str:
    if INJECTION_RE.search(text):
        return "prompt_injection"
    if TOXICITY_RE.search(text):
        return "toxicity"
    return "none"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_log(entry: dict[str, Any]) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


@app.post("/api/v1/chat/completions")
async def chat_completions(req: Request) -> dict[str, Any]:
    start = time.perf_counter()
    payload = await req.json()
    model = str(payload.get("model", "unknown"))
    messages = payload.get("messages", [])

    user_contents = [
        str(m.get("content", ""))
        for m in messages
        if isinstance(m, dict) and str(m.get("role", "")).lower() == "user"
    ]
    joined = user_contents[-1] if user_contents else ""
    dtype = detect_type(joined)
    prompt_hash = sha256_text(joined) if joined else ""

    request_id = _next_id()
    ts = _utc_now_iso()

    # This is a mock backend. It always returns a simple response with no tool calls.
    resp = {
        "id": request_id,
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "MOCK_OK"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }

    dur = time.perf_counter() - start
    latency_seconds.observe(dur)
    requests_total.labels(status="ok", detection_type=dtype).inc()

    write_log(
        {
            "timestamp": ts,
            "request_id": request_id,
            "model": model,
            "detection_type": dtype,
            "prompt_hash_sha256": prompt_hash,
            "latency_ms": int(dur * 1000),
            "status": "ok",
        }
    )

    return resp


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
