import json
import re
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

from config_manager import (
    AGENT_FILE,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_OLLAMA_MODEL,
    load_agent_instructions,
    load_config,
    log,
)

TRIGGER_PREFIX_RE = re.compile(r"^\s*TRIGGER\s*:\s*(.+?)\s*$", re.IGNORECASE)


def build_full_trigger_catalog(
    config: Optional[Dict[str, Any]] = None,
    extra_commands: Optional[Dict[str, str]] = None,
) -> Dict[str, Dict[str, str]]:
    """
    Erzeugt den vollständigen Katalog aller verfügbaren Triggerwörter und ihrer Reaktionen/Aktionen.
    Rückgabeformat: {triggerwort: {"kind": "custom"|"builtin", "action": "...", "reaction": "..."}}
    """
    cfg = config if isinstance(config, dict) else load_config()
    catalog: Dict[str, Dict[str, str]] = {}

    builtin_entries: Dict[str, Tuple[str, str]] = {
        "musik": (
            "play_random_music",
            "Startet oder spielt zufällige Musik aus der Bibliothek ab",
        ),
        "next": (
            "next_track_or_episode",
            "Überspringt den aktuellen Titel und spielt den NÄCHSTEN Musik-Titel oder die NÄCHSTE Podcast-Folge ab (nur verwenden, wenn ein nächster Titel gewünscht ist, NICHT zum Stoppen)",
        ),
        "podcast": (
            "play_random_podcast",
            "Startet eine zufällige Podcast-Folge",
        ),
        "stopp": (
            "stop_media_and_tts",
            "Stoppt und beendet die Wiedergabe komplett (Musik, Podcast und Sprachausgabe werden angehalten; es wird KEIN nächster Track abgespielt)",
        ),
        "rezepte": (
            "show_rezept_by_speech",
            "Startet die interaktive Rezeptauswahl mit Portionenzahl und Anzeige",
        ),
        "zufälliges rezept": (
            "read_random_recipe_aloud",
            "Wählt ein zufälliges Rezept und liest Zutaten sowie Zubereitung vor",
        ),
        "ki": (
            "activate_ai_agent_mode",
            "Schaltet in den dauerhaften AI-Agent-Gesprächsmodus",
        ),
    }

    if isinstance(extra_commands, dict):
        for raw_key, raw_cmd in extra_commands.items():
            key = " ".join(str(raw_key).strip().lower().split())
            cmd = str(raw_cmd).strip()
            if key and cmd:
                catalog[key] = {
                    "kind": "builtin",
                    "action": cmd,
                    "reaction": f"Startet Programm/Befehl '{cmd}'",
                }

    for key, (action_name, reaction_desc) in builtin_entries.items():
        if key not in catalog:
            catalog[key] = {
                "kind": "builtin",
                "action": action_name,
                "reaction": reaction_desc,
            }

    custom_commands = cfg.get("custom_commands") or {}
    if isinstance(custom_commands, dict):
        for raw_trig, raw_cmd in custom_commands.items():
            trig = " ".join(str(raw_trig).strip().lower().split())
            cmd = str(raw_cmd).strip()
            if trig and cmd:
                catalog[trig] = {
                    "kind": "custom",
                    "action": cmd,
                    "reaction": f"Führt benutzerdefinierten Befehl/Programm aus: {cmd}",
                }

    return catalog


def format_trigger_catalog_for_prompt(catalog: Dict[str, Dict[str, str]]) -> str:
    """Formatiert die vollständige Trigger- und Reaktionsliste lesbar für den LLM-Systemprompt."""
    if not catalog:
        return "- (keine Trigger konfiguriert)"

    lines = []
    for trig, info in catalog.items():
        reaction = info.get("reaction", "")
        action = info.get("action", "")
        lines.append(f"- Trigger: \"{trig}\" | Reaktion: {reaction} | Aktion: {action}")
    return "\n".join(lines)


def find_direct_trigger(
    user_text: str, catalog: Dict[str, Dict[str, str]]
) -> Optional[str]:
    """Sucht nach einem direkten Triggerwort im vollständigen Katalog."""
    if not user_text or not catalog:
        return None

    normalized = " ".join(user_text.strip().lower().split())

    if normalized in catalog:
        return normalized

    for trigger in sorted(catalog.keys(), key=len, reverse=True):
        pattern = r"(?<!\w)" + re.escape(trigger) + r"(?!\w)"
        if re.search(pattern, normalized):
            return trigger

    return None


