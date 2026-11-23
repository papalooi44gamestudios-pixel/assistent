import datetime
import json
import os
import select
import subprocess
import sys
import threading
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
LOG_FILE = os.path.join(BASE_DIR, "sprachlog.txt")
AGENT_FILE = os.path.join(BASE_DIR, "agent.md")

DEFAULT_MUSIC_PATH = os.path.expanduser("~/Musik")
FALLBACK_MUSIC_PATH = os.path.expanduser("~/musik")
PODCAST_DIR = os.path.expanduser("~/Musik/nerdpodcast.de")

DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen3.5:9b"
DEFAULT_WAKEWORDS: List[str] = ["hey computer"]

DEFAULT_PIPER_MODEL = os.environ.get(
    "PIPER_MODEL",
    os.path.join(BASE_DIR, "models", "piper", "de_DE-thorsten-medium.onnx"),
)

DEFAULT_AGENT_INSTRUCTIONS = """# Agent-Anweisungen

- Antworte immer auf Deutsch, klar, direkt und ohne Füllwörter.
- Halte Antworten kurz (maximal 2 bis 3 Sätze), außer der Nutzer fragt explizit nach Details.
- Nutze bei technischen Fragen oder Code präzise Stichwörter und konkrete Befehle.
- Erfinde keine Fakten, Pfade oder Ergebnisse – sage klar, wenn etwas fehlt oder nicht verfügbar ist.
- Bleibe hilfsbereit, sachlich und fokussiert auf die Aufgabe.
"""

shutdown_event = threading.Event()


def ensure_agent_file(file_path: str = AGENT_FILE) -> str:
    """Stellt sicher, dass agent.md existiert und gibt den Pfad zurück."""
    if not os.path.exists(file_path):
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(DEFAULT_AGENT_INSTRUCTIONS.strip() + "\n")
        except Exception as e:
            print(f"Fehler beim Erstellen von {file_path}: {e}")
    return file_path


def load_agent_instructions(file_path: str = AGENT_FILE) -> str:
    """Lädt die Verhaltensanweisungen des AI-Agents aus agent.md."""
    ensure_agent_file(file_path)
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read().strip()
        return content if content else DEFAULT_AGENT_INSTRUCTIONS.strip()
    except Exception as e:
        print(f"Fehler beim Laden von {file_path}: {e}")
        return DEFAULT_AGENT_INSTRUCTIONS.strip()


def save_agent_instructions(content: str, file_path: str = AGENT_FILE) -> bool:
    """Speichert aktualisierte Agent-Anweisungen in agent.md."""
    try:
        cleaned = content.strip()
        if not cleaned:
            cleaned = DEFAULT_AGENT_INSTRUCTIONS.strip()
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(cleaned + "\n")
        return True
    except Exception as e:
        print(f"Fehler beim Speichern von {file_path}: {e}")
        return False


def get_default_config() -> Dict[str, Any]:
    """Liefert die Standard-Konfiguration."""
    return {
        "debug_mode": False,
        "tts_enabled": True,
        "logging_enabled": True,
        "piper_model": DEFAULT_PIPER_MODEL,
        "ollama_model": DEFAULT_OLLAMA_MODEL,
        "ollama_host": DEFAULT_OLLAMA_HOST,
        "agent_file": "agent.md",
        "music_paths": [DEFAULT_MUSIC_PATH],
        "wakewords": list(DEFAULT_WAKEWORDS),
        "custom_commands": {},
    }


def normalize_wakewords(raw_wakewords: Any) -> List[str]:
    """Bereinigt und dedupliziert Wakewords in Kleinschreibung."""
    result: List[str] = []
    if isinstance(raw_wakewords, list):
        for item in raw_wakewords:
            if not isinstance(item, str):
                continue
            cleaned = " ".join(item.strip().lower().split())
            if cleaned and cleaned not in result:
                result.append(cleaned)
    return result if result else list(DEFAULT_WAKEWORDS)


def normalize_custom_commands(raw_commands: Any) -> Dict[str, str]:
    """Bereinigt und normalisiert Triggerwort -> Befehl-Zuordnungen."""
    cleaned_map: Dict[str, str] = {}
    if not isinstance(raw_commands, dict):
        return cleaned_map

    for raw_trigger, raw_cmd in raw_commands.items():
        if not isinstance(raw_trigger, str) or not isinstance(raw_cmd, str):
            continue
        trigger = " ".join(raw_trigger.strip().lower().split())
        command = raw_cmd.strip()
        if trigger and command:
            cleaned_map[trigger] = command
    return cleaned_map


