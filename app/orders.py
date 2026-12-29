"""Order flow and PayHere sandbox checkout. All wording, prices and totals are built in code, never by the LLM."""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from .assistant import detect_language
from .inventory import Inventory, Product
from .retrieval import format_price, search_products, tokenize

CHECKOUT_URL = "https://sandbox.payhere.lk/pay/checkout"
CURRENCY = "LKR"
SESSION_SECONDS = 30 * 60

_INTENT = re.compile(r"\b(order|oder|buy|purchase|ganna|gannawa|gnna)\b|ඇණවුම|ඕඩර්|ගන්න", re.I)
_EXPLICIT = re.compile(r"\b(order|oder)\b|ඇණවුම|ඕඩර්", re.I)
_CANCEL = {"cancel", "stop", "no", "epa", "එපා", "නැහැ", "නෑ"}
_YES = {"yes", "y", "ok", "okay", "confirm", "ow", "owu", "hari", "ඔව්", "හරි"}
_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "deka": 2, "dekak": 2, "thuna": 3, "thunak": 3,
          "hatharak": 4, "pahak": 5, "දෙකක්": 2, "තුනක්": 3}
_ONE = {"one": 1, "eka": 1, "ekak": 1, "එකක්": 1, "එකයි": 1}  # "ganna one" means "want", so only when asked

TEXT = {
    "which": {"en": "Which item would you like to order? We have: {names}",
              "si": "ඔබට ඇණවුම් කිරීමට අවශ්‍ය භාණ්ඩය කුමක්ද? තිබෙන්නේ: {names}"},
    "qty": {"en": "{name}, {price} each. How many would you like?",
            "si": "{name}, එකක් {price}. ඔබට කීයක් අවශ්‍යද?"},
    "stock": {"en": "Sorry, only {stock} left. How many would you like?",
              "si": "සමාවෙන්න, ඉතිරිව ඇත්තේ {stock}ක් පමණි. ඔබට කීයක් අවශ්‍යද?"},
    "out": {"en": "Sorry, {name} is out of stock.", "si": "සමාවෙන්න, {name} දැනට තොග අවසන්."},
    "address": {"en": "Please send your name and delivery address.",
                "si": "කරුණාකර ඔබේ නම සහ බෙදාහැරීමේ ලිපිනය එවන්න."},
    "confirm": {"en": "Your order: {qty} x {name} = {total}\nTo: {address}\nReply YES to confirm or CANCEL to stop.",
                "si": "ඔබේ ඇණවුම: {qty} x {name} = {total}\nලිපිනය: {address}\nතහවුරු කිරීමට ඔව්, නවත්වන්න CANCEL."},
    "placed": {"en": "Order {id} placed. Delivery is charged separately.",
               "si": "ඇණවුම {id} ලැබුණා. බෙදාහැරීමේ ගාස්තුව වෙනම අය කෙරේ."},
    "pay": {"en": "\nPay here (test payment): {link}", "si": "\nමෙතැනින් ගෙවන්න (පරීක්ෂණ ගෙවීමක්): {link}"},
    "cancel": {"en": "Order cancelled.", "si": "ඇණවුම අවලංගු කළා."},
}


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest().upper()


def payhere_configured() -> bool:
    return bool(os.environ.get("PAYHERE_MERCHANT_ID") and os.environ.get("PAYHERE_MERCHANT_SECRET"))


def _quantity(text: str, name: str, asked: bool) -> int | None:
    skip = set(tokenize(name))
    words = {**_WORDS, **_ONE} if asked else _WORDS
    for t in tokenize(text):
        if t in skip:
            continue
        m = re.fullmatch(r"(\d{1,3})(k|ක්)?", t)
        if m:
            return int(m.group(1)) or None
        if t in words:
            return words[t]
    return None


