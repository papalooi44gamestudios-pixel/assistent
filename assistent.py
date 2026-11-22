"""
SPRACHASSISTENT - Sicherheitsarchitektur
=========================================

WICHTIG: Konfiguration und Einstellungen
-----------------------------------------
• DEBUG-Modus: Wird IMMER aus config.json geladen (nicht im Code änderbar)
• TTS-Einstellung: Wird IMMER aus config.json geladen (nicht im Code änderbar)
• Musik-Pfade: Werden IMMER aus config.json geladen

Änderungen sind ONLY möglich durch:
1. /config Befehl im DEBUG-Modus (GUI-Fenster)
2. Direkte Bearbeitung der config.json Datei

Debug-Befehle (nur im DEBUG-Modus verfügbar):
• /config - Öffnet Konfigurationsfenster
• /test - Führt automatisierten Test durch
• /delete - Löscht Test-Log-Dateien

Verbindung bei jedem Start:
- config.json wird geladen
- DEBUG und TTS_ENABLED werden gesetzt
- Musik-Pfade werden aus config geladen
"""

import os
import subprocess
import vosk
import json
import datetime
import random
import shutil
import threading
from playsound import playsound
from rezepte import get_rezepte, get_rezept_zutaten, format_rezept, list_rezepte_text, ist_zahl
import tkinter as tk
from tkinter import simpledialog, messagebox, filedialog
import queue
import time
import sys
import google.generativeai as genai
from gtts import gTTS

# -------------------------------
# Gemini API-Konfiguration
# -------------------------------
GEMINI_API_KEY = None

def setup_gemini_api():
    """Konfiguriert die Gemini API mit dem Key aus Umgebungsvariable oder config.json."""
    global GEMINI_API_KEY
    
    # Versuche zuerst aus Umgebungsvariable zu laden
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
    
    # Falls nicht in Umgebungsvariable, versuche aus config.json zu laden
    if not GEMINI_API_KEY:
        try:
            config = load_config()
            GEMINI_API_KEY = config.get("gemini_api_key", "")
        except:
            pass
    
    # Wenn noch immer kein Key, zeige Warnung
    if not GEMINI_API_KEY:
        print("WARNUNG: Gemini API-Key nicht konfiguriert.")
        print("Setze GEMINI_API_KEY als Umgebungsvariable oder füge ihn in /config hinzu.")
    else:
        try:
            genai.configure(api_key=GEMINI_API_KEY)
            print("Gemini API erfolgreich konfiguriert.")
        except Exception as e:
            print(f"Fehler bei der Konfiguration der Gemini API: {e}")

# API beim Start konfigurieren
try:
    setup_gemini_api()
except Exception as e:
    print(f"Fehler bei der Gemini-Initialisierung: {e}")

# -------------------------------
# Debug-Modus (wird IMMER aus config.json geladen - nicht im Code änderbar!)
# Änderungen NUR über /config Befehl oder direkt in config.json möglich
# -------------------------------
DEBUG = True  # Wird beim Start durch load_config() überschrieben

# -------------------------------
# Konfigurationsverwaltung (MUSS VOR ALLEN ANDEREN FUNKTIONEN KOMMEN)
# -------------------------------
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
DEFAULT_MUSIC_PATH = os.path.expanduser("~/musik")

def load_config():
    """Lädt die Konfiguration aus config.json."""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Fehler beim Laden der Konfiguration: {e}")
    
    # Standard-Konfiguration (beim ersten Start)
    return {
        "debug_mode": False,  # Normale Nutzer starten im Sprach-Modus (nicht DEBUG)
        "tts_enabled": True,
        "logging_enabled": True,
        "music_paths": [DEFAULT_MUSIC_PATH],
        "custom_commands": {}  # Format: {"befehlswort": "shell_command"}
    }

def save_config(config):
    """Speichert die Konfiguration in config.json."""
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
        log(f"Konfiguration gespeichert in {CONFIG_FILE}")
        return True
    except Exception as e:
        log(f"Fehler beim Speichern der Konfiguration: {e}")
        return False

def reload_config():
    """Lädt die Konfiguration neu und aktualisiert globale Variablen."""
    global DEBUG, TTS_ENABLED, LOGGING_ENABLED
    config = load_config()
    DEBUG = config.get("debug_mode", False)
    TTS_ENABLED = config.get("tts_enabled", True)
    LOGGING_ENABLED = config.get("logging_enabled", True)
    try:
        log(f"Konfiguration neu geladen: DEBUG={DEBUG}, TTS={TTS_ENABLED}, LOGGING={LOGGING_ENABLED}")
    except:
        print(f"Konfiguration neu geladen: DEBUG={DEBUG}, TTS={TTS_ENABLED}, LOGGING={LOGGING_ENABLED}")

# Konfiguration beim Start laden und DEBUG-Modus setzen
_initial_config = load_config()
DEBUG = _initial_config.get("debug_mode", False)  # Standard: False (Sprach-Modus)
TTS_ENABLED = _initial_config.get("tts_enabled", True)
LOGGING_ENABLED = _initial_config.get("logging_enabled", True)
print(f"[BOOT] Konfiguration geladen: DEBUG={DEBUG}, TTS_ENABLED={TTS_ENABLED}, LOGGING={LOGGING_ENABLED}")

# -------------------------------
# TTS-Steuerung
# -------------------------------
tts_stop = threading.Event()  # Event zum Stoppen der TTS
tts_thread = None  # Thread für TTS-Wiedergabe

# -------------------------------
# Text-to-Speech
# -------------------------------
def speak(text):
    """Wandelt Text in Sprache um und spielt sie ab (kann mit 'stopp' unterbrochen werden)."""
    global tts_thread
    if not text or not TTS_ENABLED:
        return
    
    # Warte, bis der vorherige TTS-Thread fertig ist
    if tts_thread and tts_thread.is_alive():
        tts_thread.join(timeout=30)  # Warte max 30 Sekunden
    
    def play_audio():
        """Spielt Audio ab und prüft regelmäßig auf Stop-Event."""
        try:
            log(f"Spreche: {text}")
            tts = gTTS(text=text, lang='de')
            # Temporäre Datei im RAM, wenn möglich, oder als Datei
            temp_file = os.path.join(BASE_DIR, "response.mp3")
            tts.save(temp_file)
            
            if not tts_stop.is_set():
                playsound(temp_file)
            
            try:
                os.remove(temp_file)
            except:
                pass
        except Exception as e:
            log(f"Fehler bei der Sprachausgabe: {e}")
    
    # Starte TTS in separatem Thread
    tts_thread = threading.Thread(target=play_audio, daemon=True)  # daemon=True für sauberes Shutdown
    tts_thread.start()
    # Warte bis TTS fertig ist
    tts_thread.join()


def stop_tts():
    """Stoppt die aktuelle TTS-Wiedergabe."""
    global tts_thread
    tts_stop.set()
    log("TTS gestoppt")
    # Warte kurz bis Thread beendet ist
    if tts_thread and tts_thread.is_alive():
        tts_thread.join(timeout=1)
    tts_stop.clear()

