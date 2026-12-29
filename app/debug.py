"""Shared helpers for the console, CLI chat and evals: a registry plus the exact prompt sent for a reply."""
from __future__ import annotations

from .assistant import Reply, build_user_prompt
from .envfile import load_env
from .inventory import FAQ, Product
from .retrieval import search_faqs, search_products
from .sellers import Registry, registry_from_env


class OfflineLLM:
    """Deterministic stand-in for a real model: OUT_OF_SCOPE when nothing matches, else the matched sheet rows."""

    def __call__(self, system: str, user: str) -> str:
        context = user.split("<CONTEXT>\n", 1)[1].split("\n</CONTEXT>", 1)[0]
        message = user.split("<<<CUSTOMER\n", 1)[1].rsplit("\nCUSTOMER>>>", 1)[0]
        products = [_row_product(line) for line in context.splitlines() if line.startswith("- ") and " | " in line]
        faqs = [FAQ(*line[5:].split(" A: ", 1)) for line in context.splitlines() if line.startswith("- Q: ")]
        hits = [p.name for p in search_products(message, products)]
        answers = [f.answer for f in search_faqs(message, faqs)]
        if not hits and not answers:
            return "OUT_OF_SCOPE"
        lines = [line for line in context.splitlines() if any(line.startswith(f"- {h} |") for h in hits)]
        return "\n".join(lines + answers)


def _row_product(line: str) -> Product:
    return Product(name=line[2:].split(" | ", 1)[0], aliases=tuple(line[2:].split(" | ")[1:]))


def make_registry(offline: bool) -> Registry:
    load_env()
    return registry_from_env(OfflineLLM()) if offline else registry_from_env()


def prompt_for(registry: Registry, seller_id: str, message: str, reply: Reply) -> tuple[str, str]:
    """System and user prompt as sent to the LLM (empty when the route made no LLM call)."""
    if not reply.context:
        return "", ""
    msg = " ".join(message.split())[:500]
    return registry.assistants[seller_id].system, build_user_prompt(reply.context, msg)


def estimate_tokens(*texts: str) -> int:
    return sum(len(t) for t in texts) // 4
