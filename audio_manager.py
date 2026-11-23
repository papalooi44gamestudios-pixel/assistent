import os
import random
import shutil
import subprocess
import threading
import time
from typing import Callable, List, Optional

from gtts import gTTS

from config_manager import (
    BASE_DIR,
    DEFAULT_MUSIC_PATH,
    FALLBACK_MUSIC_PATH,
    PODCAST_DIR,
    log,
    shutdown_event,
    stop_proc,
)

tts_stop = threading.Event()
tts_thread: Optional[threading.Thread] = None
_tts_lock = threading.Lock()
_active_tts_proc: Optional[subprocess.Popen] = None

current_music_proc: Optional[subprocess.Popen] = None
current_playback_type: Optional[str] = None  # 'music' oder 'podcast'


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
            if shutdown_event.is_set() or (
                stop_event is not None and stop_event.is_set()
            ):
                stop_proc(proc)
                return False
            time.sleep(0.05)

        return proc.returncode == 0
    finally:
        if track_tts:
            _set_active_tts_proc(None)
        stop_proc(proc)


def speak(
    text: str, tts_enabled: bool = True, logging_enabled: bool = True
) -> None:
    """Wandelt Text in Sprache um und spielt sie ab (kann mit 'stopp' unterbrochen werden)."""
    global tts_thread
    if not text or not tts_enabled or shutdown_event.is_set():
        return

    if tts_thread and tts_thread.is_alive():
        tts_thread.join(timeout=30)

    def play_audio() -> None:
        temp_file = os.path.join(BASE_DIR, "response.mp3")
        try:
            log(f"Spreche: {text}", enabled=logging_enabled)
            tts = gTTS(text=text, lang="de")
            tts.save(temp_file)

            if not tts_stop.is_set() and not shutdown_event.is_set():
                play_sound_file(temp_file, stop_event=tts_stop, track_tts=True)
        except Exception as e:
            log(f"Fehler bei der Sprachausgabe: {e}", enabled=logging_enabled)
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


def stop_tts(logging_enabled: bool = True) -> None:
    """Stoppt die aktuelle TTS-Wiedergabe sofort."""
    global tts_thread
    tts_stop.set()
    _terminate_active_tts_proc()
    log("TTS gestoppt", enabled=logging_enabled)
    if tts_thread and tts_thread.is_alive():
        tts_thread.join(timeout=1)
    tts_stop.clear()


def get_configured_music_paths(
    config_provider: Callable[[], dict],
) -> List[str]:
    """Liest die Musikpfade aus der Konfiguration mit sinnvollem Fallback."""
    config = config_provider()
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


def play_random_media_from_dirs(
    directories: List[str], media_type: str, logging_enabled: bool = True
) -> bool:
    """Sammelt Audio-Dateien aus allen existierenden Verzeichnissen und spielt eine zufällig ab."""
    global current_music_proc

    existing_dirs = [d for d in directories if d and os.path.isdir(d)]
    if not existing_dirs:
        log(
            f"{media_type}-Ordner nicht gefunden: {', '.join(directories)}",
            enabled=logging_enabled,
        )
        return False

    files: List[str] = []
    for directory in existing_dirs:
        for root_dir, _, filenames in os.walk(directory):
            for fn in filenames:
                if fn.lower().endswith((".mp3", ".wav", ".ogg", ".flac", ".m4a")):
                    files.append(os.path.join(root_dir, fn))

    if not files:
        log(
            f"Keine Audio-Dateien gefunden in: {', '.join(existing_dirs)}",
            enabled=logging_enabled,
        )
        return False

    pick = random.choice(files)
    log(f"Spiele {media_type}: {pick}", enabled=logging_enabled)

    try:
        proc = start_audio_process(pick)
        if proc is not None:
            current_music_proc = proc
            return True
    except Exception as e:
        log(
            f"Fehler beim Starten der Wiedergabe für {media_type}: {e}",
            enabled=logging_enabled,
        )

    return False


def play_random_music(
    config_provider: Callable[[], dict], logging_enabled: bool = True
) -> bool:
    """Wählt eine zufällige Audiodatei aus den konfigurierten Musikpfaden und spielt sie ab."""
    global current_playback_type
    current_playback_type = "music"
    music_dirs = get_configured_music_paths(config_provider)
    return play_random_media_from_dirs(
        music_dirs, "Musik", logging_enabled=logging_enabled
    )


def play_random_podcast(logging_enabled: bool = True) -> bool:
    """Wählt eine zufällige Audiodatei aus `PODCAST_DIR` und spielt sie ab."""
    global current_playback_type
    current_playback_type = "podcast"
    return play_random_media_from_dirs(
        [PODCAST_DIR], "Podcast", logging_enabled=logging_enabled
    )


def stop_media(logging_enabled: bool = True) -> bool:
    """Stoppt aktuell laufende Wiedergabe (Musik/Podcast)."""
    global current_music_proc, current_playback_type
    if current_music_proc is None:
        log("Keine aktive Wiedergabe zu stoppen", enabled=logging_enabled)
        return False
    try:
        stop_proc(current_music_proc)
        current_music_proc = None
        current_playback_type = None
        log("Wiedergabe gestoppt", enabled=logging_enabled)
        return True
    except Exception as e:
        log(f"Fehler beim Stoppen der Wiedergabe: {e}", enabled=logging_enabled)
        return False