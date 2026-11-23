import glob
import os
import random
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from typing import Any, Callable, List, Optional

from config_manager import (
    DEFAULT_MUSIC_PATH,
    DEFAULT_PIPER_MODEL,
    FALLBACK_MUSIC_PATH,
    PODCAST_DIR,
    load_config,
    log,
    shutdown_event,
    stop_proc,
)

try:
    from piper import PiperVoice  # type: ignore[import-not-found]

    HAS_PIPER_PYTHON = True
except ImportError:
    PiperVoice = None  # type: ignore[assignment]
    HAS_PIPER_PYTHON = False

try:
    import pyttsx3  # type: ignore[import-not-found]

    HAS_PYTTSX3 = True
except ImportError:
    pyttsx3 = None  # type: ignore[assignment]
    HAS_PYTTSX3 = False

tts_lock = threading.Lock()
current_tts_proc: Optional[subprocess.Popen] = None
current_media_proc: Optional[subprocess.Popen] = None
current_playback_type: Optional[str] = None

_cached_voice_model_path: Optional[str] = None
_cached_voice: Any = None


def _resolve_piper_model_path() -> str:
    """Ermittelt den konfigurierten Piper-.onnx-Modellpfad."""
    try:
        cfg = load_config()
        model_path = (
            os.environ.get("PIPER_MODEL")
            or cfg.get("piper_model")
            or DEFAULT_PIPER_MODEL
        )
        return os.path.abspath(os.path.expanduser(str(model_path)))
    except Exception:
        return os.path.abspath(os.path.expanduser(DEFAULT_PIPER_MODEL))


def _get_python_piper_voice(model_path: str) -> Any:
    """Lädt und cached ein PiperVoice-Objekt falls piper-tts installiert ist."""
    global _cached_voice_model_path, _cached_voice
    if not HAS_PIPER_PYTHON or PiperVoice is None:
        return None
    if not model_path or not os.path.exists(model_path):
        return None
    if _cached_voice is not None and _cached_voice_model_path == model_path:
        return _cached_voice
    try:
        _cached_voice = PiperVoice.load(model_path)
        _cached_voice_model_path = model_path
        return _cached_voice
    except Exception:
        return None


