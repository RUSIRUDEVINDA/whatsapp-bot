"""Terminal chat with one shop: python chat.py --seller toy [--offline] [--debug]"""
from __future__ import annotations

import argparse
import sys

from app.debug import estimate_tokens, make_registry, prompt_for


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seller", default="toy", help="seller_id from sellers.yaml (toy, gift, clothing)")
    ap.add_argument("--offline", action="store_true", help="use the built-in offline fake instead of the real LLM")
    ap.add_argument("--debug", action="store_true", help="print route, LLM context and token estimate")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # Sinhala and emoji on Windows consoles
    sys.stdin.reconfigure(encoding="utf-8")
    reg = make_registry(args.offline)
    if args.seller not in reg.sellers:
        raise SystemExit(f"unknown seller {args.seller!r}; choose from {', '.join(reg.sellers)}")
    print(f"Chatting with {reg.sellers[args.seller].name}. Empty line or Ctrl+C to quit.")
    while True:
        try:
            msg = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not msg:
            break
        reply = reg.answer(args.seller, msg)
        print(f"bot> {reply.text}\n     [route: {reply.route}]")
        if args.debug and reply.context:
            system, user = prompt_for(reg, args.seller, msg, reply)
            print(f"--- LLM context (~{estimate_tokens(system, user)} tokens) ---\n{user}\n---")


if __name__ == "__main__":
    main()
