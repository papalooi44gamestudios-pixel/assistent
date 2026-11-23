import datetime
import math
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any, Callable, Dict, List, Optional

try:
    import customtkinter as ctk  # type: ignore[import-not-found]

    HAS_CTK = True
except ImportError:
    ctk = None  # type: ignore[assignment]
    HAS_CTK = False

from config_manager import (
    AGENT_FILE,
    DEFAULT_MUSIC_PATH,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_PIPER_MODEL,
    export_custom_commands_to_file,
    export_wakewords_to_file,
    get_default_config,
    load_agent_instructions,
    load_config,
    load_custom_commands_from_file,
    load_wakewords_from_file,
    log,
    normalize_custom_commands,
    normalize_wakewords,
    save_agent_instructions,
    save_config,
    shutdown_event,
)
from rezepte import format_rezept, get_rezept_zutaten, get_rezepte, ist_zahl

# Anthrazit / Dunkelblau / Rot Farbpalette
HUD_BG = "#12161d"
HUD_PANEL = "#191f2a"
HUD_PANEL_ALT = "#0e1a2b"
HUD_BORDER = "#2a3548"
HUD_NAVY = "#132944"
HUD_NAVY_BRIGHT = "#1d4ed8"
HUD_BLUE_SOFT = "#38bdf8"
HUD_RED = "#e11d48"
HUD_RED_BRIGHT = "#fb7185"
HUD_RED_DARK = "#4c1122"
HUD_RED_HOVER = "#701631"
HUD_CRIMSON_GLOW = "#f43f5e"
HUD_TEXT = "#f1f5f9"
HUD_MUTED = "#94a3b8"

if HAS_CTK and ctk is not None:
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")


def create_app_root() -> Any:
    if HAS_CTK and ctk is not None:
        root = ctk.CTk()
    else:
        root = tk.Tk()
    try:
        root.configure(bg=HUD_BG)
    except Exception:
        pass
    return root


def create_toplevel(
    parent: Any = None, title: str = "", geometry: str = "600x450"
) -> Any:
    if HAS_CTK and ctk is not None:
        win = ctk.CTkToplevel(parent) if parent is not None else ctk.CTkToplevel()
    else:
        win = tk.Toplevel(parent) if parent is not None else tk.Toplevel()
    if title:
        win.title(title)
    if geometry:
        win.geometry(geometry)
    try:
        win.configure(bg=HUD_BG)
    except Exception:
        pass
    try:
        win.attributes("-topmost", True)
    except Exception:
        pass
    return win


def make_frame(parent: Any, fg_color: Optional[str] = None) -> Any:
    target_color = fg_color or HUD_PANEL
    if HAS_CTK and ctk is not None:
        return ctk.CTkFrame(
            parent,
            fg_color=target_color,
            border_width=1,
            border_color=HUD_BORDER,
            corner_radius=10,
        )
    return tk.Frame(
        parent,
        bg=target_color,
        highlightbackground=HUD_BORDER,
        highlightthickness=1,
    )


def make_label(
    parent: Any,
    text: str,
    font_size: int = 12,
    bold: bool = False,
    text_color: Optional[str] = None,
    bg_color: Optional[str] = None,
) -> Any:
    weight = "bold" if bold else "normal"
    fg = text_color or HUD_TEXT
    if HAS_CTK and ctk is not None:
        kwargs: Dict[str, Any] = {
            "text": text,
            "font": ctk.CTkFont(family="DejaVu Sans Mono", size=font_size, weight=weight),
            "text_color": fg,
        }
        if bg_color is not None:
            kwargs["fg_color"] = bg_color
        return ctk.CTkLabel(parent, **kwargs)
    return tk.Label(
        parent,
        text=text,
        font=("DejaVu Sans Mono", font_size, "bold" if bold else "normal"),
        bg=bg_color or HUD_PANEL,
        fg=fg,
    )


