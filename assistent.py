"""
SPRACHASSISTENT - Sicherheitsarchitektur
=========================================

WICHTIG: Konfiguration und Einstellungen
-----------------------------------------
• DEBUG-Modus: Wird IMMER aus config.json geladen (nicht im Code änderbar)
• TTS-Einstellung: Wird IMMER aus config.json geladen (nicht im Code änderbar)
• Musik-Pfade: Werden IMMER aus config.json geladen
• Wakewords: Werden IMMER aus config.json geladen

Änderungen sind ONLY möglich durch:
1. /config Befehl im DEBUG-Modus (GUI-Fenster)
2. Direkte Bearbeitung der config.json Datei

Debug-Befehle (nur im DEBUG-Modus verfügbar):
• /config - Öffnet Konfigurationsfenster
• /test - Führt automatisierten Test durch
• /delete - Löscht Test-Log-Dateien
• /help - Zeigt Hilfe an
"""

import datetime
import json
import os
import queue
import random
import select
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any, Dict, List, Optional

import ollama
import vosk
from gtts import gTTS

from rezepte import format_rezept, get_rezept_zutaten, get_rezepte, ist_zahl

# -------------------------------
# Basis-Pfade & Standardwerte
# -------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
LOG_FILE = os.path.join(BASE_DIR, "sprachlog.txt")
DEFAULT_MUSIC_PATH = os.path.expanduser("~/Musik")
FALLBACK_MUSIC_PATH = os.path.expanduser("~/musik")
PODCAST_DIR = os.path.expanduser("~/Musik/nerdpodcast.de")

DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "deepseek-coder:latest"
DEFAULT_WAKEWORDS: List[str] = ["hey computer"]


# -------------------------------
# Ollama-Modul (extern oder Fallback)
# -------------------------------
try:
    from ollama_modul import OllamaModule as _ExternalOllamaModule  # type: ignore[import-not-found]
except ImportError:
    _ExternalOllamaModule = None


class OllamaModule:
    """Wiederverwendbares Modul für lokale Ollama-Anfragen mit Standardmodell deepseek-coder:latest."""

    def __init__(
        self,
        model: Optional[str] = None,
        host: Optional[str] = None,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        num_predict: int = 256,
    ) -> None:
        self.host = (
            host
            or os.environ.get("OLLAMA_HOST")
            or DEFAULT_OLLAMA_HOST
        ).strip()
        self.model = (
            model
            or os.environ.get("OLLAMA_MODEL")
            or DEFAULT_OLLAMA_MODEL
        ).strip()
        self.temperature = temperature
        self.num_predict = num_predict
        self.system_prompt = system_prompt or (
            "Du bist ein hilfreicher Assistent mit Fokus auf Code, Linux und Technik. "
            "Antworte kurz, direkt und präzise in maximal 2-3 Sätzen."
        )
        self.client = ollama.Client(host=self.host)

    def configure(
        self,
        model: Optional[str] = None,
        host: Optional[str] = None,
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
        system_prompt: Optional[str] = None,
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
            self.system_prompt = system_prompt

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
        sys_text = self.system_prompt if system_prompt is None else system_prompt
        messages: List[Dict[str, str]] = []
        if sys_text:
            messages.append({"role": "system", "content": sys_text})
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages=messages, model=model)


ActiveOllamaClass = _ExternalOllamaModule or OllamaModule

ollama_bot = ActiveOllamaClass(
    model=DEFAULT_OLLAMA_MODEL,
    host=DEFAULT_OLLAMA_HOST,
    system_prompt=(
        "Du bist ein hilfreicher Assistent mit Fokus auf Code, Linux und Technik. "
        "Antworte kurz, direkt und präzise in maximal 2-3 Sätzen. "
        "Wenn möglich, nutze Stichwörter statt langer Erklärungen."
    ),
    temperature=0.3,
    num_predict=256,
)


