"""Seller registry: sellers.yaml keyed by WhatsApp phone_number_id, one isolated Assistant per seller."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from .assistant import Assistant, Reply
from .inventory import InventoryStore, SheetStore
from .llm import LLM

log = logging.getLogger(__name__)

UNKNOWN_SELLER_REPLY = "Sorry, this number is not set up for automatic replies yet. The shop will reply soon."


@dataclass(frozen=True)
class Seller:
    seller_id: str
    name: str
    phone_number_id: str
    file: Path
    placeholder: str = ""  # the name in sellers.yaml, also accepted so sample messages need no real ID
    sheet: str = ""  # Google Sheet ID or link; replaces file when set


def load_sellers(config: str | Path, data_dir: str | Path) -> list[Seller]:
    raw = yaml.safe_load(Path(config).read_text(encoding="utf-8")) or {}
    sellers, seen_ids, seen_pnids = [], set(), set()
    for s in raw.get("sellers", []):
        pnid = str(s["phone_number_id"]).strip()
        pnid = os.environ.get(pnid) or pnid  # placeholder like TOY_PNID -> env value if set and non-empty
        seller = Seller(str(s["seller_id"]), str(s["name"]), pnid, Path(data_dir) / s["file"],
                        str(s["phone_number_id"]).strip(),
                        os.environ.get(str(s.get("sheet", "")), "").strip())
        if seller.seller_id in seen_ids or pnid in seen_pnids:
            raise ValueError(f"duplicate seller_id or phone_number_id in {Path(config).name}: {seller.seller_id}")
        seen_ids.add(seller.seller_id)
        seen_pnids.add(pnid)
        sellers.append(seller)
    return sellers


class Registry:
    """Each seller gets its own InventoryStore and Assistant, so one shop's rows never reach another's prompt."""

    def __init__(self, sellers: list[Seller], llm: LLM | None, mode: str = "auto", full_max_rows: int = 100) -> None:
        self.sellers = {s.seller_id: s for s in sellers}
        self.by_pnid = {s.placeholder: s.seller_id for s in sellers if s.placeholder}
        self.by_pnid |= {s.phone_number_id: s.seller_id for s in sellers}
        self.assistants = {
            s.seller_id: Assistant(SheetStore(s.sheet) if s.sheet else InventoryStore(s.file),
                                   llm, s.name, mode, full_max_rows)
            for s in sellers
        }

    def seller_for_pnid(self, phone_number_id: str) -> str | None:
        return self.by_pnid.get(str(phone_number_id).strip())

    def answer(self, seller_id: str, message: str) -> Reply:
        assistant = self.assistants.get(seller_id)
        if assistant is None:
            return Reply(UNKNOWN_SELLER_REPLY, "unknown_seller")
        return assistant.answer(message)


def registry_from_env(llm: LLM | None = None, use_env_llm: bool = True) -> Registry:
    """Build the registry from env: SELLERS_CONFIG, DATA_DIR, RETRIEVAL_MODE, FULL_CONTEXT_MAX_ROWS, LLM_*."""
    if llm is None and use_env_llm:
        from .llm import OpenAICompatLLM
        try:
            llm = OpenAICompatLLM.from_env()
        except RuntimeError as e:
            log.warning("LLM not configured (%s); replies will use sheet-built fallbacks", e)
    sellers = load_sellers(os.environ.get("SELLERS_CONFIG", "sellers.yaml"), os.environ.get("DATA_DIR", "data"))
    return Registry(sellers, llm, os.environ.get("RETRIEVAL_MODE", "auto"),
                    int(os.environ.get("FULL_CONTEXT_MAX_ROWS", "100")))
