import json
import os
import subprocess
from typing import Callable, Iterable, List, Optional

import vosk

from config_manager import BASE_DIR, get_configured_wakewords, log, shutdown_event, stop_proc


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


def build_command_grammar(
    builtin_triggers: Iterable[str], config_provider: Callable[[], dict]
) -> str:
    """Erstellt eine JSON-Grammatik aus bekannten Befehlen und Custom-Triggern."""
    cfg = config_provider()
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
    phrases.extend(builtin_triggers)
    custom_cmds = cfg.get("custom_commands") or {}
    if isinstance(custom_cmds, dict):
        phrases.extend(
            str(k).lower().strip() for k in custom_cmds.keys() if str(k).strip()
        )

    deduped: List[str] = []
    for p in phrases:
        cleaned = " ".join(p.lower().split())
        if cleaned and cleaned not in deduped:
            deduped.append(cleaned)
    deduped.append("[unk]")
    return json.dumps(deduped, ensure_ascii=False)


def recognize_short_speech(
    recognizer,
    duration_sec: int = 5,
    use_partial_fallback: bool = True,
    logging_enabled: bool = True,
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
                    log(f"Sprache erkannt: {recognized}", enabled=logging_enabled)
                    break

        if not recognized and not shutdown_event.is_set():
            final_text = (
                json.loads(recognizer.FinalResult()).get("text", "").lower().strip()
            )
            if final_text and final_text != "[unk]":
                recognized = final_text
                log(f"Sprache (Final): {recognized}", enabled=logging_enabled)
            elif use_partial_fallback:
                partial_text = (
                    json.loads(recognizer.PartialResult())
                    .get("partial", "")
                    .lower()
                    .strip()
                )
                if partial_text and partial_text != "[unk]":
                    recognized = partial_text
                    log(f"Sprache (Partial): {recognized}", enabled=logging_enabled)
    except Exception as e:
        log(f"Fehler bei Spracherkennung: {e}", enabled=logging_enabled)
    finally:
        stop_proc(proc)

    return recognized