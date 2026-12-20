"""
Universal Zero-Dependency LLM Client for Weimar Research Hub
Supports free cloud APIs and unlimited local models without external SDKs:
- Groq API (free tier, no credit card, fast LPU inference)
- Google Gemini API (free tier, no credit card, auto model discovery)
- OpenRouter API (free model routing via openrouter/free)
- Ollama (100% local, unlimited requests/day, no API key)
- OpenAI API (optional)

Configuration priority:
1. Runtime / UI config saved in local gitignored `.llm_config.json`
2. Environment variables / local `.env` file
3. Auto-detection across configured keys and running local Ollama instance
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
CONFIG_FILE = BASE_DIR / ".llm_config.json"

HTTP_USER_AGENT = "WeimarResearchHub/3.1 (Academic Research Prototype)"

DEFAULT_MODELS = {
    "groq": [
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    ],
    "gemini": [
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-2.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
    ],
    "openrouter": [
        "openrouter/free",
        "meta-llama/llama-3.3-70b-instruct:free",
        "google/gemma-3-27b-it:free",
    ],
    "openai": [
        "gpt-4o-mini",
        "gpt-4.1-mini",
    ],
}

PROVIDER_LABELS = {
    "groq": "Groq",
    "gemini": "Google Gemini",
    "openrouter": "OpenRouter",
    "ollama": "Ollama (Local)",
    "openai": "OpenAI",
}


def _load_dotenv():
    """Minimal .env parser (no python-dotenv required)."""
    if not ENV_FILE.exists():
        return
    try:
        for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and val and key not in os.environ:
                os.environ[key] = val
    except Exception:
        pass


def _strip_reasoning_tags(text):
    """Removes <think>...</think> reasoning traces emitted by some open models."""
    if not text:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    return cleaned.strip()


def extract_json_object(text):
    """Safely extracts a JSON object from an LLM response (handles fences, comments, and prose)."""
    if not text:
        return None
    cleaned = _strip_reasoning_tags(text)
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1)
    try:
        return json.loads(cleaned)
    except Exception:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            candidate = cleaned[start:end + 1]
            try:
                return json.loads(candidate)
            except Exception:
                no_comments = re.sub(r"^\s*//.*$", "", candidate, flags=re.MULTILINE)
                try:
                    return json.loads(no_comments)
                except Exception:
                    return None
    return None


def _http_json(url, payload=None, headers=None, timeout=25, method=None):
    """Performs an HTTP GET/POST JSON request using urllib with friendly error reporting."""
    req_headers = {"User-Agent": HTTP_USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    http_method = method or ("POST" if data is not None else "GET")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=http_method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(body)
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        return e.code, {"_http_error": True, "status": e.code, "body": err_body[:400]}
    except Exception as e:
        return 0, {"_http_error": True, "status": 0, "body": str(e)}


class UniversalLLMClient:
    """Multi-provider LLM router with automatic fallback and UI-editable config."""

    def __init__(self):
        _load_dotenv()
        self._runtime = self._load_saved_config()
        self._discovered_gemini_models = None

    def _load_saved_config(self):
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {}

    def _save_config_file(self):
        try:
            CONFIG_FILE.write_text(
                json.dumps(self._runtime, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    def update_config(self, provider="auto", api_key=None, model="", ollama_url="http://localhost:11434"):
        """Saves LLM settings locally to .llm_config.json (gitignored)."""
        provider = (provider or "auto").strip().lower()
        self._runtime["provider"] = provider
        self._runtime["model"] = (model or "").strip()
        if ollama_url:
            self._runtime["ollama_url"] = ollama_url.strip().rstrip("/")

        keys = dict(self._runtime.get("api_keys") or {})
        if api_key is not None and provider in ("groq", "gemini", "openrouter", "openai"):
            cleaned_key = api_key.strip()
            if cleaned_key:
                keys[provider] = cleaned_key
            elif api_key == "":
                keys.pop(provider, None)
        self._runtime["api_keys"] = keys
        self._discovered_gemini_models = None
        self._save_config_file()
        return self.get_status()

    def clear_provider_key(self, provider):
        keys = dict(self._runtime.get("api_keys") or {})
        keys.pop(provider, None)
        self._runtime["api_keys"] = keys
        if self._runtime.get("provider") == provider:
            self._runtime["provider"] = "auto"
        self._save_config_file()
        return self.get_status()

    def _get_key(self, provider, override_key=None):
        if override_key:
            return override_key.strip()
        saved_keys = self._runtime.get("api_keys") or {}
        if saved_keys.get(provider):
            return saved_keys[provider].strip()
        env_map = {
            "groq": "GROQ_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "openrouter": "OPENROUTER_API_KEY",
            "openai": "OPENAI_API_KEY",
        }
        return (os.environ.get(env_map.get(provider, ""), "") or "").strip()

    def _get_ollama_url(self, override_url=None):
        if override_url:
            return override_url.strip().rstrip("/")
        return (
            self._runtime.get("ollama_url")
            or os.environ.get("OLLAMA_URL")
            or "http://localhost:11434"
        ).strip().rstrip("/")

    def detect_ollama_models(self, ollama_url=None):
        """Checks if a local Ollama server is running and lists installed models."""
        base = self._get_ollama_url(ollama_url)
        status, data = _http_json(f"{base}/api/tags", timeout=1.5, method="GET")
        if status == 200 and isinstance(data, dict):
            models = [m.get("name") for m in data.get("models", []) if m.get("name")]
            return models
        return []

    def _discover_gemini_models(self, api_key):
        """Queries Google AI Studio for active free Flash models on this key."""
        if self._discovered_gemini_models is not None:
            return self._discovered_gemini_models
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
        status, data = _http_json(url, timeout=8, method="GET")
        discovered = []
        if status == 200 and isinstance(data, dict):
            for m in data.get("models", []):
                methods = m.get("supportedGenerationMethods") or []
                name = (m.get("name") or "").replace("models/", "")
                if "generateContent" in methods and ("flash" in name.lower() or "gemma" in name.lower()):
                    if "tts" not in name.lower() and "image" not in name.lower() and "live" not in name.lower():
                        discovered.append(name)
        # Prefer stable flash models first
        discovered.sort(key=lambda x: (
            0 if "flash" in x and "lite" not in x else (1 if "flash-lite" in x else 2),
            x
        ))
        self._discovered_gemini_models = discovered
        return discovered

    def resolve_active_provider(self, check_ollama=True):
        """Returns (provider_id, model_hint) or (None, None) if nothing configured."""
        preferred = (
            self._runtime.get("provider")
            or os.environ.get("LLM_PROVIDER")
            or "auto"
        ).strip().lower()
        custom_model = (self._runtime.get("model") or os.environ.get("LLM_MODEL") or "").strip()

        if preferred != "auto":
            if preferred == "ollama":
                models = self.detect_ollama_models() if check_ollama else []
                chosen = custom_model or os.environ.get("OLLAMA_MODEL") or (models[0] if models else "")
                if chosen:
                    return "ollama", chosen
                return None, None
            if self._get_key(preferred):
                return preferred, custom_model or DEFAULT_MODELS.get(preferred, [""])[0]
            return None, None

        # Auto priority: Groq -> Gemini -> OpenRouter -> OpenAI -> Local Ollama
        for prov in ("groq", "gemini", "openrouter", "openai"):
            if self._get_key(prov):
                return prov, custom_model or DEFAULT_MODELS[prov][0]

        if check_ollama:
            ollama_models = self.detect_ollama_models()
            if ollama_models:
                chosen = custom_model or os.environ.get("OLLAMA_MODEL") or ollama_models[0]
                return "ollama", chosen

        return None, None

    def get_status(self):
        """Returns safe, browser-ready LLM status (never exposes raw API keys)."""
        ollama_models = self.detect_ollama_models()
        active_provider, active_model = self.resolve_active_provider(check_ollama=True)

        saved_keys = self._runtime.get("api_keys") or {}
        configured = {}
        for prov in ("groq", "gemini", "openrouter", "openai"):
            k = self._get_key(prov)
            source_label = "Saved locally" if saved_keys.get(prov) else ("Configured via env" if k else "")
            configured[prov] = {
                "configured": bool(k),
                "masked_key": source_label,
                "default_model": DEFAULT_MODELS[prov][0],
            }

        configured["ollama"] = {
            "configured": len(ollama_models) > 0,
            "url": self._get_ollama_url(),
            "models": ollama_models,
            "default_model": ollama_models[0] if ollama_models else "llama3.2",
        }

        return {
            "enabled": active_provider is not None,
            "active_provider": active_provider,
            "active_provider_label": PROVIDER_LABELS.get(active_provider, "Deterministic Fallback"),
            "active_model": active_model,
            "selected_mode": self._runtime.get("provider", "auto"),
            "custom_model": self._runtime.get("model", ""),
            "ollama_url": self._get_ollama_url(),
            "providers": configured,
        }

    def _discover_groq_models(self, api_key):
        """Queries Groq /models endpoint for currently accessible chat models."""
        cache = getattr(self, "_discovered_groq_models", None)
        if cache is not None:
            return cache
        status, data = _http_json(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=8,
            method="GET",
        )
        discovered = []
        skip_tokens = ("whisper", "guard", "tts", "orpheus", "playai", "embed", "safeguard", "compound", "prompt-guard")
        if status == 200 and isinstance(data, dict):
            for m in data.get("data", []):
                mid = (m.get("id") or "").strip()
                if not mid:
                    continue
                low = mid.lower()
                if any(tok in low for tok in skip_tokens):
                    continue
                discovered.append(mid)
        # Prefer versatile / standard instruct models ahead of reasoning/preview models
        discovered.sort(key=lambda x: (
            0 if "llama-3.3-70b" in x else (1 if "llama-3.1-8b" in x else (2 if "gpt-oss" in x else 3)),
            x
        ))
        self._discovered_groq_models = discovered
        return discovered

    def _call_openai_compatible(self, endpoint, api_key, models, system_prompt, user_prompt,
                                temperature=0.35, max_tokens=550, expect_json=False, extra_headers=None,
                                discover_fn=None):
        headers = {"Authorization": f"Bearer {api_key}"}
        if extra_headers:
            headers.update(extra_headers)

        candidate_models = list(dict.fromkeys(models))
        errors = []
        tried_discovery = False
        idx = 0

        while idx < len(candidate_models):
            model = candidate_models[idx]
            idx += 1
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if expect_json:
                payload["response_format"] = {"type": "json_object"}

            t0 = time.perf_counter()
            status, body = _http_json(endpoint, payload=payload, headers=headers, timeout=28)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)

            # Retry once without response_format if a specific open model rejects JSON mode
            if status == 400 and expect_json:
                payload.pop("response_format", None)
                t0 = time.perf_counter()
                status, body = _http_json(endpoint, payload=payload, headers=headers, timeout=28)
                elapsed_ms = int((time.perf_counter() - t0) * 1000)

            if status == 200 and isinstance(body, dict):
                choices = body.get("choices") or []
                if choices:
                    msg = choices[0].get("message") or {}
                    content = msg.get("content") or ""
                    cleaned = _strip_reasoning_tags(content)
                    if cleaned:
                        return {
                            "ok": True,
                            "text": cleaned,
                            "model": body.get("model") or model,
                            "latency_ms": elapsed_ms,
                        }
                    finish = choices[0].get("finish_reason") or "unknown"
                    errors.append(f"{model}: empty content (finish={finish})")
                else:
                    errors.append(f"{model}: empty choices")
            else:
                msg_detail = str(body.get("body", body))[:120].replace("\n", " ")
                errors.append(f"{model}: HTTP {status} ({msg_detail})")
                if status in (401, 403):
                    break
                if status == 404 and discover_fn and not tried_discovery:
                    tried_discovery = True
                    for discovered in discover_fn(api_key):
                        if discovered not in candidate_models:
                            candidate_models.append(discovered)

        return {"ok": False, "error": " | ".join(errors[-3:]) if errors else "Unknown API error"}

    def _call_gemini(self, api_key, models, system_prompt, user_prompt,
                     temperature=0.35, max_tokens=650, expect_json=False):
        candidate_models = list(dict.fromkeys(models))
        last_err = None
        tried_discovery = False

        idx = 0
        while idx < len(candidate_models):
            model = candidate_models[idx]
            idx += 1
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            gen_cfg = {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            }
            if expect_json:
                gen_cfg["responseMimeType"] = "application/json"

            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": gen_cfg,
            }
            t0 = time.perf_counter()
            status, body = _http_json(url, payload=payload, timeout=28)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)

            if status == 200 and isinstance(body, dict):
                candidates = body.get("candidates") or []
                if candidates:
                    parts = ((candidates[0].get("content") or {}).get("parts")) or []
                    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                    cleaned = _strip_reasoning_tags(text)
                    if cleaned:
                        return {
                            "ok": True,
                            "text": cleaned,
                            "model": model,
                            "latency_ms": elapsed_ms,
                        }

            last_err = f"HTTP {status}: {str(body.get('body', body))[:200]}"
            if status in (400, 401, 403) and "API_KEY" in last_err.upper():
                break
            if status == 404 and not tried_discovery:
                tried_discovery = True
                for discovered in self._discover_gemini_models(api_key):
                    if discovered not in candidate_models:
                        candidate_models.append(discovered)

        return {"ok": False, "error": last_err or "Gemini request failed"}

    def _call_ollama(self, ollama_url, model, system_prompt, user_prompt,
                     temperature=0.35, expect_json=False):
        url = f"{ollama_url}/api/chat"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {"temperature": temperature},
        }
        if expect_json:
            payload["format"] = "json"

        t0 = time.perf_counter()
        status, body = _http_json(url, payload=payload, timeout=60)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        if status == 200 and isinstance(body, dict):
            text = _strip_reasoning_tags((body.get("message") or {}).get("content") or "")
            if text:
                return {
                    "ok": True,
                    "text": text,
                    "model": model,
                    "latency_ms": elapsed_ms,
                }
        return {"ok": False, "error": f"Ollama HTTP {status}: {str(body.get('body', body))[:200]}"}

    def generate(self, system_prompt, user_prompt, temperature=0.35, max_tokens=600,
                 expect_json=False, override_provider=None, override_key=None,
                 override_model=None, override_ollama_url=None):
        """
        Executes a live LLM completion using the configured provider.
        Returns dict: {ok, text, json, provider, provider_label, model, latency_ms, error}
        """
        if override_provider and override_provider != "auto":
            provider = override_provider.strip().lower()
            model_hint = (override_model or "").strip()
        else:
            provider, model_hint = self.resolve_active_provider(check_ollama=True)
            if override_model:
                model_hint = override_model.strip()

        if not provider:
            return {"ok": False, "error": "No LLM provider configured."}

        if provider == "ollama":
            url = self._get_ollama_url(override_ollama_url)
            if not model_hint:
                installed = self.detect_ollama_models(url)
                model_hint = installed[0] if installed else "llama3.2"
            res = self._call_ollama(url, model_hint, system_prompt, user_prompt, temperature, expect_json)
        else:
            api_key = self._get_key(provider, override_key=override_key)
            if not api_key:
                return {"ok": False, "error": f"Missing API key for {PROVIDER_LABELS.get(provider, provider)}."}

            model_chain = []
            if model_hint:
                model_chain.append(model_hint)
            for m in DEFAULT_MODELS.get(provider, []):
                if m not in model_chain:
                    model_chain.append(m)

            if provider == "groq":
                res = self._call_openai_compatible(
                    "https://api.groq.com/openai/v1/chat/completions",
                    api_key, model_chain, system_prompt, user_prompt,
                    temperature=temperature, max_tokens=max_tokens, expect_json=expect_json,
                    discover_fn=self._discover_groq_models,
                )
            elif provider == "openrouter":
                res = self._call_openai_compatible(
                    "https://openrouter.ai/api/v1/chat/completions",
                    api_key, model_chain, system_prompt, user_prompt,
                    temperature=temperature, max_tokens=max_tokens, expect_json=expect_json,
                    extra_headers={"HTTP-Referer": "http://localhost:5000", "X-Title": "Weimar Research Hub"},
                )
            elif provider == "openai":
                res = self._call_openai_compatible(
                    "https://api.openai.com/v1/chat/completions",
                    api_key, model_chain, system_prompt, user_prompt,
                    temperature=temperature, max_tokens=max_tokens, expect_json=expect_json,
                )
            elif provider == "gemini":
                res = self._call_gemini(
                    api_key, model_chain, system_prompt, user_prompt,
                    temperature=temperature, max_tokens=max_tokens, expect_json=expect_json,
                )
            else:
                return {"ok": False, "error": f"Unsupported provider: {provider}"}

        if not res.get("ok"):
            return {
                "ok": False,
                "provider": provider,
                "provider_label": PROVIDER_LABELS.get(provider, provider),
                "error": res.get("error", "LLM call failed"),
            }

        parsed_json = extract_json_object(res["text"]) if expect_json else None
        return {
            "ok": True,
            "text": res["text"],
            "json": parsed_json,
            "provider": provider,
            "provider_label": PROVIDER_LABELS.get(provider, provider),
            "model": res["model"],
            "latency_ms": res["latency_ms"],
        }

    def test_connection(self, provider=None, api_key=None, model=None, ollama_url=None):
        """Sends a minimal 10-token test ping to verify live LLM connectivity."""
        res = self.generate(
            system_prompt="You are a concise health-check assistant.",
            user_prompt="Reply with exactly two words: LLM READY",
            temperature=0.0,
            max_tokens=20,
            expect_json=False,
            override_provider=provider,
            override_key=api_key,
            override_model=model,
            override_ollama_url=ollama_url,
        )
        return res


# Singleton shared across all project modules
llm_client = UniversalLLMClient()
