"""Pluggable LLM client.

By default this is a deterministic local stub. It does NOT call a
real LLM. It returns a short reply that echoes the first words of
the prompt, so routing, caching, fallback and cost tracking can be
tested without an API key or network access.

To use a real OpenAI-compatible endpoint, set these env vars:

  LLM_BASE_URL  e.g. https://api.openai.com/v1
  LLM_API_KEY   your key (never commit it, never put it in config)
  LLM_MODEL     optional model name to send to that endpoint

When LLM_BASE_URL is set, the client posts to
{LLM_BASE_URL}/chat/completions with the model id from the gateway
config, unless LLM_MODEL overrides it. If that call fails, the
caller treats it as a model failure and falls back to the next
model, the same as a stub failure.
"""

import os

import httpx


class ModelUnavailableError(Exception):
    """The chosen model cannot answer right now."""


def _stub_reply(prompt, model):
    """Deterministic stub reply that echoes the prompt topic."""
    topic = " ".join(prompt.split()[:8]).strip()
    if not topic:
        topic = "your prompt"
    return (
        f"[{model['id']}] Short stub reply about '{topic}'. "
        f"This is a local demo reply, not a real model answer."
    )


class LLMClient:
    """Call the stub, or a real OpenAI-compatible endpoint if configured."""

    def __init__(self, base_url=None, api_key=None, remote_model=None):
        self.base_url = base_url or os.environ.get("LLM_BASE_URL", "")
        self.api_key = api_key or os.environ.get("LLM_API_KEY", "")
        self.remote_model = remote_model or os.environ.get("LLM_MODEL", "")
        self.use_remote = bool(self.base_url)

    def generate(self, prompt, model):
        """Generate a reply from one model. Raises ModelUnavailableError."""
        if not model.get("available", True):
            raise ModelUnavailableError(f"Model {model['id']} is marked unavailable in config")
        if self.use_remote:
            return self._generate_remote(prompt, model)
        return _stub_reply(prompt, model)

    def _generate_remote(self, prompt, model):
        """Call an OpenAI-compatible chat completions endpoint."""
        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.remote_model or model["id"],
            "messages": [{"role": "user", "content": prompt}],
        }
        try:
            response = httpx.post(url, json=payload, headers=headers, timeout=30.0)
            response.raise_for_status()
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            raise ModelUnavailableError(f"Remote endpoint failed: {exc}")
        data = response.json()
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ModelUnavailableError("Remote endpoint returned an unexpected shape")