def make_button(
    parent: Any,
    text: str,
    command: Any,
    font_size: int = 11,
    bold: bool = False,
    fg_color: Optional[str] = None,
    hover_color: Optional[str] = None,
    width: int = 0,
    height: int = 34,
) -> Any:
    weight = "bold" if bold else "normal"
    fill = fg_color or HUD_NAVY
    hover = hover_color or "#1c3c63"
    if HAS_CTK and ctk is not None:
        kwargs: Dict[str, Any] = {
            "text": text,
            "command": command,
            "font": ctk.CTkFont(family="DejaVu Sans Mono", size=font_size, weight=weight),
            "height": height,
            "fg_color": fill,
            "hover_color": hover,
            "border_width": 1,
            "border_color": HUD_RED,
            "text_color": HUD_TEXT,
            "corner_radius": 8,
        }
        if width > 0:
            kwargs["width"] = width
        return ctk.CTkButton(parent, **kwargs)

    btn_kwargs: Dict[str, Any] = {
        "text": text,
        "command": command,
        "font": ("DejaVu Sans Mono", font_size, "bold" if bold else "normal"),
        "bg": fill,
        "fg": HUD_TEXT,
        "activebackground": hover,
        "activeforeground": HUD_RED_BRIGHT,
        "highlightbackground": HUD_RED,
        "relief": tk.FLAT,
    }
    if width > 0:
        btn_kwargs["width"] = max(8, width // 9)
    return tk.Button(parent, **btn_kwargs)


def make_entry(
    parent: Any,
    textvariable: Optional[Any] = None,
    width: int = 320,
    placeholder: str = "",
) -> Any:
    if HAS_CTK and ctk is not None:
        kwargs: Dict[str, Any] = {
            "width": width,
            "fg_color": HUD_PANEL_ALT,
            "border_color": HUD_BORDER,
            "text_color": HUD_TEXT,
        }
        if textvariable is not None:
            kwargs["textvariable"] = textvariable
        if placeholder:
            kwargs["placeholder_text"] = placeholder
        return ctk.CTkEntry(parent, **kwargs)

    kwargs_tk: Dict[str, Any] = {
        "font": ("DejaVu Sans Mono", 11),
        "width": max(15, width // 10),
        "bg": HUD_PANEL_ALT,
        "fg": HUD_TEXT,
        "insertbackground": HUD_RED_BRIGHT,
        "relief": tk.FLAT,
    }
    if textvariable is not None:
        kwargs_tk["textvariable"] = textvariable
    return tk.Entry(parent, **kwargs_tk)


def make_checkbox(
    parent: Any, text: str, variable: Any, font_size: int = 12
) -> Any:
    if HAS_CTK and ctk is not None:
        return ctk.CTkCheckBox(
            parent,
            text=text,
            variable=variable,
            font=ctk.CTkFont(family="DejaVu Sans Mono", size=font_size),
            text_color=HUD_TEXT,
            fg_color=HUD_RED,
            hover_color=HUD_RED_HOVER,
            border_color=HUD_BORDER,
        )
    return tk.Checkbutton(
        parent,
        text=text,
        variable=variable,
        font=("DejaVu Sans Mono", font_size),
        bg=HUD_PANEL,
        fg=HUD_TEXT,
        selectcolor=HUD_PANEL_ALT,
        activebackground=HUD_PANEL,
        activeforeground=HUD_RED_BRIGHT,
    )


def make_tabview(parent: Any) -> Any:
    if HAS_CTK and ctk is not None:
        return ctk.CTkTabview(
            parent,
            fg_color=HUD_PANEL,
            border_width=1,
            border_color=HUD_BORDER,
            segmented_button_fg_color=HUD_PANEL_ALT,
            segmented_button_selected_color=HUD_RED_DARK,
            segmented_button_selected_hover_color=HUD_RED_HOVER,
            text_color=HUD_TEXT,
        )
    style = ttk.Style()
    style.theme_use("default")
    style.configure(
        "TNotebook", background=HUD_BG, borderwidth=0, tabmargins=[2, 5, 2, 0]
    )
    style.configure(
        "TNotebook.Tab",
        background=HUD_PANEL_ALT,
        foreground=HUD_MUTED,
        padding=[12, 6],
        font=("DejaVu Sans Mono", 10, "bold"),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", HUD_RED_DARK)],
        foreground=[("selected", HUD_RED_BRIGHT)],
    )
    return ttk.Notebook(parent)


def add_tab(tabview: Any, name: str) -> Any:
    if HAS_CTK and ctk is not None and hasattr(tabview, "add"):
        return tabview.add(name)
    frame = tk.Frame(tabview, bg=HUD_PANEL)
    tabview.add(frame, text=name)
    return frame


def make_listbox_with_scrollbar(
    parent: Any, height: int = 8
) -> tuple[Any, tk.Listbox]:
    container = make_frame(parent, fg_color=HUD_PANEL_ALT)
    container.pack(fill=tk.BOTH, expand=True, padx=14, pady=8)

    sb = tk.Scrollbar(container, bg=HUD_PANEL, troughcolor=HUD_BG)
    sb.pack(side=tk.RIGHT, fill=tk.Y)

    lb = tk.Listbox(
        container,
        font=("DejaVu Sans Mono", 10),
        yscrollcommand=sb.set,
        bg=HUD_BG,
        fg=HUD_RED_BRIGHT,
        selectbackground=HUD_NAVY,
        selectforeground="#ffffff",
        highlightthickness=0,
        relief=tk.FLAT,
        height=height,
        selectmode=tk.SINGLE,
    )
    lb.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=4, pady=4)
    sb.config(command=lb.yview)
    return container, lb


class ActivityMonitorWindow:
    """HUD-Oberfläche mit großem waberndem Orb in der Mitte, Wakeword-Indikator und Debug-gesteuerten Logs."""

    PHASES = ["LAUSCHEN", "VERSTEHEN", "AGENT / AKTION", "AUSGABE"]

    def __init__(
        self,
        parent: Any,
        on_open_config: Callable[[], None],
        on_open_rezepte: Callable[[], None],
        on_stop_all: Callable[[], None],
    ) -> None:
        self.on_open_config = on_open_config
        self.on_open_rezepte = on_open_rezepte
        self.on_stop_all = on_stop_all

        self._anim_phase = 0.0
        self._wave_color = HUD_RED_BRIGHT
        self._pulse_speed = 1.0
        self._active_phase_key = "LAUSCHEN"

        # Output-/System-Welle
        self._speaking_active = False
        self._voice_amp_target = 6.0
        self._voice_amp_current = 6.0

        # User-Input-Audiowelle
        self._input_active = False
        self._input_amp_target = 4.0
        self._input_amp_current = 4.0

        # Wakeword-Zustand: False = muss noch gesagt werden, True = wurde erkannt
        self._wakeword_detected = False
        self._wakeword_label = "WAKEWORD NÖTIG (BITTE SAGEN)"

        # Logs / Aktions-Sequenz nur im Debug-Modus anzeigen
        self._debug_mode = bool(load_config().get("debug_mode", False))
        self._anim_after_id: Optional[str] = None

        self.window = create_toplevel(
            parent,
            title="A.E.G.I.S. // ANTHRACITE-CRIMSON-NAVY HUD",
            geometry="940x700",
        )
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

        top_bar = make_frame(self.window, fg_color=HUD_PANEL)
        top_bar.pack(fill=tk.X, padx=14, pady=(14, 8))

        self.core_indicator = make_label(
            top_bar,
            text="◈ NEURAL CORE ONLINE",
            font_size=14,
            bold=True,
            text_color=HUD_RED_BRIGHT,
            bg_color=HUD_PANEL,
        )
        self.core_indicator.pack(side=tk.LEFT, padx=14, pady=10)

        self.agent_badge = make_label(
            top_bar,
            text="AGENT.MD: AKTIV",
            font_size=10,
            bold=True,
            text_color=HUD_BLUE_SOFT,
            bg_color=HUD_PANEL_ALT,
        )
        self.agent_badge.pack(side=tk.LEFT, padx=6, pady=10)

        self.wakeword_badge = make_label(
            top_bar,
            text="◉ WAKEWORD NÖTIG",
            font_size=10,
            bold=True,
            text_color=HUD_RED_BRIGHT,
            bg_color=HUD_RED_DARK,
        )
        self.wakeword_badge.pack(side=tk.LEFT, padx=6, pady=10)

        self.debug_badge = make_label(
            top_bar,
            text="DEBUG LOGS: AN" if self._debug_mode else "DEBUG LOGS: AUS",
            font_size=9,
            bold=True,
            text_color=HUD_BLUE_SOFT if self._debug_mode else HUD_MUTED,
            bg_color=HUD_PANEL_ALT,
        )
        self.debug_badge.pack(side=tk.LEFT, padx=6, pady=10)

        self.mode_badge = make_label(
            top_bar,
            text="[ BEREIT ]",
            font_size=12,
            bold=True,
            text_color=HUD_RED_BRIGHT,
            bg_color=HUD_PANEL,
        )
        self.mode_badge.pack(side=tk.RIGHT, padx=14, pady=10)

        # Zentraler Bereich mit großem waberndem Orb in der Mitte
        orb_stage = make_frame(self.window, fg_color=HUD_PANEL)
        orb_stage.pack(fill=tk.BOTH, expand=True, padx=14, pady=6)

        ww_banner_row = tk.Frame(orb_stage, bg=HUD_PANEL)
        ww_banner_row.pack(fill=tk.X, padx=16, pady=(10, 2))

        make_label(
            ww_banner_row,
            text="WAKEWORD-STATUS:",
            font_size=9,
            bold=True,
            text_color=HUD_MUTED,
            bg_color=HUD_PANEL,
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.wakeword_status_label = make_label(
            ww_banner_row,
            text="● WAKEWORD NOCH NICHT GESAGT — BITTE WAKEWORD SPRECHEN",
            font_size=10,
            bold=True,
            text_color=HUD_RED_BRIGHT,
            bg_color=HUD_RED_DARK,
        )
        self.wakeword_status_label.pack(side=tk.LEFT)

        self.orb_canvas = tk.Canvas(
            orb_stage,
            width=540,
            height=260,
            bg=HUD_PANEL_ALT,
            highlightbackground=HUD_BORDER,
            highlightthickness=1,
        )
        self.orb_canvas.pack(fill=tk.BOTH, expand=True, padx=16, pady=6)

        self.current_task_label = make_label(
            orb_stage,
            text="Synchronisiere Neural-Kern und agent.md...",
            font_size=14,
            bold=True,
            text_color=HUD_RED_BRIGHT,
            bg_color=HUD_PANEL,
        )
        self.current_task_label.pack(pady=(2, 2))

        self.substatus_label = make_label(
            orb_stage,
            text="Warte auf Wakeword, Spracheingabe oder Agent-Befehl.",
            font_size=10,
            text_color=HUD_TEXT,
            bg_color=HUD_PANEL,
        )
        self.substatus_label.pack(pady=(0, 10))

        stepper_card = make_frame(self.window, fg_color=HUD_PANEL)
        stepper_card.pack(fill=tk.X, padx=14, pady=6)

        self.phase_labels: Dict[str, Any] = {}
        for idx, phase in enumerate(self.PHASES):
            lbl = make_label(
                stepper_card,
                text=f"◇ {phase}",
                font_size=10,
                bold=True,
                text_color=HUD_MUTED,
                bg_color=HUD_PANEL,
            )
            lbl.pack(
                side=tk.LEFT,
                padx=(16 if idx == 0 else 12, 12),
                pady=9,
            )
            self.phase_labels[phase] = lbl

        self.split_row = tk.Frame(self.window, bg=HUD_BG)
        self.split_row.pack(fill=tk.BOTH, expand=True, padx=14, pady=6)

        self.left_card = make_frame(self.split_row, fg_color=HUD_PANEL)
        self.left_card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        make_label(
            self.left_card,
            text="▸ KI-ANTWORT / AGENT-AUSGABE",
            font_size=11,
            bold=True,
            text_color=HUD_RED_BRIGHT,
            bg_color=HUD_PANEL,
        ).pack(anchor=tk.W, padx=14, pady=(10, 6))

        if HAS_CTK and ctk is not None:
            self.response_box = ctk.CTkTextbox(
                self.left_card,
                font=ctk.CTkFont(family="DejaVu Sans Mono", size=12),
                fg_color=HUD_BG,
                text_color=HUD_TEXT,
                border_width=1,
                border_color=HUD_BORDER,
            )
            self.response_box.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 14))
            self.response_box.insert(
                "1.0",
                "// SYSTEM BEREIT\n// Kein aktiver Output. Sage Wakeword oder aktiviere den AI-Agenten ('ki').",
            )
            self.response_box.configure(state="disabled")
        else:
            self.response_box = tk.Text(
                self.left_card,
                font=("DejaVu Sans Mono", 11),
                wrap=tk.WORD,
                bg=HUD_BG,
                fg=HUD_TEXT,
                relief=tk.FLAT,
            )
            self.response_box.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 14))
            self.response_box.insert(
                tk.END,
                "// SYSTEM BEREIT\n// Kein aktiver Output. Sage Wakeword oder aktiviere den AI-Agenten ('ki').",
            )
            self.response_box.config(state=tk.DISABLED)

        # Log-/Aktions-Sequenz-Karte (nur bei aktivem Debug-Modus sichtbar)
        self.right_card = make_frame(self.split_row, fg_color=HUD_PANEL)
        make_label(
            self.right_card,
            text="▸ DEBUG LOGS / AKTIONS-SEQUENZ",
            font_size=11,
            bold=True,
            text_color=HUD_BLUE_SOFT,
            bg_color=HUD_PANEL,
        ).pack(anchor=tk.W, padx=14, pady=(10, 4))

        _, self.steps_listbox = make_listbox_with_scrollbar(self.right_card, height=7)

        bottom_bar = make_frame(self.window, fg_color=HUD_PANEL)
        bottom_bar.pack(fill=tk.X, padx=14, pady=(6, 14))

        make_button(
            bottom_bar,
            text="⚙ KONFIG & AGENT.MD",
            command=self.on_open_config,
            fg_color=HUD_NAVY,
            hover_color="#1b3b63",
            width=195,
        ).pack(side=tk.LEFT, padx=(12, 6), pady=10)

        make_button(
            bottom_bar,
            text="◈ REZEPTE",
            command=self.on_open_rezepte,
            fg_color=HUD_NAVY,
            hover_color="#1b3b63",
            width=125,
        ).pack(side=tk.LEFT, padx=6, pady=10)

        make_button(
            bottom_bar,
            text="■ STOPP",
            command=self.on_stop_all,
            fg_color=HUD_RED_DARK,
            hover_color=HUD_RED_HOVER,
            width=110,
        ).pack(side=tk.LEFT, padx=6, pady=10)

        self.clear_logs_btn = make_button(
            bottom_bar,
            text="LOGS LEEREN",
            command=self.clear_steps,
            fg_color=HUD_PANEL_ALT,
            hover_color=HUD_NAVY,
            width=145,
        )

        self.refresh_agent_badge()
        self.set_debug_mode(self._debug_mode)
        self.set_wakeword_state(False)
        self.set_state(
            badge="BEREIT",
            activity="Neural-Kern initialisiert",
            detail="Wakeword noch nicht erkannt – bitte Wakeword sprechen.",
            phase="Lauschen",
        )
        self._animate_hud()

    def set_debug_mode(self, enabled: bool) -> None:
        """Blendet Logs/Aktions-Sequenz nur im Debug-Modus ein."""
        self._debug_mode = bool(enabled)
        try:
            self.debug_badge.configure(
                text="DEBUG LOGS: AN" if self._debug_mode else "DEBUG LOGS: AUS",
                text_color=HUD_BLUE_SOFT if self._debug_mode else HUD_MUTED,
            )
        except Exception:
            pass

        try:
            if self._debug_mode:
                self.left_card.pack_configure(padx=(0, 6))
                self.right_card.pack(
                    side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 0)
                )
                self.clear_logs_btn.pack(side=tk.RIGHT, padx=(6, 12), pady=10)
            else:
                self.right_card.pack_forget()
                self.clear_logs_btn.pack_forget()
                self.left_card.pack_configure(padx=0)
        except Exception:
            pass

    def refresh_agent_badge(self) -> None:
        exists = os.path.exists(AGENT_FILE)
        label = "AGENT.MD: GELADEN" if exists else "AGENT.MD: NEU ERSTELLT"
        color = HUD_BLUE_SOFT if exists else HUD_RED_BRIGHT
        try:
            self.agent_badge.configure(text=label, text_color=color)
        except Exception:
            pass

    def set_wakeword_state(self, detected: bool, label: str = "") -> None:
        """Setzt den klaren Wakeword-Indikator: erkannt vs. muss noch gesagt werden."""
        self._wakeword_detected = bool(detected)
        if detected:
            badge_txt = (
                f"✔ {label.strip().upper()}"
                if label.strip()
                else "✔ WAKEWORD ERKANNT"
            )
            banner_txt = (
                f"● WAKEWORD ERKANNT ({label.strip()}) — BEFEHL / ANFRAGE AKTIV"
                if label.strip()
                else "● WAKEWORD ERKANNT — BEFEHL / ANFRAGE JETZT EINSPROCHEN"
            )
            badge_fg = HUD_BLUE_SOFT
            badge_bg = HUD_NAVY
            banner_fg = HUD_BLUE_SOFT
            banner_bg = HUD_NAVY
        else:
            badge_txt = (
                f"◉ {label.strip().upper()}"
                if label.strip()
                else "◉ WAKEWORD NÖTIG"
            )
            banner_txt = (
                f"● {label.strip()} — BITTE WAKEWORD SAGEN"
                if label.strip()
                else "● WAKEWORD NOCH NICHT GESAGT — BITTE WAKEWORD SPRECHEN"
            )
            badge_fg = HUD_RED_BRIGHT
            badge_bg = HUD_RED_DARK
            banner_fg = HUD_RED_BRIGHT
            banner_bg = HUD_RED_DARK

        self._wakeword_label = banner_txt
        try:
            self.wakeword_badge.configure(
                text=badge_txt, text_color=badge_fg, bg_color=badge_bg
            )
        except Exception:
            try:
                self.wakeword_badge.configure(text=badge_txt, fg=badge_fg, bg=badge_bg)
            except Exception:
                pass
        try:
            self.wakeword_status_label.configure(
                text=banner_txt, text_color=banner_fg, bg_color=banner_bg
            )
        except Exception:
            try:
                self.wakeword_status_label.configure(
                    text=banner_txt, fg=banner_fg, bg=banner_bg
                )
            except Exception:
                pass

    def set_speaking_active(self, active: bool) -> None:
        """Aktiviert oder dämpft die Ausgabe-/System-Wellen am Orb."""
        self._speaking_active = bool(active)
        self._voice_amp_target = 24.0 if self._speaking_active else 4.0

    def set_input_active(self, active: bool, level: Optional[float] = None) -> None:
        """Aktiviert oder steuert die User-Input-Wellen am Orb."""
        self._input_active = bool(active)
        if level is not None:
            clamped = max(0.0, min(1.0, float(level)))
            self._input_amp_target = 4.0 + clamped * 24.0
        else:
            self._input_amp_target = 22.0 if self._input_active else 3.0

    def pulse_input(self, level: float = 0.85) -> None:
        """Kurzer Ausschlag der User-Input-Welle bei erkanntem Sprach-/Text-Input."""
        self.set_input_active(True, level=level)
        try:
            self.window.after(650, lambda: self.set_input_active(False))
        except Exception:
            pass

    def _animate_hud(self) -> None:
        if shutdown_event.is_set():
            return
        try:
            if self.window.winfo_exists():
                speed_mult = (
                    1.75
                    if (self._speaking_active or self._input_active)
                    else 1.0
                )
                self._anim_phase += 0.14 * self._pulse_speed * speed_mult
                self._voice_amp_current += (
                    self._voice_amp_target - self._voice_amp_current
                ) * 0.25
                self._input_amp_current += (
                    self._input_amp_target - self._input_amp_current
                ) * 0.30
                self._draw_visualizer()
                self._anim_after_id = self.window.after(40, self._animate_hud)
        except Exception:
            pass

    def _build_orb_polygon(
        self,
        cx: float,
        cy: float,
        base_r: float,
        wobble_amp: float,
        freq: int,
        phase_shift: float,
        steps: int = 72,
    ) -> List[float]:
        pts: List[float] = []
        for i in range(steps):
            ang = (2.0 * math.pi * i) / steps
            wobble = (
                wobble_amp * 0.65 * math.sin(freq * ang + self._anim_phase + phase_shift)
                + wobble_amp
                * 0.35
                * math.cos((freq + 2) * ang - self._anim_phase * 1.35 + phase_shift)
            )
            r = max(12.0, base_r + wobble)
            pts.append(cx + r * math.cos(ang))
            pts.append(cy + r * math.sin(ang))
        return pts

    def _draw_visualizer(self) -> None:
        c = self.orb_canvas
        c.delete("all")
        w = max(320, c.winfo_width() or 540)
        h = max(180, c.winfo_height() or 260)

        for gx in range(0, w + 1, 32):
            c.create_line(gx, 0, gx, h, fill="#162233", width=1)
        for gy in range(0, h + 1, 28):
            c.create_line(0, gy, w, gy, fill="#162233", width=1)

        cx = w / 2.0
        cy = h / 2.0
        max_orb_r = min(w, h) * 0.26

        ww_color = HUD_BLUE_SOFT if self._wakeword_detected else HUD_RED_BRIGHT
        outer_color = HUD_NAVY_BRIGHT if self._wakeword_detected else HUD_RED

        # Äußere wabernde Kontur (Input + System)
        combined_wobble = (
            max(3.5, self._input_amp_current * 0.55)
            + max(3.5, self._voice_amp_current * 0.45)
        )
        outer_pts = self._build_orb_polygon(
            cx,
            cy,
            base_r=max_orb_r + 14.0,
            wobble_amp=combined_wobble,
            freq=5,
            phase_shift=0.0,
        )
        c.create_polygon(
            outer_pts,
            outline=outer_color,
            fill="#111d2e",
            width=2,
            smooth=True,
        )

        # Mittlere wabernde Welle (User-Input in Dunkel-/Hellblau)
        in_pts = self._build_orb_polygon(
            cx,
            cy,
            base_r=max_orb_r,
            wobble_amp=max(3.0, self._input_amp_current * 0.65),
            freq=7,
            phase_shift=1.1,
        )
        c.create_polygon(
            in_pts,
            outline=HUD_BLUE_SOFT if self._input_active else "#3b6998",
            fill=HUD_NAVY if self._wakeword_detected else "#1b1624",
            width=2,
            smooth=True,
        )

        # Innerer wabernder Kern (KI-/TTS-Ausgabe in Rot)
        out_pts = self._build_orb_polygon(
            cx,
            cy,
            base_r=max_orb_r * 0.62,
            wobble_amp=max(2.5, self._voice_amp_current * 0.60),
            freq=4,
            phase_shift=2.3,
        )
        c.create_polygon(
            out_pts,
            outline=self._wave_color if self._speaking_active else HUD_RED,
            fill=HUD_RED_DARK if not self._speaking_active else HUD_RED_HOVER,
            width=2,
            smooth=True,
        )

        # Zentraler Wakeword-Zustand im Orb
        state_title = (
            "WAKEWORD ERKANNT" if self._wakeword_detected else "WAKEWORD NÖTIG"
        )
        state_sub = (
            "IN: AKTIV" if self._input_active else ("OUT: SPRICHT" if self._speaking_active else "WARTE AUF WAKEWORD")
        )
        c.create_text(
            cx,
            cy - 7,
            text=state_title,
            fill=HUD_TEXT,
            font=("DejaVu Sans Mono", 10, "bold"),
        )
        c.create_text(
            cx,
            cy + 10,
            text=state_sub,
            fill=ww_color,
            font=("DejaVu Sans Mono", 8, "bold"),
        )

        # Linke Input-Wellen-Anzeige (IN)
        in_amp = max(3.0, self._input_amp_current)
        left_start = 16
        left_end = max(left_start + 30, int(cx - max_orb_r - 28))
        if left_end > left_start:
            l_pts: List[float] = []
            span_l = max(1, left_end - left_start)
            for x in range(left_start, left_end + 1, 3):
                rel = (x - left_start) / span_l
                env = math.sin(rel * math.pi)
                y = cy + env * in_amp * math.sin(rel * 10.0 - self._anim_phase * 2.8)
                l_pts.extend([float(x), float(y)])
            if len(l_pts) >= 4:
                c.create_line(
                    l_pts,
                    fill=HUD_BLUE_SOFT if self._input_active else "#3b6998",
                    width=2,
                    smooth=True,
                )
            c.create_text(
                left_start,
                cy - max_orb_r - 12,
                text="IN (USER)",
                fill=HUD_BLUE_SOFT if self._input_active else HUD_MUTED,
                font=("DejaVu Sans Mono", 8, "bold"),
                anchor=tk.W,
            )

        # Rechte Output-Wellen-Anzeige (OUT)
        out_amp = max(3.0, self._voice_amp_current)
        right_start = min(w - 30, int(cx + max_orb_r + 28))
        right_end = w - 16
        if right_end > right_start:
            r_pts: List[float] = []
            span_r = max(1, right_end - right_start)
            for x in range(right_start, right_end + 1, 3):
                rel = (x - right_start) / span_r
                env = math.sin(rel * math.pi)
                y = cy + env * out_amp * math.sin(rel * 10.0 - self._anim_phase * 2.2)
                r_pts.extend([float(x), float(y)])
            if len(r_pts) >= 4:
                c.create_line(
                    r_pts,
                    fill=HUD_RED_BRIGHT if self._speaking_active else "#9f1239",
                    width=2,
                    smooth=True,
                )
            c.create_text(
                right_end,
                cy - max_orb_r - 12,
                text="OUT (KI/TTS)",
                fill=HUD_RED_BRIGHT if self._speaking_active else HUD_MUTED,
                font=("DejaVu Sans Mono", 8, "bold"),
                anchor=tk.E,
            )

    def _on_close(self) -> None:
        try:
            self.window.withdraw()
        except Exception:
            pass

    def show(self) -> None:
        try:
            self.refresh_agent_badge()
            self.set_debug_mode(bool(load_config().get("debug_mode", False)))
            self.window.deiconify()
            self.window.lift()
            self.window.attributes("-topmost", True)
        except Exception:
            pass

    def _normalize_phase(self, phase: Optional[str]) -> Optional[str]:
        if not phase:
            return None
        upper = phase.strip().upper()
        mapping = {
            "LAUSCHEN": "LAUSCHEN",
            "VERSTEHEN": "VERSTEHEN",
            "AGENT / AKTION": "AGENT / AKTION",
            "AKTION": "AGENT / AKTION",
            "AUSGABE": "AUSGABE",
        }
        return mapping.get(upper)

    def _highlight_phase(self, active_phase: str) -> None:
        self._active_phase_key = active_phase
        phase_colors = {
            "LAUSCHEN": (HUD_RED_BRIGHT, 1.0),
            "VERSTEHEN": (HUD_BLUE_SOFT, 1.5),
            "AGENT / AKTION": (HUD_CRIMSON_GLOW, 2.2),
            "AUSGABE": ("#60a5fa", 1.6),
        }
        accent, speed = phase_colors.get(active_phase, (HUD_RED_BRIGHT, 1.0))
        self._wave_color = accent
        self._pulse_speed = speed

        for phase, lbl in self.phase_labels.items():
            is_active = phase == active_phase
            try:
                lbl.configure(
                    text=f"{'◆' if is_active else '◇'} {phase}",
                    text_color=accent if is_active else HUD_MUTED,
                )
            except Exception:
                pass

    def set_state(
        self,
        badge: str,
        activity: str,
        detail: str = "",
        phase: Optional[str] = None,
        record_step: bool = True,
    ) -> None:
        try:
            self.refresh_agent_badge()
            upper_badge = badge.upper()
            self.mode_badge.configure(text=f"[ {upper_badge} ]")
            self.current_task_label.configure(text=activity)
            if detail:
                self.substatus_label.configure(text=detail)
            norm_phase = self._normalize_phase(phase)
            if norm_phase and norm_phase in self.phase_labels:
                self._highlight_phase(norm_phase)

            # Wakeword-Indikator anhand des Zustands automatisch nachführen
            lower_all = f"{activity} {detail}".lower()
            if upper_badge in {
                "WAKEWORD",
                "VERSTEHEN",
                "AI-AGENT",
                "KI-ROUTER",
                "REZEPTE",
            }:
                self.set_wakeword_state(True)
            elif upper_badge in {"GESTOPPT", "BEREIT"} or (
                upper_badge == "LAUSCHE"
                and ("wakeword" in lower_all or "warte" in lower_all)
            ):
                self.set_wakeword_state(False)

            # Input-/Output-Wellen steuern
            if upper_badge in {"LAUSCHE", "VERSTEHEN"}:
                self.set_input_active(True)
            elif upper_badge in {"GESTOPPT", "BEREIT", "UNBEKANNT", "WARTE"}:
                self.set_input_active(False)

            speaking_states = {
                "REZEPTE",
                "AI-AGENT",
                "KI-ROUTER",
                "AUSGABE",
            }
            quiet_states = {"GESTOPPT", "BEREIT", "UNBEKANNT", "WARTE", "LAUSCHE"}
            if upper_badge in quiet_states:
                self.set_speaking_active(False)
            elif upper_badge in speaking_states:
                self.set_speaking_active(True)

            if record_step and self._debug_mode:
                ts = datetime.datetime.now().strftime("%H:%M:%S")
                entry = f"[{ts}] {upper_badge} :: {activity}"
                self.steps_listbox.insert(0, entry)
                if self.steps_listbox.size() > 30:
                    self.steps_listbox.delete(30, tk.END)
        except Exception:
            pass

    def set_last_response(self, text: str) -> None:
        try:
            if HAS_CTK and ctk is not None:
                self.response_box.configure(state="normal")
                self.response_box.delete("1.0", "end")
                self.response_box.insert("1.0", text)
                self.response_box.configure(state="disabled")
            else:
                self.response_box.config(state=tk.NORMAL)
                self.response_box.delete("1.0", tk.END)
                self.response_box.insert(tk.END, text)
                self.response_box.config(state=tk.DISABLED)
        except Exception:
            pass

    def clear_steps(self) -> None:
        try:
            self.steps_listbox.delete(0, tk.END)
        except Exception:
            pass


