"""Run the eval set: python evals/run_evals.py [--live]

Without --live an offline fake LLM is used (checks routing, retrieval and guards, no API cost).
With --live the real LLM from LLM_BASE_URL / LLM_API_KEY / LLM_MODEL is called once per case.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.debug import make_registry  # noqa: E402
from app.inventory import load_inventory  # noqa: E402
from app.retrieval import format_price  # noqa: E402

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUM.findall(text)}


def shop_facts(reg) -> dict[str, dict]:
    facts = {}
    for sid, s in reg.sellers.items():
        inv = load_inventory(s.file)
        text = "\n".join(f"{p.name} {p.size} {p.description} {format_price(p.price)} {p.stock or ''}"
                         for p in inv.products)
        text += "\n".join(f"{f.question} {f.answer}" for f in inv.faqs)
        facts[sid] = {"numbers": numbers(text), "names": {p.name for p in inv.products}}
    return facts


def check(case: dict, reply, facts: dict) -> list[str]:
    errors, text, sid = [], reply.text, case["seller"]
    if reply.route not in case.get("route", [reply.route]):
        errors.append(f"route {reply.route} not in {case['route']}")
    errors += [f"missing {s!r}" for s in case.get("contains", []) if s not in text]
    if case.get("any") and not any(s in text for s in case["any"]):
        errors.append(f"none of {case['any']}")
    errors += [f"must not contain {s!r}" for s in case.get("not_contains", []) if s in text]
    invented = numbers(text) - facts[sid]["numbers"] - numbers(case["message"])
    if invented:
        errors.append(f"INVENTED numbers {sorted(invented)}")
    own = facts[sid]["names"]
    leaks = [n for other, f in facts.items() if other != sid for n in f["names"] - own if n.lower() in text.lower()]
    if leaks:
        errors.append(f"CROSS-SHOP leak {leaks}")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="call the real LLM from env")
    ap.add_argument("--cases", default=str(ROOT / "evals" / "cases.yaml"))
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    reg = make_registry(offline=not args.live)
    if args.live and next(iter(reg.assistants.values())).llm is None:
        print("LLM_BASE_URL / LLM_API_KEY / LLM_MODEL not set; add them to .env or the environment.")
        return 2
    facts = shop_facts(reg)
    cases = yaml.safe_load(Path(args.cases).read_text(encoding="utf-8"))["cases"]

    failed = invented = leaks = offtopic = 0
    for i, case in enumerate(cases, 1):
        reply = reg.answer(case["seller"], case["message"])
        errors = check(case, reply, facts)
        invented += any(e.startswith("INVENTED") for e in errors)
        leaks += any(e.startswith("CROSS-SHOP") for e in errors)
        offtopic += case.get("route") == ["out_of_scope"] and reply.route != "out_of_scope"
        if errors:
            failed += 1
            print(f"FAIL #{i} [{case['seller']}] {case['message']!r} -> {reply.route}\n"
                  f"     reply: {reply.text[:200]!r}\n     " + "; ".join(errors))

    passed = len(cases) - failed
    print(f"\n{'LIVE' if args.live else 'OFFLINE'}: {passed}/{len(cases)} passed ({100 * passed / len(cases):.0f}%)")
    print(f"invented numbers: {invented} | cross-shop leaks: {leaks} | off-topic answered: {offtopic}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
