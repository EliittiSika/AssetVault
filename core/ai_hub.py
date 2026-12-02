from __future__ import annotations

import json
import urllib.error
import urllib.request

from core.key_vault import KeyVaultManager
from ui.settings import AI_PROVIDER_DEFAULTS, load_settings


class AIHubError(RuntimeError):
    """AI Hubin pyyntö- tai konfiguraatiovirhe."""


class AIHubManager:
    def __init__(self, vault: KeyVaultManager | None = None) -> None:
        self.vault = vault

    def get_config(self) -> dict[str, str]:
        cfg = load_settings()
        provider = cfg.get("ai_provider", "gemini").strip().lower()
        default_model, default_url = AI_PROVIDER_DEFAULTS.get(provider, ("", ""))
        return {
            "provider": provider,
            "model": cfg.get("ai_model", "").strip() or default_model,
            "base_url": cfg.get("ai_base_url", "").strip() or default_url,
        }

    def get_api_key(self, provider: str) -> str | None:
        """Hakee vain kyseisen palveluntarjoajan ai_hub-tagitetun API-avaimen."""
        target = provider.strip().lower()
        if target == "ollama":
            return "ollama-local"
        if self.vault is None or not self.vault.is_unlocked:
            return None

        for entry in self.vault.list_entries(category="API Keys"):
            tags = {str(t).strip().lower() for t in (entry.get("tags") or [])}
            if "ai_hub" in tags and target in tags:
                secret = str(entry.get("secret", "")).strip()
                if secret:
                    return secret
        return None

    def get_status(self) -> tuple[str, str]:
        """Palauttaa (tila_teksti, väri_hex) käyttöliittymän tilamerkkiä varten."""
        cfg = self.get_config()
        provider = cfg["provider"]

        if provider == "ollama":
            return f"● Ollama Ready ({cfg['model']})", "#3FB950"
        if self.vault is None or not self.vault.exists:
            return "🔴 Key Vault Not Created", "#F85149"
        if not self.vault.is_unlocked:
            return "🔒 Unlock Key Vault", "#E0A800"
        if not self.get_api_key(provider):
            return f"🟡 Missing API Key ({provider})", "#E0A800"
        return f"● {provider.upper()} Ready ({cfg['model']})", "#3FB950"

    def send_message(
        self,
        prompt: str,
        *,
        history: list[dict[str, str]] | None = None,
        system_prompt: str = "You are a helpful AI assistant integrated into Asset Vault desktop app.",
        timeout: int = 120,
    ) -> str:
        text = prompt.strip()
        if not text:
            raise AIHubError("Prompt is empty.")

        cfg = self.get_config()
        provider = cfg["provider"]
        model = cfg["model"]
        base_url = cfg["base_url"]

        api_key = self.get_api_key(provider)
        if not api_key:
            if self.vault is not None and not self.vault.is_unlocked:
                raise AIHubError("Key Vault is locked. Unlock it first to use AI Hub.")
            raise AIHubError(
                f"No API key found for '{provider}'. Add it in Settings -> AI Hub & Connected Providers."
            )

        messages = list(history or [])
        messages.append({"role": "user", "content": text})

        if provider == "gemini":
            return self._call_gemini(api_key, model, system_prompt, messages, timeout)
        if provider == "claude":
            return self._call_claude(api_key, model, system_prompt, messages, timeout)
        if provider in {"openai", "github_models", "ollama"}:
            return self._call_openai_compatible(
                api_key=api_key,
                model=model,
                base_url=base_url or "https://api.openai.com/v1",
                system_prompt=system_prompt,
                messages=messages,
                timeout=timeout,
            )

        raise AIHubError(f"Unsupported AI provider: {provider}")

    def _post_json(
        self,
        url: str,
        payload: dict,
        headers: dict[str, str],
        timeout: int,
    ) -> dict:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw)
        except TimeoutError as exc:
            raise AIHubError(f"Request timed out after {timeout}s. Try again or use a faster model.") from exc
        except urllib.error.URLError as exc:
            raise AIHubError(f"Connection error: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise AIHubError("Invalid JSON response from AI provider.") from exc

    def _call_openai_compatible(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        system_prompt: str,
        messages: list[dict[str, str]],
        timeout: int,
    ) -> str:
        url = base_url.rstrip("/")
        if not url.endswith("/chat/completions"):
            url = f"{url}/chat/completions"

        api_messages = [{"role": "system", "content": system_prompt}] + messages
        payload = {
            "model": model,
            "messages": api_messages,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        data = self._post_json(url, payload, headers, timeout)
        try:
            return str(data["choices"][0]["message"]["content"]).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise AIHubError(f"Unexpected response format: {data}") from exc

    def _call_gemini(
        self,
        api_key: str,
        model: str,
        system_prompt: str,
        messages: list[dict[str, str]],
        timeout: int,
    ) -> str:
        clean_model = model.strip().removeprefix("models/")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{clean_model}:generateContent"
        )
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in messages
        ]
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }
        data = self._post_json(url, payload, headers, timeout)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(str(p.get("text", "")) for p in parts).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise AIHubError(f"Unexpected Gemini response: {data}") from exc

    def _call_claude(
        self,
        api_key: str,
        model: str,
        system_prompt: str,
        messages: list[dict[str, str]],
        timeout: int,
    ) -> str:
        url = "https://api.anthropic.com/v1/messages"
        payload = {
            "model": model,
            "max_tokens": 2048,
            "system": system_prompt,
            "messages": messages,
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
        data = self._post_json(url, payload, headers, timeout)
        try:
            blocks = data["content"]
            return "".join(
                str(b.get("text", "")) for b in blocks if b.get("type") == "text"
            ).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise AIHubError(f"Unexpected Claude response: {data}") from exc