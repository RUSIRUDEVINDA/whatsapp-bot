"""Minimal OpenAI-compatible chat client (stdlib only). Model, base URL and key come from env."""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Callable

# An LLM is any callable (system_prompt, user_prompt) -> reply text. Tests inject a fake.
LLM = Callable[[str, str], str]


class OpenAICompatLLM:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 20.0) -> None:
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> "OpenAICompatLLM":
        try:
            return cls(os.environ["LLM_BASE_URL"], os.environ["LLM_API_KEY"], os.environ["LLM_MODEL"])
        except KeyError as e:
            raise RuntimeError(f"Missing env var {e.args[0]}") from None

    def __call__(self, system: str, user: str) -> str:
        body = json.dumps({
            "model": self.model,
            "temperature": 0.2,
            "max_tokens": 300,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }).encode()
        req = urllib.request.Request(
            self.url, data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.load(resp)
        return (data["choices"][0]["message"]["content"] or "").strip()