def load_wakewords_from_file(file_path: str) -> List[str]:
    """Lädt Wakewords aus einer .json- oder .txt-Datei."""
    if not file_path or not os.path.exists(file_path):
        raise FileNotFoundError(f"Datei nicht gefunden: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read().strip()

    if not content:
        return []

    if file_path.lower().endswith(".json"):
        data = json.loads(content)
        if isinstance(data, dict):
            candidates = data.get("wakewords", [])
        elif isinstance(data, list):
            candidates = data
        else:
            raise ValueError("JSON muss eine Liste oder ein Objekt mit 'wakewords' sein.")
        if not isinstance(candidates, list):
            raise ValueError("Ungültiges Format für 'wakewords' in JSON.")
        imported: List[str] = []
        for item in candidates:
            if isinstance(item, str):
                cleaned = " ".join(item.strip().lower().split())
                if cleaned and cleaned not in imported:
                    imported.append(cleaned)
        return imported

    imported_txt: List[str] = []
    for line in content.splitlines():
        cleaned = " ".join(line.strip().lower().split())
        if cleaned and not cleaned.startswith("#") and cleaned not in imported_txt:
            imported_txt.append(cleaned)
    return imported_txt


def export_wakewords_to_file(file_path: str, wakewords: List[str]) -> None:
    """Exportiert Wakewords als .json oder .txt."""
    cleaned_list = normalize_wakewords(wakewords)
    with open(file_path, "w", encoding="utf-8") as f:
        if file_path.lower().endswith(".json"):
            json.dump({"wakewords": cleaned_list}, f, indent=4, ensure_ascii=False)
        else:
            f.write("\n".join(cleaned_list) + ("\n" if cleaned_list else ""))


def load_custom_commands_from_file(file_path: str) -> Dict[str, str]:
    """Lädt Triggerwörter + Befehle aus einer .json- oder .txt-Datei."""
    if not file_path or not os.path.exists(file_path):
        raise FileNotFoundError(f"Datei nicht gefunden: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read().strip()

    if not content:
        return {}

    if file_path.lower().endswith(".json"):
        data = json.loads(content)
        if isinstance(data, dict):
            if "custom_commands" in data and isinstance(data["custom_commands"], dict):
                return normalize_custom_commands(data["custom_commands"])
            return normalize_custom_commands(data)
        raise ValueError(
            "JSON muss ein Objekt mit Trigger->Befehl oder 'custom_commands' sein."
        )

    imported: Dict[str, str] = {}
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" in stripped:
            trigger_part, cmd_part = stripped.split("=", 1)
        elif ":" in stripped:
            trigger_part, cmd_part = stripped.split(":", 1)
        else:
            continue

        trigger = " ".join(trigger_part.strip().lower().split())
        command = cmd_part.strip()
        if trigger and command:
            imported[trigger] = command
    return imported


def export_custom_commands_to_file(
    file_path: str, custom_commands: Dict[str, str]
) -> None:
    """Exportiert Triggerwörter + Befehle als .json oder .txt."""
    cleaned_map = normalize_custom_commands(custom_commands)
    with open(file_path, "w", encoding="utf-8") as f:
        if file_path.lower().endswith(".json"):
            json.dump(
                {"custom_commands": cleaned_map}, f, indent=4, ensure_ascii=False
            )
        else:
            lines = [f"{trigger} = {cmd}" for trigger, cmd in cleaned_map.items()]
            f.write("\n".join(lines) + ("\n" if lines else ""))


def get_configured_wakewords() -> List[str]:
    """Liefert die aktuell in config.json gespeicherten Wakewords."""
    cfg = load_config()
    return normalize_wakewords(cfg.get("wakewords"))


def load_config() -> Dict[str, Any]:
    """Lädt die Konfiguration aus config.json und füllt fehlende Standardwerte auf."""
    cfg = get_default_config()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for key, default_val in cfg.items():
                    if key not in loaded or loaded[key] is None:
                        loaded[key] = default_val
                if not loaded.get("music_paths"):
                    loaded["music_paths"] = [DEFAULT_MUSIC_PATH]
                loaded["wakewords"] = normalize_wakewords(loaded.get("wakewords"))
                loaded["custom_commands"] = normalize_custom_commands(
                    loaded.get("custom_commands")
                )
                return loaded
        except Exception as e:
            print(f"Fehler beim Laden der Konfiguration: {e}")
    return cfg


def save_config(config: Dict[str, Any], logging_enabled: Optional[bool] = None) -> bool:
    """Speichert die Konfiguration in config.json."""
    try:
        to_save = dict(config)
        to_save["wakewords"] = normalize_wakewords(to_save.get("wakewords"))
        to_save["custom_commands"] = normalize_custom_commands(
            to_save.get("custom_commands")
        )
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(to_save, f, indent=4, ensure_ascii=False)
        log(
            f"Konfiguration gespeichert in {CONFIG_FILE}",
            enabled=bool(to_save.get("logging_enabled", True))
            if logging_enabled is None
            else logging_enabled,
        )
        return True
    except Exception as e:
        log(f"Fehler beim Speichern der Konfiguration: {e}", enabled=True)
        return False


def log(text: str, enabled: bool = True) -> None:
    """Loggt Text in Datei (wenn enabled)."""
    if not enabled:
        print(text)
        return

    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {text}\n")
    except Exception:
        pass
    print(text)


def stop_proc(proc: Optional[subprocess.Popen]) -> None:
    """Beendet einen laufenden Subprozess sauber."""
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=1)
            except Exception:
                proc.kill()
                try:
                    proc.wait(timeout=1)
                except Exception:
                    pass
    except Exception:
        pass


def read_stdin_line(prompt: str = "", timeout: float = 0.5) -> Optional[str]:
    """Liest eine Zeile von stdin mit Timeout ohne wiederholtes Prompt-Printing."""
    if prompt:
        sys.stdout.write(prompt)
        sys.stdout.flush()

    if shutdown_event.is_set():
        return None

    try:
        readable, _, _ = select.select([sys.stdin], [], [], timeout)
    except (ValueError, OSError):
        return None

    if not readable:
        return None

    line = sys.stdin.readline()
    if line == "":
        raise EOFError("EOF auf stdin")
    return line