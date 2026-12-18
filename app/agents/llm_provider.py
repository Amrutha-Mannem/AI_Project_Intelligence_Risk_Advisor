import os
import json
import re
import time
from pathlib import Path
from typing import Dict, Any, Optional, List
from app.config import settings, BASE_DIR


TRANSIENT_GEMINI_MARKERS = (
    "503",
    "429",
    "404",
    "UNAVAILABLE",
    "RESOURCE_EXHAUSTED",
    "NOT_FOUND",
    "HIGH DEMAND",
    "OVERLOADED",
    "TIMEOUT",
    "TIMED OUT",
)
FALLBACK_GEMINI_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")


class LLMProvider:
    """
    Unified LLM Provider — Gemini (primary with model fallback) -> OpenAI -> Local heuristic fallback.
    """

    def __init__(self):
        self.gemini_key = settings.gemini_api_key or os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
        self.openai_key = settings.openai_api_key or os.getenv("OPENAI_API_KEY", "")
        self.gemini_model = settings.gemini_model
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
                print(f"[LLMProvider] Gemini client ready ({self.gemini_model}).")
            except Exception as e:
                self.init_error = str(e)
                self.last_error = f"Gemini ({self.gemini_model}) init error: {e}"
                print(f"[LLMProvider] Gemini init error: {e}")
                self.gemini_client = None
        self.last_engine = self.get_active_provider_name()

    def update_keys(
        self,
        gemini_key: Optional[str] = None,
        openai_key: Optional[str] = None,
        gemini_model: Optional[str] = None,
        clear_gemini: bool = False,
        clear_openai: bool = False,
        persist_env: bool = False,
    ):
        if clear_gemini:
            self.gemini_key = ""
        elif gemini_key is not None and gemini_key.strip():
            self.gemini_key = gemini_key.strip()

        if clear_openai:
            self.openai_key = ""
        elif openai_key is not None and openai_key.strip():
            self.openai_key = openai_key.strip()

        if gemini_model and gemini_model.strip():
            self.gemini_model = gemini_model.strip()

        self.last_error = None
        self._init_clients()
        if persist_env:
            self._persist_to_env()

    def _persist_to_env(self):
        env_path = Path(BASE_DIR) / ".env"
        lines: List[str] = []
        if env_path.exists():
            lines = env_path.read_text(encoding="utf-8").splitlines()
        updates = {
            "GEMINI_API_KEY": self.gemini_key,
            "OPENAI_API_KEY": self.openai_key,
            "GEMINI_MODEL": self.gemini_model,
        }
        seen = set()
        new_lines: List[str] = []
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                new_lines.append(line)
                continue
            key_name = stripped.split("=", 1)[0].strip()
            if key_name in updates:
                new_lines.append(f"{key_name}={updates[key_name]}")
                seen.add(key_name)
            else:
                new_lines.append(line)
        for k, v in updates.items():
            if k not in seen and v:
                new_lines.append(f"{k}={v}")
        env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    def get_active_provider_name(self) -> str:
        if self.gemini_client:
            return f"Gemini ({self.gemini_model})"
        if self.openai_key:
            return f"OpenAI ({settings.openai_model})"
        return "Local Heuristic Engine"

    def is_llm_available(self) -> bool:
        return self.gemini_client is not None or bool(self.openai_key)

    @staticmethod
    def _is_transient_gemini_error(err_text: str) -> bool:
        upper = (err_text or "").upper()
        return any(marker in upper for marker in TRANSIENT_GEMINI_MARKERS)

    def _gemini_candidate_models(self) -> List[str]:
        candidates: List[str] = []
        for model in (self.gemini_model or settings.gemini_model, *FALLBACK_GEMINI_MODELS):
            if model and model not in candidates:
                candidates.append(model)
        return candidates

    def _call_gemini_model(self, model_name: str, prompt: str, system_instruction: str = "", timeout_ms: int = 25000) -> str:
        from google.genai import types
        config = types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        response = self.gemini_client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=config,
        )
        return (response.text or "").strip()

    @staticmethod
    def _openai_format_hint(key: str) -> Optional[str]:
        k = (key or "").strip()
        if not k:
            return "No OpenAI API key configured."
        if not k.startswith("sk-"):
            prefix = k[:8] + "..." if len(k) > 8 else k
            return f"Invalid OpenAI key format ('{prefix}'): OpenAI secret keys must start with 'sk-'."
        return None

    def test_connections(self) -> Dict[str, Any]:
        """Probe configured Gemini/OpenAI providers and return structured per-provider diagnostics."""
        gemini_result: Dict[str, Any] = {"configured": bool(self.gemini_key), "ok": False, "model": self.gemini_model, "message": "Not configured"}
        openai_result: Dict[str, Any] = {"configured": bool(self.openai_key), "ok": False, "model": settings.openai_model, "message": "Not configured"}

        if self.gemini_client:
            tried_errors = []
            for idx, model_name in enumerate(self._gemini_candidate_models()):
                try:
                    text = self._call_gemini_model(model_name, "Reply with OK.", timeout_ms=15000)
                    if text:
                        fallback_note = ""
                        if idx > 0:
                            fallback_note = f" (switched from {self.gemini_model} due to temporary unavailability)"
                            self.gemini_model = model_name
                        gemini_result = {
                            "configured": True,
                            "ok": True,
                            "model": model_name,
                            "message": f"Connected via {model_name}{fallback_note}.",
                        }
                        break
                    tried_errors.append(f"{model_name}: empty response")
                except Exception as e:
                    err_str = str(e)
                    tried_errors.append(f"{model_name}: {err_str}")
                    if idx == 0 and not self._is_transient_gemini_error(err_str):
                        break
            if not gemini_result["ok"]:
                gemini_result["message"] = "; ".join(tried_errors)
        elif self.gemini_key and self.init_error:
            gemini_result["message"] = self.init_error

        if self.openai_key:
            fmt_hint = self._openai_format_hint(self.openai_key)
            if fmt_hint:
                openai_result["message"] = fmt_hint
            else:
                try:
                    import httpx
                    res = httpx.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {self.openai_key}", "Content-Type": "application/json"},
                        json={"model": settings.openai_model, "messages": [{"role": "user", "content": "OK"}], "max_tokens": 5},
                        timeout=15.0,
                    )
                    if res.status_code == 200:
                        openai_result = {
                            "configured": True,
                            "ok": True,
                            "model": settings.openai_model,
                            "message": f"Connected via {settings.openai_model}.",
                        }
                    else:
                        openai_result["message"] = f"HTTP {res.status_code}: {res.text[:220]}"
                except Exception as e:
                    openai_result["message"] = str(e)

        self.last_engine = self.get_active_provider_name()
        if gemini_result["ok"] or openai_result["ok"]:
            if not openai_result["configured"] or openai_result["ok"]:
                self.last_error = None
            elif gemini_result["ok"]:
                # Primary Gemini works; surface non-fatal OpenAI config warning clearly without failing Gemini
                self.last_error = None
        return {"gemini": gemini_result, "openai": openai_result}

    def generate_text(self, prompt: str, system_instruction: str = "") -> str:
        self.last_error = None
        errors = []

        # 1. Gemini (via google-genai SDK with automatic fallback on 503/429/404)
        if self.gemini_client:
            candidates = self._gemini_candidate_models()
            for idx, model_name in enumerate(candidates):
                try:
                    text = self._call_gemini_model(model_name, prompt, system_instruction=system_instruction)
                    if text:
                        if idx > 0:
                            self.gemini_model = model_name
                        self.last_engine = f"Gemini ({model_name})"
                        self.last_error = None
                        return text
                    errors.append(f"Gemini ({model_name}) returned an empty response.")
                except Exception as e:
                    err_str = str(e)
                    err_msg = f"Gemini ({model_name}) error: {err_str}"
                    errors.append(err_msg)
                    print(f"[LLMProvider] {err_msg}")
                    if not self._is_transient_gemini_error(err_str):
                        break
                    if idx + 1 < len(candidates):
                        time.sleep(0.35)
        elif self.gemini_key and self.init_error:
            errors.append(f"Gemini ({self.gemini_model}) init error: {self.init_error}")

        # 2. OpenAI
        if self.openai_key:
            fmt_hint = self._openai_format_hint(self.openai_key)
            if fmt_hint:
                errors.append(fmt_hint)
            else:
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
