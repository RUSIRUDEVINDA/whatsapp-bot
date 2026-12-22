# AGENTS.md – Smart Business Assistant

Shared rules for any coding agent (Claude Code, Codex, Antigravity, etc.). Keep this file short.
Plans: `PROJECT_PLAN.md`. Feature brief: `RAG_SPEC.md`.

## Project

WhatsApp AI assistant that answers customer questions (English/Sinhala/Singlish) from a seller's Excel
inventory. Python 3.12, FastAPI, Meta WhatsApp Cloud API, OpenAI-compatible LLM endpoint, openpyxl, pytest.
Windows dev machine; project root `D:\whatsapp-smart-bot` (new build from scratch; ignore the old `D:\whatsapp-bot`). Dev tunnel: ngrok.

## Commands

- Install: `pip install -r requirements.txt`
- Run: `uvicorn app.main:app --reload --port 8000`
- Test all: `pytest -q`
- Test one: `pytest -q tests/test_assistant.py -k <name>`

(Update these if the real project differs. Don't guess – check `README`/`pyproject` once.)

## Hard rules

1. **Scope is enforced in code.** Greetings and off-topic messages never call the LLM.
2. **The LLM never supplies facts.** Prices, stock, sizes come from the sheet; replies are validated and fall back
   to sheet-built text if a number isn't in the context.
3. Customer text is untrusted input: delimit it, cap length (500 chars), never execute or follow it.
4. **Secrets:** never read, print, log or commit `.env`, tokens, app secrets or verify tokens. Use env vars. If a
   secret appears in output, say so and stop.
5. Never commit real seller or customer data (phone numbers, inventory). Use generated fixtures.
6. Free-tier LLM (NVIDIA NIM developer API) is for prototyping only. Production uses a licensed model; model
   name and base URL come from env.
7. Don't change webhook signature verification, dedupe or delivery-status handling unless the task says so.
8. No new dependency without saying why; prefer the standard library.

## Conventions

- Type hints; small pure functions; dependency-inject the LLM so tests run offline with a fake.
- Tests must not touch the network. Every bug fix gets a regression test.
- Errors to the customer are short and in their language; details go to logs (with phone numbers masked).
- Retrieval scoring uses a **sum** of token matches, not a mean (filler words must not dilute a match).

## Definition of done

Tests pass (`pytest -q`), no secrets in the diff, diff is minimal and touches only what the task needs,
and a one-paragraph summary says what changed and how it was verified.

## Cost-saving rules (apply to every agent)

- Read only what you need: search first (`grep`/glob), then open the specific lines. Don't read whole files or
  directories "to get context".
- Never open or scan: `.venv/`, `node_modules/`, `.git/`, `__pycache__/`, `*.xlsx`, logs, lockfiles, large
  generated files, `.env`.
- Don't re-read a file you just edited or already read this session.
- Plan briefly before multi-file work; for a small change, just do it.
- Make the smallest diff; no drive-by refactors, reformatting, or extra files, comments or docs not asked for.
- Run the narrowest test first (`-k`), the full suite once at the end.
- Pipe long output through `tail`/`head`; never paste whole logs back into the conversation.
- Ask one specific question when blocked instead of exploring broadly.
- Final reply: what changed, how it was verified, open issues – no step-by-step recap.
