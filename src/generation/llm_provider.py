"""LLM provider abstraction layer.

Supports OpenAI API, Ollama, and vLLM backends
with a unified interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from src.utils.logger import get_logger

logger = get_logger("llm")


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    @abstractmethod
    def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        """Generate a response from messages.
        
        Args:
            messages: List of message dicts with 'role' and 'content'.
        
        Returns:
            Generated response text.
        """
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the provider is available."""
        ...


class OpenAIProvider(LLMProvider):
    """OpenAI-compatible API provider."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client = None
        self._api_key = api_key
        self._base_url = base_url

    @property
    def client(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=self._api_key, base_url=self._base_url)
        return self._client

    def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        temperature = kwargs.get("temperature", self.temperature)
        max_tokens = kwargs.get("max_tokens", self.max_tokens)

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""

    def is_available(self) -> bool:
        return bool(self._api_key)


class OllamaProvider(LLMProvider):
    """Ollama local model provider."""

    def __init__(
        self,
        model: str = "llama3.1",
        base_url: str = "http://localhost:11434",
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.max_tokens = max_tokens

    def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        import requests

        temperature = kwargs.get("temperature", self.temperature)

        response = requests.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_predict": kwargs.get("max_tokens", self.max_tokens),
                },
            },
            timeout=120,
        )
        response.raise_for_status()
        return response.json().get("message", {}).get("content", "")

    def is_available(self) -> bool:
        try:
            import requests
            r = requests.get(f"{self.base_url}/api/tags", timeout=5)
            return r.status_code == 200
        except Exception:
            return False


class VLLMProvider(LLMProvider):
    """vLLM OpenAI-compatible API provider."""

    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:8000/v1",
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ):
        self.model = model
        self.base_url = base_url
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key="not-needed", base_url=self.base_url)
        return self._client

    def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        temperature = kwargs.get("temperature", self.temperature)
        max_tokens = kwargs.get("max_tokens", self.max_tokens)

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""

    def is_available(self) -> bool:
        try:
            import requests
            r = requests.get(f"{self.base_url}/models", timeout=5)
            return r.status_code == 200
        except Exception:
            return False


def create_llm_provider(config: Any) -> LLMProvider:
    """Factory to create LLM provider from config.
    
    Args:
        config: LLMConfig object.
    
    Returns:
        Configured LLMProvider instance.
    """
    provider = config.provider.lower()

    if provider == "openai":
        return OpenAIProvider(
            api_key=config.openai.api_key,
            model=config.model,
            base_url=config.openai.base_url,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )
    elif provider == "ollama":
        return OllamaProvider(
            model=config.ollama.model,
            base_url=config.ollama.base_url,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )
    elif provider == "vllm":
        return VLLMProvider(
            model=config.vllm.model,
            base_url=config.vllm.base_url,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")
