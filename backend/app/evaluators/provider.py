"""OpenAI-compatible async judge provider and environment-backed configuration."""
import asyncio
import os
from dataclasses import dataclass, field
from typing import Protocol
import httpx


class ProviderConfigurationError(RuntimeError):
    """Raised when required backend provider configuration is missing or invalid."""


class ProviderTimeoutError(RuntimeError):
    """Raised for an exhausted provider request timeout."""


class ProviderRequestError(RuntimeError):
    """Raised for provider outages or invalid provider response envelopes."""


class JudgeProvider(Protocol):
    """Provider-neutral async interface for structured judge completions."""
    async def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        """Return the provider's JSON response content, or raise a safe provider error."""


@dataclass(frozen=True)
class LLMConfig:
    """Configuration read only from backend environment variables."""
    api_key: str | None = field(repr=False)
    base_url: str
    model: str | None
    timeout_seconds: float
    configuration_error: str | None = None

    @classmethod
    def from_env(cls) -> "LLMConfig":
        api_key = os.getenv("LLM_API_KEY", "").strip() or None
        base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
        model = os.getenv("LLM_MODEL", "").strip() or None
        error = None
        try:
            timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
            if not 1 <= timeout <= 180:
                raise ValueError
        except ValueError:
            timeout, error = 30.0, "LLM_TIMEOUT_SECONDS must be between 1 and 180."
        if not base_url.startswith(("https://", "http://")):
            error = "LLM_BASE_URL must be an HTTP or HTTPS URL."
        return cls(api_key=api_key, base_url=base_url, model=model, timeout_seconds=timeout, configuration_error=error)

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.model and not self.configuration_error)

    def public_status(self) -> dict:
        """Expose setup status without credentials or provider secrets."""
        missing = []
        if not self.api_key:
            missing.append("LLM_API_KEY")
        if not self.model:
            missing.append("LLM_MODEL")
        return {"provider": "OpenAI-compatible", "configured": self.configured,
                "model": self.model if self.configured else None,
                "timeout_seconds": self.timeout_seconds, "missing_settings": missing,
                "configuration_error": self.configuration_error}


class OpenAICompatibleProvider:
    """Minimal chat-completions client with bounded retries and no secret logging."""
    def __init__(self, config: LLMConfig, *, transport: httpx.AsyncBaseTransport | None = None):
        self._config = config
        self._transport = transport

    @property
    def provider_name(self) -> str:
        return "openai_compatible"

    @property
    def model(self) -> str | None:
        return self._config.model

    async def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        config = self._config
        if config.configuration_error:
            raise ProviderConfigurationError(config.configuration_error)
        if not config.api_key or not config.model:
            raise ProviderConfigurationError("Semantic evaluation is not configured: set LLM_API_KEY and LLM_MODEL in the backend environment.")
        url = f"{config.base_url}/chat/completions"
        payload = {"model": config.model, "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}]}
        timeout = httpx.Timeout(config.timeout_seconds)
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                for attempt in range(2):
                    try:
                        response = await client.post(url, headers={"Authorization": f"Bearer {config.api_key}"}, json=payload)
                    except httpx.TimeoutException as exc:
                        if attempt == 0:
                            await asyncio.sleep(0.1)
                            continue
                        raise ProviderTimeoutError("Semantic provider request timed out.") from exc
                    except httpx.RequestError as exc:
                        if attempt == 0:
                            await asyncio.sleep(0.1)
                            continue
                        raise ProviderRequestError("Semantic provider could not be reached.") from exc
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt == 0:
                            await asyncio.sleep(0.1)
                            continue
                    if response.is_error:
                        raise ProviderRequestError(f"Semantic provider returned HTTP {response.status_code}.")
                    try:
                        content = response.json()["choices"][0]["message"]["content"]
                    except (ValueError, KeyError, IndexError, TypeError) as exc:
                        raise ProviderRequestError("Semantic provider returned an invalid response envelope.") from exc
                    if not isinstance(content, str):
                        raise ProviderRequestError("Semantic provider returned non-text response content.")
                    return content
        except ProviderConfigurationError:
            raise
        except (ProviderTimeoutError, ProviderRequestError):
            raise
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Semantic provider request timed out.") from exc
        except Exception as exc:
            raise ProviderRequestError("Semantic provider request failed.") from exc
        raise ProviderRequestError("Semantic provider request failed after a bounded retry.")