# -------------------------------
# Konfigurationsfenster (GUI)
# -------------------------------
def show_config_window():
    """Öffnet ein GUI-Fenster zur Konfiguration mit Tabs."""
    config = load_config()
    
    # Hauptfenster
    window = tk.Toplevel()
    window.title("Sprachassistent - Konfiguration")
    window.geometry("750x650")
    window.attributes('-topmost', True)
    
    # Styles
    TITLE_FONT = ("Arial", 14, "bold")
    LABEL_FONT = ("Arial", 11)
    BTN_FONT = ("Arial", 10)
    
    # Header mit Gradient-ähnlichem Background
    header_frame = tk.Frame(window, bg="#2c3e50", height=50)
    header_frame.pack(fill=tk.X, side=tk.TOP)
    header_label = tk.Label(header_frame, text="⚙️  Konfiguration", font=("Arial", 16, "bold"), bg="#2c3e50", fg="white")
    header_label.pack(pady=12)
    
    # Notebook für Tabs
    try:
        from tkinter import ttk
        notebook = ttk.Notebook(window)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    except:
        notebook = None
    
    # TAB 1: Allgemeine Einstellungen
    tab1 = tk.Frame(notebook if notebook else window, bg="#ecf0f1")
    if notebook:
        notebook.add(tab1, text="📋 Allgemein")
    
    # DEBUG-Modus
    debug_var = tk.BooleanVar(value=config.get("debug_mode", True))
    debug_frame = tk.LabelFrame(tab1, text="Debug-Modus", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12)
    debug_frame.pack(fill=tk.X, padx=15, pady=10)
    debug_check = tk.Checkbutton(
        debug_frame, 
        text="DEBUG-Modus aktivieren (Konsoleneingabe statt Sprache)", 
        variable=debug_var, 
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1"
    )
    debug_check.pack(anchor=tk.W)
    
    # TTS Toggle
    tts_var = tk.BooleanVar(value=config.get("tts_enabled", True))
    tts_frame = tk.LabelFrame(tab1, text="Text-to-Speech", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12)
    tts_frame.pack(fill=tk.X, padx=15, pady=10)
    tts_check = tk.Checkbutton(
        tts_frame, 
        text="Text-to-Speech aktivieren (Sprachausgabe)", 
        variable=tts_var, 
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1"
    )
    tts_check.pack(anchor=tk.W)
    
    # Logging Toggle
    logging_var = tk.BooleanVar(value=config.get("logging_enabled", True))
    logging_frame = tk.LabelFrame(tab1, text="Protokollierung", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12)
    logging_frame.pack(fill=tk.X, padx=15, pady=10)
    logging_check = tk.Checkbutton(
        logging_frame, 
        text="Logging aktivieren (Schreibe Logs in sprachlog.txt)", 
        variable=logging_var, 
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1"
    )
    logging_check.pack(anchor=tk.W)
    
    # TAB 2: Musik-Pfade
    tab2 = tk.Frame(notebook if notebook else window, bg="#ecf0f1")
    if notebook:
        notebook.add(tab2, text="🎵 Musik-Pfade")
    
    tk.Label(tab2, text="Verwalte deine Musik-Ordner:", font=TITLE_FONT, bg="#ecf0f1").pack(anchor=tk.W, padx=15, pady=(15, 5))
    
    listbox_frame = tk.Frame(tab2, bg="white")
    listbox_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)
    
    scrollbar = tk.Scrollbar(listbox_frame)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    paths_listbox = tk.Listbox(listbox_frame, font=("Courier", 10), yscrollcommand=scrollbar.set, bg="white", selectmode=tk.SINGLE)
    paths_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.config(command=paths_listbox.yview)
    
    music_paths = config.get("music_paths", [DEFAULT_MUSIC_PATH])
    for i, path in enumerate(music_paths):
        if path == DEFAULT_MUSIC_PATH:
            paths_listbox.insert(tk.END, f"📁 {path} (Standard)")
        else:
            paths_listbox.insert(tk.END, f"📁 {path}")
    
    button_frame = tk.Frame(tab2, bg="#ecf0f1")
    button_frame.pack(fill=tk.X, padx=15, pady=10)
    
    def add_path():
        """Fügt einen neuen Musik-Pfad hinzu."""
        folder = filedialog.askdirectory(title="Musikordner auswählen")
        if folder and folder not in music_paths and folder != DEFAULT_MUSIC_PATH:
            music_paths.append(folder)
            paths_listbox.insert(tk.END, f"📁 {folder}")
            log(f"Pfad hinzugefügt: {folder}")
    
    def remove_path():
        """Entfernt den ausgewählten Pfad."""
        selection = paths_listbox.curselection()
        if selection:
            idx = selection[0]
            path = music_paths[idx]
            
            if path == DEFAULT_MUSIC_PATH:
                messagebox.showwarning("Warnung", "❌ Der Standard-Pfad kann nicht gelöscht werden!")
                return
            
            music_paths.pop(idx)
            paths_listbox.delete(idx)
            log(f"Pfad entfernt: {path}")
    
    add_btn = tk.Button(button_frame, text="➕ Pfad hinzufügen", command=add_path, font=BTN_FONT, bg="#27ae60", fg="white", padx=10)
    add_btn.pack(side=tk.LEFT, padx=5)
    
    remove_btn = tk.Button(button_frame, text="➖ Pfad löschen", command=remove_path, font=BTN_FONT, bg="#e74c3c", fg="white", padx=10)
    remove_btn.pack(side=tk.LEFT, padx=5)
    
    # TAB 3: Custom-Befehle
    tab3 = tk.Frame(notebook if notebook else window, bg="#ecf0f1")
    if notebook:
        notebook.add(tab3, text="⚡ Custom-Befehle")
    
    tk.Label(tab3, text="Erstelle eigene Sprachbefehle:", font=TITLE_FONT, bg="#ecf0f1").pack(anchor=tk.W, padx=15, pady=(15, 5))
    
    # Listbox für Custom-Befehle
    cmd_frame = tk.Frame(tab3, bg="white")
    cmd_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)
    
    cmd_scrollbar = tk.Scrollbar(cmd_frame)
    cmd_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    custom_commands = config.get("custom_commands", {})
    cmd_listbox = tk.Listbox(cmd_frame, font=("Courier", 9), yscrollcommand=cmd_scrollbar.set, bg="white")
    cmd_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    cmd_scrollbar.config(command=cmd_listbox.yview)
    
    def update_cmd_listbox():
        """Aktualisiert die Listbox mit allen Custom-Befehlen."""
        cmd_listbox.delete(0, tk.END)
        for trigger, command in custom_commands.items():
            cmd_listbox.insert(tk.END, f"🎯 '{trigger}' → {command}")
    
    update_cmd_listbox()
    
    # Buttons für Custom-Befehle
    cmd_button_frame = tk.Frame(tab3, bg="#ecf0f1")
    cmd_button_frame.pack(fill=tk.X, padx=15, pady=10)
    
    def add_custom_command():
        """Fügt einen neuen Custom-Befehl hinzu."""
        dialog = tk.Toplevel(window)
        dialog.title("Neuer Custom-Befehl")
        dialog.geometry("400x200")
        dialog.attributes('-topmost', True)
        
        tk.Label(dialog, text="Befehlswort (z.B. 'firefox'):", font=LABEL_FONT).pack(anchor=tk.W, padx=15, pady=(15, 5))
        trigger_entry = tk.Entry(dialog, font=("Courier", 11), width=40)
        trigger_entry.pack(padx=15, pady=5)
        
        tk.Label(dialog, text="Shell-Befehl (z.B. 'firefox &'):", font=LABEL_FONT).pack(anchor=tk.W, padx=15, pady=(15, 5))
        command_entry = tk.Entry(dialog, font=("Courier", 11), width=40)
        command_entry.pack(padx=15, pady=5)
        
        def save_command():
            trigger = trigger_entry.get().strip().lower()
            command = command_entry.get().strip()
            
            if not trigger or not command:
                messagebox.showwarning("Fehler", "Bitte alle Felder ausfüllen!")
                return
            
            if trigger in custom_commands:
                messagebox.showwarning("Fehler", f"Befehl '{trigger}' existiert bereits!")
                return
            
            custom_commands[trigger] = command
            update_cmd_listbox()
            log(f"Custom-Befehl hinzugefügt: '{trigger}' → {command}")
            dialog.destroy()
        
        tk.Button(dialog, text="✓ Speichern", command=save_command, font=BTN_FONT, bg="#27ae60", fg="white", width=20).pack(pady=15)
    
    def remove_custom_command():
        """Entfernt einen Custom-Befehl."""
        selection = cmd_listbox.curselection()
        if selection:
            idx = selection[0]
            trigger = list(custom_commands.keys())[idx]
            del custom_commands[trigger]
            update_cmd_listbox()
            log(f"Custom-Befehl gelöscht: {trigger}")
    
    add_cmd_btn = tk.Button(cmd_button_frame, text="➕ Befehl hinzufügen", command=add_custom_command, font=BTN_FONT, bg="#3498db", fg="white", padx=10)
    add_cmd_btn.pack(side=tk.LEFT, padx=5)
    
    remove_cmd_btn = tk.Button(cmd_button_frame, text="➖ Befehl löschen", command=remove_custom_command, font=BTN_FONT, bg="#e74c3c", fg="white", padx=10)
    remove_cmd_btn.pack(side=tk.LEFT, padx=5)
    
    # Footer mit Speichern-Button
    footer_frame = tk.Frame(window, bg="#34495e")
    footer_frame.pack(fill=tk.X, side=tk.BOTTOM)
    
    def save_settings():
        """Speichert alle Einstellungen und aktualisiert globale Variablen."""
        global DEBUG, TTS_ENABLED, LOGGING_ENABLED
        new_config = {
            "debug_mode": debug_var.get(),
            "tts_enabled": tts_var.get(),
            "logging_enabled": logging_var.get(),
            "music_paths": music_paths,
            "custom_commands": custom_commands
        }
        result = save_config(new_config)
        if result:
            DEBUG = new_config["debug_mode"]
            TTS_ENABLED = new_config["tts_enabled"]
            LOGGING_ENABLED = new_config["logging_enabled"]
            messagebox.showinfo("✓ Erfolg", "Einstellungen gespeichert und aktiviert!")
            window.destroy()
        else:
            messagebox.showerror("✗ Fehler", "Fehler beim Speichern der Einstellungen!")
    
    save_btn = tk.Button(
        footer_frame, 
        text="💾 Speichern", 
        command=save_settings, 
        font=("Arial", 12, "bold"), 
        bg="#27ae60", 
        fg="white",
        padx=20,
        pady=10
    )
    save_btn.pack(pady=10)


