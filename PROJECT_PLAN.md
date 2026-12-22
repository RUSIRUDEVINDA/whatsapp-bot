# Smart Business Assistant – Project Plan

WhatsApp AI sales/support assistant for small businesses. Customers ask (English / Sinhala / Singlish) about
products, prices, stock and shop info. Answers come ONLY from the seller's Excel inventory.

## 1. Where we are (as of 12 Dec 2026)

| Area | Status |
|---|---|
| FastAPI + ngrok + signed webhook (`D:\whatsapp-bot`) | Working on Meta **test number**, 41 tests passing |
| Real seller number via Coexistence | **Blocked** – needs Meta Tech Provider status (business verification + App Review) |
| Make.com scenario (WhatsApp Watch Events → filter → NVIDIA NIM → Send Message) | Active on seller number; filter must use **OR groups**, one per allowed test number |
| LLM | NVIDIA NIM free tier – **prototype only**, not licensed for real-customer traffic |
| Inventory / RAG | **Not integrated yet** ← this plan |

## 2. Goals and non-goals

**Goals**
- Answer product/price/stock/FAQ questions from the Excel file, in the customer's language.
- Refuse everything unrelated to the shop (no general chat, no coding help, no opinions).
- Never state a price/stock number that is not in the sheet.
- Lowest possible running cost; seller edits Excel, bot sees changes without redeploy.

**Non-goals (for now)**
- Taking payments/orders, multi-turn order flows, images/voice, multi-tenant SaaS, dashboards.

## 3. Architecture decision: no vector DB

The sheet is English, but customers write English, Sinhala and Singlish. Two modes (see `RAG_SPEC.md` §1b):
- **Small catalog (≤ ~100 rows): send the whole sheet to the LLM.** It understands Singlish and typos and answers in
  the customer's style, with no synonym lists needed.
- **Larger catalog: fuzzy keyword retrieval** (top 5 products + 2 FAQs), not embeddings.
Reasons: cheaper, deterministic, debuggable, handles Singlish typos with synonym lists, no extra service.
Revisit embeddings only if a seller exceeds ~2,000 SKUs or retrieval accuracy on the eval set stays under target.

```
Customer WhatsApp
   -> Meta Cloud API webhook (FastAPI /webhook, signature verified)
   -> router:  greeting?  ----------------------> canned reply (0 LLM calls)
               retrieve(products, FAQ) = empty? -> canned refusal (0 LLM calls)
               else -> LLM(system rules + CONTEXT + untrusted message)
   -> validator: every number in reply must exist in CONTEXT, else deterministic fallback from sheet
   -> Cloud API send message
```

Key idea: **the LLM only phrases the answer; facts come from the sheet; scope is enforced in code, not just in the prompt.**

## 4. Phases

### Phase 1 – RAG core (pure Python, no network in tests)
Modules: `inventory` (Excel loader + mtime cache), `retrieval` (fuzzy search + synonyms), `assistant`
(router, prompt, validator, fallback), `llm` (OpenAI-compatible client, injectable for tests).
Details and acceptance tests: see `RAG_SPEC.md`.
**Done when:** all acceptance tests pass offline; off-topic never reaches the LLM.

### Phase 2 – Wire into FastAPI
- Replace the current free-form LLM reply in the webhook handler with `assistant.answer()`.
- Keep existing signature check, dedupe, and status handling untouched.
- Env: `INVENTORY_PATH`, `BUSINESS_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`.
- Add authenticated `POST /answer` (RAG_SPEC §7b) so the Make.com scenario can call the Python RAG
  instead of the NVIDIA module.
**Done when:** a message to the test number gets a sheet-grounded reply end to end, and Make can call `/answer`.

### Phase 2a – Make-only pilot (can start today, no Python needed)
`Watch Events -> filter -> Google Sheets: Get Range Values -> NVIDIA -> Send a Message`.
Whole sheet goes into the prompt; customer text is delimited as untrusted; ~4 credits per message
(~250 conversations/month on the free plan). Test Singlish quality first (seed list in RAG_SPEC §6b).
Limits: scope is enforced only by the prompt, nothing validates prices, and token cost grows with the sheet.

### Phase 3 – Evaluation set
Build `evals/cases.yaml` with 60–100 real-style messages (seed list in RAG_SPEC §6b) (English, Sinhala, Singlish, typos, off-topic,
prompt-injection attempts, out-of-stock, unknown product). Script prints pass rate and the failing cases.
**Target:** ≥90% correct routing, 0 invented prices, 0 off-topic LLM calls.

### Phase 4 – Seller's real number
Pick ONE path (decision needed, see §6):
- A. Become Meta Tech Provider (business verification, App Review, Embedded Signup with Coexistence).
- B. Use an already-approved BSP/provider that offers Coexistence and its API/webhooks.
- C. Stay on Make.com for the pilot (Make calls our API or uses Sheets directly) – fine for 1–3 sellers only.

### Phase 5 – Production hardening
- Licensed LLM for real customer traffic (NVIDIA free tier does not qualify). Use a cheap paid or
  commercially-permitted model; keep model name in env so it can be swapped.
- Hosting (small VPS / container platform) replacing ngrok; HTTPS; secrets in env/secret manager.
- Rate limit per customer number; daily LLM spend cap; basic logging with PII masking.
- Human handoff: unknown/angry/"talk to seller" → notify the seller, stop auto-replying to that chat.
- Conversation memory (last 2–3 turns) so "what about in blue?" works.

### Phase 6 – Multi-seller (only after a pilot works)
Per-seller config (number, sheet path/ID, business name, FAQ), tenant isolation, per-seller usage metering.

## 5. Cost model

Per customer message the only variable cost is the LLM call (about 400–800 input tokens, ≤300 output).
Cost levers, in order of impact:
1. **Skip the LLM** for greetings, out-of-scope, and FAQ-exact matches (~30–50% of traffic).
2. Send only the top 5 products + 2 FAQs, never the whole sheet.
3. `max_tokens` ≤ 300, temperature 0.2, short system prompt.
4. Cache identical question+context answers for a few minutes.
5. Cheapest model that passes the eval set.
6. Meta conversation fees depend on category and country; **verify current Sri Lanka pricing on Meta's
   pricing page before quoting sellers** – do not rely on notes in this file.

## 6. Open decisions (owner: Dexter)

1. Phase 4 path: A (Tech Provider), B (BSP), or C (Make for pilot)?
2. Production LLM choice and monthly budget cap.
3. Excel stays the source, or move to Google Sheets (live, no file sync)?
4. Pilot seller: who, how many SKUs, which languages dominate?
5. Escalation: where do "talk to a human" requests go (seller's personal WhatsApp, email)?

## 7. Risks

| Risk | Mitigation |
|---|---|
| Meta restriction on the developer's Facebook profile / account | Keep a separate business portfolio; don't mix with personal monetised pages until verified |
| Free LLM tier used for real customers | Gate behind `ENV=prod`; production must use a licensed model |
| Hallucinated price/stock | Number validator + deterministic fallback + tests |
| Prompt injection from customer text | Delimit input, scope check in code, never put secrets in prompts |
| Seller's Excel malformed | Loader validates headers, reports clear error, keeps last good copy |
| Sinhala/Singlish retrieval misses | Synonym list + seller `aliases` column + eval set |