class Orders:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.lock = threading.Lock()
        self.sessions: dict[tuple[str, str], dict] = {}
        self.orders: dict[str, dict] = {}
        if self.path and self.path.is_file():
            self.orders = json.loads(self.path.read_text(encoding="utf-8"))

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.orders, ensure_ascii=False, indent=1), encoding="utf-8")

    def handle(self, seller_id: str, sender: str, message: str, inv: Inventory) -> tuple[str, dict | None] | None:
        """(reply, new_order_or_None) when the message belongs to an order, else None for the normal answer."""
        with self.lock:
            return self._handle((seller_id, sender), " ".join(message.split())[:300], inv)

    def _handle(self, key: tuple[str, str], msg: str, inv: Inventory) -> tuple[str, dict | None] | None:
        lang = detect_language(msg)
        words = set(tokenize(msg))
        session = self.sessions.get(key)
        if session and time.time() - session["at"] > SESSION_SECONDS:
            session = self.sessions.pop(key) and None

        def say(kind: str, **kw) -> str:
            return TEXT[kind][session["lang"] if session else lang].format(**kw)

        if session is None:
            if not _INTENT.search(msg):
                return None
            found = search_products(msg, inv.products)
            if len(found) != 1 and not _EXPLICIT.search(msg):
                return None
            session = self.sessions[key] = {"step": "item", "at": time.time(), "lang": lang}
            if len(found) != 1:
                return say("which", names=", ".join(p.name for p in (found or inv.products)[:8])), None
            return self._pick(key, session, found[0], _quantity(msg, found[0].name, False), say), None

        session["at"] = time.time()
        if words & _CANCEL and len(words) <= 3:
            del self.sessions[key]
            return say("cancel"), None
        if "?" in msg:
            return None  # a question in the middle of ordering gets a normal answer; the order stays open
        step = session["step"]
        if step == "item":
            found = search_products(msg, inv.products)
            if len(found) != 1:
                return say("which", names=", ".join(p.name for p in (found or inv.products)[:8])), None
            return self._pick(key, session, found[0], _quantity(msg, found[0].name, False), say), None

        product = next((p for p in inv.products if p.name == session["name"]), None)
        if product is None:  # removed from the sheet while ordering
            del self.sessions[key]
            return None
        if step == "qty":
            qty = _quantity(msg, product.name, True)
            return (self._pick(key, session, product, qty, say), None) if qty else None
        if step == "address":
            if len(msg) < 8:
                return say("address"), None
            session.update(step="confirm", address=msg)
            return self._summary(session, product, say), None
        if words & _YES and len(words) <= 3:
            if product.stock is not None and product.stock < session["qty"]:
                session["step"] = "qty"
                return say("stock", stock=product.stock), None
            del self.sessions[key]
            return self._place(key, session, product, say)
        return self._summary(session, product, say), None

    def _pick(self, key, session: dict, product: Product, qty: int | None, say) -> str:
        if product.stock is not None and product.stock <= 0:
            del self.sessions[key]
            return say("out", name=product.name)
        session.update(step="qty", name=product.name)
        if not qty:
            return say("qty", name=product.name, price=format_price(product.price))
        if product.stock is not None and qty > product.stock:
            return say("stock", stock=product.stock)
        session.update(step="address", qty=qty)
        return say("address")

    def _summary(self, session: dict, product: Product, say) -> str:
        total = None if product.price is None else product.price * session["qty"]
        return say("confirm", qty=session["qty"], name=product.name, total=format_price(total),
                   address=session["address"])

    def _place(self, key, session: dict, product: Product, say) -> tuple[str, dict]:
        order_id = "OD" + secrets.token_hex(5).upper()
        order = {"id": order_id, "seller_id": key[0], "customer": key[1], "item": product.name,
                 "qty": session["qty"], "address": session["address"], "lang": session["lang"], "paid": False,
                 "total": None if product.price is None else round(product.price * session["qty"], 2)}
        self.orders[order_id] = order
        self.save()
        reply = say("placed", id=order_id)
        if order["total"] and payhere_configured():
            base = (os.environ.get("PAY_BASE_URL") or "http://localhost:8000").rstrip("/")
            reply += say("pay", link=f"{base}/pay/{order_id}")
        return reply, order

    def checkout_page(self, order_id: str) -> str | None:
        order = self.orders.get(order_id)
        if not order or not order["total"] or order["paid"] or not payhere_configured():
            return None
        merchant, secret = os.environ["PAYHERE_MERCHANT_ID"], os.environ["PAYHERE_MERCHANT_SECRET"]
        base = (os.environ.get("PAY_BASE_URL") or "http://localhost:8000").rstrip("/")
        public = os.environ.get("N8N_PUBLIC_URL", "").rstrip("/")
        amount = f"{order['total']:.2f}"
        fields = {
            "merchant_id": merchant, "return_url": f"{base}/pay/done", "cancel_url": f"{base}/pay/done",
            "notify_url": f"{public}/webhook/payhere-notify", "order_id": order_id,
            "items": f"{order['qty']} x {order['item']}", "currency": CURRENCY, "amount": amount,
            "first_name": "WhatsApp", "last_name": "Customer", "email": "customer@example.com",
            "phone": order["customer"], "address": order["address"], "city": "Colombo", "country": "Sri Lanka",
            "hash": _md5(merchant + order_id + amount + CURRENCY + _md5(secret)),
        }
        inputs = "".join(f'<input type="hidden" name="{k}" value="{html.escape(str(v), quote=True)}">'
                         for k, v in fields.items())
        return (f'<!doctype html><meta charset="utf-8"><title>Test payment</title>'
                f'<form method="post" action="{CHECKOUT_URL}">{inputs}'
                f"<p>{html.escape(fields['items'])}: Rs. {amount}</p><button>Pay with PayHere (sandbox)</button></form>"
                f"<script>document.forms[0].submit()</script>")

    def confirm_payment(self, data: dict) -> dict | None:
        """The order, the first time a correctly signed successful payment for the right amount arrives."""
        get = lambda k: str(data.get(k, ""))  # noqa: E731
        secret = os.environ.get("PAYHERE_MERCHANT_SECRET", "")
        if not secret or get("merchant_id") != os.environ.get("PAYHERE_MERCHANT_ID"):
            return None
        expected = _md5(get("merchant_id") + get("order_id") + get("payhere_amount") + get("payhere_currency")
                        + get("status_code") + _md5(secret))
        if not hmac.compare_digest(expected.encode(), get("md5sig").upper().encode()):
            return None
        with self.lock:
            order = self.orders.get(get("order_id"))
            if (not order or order["paid"] or get("status_code") != "2" or get("payhere_currency") != CURRENCY
                    or get("payhere_amount").replace(",", "") != f"{order['total'] or 0:.2f}"):
                return None
            order["paid"] = True
            self.save()
            return order
