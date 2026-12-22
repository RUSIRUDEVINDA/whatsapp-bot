"""Tokenising, synonyms and fuzzy retrieval. Scores are a SUM of token matches, never a mean."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .inventory import FAQ, Product

THRESHOLD = 0.8
_TOKEN = re.compile(r"[\w\u0d80-\u0dff\u200d]+")

_GROUPS = {
    "shirt": "shirt shart sharts kamisaya kamisa කමිසය කමිස",
    "pants": "pants kalisama kalisam trousers කලිසම කලිසමක්",
    "jean": "jeans jean jeens jeen",
    "toy": "toy sellam sellama සෙල්ලම් සෙල්ලම",
}
SYNONYMS = {v: k for k, vs in _GROUPS.items() for v in vs.split()}

STOPWORDS = frozenset("""
a an the is are was do does did you your yours i me my we us it to of for in on at with and or any some
have has had got get can could will would want need know about tell show give buy there here this that
what which who how much many please pls price prices cost size available stock
ekak eka ekata thiyenawada thiyenawd thiyanawada thiyenne thiyanawa mokada monawada mokakda kiyada kiyala
kiyanna kohomada mata oni one oya oyala oyalage oyage mage badu denawada da neda nadda tika gana ai
තියෙනවාද තියෙනවා තියෙන්නේ ද මොකක්ද කීයද මට
""".split())


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def canon(tok: str) -> str:
    stem = tok[:-1] if len(tok) > 3 and tok.endswith("s") else tok
    return SYNONYMS.get(tok, SYNONYMS.get(stem, stem))


def query_tokens(text: str) -> list[str]:
    return [canon(t) for t in tokenize(text) if t not in STOPWORDS]


def _match(q: str, tokens: list[str]) -> float:
    best = 0.0
    for t in tokens:
        if q == t:
            return 1.0
        if len(q) >= 4 and len(t) >= 4:
            r = SequenceMatcher(None, q, t).ratio()
            if r >= 0.8:
                best = max(best, 0.8 * r)
    return best


def _score(qtoks: list[str], index: list[str]) -> float:
    return sum(_match(q, index) for q in qtoks)


def _product_index(p: Product) -> list[str]:
    fields = [p.name, p.category, p.size, p.color, *p.aliases]
    return [canon(t) for f in fields for t in tokenize(f)]


def search_products(query: str, products: tuple[Product, ...] | list[Product], k: int = 5) -> list[Product]:
    qtoks = query_tokens(query)
    scored = []
    for i, p in enumerate(products):
        s = _score(qtoks, _product_index(p))
        if s >= THRESHOLD:
            in_stock = p.stock is None or p.stock > 0
            scored.append((-s, not in_stock, i, p))
    scored.sort(key=lambda x: x[:3])
    return [x[3] for x in scored[:k]]


def search_faqs(query: str, faqs: tuple[FAQ, ...] | list[FAQ], k: int = 2) -> list[FAQ]:
    qtoks = query_tokens(query)
    scored = []
    for i, f in enumerate(faqs):
        s = _score(qtoks, [canon(t) for t in tokenize(f.question + " " + f.answer)])
        if s >= THRESHOLD:
            scored.append((-s, i, f))
    scored.sort(key=lambda x: x[:2])
    return [x[2] for x in scored[:k]]


def availability(stock: int | None) -> str:
    if stock is None:
        return "ask seller"
    if stock <= 0:
        return "out of stock"
    if stock <= 3:
        return f"only {stock} left"
    return "in stock"


def format_price(price: float | None) -> str:
    if price is None:
        return "price: ask seller"
    return f"Rs. {price:,.0f}" if float(price).is_integer() else f"Rs. {price:,.2f}"


def render_row(p: Product) -> str:
    parts = [p.name, p.category, p.size and f"size {p.size}", p.color, format_price(p.price), availability(p.stock)]
    if p.description:
        parts.append(p.description[:80])
    return "- " + " | ".join(x for x in parts if x)
