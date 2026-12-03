import os
import json
import re
from typing import Dict, Any, Optional
from app.config import settings


class LLMProvider:
    """
    Unified LLM Provider — Gemini (primary) → OpenAI → Local heuristic fallback.
    """

    def __init__(self):
        self.gemini_key = settings.gemini_api_key or os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
        self.openai_key = settings.openai_api_key or os.getenv("OPENAI_API_KEY", "")
        self.gemini_client = None
        self.init_error: Optional[str] = None
        self.last_error: Optional[str] = None
        self.last_engine: str = "Local Heuristic Engine"
        self._init_clients()

    def _init_clients(self):
        self.gemini_client = None
        self.init_error = None
        if self.gemini_key:
            try:
                from google import genai
                self.gemini_client = genai.Client(api_key=self.gemini_key)
                print(f"[LLMProvider] Gemini client ready ({settings.gemini_model}).")
            except Exception as e:
                self.init_error = str(e)
                self.last_error = f"Gemini ({settings.gemini_model}) init error: {e}"
                print(f"[LLMProvider] Gemini init error: {e}")
                self.gemini_client = None
        self.last_engine = self.get_active_provider_name()

    def update_keys(self, gemini_key: Optional[str] = None, openai_key: Optional[str] = None):
        if gemini_key is not None and gemini_key.strip():
            self.gemini_key = gemini_key.strip()
        if openai_key is not None and openai_key.strip():
            self.openai_key = openai_key.strip()
        self.last_error = None
        self._init_clients()

    def get_active_provider_name(self) -> str:
        if self.gemini_client:
            return f"Gemini ({settings.gemini_model})"
        if self.openai_key:
            return f"OpenAI ({settings.openai_model})"
        return "Local Heuristic Engine"

    def is_llm_available(self) -> bool:
        return self.gemini_client is not None or bool(self.openai_key)

    def generate_text(self, prompt: str, system_instruction: str = "") -> str:
        self.last_error = None
        errors = []

        # 1. Gemini (via google-genai SDK)
        if self.gemini_client:
            try:
                from google.genai import types
                config = types.GenerateContentConfig(
                    system_instruction=system_instruction or None,
                    http_options=types.HttpOptions(timeout=15000),
                )
                response = self.gemini_client.models.generate_content(
                    model=settings.gemini_model,
                    contents=prompt,
                    config=config,
                )
                text = (response.text or "").strip()
                if text:
                    self.last_engine = f"Gemini ({settings.gemini_model})"
                    self.last_error = None
                    return text
                errors.append(f"Gemini ({settings.gemini_model}) returned an empty response.")
            except Exception as e:
                err_msg = f"Gemini ({settings.gemini_model}) error: {e}"
                errors.append(err_msg)
                print(f"[LLMProvider] {err_msg}")
        elif self.gemini_key and self.init_error:
            errors.append(f"Gemini ({settings.gemini_model}) init error: {self.init_error}")

        # 2. OpenAI
        if self.openai_key:
            try:
                import httpx
                headers = {
                    "Authorization": f"Bearer {self.openai_key}",
                    "Content-Type": "application/json",
                }
                messages = []
                if system_instruction:
                    messages.append({"role": "system", "content": system_instruction})
                messages.append({"role": "user", "content": prompt})
                payload = {"model": settings.openai_model, "messages": messages, "temperature": 0.3}
                res = httpx.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers=headers, json=payload, timeout=45.0,
                )
                if res.status_code == 200:
                    text = res.json()["choices"][0]["message"]["content"].strip()
                    if text:
                        self.last_engine = f"OpenAI ({settings.openai_model})"
                        self.last_error = "; ".join(errors) if errors else None
                        return text
                    errors.append(f"OpenAI ({settings.openai_model}) returned an empty response.")
                else:
                    err_msg = f"OpenAI ({settings.openai_model}) HTTP {res.status_code}: {res.text[:200]}"
                    errors.append(err_msg)
                    print(f"[LLMProvider] {err_msg}")
            except Exception as e:
                err_msg = f"OpenAI ({settings.openai_model}) error: {e}"
                errors.append(err_msg)
                print(f"[LLMProvider] {err_msg}")

        self.last_engine = "Local Heuristic Engine"
        self.last_error = "; ".join(errors) if errors else None
        return ""

    def generate_json(self, prompt: str, system_instruction: str = "") -> Optional[Dict[str, Any]]:
        raw = self.generate_text(
            prompt + "\n\nIMPORTANT: Reply ONLY with valid raw JSON. No markdown fences, no explanation.",
            system_instruction=system_instruction,
        )
        if not raw:
            return None
        # Strip ```json ... ``` fences
        cleaned = re.sub(r"^```(?:json)?", "", raw.strip(), flags=re.MULTILINE)
        cleaned = re.sub(r"```$", "", cleaned.strip(), flags=re.MULTILINE).strip()
        try:
            return json.loads(cleaned)
        except Exception as e:
            start, end = cleaned.find("{"), cleaned.rfind("}")
            if start != -1 and end != -1:
                try:
                    return json.loads(cleaned[start: end + 1])
                except Exception as inner_e:
                    e = inner_e
            parse_err = f"{self.last_engine} returned invalid JSON ({e}); fell back to Local Heuristic Engine."
            self.last_error = f"{self.last_error}; {parse_err}" if self.last_error else parse_err
            self.last_engine = "Local Heuristic Engine"
            return None