def _play_wav_with_player(wav_path: str, logging_enabled: bool = True) -> bool:
    """Spielt eine WAV-Datei über aplay, paplay oder ffplay ab."""
    global current_tts_proc
    player_cmd: Optional[List[str]] = None
    if shutil.which("aplay"):
        player_cmd = ["aplay", "-q", wav_path]
    elif shutil.which("paplay"):
        player_cmd = ["paplay", wav_path]
    elif shutil.which("ffplay"):
        player_cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", wav_path]

    if not player_cmd:
        log("Kein WAV-Player (aplay/paplay/ffplay) gefunden.", enabled=logging_enabled)
        return False

    proc = subprocess.Popen(
        player_cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    current_tts_proc = proc
    try:
        while proc.poll() is None:
            if shutdown_event.is_set():
                stop_proc(proc)
                break
            time.sleep(0.05)
    finally:
        if current_tts_proc is proc:
            current_tts_proc = None
    return True


def _synthesize_with_piper(
    text: str, model_path: str, wav_path: str, logging_enabled: bool = True
) -> bool:
    """Erzeugt eine WAV-Datei mit Piper (Python-API oder piper CLI)."""
    voice = _get_python_piper_voice(model_path)
    if voice is not None:
        try:
            with wave.open(wav_path, "wb") as wav_file:
                voice.synthesize(text, wav_file)
            return os.path.exists(wav_path) and os.path.getsize(wav_path) > 44
        except Exception as e:
            log(f"Piper Python-Synthese fehlgeschlagen: {e}", enabled=logging_enabled)

    piper_bin = shutil.which("piper")
    if piper_bin and os.path.exists(model_path):
        try:
            proc = subprocess.Popen(
                [piper_bin, "--model", model_path, "--output_file", wav_path],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                proc.communicate(input=text.encode("utf-8"), timeout=20)
            except subprocess.TimeoutExpired:
                stop_proc(proc)
                return False
            return proc.returncode == 0 and os.path.exists(wav_path)
        except Exception as e:
            log(f"Piper CLI fehlgeschlagen: {e}", enabled=logging_enabled)

    return False


def speak(
    text: str, tts_enabled: bool = True, logging_enabled: bool = True
) -> None:
    """Spricht Text über Piper aus (mit lokalem Fallback falls Piper nicht verfügbar ist)."""
    global current_tts_proc

    if not tts_enabled:
        log("TTS ist deaktiviert, überspringe Sprachausgabe.", enabled=logging_enabled)
        return

    if not text or not str(text).strip():
        return

    clean_text = str(text).strip()
    if shutdown_event.is_set():
        return

    with tts_lock:
        if shutdown_event.is_set():
            return

        model_path = _resolve_piper_model_path()
        tmp_wav: Optional[str] = None
        try:
            fd, tmp_wav = tempfile.mkstemp(prefix="piper_tts_", suffix=".wav")
            os.close(fd)

            if _synthesize_with_piper(
                clean_text, model_path, tmp_wav, logging_enabled=logging_enabled
            ):
                _play_wav_with_player(tmp_wav, logging_enabled=logging_enabled)
                return

            log(
                f"Piper-Modell '{model_path}' nicht gefunden oder Piper nicht installiert – nutze Fallback.",
                enabled=logging_enabled,
            )
            if HAS_PYTTSX3 and pyttsx3 is not None:
                engine = pyttsx3.init()
                engine.say(clean_text)
                engine.runAndWait()
            elif shutil.which("espeak-ng"):
                subprocess.run(
                    ["espeak-ng", "-v", "de", clean_text],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif shutil.which("espeak"):
                subprocess.run(
                    ["espeak", "-v", "de", clean_text],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except Exception as e:
            log(f"Fehler bei Piper-TTS: {e}", enabled=logging_enabled)
        finally:
            current_tts_proc = None
            if tmp_wav and os.path.exists(tmp_wav):
                try:
                    os.remove(tmp_wav)
                except Exception:
                    pass


def stop_tts(logging_enabled: bool = True) -> None:
    """Stoppt laufende TTS-Wiedergabe sauber."""
    global current_tts_proc
    if current_tts_proc is not None:
        stop_proc(current_tts_proc)
        current_tts_proc = None
        log("TTS gestoppt.", enabled=logging_enabled)


def stop_media(logging_enabled: bool = True) -> bool:
    """Stoppt laufende Musik- oder Podcast-Wiedergabe sauber."""
    global current_media_proc, current_playback_type
    if current_media_proc is not None:
        stop_proc(current_media_proc)
        current_media_proc = None
        current_playback_type = None
        log("Medienwiedergabe gestoppt.", enabled=logging_enabled)
        return True
    return False


def _play_audio_file_background(
    file_path: str, playback_type: str, logging_enabled: bool = True
) -> bool:
    """Startet eine Audio- oder Podcast-Datei im Hintergrund."""
    global current_media_proc, current_playback_type

    if not file_path or not os.path.exists(file_path):
        return False

    stop_media(logging_enabled=logging_enabled)

    player_cmd: Optional[List[str]] = None
    if shutil.which("mpg123"):
        player_cmd = ["mpg123", "-q", file_path]
    elif shutil.which("ffplay"):
        player_cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", file_path]
    elif shutil.which("cvlc"):
        player_cmd = ["cvlc", "--play-and-exit", "--quiet", file_path]
    elif shutil.which("paplay"):
        player_cmd = ["paplay", file_path]

    if not player_cmd:
        log(
            "Kein Audioplayer (mpg123/ffplay/cvlc/paplay) gefunden.",
            enabled=logging_enabled,
        )
        return False

    try:
        proc = subprocess.Popen(
            player_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        current_media_proc = proc
        current_playback_type = playback_type
        log(f"Spiele {playback_type}: {file_path}", enabled=logging_enabled)
        return True
    except Exception as e:
        log(f"Fehler beim Abspielen von '{file_path}': {e}", enabled=logging_enabled)
        return False


def play_random_music(
    config_provider: Callable[[], dict], logging_enabled: bool = True
) -> bool:
    """Sucht in konfigurierten Musikpfaden und spielt einen zufälligen Titel ab."""
    cfg = config_provider() if callable(config_provider) else {}
    paths = cfg.get("music_paths") or [DEFAULT_MUSIC_PATH, FALLBACK_MUSIC_PATH]

    audio_files: List[str] = []
    exts = ("*.mp3", "*.ogg", "*.wav", "*.flac", "*.m4a")
    for base in paths:
        exp = os.path.abspath(os.path.expanduser(str(base)))
        if os.path.isdir(exp):
            for ext in exts:
                audio_files.extend(
                    glob.glob(os.path.join(exp, "**", ext), recursive=True)
                )

    if not audio_files:
        msg = "Keine Musikdateien in den konfigurierten Ordnern gefunden."
        log(msg, enabled=logging_enabled)
        speak(msg, tts_enabled=True, logging_enabled=logging_enabled)
        return False

    chosen = random.choice(audio_files)
    return _play_audio_file_background(
        chosen, playback_type="music", logging_enabled=logging_enabled
    )


def play_random_podcast(logging_enabled: bool = True) -> bool:
    """Sucht im Podcast-Verzeichnis und spielt eine zufällige Folge ab."""
    pod_dir = os.path.abspath(os.path.expanduser(PODCAST_DIR))
    audio_files: List[str] = []
    if os.path.isdir(pod_dir):
        for ext in ("*.mp3", "*.ogg", "*.wav", "*.m4a"):
            audio_files.extend(
                glob.glob(os.path.join(pod_dir, "**", ext), recursive=True)
            )

    if not audio_files:
        msg = f"Keine Podcast-Folgen in {pod_dir} gefunden."
        log(msg, enabled=logging_enabled)
        speak(msg, tts_enabled=True, logging_enabled=logging_enabled)
        return False

    chosen = random.choice(audio_files)
    return _play_audio_file_background(
        chosen, playback_type="podcast", logging_enabled=logging_enabled
    )


def play_sound_file(sound_file: str) -> None:
    """Spielt einen kurzen Signalton ab."""
    if not sound_file or not os.path.exists(sound_file):
        return
    if shutil.which("aplay"):
        subprocess.run(
            ["aplay", "-q", sound_file],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    elif shutil.which("paplay"):
        subprocess.run(
            ["paplay", sound_file],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )