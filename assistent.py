import json
import os
import queue
import random
import subprocess
import sys
import threading
import time
from typing import Any, Dict, Optional

import vosk

from audio_manager import (
    current_playback_type,
    play_random_music,
    play_random_podcast,
    play_sound_file,
    speak,
    stop_media,
    stop_tts,
)
from config_manager import (
    AGENT_FILE,
    BASE_DIR,
    CONFIG_FILE,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_OLLAMA_MODEL,
    LOG_FILE,
    get_configured_wakewords,
    get_default_config,
    load_agent_instructions,
    load_config,
    log,
    read_stdin_line,
    shutdown_event,
    stop_proc,
)
from gui_manager import (
    ActivityMonitorWindow,
    create_app_root,
    show_config_window,
    show_initial_setup_window,
    show_rezept_result_window,
    show_rezepte_gui,
)
from ollama_modul import OllamaModule, ask_ollama
from rezepte import format_rezept, get_rezept_zutaten, get_rezepte, ist_zahl
from vosk_speech import (
    build_command_grammar,
    build_wakeword_grammar,
    load_model,
    recognize_short_speech,
)

ollama_bot = OllamaModule(
    model=DEFAULT_OLLAMA_MODEL,
    host=DEFAULT_OLLAMA_HOST,
    agent_instructions_provider=lambda: load_agent_instructions(AGENT_FILE),
)


def setup_ollama() -> None:
    """Aktualisiert das Ollama-Modul anhand der Konfiguration, agent.md und Umgebungsvariablen."""
    load_agent_instructions(AGENT_FILE)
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
    ollama_bot.configure(
        model=model,
        host=host,
        agent_instructions_provider=lambda: load_agent_instructions(AGENT_FILE),
    )
    print(f"Ollama konfiguriert: Host={host}, Modell={model}, Agent={AGENT_FILE}")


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


gui_queue: "queue.Queue[Any]" = queue.Queue()
model_en = None
rec_en = None
llm_mode_active = False

befehle = {
    "brave": "brave-browser",
    "terminal": "gnome-terminal",
    "nautilus": "nautilus",
    "discord": "discord",
}


def report_status(
    badge: str,
    activity: str,
    detail: str = "",
    phase: Optional[str] = None,
    record_step: bool = True,
    write_log: bool = True,
) -> None:
    """Aktualisiert die Status-GUI und schreibt optional ins Log."""
    if write_log:
        log_msg = f"{badge}: {activity}" + (f" ({detail})" if detail else "")
        log(log_msg, enabled=LOGGING_ENABLED)
    gui_queue.put(
        ("status_update", badge, activity, detail, phase, record_step)
    )


def report_response(response_text: str) -> None:
    """Zeigt die letzte Antwort/Ausgabe in der Status-GUI an."""
    if response_text:
        gui_queue.put(("response_update", response_text))


def reload_config() -> None:
    """Lädt die Konfiguration und agent.md neu."""
    global DEBUG, TTS_ENABLED, LOGGING_ENABLED
    config = load_config()
    DEBUG = bool(config.get("debug_mode", False))
    TTS_ENABLED = bool(config.get("tts_enabled", True))
    LOGGING_ENABLED = bool(config.get("logging_enabled", True))
    setup_ollama()
    report_status(
        badge="Konfiguration",
        activity="Einstellungen & agent.md aktualisiert",
        detail=f"Modell: {ollama_bot.model} | TTS: {'An' if TTS_ENABLED else 'Aus'}",
        phase="Agent / Aktion",
    )


def start_program(cmd: str) -> bool:
    """Startet ein Programm sicher mit Shell-Command."""
    if not cmd or not isinstance(cmd, str):
        log(f"Ungültiger Befehl: {cmd}", enabled=LOGGING_ENABLED)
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
        log(f"Programm gestartet: {cmd}", enabled=LOGGING_ENABLED)
        return True
    except Exception as e:
        log(f"Fehler beim Starten von '{cmd}': {e}", enabled=LOGGING_ENABLED)
        return False


def read_recipe_aloud(rezept_data: Optional[Dict[str, Any]]) -> None:
    """Liest ein Rezept laut vor."""
    rezept_name = rezept_data.get("name", "") if rezept_data else ""
    report_status(
        badge="Ausgabe",
        activity=f"Lese Rezept vor: {rezept_name}",
        detail="Sprachausgabe läuft...",
        phase="Ausgabe",
    )
    if not rezept_data:
        log("Kein gültiges Rezept zum Vorlesen vorhanden.", enabled=LOGGING_ENABLED)
        return

    speak(
        f"Das Rezept für {rezept_data['name']}.",
        tts_enabled=TTS_ENABLED,
        logging_enabled=LOGGING_ENABLED,
    )
    time.sleep(0.5)

    speak(
        "Die Zutaten sind:",
        tts_enabled=TTS_ENABLED,
        logging_enabled=LOGGING_ENABLED,
    )
    time.sleep(0.5)
    for zutat in rezept_data.get("zutaten", []):
        if shutdown_event.is_set():
            return
        speak(zutat, tts_enabled=TTS_ENABLED, logging_enabled=LOGGING_ENABLED)
        time.sleep(1.0)

    speak(
        "Die Zubereitung:",
        tts_enabled=TTS_ENABLED,
        logging_enabled=LOGGING_ENABLED,
    )
    time.sleep(0.5)
    for i, schritt in enumerate(rezept_data.get("zubereitung", []), 1):
        if shutdown_event.is_set():
            return
        speak(
            f"Schritt {i}: {schritt}",
            tts_enabled=TTS_ENABLED,
            logging_enabled=LOGGING_ENABLED,
        )
        time.sleep(1.5)

    report_status(
        badge="Bereit",
        activity="Rezeptvorlesen abgeschlossen",
        detail="Warte auf nächsten Befehl...",
        phase="Lauschen",
    )


