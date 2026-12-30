"""Excel inventory loader with an mtime-based cache."""
from __future__ import annotations

import io
import logging
import re
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Callable

from openpyxl import load_workbook

log = logging.getLogger(__name__)
MAX_SHEET_BYTES = 5_000_000


class InventoryError(Exception):
    pass


@dataclass(frozen=True)
class Product:
    name: str
    category: str = ""
    size: str = ""
    color: str = ""
    price: float | None = None
    stock: int | None = None  # None = unknown, ask seller
    description: str = ""
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class FAQ:
    question: str
    answer: str


@dataclass(frozen=True)
class Inventory:
    products: tuple[Product, ...]
    faqs: tuple[FAQ, ...]


_HEADERS = {
    "name": ("name", "product", "item", "title"),
    "category": ("category", "type"),
    "size": ("size",),
    "color": ("color", "colour"),
    "price": ("price", "unit price", "rs"),
    "stock": ("stock", "qty", "quantity"),
    "description": ("description", "details"),
    "aliases": ("aliases", "keywords", "tags"),
}


def _text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _parse_price(v: object) -> float | None:
    s = re.sub(r"[^\d.]", "", _text(v).lower().replace("rs", "")).strip(".")
    try:
        return float(s)
    except ValueError:
        return None


def _parse_stock(v: object) -> int | None:
    s = _text(v)
    if not s:
        return None
    try:
        return int(float(s.replace(",", "")))
    except ValueError:
        return None


def _column_map(header: list[str]) -> dict[str, int]:
    cols: dict[str, int] = {}
    for field, names in _HEADERS.items():
        for name in names:
            if name in header:
                cols[field] = header.index(name)
                break
    return cols


def _sheet(wb, name: str):
    for title in wb.sheetnames:
        if title.strip().lower() == name:
            return wb[title]
    return None


def load_inventory(path: Path | BinaryIO) -> Inventory:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = _sheet(wb, "inventory")
        if ws is None:
            raise InventoryError("Sheet 'Inventory' not found")
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            raise InventoryError("Inventory sheet is empty")
        cols = _column_map([_text(c).lower() for c in rows[0]])
        if "name" not in cols:
            raise InventoryError("Inventory sheet has no name/product/item/title column")

        def cell(row: tuple, field: str) -> object:
            i = cols.get(field)
            return row[i] if i is not None and i < len(row) else None

        products = []
        for row in rows[1:]:
            name = _text(cell(row, "name"))
            if not name:
                continue
            aliases = tuple(a.strip() for a in re.split(r"[,;]", _text(cell(row, "aliases"))) if a.strip())
            products.append(Product(
                name=name,
                category=_text(cell(row, "category")),
                size=_text(cell(row, "size")),
                color=_text(cell(row, "color")),
                price=_parse_price(cell(row, "price")),
                stock=_parse_stock(cell(row, "stock")),
                description=_text(cell(row, "description")),
                aliases=aliases,
            ))

        faqs = []
        fws = _sheet(wb, "faq")
        if fws is not None:
            frows = list(fws.iter_rows(values_only=True))
            if frows:
                h = [_text(c).lower() for c in frows[0]]
                if "question" in h and "answer" in h:
                    qi, ai = h.index("question"), h.index("answer")
                    for r in frows[1:]:
                        q = _text(r[qi]) if qi < len(r) else ""
                        a = _text(r[ai]) if ai < len(r) else ""
                        if q and a:
                            faqs.append(FAQ(q, a))
        return Inventory(tuple(products), tuple(faqs))
    finally:
        wb.close()


class InventoryStore:
    """Reloads the workbook only when its mtime/size changes; keeps the last good copy on failure."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._inv: Inventory | None = None
        self._sig: tuple[int, int] | None = None

    def get(self) -> Inventory:
        try:
            st = self.path.stat()
            sig = (st.st_mtime_ns, st.st_size)
        except OSError as e:
            if self._inv is not None:
                log.error("inventory file unreadable, serving last good copy: %s", e)
                return self._inv
            raise InventoryError(f"Inventory file not found: {self.path.name}") from e
        if self._inv is None or sig != self._sig:
            try:
                self._inv = load_inventory(self.path)
            except Exception as e:  # keep serving the last good copy
                log.error("inventory reload failed: %s", e)
                if self._inv is None:
                    raise
            self._sig = sig
        return self._inv


def sheet_id(ref: str) -> str:
    """Accept a Google Sheet ID or its full link."""
    m = re.search(r"/spreadsheets/d/([\w-]+)", ref)
    found = m.group(1) if m else ref.strip()
    if not re.fullmatch(r"[\w-]{20,}", found):
        raise ValueError("not a Google Sheet ID or link")
    return found


def fetch_sheet(sid: str) -> bytes:
    """Download a link-shared Google Sheet as xlsx."""
    url = f"https://docs.google.com/spreadsheets/d/{sid}/export?format=xlsx"
    with urllib.request.urlopen(url, timeout=10) as resp:
        data = resp.read(MAX_SHEET_BYTES + 1)
    if len(data) > MAX_SHEET_BYTES:
        raise InventoryError("Google Sheet is too large")
    if not data.startswith(b"PK"):  # Google answers with a sign-in page when the sheet is private
        raise InventoryError("Google Sheet is not shared as 'Anyone with the link: Viewer'")
    return data


class SheetStore:
    """Google Sheet source: refreshed at most every ttl seconds; keeps the last good copy on failure."""

    def __init__(self, ref: str, ttl: float = 60.0, fetch: Callable[[str], bytes] = fetch_sheet,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.sid, self.ttl, self.fetch, self.clock = sheet_id(ref), ttl, fetch, clock
        self._inv: Inventory | None = None
        self._checked = 0.0

    def get(self) -> Inventory:
        if self._inv is not None and self.clock() - self._checked < self.ttl:
            return self._inv
        try:
            self._inv = load_inventory(io.BytesIO(self.fetch(self.sid)))
        except Exception as e:
            reason = str(e) if isinstance(e, InventoryError) else type(e).__name__
            if self._inv is None:
                raise InventoryError(f"Google Sheet unavailable: {reason}") from e
            log.error("Google Sheet refresh failed, serving last good copy: %s", reason)
        self._checked = self.clock()
        return self._inv
