"""Small wrapper around the LLM so the rest of the code doesn't care which provider is used.

- provider "gemini": Google Gemini API (free key from https://aistudio.google.com/apikey, env var GEMINI_API_KEY)
- provider "mock": no API calls, used by the tests and for a dry run of the pipeline
Every response is cached on disk (keyed by prompt + settings) so re-running an experiment costs nothing.
"""
import hashlib
import json
import os
import time
from pathlib import Path

CACHE_DIR = Path(os.environ.get("LLM_CACHE_DIR", ".llm_cache"))
DEFAULT_MODEL = os.environ.get("LLM_MODEL", "gemini-2.5-flash")


class LLM:
    def __init__(self, provider="gemini", model=DEFAULT_MODEL, mock_fn=None, min_interval=4.0):
        self.provider, self.model, self.mock_fn = provider, model, mock_fn
        self.min_interval = min_interval   # free tier allows ~15 requests/min
        self._last = 0.0
        self.calls = 0
        if provider == "gemini":
            from google import genai
            key = os.environ.get("GEMINI_API_KEY")
            if not key:
                raise RuntimeError("Set GEMINI_API_KEY (or use --provider mock)")
            self.client = genai.Client(api_key=key)

    def _cache_path(self, prompt, temperature, json_mode, seed):
        h = hashlib.sha256(json.dumps([self.provider, self.model, prompt, temperature, json_mode, seed]).encode()).hexdigest()[:24]
        return CACHE_DIR / f"{h}.json"

    def generate(self, prompt, temperature=0.0, json_mode=False, seed=0):
        """Returns dict(text, latency_s, cached)."""
        path = self._cache_path(prompt, temperature, json_mode, seed)
        if path.exists():
            return {**json.loads(path.read_text()), "cached": True}

        start = time.time()
        if self.provider == "mock":
            text = self.mock_fn(prompt, json_mode=json_mode, temperature=temperature, seed=seed)
        else:
            text = self._gemini(prompt, temperature, json_mode)
        out = {"text": text, "latency_s": round(time.time() - start, 3)}
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out))
        self.calls += 1
        return {**out, "cached": False}

    def _gemini(self, prompt, temperature, json_mode):
        from google.genai import types
        wait = self.min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        cfg = types.GenerateContentConfig(temperature=temperature,
                                          response_mime_type="application/json" if json_mode else "text/plain")
        for attempt in range(4):
            try:
                self._last = time.time()
                return self.client.models.generate_content(model=self.model, contents=prompt, config=cfg).text or ""
            except Exception as e:  # rate limit / temporary errors
                print(f"  gemini error: {str(e)[:100]} - retry {attempt + 1}")
                time.sleep(15 * (attempt + 1))
        return ""


def parse_json(text):
    """Pull the first JSON object out of a model answer (handles ```json fences and extra text)."""
    if not text:
        return None
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("\n") + 1:] if "\n" in text else text
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
