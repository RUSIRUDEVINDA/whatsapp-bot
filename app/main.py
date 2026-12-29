"""FastAPI app: POST /answer for Make.com, GET /health for the host."""
from __future__ import annotations

import hmac
import json
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .assistant import GENERIC, detect_language
from .envfile import load_env
from .sample_data import write_all
from .sellers import UNKNOWN_SELLER_REPLY, Registry, registry_from_env

log = logging.getLogger("app")
MAX_BODY = 2048


def mask(number: object) -> str:
    s = str(number or "")
    return "*" * max(len(s) - 3, 0) + s[-3:]


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_env()
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    if os.environ.get("SAMPLE_DATA_ON_START", "0") == "1":
        for p in write_all(os.environ.get("DATA_DIR", "data")):
            log.info("generated sample sheet %s", p.name)
    if getattr(app.state, "registry", None) is None:
        app.state.registry = registry_from_env()
    yield


app = FastAPI(title="Smart Business Assistant", lifespan=lifespan)


@app.get("/health")
def health(request: Request) -> dict:
    reg: Registry | None = getattr(request.app.state, "registry", None)
    return {"status": "ok", "sellers": sorted(reg.sellers) if reg else []}


def _authorized(request: Request) -> bool:
    expected = os.environ.get("ANSWER_API_KEY", "")
    given = request.headers.get("x-api-key", "")
    return bool(expected) and hmac.compare_digest(given.encode(), expected.encode())


@app.post("/answer")
async def answer(request: Request) -> JSONResponse:
    if not _authorized(request):
        return JSONResponse({"detail": "unauthorized"}, status_code=401)
    body = await request.body()
    if len(body) > MAX_BODY:
        return JSONResponse({"detail": "body too large"}, status_code=413)
    try:
        data = json.loads(body or b"{}")
        text = str(data.get("text") or "").strip()
        pnid = str(data.get("phone_number_id") or "").strip()
        sender = data.get("from", "")
    except (ValueError, AttributeError):
        return JSONResponse({"detail": "invalid JSON"}, status_code=422)
    if not text:
        return JSONResponse({"detail": "text is required"}, status_code=422)

    try:
        reg: Registry = request.app.state.registry
        seller_id = reg.seller_for_pnid(pnid)
        if seller_id is None:
            log.warning("unknown phone_number_id %s from %s", mask(pnid), mask(sender))
            return JSONResponse({"reply": UNKNOWN_SELLER_REPLY, "route": "unknown_seller"})
        reply = await run_in_threadpool(reg.answer, seller_id, text)  # LLM call blocks; keep the loop free
        log.info("seller=%s from=%s route=%s", seller_id, mask(sender), reply.route)
        return JSONResponse({"reply": reply.text, "route": reply.route})
    except Exception:  # never leave Make without something to send
        log.exception("answer failed for from=%s", mask(sender))
        return JSONResponse({"reply": GENERIC[detect_language(text)], "route": "error"})
