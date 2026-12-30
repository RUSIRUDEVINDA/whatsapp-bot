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
        self.extra: dict = {"temperature": 0.2, "max_tokens": 300}
        if ".nvidia.com" in base_url:  # reasoning models otherwise spend all of max_tokens thinking: empty reply
            self.extra["chat_template_kwargs"] = {"enable_thinking": False}
        elif "api.openai.com" in base_url:  # GPT-5+ rejects max_tokens/temperature; the limit includes thinking
            self.extra = {"max_completion_tokens": 2000}

    @classmethod
    def from_env(cls) -> "OpenAICompatLLM":
        """LLM_BASE_URL/LLM_API_KEY/LLM_MODEL; an unset one falls back to its NVIDIA_* counterpart."""
        def get(name: str) -> str:
            value = os.environ.get(f"LLM_{name}") or os.environ.get(f"NVIDIA_{name}")
            if not value:
                raise RuntimeError(f"Missing env var LLM_{name} (or NVIDIA_{name})")
            return value
        return cls(get("BASE_URL"), get("API_KEY"), get("MODEL"))

    def __call__(self, system: str, user: str) -> str:
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            **self.extra,
        }).encode()
        req = urllib.request.Request(
            self.url, data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.load(resp)
        return (data["choices"][0]["message"]["content"] or "").strip()
