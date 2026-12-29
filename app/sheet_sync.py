"""Tell the seller's Google Sheet about orders through its Apps Script web app (stock down, order log)."""
from __future__ import annotations

import json
import logging
import os
import urllib.request

log = logging.getLogger(__name__)


def sync_order(order: dict, event: str) -> bool:
    """event: "placed" or "paid". Does nothing until SHEET_WEBHOOK_URL and SHEET_WEBHOOK_KEY are set."""
    url, key = os.environ.get("SHEET_WEBHOOK_URL", ""), os.environ.get("SHEET_WEBHOOK_KEY", "")
    if not url.startswith("https://script.google.com/") or not key or order.get("seller_id") != "toy":
        return False
    fields = ("id", "item", "qty", "total", "customer", "address")
    body = json.dumps({"key": key, "event": event, **{k: order.get(k) for k in fields}}).encode()
    try:
        req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:  # Apps Script answers through a redirect
            ok = bool(json.loads(r.read(4096)).get("ok"))
    except Exception as e:
        log.error("sheet update failed for order %s: %s", order.get("id"), type(e).__name__)
        return False
    if not ok:
        log.error("sheet refused the update for order %s", order.get("id"))
    return ok