def show_initial_setup_window():
    """Öffnet das Setup-Fenster beim ersten Start (ohne DEBUG-Option)."""
    config = load_config()
    
    # Hauptfenster
    try:
        window = tk.Toplevel()
        window.title("Sprachassistent - Erster Setup")
        window.geometry("750x550")
        window.attributes('-topmost', True)
    except Exception as e:
        print(f"Fehler beim Erstellen des Setup-Fensters: {e}")
        # Fallback: Erstelle Standard-Config
        default_config = {
            "debug_mode": False,
            "tts_enabled": True,
            "logging_enabled": True,
            "music_paths": [DEFAULT_MUSIC_PATH],
            "custom_commands": {}
        }
        save_config(default_config)
        return
    
    # Styles
    TITLE_FONT = ("Arial", 14, "bold")
    LABEL_FONT = ("Arial", 11)
    BTN_FONT = ("Arial", 10)
    
    # Header
    header_frame = tk.Frame(window, bg="#2c3e50", height=50)
    header_frame.pack(fill=tk.X, side=tk.TOP)
    header_label = tk.Label(header_frame, text="🚀 Willkommen! Erster Setup", font=("Arial", 16, "bold"), bg="#2c3e50", fg="white")
    header_label.pack(pady=12)
    
    # Info-Text
    info_text = tk.Label(
        window, 
        text="Konfiguriere die Grundeinstellungen für deinen Sprachassistenten.",
        font=("Arial", 11),
        fg="#34495e"
    )
    info_text.pack(pady=15)
    
    # Notebook für Tabs (ohne DEBUG)
    try:
        from tkinter import ttk
        notebook = ttk.Notebook(window)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    except:
        notebook = None
    
    # TAB 1: TTS & Logging
    tab1 = tk.Frame(notebook if notebook else window, bg="#ecf0f1")
    if notebook:
        notebook.add(tab1, text="⚙️ Einstellungen")
    
    # TTS Toggle
    tts_var = tk.BooleanVar(value=config.get("tts_enabled", True))
    tts_frame = tk.LabelFrame(tab1, text="Text-to-Speech", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12)
    tts_frame.pack(fill=tk.X, padx=15, pady=10)
    tts_check = tk.Checkbutton(
        tts_frame, 
        text="Text-to-Speech aktivieren (Sprachausgabe)", 
        variable=tts_var, 
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1"
    )
    tts_check.pack(anchor=tk.W)
    
    # Logging Toggle
    logging_var = tk.BooleanVar(value=config.get("logging_enabled", True))
    logging_frame = tk.LabelFrame(tab1, text="Protokollierung", font=TITLE_FONT, bg="#ecf0f1", padx=15, pady=12)
    logging_frame.pack(fill=tk.X, padx=15, pady=10)
    logging_check = tk.Checkbutton(
        logging_frame, 
        text="Logging aktivieren (Schreibe Logs in sprachlog.txt)", 
        variable=logging_var, 
        font=LABEL_FONT,
        bg="#ecf0f1",
        activebackground="#ecf0f1"
    )
    logging_check.pack(anchor=tk.W)
    
    # TAB 2: Musik-Pfade
    tab2 = tk.Frame(notebook if notebook else window, bg="#ecf0f1")
    if notebook:
        notebook.add(tab2, text="🎵 Musik-Pfade")
    
    tk.Label(tab2, text="Verwalte deine Musik-Ordner:", font=TITLE_FONT, bg="#ecf0f1").pack(anchor=tk.W, padx=15, pady=(15, 5))
    
    listbox_frame = tk.Frame(tab2, bg="white")
    listbox_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)
    
    scrollbar = tk.Scrollbar(listbox_frame)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    paths_listbox = tk.Listbox(listbox_frame, font=("Courier", 10), yscrollcommand=scrollbar.set, bg="white", selectmode=tk.SINGLE)
    paths_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.config(command=paths_listbox.yview)
    
    music_paths = config.get("music_paths", [DEFAULT_MUSIC_PATH])
    for i, path in enumerate(music_paths):
        if path == DEFAULT_MUSIC_PATH:
            paths_listbox.insert(tk.END, f"📁 {path} (Standard)")
        else:
            paths_listbox.insert(tk.END, f"📁 {path}")
    
    button_frame = tk.Frame(tab2, bg="#ecf0f1")
    button_frame.pack(fill=tk.X, padx=15, pady=10)
    
    def add_path():
        """Fügt einen neuen Musik-Pfad hinzu."""
        folder = filedialog.askdirectory(title="Musikordner auswählen")
        if folder and folder not in music_paths and folder != DEFAULT_MUSIC_PATH:
            music_paths.append(folder)
            paths_listbox.insert(tk.END, f"📁 {folder}")
            log(f"Pfad hinzugefügt: {folder}")
    
    def remove_path():
        """Entfernt den ausgewählten Pfad."""
        selection = paths_listbox.curselection()
        if selection:
            idx = selection[0]
            path = music_paths[idx]
            
            if path == DEFAULT_MUSIC_PATH:
                messagebox.showwarning("Warnung", "❌ Der Standard-Pfad kann nicht gelöscht werden!")
                return
            
            music_paths.pop(idx)
            paths_listbox.delete(idx)
            log(f"Pfad entfernt: {path}")
    
    add_btn = tk.Button(button_frame, text="➕ Pfad hinzufügen", command=add_path, font=BTN_FONT, bg="#27ae60", fg="white", padx=10)
    add_btn.pack(side=tk.LEFT, padx=5)
    
    remove_btn = tk.Button(button_frame, text="➖ Pfad löschen", command=remove_path, font=BTN_FONT, bg="#e74c3c", fg="white", padx=10)
    remove_btn.pack(side=tk.LEFT, padx=5)
    
    # TAB 3: Custom-Befehle
    tab3 = tk.Frame(notebook if notebook else window, bg="#ecf0f1")
    if notebook:
        notebook.add(tab3, text="⚡ Custom-Befehle")
    
    tk.Label(tab3, text="Erstelle eigene Sprachbefehle:", font=TITLE_FONT, bg="#ecf0f1").pack(anchor=tk.W, padx=15, pady=(15, 5))
    
    # Listbox für Custom-Befehle
    cmd_frame = tk.Frame(tab3, bg="white")
    cmd_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)
    
    cmd_scrollbar = tk.Scrollbar(cmd_frame)
    cmd_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    custom_commands = config.get("custom_commands", {})
    cmd_listbox = tk.Listbox(cmd_frame, font=("Courier", 9), yscrollcommand=cmd_scrollbar.set, bg="white")
    cmd_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    cmd_scrollbar.config(command=cmd_listbox.yview)
    
    def update_cmd_listbox():
        """Aktualisiert die Listbox mit allen Custom-Befehlen."""
        cmd_listbox.delete(0, tk.END)
        for trigger, command in custom_commands.items():
            cmd_listbox.insert(tk.END, f"🎯 '{trigger}' → {command}")
    
    update_cmd_listbox()
    
    # Buttons für Custom-Befehle
    cmd_button_frame = tk.Frame(tab3, bg="#ecf0f1")
    cmd_button_frame.pack(fill=tk.X, padx=15, pady=10)
    
    def add_custom_command():
        """Fügt einen neuen Custom-Befehl hinzu."""
        dialog = tk.Toplevel(window)
        dialog.title("Neuer Custom-Befehl")
        dialog.geometry("400x200")
        dialog.attributes('-topmost', True)
        
        tk.Label(dialog, text="Befehlswort (z.B. 'firefox'):", font=LABEL_FONT).pack(anchor=tk.W, padx=15, pady=(15, 5))
        trigger_entry = tk.Entry(dialog, font=("Courier", 11), width=40)
        trigger_entry.pack(padx=15, pady=5)
        
        tk.Label(dialog, text="Shell-Befehl (z.B. 'firefox &'):", font=LABEL_FONT).pack(anchor=tk.W, padx=15, pady=(15, 5))
        command_entry = tk.Entry(dialog, font=("Courier", 11), width=40)
        command_entry.pack(padx=15, pady=5)
        
        def save_command():
            trigger = trigger_entry.get().strip().lower()
            command = command_entry.get().strip()
            
            if not trigger or not command:
                messagebox.showwarning("Fehler", "Bitte alle Felder ausfüllen!")
                return
            
            if trigger in custom_commands:
                messagebox.showwarning("Fehler", f"Befehl '{trigger}' existiert bereits!")
                return
            
            custom_commands[trigger] = command
            update_cmd_listbox()
            log(f"Custom-Befehl hinzugefügt: '{trigger}' → {command}")
            dialog.destroy()
        
        tk.Button(dialog, text="✓ Speichern", command=save_command, font=BTN_FONT, bg="#27ae60", fg="white", width=20).pack(pady=15)
    
    def remove_custom_command():
        """Entfernt einen Custom-Befehl."""
        selection = cmd_listbox.curselection()
        if selection:
            idx = selection[0]
            trigger = list(custom_commands.keys())[idx]
            del custom_commands[trigger]
            update_cmd_listbox()
            log(f"Custom-Befehl gelöscht: {trigger}")
    
    add_cmd_btn = tk.Button(cmd_button_frame, text="➕ Befehl hinzufügen", command=add_custom_command, font=BTN_FONT, bg="#3498db", fg="white", padx=10)
    add_cmd_btn.pack(side=tk.LEFT, padx=5)
    
    remove_cmd_btn = tk.Button(cmd_button_frame, text="➖ Befehl löschen", command=remove_custom_command, font=BTN_FONT, bg="#e74c3c", fg="white", padx=10)
    remove_cmd_btn.pack(side=tk.LEFT, padx=5)
    
    # Footer mit Speichern-Button
    footer_frame = tk.Frame(window, bg="#34495e")
    footer_frame.pack(fill=tk.X, side=tk.BOTTOM)
    
    def save_settings():
        """Speichert alle Einstellungen."""
        global TTS_ENABLED, LOGGING_ENABLED
        new_config = {
            "debug_mode": False,  # Beim Setup immer False (Sprach-Modus für normale Nutzer)
            "tts_enabled": tts_var.get(),
            "logging_enabled": logging_var.get(),
            "music_paths": music_paths,
            "custom_commands": {}
        }
        result = save_config(new_config)
        if result:
            TTS_ENABLED = new_config["tts_enabled"]
            LOGGING_ENABLED = new_config["logging_enabled"]
            messagebox.showinfo("✓ Erfolg", "Setup abgeschlossen! Einstellungen gespeichert.")
            window.destroy()
        else:
            messagebox.showerror("✗ Fehler", "Fehler beim Speichern der Einstellungen!")
    
    save_btn = tk.Button(
        footer_frame, 
        text="💾 Setup abschließen", 
        command=save_settings, 
        font=("Arial", 12, "bold"), 
        bg="#27ae60", 
        fg="white",
        padx=20,
        pady=10
    )
    save_btn.pack(pady=10)


