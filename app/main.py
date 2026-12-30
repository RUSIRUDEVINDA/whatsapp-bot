"""FastAPI app: POST /answer for n8n, order payment pages, PayHere notifications, GET /health."""
from __future__ import annotations

import hmac
import json
import logging
import os
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from .assistant import GENERIC, detect_language
from .envfile import load_env
from .inventory import InventoryError
from .orders import Orders
from .sample_data import write_all
from .sellers import UNKNOWN_SELLER_REPLY, Registry, registry_from_env
from .sheet_sync import sync_order
from .voice import Voice

log = logging.getLogger("app")
MAX_BODY = 2048
NO_VOICE = "Sorry, I couldn't understand the voice message. Please type it. / හඬ පණිවිඩය තේරුණේ නැහැ, කරුණාකර ටයිප් කරන්න."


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
    if getattr(app.state, "orders", None) is None:
        app.state.orders = Orders(os.path.join(os.environ.get("DATA_DIR", "data"), "orders.json"))
    if getattr(app.state, "voice", None) is None:
        app.state.voice = Voice()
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


def _alert_owner(voice: Voice, pnid: str, order: dict, paid: bool) -> None:
    owner = os.environ.get("OWNER_WHATSAPP_NUMBER", "")
    if not owner:
        return
    spoken = (f"Payment received for order {order['id']}. Please check." if paid else
              f"You have a new order. {order['qty']} {order['item']}. Please check.")
    details = (f"{'PAID (sandbox)' if paid else 'NEW ORDER'} {order['id']}\n{order['qty']} x {order['item']}"
               f" = Rs. {order['total'] or 0:,.2f}\nCustomer: {order['customer']}\nAddress: {order['address']}")
    for send, text in ((voice.send_text, details), (voice.send_voice, spoken)):
        try:  # outside Meta's 24-hour window this fails: the owner has to message the shop number first
            send(pnid, owner, text)
        except Exception as e:
            log.error("owner alert failed for order %s: %s", order["id"], type(e).__name__)


def _reply_for(state, seller_id: str, sender: str, text: str) -> tuple[str, str, dict | None]:
    reg: Registry = state.registry
    if sender:
        try:
            result = state.orders.handle(seller_id, sender, text, reg.assistants[seller_id].store.get())
        except InventoryError:
            result = None
        if result:
            return result[0], "order", result[1]
    reply = reg.answer(seller_id, text)
    return reply.text, reply.route, None


@app.post("/answer")
async def answer(request: Request, tasks: BackgroundTasks) -> JSONResponse:
    if not _authorized(request):
        return JSONResponse({"detail": "unauthorized"}, status_code=401)
    body = await request.body()
    if len(body) > MAX_BODY:
        return JSONResponse({"detail": "body too large"}, status_code=413)
    try:
        data = json.loads(body or b"{}")
        text = str(data.get("text") or "").strip()
        audio = str(data.get("audio_id") or "").strip()
        pnid = str(data.get("phone_number_id") or "").strip()
        sender = str(data.get("from") or "")
        test = bool(data.get("test"))
    except (ValueError, AttributeError):
        return JSONResponse({"detail": "invalid JSON"}, status_code=422)
    if not text and not audio:
        return JSONResponse({"detail": "text is required"}, status_code=422)

    state = request.app.state
    try:
        seller_id = state.registry.seller_for_pnid(pnid)
        if seller_id is None:
            log.warning("unknown phone_number_id %s from %s", mask(pnid), mask(sender))
            return JSONResponse({"reply": UNKNOWN_SELLER_REPLY, "route": "unknown_seller"})
        if audio:
            try:
                text = await run_in_threadpool(state.voice.transcribe, audio)
            except Exception as e:
                log.error("transcription failed: %s", type(e).__name__)
                text = ""
            if not text:
                return JSONResponse({"reply": NO_VOICE, "route": "voice_error"})
        # blocking calls (LLM, sheet); keep the loop free
        reply, route, order = await run_in_threadpool(_reply_for, state, seller_id, sender, text)
        log.info("seller=%s from=%s route=%s voice=%s", seller_id, mask(sender), route, bool(audio))
        out = {"reply": reply, "route": route}
        if audio:
            try:
                out["audio_id"] = await run_in_threadpool(state.voice.voice_note, pnid, reply)
            except Exception as e:  # the text reply still goes out
                log.error("voice reply failed: %s", type(e).__name__)
        if order and not test:
            order["phone_number_id"] = pnid
            state.orders.save()
            tasks.add_task(sync_order, order, "placed")
            tasks.add_task(_alert_owner, state.voice, pnid, order, False)
        return JSONResponse(out)
    except Exception:  # never leave the caller without something to send
        log.exception("answer failed for from=%s", mask(sender))
        return JSONResponse({"reply": GENERIC[detect_language(text)], "route": "error"})


@app.get("/pay/done")
def pay_done() -> HTMLResponse:
    return HTMLResponse("<p>Thank you. You can go back to WhatsApp.</p>")


@app.get("/pay/{order_id}")
def pay(order_id: str, request: Request) -> HTMLResponse:
    page = request.app.state.orders.checkout_page(order_id)
    return HTMLResponse(page) if page else HTMLResponse("<p>Nothing to pay for this link.</p>", status_code=404)


def _payment_messages(voice: Voice, order: dict) -> None:
    pnid = order.get("phone_number_id", "")
    try:
        voice.send_text(pnid, order["customer"], f"Payment received for order {order['id']}. Thank you!")
    except Exception as e:
        log.error("payment confirmation failed for order %s: %s", order["id"], type(e).__name__)
    _alert_owner(voice, pnid, order, True)


@app.post("/payhere/notify")
async def payhere_notify(request: Request, tasks: BackgroundTasks) -> JSONResponse:
    """PayHere's server callback, forwarded by n8n. The md5sig is the authentication."""
    body = await request.body()
    if len(body) > 8 * MAX_BODY:
        return JSONResponse({"detail": "body too large"}, status_code=413)
    try:
        data = json.loads(body) if body.lstrip().startswith(b"{") else dict(parse_qsl(body.decode()))
    except ValueError:
        return JSONResponse({"detail": "invalid body"}, status_code=422)
    order = request.app.state.orders.confirm_payment(data)
    if order:
        tasks.add_task(sync_order, order, "paid")
        tasks.add_task(_payment_messages, request.app.state.voice, order)
    return JSONResponse({"ok": True, "paid": bool(order)})