def show_rezept_by_speech() -> bool:
    """Fragt per Sprache Rezept-Nummer und Menge ab und zeigt das Ergebnis in einer GUI an."""
    report_status(
        badge="Rezepte",
        activity="Rezeptauswahl gestartet",
        detail="Warte auf Rezeptnummer...",
        phase="Verstehen",
    )
    rezepte_list = get_rezepte()
    if not rezepte_list:
        speak(
            "Es sind keine Rezepte verfügbar.",
            tts_enabled=TTS_ENABLED,
            logging_enabled=LOGGING_ENABLED,
        )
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

    speak(
        "Welches Rezept möchtest du sehen?",
        tts_enabled=TTS_ENABLED,
        logging_enabled=LOGGING_ENABLED,
    )
    time.sleep(0.2)
    for i, rezept in enumerate(rezepte_list, 1):
        if shutdown_event.is_set():
            return False
        speak(
            f"Nummer {i}: {rezept}",
            tts_enabled=TTS_ENABLED,
            logging_enabled=LOGGING_ENABLED,
        )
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
            log(
                "FEHLER: Spracherkennung nicht verfügbar. Bitte aktiviere DEBUG-Modus.",
                enabled=LOGGING_ENABLED,
            )
            return False
        log("Sag die Rezept-Nummer:", enabled=LOGGING_ENABLED)
        rec_rezept = vosk.KaldiRecognizer(model_en, 16000)
        rezept_input = recognize_short_speech(
            rec_rezept, duration_sec=5, logging_enabled=LOGGING_ENABLED
        )

    idx = extract_number(rezept_input)
    if idx is None or idx < 1 or idx > len(rezepte_list):
        log("Ungültige Rezeptnummer erkannt.", enabled=LOGGING_ENABLED)
        speak(
            "Ich habe die Rezeptnummer nicht verstanden. Bitte versuche es erneut.",
            tts_enabled=TTS_ENABLED,
            logging_enabled=LOGGING_ENABLED,
        )
        return False

    found_rezept = rezepte_list[idx - 1]
    report_status(
        badge="Rezepte",
        activity=f"Rezept '{found_rezept}' gewählt",
        detail="Frage Portionenzahl ab...",
        phase="Verstehen",
    )
    speak(
        f"Rezept {found_rezept} ausgewählt.",
        tts_enabled=TTS_ENABLED,
        logging_enabled=LOGGING_ENABLED,
    )

    speak(
        "Wie viele Portionen?",
        tts_enabled=TTS_ENABLED,
        logging_enabled=LOGGING_ENABLED,
    )
    menge_input = ""
    if DEBUG:
        while not shutdown_event.is_set():
            line = read_stdin_line("DEBUG > Menge eingeben: ", timeout=0.5)
            if line is not None:
                menge_input = line.strip().lower()
                break
    else:
        if model_en is not None:
            log("Sag die Menge:", enabled=LOGGING_ENABLED)
            rec_menge = vosk.KaldiRecognizer(model_en, 16000)
            menge_input = recognize_short_speech(
                rec_menge, duration_sec=5, logging_enabled=LOGGING_ENABLED
            )

    menge = "1"
    if menge_input and "ok" not in menge_input:
        num = extract_number(menge_input)
        if num is not None:
            menge = str(num)

    log(f"Menge: {menge}", enabled=LOGGING_ENABLED)
    speak(
        f"{menge} Portionen.",
        tts_enabled=TTS_ENABLED,
        logging_enabled=LOGGING_ENABLED,
    )

    rezept_data = get_rezept_zutaten(found_rezept, menge)
    if not rezept_data:
        log(
            f"Rezeptdaten konnten nicht geladen werden: {found_rezept}",
            enabled=LOGGING_ENABLED,
        )
        speak(
            "Das Rezept konnte nicht geladen werden.",
            tts_enabled=TTS_ENABLED,
            logging_enabled=LOGGING_ENABLED,
        )
        return False

    result_text = format_rezept(rezept_data)
    report_response(result_text)
    gui_queue.put(("show_rezept_result", found_rezept, result_text))

    speak(
        "Möchtest du, dass ich das Rezept vorlese?",
        tts_enabled=TTS_ENABLED,
        logging_enabled=LOGGING_ENABLED,
    )
    read_aloud_input = ""
    if DEBUG:
        while not shutdown_event.is_set():
            line = read_stdin_line("DEBUG > Vorlesen (ja/nein): ", timeout=0.5)
            if line is not None:
                read_aloud_input = line.strip().lower()
                break
    else:
        if model_en is not None:
            log("Sag 'ja' zum Vorlesen oder warte.", enabled=LOGGING_ENABLED)
            rec_read = vosk.KaldiRecognizer(model_en, 16000)
            read_aloud_input = recognize_short_speech(
                rec_read, duration_sec=4, logging_enabled=LOGGING_ENABLED
            )

    if "ja" in read_aloud_input or "yes" in read_aloud_input:
        read_recipe_aloud(rezept_data)
    else:
        log("Rezept wird nicht vorgelesen.", enabled=LOGGING_ENABLED)
        speak("Okay.", tts_enabled=TTS_ENABLED, logging_enabled=LOGGING_ENABLED)

    report_status(
        badge="Bereit",
        activity="Rezeptanzeige abgeschlossen",
        detail="Warte auf nächsten Befehl...",
        phase="Lauschen",
    )
    return True