# -------------------------------
# Konfigurationsverwaltung
# -------------------------------
def get_default_config() -> Dict[str, Any]:
    """Liefert die Standard-Konfiguration."""
    return {
        "debug_mode": False,
        "tts_enabled": True,
        "logging_enabled": True,
        "ollama_model": DEFAULT_OLLAMA_MODEL,
        "ollama_host": DEFAULT_OLLAMA_HOST,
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
                return loaded
        except Exception as e:
            print(f"Fehler beim Laden der Konfiguration: {e}")
    return cfg


def save_config(config: Dict[str, Any]) -> bool:
    """Speichert die Konfiguration in config.json."""
    try:
        to_save = dict(config)
        to_save["wakewords"] = normalize_wakewords(to_save.get("wakewords"))
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(to_save, f, indent=4, ensure_ascii=False)
        log(f"Konfiguration gespeichert in {CONFIG_FILE}")
        return True
    except Exception as e:
        log(f"Fehler beim Speichern der Konfiguration: {e}")
        return False


def setup_ollama() -> None:
    """Aktualisiert das Ollama-Modul anhand der Konfiguration und Umgebungsvariablen."""
    config = load_config()
    host = (
        os.environ.get("OLLAMA_HOST")
        or config.get("ollama_host")
        or DEFAULT_OLLAMA_HOST
    ).strip()
    model = (
        os.environ.get("OLLAMA_MODEL")
        or config.get("ollama_model")
        or DEFAULT_OLLAMA_MODEL
    ).strip()

    if hasattr(ollama_bot, "configure"):
        ollama_bot.configure(model=model, host=host)
    else:
        ollama_bot.host = host
        ollama_bot.model = model
        ollama_bot.client = ollama.Client(host=host)

    print(f"Ollama konfiguriert: Host={host}, Modell={model}")


# Initiale Konfiguration laden
_initial_config = load_config()
DEBUG = bool(_initial_config.get("debug_mode", False))
TTS_ENABLED = bool(_initial_config.get("tts_enabled", True))
LOGGING_ENABLED = bool(_initial_config.get("logging_enabled", True))
print(
    f"[BOOT] Konfiguration geladen: DEBUG={DEBUG}, "
    f"TTS_ENABLED={TTS_ENABLED}, LOGGING={LOGGING_ENABLED}"
)

try:
    setup_ollama()
except Exception as e:
    print(f"Fehler bei der Ollama-Initialisierung: {e}")


def reload_config() -> None:
    """Lädt die Konfiguration neu und aktualisiert globale Variablen sowie Ollama."""
    global DEBUG, TTS_ENABLED, LOGGING_ENABLED
    config = load_config()
    DEBUG = bool(config.get("debug_mode", False))
    TTS_ENABLED = bool(config.get("tts_enabled", True))
    LOGGING_ENABLED = bool(config.get("logging_enabled", True))
    setup_ollama()
    try:
        log(
            f"Konfiguration neu geladen: DEBUG={DEBUG}, TTS={TTS_ENABLED}, "
            f"LOGGING={LOGGING_ENABLED}, MODEL={ollama_bot.model}"
        )
    except Exception:
        print(
            f"Konfiguration neu geladen: DEBUG={DEBUG}, TTS={TTS_ENABLED}, "
            f"LOGGING={LOGGING_ENABLED}, MODEL={ollama_bot.model}"
        )


# -------------------------------
# Prozess- & Shutdown-Helfer
# -------------------------------
shutdown_event = threading.Event()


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


def read_stdin_line(prompt: str, timeout: float = 0.5) -> Optional[str]:
    """Liest eine Zeile von stdin mit Timeout für unterbrechbare Loops."""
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


# -------------------------------
# Logging
# -------------------------------
def log(text: str) -> None:
    """Loggt Text in Datei (wenn LOGGING_ENABLED)."""
    if not LOGGING_ENABLED:
        print(text)
        return

    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {text}\n")
    except Exception:
        pass
    print(text)


# -------------------------------
# Audio-Wiedergabe (ohne playsound)
# -------------------------------
tts_stop = threading.Event()
tts_thread: Optional[threading.Thread] = None
_tts_lock = threading.Lock()
_active_tts_proc: Optional[subprocess.Popen] = None


def _set_active_tts_proc(proc: Optional[subprocess.Popen]) -> None:
    global _active_tts_proc
    with _tts_lock:
        _active_tts_proc = proc


def _terminate_active_tts_proc() -> None:
    with _tts_lock:
        proc = _active_tts_proc
    stop_proc(proc)


def start_audio_process(file_path: str) -> Optional[subprocess.Popen]:
    """Startet einen nicht-blockierenden Audio-Player-Prozess (mpv, ffplay oder aplay)."""
    if not file_path or not os.path.exists(file_path):
        return None

    mpv_path = shutil.which("mpv")
    if mpv_path:
        return subprocess.Popen(
            [mpv_path, "--no-video", "--quiet", file_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    ffplay_path = shutil.which("ffplay")
    if ffplay_path:
        return subprocess.Popen(
            [ffplay_path, "-nodisp", "-autoexit", "-loglevel", "quiet", file_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    aplay_path = shutil.which("aplay")
    if aplay_path and file_path.lower().endswith(".wav"):
        return subprocess.Popen(
            [aplay_path, "-q", file_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    raise RuntimeError(
        "Kein geeigneter Audio-Player gefunden (mpv oder ffplay installieren; für .wav auch aplay)."
    )


def play_sound_file(
    file_path: str,
    stop_event: Optional[threading.Event] = None,
    track_tts: bool = False,
) -> bool:
    """Spielt eine Audio-Datei ab und lässt sich über stop_event oder shutdown_event abbrechen."""
    proc: Optional[subprocess.Popen] = None
    try:
        proc = start_audio_process(file_path)
        if proc is None:
            return False
        if track_tts:
            _set_active_tts_proc(proc)

        while proc.poll() is None:
            if shutdown_event.is_set() or (stop_event is not None and stop_event.is_set()):
                stop_proc(proc)
                return False
            time.sleep(0.05)

        return proc.returncode == 0
    finally:
        if track_tts:
            _set_active_tts_proc(None)
        stop_proc(proc)


def speak(text: str) -> None:
    """Wandelt Text in Sprache um und spielt sie ab (kann mit 'stopp' unterbrochen werden)."""
    global tts_thread
    if not text or not TTS_ENABLED or shutdown_event.is_set():
        return

    if tts_thread and tts_thread.is_alive():
        tts_thread.join(timeout=30)

    def play_audio() -> None:
        temp_file = os.path.join(BASE_DIR, "response.mp3")
        try:
            log(f"Spreche: {text}")
            tts = gTTS(text=text, lang="de")
            tts.save(temp_file)

            if not tts_stop.is_set() and not shutdown_event.is_set():
                play_sound_file(temp_file, stop_event=tts_stop, track_tts=True)
        except Exception as e:
            log(f"Fehler bei der Sprachausgabe: {e}")
        finally:
            try:
                if os.path.exists(temp_file):
                    os.remove(temp_file)
            except Exception:
                pass

    tts_thread = threading.Thread(target=play_audio, daemon=True)
    tts_thread.start()
    while tts_thread.is_alive() and not shutdown_event.is_set():
        tts_thread.join(timeout=0.2)


def stop_tts() -> None:
    """Stoppt die aktuelle TTS-Wiedergabe sofort."""
    global tts_thread
    tts_stop.set()
    _terminate_active_tts_proc()
    log("TTS gestoppt")
    if tts_thread and tts_thread.is_alive():
        tts_thread.join(timeout=1)
    tts_stop.clear()


# -------------------------------
# Lokale LLM-Funktion (via OllamaModule)
# -------------------------------
def ask_ollama(question: str) -> str:
    """Sendet eine Frage an das lokale Ollama-Modell (Standard: deepseek-coder:latest)."""
    if not question or not question.strip():
        return ""

    model_name = getattr(ollama_bot, "model", DEFAULT_OLLAMA_MODEL)
    host_name = getattr(ollama_bot, "host", DEFAULT_OLLAMA_HOST)

    try:
        log(f"Frage an lokales Ollama ({model_name} @ {host_name}): {question}")
        answer = ollama_bot.ask(question.strip())
        if not answer:
            log("Leere Antwort von Ollama erhalten.")
            return "Ich konnte leider keine verwertbare Antwort von Ollama erhalten."
        log(f"Antwort von Ollama: {answer}")
        return answer
    except Exception as e:
        log(f"Fehler bei der Kommunikation mit Ollama ({model_name} @ {host_name}): {e}")
        return (
            f"Entschuldigung, das lokale Modell '{model_name}' auf '{host_name}' "
            f"ist nicht erreichbar oder hat einen Fehler gemeldet."
        )


# -------------------------------
# GUI-Queue für Thread-sichere Kommunikation
# -------------------------------
gui_queue: "queue.Queue[Any]" = queue.Queue()
gui_response_queue: "queue.Queue[Any]" = queue.Queue()

current_music_proc: Optional[subprocess.Popen] = None
current_playback_type: Optional[str] = None  # 'music' oder 'podcast'

model_en = None
rec_en = None
llm_mode_active = False

# -------------------------------
# Standard-Programme (nur Basis-Apps)
# -------------------------------
befehle = {
    "brave": "brave-browser",
    "terminal": "gnome-terminal",
    "nautilus": "nautilus",
    "discord": "discord",
}


# -------------------------------
# Vosk-Modell & Grammatik laden
# -------------------------------
def load_model(model_name: str):
    """Lädt ein Vosk-Modell sicher."""
    model_path = os.path.join(BASE_DIR, "models", model_name)

    if not os.path.isdir(model_path):
        raise Exception(f"Modelordner nicht gefunden: {model_path}")

    contents = os.listdir(model_path)
    if len(contents) == 1 and os.path.isdir(os.path.join(model_path, contents[0])):
        inner = os.path.join(model_path, contents[0])
        for f in os.listdir(inner):
            os.rename(os.path.join(inner, f), os.path.join(model_path, f))
        os.rmdir(inner)

    required_files = ["graph/HCLG.fst", "graph/words.txt", "ivector/final.ie"]
    missing_files = [
        rf for rf in required_files if not os.path.exists(os.path.join(model_path, rf))
    ]

    if missing_files:
        print(f"FEHLER: Essenzielle Modelldateien fehlen: {missing_files}")
        print("Bitte laden Sie das vollständige Vosk-Modell herunter.")
        raise Exception(f"Unvollständiges Modell: {missing_files}")

    if not os.listdir(model_path):
        raise Exception(f"Modelordner ist leer: {model_path}")

    print(f"Lade Vosk-Modell aus: {model_path}")
    try:
        model = vosk.Model(model_path)
        print("Vosk-Modell erfolgreich geladen")
        return model
    except Exception as e:
        print(f"Kritischer Fehler beim Laden des Vosk-Modells: {e}")
        print("Dies könnte ein Speicherproblem oder beschädigtes Modell sein.")
        raise


def build_wakeword_grammar() -> str:
    """Erstellt eine JSON-Grammatik aus konfigurierten Wakewords plus Stopp-Begriffen."""
    phrases: List[str] = list(get_configured_wakewords())
    for extra in ["stopp", "stop"]:
        if extra not in phrases:
            phrases.append(extra)
    phrases.append("[unk]")
    return json.dumps(phrases, ensure_ascii=False)


def build_command_grammar() -> str:
    """Erstellt eine JSON-Grammatik aus bekannten Befehlen und Custom-Triggern."""
    cfg = load_config()
    phrases: List[str] = [
        "stopp",
        "stop",
        "ende",
        "next",
        "nächsten",
        "nächster",
        "podcast",
        "musik",
        "musik spielen",
        "musik abspielen",
        "play music",
        "music",
        "play song",
        "rezept",
        "rezepte",
        "zufälliges rezept",
        "rezepte vorlesen",
        "ki",
        "ollama",
        "ki ende",
        "ollama ende",
    ]
    phrases.extend(befehle.keys())
    custom_cmds = cfg.get("custom_commands") or {}
    if isinstance(custom_cmds, dict):
        phrases.extend(str(k).lower().strip() for k in custom_cmds.keys() if str(k).strip())

    deduped: List[str] = []
    for p in phrases:
        cleaned = " ".join(p.lower().split())
        if cleaned and cleaned not in deduped:
            deduped.append(cleaned)
    deduped.append("[unk]")
    return json.dumps(deduped, ensure_ascii=False)


# -------------------------------
# Programm starten
# -------------------------------
def start_program(cmd: str) -> bool:
    """Startet ein Programm sicher mit Shell-Command."""
    if not cmd or not isinstance(cmd, str):
        log(f"Ungültiger Befehl: {cmd}")
        return False

    try:
        subprocess.Popen(
            cmd,
            shell=True,
            env=os.environ,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            preexec_fn=None if sys.platform == "win32" else os.setsid,
        )
        log(f"Programm gestartet: {cmd}")
        return True
    except Exception as e:
        log(f"Fehler beim Starten von '{cmd}': {e}")
        return False


# -------------------------------
# Musik- & Podcast-Funktionen
# -------------------------------
def get_configured_music_paths() -> List[str]:
    """Liest die Musikpfade aus config.json mit sinnvollem Fallback."""
    config = load_config()
    raw_paths = config.get("music_paths") or [DEFAULT_MUSIC_PATH]
    paths: List[str] = []

    for p in raw_paths:
        if not isinstance(p, str) or not p.strip():
            continue
        expanded = os.path.expanduser(p.strip())
        if expanded not in paths:
            paths.append(expanded)

    if not paths:
        paths.append(DEFAULT_MUSIC_PATH)

    if DEFAULT_MUSIC_PATH in paths and not os.path.isdir(DEFAULT_MUSIC_PATH):
        if os.path.isdir(FALLBACK_MUSIC_PATH) and FALLBACK_MUSIC_PATH not in paths:
            paths.append(FALLBACK_MUSIC_PATH)

    return paths


def play_random_music() -> bool:
    """Wählt eine zufällige Audiodatei aus den konfigurierten Musikpfaden und spielt sie ab."""
    global current_playback_type
    current_playback_type = "music"
    music_dirs = get_configured_music_paths()
    return play_random_media_from_dirs(music_dirs, "Musik")


def play_random_podcast() -> bool:
    """Wählt eine zufällige Audiodatei aus `PODCAST_DIR` und spielt sie ab."""
    global current_playback_type
    current_playback_type = "podcast"
    return play_random_media_from_dirs([PODCAST_DIR], "Podcast")


def play_random_media_from_dirs(directories: List[str], media_type: str) -> bool:
    """Sammelt Audio-Dateien aus allen existierenden Verzeichnissen und spielt eine zufällig ab."""
    global current_music_proc

    existing_dirs = [d for d in directories if d and os.path.isdir(d)]
    if not existing_dirs:
        log(f"{media_type}-Ordner nicht gefunden: {', '.join(directories)}")
        return False

    files: List[str] = []
    for directory in existing_dirs:
        for root_dir, _, filenames in os.walk(directory):
            for fn in filenames:
                if fn.lower().endswith((".mp3", ".wav", ".ogg", ".flac", ".m4a")):
                    files.append(os.path.join(root_dir, fn))

    if not files:
        log(f"Keine Audio-Dateien gefunden in: {', '.join(existing_dirs)}")
        return False

    pick = random.choice(files)
    log(f"Spiele {media_type}: {pick}")

    try:
        proc = start_audio_process(pick)
        if proc is not None:
            current_music_proc = proc
            return True
    except Exception as e:
        log(f"Fehler beim Starten der Wiedergabe für {media_type}: {e}")

    return False


def stop_media() -> bool:
    """Stoppt aktuell laufende Wiedergabe (Musik/Podcast)."""
    global current_music_proc, current_playback_type
    if current_music_proc is None:
        log("Keine aktive Wiedergabe zu stoppen")
        return False
    try:
        stop_proc(current_music_proc)
        current_music_proc = None
        current_playback_type = None
        log("Wiedergabe gestoppt")
        return True
    except Exception as e:
        log(f"Fehler beim Stoppen der Wiedergabe: {e}")
        return False


# -------------------------------
# Wiederverwendbares Wakeword-Widget
# -------------------------------
def build_wakeword_manager_tab(
    parent: tk.Widget,
    wakewords: List[str],
    allow_export: bool = False,
    title_font: tuple = ("Arial", 14, "bold"),
    label_font: tuple = ("Arial", 11),
    btn_font: tuple = ("Arial", 10),
) -> None:
    """Baut einen Tab zum Erstellen, Importieren, Bearbeiten, Löschen und Exportieren von Wakewords."""
    tk.Label(
        parent,
        text="Wakewords verwalten (z. B. 'hey computer'):",
        font=title_font,
        bg="#ecf0f1",
    ).pack(anchor=tk.W, padx=15, pady=(15, 5))

    list_frame = tk.Frame(parent, bg="white")
    list_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

    scrollbar = tk.Scrollbar(list_frame)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    ww_listbox = tk.Listbox(
        list_frame,
        font=("Courier", 10),
        yscrollcommand=scrollbar.set,
        bg="white",
        selectmode=tk.SINGLE,
    )
    ww_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.config(command=ww_listbox.yview)

    def refresh_listbox() -> None:
        ww_listbox.delete(0, tk.END)
        for ww in wakewords:
            ww_listbox.insert(tk.END, f"🗣️ '{ww}'")

    refresh_listbox()

    def open_ww_dialog(existing_idx: Optional[int] = None) -> None:
        dialog = tk.Toplevel(parent)
        dialog.title("Wakeword bearbeiten" if existing_idx is not None else "Neues Wakeword")
        dialog.geometry("400x160")
        dialog.attributes("-topmost", True)

        tk.Label(
            dialog,
            text="Wakeword eingeben:",
            font=label_font,
        ).pack(anchor=tk.W, padx=15, pady=(15, 5))

        entry = tk.Entry(dialog, font=("Courier", 11), width=38)
        entry.pack(padx=15, pady=5)
        if existing_idx is not None and 0 <= existing_idx < len(wakewords):
            entry.insert(0, wakewords[existing_idx])

        def save_ww() -> None:
            cleaned = " ".join(entry.get().strip().lower().split())
            if not cleaned:
                messagebox.showwarning("Fehler", "Bitte ein gültiges Wakeword eingeben!", parent=dialog)
                return

            if existing_idx is not None and 0 <= existing_idx < len(wakewords):
                for idx, item in enumerate(wakewords):
                    if idx != existing_idx and item == cleaned:
                        messagebox.showwarning(
                            "Hinweis", f"Wakeword '{cleaned}' existiert bereits!", parent=dialog
                        )
                        return
                wakewords[existing_idx] = cleaned
                log(f"Wakeword geändert: '{cleaned}'")
            else:
                if cleaned not in wakewords:
                    wakewords.append(cleaned)
                    log(f"Wakeword hinzugefügt: '{cleaned}'")
                else:
                    messagebox.showinfo(
                        "Hinweis", f"Wakeword '{cleaned}' ist bereits vorhanden.", parent=dialog
                    )
                    return

            refresh_listbox()
            dialog.destroy()

        tk.Button(
            dialog,
            text="✓ Speichern",
            command=save_ww,
            font=btn_font,
            bg="#27ae60",
            fg="white",
            width=18,
        ).pack(pady=12)

    def edit_ww() -> None:
        sel = ww_listbox.curselection()
        if not sel:
            messagebox.showinfo("Hinweis", "Bitte zuerst ein Wakeword auswählen.", parent=parent)
            return
        open_ww_dialog(existing_idx=sel[0])

    def delete_ww() -> None:
        sel = ww_listbox.curselection()
        if not sel:
            messagebox.showinfo("Hinweis", "Bitte zuerst ein Wakeword auswählen.", parent=parent)
            return
        idx = sel[0]
        removed = wakewords.pop(idx)
        refresh_listbox()
        log(f"Wakeword entfernt: '{removed}'")

    def import_ww() -> None:
        file_path = filedialog.askopenfilename(
            title="Wakewords importieren",
            parent=parent,
            filetypes=[
                ("JSON-Dateien", "*.json"),
                ("Text-Dateien", "*.txt"),
                ("Alle Dateien", "*.*"),
            ],
        )
        if not file_path:
            return
        try:
            imported = load_wakewords_from_file(file_path)
            added_count = 0
            for ww in imported:
                if ww not in wakewords:
                    wakewords.append(ww)
                    added_count += 1
            refresh_listbox()
            log(f"Wakewords importiert aus {file_path}: {added_count} neu hinzugefügt")
            messagebox.showinfo(
                "Import abgeschlossen",
                f"{added_count} neue Wakewords aus '{os.path.basename(file_path)}' übernommen.",
                parent=parent,
            )
        except Exception as e:
            log(f"Fehler beim Importieren der Wakewords: {e}")
            messagebox.showerror("Import-Fehler", f"Konnte Wakewords nicht importieren:\n{e}", parent=parent)

    def export_ww() -> None:
        if not wakewords:
            messagebox.showwarning("Hinweis", "Keine Wakewords zum Exportieren vorhanden.", parent=parent)
            return
        file_path = filedialog.asksaveasfilename(
            title="Wakewords exportieren",
            parent=parent,
            defaultextension=".json",
            initialfile="wakewords.json",
            filetypes=[
                ("JSON-Datei", "*.json"),
                ("Text-Datei", "*.txt"),
            ],
        )
        if not file_path:
            return
        try:
            export_wakewords_to_file(file_path, wakewords)
            log(f"Wakewords exportiert nach {file_path}")
            messagebox.showinfo(
                "Export abgeschlossen",
                f"Wakewords erfolgreich nach '{os.path.basename(file_path)}' exportiert.",
                parent=parent,
            )
        except Exception as e:
            log(f"Fehler beim Exportieren der Wakewords: {e}")
            messagebox.showerror("Export-Fehler", f"Konnte Wakewords nicht exportieren:\n{e}", parent=parent)

    btn_row = tk.Frame(parent, bg="#ecf0f1")
    btn_row.pack(fill=tk.X, padx=15, pady=(0, 10))

    tk.Button(
        btn_row,
        text="➕ Erstellen",
        command=lambda: open_ww_dialog(None),
        font=btn_font,
        bg="#27ae60",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=4)

    tk.Button(
        btn_row,
        text="✏️ Bearbeiten",
        command=edit_ww,
        font=btn_font,
        bg="#f39c12",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=4)

    tk.Button(
        btn_row,
        text="➖ Löschen",
        command=delete_ww,
        font=btn_font,
        bg="#e74c3c",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=4)

    tk.Button(
        btn_row,
        text="📥 Importieren",
        command=import_ww,
        font=btn_font,
        bg="#3498db",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=4)

    if allow_export:
        tk.Button(
            btn_row,
            text="📤 Exportieren",
            command=export_ww,
            font=btn_font,
            bg="#8e44ad",
            fg="white",
            padx=10,
        ).pack(side=tk.LEFT, padx=4)


# -------------------------------
# Konfigurationsfenster (GUI)
# -------------------------------
def show_config_window() -> None:
    """Öffnet ein GUI-Fenster zur Konfiguration mit Tabs."""
    config = load_config()

    window = tk.Toplevel()
    window.title("Sprachassistent - Konfiguration")
    window.geometry("800x680")
    window.attributes("-topmost", True)

    TITLE_FONT = ("Arial", 14, "bold")
    LABEL_FONT = ("Arial", 11)
    BTN_FONT = ("Arial", 10)

    header_frame = tk.Frame(window, bg="#2c3e50", height=50)
    header_frame.pack(fill=tk.X, side=tk.TOP)
    tk.Label(
        header_frame,
        text="⚙️  Konfiguration",
        font=("Arial", 16, "bold"),
        bg="#2c3e50",
        fg="white",
    ).pack(pady=12)

    notebook = ttk.Notebook(window)
    notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    # TAB 1: Allgemein & Ollama
    tab1 = tk.Frame(notebook, bg="#ecf0f1")
    notebook.add(tab1, text="📋 Allgemein")

    debug_var = tk.BooleanVar(value=bool(config.get("debug_mode", False)))
    debug_frame = tk.LabelFrame(
        tab1, text="Debug-Modus", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12
    )
    debug_frame.pack(fill=tk.X, padx=15, pady=8)
    tk.Checkbutton(
        debug_frame,
        text="DEBUG-Modus aktivieren (Konsoleneingabe statt Sprache)",
        variable=debug_var,
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1",
    ).pack(anchor=tk.W)

    tts_var = tk.BooleanVar(value=bool(config.get("tts_enabled", True)))
    tts_frame = tk.LabelFrame(
        tab1, text="Text-to-Speech", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12
    )
    tts_frame.pack(fill=tk.X, padx=15, pady=8)
    tk.Checkbutton(
        tts_frame,
        text="Text-to-Speech aktivieren (Sprachausgabe)",
        variable=tts_var,
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1",
    ).pack(anchor=tk.W)

    logging_var = tk.BooleanVar(value=bool(config.get("logging_enabled", True)))
    logging_frame = tk.LabelFrame(
        tab1, text="Protokollierung", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12
    )
    logging_frame.pack(fill=tk.X, padx=15, pady=8)
    tk.Checkbutton(
        logging_frame,
        text="Logging aktivieren (Schreibe Logs in sprachlog.txt)",
        variable=logging_var,
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1",
    ).pack(anchor=tk.W)

    ollama_frame = tk.LabelFrame(
        tab1, text="Lokales LLM (Ollama)", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12
    )
    ollama_frame.pack(fill=tk.X, padx=15, pady=8)

    tk.Label(ollama_frame, text="Modell:", font=LABEL_FONT, bg="#ecf0f1").pack(anchor=tk.W)
    ollama_model_var = tk.StringVar(
        value=config.get("ollama_model", DEFAULT_OLLAMA_MODEL)
    )
    tk.Entry(
        ollama_frame, textvariable=ollama_model_var, font=("Courier", 11), width=42
    ).pack(anchor=tk.W, pady=(2, 6))

    tk.Label(ollama_frame, text="Ollama-Host:", font=LABEL_FONT, bg="#ecf0f1").pack(
        anchor=tk.W
    )
    ollama_host_var = tk.StringVar(
        value=config.get("ollama_host", DEFAULT_OLLAMA_HOST)
    )
    tk.Entry(
        ollama_frame, textvariable=ollama_host_var, font=("Courier", 11), width=42
    ).pack(anchor=tk.W, pady=(2, 0))

    # TAB 2: Musik-Pfade
    tab2 = tk.Frame(notebook, bg="#ecf0f1")
    notebook.add(tab2, text="🎵 Musik-Pfade")

    tk.Label(
        tab2, text="Verwalte deine Musik-Ordner:", font=TITLE_FONT, bg="#ecf0f1"
    ).pack(anchor=tk.W, padx=15, pady=(15, 5))

    listbox_frame = tk.Frame(tab2, bg="white")
    listbox_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

    scrollbar = tk.Scrollbar(listbox_frame)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    paths_listbox = tk.Listbox(
        listbox_frame,
        font=("Courier", 10),
        yscrollcommand=scrollbar.set,
        bg="white",
        selectmode=tk.SINGLE,
    )
    paths_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.config(command=paths_listbox.yview)

    music_paths = list(config.get("music_paths", [DEFAULT_MUSIC_PATH]))
    for path in music_paths:
        paths_listbox.insert(tk.END, f"📁 {path}")

    button_frame = tk.Frame(tab2, bg="#ecf0f1")
    button_frame.pack(fill=tk.X, padx=15, pady=10)

    def add_path() -> None:
        folder = filedialog.askdirectory(title="Musikordner auswählen")
        if folder:
            expanded = os.path.abspath(os.path.expanduser(folder))
            if expanded not in music_paths:
                music_paths.append(expanded)
                paths_listbox.insert(tk.END, f"📁 {expanded}")
                log(f"Pfad hinzugefügt: {expanded}")

    def remove_path() -> None:
        selection = paths_listbox.curselection()
        if selection:
            idx = selection[0]
            path = music_paths.pop(idx)
            paths_listbox.delete(idx)
            log(f"Pfad entfernt: {path}")

    tk.Button(
        button_frame,
        text="➕ Pfad hinzufügen",
        command=add_path,
        font=BTN_FONT,
        bg="#27ae60",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=5)
    tk.Button(
        button_frame,
        text="➖ Pfad löschen",
        command=remove_path,
        font=BTN_FONT,
        bg="#e74c3c",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=5)

    # TAB 3: Triggerwörter (Custom-Befehle)
    tab3 = tk.Frame(notebook, bg="#ecf0f1")
    notebook.add(tab3, text="⚡ Triggerwörter")

    tk.Label(
        tab3,
        text="Eigene Triggerwörter und Befehle verwalten:",
        font=TITLE_FONT,
        bg="#ecf0f1",
    ).pack(anchor=tk.W, padx=15, pady=(15, 5))

    cmd_frame = tk.Frame(tab3, bg="white")
    cmd_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

    cmd_scrollbar = tk.Scrollbar(cmd_frame)
    cmd_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    custom_commands: Dict[str, str] = dict(config.get("custom_commands", {}))
    cmd_listbox = tk.Listbox(
        cmd_frame, font=("Courier", 9), yscrollcommand=cmd_scrollbar.set, bg="white"
    )
    cmd_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    cmd_scrollbar.config(command=cmd_listbox.yview)

    def update_cmd_listbox() -> None:
        cmd_listbox.delete(0, tk.END)
        for trigger, command in custom_commands.items():
            cmd_listbox.insert(tk.END, f"🎯 '{trigger}' → {command}")

    update_cmd_listbox()

    cmd_button_frame = tk.Frame(tab3, bg="#ecf0f1")
    cmd_button_frame.pack(fill=tk.X, padx=15, pady=10)

    def open_trigger_editor(existing_trigger: Optional[str] = None) -> None:
        dialog = tk.Toplevel(window)
        dialog.title(
            "Triggerwort bearbeiten" if existing_trigger else "Neues Triggerwort"
        )
        dialog.geometry("420x220")
        dialog.attributes("-topmost", True)

        tk.Label(
            dialog, text="Triggerwort (z.B. 'browser'):", font=LABEL_FONT
        ).pack(anchor=tk.W, padx=15, pady=(15, 5))
        trigger_entry = tk.Entry(dialog, font=("Courier", 11), width=42)
        trigger_entry.pack(padx=15, pady=5)

        tk.Label(
            dialog, text="Befehl (z.B. 'brave-browser &'):", font=LABEL_FONT
        ).pack(anchor=tk.W, padx=15, pady=(12, 5))
        command_entry = tk.Entry(dialog, font=("Courier", 11), width=42)
        command_entry.pack(padx=15, pady=5)

        if existing_trigger is not None:
            trigger_entry.insert(0, existing_trigger)
            command_entry.insert(0, custom_commands.get(existing_trigger, ""))

        def save_trigger_item() -> None:
            new_trigger = trigger_entry.get().strip().lower()
            new_command = command_entry.get().strip()
            if not new_trigger or not new_command:
                messagebox.showwarning("Fehler", "Bitte Triggerwort und Befehl ausfüllen!")
                return
            if new_trigger != existing_trigger and new_trigger in custom_commands:
                messagebox.showwarning(
                    "Fehler", f"Triggerwort '{new_trigger}' existiert bereits!"
                )
                return

            if existing_trigger is not None and existing_trigger != new_trigger:
                del custom_commands[existing_trigger]

            custom_commands[new_trigger] = new_command
            update_cmd_listbox()
            log(f"Triggerwort gespeichert: '{new_trigger}' → {new_command}")
            dialog.destroy()

        tk.Button(
            dialog,
            text="✓ Speichern",
            command=save_trigger_item,
            font=BTN_FONT,
            bg="#27ae60",
            fg="white",
            width=20,
        ).pack(pady=15)

    def edit_custom_command() -> None:
        selection = cmd_listbox.curselection()
        if selection:
            idx = selection[0]
            trigger = list(custom_commands.keys())[idx]
            open_trigger_editor(existing_trigger=trigger)
        else:
            messagebox.showinfo(
                "Hinweis", "Bitte zuerst ein Triggerwort zum Bearbeiten auswählen."
            )

    def remove_custom_command() -> None:
        selection = cmd_listbox.curselection()
        if selection:
            idx = selection[0]
            trigger = list(custom_commands.keys())[idx]
            del custom_commands[trigger]
            update_cmd_listbox()
            log(f"Triggerwort gelöscht: {trigger}")

    tk.Button(
        cmd_button_frame,
        text="➕ Triggerwort hinzufügen",
        command=lambda: open_trigger_editor(None),
        font=BTN_FONT,
        bg="#3498db",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=5)
    tk.Button(
        cmd_button_frame,
        text="✏️ Bearbeiten",
        command=edit_custom_command,
        font=BTN_FONT,
        bg="#f39c12",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=5)
    tk.Button(
        cmd_button_frame,
        text="➖ Löschen",
        command=remove_custom_command,
        font=BTN_FONT,
        bg="#e74c3c",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=5)

    # TAB 4: Wakewords (Erstellen, Importieren, Exportieren)
    tab4 = tk.Frame(notebook, bg="#ecf0f1")
    notebook.add(tab4, text="🗣️ Wakewords")
    wakewords_list = normalize_wakewords(config.get("wakewords"))
    build_wakeword_manager_tab(
        parent=tab4,
        wakewords=wakewords_list,
        allow_export=True,
        title_font=TITLE_FONT,
        label_font=LABEL_FONT,
        btn_font=BTN_FONT,
    )

    footer_frame = tk.Frame(window, bg="#34495e")
    footer_frame.pack(fill=tk.X, side=tk.BOTTOM)

    def save_settings() -> None:
        global DEBUG, TTS_ENABLED, LOGGING_ENABLED
        new_config = {
            "debug_mode": bool(debug_var.get()),
            "tts_enabled": bool(tts_var.get()),
            "logging_enabled": bool(logging_var.get()),
            "ollama_model": ollama_model_var.get().strip() or DEFAULT_OLLAMA_MODEL,
            "ollama_host": ollama_host_var.get().strip() or DEFAULT_OLLAMA_HOST,
            "music_paths": music_paths or [DEFAULT_MUSIC_PATH],
            "wakewords": normalize_wakewords(wakewords_list),
            "custom_commands": custom_commands,
        }
        if save_config(new_config):
            DEBUG = new_config["debug_mode"]
            TTS_ENABLED = new_config["tts_enabled"]
            LOGGING_ENABLED = new_config["logging_enabled"]
            setup_ollama()
            messagebox.showinfo("✓ Erfolg", "Einstellungen gespeichert und aktiviert!")
            window.destroy()
        else:
            messagebox.showerror(
                "✗ Fehler", "Fehler beim Speichern der Einstellungen!"
            )

    tk.Button(
        footer_frame,
        text="💾 Speichern",
        command=save_settings,
        font=("Arial", 12, "bold"),
        bg="#27ae60",
        fg="white",
        padx=20,
        pady=10,
    ).pack(pady=10)


def show_initial_setup_window() -> None:
    """Öffnet das Setup-Fenster beim ersten Start."""
    config = load_config()

    try:
        window = tk.Toplevel()
        window.title("Sprachassistent - Erster Setup")
        window.geometry("800x600")
        window.attributes("-topmost", True)
    except Exception as e:
        print(f"Fehler beim Erstellen des Setup-Fensters: {e}")
        save_config(get_default_config())
        return

    TITLE_FONT = ("Arial", 14, "bold")
    LABEL_FONT = ("Arial", 11)
    BTN_FONT = ("Arial", 10)

    header_frame = tk.Frame(window, bg="#2c3e50", height=50)
    header_frame.pack(fill=tk.X, side=tk.TOP)
    tk.Label(
        header_frame,
        text="🚀 Willkommen! Erster Setup",
        font=("Arial", 16, "bold"),
        bg="#2c3e50",
        fg="white",
    ).pack(pady=12)

    tk.Label(
        window,
        text="Konfiguriere die Grundeinstellungen für deinen Sprachassistenten.",
        font=("Arial", 11),
        fg="#34495e",
    ).pack(pady=10)

    notebook = ttk.Notebook(window)
    notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    tab1 = tk.Frame(notebook, bg="#ecf0f1")
    notebook.add(tab1, text="⚙️ Einstellungen")

    tts_var = tk.BooleanVar(value=bool(config.get("tts_enabled", True)))
    tts_frame = tk.LabelFrame(
        tab1, text="Text-to-Speech", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12
    )
    tts_frame.pack(fill=tk.X, padx=15, pady=10)
    tk.Checkbutton(
        tts_frame,
        text="Text-to-Speech aktivieren (Sprachausgabe)",
        variable=tts_var,
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1",
    ).pack(anchor=tk.W)

    logging_var = tk.BooleanVar(value=bool(config.get("logging_enabled", True)))
    logging_frame = tk.LabelFrame(
        tab1, text="Protokollierung", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12
    )
    logging_frame.pack(fill=tk.X, padx=15, pady=10)
    tk.Checkbutton(
        logging_frame,
        text="Logging aktivieren (Schreibe Logs in sprachlog.txt)",
        variable=logging_var,
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1",
    ).pack(anchor=tk.W)

    ollama_frame = tk.LabelFrame(
        tab1, text="Lokales LLM (Ollama)", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12
    )
    ollama_frame.pack(fill=tk.X, padx=15, pady=10)
    tk.Label(ollama_frame, text="Ollama-Modell:", font=LABEL_FONT, bg="#ecf0f1").pack(
        anchor=tk.W
    )
    ollama_model_var = tk.StringVar(
        value=config.get("ollama_model", DEFAULT_OLLAMA_MODEL)
    )
    tk.Entry(
        ollama_frame, textvariable=ollama_model_var, font=("Courier", 11), width=42
    ).pack(anchor=tk.W, pady=(2, 0))

    tab2 = tk.Frame(notebook, bg="#ecf0f1")
    notebook.add(tab2, text="🎵 Musik-Pfade")

    tk.Label(
        tab2, text="Verwalte deine Musik-Ordner:", font=TITLE_FONT, bg="#ecf0f1"
    ).pack(anchor=tk.W, padx=15, pady=(15, 5))

    listbox_frame = tk.Frame(tab2, bg="white")
    listbox_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

    scrollbar = tk.Scrollbar(listbox_frame)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    paths_listbox = tk.Listbox(
        listbox_frame,
        font=("Courier", 10),
        yscrollcommand=scrollbar.set,
        bg="white",
        selectmode=tk.SINGLE,
    )
    paths_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.config(command=paths_listbox.yview)

    music_paths = list(config.get("music_paths", [DEFAULT_MUSIC_PATH]))
    for path in music_paths:
        paths_listbox.insert(tk.END, f"📁 {path}")

    button_frame = tk.Frame(tab2, bg="#ecf0f1")
    button_frame.pack(fill=tk.X, padx=15, pady=10)

    def add_path() -> None:
        folder = filedialog.askdirectory(title="Musikordner auswählen")
        if folder:
            expanded = os.path.abspath(os.path.expanduser(folder))
            if expanded not in music_paths:
                music_paths.append(expanded)
                paths_listbox.insert(tk.END, f"📁 {expanded}")
                log(f"Pfad hinzugefügt: {expanded}")

    def remove_path() -> None:
        selection = paths_listbox.curselection()
        if selection:
            idx = selection[0]
            path = music_paths.pop(idx)
            paths_listbox.delete(idx)
            log(f"Pfad entfernt: {path}")

    tk.Button(
        button_frame,
        text="➕ Pfad hinzufügen",
        command=add_path,
        font=BTN_FONT,
        bg="#27ae60",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=5)
    tk.Button(
        button_frame,
        text="➖ Pfad löschen",
        command=remove_path,
        font=BTN_FONT,
        bg="#e74c3c",
        fg="white",
        padx=10,
    ).pack(side=tk.LEFT, padx=5)

    # TAB 3 im Setup: Wakewords erstellen & importieren
    tab3 = tk.Frame(notebook, bg="#ecf0f1")
    notebook.add(tab3, text="🗣️ Wakewords")
    setup_wakewords = normalize_wakewords(config.get("wakewords"))
    build_wakeword_manager_tab(
        parent=tab3,
        wakewords=setup_wakewords,
        allow_export=False,
        title_font=TITLE_FONT,
        label_font=LABEL_FONT,
        btn_font=BTN_FONT,
    )

    footer_frame = tk.Frame(window, bg="#34495e")
    footer_frame.pack(fill=tk.X, side=tk.BOTTOM)

    def save_settings() -> None:
        global TTS_ENABLED, LOGGING_ENABLED
        new_config = {
            "debug_mode": False,
            "tts_enabled": bool(tts_var.get()),
            "logging_enabled": bool(logging_var.get()),
            "ollama_model": ollama_model_var.get().strip() or DEFAULT_OLLAMA_MODEL,
            "ollama_host": config.get("ollama_host", DEFAULT_OLLAMA_HOST),
            "music_paths": music_paths or [DEFAULT_MUSIC_PATH],
            "wakewords": normalize_wakewords(setup_wakewords),
            "custom_commands": dict(config.get("custom_commands", {})),
        }
        if save_config(new_config):
            TTS_ENABLED = new_config["tts_enabled"]
            LOGGING_ENABLED = new_config["logging_enabled"]
            setup_ollama()
            messagebox.showinfo("✓ Erfolg", "Setup abgeschlossen! Einstellungen gespeichert.")
            window.destroy()
        else:
            messagebox.showerror(
                "✗ Fehler", "Fehler beim Speichern der Einstellungen!"
            )

    tk.Button(
        footer_frame,
        text="💾 Setup abschließen",
        command=save_settings,
        font=("Arial", 12, "bold"),
        bg="#27ae60",
        fg="white",
        padx=20,
        pady=10,
    ).pack(pady=10)


# -------------------------------
# GUI-Helfer für Rezeptanzeige
# -------------------------------
def show_rezepte_gui() -> bool:
    """Zeigt ein GUI-Fenster zur Rezeptauswahl und Mengenangabe."""
    rezepte_list = get_rezepte()

    root_win = tk.Tk()
    root_win.title("Rezeptauswahl")
    root_win.geometry("400x300")
    root_win.attributes("-topmost", True)

    tk.Label(root_win, text="Wähle ein Rezept:", font=("Arial", 12, "bold")).pack(
        pady=10
    )

    listbox = tk.Listbox(root_win, font=("Arial", 11), height=6, width=40)
    for rezept in rezepte_list:
        listbox.insert(tk.END, rezept)
    listbox.pack(pady=10)

    def on_select() -> None:
        selection = listbox.curselection()
        if selection:
            rezept = listbox.get(selection[0])
            menge_str = simpledialog.askstring(
                "Menge eingeben",
                f"Menge für {rezept}:\n(Standard: 1)",
                parent=root_win,
            )

            if menge_str is not None:
                if not menge_str.strip():
                    menge_str = "1"

                if ist_zahl(menge_str):
                    rezept_data = get_rezept_zutaten(rezept, menge_str)
                    if not rezept_data:
                        messagebox.showerror(
                            "Fehler",
                            f"Rezept '{rezept}' konnte nicht geladen werden.",
                            parent=root_win,
                        )
                        return

                    result_text = format_rezept(rezept_data)

                    result_window = tk.Toplevel(root_win)
                    result_window.title(rezept)
                    result_window.geometry("600x500")

                    text_widget = tk.Text(
                        result_window, font=("Courier", 10), wrap=tk.WORD
                    )
                    text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
                    text_widget.insert(tk.END, result_text)
                    text_widget.config(state=tk.DISABLED)

                    scrollbar = tk.Scrollbar(text_widget)
                    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
                    text_widget.config(yscrollcommand=scrollbar.set)
                    scrollbar.config(command=text_widget.yview)

                    log(f"Rezept angezeigt: {rezept} (Menge: {menge_str})")
                else:
                    messagebox.showerror(
                        "Fehler", "Bitte geben Sie eine gültige Zahl ein.", parent=root_win
                    )
        else:
            messagebox.showwarning(
                "Hinweis", "Bitte wähle ein Rezept aus.", parent=root_win
            )

    tk.Button(
        root_win,
        text="Rezept anzeigen",
        font=("Arial", 11),
        command=on_select,
        bg="lightblue",
    ).pack(pady=10)

    root_win.mainloop()
    return True


def show_rezept_result_window(rezept_name: str, result_text: str):
    """Erstellt finales Rezept-Fenster im Main-Thread."""
    window = tk.Toplevel()
    window.title(rezept_name)
    window.attributes("-topmost", True)

    screen_width = window.winfo_screenwidth()
    screen_height = window.winfo_screenheight()
    window.geometry(f"{screen_width}x{screen_height}+0+0")

    text_widget = tk.Text(window, font=("Courier", 12), wrap=tk.WORD)
    text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    text_widget.insert(tk.END, result_text)
    text_widget.config(state=tk.DISABLED)

    scrollbar = tk.Scrollbar(text_widget)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    text_widget.config(yscrollcommand=scrollbar.set)
    scrollbar.config(command=text_widget.yview)

    close_btn = tk.Button(
        window,
        text="Klick zum Schließen",
        font=("Arial", 12, "bold"),
        command=window.destroy,
        bg="lightcoral",
        height=2,
    )
    close_btn.pack(fill=tk.X, padx=10, pady=10)

    log("Rezept-Fenster angezeigt")
    return window


def read_recipe_aloud(rezept_data: Optional[Dict[str, Any]]) -> None:
    """Liest ein Rezept laut vor."""
    log("DEBUG: read_recipe_aloud GESTARTET")
    if not rezept_data:
        log("Kein gültiges Rezept zum Vorlesen vorhanden.")
        return

    speak(f"Das Rezept für {rezept_data['name']}.")
    time.sleep(0.5)

    speak("Die Zutaten sind:")
    time.sleep(0.5)
    for zutat in rezept_data.get("zutaten", []):
        if shutdown_event.is_set():
            return
        speak(zutat)
        time.sleep(1.0)

    speak("Die Zubereitung:")
    time.sleep(0.5)
    for i, schritt in enumerate(rezept_data.get("zubereitung", []), 1):
        if shutdown_event.is_set():
            return
        speak(f"Schritt {i}: {schritt}")
        time.sleep(1.5)

    log("DEBUG: read_recipe_aloud BEENDET")


def recognize_short_speech(
    recognizer, duration_sec: int = 5, use_partial_fallback: bool = True
) -> str:
    """Nimmt Sprache für eine begrenzte Zeit auf und beendet `arecord` zuverlässig."""
    proc: Optional[subprocess.Popen] = None
    recognized = ""
    try:
        proc = subprocess.Popen(
            [
                "arecord",
                "-f",
                "S16_LE",
                "-r",
                "16000",
                "-c",
                "1",
                "-d",
                str(duration_sec),
                "-q",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        while not shutdown_event.is_set():
            if proc.stdout is None:
                break
            data = proc.stdout.read(4096)
            if not data:
                break
            if recognizer.AcceptWaveform(data):
                candidate = (
                    json.loads(recognizer.Result()).get("text", "").lower().strip()
                )
                if candidate and candidate != "[unk]":
                    recognized = candidate
                    log(f"Sprache erkannt: {recognized}")
                    break

        if not recognized and not shutdown_event.is_set():
            final_text = (
                json.loads(recognizer.FinalResult()).get("text", "").lower().strip()
            )
            if final_text and final_text != "[unk]":
                recognized = final_text
                log(f"Sprache (Final): {recognized}")
            elif use_partial_fallback:
                partial_text = (
                    json.loads(recognizer.PartialResult())
                    .get("partial", "")
                    .lower()
                    .strip()
                )
                if partial_text and partial_text != "[unk]":
                    recognized = partial_text
                    log(f"Sprache (Partial): {recognized}")
    except Exception as e:
        log(f"Fehler bei Spracherkennung: {e}")
    finally:
        stop_proc(proc)

    return recognized


def show_rezept_by_speech() -> bool:
    """Fragt per Sprache Rezept-Nummer und Menge ab und zeigt das Ergebnis in einer GUI an."""
    log("DEBUG: show_rezept_by_speech GESTARTET")
    rezepte_list = get_rezepte()
    if not rezepte_list:
        speak("Es sind keine Rezepte verfügbar.")
        return False

    zahlworte = {
        "null": "0",
        "noll": "0",
        "eins": "1",
        "one": "1",
        "ein": "1",
        "zwei": "2",
        "two": "2",
        "drei": "3",
        "three": "3",
        "vier": "4",
        "four": "4",
        "fünf": "5",
        "five": "5",
        "sechs": "6",
        "six": "6",
        "sieben": "7",
        "seven": "7",
        "acht": "8",
        "eight": "8",
        "neun": "9",
        "nine": "9",
        "zehn": "10",
        "ten": "10",
    }

    def extract_number(text: str) -> Optional[int]:
        for word in text.lower().strip().split():
            if word in zahlworte:
                return int(zahlworte[word])
            if ist_zahl(word):
                return int(float(word))
        return None

    speak("Welches Rezept möchtest du sehen?")
    time.sleep(0.2)
    for i, rezept in enumerate(rezepte_list, 1):
        if shutdown_event.is_set():
            return False
        speak(f"Nummer {i}: {rezept}")
        time.sleep(0.4)

    rezept_input = ""
    if DEBUG:
        while not shutdown_event.is_set():
            line = read_stdin_line("\nDEBUG > Rezept-Nummer eingeben: ", timeout=0.5)
            if line is not None:
                rezept_input = line.strip().lower()
                break
    else:
        if model_en is None:
            log("FEHLER: Spracherkennung nicht verfügbar. Bitte aktiviere DEBUG-Modus.")
            return False
        log("Sag die Rezept-Nummer:")
        rec_rezept = vosk.KaldiRecognizer(model_en, 16000)
        rezept_input = recognize_short_speech(rec_rezept, duration_sec=5)

    idx = extract_number(rezept_input)
    if idx is None or idx < 1 or idx > len(rezepte_list):
        log("Ungültige Rezeptnummer erkannt.")
        speak("Ich habe die Rezeptnummer nicht verstanden. Bitte versuche es erneut.")
        return False

    found_rezept = rezepte_list[idx - 1]
    log(f"Rezept ausgewählt: {found_rezept}")
    speak(f"Rezept {found_rezept} ausgewählt.")

    speak("Wie viele Portionen?")
    menge_input = ""
    if DEBUG:
        while not shutdown_event.is_set():
            line = read_stdin_line("DEBUG > Menge eingeben: ", timeout=0.5)
            if line is not None:
                menge_input = line.strip().lower()
                break
    else:
        if model_en is not None:
            log("Sag die Menge:")
            rec_menge = vosk.KaldiRecognizer(model_en, 16000)
            menge_input = recognize_short_speech(rec_menge, duration_sec=5)

    menge = "1"
    if menge_input and "ok" not in menge_input:
        num = extract_number(menge_input)
        if num is not None:
            menge = str(num)

    log(f"Menge: {menge}")
    speak(f"{menge} Portionen.")

    rezept_data = get_rezept_zutaten(found_rezept, menge)
    if not rezept_data:
        log(f"Rezeptdaten konnten nicht geladen werden: {found_rezept}")
        speak("Das Rezept konnte nicht geladen werden.")
        return False

    result_text = format_rezept(rezept_data)
    gui_queue.put(("show_rezept_result", found_rezept, result_text))

    speak("Möchtest du, dass ich das Rezept vorlese?")
    read_aloud_input = ""
    if DEBUG:
        while not shutdown_event.is_set():
            line = read_stdin_line("DEBUG > Vorlesen (ja/nein): ", timeout=0.5)
            if line is not None:
                read_aloud_input = line.strip().lower()
                break
    else:
        if model_en is not None:
            log("Sag 'ja' zum Vorlesen oder warte.")
            rec_read = vosk.KaldiRecognizer(model_en, 16000)
            read_aloud_input = recognize_short_speech(rec_read, duration_sec=4)

    if "ja" in read_aloud_input or "yes" in read_aloud_input:
        read_recipe_aloud(rezept_data)
    else:
        log("Rezept wird nicht vorgelesen.")
        speak("Okay.")

    log("DEBUG: show_rezept_by_speech BEENDET")
    return True


# -------------------------------
# Befehlsverarbeitung
# -------------------------------
def process_command(cmd_text: str) -> None:
    """Verarbeitet einen einzelnen Befehlstext."""
    global llm_mode_active

    if not cmd_text:
        return

    found = False

    if llm_mode_active:
        if "ki ende" in cmd_text or "ollama ende" in cmd_text:
            llm_mode_active = False
            log("Lokaler LLM-Modus beendet.")
            speak("Lokaler LLM-Modus beendet.")
            found = True
        else:
            log(f"Sende an lokales Ollama (Chat-Modus): {cmd_text}")
            llm_response = ask_ollama(cmd_text)
            speak(llm_response)
            found = True
    else:
        if "ki" in cmd_text or "ollama" in cmd_text:
            llm_mode_active = True
            log("Lokaler LLM-Modus aktiviert. Sag 'ki ende' zum Beenden.")
            speak("Lokaler LLM-Modus aktiviert.")
            found = True

        elif "stopp" in cmd_text or "stop" in cmd_text or "ende" in cmd_text:
            media_stopped = stop_media()
            stop_tts()
            if media_stopped:
                log("Medien und TTS gestoppt")
            else:
                log("TTS gestoppt")
            found = True

        elif "next" in cmd_text or "nächsten" in cmd_text or "nächster" in cmd_text:
            if stop_media():
                if current_playback_type == "music":
                    log("Spiele nächstes Lied")
                    play_random_music()
                elif current_playback_type == "podcast":
                    log("Spiele nächsten Podcast")
                    play_random_podcast()
                found = True

        elif "podcast" in cmd_text:
            if play_random_podcast():
                found = True

        elif any(
            k in cmd_text
            for k in [
                "musik",
                "musik spielen",
                "musik abspielen",
                "play music",
                "music",
                "play song",
            ]
        ):
            if play_random_music():
                found = True

        elif "zufälliges rezept" in cmd_text:
            log("Zufälliges Rezept wird vorgelesen")
            rezepte_list = get_rezepte()
            if not rezepte_list:
                speak("Es sind keine Rezepte verfügbar.")
                found = True
            else:
                random_rezept = random.choice(rezepte_list)
                log(f"Zufälliges Rezept ausgewählt: {random_rezept}")
                rezept_data = get_rezept_zutaten(random_rezept, "1")
                read_recipe_aloud(rezept_data)
                found = True

        elif "rezepte vorlesen" in cmd_text or "rezepte vortragen" in cmd_text:
            log("Rezeptauswahl per Sprache (nur vorlesen)")
            show_rezept_by_speech()
            found = True

        elif "rezepte" in cmd_text or "rezept" in cmd_text:
            log("Rezeptauswahl per Sprache")
            show_rezept_by_speech()
            found = True

        else:
            config = load_config()
            custom_commands = config.get("custom_commands", {})
            for trigger, command in custom_commands.items():
                if trigger in cmd_text:
                    log(f"Starte Custom-Befehl: {command}")
                    try:
                        start_program(command)
                        found = True
                        break
                    except Exception as e:
                        log(f"Fehler beim Ausführen des Custom-Befehls '{trigger}': {e}")
                        speak(f"Fehler bei der Ausführung von {trigger}")
                        found = True
                        break

            if not found:
                for key, command in befehle.items():
                    if key in cmd_text:
                        log(f"Starte: {command}")
                        start_program(command)
                        found = True
                        break

    if not found:
        log(f"Kein definierter Befehl erkannt für: '{cmd_text}'")


# -------------------------------
# Sprachassistent-Thread
# -------------------------------
def voice_assistant_loop() -> None:
    """Haupt-Loop des Sprachassistenten (läuft in eigenem Thread)."""
    global model_en, rec_en, llm_mode_active

    for _ in range(20):
        if shutdown_event.is_set():
            return
        time.sleep(0.1)

    try:
        print("Lade Vosk-Modell...")
        model_en = load_model("model_en")
        print("Erstelle KaldiRecognizer...")
        rec_en = vosk.KaldiRecognizer(model_en, 16000, build_wakeword_grammar())
        print("Vosk initialisiert erfolgreich")
    except Exception as e:
        print(f"Fehler beim Laden des Vosk-Modells: {e}")
        print("Der Sprachassistent läuft im DEBUG-Modus (nur Texteingabe).")
        import traceback

        traceback.print_exc()
        model_en = None
        rec_en = None

    active_wakewords = get_configured_wakewords()
    print(f"Sprachassistent gestartet – Wakewords: {', '.join(active_wakewords)}")

    while not shutdown_event.is_set():
        try:
            text = ""

            if DEBUG:
                try:
                    prompt = "DEBUG (LLM)> " if llm_mode_active else "DEBUG > "
                    line = read_stdin_line(prompt, timeout=0.5)
                    if line is None:
                        continue
                    text = line.strip().lower()
                    if not text:
                        continue
                    log(f"DEBUG INPUT: {text}")
                except EOFError:
                    print("\nEnd of input detected.")
                    shutdown_event.set()
                    break
                except KeyboardInterrupt:
                    print("\nBeendet.")
                    shutdown_event.set()
                    break

                if text == "/test":
                    log_filename_base = os.path.join(BASE_DIR, "test")
                    log_filename = f"{log_filename_base}.log"
                    counter = 1
                    while os.path.exists(log_filename):
                        log_filename = f"{log_filename_base}{counter}.log"
                        counter += 1

                    print(
                        f"Starte automatisierten Test. Ausgabe wird in "
                        f"'{os.path.basename(log_filename)}' gespeichert."
                    )

                    original_stdout = sys.stdout
                    original_stderr = sys.stderr
                    log_file_handle = open(log_filename, "w", encoding="utf-8")
                    sys.stdout = log_file_handle
                    sys.stderr = log_file_handle

                    try:
                        log("===== STARTE AUTOMATISIERTEN TEST =====")
                        original_llm_state = llm_mode_active
                        llm_mode_active = False

                        test_commands = [
                            "brave",
                            "musik",
                            "stopp",
                            "ki",
                            "erkläre kurz eine python liste",
                            "ki ende",
                        ]
                        for cmd in test_commands:
                            if shutdown_event.is_set():
                                break
                            log(f"\n>>> TESTE BEFEHL: {cmd}")
                            process_command(cmd)
                            time.sleep(2)

                        log("\n===== AUTOMATISIERTER TEST BEENDET =====")
                        llm_mode_active = original_llm_state
                    finally:
                        sys.stdout = original_stdout
                        sys.stderr = original_stderr
                        log_file_handle.close()
                        print(
                            f"Test beendet. Log-Datei "
                            f"'{os.path.basename(log_filename)}' wurde erstellt."
                        )
                    continue

                elif text == "/config":
                    log("Öffne Konfigurationsfenster...")
                    gui_queue.put(("open_config",))
                    continue

                elif text == "/delete":
                    log("===== LÖSCHE LOG-DATEIEN =====")
                    deleted_files = []
                    for f in os.listdir(BASE_DIR):
                        if f.startswith("test") and f.endswith(".log"):
                            try:
                                os.remove(os.path.join(BASE_DIR, f))
                                deleted_files.append(f)
                            except Exception as e:
                                log(f"Fehler beim Löschen von {f}: {e}")

                    if os.path.exists(LOG_FILE):
                        try:
                            os.remove(LOG_FILE)
                            deleted_files.append(os.path.basename(LOG_FILE))
                        except Exception as e:
                            log(
                                f"Fehler beim Löschen von "
                                f"{os.path.basename(LOG_FILE)}: {e}"
                            )

                    if deleted_files:
                        msg = (
                            f"Folgende Log-Dateien wurden gelöscht: "
                            f"{', '.join(deleted_files)}"
                        )
                    else:
                        msg = "Keine Log-Dateien zum Löschen gefunden."
                    log(msg)
                    speak(msg)
                    log("===== LÖSCHEN BEENDET =====")
                    continue

                elif text == "/help":
                    help_text = """
===== VERFÜGBARE BEFEHLE IM DEBUG-MODUS =====

[SPEZIAL-BEFEHLE]
/help          - Zeigt diese Hilfe
/test          - Führt automatisierten Test durch
/config        - Öffnet Konfigurationsfenster
/delete        - Löscht Log-Dateien

[MUSIK-BEFEHLE]
musik          - Spielt zufällige Musik ab
stopp/stop     - Stoppt Musik/TTS
next/nächsten  - Nächstes Lied

[REZEPT-BEFEHLE]
rezepte        - Rezeptauswahl mit Menge und Vorlesen

[LLM-BEFEHLE]
ki / ollama    - Aktiviert lokalen LLM-Chat-Modus
ki ende        - Beendet lokalen LLM-Chat-Modus
"""
                    print(help_text)
                    log(help_text)
                    continue

                process_command(text)

            else:
                if model_en is None or rec_en is None:
                    print(
                        "DEBUG: Spracherkennung nicht verfügbar. "
                        "Aktiviere DEBUG-Modus für Texteingabe."
                    )
                    time.sleep(1)
                    continue

                # Grammatik bei jedem Durchlauf frisch mit konfigurierten Wakewords abgleichen
                rec_en = vosk.KaldiRecognizer(model_en, 16000, build_wakeword_grammar())
                wakewords = get_configured_wakewords()

                proc_listen: Optional[subprocess.Popen] = None
                try:
                    proc_listen = subprocess.Popen(
                        [
                            "arecord",
                            "-f",
                            "S16_LE",
                            "-r",
                            "16000",
                            "-c",
                            "1",
                            "-d",
                            "2",
                            "-q",
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                    while not shutdown_event.is_set():
                        chunk = (
                            proc_listen.stdout.read(4096)
                            if proc_listen.stdout
                            else b""
                        )
                        if not chunk:
                            break
                        if rec_en.AcceptWaveform(chunk):
                            recognized_chunk = (
                                json.loads(rec_en.Result())
                                .get("text", "")
                                .lower()
                                .strip()
                            )
                            if recognized_chunk and recognized_chunk != "[unk]":
                                text = recognized_chunk
                                log("EN: " + text)
                                break

                    if not text and not shutdown_event.is_set():
                        final_chunk = (
                            json.loads(rec_en.FinalResult())
                            .get("text", "")
                            .lower()
                            .strip()
                        )
                        if final_chunk and final_chunk != "[unk]":
                            text = final_chunk
                            log("EN (Final): " + text)
                except Exception as e:
                    log(f"Fehler bei Audioaufnahme: {e}")
                    continue
                finally:
                    stop_proc(proc_listen)

                if shutdown_event.is_set():
                    break

                if text and ("stopp" in text or "stop" in text):
                    stop_media()
                    stop_tts()
                    continue

                wakeword_hit = next((ww for ww in wakewords if ww in text), None)
                if text and wakeword_hit:
                    cmd_text = ""
                    log(f"Wake Word '{wakeword_hit}' erkannt – warte auf Befehl...")

                    sound_file = os.path.join(BASE_DIR, "1.wav")
                    if os.path.exists(sound_file):
                        try:
                            play_sound_file(sound_file)
                        except Exception as e:
                            log(f"Fehler beim Abspielen des Sounds: {e}")

                    rec_cmd = vosk.KaldiRecognizer(
                        model_en, 16000, build_command_grammar()
                    )
                    proc_cmd: Optional[subprocess.Popen] = None
                    try:
                        proc_cmd = subprocess.Popen(
                            [
                                "arecord",
                                "-f",
                                "S16_LE",
                                "-r",
                                "16000",
                                "-c",
                                "1",
                                "-d",
                                "6",
                                "-q",
                            ],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,
                        )
                        while not shutdown_event.is_set():
                            chunk = (
                                proc_cmd.stdout.read(4096)
                                if proc_cmd.stdout
                                else b""
                            )
                            if not chunk:
                                break
                            if rec_cmd.AcceptWaveform(chunk):
                                candidate = (
                                    json.loads(rec_cmd.Result())
                                    .get("text", "")
                                    .lower()
                                    .strip()
                                )
                                if candidate and candidate != "[unk]":
                                    cmd_text = candidate
                                    log(f"Befehl erkannt: {cmd_text}")
                                    break

                        if not cmd_text and not shutdown_event.is_set():
                            final_cmd = (
                                json.loads(rec_cmd.FinalResult())
                                .get("text", "")
                                .lower()
                                .strip()
                            )
                            if final_cmd and final_cmd != "[unk]":
                                cmd_text = final_cmd
                                log(f"Befehl (Final): {cmd_text}")
                            else:
                                partial = (
                                    json.loads(rec_cmd.PartialResult())
                                    .get("partial", "")
                                    .lower()
                                    .strip()
                                )
                                if partial and partial != "[unk]":
                                    cmd_text = partial
                                    log(f"Befehl (Partial): {cmd_text}")
                    except Exception as e:
                        log(f"Fehler beim Befehl empfangen: {e}")
                    finally:
                        stop_proc(proc_cmd)

                    if not shutdown_event.is_set() and cmd_text:
                        process_command(cmd_text)

        except KeyboardInterrupt:
            print("\nSprachassistent beendet.")
            shutdown_event.set()
            break
        except Exception as e:
            print(f"Fehler in voice_assistant_loop: {e}")
            time.sleep(1)


# -------------------------------
# Main-Thread: Tkinter GUI-Manager
# -------------------------------
def main() -> None:
    """Main-Thread verwaltet Tkinter und verarbeitet GUI-Queue."""
    print("[MAIN] Initialisiere Tkinter...")
    try:
        root = tk.Tk()
        root.withdraw()
        root.protocol("WM_DELETE_WINDOW", lambda: None)
    except Exception as e:
        print(f"Fehler bei Tkinter-Initialisierung: {e}")
        return

    setup_done = False
    setup_scheduled = False

    def do_setup() -> None:
        nonlocal setup_done, setup_scheduled
        if not os.path.exists(CONFIG_FILE):
            print("[BOOT] config.json nicht gefunden - öffne Setup-Fenster...")
            try:
                show_initial_setup_window()
            except Exception as e:
                print(f"Fehler im Setup-Fenster: {e}")
                import traceback

                traceback.print_exc()
                save_config(get_default_config())
        setup_done = True
        setup_scheduled = False

    print("[MAIN] Starte Sprachassistent-Thread...")
    assistant_thread = threading.Thread(target=voice_assistant_loop, daemon=False)
    assistant_thread.start()

    print("[MAIN] Starte GUI-Queue-Verarbeitung...")

    def process_gui_queue() -> None:
        nonlocal setup_done, setup_scheduled
        if shutdown_event.is_set():
            try:
                root.quit()
                root.destroy()
            except Exception:
                pass
            return

        try:
            if not setup_done and not setup_scheduled:
                setup_scheduled = True
                print("[MAIN] Plane Setup für 1000ms...")
                root.after(1000, do_setup)
                root.after(100, process_gui_queue)
                return

            while not gui_queue.empty():
                task = gui_queue.get_nowait()
                kind = task[0]

                if kind == "show_rezept_result":
                    _, rezept_name, result_text = task
                    show_rezept_result_window(rezept_name, result_text)

                elif kind == "open_config":
                    show_config_window()

                elif kind == "close_window":
                    _, window = task
                    try:
                        window.destroy()
                    except Exception:
                        pass

        except queue.Empty:
            pass
        except Exception as e:
            print(f"Fehler in process_gui_queue: {e}")

        try:
            if not shutdown_event.is_set():
                root.after(100, process_gui_queue)
        except Exception:
            pass

    root.after(100, process_gui_queue)

    try:
        root.mainloop()
    except KeyboardInterrupt:
        print("\nProgramm beendet.")
    finally:
        shutdown_event.set()
        stop_tts()
        stop_media()
        if assistant_thread.is_alive():
            assistant_thread.join(timeout=2)
        try:
            root.destroy()
        except Exception:
            pass


if __name__ == "__main__":
    main()