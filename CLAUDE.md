@AGENTS.md

# Claude Code specifics

Everything in AGENTS.md applies. This file adds Claude Code–only rules, mainly to keep token spend low.

## Session hygiene (biggest cost lever)

- One task per session. Run `/clear` between unrelated tasks; a long, mixed conversation re-sends its whole
  history on every turn.
- Use `/compact` when a session gets long mid-task, with a focus hint, e.g. `/compact keep the RAG spec decisions
  and failing tests`.
- Check spend occasionally with `/cost`.
- Start each task by pointing at the spec, not the codebase: "Implement Phase 1 from RAG_SPEC.md".

## Model and effort

- Default to the cheaper, faster model for routine edits, tests and small fixes; switch up (`/model`) only for
  architecture decisions or stubborn bugs, then switch back.
- Don't use extended/high-effort thinking for mechanical changes (renames, adding a test, wiring an env var).
- Use subagents only for broad, read-heavy searches whose output you only need as a conclusion. Never spawn them
  for work that touches one or two known files.

## Tool use

- Prefer targeted search over reading: search for the symbol, then read ±30 lines around it.
- Batch independent reads/searches in one step.
- Don't re-run the full test suite after every small edit; run the single relevant test, then the suite once.
- Don't use browser or web tools unless the task needs live docs; when it does, fetch one page and extract only
  the needed facts.
- Never `cat` or print `.env`. To check a variable exists, test for its presence without showing the value.

## Working style

- For anything touching more than 3 files, write a short plan (files + steps) and wait for approval before editing.
- Keep replies terse: no restating the request, no recaps of steps, no large code blocks of unchanged code.
- Show diffs/changed functions only, not whole files.
- If a task reveals a gap in the spec, propose the smallest spec change and ask once; don't expand scope silently.

## Repo-specific reminders

- Windows paths in this project; use forward slashes in code, `pathlib` for paths.
- New project built from scratch in `D:\whatsapp-smart-bot`; do not read or change `D:\whatsapp-bot`. A webhook signature check, when added later, is security-critical.
- Sample inventory for tests is generated in a fixture; never commit a real `.xlsx`.