def _query_ollama_chat(
    host: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout: float = 30.0,
) -> str:
    """Sendet eine Anfrage an die lokale Ollama-API (/api/chat)."""
    base_url = host.rstrip("/")
    url = f"{base_url}/api/chat"
    payload = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_body = resp.read().decode("utf-8")
        parsed = json.loads(raw_body)
        message = parsed.get("message") or {}
        content = message.get("content")
        if isinstance(content, str):
            return content.strip()
        return ""


def _extract_valid_trigger(
    model_reply: str, catalog: Dict[str, Dict[str, str]]
) -> Optional[str]:
    """Prüft, ob die KI exakt einen gültigen Trigger aus dem Katalog gesendet hat."""
    if not model_reply or not catalog:
        return None

    first_line = model_reply.strip().splitlines()[0].strip()
    match = TRIGGER_PREFIX_RE.match(first_line)
    candidate_raw = match.group(1) if match else first_line
    candidate = " ".join(candidate_raw.strip().strip("`'\".,!?").lower().split())

    if candidate in catalog:
        return candidate

    for trigger in sorted(catalog.keys(), key=len, reverse=True):
        if candidate == trigger or first_line.lower().startswith(f"trigger: {trigger}"):
            return trigger

    return None


def resolve_input_with_ai(
    user_text: str,
    execute_trigger: Callable[[str, Dict[str, str]], Any],
    config: Optional[Dict[str, Any]] = None,
    extra_commands: Optional[Dict[str, str]] = None,
    logging_enabled: bool = True,
) -> Dict[str, Any]:
    """
    Übergibt die Eingabe samt vollständiger Trigger- und Reaktionsliste an die KI:
    - Passt ein Trigger zur Absicht des Nutzers, sendet die KI exakt 'TRIGGER: <triggerwort>'
      und `execute_trigger(trigger, entry)` wird ausgeführt.
    - Passt kein Trigger, antwortet die KI normal.
    """
    cfg = config if isinstance(config, dict) else load_config()
    catalog = build_full_trigger_catalog(cfg, extra_commands=extra_commands)
    catalog_text = format_trigger_catalog_for_prompt(catalog)

    ollama_host = str(cfg.get("ollama_host") or DEFAULT_OLLAMA_HOST)
    ollama_model = str(cfg.get("ollama_model") or DEFAULT_OLLAMA_MODEL)
    agent_rules = load_agent_instructions(AGENT_FILE)

    router_system_prompt = f"""{agent_rules}

Du bist der Trigger-Router für den lokalen Sprachassistenten.
Hier ist die VOLLSTÄNDIGE Liste aller verfügbaren Triggerwörter und ihrer Reaktionen:
{catalog_text}

Was du senden musst:
1. Wenn die Nutzereingabe eindeutig zu einer der oben genannten Reaktionen passt, sende in der ersten Zeile EXAKT:
   TRIGGER: <triggerwort>
   Dabei muss <triggerwort> exakt einem Eintrag aus der obigen Liste entsprechen (z. B. TRIGGER: stopp, TRIGGER: next, TRIGGER: musik). Sende in diesem Fall keinen zusätzlichen Text davor oder danach.
   WICHTIG: Zum Anhalten/Ausschalten/Beenden von Musik oder Sprache immer TRIGGER: stopp nutzen – niemals TRIGGER: next.
2. Wenn KEINER der Trigger zur Eingabe passt, sende KEIN "TRIGGER:" und beantworte die Eingabe normal im Stil von agent.md.
"""

    try:
        reply = _query_ollama_chat(
            host=ollama_host,
            model=ollama_model,
            system_prompt=router_system_prompt,
            user_prompt=user_prompt if (user_prompt := user_text) else "",
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        err_msg = f"Fehler bei der KI-Anfrage ({ollama_host}): {exc}"
        log(err_msg, enabled=logging_enabled)
        return {
            "mode": "error",
            "trigger": None,
            "entry": None,
            "result": None,
            "response": err_msg,
        }

    matched_trigger = _extract_valid_trigger(reply, catalog)
    if matched_trigger is not None:
        entry = catalog[matched_trigger]
        log(
            f"KI hat Trigger '{matched_trigger}' erkannt ({entry.get('reaction')}) -> führe aus.",
            enabled=logging_enabled,
        )
        cmd_result = execute_trigger(matched_trigger, entry)
        return {
            "mode": "ai_trigger",
            "trigger": matched_trigger,
            "entry": entry,
            "result": cmd_result,
            "response": f"Trigger '{matched_trigger}' ausgeführt.",
        }

    return {
        "mode": "ai_chat",
        "trigger": None,
        "entry": None,
        "result": None,
        "response": reply,
    }