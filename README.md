# Smart Business Assistant (multi-seller WhatsApp RAG)

Answers WhatsApp customer questions (English / Sinhala / Singlish) from each shop's own Excel sheet.
Facts come from the sheet; the LLM only phrases the reply. See `PROJECT_PLAN.md` and `RAG_SPEC.md`.

Pilot shops (demo data, generated): Happy Toys (`toy`), Gift Corner (`gift`), Style Point (`clothing`).

## Local setup (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python scripts\make_sample_data.py
copy .env.example .env   # then fill in the values
```

| Task | Command |
|---|---|
| Tests (offline) | `.venv\Scripts\python -m pytest -q` |
| Evals, offline fake LLM | `.venv\Scripts\python evals\run_evals.py` |
| Evals, real LLM from .env | `.venv\Scripts\python evals\run_evals.py --live` |
| Terminal chat | `.venv\Scripts\python chat.py --seller toy --debug` (add `--offline` for no API calls) |
| Test console | `.venv\Scripts\python -m streamlit run console.py` |
| API server | `.venv\Scripts\python -m uvicorn app.main:app --port 8000` |

## Files

- `sellers.yaml`: one entry per shop: `seller_id`, `name`, `phone_number_id`, `file`. A placeholder such as
  `GIFT_PNID` is replaced by the env var of the same name, so real IDs stay out of git.
- `data/` (git-ignored): shop sheets, `Inventory` (Name, Category, Size, Colour, Details, Price, Stock, Aliases)
  and `FAQ` (Question, Answer). Edits are picked up on the next message (file mtime).
- `app/`: `inventory.py` loader + cache, `retrieval.py`, `assistant.py` router/prompt/validator, `sellers.py`
  per-shop registry, `llm.py` OpenAI-compatible client, `main.py` FastAPI.

## API

- `GET /health` → `{"status": "ok", "sellers": [...]}`
- `POST /answer`, header `X-API-Key: <ANSWER_API_KEY>`, body
  `{"phone_number_id": "...", "from": "9477...", "text": "..."}` → `{"reply": "...", "route": "..."}`.
  Routes: `greeting`, `answer`, `out_of_scope`, `fallback`, `error`, `unknown_seller`.
  401 for a missing or wrong key, 413 over 2 KB, 422 for empty text; internal errors still return 200 with a
  safe reply. Phone numbers are masked in logs (last 3 digits only).

## Hosting (Docker)

The image runs `uvicorn` on `$PORT` (default 8000). Required env: `ANSWER_API_KEY`, `LLM_BASE_URL`,
`LLM_API_KEY`, `LLM_MODEL`, `META_PHONE_NUMBER_ID` (toy shop), `GIFT_PNID`, `CLOTHING_PNID`. Without the LLM vars the bot still
answers, using sheet-built replies only.

Shop sheets: for a demo host set `SAMPLE_DATA_ON_START=1` and the app writes the demo sheets into `DATA_DIR`
(`/app/data`) if they are missing. For real sellers, keep it `0` (the default, so a missing sheet is never
replaced by demo products), mount a persistent disk at `/app/data` and upload their sheets there. Real inventory never goes into git.

Google Sheets: set `TOY_SHEET` to the sheet's link, shared as "Anyone with the link: Viewer" (anyone holding the link
can read it). It needs the same `Inventory` and `FAQ` tabs; edits show up within about a minute.

Any Docker host works (Render, Railway, Fly.io, a small VPS). On Render: New → Web Service → connect the GitHub
repo → runtime Docker → add the env vars above → health check path `/health`. Free instances that sleep when
idle can take long enough to wake that Make's HTTP call times out; use an always-on instance for real customers.

## Make.com scenario

1. **WhatsApp Business Cloud → Watch Events** on the seller's number.
2. **Filter**: the event is an incoming text message (text body exists) and, during the pilot, the sender is
   one of the allowed test numbers (one OR group per number).
3. **HTTP → Make a request**: `POST https://<your-host>/answer`, header `X-API-Key` = your `ANSWER_API_KEY`,
   body type JSON:
   `{"phone_number_id": <metadata phone number ID>, "from": <message from>, "text": <message text body>}`,
   parse response = yes.
4. **WhatsApp Business Cloud → Send a Message** to `from`, text = `reply` from the HTTP response.

One scenario per seller number, or one scenario for all; `phone_number_id` picks the shop.

## n8n workflow (runs free on this PC)

n8n 2.x, its own Node 24 and all its data live in `D:\n8n`. Workflow: `n8n/whatsapp-bot.json` (contains no keys).

1. Start the bot (see above). `.env` needs `ANSWER_API_KEY`, and `LLM_*` or `NVIDIA_*` (base URL, API key, model).
2. Start n8n: `powershell -ExecutionPolicy Bypass -File n8n\start-n8n.ps1`, then open http://localhost:5678.
3. Credentials → *Bot API key* (Header Auth): name `X-API-Key`, value = your `ANSWER_API_KEY`.
4. The *Settings* node holds the bot URL and `allowedNumbers` (comma-separated pilot numbers; empty = everyone).

To try it in the editor, click *Execute workflow* (from *Run sample*) and open the *Reply* node.

*Test message* (`POST /webhook/whatsapp-test`, same `X-API-Key` header, body = a Meta webhook payload) runs the whole
flow and returns the reply without sending anything. Real messages enter through a second workflow, `n8n/whatsapp-live-link.json`
(WhatsApp Trigger → this workflow). Add credentials to its trigger and to *Send WhatsApp reply*, enable both nodes, and
publish both workflows. Never click *Execute* in the live link: a failed test run deletes the webhook at Meta and the
shop goes silent; unpublish and publish it again to restore the link. `N8N_PUBLIC_URL` in `.env` is the public address
and `n8n\start-tunnel.ps1` opens it with ngrok (only Meta's webhook path is reachable from outside).
To move to n8n Cloud, import both JSON files,
re-enter the credentials and point `botUrl` at the hosted bot (the cloud cannot reach this PC's `127.0.0.1`).

## Voice, orders and payment

- A voice note is transcribed (ElevenLabs), answered as usual, and replied to with text plus a voice note.
- "order <item>" starts an order: quantity, address, YES. Orders are kept in `data/orders.json`.
- Payment uses the PayHere **sandbox**; open the `localhost:8000/pay/...` link on this PC. PayHere reports back through
  `n8n/payhere-notify.json`.
- `OWNER_WHATSAPP_NUMBER` gets a text and voice note for new and paid orders. It must have messaged the shop number in
  the last 24 hours.