# -------------------------------
# Gemini-Funktion
# -------------------------------
def ask_gemini(question):
    """Sendet eine Frage an die Gemini-API und gibt eine KURZE Antwort zurück."""
    if not GEMINI_API_KEY:
        error_message = "Gemini API-Schlüssel ist nicht konfiguriert."
        log(error_message)
        return error_message
    
    MAX_RETRIES = 5
    INITIAL_RETRY_DELAY = 1  # seconds

    for retry_attempt in range(MAX_RETRIES):
        try:
            log(f"Frage an Gemini (Versuch {retry_attempt + 1}/{MAX_RETRIES}): {question}")
            model = genai.GenerativeModel(model_name="models/gemini-pro-latest")
            
            # Sicherheits- und Generierungseinstellungen
            safety_settings = [
                {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
            ]
            # KURZE Antworten erzwingen: max_output_tokens auf 256 reduziert
            # temperature auf 0.5 für konsistentere, fokussierte Antworten
            generation_config = genai.types.GenerationConfig(
                max_output_tokens=256,
                temperature=0.5,
            )
            
            # System-Prompt für kurze Antworten
            prompt = f"""Du bist ein hilfreicher Assistent, der SEHR KURZE und PRÄGNANTE Antworten gibt.
Antworte MAXIMAL in 2-3 Sätzen. Sei direkt und präzise.
Wenn möglich, nutze Stichwörter statt langer Erklärungen.

Frage: {question}"""

            # Anfrage an die API
            response = model.generate_content(
                prompt,
                generation_config=generation_config,
                safety_settings=safety_settings
            )
            
            # Extrahieren und zurückgeben des Textes
            try:
                if response and response.text:
                    answer = response.text.strip()
                    log(f"Antwort von Gemini: {answer}")
                    return answer
                else:
                     raise ValueError("Leere Antwort erhalten")
            except ValueError:
                log("Antwort von Gemini blockiert oder leer.")
                if response and hasattr(response, 'prompt_feedback') and response.prompt_feedback:
                    log(f"Grund für Blockierung (Prompt): {response.prompt_feedback}")
                if response and response.candidates and response.candidates[0].finish_reason.name != "STOP":
                    log(f"Grund für Blockierung (Kandidat): {response.candidates[0].finish_reason.name}")
                    if response.candidates[0].finish_reason.name == "SAFETY":
                        return "Meine Antwort wurde aus Sicherheitsgründen blockiert."
                return "Ich konnte leider keine verwertbare Antwort von Gemini erhalten."

        except Exception as e:
            # Check for rate limit error (status code 429) or related exceptions
            error_str = str(e)
            if "429" in error_str or "Quota exceeded" in error_str:
                if retry_attempt < MAX_RETRIES - 1:
                    delay = INITIAL_RETRY_DELAY * (2 ** retry_attempt)
                    log(f"Gemini API Rate Limit erreicht. Versuche es in {delay:.1f} Sekunden erneut...")
                    time.sleep(delay)
                else:
                    log(f"Fehler bei der Kommunikation mit der Gemini API nach {MAX_RETRIES} Versuchen: {e}")
                    return f"Entschuldigung, die Gemini-API hat das Kontingent überschritten. Bitte versuchen Sie es später erneut oder überprüfen Sie Ihr Gemini API-Kontingent. Fehlerdetails: {e}"
            else:
                log(f"Fehler bei der Kommunikation mit der Gemini API: {e}")
                return f"Entschuldigung, es gab einen Fehler mit der Gemini-API: {e}"

# -------------------------------
# GUI-Queue für Thread-sichere Kommunikation
# -------------------------------
gui_queue = queue.Queue()
gui_response_queue = queue.Queue()

# -------------------------------
# Basis-Pfad
# -------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
log_file = os.path.join(BASE_DIR, "sprachlog.txt")
MUSIC_DIR = os.path.join(BASE_DIR, "musik")
PODCAST_DIR = os.path.expanduser("~/Musik/nerdpodcast.de")

# Globaler Prozess für aktuelle Musikwiedergabe (falls per mpv/ffplay gestartet)
current_music_proc = None
current_playback_type = None  # 'music' or 'podcast'

# Globale Variablen für Modell (werden im Thread initialisiert)
model_en = None
rec_en = None

# Globale Variable für Gemini-Chat-Modus
gemini_mode_active = False

# -------------------------------
# Befehle
# -------------------------------
befehle = {
    "spotify": "env LD_PRELOAD=/usr/local/lib/spotify-adblock.so spotify %U",
    "steam": "steam",
    "brave": "brave-browser",
    "terminal": "gnome-terminal",
    "nautilus": "nautilus",
    "discord": "discord",
    "proton": "protontricks --gui",
    "stardew valley": "steam steam://rungameid/413150",
    "factorio": "steam steam://rungameid/427520",
    "cemu": "/home/papalooi44/Downloads/Cemu_2.6/Cemu",
}

# -------------------------------
# Modell laden
# -------------------------------
def load_model(model_name):
    """Lädt ein Vosk-Modell sicher."""
    model_path = os.path.join(BASE_DIR, "models", model_name)
    
    if not os.path.isdir(model_path):
        raise Exception(f"Modelordner nicht gefunden: {model_path}")
    
    # Prüfe, ob der Ordnerinhalt in einem Unterordner liegt und verschiebe ihn
    contents = os.listdir(model_path)
    if len(contents) == 1 and os.path.isdir(os.path.join(model_path, contents[0])):
        inner = os.path.join(model_path, contents[0])
        for f in os.listdir(inner):
            os.rename(os.path.join(inner, f), os.path.join(model_path, f))
        os.rmdir(inner)
    
    # Überprüche, ob essenzielle Dateien vorhanden sind
    required_files = ["graph/HCLG.fst", "graph/words.txt", "ivector/final.ie"]
    missing_files = []
    for req_file in required_files:
        if not os.path.exists(os.path.join(model_path, req_file)):
            missing_files.append(req_file)
    
    if missing_files:
        print(f"FEHLER: Essenzielle Modelldateien fehlen: {missing_files}")
        print(f"Bitte laden Sie das vollständige Vosk-Modell herunter.")
        raise Exception(f"Unvollständiges Modell: {missing_files}")
    
    if not os.listdir(model_path):
        raise Exception(f"Modelordner ist leer: {model_path}")
    
    # Erstelle Vosk-Modell mit Fehlerbehandlung
    print(f"Lade Vosk-Modell aus: {model_path}")
    try:
        model = vosk.Model(model_path) 
        print(f"Vosk-Modell erfolgreich geladen")
        return model
    except Exception as e:
        print(f"Kritischer Fehler beim Laden des Vosk-Modells: {e}")
        print(f"Dies könnte ein Speicherproblem oder beschädigtes Modell sein.")
        raise

# -------------------------------
# Logging
# -------------------------------
def log(text):
    """Loggt Text in Datei (wenn LOGGING_ENABLED)."""
    if not LOGGING_ENABLED:
        print(text)
        return
    
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(log_file, "a") as f:
            f.write(f"[{ts}] {text}\n")
    except Exception:
        pass  # Fehler beim Schreiben ignorieren
    print(text)

# -------------------------------
# Programm starten
# -------------------------------
def start_program(cmd):
    """Startet ein Programm sicher mit Shell-Command."""
    if not cmd or not isinstance(cmd, str):
        log(f"Ungültiger Befehl: {cmd}")
        return False
    
    try:
        # Nutze shell=False wenn möglich, aber mit shell=True für komplexe Commands
        # Setze einen stdout/stderr Redirect um Crashes zu vermeiden
        subprocess.Popen(
            cmd, 
            shell=True, 
            env=os.environ,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            preexec_fn=None if sys.platform == "win32" else os.setsid
        )
        log(f"Programm gestartet: {cmd}")
        return True
    except Exception as e:
        log(f"Fehler beim Starten von '{cmd}': {e}")
        return False

# -------------------------------
# Musik-Funktionen
# -------------------------------
def play_random_music():
    """Wählt eine zufällige Audiodatei aus `MUSIC_DIR` und spielt sie ab."""
    global current_playback_type
    current_playback_type = 'music'
    return play_random_media(MUSIC_DIR, "Musik")

def play_random_podcast():
    """Wählt eine zufällige Audiodatei aus `PODCAST_DIR` und spielt sie ab."""
    global current_playback_type
    current_playback_type = 'podcast'
    return play_random_media(PODCAST_DIR, "Podcast")

def play_random_media(directory, media_type):
    """Wählt eine zufällige Audiodatei aus einem Verzeichnis und spielt sie ab."""
    if not os.path.isdir(directory):
        log(f"{media_type}-Ordner nicht gefunden: {directory}")
        return False

    # Rekursiv alle unterstützten Audio-Dateien sammeln
    files = []
    for root, dirs, filenames in os.walk(directory):
        for fn in filenames:
            if fn.lower().endswith(('.mp3', '.wav', '.ogg', '.flac')):
                files.append(os.path.join(root, fn))

    if not files:
        log(f"Keine Audio-Dateien im Ordner (inkl. Unterordner): {directory}")
        return False

    pick = random.choice(files)
    log(f"Spiele {media_type}: {pick}")

    # Versuche, einen externen Player zu verwenden, damit wir stoppen können
    mpv_path = shutil.which("mpv")
    ffplay_path = shutil.which("ffplay")

    global current_music_proc
    # Wenn mpv verfügbar ist, starte non-blocking
    if mpv_path:
        try:
            current_music_proc = subprocess.Popen(
                [mpv_path, "--no-video", "--quiet", pick],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            return True
        except Exception as e:
            log(f"Fehler beim Starten von mpv: {e}")

    # Ansonsten ffplay nutzen (aus ffmpeg). ffplay braucht -nodisp -autoexit
    if ffplay_path:
        try:
            current_music_proc = subprocess.Popen(
                [ffplay_path, "-nodisp", "-autoexit", "-loglevel", "quiet", pick],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            return True
        except Exception as e:
            log(f"Fehler beim Starten von ffplay: {e}")

    # Fallback: playsound (blocking) — Stoppen wird dann nicht möglich sein
    try:
        playsound(pick)
        return True
    except Exception as e:
        log(f"Fehler beim Abspielen von {media_type} (playsound fallback): {e}")
        return False


def stop_media():
    """Stoppt aktuell laufende Wiedergabe (Musik/Podcast)."""
    global current_music_proc, current_playback_type
    if current_music_proc is None:
        log("Keine aktive Wiedergabe zu stoppen")
        return False
    try:
        current_music_proc.terminate()
        try:
            current_music_proc.wait(timeout=3)
        except Exception:
            current_music_proc.kill()
        current_music_proc = None
        current_playback_type = None  # Reset playback type
        log("Wiedergabe gestoppt")
        return True
    except Exception as e:
        log(f"Fehler beim Stoppen der Wiedergabe: {e}")
        return False

# -------------------------------
# Alte GUI-Funktion (für manuelle Tests)
# -------------------------------
def show_rezepte_gui():
    """Zeigt ein GUI-Fenster zur Rezeptauswahl und Mengenangabe (Nicht-Sprach-Version)."""
    rezepte_list = get_rezepte()
    
    # Hauptfenster
    root = tk.Tk()
    root.title("Rezeptauswahl")
    root.geometry("400x300")
    root.attributes('-topmost', True) 
    
    selected_rezept = tk.StringVar()
    
    # Label
    label = tk.Label(root, text="Wähle ein Rezept:", font=("Arial", 12, "bold"))
    label.pack(pady=10)
    
    # Rezept-Listbox
    listbox = tk.Listbox(root, font=("Arial", 11), height=6, width=40)
    for rezept in rezepte_list:
        listbox.insert(tk.END, rezept)
    listbox.pack(pady=10)
    
    def on_select():
        selection = listbox.curselection()
        if selection:
            rezept = listbox.get(selection[0])
            menge_str = simpledialog.askstring(
                "Menge eingeben",
                f"Menge für {rezept}:\n(Standard: 1)",
                parent=root
            )
            
            if menge_str is not None:
                if not menge_str.strip():
                    menge_str = "1"
                
                if ist_zahl(menge_str):
                    rezept_data = get_rezept_zutaten(rezept, menge_str)
                    result_text = format_rezept(rezept_data)
                    
                    # Ergebnis-Fenster
                    result_window = tk.Toplevel(root)
                    result_window.title(rezept)
                    result_window.geometry("600x500")
                    
                    text_widget = tk.Text(result_window, font=("Courier", 10), wrap=tk.WORD)
                    text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
                    text_widget.insert(tk.END, result_text)
                    text_widget.config(state=tk.DISABLED)
                    
                    scrollbar = tk.Scrollbar(text_widget)
                    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
                    text_widget.config(yscrollcommand=scrollbar.set)
                    scrollbar.config(command=text_widget.yview)
                    
                    log(f"Rezept angezeigt: {rezept} (Menge: {menge_str})")
                else:
                    messagebox.showerror("Fehler", "Bitte geben Sie eine gültige Zahl ein.", parent=root)
        else:
            messagebox.showwarning("Hinweis", "Bitte wähle ein Rezept aus.", parent=root)
    
    # Button
    btn = tk.Button(root, text="Rezept anzeigen", font=("Arial", 11), command=on_select, bg="lightblue")
    btn.pack(pady=10)
    
    root.mainloop()
    return True

# -------------------------------
# GUI-Funktionen für Main-Thread (via Queue)
# -------------------------------
def show_rezept_selection_window(rezepte_list):
    """Erstellt Rezeptauswahl-Fenster im Main-Thread."""
    window = tk.Toplevel()
    window.title("Rezeptauswahl")
    window.geometry("500x350")
    window.attributes('-topmost', True)
    
    result = {"selected": None, "closed": False}
    
    label = tk.Label(window, text="Verfügbare Rezepte:", font=("Arial", 14, "bold"))
    label.pack(pady=15)
    
    frame = tk.Frame(window)
    frame.pack(pady=10, fill=tk.BOTH, expand=True, padx=20)
    
    for i, rezept in enumerate(rezepte_list, 1):
        rezept_label = tk.Label(
            frame, 
            text=f"{i}. {rezept}", 
            font=("Arial", 12),
            justify=tk.LEFT,
            padx=20,
            pady=10,
            anchor=tk.W
        )
        rezept_label.pack(fill=tk.X)
    
    info_label = tk.Label(
        window, 
        text="Sag die Rezept-Nummer (z.B. 'eins', 'zwei', '1', '2')", 
        font=("Arial", 10, "italic"),
        fg="blue"
    )
    info_label.pack(pady=10)
    
    def on_close():
        result["closed"] = True
        window.destroy()
    
    btn = tk.Button(window, text="Bitte warten...", font=("Arial", 11), 
                   command=on_close, bg="lightgray", height=2)
    btn.pack(pady=10, fill=tk.X, padx=20)
    
    window.protocol("WM_DELETE_WINDOW", on_close)
    
    return window, result


def show_menge_window(found_rezept):
    """Erstellt Mengen-Fenster im Main-Thread."""
    window = tk.Toplevel()
    window.title("Mengenabfrage")
    window.geometry("500x250")
    window.attributes('-topmost', True)
    
    result = {"menge": None, "closed": False}
    
    label = tk.Label(window, text=f"Rezept: {found_rezept}", font=("Arial", 14, "bold"))
    label.pack(pady=15)
    
    question = tk.Label(window, text="Wie viele Portionen?", font=("Arial", 12))
    question.pack(pady=10)
    
    info_label = tk.Label(
        window, 
        text="Sag die Menge (z.B. 'zwei', 'acht', '1', '5') oder 'ok' für Standard (1)", 
        font=("Arial", 10, "italic"),
        fg="blue"
    )
    info_label.pack(pady=10)
    
    def on_close():
        result["closed"] = True
        window.destroy()
    
    btn = tk.Button(window, text="Bitte warten...", font=("Arial", 11), 
                   command=on_close, bg="lightgray", height=2)
    btn.pack(pady=10, fill=tk.X, padx=20)
    
    window.protocol("WM_DELETE_WINDOW", on_close)
    
    return window, result


def show_rezept_result_window(rezept_name, result_text):
    """Erstellt finales Rezept-Fenster im Main-Thread."""
    window = tk.Toplevel()
    window.title(rezept_name)
    window.attributes('-topmost', True)
    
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
        height=2
    )
    close_btn.pack(fill=tk.X, padx=10, pady=10)
    
    log("Rezept-Fenster angezeigt")
    return window

def read_recipe_aloud(rezept_data):
    """Liest ein Rezept laut vor."""
    log("DEBUG: read_recipe_aloud GESTARTET")
    if not rezept_data:
        return

    speak(f"Das Rezept für {rezept_data['name']}.")
    time.sleep(1)  # Warte, bis TTS-Thread startet
    
    speak("Die Zutaten sind:")
    time.sleep(1)  # Warte, bis TTS-Thread startet
    for zutat in rezept_data['zutaten']:
        speak(zutat)
        time.sleep(1.5)  # Längere Pause für Lesbarkeit

    speak("Die Zubereitung:")
    time.sleep(1)  # Warte, bis TTS-Thread startet
    for i, schritt in enumerate(rezept_data['zubereitung'], 1):
        speak(f"Schritt {i}: {schritt}")
        time.sleep(2)  # Längere Pause zwischen Schritten
    
    log("DEBUG: read_recipe_aloud BEENDET")

# -------------------------------
# Sprachgesteuerte Rezeptauswahl
# -------------------------------
# -------------------------------
# Sprachgesteuerte Rezeptauswahl
# -------------------------------

def show_rezept_by_speech():
    """Fragt per Sprache Rezept-Nummer und Menge ab und zeigt das Ergebnis in einer GUI an."""
    log("DEBUG: show_rezept_by_speech GESTARTET")
    rezepte_list = get_rezepte()
    if not rezepte_list:
        speak("Es sind keine Rezepte verfügbar.")
        return False

    # Zahlwörter Mapping
    zahlworte = {
        "null": "0", "noll": "0", "eins": "1", "one": "1", "ein": "1",
        "zwei": "2", "two": "2", "drei": "3", "three": "3",
        "vier": "4", "four": "4", "fünf": "5", "five": "5",
        "sechs": "6", "six": "6", "sieben": "7", "seven": "7",
        "acht": "8", "eight": "8", "neun": "9", "nine": "9",
        "zehn": "10", "ten": "10",
    }

    def extract_number(text):
        """Extrahiert eine Zahl aus Text (Zahl oder Zahlwort)."""
        text = text.lower().strip()
        words = text.split()
        for word in words:
            if word in zahlworte:
                return int(zahlworte[word])
            if ist_zahl(word):
                return int(float(word))
        return None

    # --- Schritt 1: Rezepte vorlesen ---
    speak("Welches Rezept möchtest du sehen?")
    time.sleep(0.2)
    for i, rezept in enumerate(rezepte_list, 1):
        speak(f"Nummer {i}: {rezept}")
        time.sleep(0.5)

    # --- Schritt 2: Spracheingabe für Rezeptnummer ---
    rezept_input = ""
    if DEBUG:
        rezept_input = input("\nDEBUG > Rezept-Nummer eingeben: ").strip()
    else:
        log("Sag die Rezept-Nummer:")
        if model_en is None:
            log("FEHLER: Spracherkennung nicht verfügbar. Bitte aktiviere DEBUG-Modus.")
            return False
        try:
            proc = subprocess.Popen(["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", "5", "-q"], stdout=subprocess.PIPE)
            rec_rezept = vosk.KaldiRecognizer(model_en, 16000)
            while True:
                data = proc.stdout.read(4096)
                if len(data) == 0: break
                if rec_rezept.AcceptWaveform(data):
                    rezept_input = json.loads(rec_rezept.Result()).get("text", "").lower().strip()
                    log(f"Sprache erkannt: {rezept_input}")
                    break
            if not rezept_input:
                rezept_input = json.loads(rec_rezept.FinalResult()).get("text", "").lower().strip()
                log(f"Sprache (Final): {rezept_input}")
        except Exception as e:
            log(f"Fehler bei Spracherkennung für Rezept: {e}")
            return False

    # Nummer extrahieren
    idx = extract_number(rezept_input)
    if idx is None or idx < 1 or idx > len(rezepte_list):
        log("Ungültige Rezeptnummer erkannt.")
        speak("Ich habe die Rezeptnummer nicht verstanden. Bitte versuche es erneut.")
        return False

    found_rezept = rezepte_list[idx - 1]
    log(f"Rezept ausgewählt: {found_rezept}")
    speak(f"Rezept {found_rezept} ausgewählt.")

    # --- Schritt 3: Menge abfragen ---
    speak("Wie viele Portionen?")
    menge_input = ""
    if DEBUG:
        menge_input = input("DEBUG > Menge eingeben: ").strip().lower()
    else:
        log("Sag die Menge:")
        try:
            proc = subprocess.Popen(["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", "5", "-q"], stdout=subprocess.PIPE)
            rec_menge = vosk.KaldiRecognizer(model_en, 16000)
            while True:
                data = proc.stdout.read(4096)
                if len(data) == 0: break
                if rec_menge.AcceptWaveform(data):
                    menge_input = json.loads(rec_menge.Result()).get("text", "").lower().strip()
                    log(f"Sprache erkannt: {menge_input}")
                    break
            if not menge_input:
                menge_input = json.loads(rec_menge.FinalResult()).get("text", "").lower().strip()
                log(f"Sprache (Final): {menge_input}")
        except Exception as e:
            log(f"Fehler bei Spracherkennung für Menge: {e}")
            menge_input = "1" # Fallback

    # Menge extrahieren
    menge = "1"
    if menge_input and "ok" not in menge_input:
        num = extract_number(menge_input)
        if num is not None:
            menge = str(num)
    
    log(f"Menge: {menge}")
    speak(f"{menge} Portionen.")

    # --- Schritt 4: Rezept-Ergebnis anzeigen ---
    rezept_data = get_rezept_zutaten(found_rezept, menge)
    result_text = format_rezept(rezept_data)
    # GUI-Anzeige in die Queue für den Main-Thread legen
    gui_queue.put(("show_rezept_result", found_rezept, result_text))
    
    # --- Schritt 5: Fragen, ob das Rezept vorgelesen werden soll ---
    speak("Möchtest du, dass ich das Rezept vorlese?")
    read_aloud_input = ""
    if DEBUG:
        read_aloud_input = input("DEBUG > Vorlesen (ja/nein): ").strip().lower()
    else:
        log("Sag 'ja' zum Vorlesen oder warte.")
        try:
            proc = subprocess.Popen(["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", "4", "-q"], stdout=subprocess.PIPE)
            rec_read = vosk.KaldiRecognizer(model_en, 16000)
            while True:
                data = proc.stdout.read(4096)
                if len(data) == 0: break
                if rec_read.AcceptWaveform(data):
                    read_aloud_input = json.loads(rec_read.Result()).get("text", "").lower().strip()
                    log(f"Sprache erkannt: {read_aloud_input}")
                    break
            if not read_aloud_input:
                read_aloud_input = json.loads(rec_read.FinalResult()).get("text", "").lower().strip()
                log(f"Sprache (Final): {read_aloud_input}")
        except Exception as e:
            log(f"Fehler bei Spracherkennung für Vorlesen: {e}")

    if "ja" in read_aloud_input or "yes" in read_aloud_input:
        read_recipe_aloud(rezept_data)
    else:
        log("Rezept wird nicht vorgelesen.")
        speak("Okay.")

    log("DEBUG: show_rezept_by_speech BEENDET")
    return True


# -------------------------------
# Sprachassistent-Thread
# -------------------------------
def process_command(cmd_text):
    """Verarbeitet einen einzelnen Befehlstext."""
    global gemini_mode_active

    if not cmd_text:
        return

    found = False
    
    # Prüfen, ob wir im Gemini-Modus sind
    if gemini_mode_active:
        # Prüfen, ob der Modus beendet werden soll
        if "gemini ende" in cmd_text:
            gemini_mode_active = False
            log("Gemini-Modus beendet.")
            speak("Gemini-Modus beendet.")
            found = True
        else:
            # Ansonsten die Eingabe direkt an Gemini senden
            log(f"Sende an Gemini (Chat-Modus): {cmd_text}")
            gemini_response = ask_gemini(cmd_text)
            speak(gemini_response)
            found = True
    else:
        # Normaler Befehlsmodus
        if "gemini" in cmd_text:
            gemini_mode_active = True
            log("Gemini-Modus aktiviert. Sag 'gemini ende' zum Beenden.")
            speak("Gemini-Modus aktiviert.")
            found = True

        # Stopp-Kommando erkennen
        elif "stopp" in cmd_text or "stop" in cmd_text or "ende" in cmd_text:
            # Stoppe Medien (Musik/Podcast) und auch TTS
            media_stopped = stop_media()
            stop_tts()
            if media_stopped:
                found = True
            else:
                log("Medien/TTS gestoppt")
                found = True

        # Next/Nächsten-Kommando erkennen
        elif "next" in cmd_text or "nächsten" in cmd_text or "nächster" in cmd_text:
            if stop_media():
                if current_playback_type == 'music':
                    log("Spiele nächstes Lied")
                    play_random_music()
                elif current_playback_type == 'podcast':
                    log("Spiele nächsten Podcast")
                    play_random_podcast()
                found = True
        
        # Podcast-Kommando
        elif "podcast" in cmd_text:
            if play_random_podcast():
                found = True

        # Musikkommandos erkennen
        elif any(k in cmd_text for k in [
            "musik", "musik spielen", "musik abspielen", 
            "play music", "music", "play song"
        ]):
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

        # Programme starten (zuerst Custom-Befehle, dann Standard-Befehle)
        else:
            # Prüfe Custom-Befehle aus config.json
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
            
            # Falls kein Custom-Befehl gefunden, prüfe Standard-Befehle
            if not found:
                for key, command in befehle.items():
                    if key in cmd_text:
                        log(f"Starte: {command}")
                        start_program(command)
                        found = True
                        break
    
    if not found:
        log(f"Kein definierter Befehl erkannt für: '{cmd_text}'")

def voice_assistant_loop():
    """Haupt-Loop des Sprachassistenten (läuft in eigenem Thread)."""
    global model_en, rec_en, gemini_mode_active
    
    # Kurze Verzögerung um sicherzustellen, dass Tkinter initialisiert ist
    time.sleep(2)
    
    try:
        # Modell im Thread laden
        print("Lade Vosk-Modell...")
        model_en = load_model("model_en")
        print("Erstelle KaldiRecognizer...")
        rec_en = vosk.KaldiRecognizer(model_en, 16000)
        print("Vosk initialisiert erfolgreich")
    except Exception as e:
        print(f"Fehler beim Laden des Vosk-Modells: {e}")
        print("Der Sprachassistent läuft im DEBUG-Modus (nur Texteingabe).")
        print(f"Setze DEBUG=True um Befehle über die Konsole einzugeben.")
        import traceback
        traceback.print_exc()
        # Im Fehlerfall einfach im DEBUG-Modus weitermachen
        model_en = None
        rec_en = None
    
    print("Sprachassistent gestartet – sag 'Hey Computer'")
    
    while True:
        try:
            text = ""
            
            if DEBUG:
                # Debug-Modus: Texteingabe
                try:
                    prompt = "DEBUG (Gemini)> " if gemini_mode_active else "DEBUG > "
                    text = input(prompt).strip().lower()
                    if not text:
                        continue
                    log(f"DEBUG INPUT: {text}")
                except EOFError:
                    print("End of input detected")
                    break
                except KeyboardInterrupt:
                    print("\nBeendet.")
                    break

                if text == "/test":
                    if not DEBUG:
                        log("Fehler: /test ist nur im DEBUG-Modus verfügbar!")
                        continue
                    # --- Log-Datei-Logik ---
                    log_filename_base = os.path.join(BASE_DIR, "test")
                    log_filename = f"{log_filename_base}.log"
                    counter = 1
                    while os.path.exists(log_filename):
                        log_filename = f"{log_filename_base}{counter}.log"
                        counter += 1
                    
                    print(f"Starte automatisierten Test. Ausgabe wird in '{os.path.basename(log_filename)}' gespeichert.")
                    
                    original_stdout = sys.stdout
                    original_stderr = sys.stderr
                    log_file_handle = open(log_filename, 'w', encoding='utf-8')
                    sys.stdout = log_file_handle
                    sys.stderr = log_file_handle

                    try:
                        # --- Test-Logik ---
                        log("===== STARTE AUTOMATISIERTEN TEST =====")
                        original_gemini_state = gemini_mode_active
                        gemini_mode_active = False

                        test_commands = [
                            "brave",
                            "musik",
                            "stopp",
                            "gemini",
                            "erzähle mir einen witz",
                            "noch einen",
                            "gemini ende",
                        ]
                        for cmd in test_commands:
                            log(f"\n>>> TESTE BEFEHL: {cmd}")
                            process_command(cmd)
                            time.sleep(3)
                        
                        log("\n===== AUTOMATISIERTER TEST BEENDET =====")
                        gemini_mode_active = original_gemini_state
                    
                    finally:
                        sys.stdout = original_stdout
                        sys.stderr = original_stderr
                        log_file_handle.close()
                        print(f"Test beendet. Log-Datei '{os.path.basename(log_filename)}' wurde erstellt.")

                    continue

                elif text == "/config":
                    if not DEBUG:
                        log("Fehler: /config ist nur im DEBUG-Modus verfügbar!")
                        continue
                    log("Öffne Konfigurationsfenster...")
                    show_config_window()
                    continue

                elif text == "/delete":
                    if not DEBUG:
                        log("Fehler: /delete ist nur im DEBUG-Modus verfügbar!")
                        continue
                    log("===== LÖSCHE LOG-DATEIEN =====")
                    deleted_files = []
                    for f in os.listdir(BASE_DIR):
                        if f.startswith("test") and f.endswith(".log"):
                            try:
                                os.remove(os.path.join(BASE_DIR, f))
                                deleted_files.append(f)
                            except Exception as e:
                                log(f"Fehler beim Löschen von {f}: {e}")
                    
                    if os.path.exists(log_file):
                        try:
                            os.remove(log_file)
                            deleted_files.append(os.path.basename(log_file))
                        except Exception as e:
                            log(f"Fehler beim Löschen von {os.path.basename(log_file)}: {e}")
                    
                    if deleted_files:
                        msg = f"Folgende Log-Dateien wurden gelöscht: {', '.join(deleted_files)}"
                        log(msg)
                        speak(msg)
                    else:
                        msg = "Keine Log-Dateien zum Löschen gefunden."
                        log(msg)
                        speak(msg)
                    log("===== LÖSCHEN BEENDET =====")
                    continue

                elif text == "/help":
                    if not DEBUG:
                        log("Fehler: /help ist nur im DEBUG-Modus verfügbar!")
                        continue
                    help_text = """
===== VERFÜGBARE BEFEHLE IM DEBUG-MODUS =====

[SPEZIAL-BEFEHLE]
/help          - Zeigt diese Hilfe
/test          - Führt automatisierten Test durch
/config        - Öffnet Konfigurationsfenster
/delete        - Löscht Log-Dateien

[MUSIK-BEFEHLE]
musik          - Spielt zufällige Musik ab
stopp/stop     - Stoppt Musik
next/nächsten  - Nächstes Lied

[REZEPT-BEFEHLE]
rezepte        - Rezeptauswahl mit Menge und Vorlesen

[GEMINI-BEFEHLE]
gemini         - Aktiviert Gemini-Chat-Modus
gemini ende    - Beendet Gemini-Chat-Modus
"""
                    print(help_text)
                    log(help_text)
                    continue
                
                # Normalen Befehl verarbeiten
                process_command(text)
            else:
                # --- Wake Word Mode (Sprache) ---
                if model_en is None:
                    print("DEBUG: Spracherkennung nicht verfügbar. Aktiviere DEBUG-Modus für Texteingabe.")
                    time.sleep(1)
                    continue
                
                try:
                    proc = subprocess.Popen(
                        ["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", "1", "-q"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE
                    )
                    data = proc.stdout.read(16000 * 2)
                except Exception as e:
                    log(f"Fehler bei Audioaufnahme: {e}")
                    continue

                if rec_en.AcceptWaveform(data):
                    text = json.loads(rec_en.Result()).get("text", "")
                    if text:
                        text = text.lower()
                        log("EN: " + text)

                # Stopp-Kommando kann jederzeit erkannt werden
                if text and ("stopp" in text or "stop" in text):
                    if stop_music():
                        continue

                # Wenn Wake Word erkannt
                if text and "hey computer" in text:
                    cmd_text = ""
                    log("Wake Word erkannt – warte auf Befehl...")
                    
                    # Sound abspielen
                    sound_file = os.path.join(BASE_DIR, "1.wav")
                    if os.path.exists(sound_file):
                        try:
                            playsound(sound_file)
                        except Exception as e:
                            log(f"Fehler beim Abspielen des Sounds: {e}")

                    # Neuer Recognizer für Befehl
                    rec_cmd = vosk.KaldiRecognizer(model_en, 16000)
                    proc_cmd = subprocess.Popen(
                        ["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", "10", "-q"],
                        stdout=subprocess.PIPE
                    )

                    try:
                        while True:
                            data = proc_cmd.stdout.read(4096)
                            if len(data) == 0:
                                break
                            if rec_cmd.AcceptWaveform(data):
                                cmd_text = json.loads(rec_cmd.Result()).get("text", "").lower().strip()
                                log(f"Befehl erkannt: {cmd_text}")
                                break
                    except Exception as e:
                        log(f"Fehler beim Befehl empfangen: {e}")

                    # Fallback auf PartialResult
                    if not cmd_text:
                        partial = json.loads(rec_cmd.PartialResult()).get("text", "").lower().strip()
                        if partial:
                            cmd_text = partial
                            log(f"Befehl (Partial): {cmd_text}")

                    process_command(cmd_text)
        
        except KeyboardInterrupt:
            print("\nSprachassistent beendet.")
            break
        except Exception as e:
            print(f"Fehler in voice_assistant_loop: {e}")
            time.sleep(1)

# -------------------------------
# Main-Thread: Tkinter GUI-Manager
# -------------------------------
def main():
    """Main-Thread verwaltet Tkinter und verarbeitet GUI-Queue."""
    global gui_response_queue
    
    print("[MAIN] Initialisiere Tkinter...")
    try:
        root = tk.Tk()
        root.withdraw()  # Verstecke Haupt-Fenster
        root.protocol("WM_DELETE_WINDOW", lambda: None)  # Verhindere Schließen des Hauptfensters
    except Exception as e:
        print(f"Fehler bei Tkinter-Initialisierung: {e}")
        return
    
    # Flag für Initial-Setup
    setup_done = False
    setup_scheduled = False
    
    def do_setup():
        """Führt Setup durch, wenn nötig."""
        nonlocal setup_done, setup_scheduled
        if not os.path.exists(CONFIG_FILE):
            print("[BOOT] config.json nicht gefunden - öffne Setup-Fenster...")
            try:
                show_initial_setup_window()
            except Exception as e:
                print(f"Fehler im Setup-Fenster: {e}")
                import traceback
                traceback.print_exc()
                # Erstelle Standard-Config
                default_config = {
                    "debug_mode": False,
                    "tts_enabled": True,
                    "logging_enabled": True,
                    "music_paths": [DEFAULT_MUSIC_PATH],
                    "custom_commands": {}
                }
                save_config(default_config)
        setup_done = True
        setup_scheduled = False
    
    print("[MAIN] Starte Sprachassistent-Thread...")
    # Starte Sprachassistent in separatem Thread
    assistant_thread = threading.Thread(target=voice_assistant_loop, daemon=False)
    assistant_thread.start()
    
    print("[MAIN] Starte GUI-Queue-Verarbeitung...")
    # GUI-Queue verarbeiten
    def process_gui_queue():
        nonlocal setup_done, setup_scheduled
        try:
            # Führe Setup aus beim ersten Durchlauf (verzögert)
            if not setup_done and not setup_scheduled:
                setup_scheduled = True
                print("[MAIN] Plane Setup für 1000ms...")
                root.after(1000, do_setup)  # Verzögere Setup um 1s nach Tkinter-Init
                return
            
            while not gui_queue.empty():
                task = gui_queue.get_nowait()
                
                if task[0] == "show_rezept_selection":
                    rezepte_list = task[1]
                    window, result = show_rezept_selection_window(rezepte_list)
                    gui_response_queue.put((window, result))
                
                elif task[0] == "show_menge":
                    found_rezept = task[1]
                    window, result = show_menge_window(found_rezept)
                    gui_response_queue.put((window, result))
                
                elif task[0] == "show_rezept_result":
                    rezept_name = task[1]
                    result_text = task[2]
                    show_rezept_result_window(rezept_name, result_text)
                
                elif task[0] == "close_window":
                    window = task[1]
                    try:
                        window.destroy()
                    except:
                        pass
        
        except queue.Empty:
            pass
        except Exception as e:
            print(f"Fehler in process_gui_queue: {e}")
        
        # Wiederhole alle 100ms wenn Hauptfenster noch existiert
        try:
            root.after(100, process_gui_queue)
        except:
            pass
    
    # Starte Queue-Verarbeitung
    root.after(100, process_gui_queue)
    
    try:
        # Tkinter Main-Loop
        root.mainloop()
    except KeyboardInterrupt:
        print("\nProgramm beendet.")
    except Exception as e:
        print(f"Fehler in main: {e}")


if __name__ == "__main__":
    main()
    