def process_command(cmd_text: str) -> None:
    """Verarbeitet einen einzelnen Befehlstext."""
    global llm_mode_active

    if not cmd_text:
        return

    report_status(
        badge="Eingabe",
        activity=f"Verarbeite: '{cmd_text}'",
        detail="Prüfe Befehle und Agent-Modus...",
        phase="Verstehen",
    )

    found = False

    if llm_mode_active:
        if "ki ende" in cmd_text or "ollama ende" in cmd_text:
            llm_mode_active = False
            msg = "Lokaler AI-Agent beendet."
            report_response(msg)
            report_status(
                badge="Bereit",
                activity=msg,
                detail="Zurück im Standardmodus",
                phase="Ausgabe",
            )
            speak(
                msg,
                tts_enabled=TTS_ENABLED,
                logging_enabled=LOGGING_ENABLED,
            )
            found = True
        else:
            load_agent_instructions(AGENT_FILE)
            report_status(
                badge="AI-Agent",
                activity=f"Denkt mit {ollama_bot.model}...",
                detail=f"Regeln aus {os.path.basename(AGENT_FILE)} aktiv | Frage: {cmd_text}",
                phase="Agent / Aktion",
            )
            llm_response = ask_ollama(
                ollama_bot, cmd_text, logging_enabled=LOGGING_ENABLED
            )
            report_response(llm_response)
            report_status(
                badge="Ausgabe",
                activity="Antwort vom AI-Agenten erhalten",
                detail="Sprachausgabe & Anzeige aktiv",
                phase="Ausgabe",
            )
            speak(
                llm_response,
                tts_enabled=TTS_ENABLED,
                logging_enabled=LOGGING_ENABLED,
            )
            report_status(
                badge="AI-Agent",
                activity="Bereit für nächste Frage",
                detail=f"Modell: {ollama_bot.model} ('ki ende' zum Beenden)",
                phase="Lauschen",
            )
            found = True
    else:
        if "ki" in cmd_text or "ollama" in cmd_text:
            load_agent_instructions(AGENT_FILE)
            llm_mode_active = True
            msg = f"AI-Agent ({ollama_bot.model}) mit {os.path.basename(AGENT_FILE)} aktiviert."
            report_response(msg)
            report_status(
                badge="AI-Agent",
                activity="AI-Agent aktiviert",
                detail=f"Modell: {ollama_bot.model} | Anweisungen aus {os.path.basename(AGENT_FILE)}",
                phase="Agent / Aktion",
            )
            speak(
                "Lokaler AI-Agent aktiviert.",
                tts_enabled=TTS_ENABLED,
                logging_enabled=LOGGING_ENABLED,
            )
            found = True

        elif "stopp" in cmd_text or "stop" in cmd_text or "ende" in cmd_text:
            media_stopped = stop_media(logging_enabled=LOGGING_ENABLED)
            stop_tts(logging_enabled=LOGGING_ENABLED)
            report_status(
                badge="Gestoppt",
                activity="Medien & Sprachausgabe gestoppt"
                if media_stopped
                else "Sprachausgabe gestoppt",
                detail="Wiedergabe beendet",
                phase="Ausgabe",
            )
            found = True

        elif "next" in cmd_text or "nächsten" in cmd_text or "nächster" in cmd_text:
            if stop_media(logging_enabled=LOGGING_ENABLED):
                if current_playback_type == "music":
                    report_status(
                        badge="Musik",
                        activity="Wechsle auf nächsten Titel",
                        detail="Zufällige Auswahl",
                        phase="Agent / Aktion",
                    )
                    play_random_music(load_config, logging_enabled=LOGGING_ENABLED)
                elif current_playback_type == "podcast":
                    report_status(
                        badge="Podcast",
                        activity="Wechsle auf nächste Folge",
                        detail="Zufällige Auswahl",
                        phase="Agent / Aktion",
                    )
                    play_random_podcast(logging_enabled=LOGGING_ENABLED)
                found = True

        elif "podcast" in cmd_text:
            report_status(
                badge="Podcast",
                activity="Starte zufälligen Podcast",
                detail="Lade Audiodatei...",
                phase="Agent / Aktion",
            )
            if play_random_podcast(logging_enabled=LOGGING_ENABLED):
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
            report_status(
                badge="Musik",
                activity="Starte zufällige Musik",
                detail="Lade Audiodatei...",
                phase="Agent / Aktion",
            )
            if play_random_music(load_config, logging_enabled=LOGGING_ENABLED):
                found = True

        elif "zufälliges rezept" in cmd_text:
            report_status(
                badge="Rezepte",
                activity="Wähle zufälliges Rezept",
                detail="Vorlesen gestartet",
                phase="Agent / Aktion",
            )
            rezepte_list = get_rezepte()
            if not rezepte_list:
                speak(
                    "Es sind keine Rezepte verfügbar.",
                    tts_enabled=TTS_ENABLED,
                    logging_enabled=LOGGING_ENABLED,
                )
                found = True
            else:
                random_rezept = random.choice(rezepte_list)
                log(
                    f"Zufälliges Rezept ausgewählt: {random_rezept}",
                    enabled=LOGGING_ENABLED,
                )
                rezept_data = get_rezept_zutaten(random_rezept, "1")
                read_recipe_aloud(rezept_data)
                found = True

        elif "rezepte vorlesen" in cmd_text or "rezepte vortragen" in cmd_text:
            log("Rezeptauswahl per Sprache (nur vorlesen)", enabled=LOGGING_ENABLED)
            show_rezept_by_speech()
            found = True

        elif "rezepte" in cmd_text or "rezept" in cmd_text:
            log("Rezeptauswahl per Sprache", enabled=LOGGING_ENABLED)
            show_rezept_by_speech()
            found = True

        else:
            config = load_config()
            custom_commands = config.get("custom_commands", {})
            for trigger, command in custom_commands.items():
                if trigger in cmd_text:
                    report_status(
                        badge="Programm",
                        activity=f"Starte '{command}'",
                        detail=f"Custom-Trigger: {trigger}",
                        phase="Agent / Aktion",
                    )
                    try:
                        start_program(command)
                        found = True
                        break
                    except Exception as e:
                        log(
                            f"Fehler beim Ausführen des Custom-Befehls '{trigger}': {e}",
                            enabled=LOGGING_ENABLED,
                        )
                        speak(
                            f"Fehler bei der Ausführung von {trigger}",
                            tts_enabled=TTS_ENABLED,
                            logging_enabled=LOGGING_ENABLED,
                        )
                        found = True
                        break

            if not found:
                for key, command in befehle.items():
                    if key in cmd_text:
                        report_status(
                            badge="Programm",
                            activity=f"Starte {command}",
                            detail=f"Trigger: {key}",
                            phase="Agent / Aktion",
                        )
                        start_program(command)
                        found = True
                        break

    if not found:
        report_status(
            badge="Unbekannt",
            activity=f"Kein Befehl für '{cmd_text}'",
            detail="Keine Aktion ausgelöst",
            phase="Ausgabe",
        )


