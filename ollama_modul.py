import os
from typing import Any, Callable, Dict, List, Optional

import ollama

from config_manager import (
    DEFAULT_OLLAMA_HOST,
    DEFAULT_OLLAMA_MODEL,
    load_agent_instructions,
    log,
)


class OllamaModule:
    """Wiederverwendbares Modul für lokale Ollama-Anfragen mit Standardmodell qwen3.5:9b und agent.md."""

    def __init__(
        self,
        model: Optional[str] = None,
        host: Optional[str] = None,
        system_prompt: Optional[str] = None,
        agent_instructions_provider: Optional[Callable[[], str]] = None,
        temperature: float = 0.3,
        num_predict: int = 256,
    ) -> None:
        self.host = (
            host or os.environ.get("OLLAMA_HOST") or DEFAULT_OLLAMA_HOST
        ).strip()
        self.model = (
            model or os.environ.get("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL
        ).strip()
        self.temperature = temperature
        self.num_predict = num_predict
        self.base_system_prompt = system_prompt or (
            "Du bist ein hilfreicher lokaler AI-Agent mit Fokus auf Code, Linux und Technik."
        )
        self.agent_instructions_provider = (
            agent_instructions_provider or load_agent_instructions
        )
        self.client = ollama.Client(host=self.host)

    def build_system_prompt(self, extra_prompt: Optional[str] = None) -> str:
        """Kombiniert Basis-Systemprompt mit den aktuellen Anweisungen aus agent.md."""
        parts: List[str] = []
        base = (
            extra_prompt if extra_prompt is not None else self.base_system_prompt
        ).strip()
        if base:
            parts.append(base)

        agent_rules = ""
        try:
            agent_rules = (self.agent_instructions_provider() or "").strip()
        except Exception:
            agent_rules = ""

        if agent_rules:
            parts.append(f"Verhaltensregeln aus agent.md:\n{agent_rules}")

        return "\n\n".join(parts)

    def configure(
        self,
        model: Optional[str] = None,
        host: Optional[str] = None,
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
        system_prompt: Optional[str] = None,
        agent_instructions_provider: Optional[Callable[[], str]] = None,
    ) -> None:
        if host:
            self.host = host.strip()
            self.client = ollama.Client(host=self.host)
        if model:
            self.model = model.strip()
        if temperature is not None:
            self.temperature = temperature
        if num_predict is not None:
            self.num_predict = num_predict
        if system_prompt is not None:
            self.base_system_prompt = system_prompt
        if agent_instructions_provider is not None:
            self.agent_instructions_provider = agent_instructions_provider

    def is_available(self) -> bool:
        try:
            self.client.list()
            return True
        except Exception:
            return False

    def has_model(self, model_name: Optional[str] = None) -> bool:
        target = (model_name or self.model).strip()
        try:
            listing = self.client.list()
            models = (
                listing.get("models", [])
                if isinstance(listing, dict)
                else getattr(listing, "models", [])
            )
            for entry in models:
                name = (
                    entry.get("model") or entry.get("name")
                    if isinstance(entry, dict)
                    else (getattr(entry, "model", None) or getattr(entry, "name", None))
                )
                if not name:
                    continue
                if name == target or name.split(":")[0] == target.split(":")[0]:
                    return True
            return False
        except Exception:
            return False

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
    ) -> str:
        target_model = (model or self.model).strip()
        temp = self.temperature if temperature is None else temperature
        max_tokens = self.num_predict if num_predict is None else num_predict

        response: Any = self.client.chat(
            model=target_model,
            messages=messages,
            options={
                "temperature": temp,
                "num_predict": max_tokens,
            },
        )

        if isinstance(response, dict):
            return ((response.get("message") or {}).get("content") or "").strip()

        msg = getattr(response, "message", None)
        return (getattr(msg, "content", "") or "").strip()

    def ask(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
    ) -> str:
        sys_text = self.build_system_prompt(extra_prompt=system_prompt)
        messages: List[Dict[str, str]] = []
        if sys_text:
            messages.append({"role": "system", "content": sys_text})
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages=messages, model=model)


def ask_ollama(
    bot: OllamaModule, question: str, logging_enabled: bool = True
) -> str:
    """Sendet eine Frage an das lokale Ollama-Modell (inkl. aktueller agent.md)."""
    if not question or not question.strip():
        return ""

    model_name = getattr(bot, "model", DEFAULT_OLLAMA_MODEL)
    host_name = getattr(bot, "host", DEFAULT_OLLAMA_HOST)

    try:
        log(
            f"Frage an lokales Ollama ({model_name} @ {host_name}): {question}",
            enabled=logging_enabled,
        )
        answer = bot.ask(question.strip())
        if not answer:
            log("Leere Antwort von Ollama erhalten.", enabled=logging_enabled)
            return "Ich konnte leider keine verwertbare Antwort von Ollama erhalten."
        log(f"Antwort von Ollama: {answer}", enabled=logging_enabled)
        return answer
    except Exception as e:
        log(
            f"Fehler bei der Kommunikation mit Ollama ({model_name} @ {host_name}): {e}",
            enabled=logging_enabled,
        )
        return (
            f"Entschuldigung, das lokale Modell '{model_name}' auf '{host_name}' "
            f"ist nicht erreichbar oder hat einen Fehler gemeldet."
        )