def build_wakeword_manager_tab(
    parent: Any,
    wakewords: List[str],
    allow_export: bool = False,
    logging_enabled: bool = True,
) -> None:
    """Baut einen Tab zum Erstellen, Importieren, Bearbeiten, Löschen und Exportieren von Wakewords."""
    make_label(
        parent,
        text="Wakewords verwalten (z. B. 'hey computer'):",
        font_size=14,
        bold=True,
        text_color=HUD_RED_BRIGHT,
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    _, ww_listbox = make_listbox_with_scrollbar(parent, height=8)

    def refresh_listbox() -> None:
        ww_listbox.delete(0, tk.END)
        for ww in wakewords:
            ww_listbox.insert(tk.END, f"◈ '{ww}'")

    refresh_listbox()

    def open_ww_dialog(existing_idx: Optional[int] = None) -> None:
        dialog = create_toplevel(
            parent,
            title="Wakeword bearbeiten"
            if existing_idx is not None
            else "Neues Wakeword",
            geometry="420x180",
        )
        make_label(dialog, text="Wakeword eingeben:", font_size=12).pack(
            anchor=tk.W, padx=16, pady=(16, 6)
        )
        entry = make_entry(dialog, width=360, placeholder="z. B. hey computer")
        entry.pack(padx=16, pady=6)
        if existing_idx is not None and 0 <= existing_idx < len(wakewords):
            entry.insert(0, wakewords[existing_idx])

        def save_ww() -> None:
            cleaned = " ".join(entry.get().strip().lower().split())
            if not cleaned:
                messagebox.showwarning(
                    "Fehler", "Bitte ein gültiges Wakeword eingeben!", parent=dialog
                )
                return

            if existing_idx is not None and 0 <= existing_idx < len(wakewords):
                for idx, item in enumerate(wakewords):
                    if idx != existing_idx and item == cleaned:
                        messagebox.showwarning(
                            "Hinweis",
                            f"Wakeword '{cleaned}' existiert bereits!",
                            parent=dialog,
                        )
                        return
                wakewords[existing_idx] = cleaned
                log(f"Wakeword geändert: '{cleaned}'", enabled=logging_enabled)
            else:
                if cleaned not in wakewords:
                    wakewords.append(cleaned)
                    log(f"Wakeword hinzugefügt: '{cleaned}'", enabled=logging_enabled)
                else:
                    messagebox.showinfo(
                        "Hinweis",
                        f"Wakeword '{cleaned}' ist bereits vorhanden.",
                        parent=dialog,
                    )
                    return

            refresh_listbox()
            dialog.destroy()

        make_button(
            dialog,
            text="✓ Speichern",
            command=save_ww,
            bold=True,
            fg_color=HUD_NAVY,
            hover_color="#1b3b63",
            width=180,
        ).pack(pady=14)

    def edit_ww() -> None:
        sel = ww_listbox.curselection()
        if not sel:
            messagebox.showinfo(
                "Hinweis", "Bitte zuerst ein Wakeword auswählen.", parent=parent
            )
            return
        open_ww_dialog(existing_idx=sel[0])

    def delete_ww() -> None:
        sel = ww_listbox.curselection()
        if not sel:
            messagebox.showinfo(
                "Hinweis", "Bitte zuerst ein Wakeword auswählen.", parent=parent
            )
            return
        idx = sel[0]
        removed = wakewords.pop(idx)
        refresh_listbox()
        log(f"Wakeword entfernt: '{removed}'", enabled=logging_enabled)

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
            log(
                f"Wakewords importiert aus {file_path}: {added_count} neu hinzugefügt",
                enabled=logging_enabled,
            )
            messagebox.showinfo(
                "Import abgeschlossen",
                f"{added_count} neue Wakewords aus '{os.path.basename(file_path)}' übernommen.",
                parent=parent,
            )
        except Exception as e:
            log(f"Fehler beim Importieren der Wakewords: {e}", enabled=logging_enabled)
            messagebox.showerror(
                "Import-Fehler",
                f"Konnte Wakewords nicht importieren:\n{e}",
                parent=parent,
            )

    def export_ww() -> None:
        if not wakewords:
            messagebox.showwarning(
                "Hinweis", "Keine Wakewords zum Exportieren vorhanden.", parent=parent
            )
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
            log(f"Wakewords exportiert nach {file_path}", enabled=logging_enabled)
            messagebox.showinfo(
                "Export abgeschlossen",
                f"Wakewords erfolgreich nach '{os.path.basename(file_path)}' exportiert.",
                parent=parent,
            )
        except Exception as e:
            log(f"Fehler beim Exportieren der Wakewords: {e}", enabled=logging_enabled)
            messagebox.showerror(
                "Export-Fehler",
                f"Konnte Wakewords nicht exportieren:\n{e}",
                parent=parent,
            )

    btn_row = make_frame(parent)
    btn_row.pack(fill=tk.X, padx=15, pady=(4, 12))

    make_button(
        btn_row,
        text="➕ Erstellen",
        command=lambda: open_ww_dialog(None),
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=110,
    ).pack(side=tk.LEFT, padx=4)

    make_button(
        btn_row,
        text="✏️ Bearbeiten",
        command=edit_ww,
        fg_color="#2a1d2e",
        hover_color="#3f2842",
        width=110,
    ).pack(side=tk.LEFT, padx=4)

    make_button(
        btn_row,
        text="➖ Löschen",
        command=delete_ww,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        width=100,
    ).pack(side=tk.LEFT, padx=4)

    make_button(
        btn_row,
        text="📥 Importieren",
        command=import_ww,
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=115,
    ).pack(side=tk.LEFT, padx=4)

    if allow_export:
        make_button(
            btn_row,
            text="📤 Exportieren",
            command=export_ww,
            fg_color=HUD_RED_DARK,
            hover_color=HUD_RED_HOVER,
            width=115,
        ).pack(side=tk.LEFT, padx=4)


def show_config_window(on_saved: Optional[Callable[[], None]] = None) -> None:
    """Öffnet ein GUI-Fenster zur Konfiguration mit Tabs (inkl. agent.md & Piper)."""
    config = load_config()
    logging_flag = bool(config.get("logging_enabled", True))
    window = create_toplevel(
        title="A.E.G.I.S. // KONFIGURATION & AGENT.MD", geometry="880x740"
    )

    header_frame = make_frame(window)
    header_frame.pack(fill=tk.X, side=tk.TOP, padx=12, pady=(12, 4))
    make_label(
        header_frame,
        text="◈ SYSTEM-KONFIGURATION",
        font_size=17,
        bold=True,
        text_color=HUD_RED_BRIGHT,
    ).pack(pady=10)

    tabview = make_tabview(window)
    tabview.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

    tab1 = add_tab(tabview, "Allgemein")
    debug_var = tk.BooleanVar(value=bool(config.get("debug_mode", False)))
    make_checkbox(
        tab1,
        text="DEBUG-Modus aktivieren (Konsoleneingabe statt Sprache)",
        variable=debug_var,
    ).pack(anchor=tk.W, padx=15, pady=(12, 8))

    tts_var = tk.BooleanVar(value=bool(config.get("tts_enabled", True)))
    make_checkbox(
        tab1,
        text="Piper Text-to-Speech aktivieren (Sprachausgabe)",
        variable=tts_var,
    ).pack(anchor=tk.W, padx=15, pady=8)

    logging_var = tk.BooleanVar(value=logging_flag)
    make_checkbox(
        tab1,
        text="Logging aktivieren (Schreibe Logs in sprachlog.txt)",
        variable=logging_var,
    ).pack(anchor=tk.W, padx=15, pady=8)

    make_label(
        tab1,
        text="Piper Sprachmodell (.onnx):",
        font_size=12,
        bold=True,
        text_color=HUD_BLUE_SOFT,
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))
    piper_model_var = tk.StringVar(
        value=config.get("piper_model", DEFAULT_PIPER_MODEL)
    )
    piper_row = make_frame(tab1, fg_color=HUD_PANEL_ALT)
    piper_row.pack(fill=tk.X, padx=15, pady=(0, 8))
    make_entry(
        piper_row,
        textvariable=piper_model_var,
        width=480,
        placeholder=DEFAULT_PIPER_MODEL,
    ).pack(side=tk.LEFT, padx=8, pady=8)

    def choose_piper_model() -> None:
        selected = filedialog.askopenfilename(
            title="Piper .onnx Modell auswählen",
            parent=window,
            filetypes=[("ONNX-Modell", "*.onnx"), ("Alle Dateien", "*.*")],
        )
        if selected:
            piper_model_var.set(selected)

    make_button(
        piper_row,
        text="📂 Datei",
        command=choose_piper_model,
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=95,
    ).pack(side=tk.LEFT, padx=(0, 8), pady=8)

    make_label(
        tab1,
        text="Ollama-Modell:",
        font_size=12,
        bold=True,
        text_color=HUD_BLUE_SOFT,
    ).pack(anchor=tk.W, padx=15, pady=(8, 4))
    ollama_model_var = tk.StringVar(
        value=config.get("ollama_model", DEFAULT_OLLAMA_MODEL)
    )
    make_entry(
        tab1,
        textvariable=ollama_model_var,
        width=420,
        placeholder=DEFAULT_OLLAMA_MODEL,
    ).pack(anchor=tk.W, padx=15, pady=(0, 8))

    make_label(
        tab1,
        text="Ollama-Host:",
        font_size=12,
        bold=True,
        text_color=HUD_BLUE_SOFT,
    ).pack(anchor=tk.W, padx=15, pady=(6, 4))
    ollama_host_var = tk.StringVar(
        value=config.get("ollama_host", DEFAULT_OLLAMA_HOST)
    )
    make_entry(
        tab1,
        textvariable=ollama_host_var,
        width=420,
        placeholder=DEFAULT_OLLAMA_HOST,
    ).pack(anchor=tk.W, padx=15, pady=(0, 8))

    tab_agent = add_tab(tabview, "AI-Agent (agent.md)")
    make_label(
        tab_agent,
        text=f"Verhaltensanweisungen für den AI-Agenten ({os.path.basename(AGENT_FILE)}):",
        font_size=13,
        bold=True,
        text_color=HUD_RED_BRIGHT,
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    make_label(
        tab_agent,
        text="Diese Regeln werden bei jeder Anfrage an das Modell als System-Anweisung mitgegeben.",
        font_size=10,
        text_color=HUD_MUTED,
    ).pack(anchor=tk.W, padx=15, pady=(0, 6))

    if HAS_CTK and ctk is not None:
        agent_editor = ctk.CTkTextbox(
            tab_agent,
            font=ctk.CTkFont(family="DejaVu Sans Mono", size=11),
            fg_color=HUD_BG,
            text_color=HUD_TEXT,
            border_width=1,
            border_color=HUD_BORDER,
        )
    else:
        agent_editor = tk.Text(
            tab_agent,
            font=("DejaVu Sans Mono", 11),
            wrap=tk.WORD,
            bg=HUD_BG,
            fg=HUD_TEXT,
        )
    agent_editor.pack(fill=tk.BOTH, expand=True, padx=15, pady=6)

    def load_editor_from_disk() -> None:
        text_val = load_agent_instructions(AGENT_FILE)
        if HAS_CTK and ctk is not None:
            agent_editor.delete("1.0", "end")
            agent_editor.insert("1.0", text_val)
        else:
            agent_editor.delete("1.0", tk.END)
            agent_editor.insert(tk.END, text_val)

    def get_editor_text() -> str:
        if HAS_CTK and ctk is not None:
            return str(agent_editor.get("1.0", "end")).strip()
        return str(agent_editor.get("1.0", tk.END)).strip()

    load_editor_from_disk()

    agent_btn_row = make_frame(tab_agent)
    agent_btn_row.pack(fill=tk.X, padx=15, pady=(4, 12))

    def save_agent_only() -> None:
        if save_agent_instructions(get_editor_text(), AGENT_FILE):
            if on_saved is not None:
                on_saved()
            messagebox.showinfo(
                "✓ Gespeichert",
                "agent.md wurde gespeichert und für den AI-Agenten geladen.",
                parent=window,
            )
        else:
            messagebox.showerror(
                "✗ Fehler",
                "Konnte agent.md nicht speichern.",
                parent=window,
            )

    make_button(
        agent_btn_row,
        text="💾 agent.md speichern",
        command=save_agent_only,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        width=185,
    ).pack(side=tk.LEFT, padx=4)

    make_button(
        agent_btn_row,
        text="🔄 Neu laden",
        command=load_editor_from_disk,
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=130,
    ).pack(side=tk.LEFT, padx=4)

    tab2 = add_tab(tabview, "Musik-Pfade")
    make_label(
        tab2,
        text="Verwalte deine Musik-Ordner:",
        font_size=13,
        bold=True,
        text_color=HUD_RED_BRIGHT,
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    _, paths_listbox = make_listbox_with_scrollbar(tab2, height=8)
    music_paths = list(config.get("music_paths", [DEFAULT_MUSIC_PATH]))
    for path in music_paths:
        paths_listbox.insert(tk.END, f"▸ {path}")

    def add_path() -> None:
        folder = filedialog.askdirectory(title="Musikordner auswählen", parent=window)
        if folder:
            expanded = os.path.abspath(os.path.expanduser(folder))
            if expanded not in music_paths:
                music_paths.append(expanded)
                paths_listbox.insert(tk.END, f"▸ {expanded}")
                log(f"Pfad hinzugefügt: {expanded}", enabled=logging_flag)

    def remove_path() -> None:
        selection = paths_listbox.curselection()
        if selection:
            idx = selection[0]
            path = music_paths.pop(idx)
            paths_listbox.delete(idx)
            log(f"Pfad entfernt: {path}", enabled=logging_flag)

    path_btn_frame = make_frame(tab2)
    path_btn_frame.pack(fill=tk.X, padx=15, pady=(4, 12))
    make_button(
        path_btn_frame,
        text="➕ Pfad hinzufügen",
        command=add_path,
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=155,
    ).pack(side=tk.LEFT, padx=4)
    make_button(
        path_btn_frame,
        text="➖ Pfad löschen",
        command=remove_path,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        width=140,
    ).pack(side=tk.LEFT, padx=4)

    tab3 = add_tab(tabview, "Triggerwörter")
    make_label(
        tab3,
        text="Eigene Triggerwörter und Befehle verwalten:",
        font_size=13,
        bold=True,
        text_color=HUD_RED_BRIGHT,
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    _, cmd_listbox = make_listbox_with_scrollbar(tab3, height=8)
    custom_commands: Dict[str, str] = normalize_custom_commands(
        config.get("custom_commands", {})
    )

    def update_cmd_listbox() -> None:
        cmd_listbox.delete(0, tk.END)
        for trigger, command in custom_commands.items():
            cmd_listbox.insert(tk.END, f"▸ '{trigger}' => {command}")

    update_cmd_listbox()

    def open_trigger_editor(existing_trigger: Optional[str] = None) -> None:
        dialog = create_toplevel(
            window,
            title="Triggerwort bearbeiten"
            if existing_trigger
            else "Neues Triggerwort",
            geometry="440x230",
        )
        make_label(
            dialog, text="Triggerwort (z.B. 'browser'):", font_size=12
        ).pack(anchor=tk.W, padx=16, pady=(14, 4))
        trigger_entry = make_entry(dialog, width=380, placeholder="z. B. browser")
        trigger_entry.pack(padx=16, pady=4)

        make_label(
            dialog, text="Befehl (z.B. 'brave-browser &'):", font_size=12
        ).pack(anchor=tk.W, padx=16, pady=(10, 4))
        command_entry = make_entry(
            dialog, width=380, placeholder="z. B. brave-browser &"
        )
        command_entry.pack(padx=16, pady=4)

        if existing_trigger is not None:
            trigger_entry.insert(0, existing_trigger)
            command_entry.insert(0, custom_commands.get(existing_trigger, ""))

        def save_trigger_item() -> None:
            new_trigger = " ".join(trigger_entry.get().strip().lower().split())
            new_command = command_entry.get().strip()
            if not new_trigger or not new_command:
                messagebox.showwarning(
                    "Fehler", "Bitte Triggerwort und Befehl ausfüllen!", parent=dialog
                )
                return
            if new_trigger != existing_trigger and new_trigger in custom_commands:
                messagebox.showwarning(
                    "Fehler",
                    f"Triggerwort '{new_trigger}' existiert bereits!",
                    parent=dialog,
                )
                return

            if existing_trigger is not None and existing_trigger != new_trigger:
                del custom_commands[existing_trigger]

            custom_commands[new_trigger] = new_command
            update_cmd_listbox()
            log(
                f"Triggerwort gespeichert: '{new_trigger}' → {new_command}",
                enabled=logging_flag,
            )
            dialog.destroy()

        make_button(
            dialog,
            text="✓ Speichern",
            command=save_trigger_item,
            bold=True,
            fg_color=HUD_NAVY,
            hover_color="#1b3b63",
            width=180,
        ).pack(pady=14)

    def edit_custom_command() -> None:
        selection = cmd_listbox.curselection()
        if selection:
            idx = selection[0]
            trigger = list(custom_commands.keys())[idx]
            open_trigger_editor(existing_trigger=trigger)
        else:
            messagebox.showinfo(
                "Hinweis",
                "Bitte zuerst ein Triggerwort zum Bearbeiten auswählen.",
                parent=window,
            )

    def remove_custom_command() -> None:
        selection = cmd_listbox.curselection()
        if selection:
            idx = selection[0]
            trigger = list(custom_commands.keys())[idx]
            del custom_commands[trigger]
            update_cmd_listbox()
            log(f"Triggerwort gelöscht: {trigger}", enabled=logging_flag)

    def import_triggers() -> None:
        file_path = filedialog.askopenfilename(
            title="Triggerwörter importieren",
            parent=window,
            filetypes=[
                ("JSON-Dateien", "*.json"),
                ("Text-Dateien", "*.txt"),
                ("Alle Dateien", "*.*"),
            ],
        )
        if not file_path:
            return
        try:
            imported = load_custom_commands_from_file(file_path)
            added = 0
            updated = 0
            for trig, cmd in imported.items():
                if trig not in custom_commands:
                    added += 1
                elif custom_commands[trig] != cmd:
                    updated += 1
                custom_commands[trig] = cmd
            update_cmd_listbox()
            log(
                f"Triggerwörter importiert aus {file_path}: {added} neu, {updated} aktualisiert",
                enabled=logging_flag,
            )
            messagebox.showinfo(
                "Import abgeschlossen",
                f"{added} neue und {updated} aktualisierte Triggerwörter aus '{os.path.basename(file_path)}' übernommen.",
                parent=window,
            )
        except Exception as e:
            log(
                f"Fehler beim Importieren der Triggerwörter: {e}",
                enabled=logging_flag,
            )
            messagebox.showerror(
                "Import-Fehler",
                f"Konnte Triggerwörter nicht importieren:\n{e}",
                parent=window,
            )

    def export_triggers() -> None:
        if not custom_commands:
            messagebox.showwarning(
                "Hinweis",
                "Keine Triggerwörter zum Exportieren vorhanden.",
                parent=window,
            )
            return
        file_path = filedialog.asksaveasfilename(
            title="Triggerwörter exportieren",
            parent=window,
            defaultextension=".json",
            initialfile="triggerwoerter.json",
            filetypes=[
                ("JSON-Datei", "*.json"),
                ("Text-Datei", "*.txt"),
            ],
        )
        if not file_path:
            return
        try:
            export_custom_commands_to_file(file_path, custom_commands)
            log(
                f"Triggerwörter exportiert nach {file_path}",
                enabled=logging_flag,
            )
            messagebox.showinfo(
                "Export abgeschlossen",
                f"Triggerwörter erfolgreich nach '{os.path.basename(file_path)}' exportiert.",
                parent=window,
            )
        except Exception as e:
            log(
                f"Fehler beim Exportieren der Triggerwörter: {e}",
                enabled=logging_flag,
            )
            messagebox.showerror(
                "Export-Fehler",
                f"Konnte Triggerwörter nicht exportieren:\n{e}",
                parent=window,
            )

    cmd_btn_frame = make_frame(tab3)
    cmd_btn_frame.pack(fill=tk.X, padx=15, pady=(4, 12))
    make_button(
        cmd_btn_frame,
        text="➕ Hinzufügen",
        command=lambda: open_trigger_editor(None),
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=125,
    ).pack(side=tk.LEFT, padx=3)
    make_button(
        cmd_btn_frame,
        text="✏️ Bearbeiten",
        command=edit_custom_command,
        fg_color="#2a1d2e",
        hover_color="#3f2842",
        width=115,
    ).pack(side=tk.LEFT, padx=3)
    make_button(
        cmd_btn_frame,
        text="➖ Löschen",
        command=remove_custom_command,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        width=105,
    ).pack(side=tk.LEFT, padx=3)
    make_button(
        cmd_btn_frame,
        text="📥 Importieren",
        command=import_triggers,
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=115,
    ).pack(side=tk.LEFT, padx=3)
    make_button(
        cmd_btn_frame,
        text="📤 Exportieren",
        command=export_triggers,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        width=115,
    ).pack(side=tk.LEFT, padx=3)

    tab4 = add_tab(tabview, "Wakewords")
    wakewords_list = normalize_wakewords(config.get("wakewords"))
    build_wakeword_manager_tab(
        parent=tab4,
        wakewords=wakewords_list,
        allow_export=True,
        logging_enabled=logging_flag,
    )

    footer_frame = make_frame(window)
    footer_frame.pack(fill=tk.X, side=tk.BOTTOM, padx=12, pady=(4, 12))

    def save_settings() -> None:
        save_agent_instructions(get_editor_text(), AGENT_FILE)
        new_config = {
            "debug_mode": bool(debug_var.get()),
            "tts_enabled": bool(tts_var.get()),
            "logging_enabled": bool(logging_var.get()),
            "piper_model": piper_model_var.get().strip() or DEFAULT_PIPER_MODEL,
            "ollama_model": ollama_model_var.get().strip() or DEFAULT_OLLAMA_MODEL,
            "ollama_host": ollama_host_var.get().strip() or DEFAULT_OLLAMA_HOST,
            "agent_file": os.path.basename(AGENT_FILE),
            "music_paths": music_paths or [DEFAULT_MUSIC_PATH],
            "wakewords": normalize_wakewords(wakewords_list),
            "custom_commands": normalize_custom_commands(custom_commands),
        }
        if save_config(new_config, logging_enabled=new_config["logging_enabled"]):
            if on_saved is not None:
                on_saved()
            messagebox.showinfo(
                "✓ Erfolg",
                "Einstellungen und agent.md gespeichert und aktiviert!",
                parent=window,
            )
            window.destroy()
        else:
            messagebox.showerror(
                "✗ Fehler", "Fehler beim Speichern der Einstellungen!", parent=window
            )

    make_button(
        footer_frame,
        text="💾 Alles speichern",
        command=save_settings,
        font_size=12,
        bold=True,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        width=215,
        height=38,
    ).pack(pady=8)


def show_initial_setup_window(on_saved: Optional[Callable[[], None]] = None) -> None:
    """Öffnet das Setup-Fenster beim ersten Start."""
    config = load_config()
    logging_flag = bool(config.get("logging_enabled", True))
    load_agent_instructions(AGENT_FILE)

    try:
        window = create_toplevel(
            title="A.E.G.I.S. // ERSTER SETUP", geometry="820x620"
        )
    except Exception as e:
        print(f"Fehler beim Erstellen des Setup-Fensters: {e}")
        save_config(get_default_config(), logging_enabled=logging_flag)
        return

    header_frame = make_frame(window)
    header_frame.pack(fill=tk.X, side=tk.TOP, padx=12, pady=(12, 4))
    make_label(
        header_frame,
        text="◈ INITIALISIERUNG // ERSTER SETUP",
        font_size=17,
        bold=True,
        text_color=HUD_RED_BRIGHT,
    ).pack(pady=8)

    make_label(
        window,
        text="Konfiguriere die Grundeinstellungen für deinen Sprachassistenten.",
        font_size=11,
    ).pack(pady=(2, 8))

    tabview = make_tabview(window)
    tabview.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

    tab1 = add_tab(tabview, "Einstellungen")
    tts_var = tk.BooleanVar(value=bool(config.get("tts_enabled", True)))
    make_checkbox(
        tab1, text="Piper Text-to-Speech aktivieren (Sprachausgabe)", variable=tts_var
    ).pack(anchor=tk.W, padx=15, pady=(14, 8))

    logging_var = tk.BooleanVar(value=logging_flag)
    make_checkbox(
        tab1,
        text="Logging aktivieren (Schreibe Logs in sprachlog.txt)",
        variable=logging_var,
    ).pack(anchor=tk.W, padx=15, pady=8)

    make_label(
        tab1,
        text="Piper Sprachmodell (.onnx):",
        font_size=12,
        bold=True,
        text_color=HUD_BLUE_SOFT,
    ).pack(anchor=tk.W, padx=15, pady=(10, 4))
    piper_model_var = tk.StringVar(
        value=config.get("piper_model", DEFAULT_PIPER_MODEL)
    )
    make_entry(
        tab1,
        textvariable=piper_model_var,
        width=480,
        placeholder=DEFAULT_PIPER_MODEL,
    ).pack(anchor=tk.W, padx=15, pady=(0, 8))

    make_label(
        tab1,
        text="Ollama-Modell:",
        font_size=12,
        bold=True,
        text_color=HUD_BLUE_SOFT,
    ).pack(anchor=tk.W, padx=15, pady=(10, 4))
    ollama_model_var = tk.StringVar(
        value=config.get("ollama_model", DEFAULT_OLLAMA_MODEL)
    )
    make_entry(
        tab1,
        textvariable=ollama_model_var,
        width=420,
        placeholder=DEFAULT_OLLAMA_MODEL,
    ).pack(anchor=tk.W, padx=15, pady=(0, 8))

    tab2 = add_tab(tabview, "Musik-Pfade")
    make_label(
        tab2,
        text="Verwalte deine Musik-Ordner:",
        font_size=13,
        bold=True,
        text_color=HUD_RED_BRIGHT,
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    _, paths_listbox = make_listbox_with_scrollbar(tab2, height=7)
    music_paths = list(config.get("music_paths", [DEFAULT_MUSIC_PATH]))
    for path in music_paths:
        paths_listbox.insert(tk.END, f"▸ {path}")

    def add_path() -> None:
        folder = filedialog.askdirectory(title="Musikordner auswählen", parent=window)
        if folder:
            expanded = os.path.abspath(os.path.expanduser(folder))
            if expanded not in music_paths:
                music_paths.append(expanded)
                paths_listbox.insert(tk.END, f"▸ {expanded}")
                log(f"Pfad hinzugefügt: {expanded}", enabled=logging_flag)

    def remove_path() -> None:
        selection = paths_listbox.curselection()
        if selection:
            idx = selection[0]
            path = music_paths.pop(idx)
            paths_listbox.delete(idx)
            log(f"Pfad entfernt: {path}", enabled=logging_flag)

    path_btn_frame = make_frame(tab2)
    path_btn_frame.pack(fill=tk.X, padx=15, pady=(4, 12))
    make_button(
        path_btn_frame,
        text="➕ Pfad hinzufügen",
        command=add_path,
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=155,
    ).pack(side=tk.LEFT, padx=4)
    make_button(
        path_btn_frame,
        text="➖ Pfad löschen",
        command=remove_path,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        width=140,
    ).pack(side=tk.LEFT, padx=4)

    tab3 = add_tab(tabview, "Wakewords")
    setup_wakewords = normalize_wakewords(config.get("wakewords"))
    build_wakeword_manager_tab(
        parent=tab3,
        wakewords=setup_wakewords,
        allow_export=False,
        logging_enabled=logging_flag,
    )

    footer_frame = make_frame(window)
    footer_frame.pack(fill=tk.X, side=tk.BOTTOM, padx=12, pady=(4, 12))

    def save_settings() -> None:
        new_config = {
            "debug_mode": False,
            "tts_enabled": bool(tts_var.get()),
            "logging_enabled": bool(logging_var.get()),
            "piper_model": piper_model_var.get().strip() or DEFAULT_PIPER_MODEL,
            "ollama_model": ollama_model_var.get().strip() or DEFAULT_OLLAMA_MODEL,
            "ollama_host": config.get("ollama_host", DEFAULT_OLLAMA_HOST),
            "agent_file": os.path.basename(AGENT_FILE),
            "music_paths": music_paths or [DEFAULT_MUSIC_PATH],
            "wakewords": normalize_wakewords(setup_wakewords),
            "custom_commands": normalize_custom_commands(
                config.get("custom_commands", {})
            ),
        }
        if save_config(new_config, logging_enabled=new_config["logging_enabled"]):
            if on_saved is not None:
                on_saved()
            messagebox.showinfo(
                "✓ Erfolg",
                "Setup abgeschlossen! Einstellungen gespeichert.",
                parent=window,
            )
            window.destroy()
        else:
            messagebox.showerror(
                "✗ Fehler", "Fehler beim Speichern der Einstellungen!", parent=window
            )

    make_button(
        footer_frame,
        text="💾 Setup abschließen",
        command=save_settings,
        font_size=12,
        bold=True,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        width=220,
        height=38,
    ).pack(pady=8)


def show_rezepte_gui(logging_enabled: bool = True) -> bool:
    """Zeigt ein GUI-Fenster zur Rezeptauswahl und Mengenangabe."""
    rezepte_list = get_rezepte()
    root_win = create_toplevel(title="Rezeptauswahl", geometry="420x340")

    make_label(
        root_win,
        text="Wähle ein Rezept:",
        font_size=13,
        bold=True,
        text_color=HUD_RED_BRIGHT,
    ).pack(pady=10)

    _, listbox = make_listbox_with_scrollbar(root_win, height=6)
    for rezept in rezepte_list:
        listbox.insert(tk.END, rezept)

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
                    result_window = create_toplevel(title=rezept, geometry="620x520")

                    if HAS_CTK and ctk is not None:
                        textbox = ctk.CTkTextbox(
                            result_window,
                            font=ctk.CTkFont(family="DejaVu Sans Mono", size=11),
                            fg_color=HUD_BG,
                            text_color=HUD_TEXT,
                        )
                        textbox.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
                        textbox.insert("1.0", result_text)
                        textbox.configure(state="disabled")
                    else:
                        text_widget = tk.Text(
                            result_window,
                            font=("DejaVu Sans Mono", 10),
                            wrap=tk.WORD,
                            bg=HUD_BG,
                            fg=HUD_TEXT,
                        )
                        text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
                        text_widget.insert(tk.END, result_text)
                        text_widget.config(state=tk.DISABLED)

                    log(
                        f"Rezept angezeigt: {rezept} (Menge: {menge_str})",
                        enabled=logging_enabled,
                    )
                else:
                    messagebox.showerror(
                        "Fehler",
                        "Bitte geben Sie eine gültige Zahl ein.",
                        parent=root_win,
                    )
        else:
            messagebox.showwarning(
                "Hinweis", "Bitte wähle ein Rezept aus.", parent=root_win
            )

    make_button(
        root_win,
        text="Rezept anzeigen",
        command=on_select,
        fg_color=HUD_NAVY,
        hover_color="#1b3b63",
        width=180,
    ).pack(pady=10)

    return True


def show_rezept_result_window(
    rezept_name: str, result_text: str, logging_enabled: bool = True
):
    """Erstellt finales Rezept-Fenster im Main-Thread."""
    window = create_toplevel(title=rezept_name, geometry="800x600")
    try:
        screen_width = window.winfo_screenwidth()
        screen_height = window.winfo_screenheight()
        window.geometry(f"{screen_width}x{screen_height}+0+0")
    except Exception:
        pass

    if HAS_CTK and ctk is not None:
        textbox = ctk.CTkTextbox(
            window,
            font=ctk.CTkFont(family="DejaVu Sans Mono", size=12),
            fg_color=HUD_BG,
            text_color=HUD_TEXT,
        )
        textbox.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        textbox.insert("1.0", result_text)
        textbox.configure(state="disabled")
    else:
        text_widget = tk.Text(
            window,
            font=("DejaVu Sans Mono", 12),
            wrap=tk.WORD,
            bg=HUD_BG,
            fg=HUD_TEXT,
        )
        text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        text_widget.insert(tk.END, result_text)
        text_widget.config(state=tk.DISABLED)

    make_button(
        window,
        text="Klick zum Schließen",
        command=window.destroy,
        font_size=12,
        bold=True,
        fg_color=HUD_RED_DARK,
        hover_color=HUD_RED_HOVER,
        height=40,
    ).pack(fill=tk.X, padx=12, pady=12)

    log("Rezept-Fenster angezeigt", enabled=logging_enabled)
    return window