def voice_assistant_loop() -> None:
    """Haupt-Loop des Sprachassistenten (läuft in eigenem Thread)."""
    global model_en, rec_en, llm_mode_active

    report_status(
        badge="Start",
        activity="Initialisiere Assistent & agent.md...",
        detail="Lade Konfiguration...",
        phase="Agent / Aktion",
    )
    load_agent_instructions(AGENT_FILE)

    for _ in range(20):
        if shutdown_event.is_set():
            return
        time.sleep(0.1)

    try:
        report_status(
            badge="Spracherkennung",
            activity="Lade Vosk-Sprachmodell...",
            detail="models/model_en",
            phase="Verstehen",
        )
        model_en = load_model("model_en")
        rec_en = vosk.KaldiRecognizer(model_en, 16000, build_wakeword_grammar())
        report_status(
            badge="Spracherkennung",
            activity="Sprachmodell geladen",
            detail="Bereit für Erkennung",
            phase="Lauschen",
        )
    except Exception as e:
        print(f"Fehler beim Laden des Vosk-Modells: {e}")
        print("Der Sprachassistent läuft im DEBUG-Modus (nur Texteingabe).")
        import traceback

        traceback.print_exc()
        model_en = None
        rec_en = None
        report_status(
            badge="Textmodus",
            activity="Kein Vosk-Modell aktiv",
            detail="Läuft über Text-/DEBUG-Eingabe",
            phase="Lauschen",
        )

    active_wakewords = get_configured_wakewords()
    report_status(
        badge="Aktiv",
        activity="Assistent betriebsbereit",
        detail=f"Wakewords: {', '.join(active_wakewords)} | Agent: {os.path.basename(AGENT_FILE)}",
        phase="Lauschen",
    )
    prompt_printed = False

    while not shutdown_event.is_set():
        try:
            text = ""

            if DEBUG:
                try:
                    if not prompt_printed:
                        prompt = "DEBUG (LLM)> " if llm_mode_active else "DEBUG > "
                        sys.stdout.write(prompt)
                        sys.stdout.flush()
                        prompt_printed = True

                    line = read_stdin_line("", timeout=0.5)
                    if line is None:
                        continue

                    prompt_printed = False
                    text = line.strip().lower()
                    if not text:
                        continue
                    log(f"DEBUG INPUT: {text}", enabled=LOGGING_ENABLED)
                except EOFError:
                    print("\nEnd of input detected.")
                    shutdown_event.set()
                    break
                except KeyboardInterrupt:
                    print("\nBeendet.")
                    shutdown_event.set()
                    break

                if text == "/status":
                    gui_queue.put(("open_status",))
                    report_status(
                        badge="GUI",
                        activity="Statusfenster in den Vordergrund geholt",
                        phase="Ausgabe",
                    )
                    continue

                elif text == "/test":
                    log_filename_base = os.path.join(BASE_DIR, "test")
                    log_filename = f"{log_filename_base}.log"
                    counter = 1
                    while os.path.exists(log_filename):
                        log_filename = f"{log_filename_base}{counter}.log"
                        counter += 1

                    report_status(
                        badge="Testlauf",
                        activity="Führe automatisierten Test aus",
                        detail=f"Protokoll: {os.path.basename(log_filename)}",
                        phase="Agent / Aktion",
                    )

                    original_stdout = sys.stdout
                    original_stderr = sys.stderr
                    log_file_handle = open(log_filename, "w", encoding="utf-8")
                    sys.stdout = log_file_handle
                    sys.stderr = log_file_handle

                    try:
                        log("===== STARTE AUTOMATISIERTEN TEST =====", enabled=True)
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
                            log(f"\n>>> TESTE BEFEHL: {cmd}", enabled=True)
                            process_command(cmd)
                            time.sleep(2)

                        log("\n===== AUTOMATISIERTER TEST BEENDET =====", enabled=True)
                        llm_mode_active = original_llm_state
                    finally:
                        sys.stdout = original_stdout
                        sys.stderr = original_stderr
                        log_file_handle.close()
                        report_status(
                            badge="Test fertig",
                            activity="Automatisierter Test abgeschlossen",
                            detail=f"Gespeichert in {os.path.basename(log_filename)}",
                            phase="Ausgabe",
                        )
                    continue

                elif text == "/config":
                    report_status(
                        badge="GUI",
                        activity="Öffne Konfigurationsfenster",
                        phase="Agent / Aktion",
                    )
                    gui_queue.put(("open_config",))
                    continue

                elif text == "/delete":
                    report_status(
                        badge="Bereinigung",
                        activity="Lösche Log-Dateien",
                        phase="Agent / Aktion",
                    )
                    deleted_files = []
                    for f in os.listdir(BASE_DIR):
                        if f.startswith("test") and f.endswith(".log"):
                            try:
                                os.remove(os.path.join(BASE_DIR, f))
                                deleted_files.append(f)
                            except Exception as e:
                                log(
                                    f"Fehler beim Löschen von {f}: {e}",
                                    enabled=LOGGING_ENABLED,
                                )

                    if os.path.exists(LOG_FILE):
                        try:
                            os.remove(LOG_FILE)
                            deleted_files.append(os.path.basename(LOG_FILE))
                        except Exception as e:
                            log(
                                f"Fehler beim Löschen von "
                                f"{os.path.basename(LOG_FILE)}: {e}",
                                enabled=LOGGING_ENABLED,
                            )

                    if deleted_files:
                        msg = (
                            f"Folgende Log-Dateien wurden gelöscht: "
                            f"{', '.join(deleted_files)}"
                        )
                    else:
                        msg = "Keine Log-Dateien zum Löschen gefunden."
                    log(msg, enabled=LOGGING_ENABLED)
                    report_response(msg)
                    speak(
                        msg,
                        tts_enabled=TTS_ENABLED,
                        logging_enabled=LOGGING_ENABLED,
                    )
                    report_status(
                        badge="Bereit",
                        activity="Bereinigung abgeschlossen",
                        detail=msg,
                        phase="Lauschen",
                    )
                    continue

                elif text == "/help":
                    help_text = """
===== VERFÜGBARE BEFEHLE IM DEBUG-MODUS =====

[SPEZIAL-BEFEHLE]
/help          - Zeigt diese Hilfe
/status        - Holt das Statusfenster nach vorne
/test          - Führt automatisierten Test durch
/config        - Öffnet Konfigurationsfenster (inkl. agent.md)
/delete        - Löscht Log-Dateien

[MUSIK-BEFEHLE]
musik          - Spielt zufällige Musik ab
stopp/stop     - Stoppt Musik/TTS
next/nächsten  - Nächstes Lied

[REZEPT-BEFEHLE]
rezepte        - Rezeptauswahl mit Menge und Vorlesen

[AI-AGENT-BEFEHLE]
ki / ollama    - Aktiviert AI-Agent mit agent.md
ki ende        - Beendet AI-Agent-Modus
"""
                    print(help_text)
                    log(help_text, enabled=LOGGING_ENABLED)
                    continue

                process_command(text)

            else:
                prompt_printed = False
                if model_en is None or rec_en is None:
                    report_status(
                        badge="Warte",
                        activity="Spracherkennung nicht aktiv",
                        detail="Aktiviere DEBUG-Modus oder prüfe Vosk-Modell",
                        phase="Lauschen",
                        record_step=False,
                        write_log=False,
                    )
                    time.sleep(1)
                    continue

                rec_en = vosk.KaldiRecognizer(model_en, 16000, build_wakeword_grammar())
                wakewords = get_configured_wakewords()
                report_status(
                    badge="Lausche",
                    activity="Warte auf Wakeword...",
                    detail=f"Aktiv: {', '.join(wakewords)}",
                    phase="Lauschen",
                    record_step=False,
                    write_log=False,
                )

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
                                log("EN: " + text, enabled=LOGGING_ENABLED)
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
                            log("EN (Final): " + text, enabled=LOGGING_ENABLED)
                except Exception as e:
                    log(f"Fehler bei Audioaufnahme: {e}", enabled=LOGGING_ENABLED)
                    continue
                finally:
                    stop_proc(proc_listen)

                if shutdown_event.is_set():
                    break

                if text and ("stopp" in text or "stop" in text):
                    stop_media(logging_enabled=LOGGING_ENABLED)
                    stop_tts(logging_enabled=LOGGING_ENABLED)
                    report_status(
                        badge="Gestoppt",
                        activity="Wiedergabe/TTS gestoppt",
                        phase="Ausgabe",
                    )
                    continue

                wakeword_hit = next((ww for ww in wakewords if ww in text), None)
                if text and wakeword_hit:
                    cmd_text = ""
                    report_status(
                        badge="Wakeword",
                        activity=f"Wakeword '{wakeword_hit}' erkannt",
                        detail="Höre auf Befehl (bis zu 6s)...",
                        phase="Verstehen",
                    )

                    sound_file = os.path.join(BASE_DIR, "1.wav")
                    if os.path.exists(sound_file):
                        try:
                            play_sound_file(sound_file)
                        except Exception as e:
                            log(
                                f"Fehler beim Abspielen des Sounds: {e}",
                                enabled=LOGGING_ENABLED,
                            )

                    rec_cmd = vosk.KaldiRecognizer(
                        model_en,
                        16000,
                        build_command_grammar(befehle.keys(), load_config),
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
                                    log(
                                        f"Befehl erkannt: {cmd_text}",
                                        enabled=LOGGING_ENABLED,
                                    )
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
                                log(
                                    f"Befehl (Final): {cmd_text}",
                                    enabled=LOGGING_ENABLED,
                                )
                            else:
                                partial = (
                                    json.loads(rec_cmd.PartialResult())
                                    .get("partial", "")
                                    .lower()
                                    .strip()
                                )
                                if partial and partial != "[unk]":
                                    cmd_text = partial
                                    log(
                                        f"Befehl (Partial): {cmd_text}",
                                        enabled=LOGGING_ENABLED,
                                    )
                    except Exception as e:
                        log(
                            f"Fehler beim Befehl empfangen: {e}",
                            enabled=LOGGING_ENABLED,
                        )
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


def main() -> None:
    """Main-Thread verwaltet GUI und verarbeitet GUI-Queue."""
    print("[MAIN] Initialisiere GUI...")
    try:
        root = create_app_root()
        root.withdraw()
        root.protocol("WM_DELETE_WINDOW", lambda: None)
    except Exception as e:
        print(f"Fehler bei GUI-Initialisierung: {e}")
        return

    activity_win = ActivityMonitorWindow(
        parent=root,
        on_open_config=lambda: gui_queue.put(("open_config",)),
        on_open_rezepte=lambda: gui_queue.put(("open_rezepte",)),
        on_stop_all=lambda: (
            stop_media(logging_enabled=LOGGING_ENABLED),
            stop_tts(logging_enabled=LOGGING_ENABLED),
            gui_queue.put(
                (
                    "status_update",
                    "Gestoppt",
                    "Manueller Stopp ausgelöst",
                    "Wiedergabe beendet",
                    "Ausgabe",
                    True,
                )
            ),
        ),
    )

    setup_done = False
    setup_scheduled = False

    def do_setup() -> None:
        nonlocal setup_done, setup_scheduled
        if not os.path.exists(CONFIG_FILE):
            print("[BOOT] config.json nicht gefunden - öffne Setup-Fenster...")
            try:
                show_initial_setup_window(on_saved=reload_config)
            except Exception as e:
                print(f"Fehler im Setup-Fenster: {e}")
                import traceback

                traceback.print_exc()
                save_config(get_default_config(), logging_enabled=LOGGING_ENABLED)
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

                if kind == "status_update":
                    _, badge, activity, detail, phase, record_step = task
                    activity_win.set_state(
                        badge=badge,
                        activity=activity,
                        detail=detail,
                        phase=phase,
                        record_step=record_step,
                    )

                elif kind == "response_update":
                    _, resp_text = task
                    activity_win.set_last_response(resp_text)

                elif kind == "open_status":
                    activity_win.show()

                elif kind == "show_rezept_result":
                    _, rezept_name, result_text = task
                    show_rezept_result_window(
                        rezept_name, result_text, logging_enabled=LOGGING_ENABLED
                    )

                elif kind == "open_rezepte":
                    show_rezepte_gui(logging_enabled=LOGGING_ENABLED)

                elif kind == "open_config":
                    show_config_window(on_saved=reload_config)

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
        stop_tts(logging_enabled=LOGGING_ENABLED)
        stop_media(logging_enabled=LOGGING_ENABLED)
        if assistant_thread.is_alive():
            assistant_thread.join(timeout=2)
        try:
            root.destroy()
        except Exception:
            pass


if __name__ == "__main__":
    main()