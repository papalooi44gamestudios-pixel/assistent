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
    DEFAULT_MUSIC_PATH,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_OLLAMA_MODEL,
    export_wakewords_to_file,
    get_default_config,
    load_config,
    load_wakewords_from_file,
    log,
    normalize_wakewords,
    save_config,
)
from rezepte import format_rezept, get_rezept_zutaten, get_rezepte, ist_zahl

if HAS_CTK and ctk is not None:
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")


def create_app_root() -> Any:
    if HAS_CTK and ctk is not None:
        return ctk.CTk()
    return tk.Tk()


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
        win.attributes("-topmost", True)
    except Exception:
        pass
    return win


def make_frame(parent: Any, fg_color: Optional[str] = None) -> Any:
    if HAS_CTK and ctk is not None:
        kwargs: Dict[str, Any] = {}
        if fg_color is not None:
            kwargs["fg_color"] = fg_color
        return ctk.CTkFrame(parent, **kwargs)
    bg = fg_color or "#ecf0f1"
    return tk.Frame(parent, bg=bg)


def make_label(
    parent: Any,
    text: str,
    font_size: int = 12,
    bold: bool = False,
    text_color: Optional[str] = None,
) -> Any:
    weight = "bold" if bold else "normal"
    if HAS_CTK and ctk is not None:
        kwargs: Dict[str, Any] = {
            "text": text,
            "font": ctk.CTkFont(size=font_size, weight=weight),
        }
        if text_color:
            kwargs["text_color"] = text_color
        return ctk.CTkLabel(parent, **kwargs)
    return tk.Label(
        parent,
        text=text,
        font=("Arial", font_size, "bold" if bold else "normal"),
        bg="#ecf0f1",
        fg=text_color or "#1e293b",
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
    height: int = 32,
) -> Any:
    weight = "bold" if bold else "normal"
    if HAS_CTK and ctk is not None:
        kwargs: Dict[str, Any] = {
            "text": text,
            "command": command,
            "font": ctk.CTkFont(size=font_size, weight=weight),
            "height": height,
        }
        if width > 0:
            kwargs["width"] = width
        if fg_color:
            kwargs["fg_color"] = fg_color
        if hover_color:
            kwargs["hover_color"] = hover_color
        return ctk.CTkButton(parent, **kwargs)

    btn_kwargs: Dict[str, Any] = {
        "text": text,
        "command": command,
        "font": ("Arial", font_size, "bold" if bold else "normal"),
        "bg": fg_color or "#2563eb",
        "fg": "white",
    }
    if width > 0:
        btn_kwargs["width"] = max(8, width // 8)
    return tk.Button(parent, **btn_kwargs)


def make_entry(
    parent: Any,
    textvariable: Optional[Any] = None,
    width: int = 320,
    placeholder: str = "",
) -> Any:
    if HAS_CTK and ctk is not None:
        kwargs: Dict[str, Any] = {"width": width}
        if textvariable is not None:
            kwargs["textvariable"] = textvariable
        if placeholder:
            kwargs["placeholder_text"] = placeholder
        return ctk.CTkEntry(parent, **kwargs)

    kwargs_tk: Dict[str, Any] = {
        "font": ("Courier", 11),
        "width": max(15, width // 10),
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
            font=ctk.CTkFont(size=font_size),
        )
    return tk.Checkbutton(
        parent,
        text=text,
        variable=variable,
        font=("Arial", font_size),
        bg="#ecf0f1",
        activebackground="#ecf0f1",
    )


def make_tabview(parent: Any) -> Any:
    if HAS_CTK and ctk is not None:
        return ctk.CTkTabview(parent)
    return ttk.Notebook(parent)


def add_tab(tabview: Any, name: str) -> Any:
    if HAS_CTK and ctk is not None and hasattr(tabview, "add"):
        return tabview.add(name)
    frame = tk.Frame(tabview, bg="#ecf0f1")
    tabview.add(frame, text=name)
    return frame


def make_listbox_with_scrollbar(
    parent: Any, height: int = 8
) -> tuple[Any, tk.Listbox]:
    container = make_frame(parent)
    container.pack(fill=tk.BOTH, expand=True, padx=15, pady=8)

    sb = tk.Scrollbar(container)
    sb.pack(side=tk.RIGHT, fill=tk.Y)

    lb = tk.Listbox(
        container,
        font=("Courier", 10),
        yscrollcommand=sb.set,
        bg="#1e293b" if HAS_CTK else "white",
        fg="#f8fafc" if HAS_CTK else "#0f172a",
        selectbackground="#2563eb",
        selectforeground="white",
        height=height,
        selectmode=tk.SINGLE,
    )
    lb.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    sb.config(command=lb.yview)
    return container, lb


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
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    _, ww_listbox = make_listbox_with_scrollbar(parent, height=8)

    def refresh_listbox() -> None:
        ww_listbox.delete(0, tk.END)
        for ww in wakewords:
            ww_listbox.insert(tk.END, f"🗣️ '{ww}'")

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
            fg_color="#16a34a",
            hover_color="#15803d",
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
        fg_color="#16a34a",
        hover_color="#15803d",
        width=110,
    ).pack(side=tk.LEFT, padx=4)

    make_button(
        btn_row,
        text="✏️ Bearbeiten",
        command=edit_ww,
        fg_color="#d97706",
        hover_color="#b45309",
        width=110,
    ).pack(side=tk.LEFT, padx=4)

    make_button(
        btn_row,
        text="➖ Löschen",
        command=delete_ww,
        fg_color="#dc2626",
        hover_color="#b91c1c",
        width=100,
    ).pack(side=tk.LEFT, padx=4)

    make_button(
        btn_row,
        text="📥 Importieren",
        command=import_ww,
        fg_color="#2563eb",
        hover_color="#1d4ed8",
        width=115,
    ).pack(side=tk.LEFT, padx=4)

    if allow_export:
        make_button(
            btn_row,
            text="📤 Exportieren",
            command=export_ww,
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            width=115,
        ).pack(side=tk.LEFT, padx=4)


def show_config_window(on_saved: Optional[Callable[[], None]] = None) -> None:
    """Öffnet ein GUI-Fenster zur Konfiguration mit Tabs."""
    config = load_config()
    logging_flag = bool(config.get("logging_enabled", True))
    window = create_toplevel(
        title="Sprachassistent - Konfiguration", geometry="820x700"
    )

    header_frame = make_frame(window)
    header_frame.pack(fill=tk.X, side=tk.TOP, padx=12, pady=(12, 4))
    make_label(header_frame, text="⚙️  Konfiguration", font_size=18, bold=True).pack(
        pady=10
    )

    tabview = make_tabview(window)
    tabview.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

    tab1 = add_tab(tabview, "📋 Allgemein")
    debug_var = tk.BooleanVar(value=bool(config.get("debug_mode", False)))
    make_checkbox(
        tab1,
        text="DEBUG-Modus aktivieren (Konsoleneingabe statt Sprache)",
        variable=debug_var,
    ).pack(anchor=tk.W, padx=15, pady=(12, 8))

    tts_var = tk.BooleanVar(value=bool(config.get("tts_enabled", True)))
    make_checkbox(
        tab1,
        text="Text-to-Speech aktivieren (Sprachausgabe)",
        variable=tts_var,
    ).pack(anchor=tk.W, padx=15, pady=8)

    logging_var = tk.BooleanVar(value=logging_flag)
    make_checkbox(
        tab1,
        text="Logging aktivieren (Schreibe Logs in sprachlog.txt)",
        variable=logging_var,
    ).pack(anchor=tk.W, padx=15, pady=8)

    make_label(tab1, text="Ollama-Modell:", font_size=12, bold=True).pack(
        anchor=tk.W, padx=15, pady=(14, 4)
    )
    ollama_model_var = tk.StringVar(
        value=config.get("ollama_model", DEFAULT_OLLAMA_MODEL)
    )
    make_entry(
        tab1,
        textvariable=ollama_model_var,
        width=420,
        placeholder=DEFAULT_OLLAMA_MODEL,
    ).pack(anchor=tk.W, padx=15, pady=(0, 8))

    make_label(tab1, text="Ollama-Host:", font_size=12, bold=True).pack(
        anchor=tk.W, padx=15, pady=(6, 4)
    )
    ollama_host_var = tk.StringVar(
        value=config.get("ollama_host", DEFAULT_OLLAMA_HOST)
    )
    make_entry(
        tab1,
        textvariable=ollama_host_var,
        width=420,
        placeholder=DEFAULT_OLLAMA_HOST,
    ).pack(anchor=tk.W, padx=15, pady=(0, 8))

    tab2 = add_tab(tabview, "🎵 Musik-Pfade")
    make_label(
        tab2, text="Verwalte deine Musik-Ordner:", font_size=14, bold=True
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    _, paths_listbox = make_listbox_with_scrollbar(tab2, height=8)
    music_paths = list(config.get("music_paths", [DEFAULT_MUSIC_PATH]))
    for path in music_paths:
        paths_listbox.insert(tk.END, f"📁 {path}")

    def add_path() -> None:
        folder = filedialog.askdirectory(title="Musikordner auswählen", parent=window)
        if folder:
            expanded = os.path.abspath(os.path.expanduser(folder))
            if expanded not in music_paths:
                music_paths.append(expanded)
                paths_listbox.insert(tk.END, f"📁 {expanded}")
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
        fg_color="#16a34a",
        hover_color="#15803d",
        width=150,
    ).pack(side=tk.LEFT, padx=4)
    make_button(
        path_btn_frame,
        text="➖ Pfad löschen",
        command=remove_path,
        fg_color="#dc2626",
        hover_color="#b91c1c",
        width=140,
    ).pack(side=tk.LEFT, padx=4)

    tab3 = add_tab(tabview, "⚡ Triggerwörter")
    make_label(
        tab3,
        text="Eigene Triggerwörter und Befehle verwalten:",
        font_size=14,
        bold=True,
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    _, cmd_listbox = make_listbox_with_scrollbar(tab3, height=8)
    custom_commands: Dict[str, str] = dict(config.get("custom_commands", {}))

    def update_cmd_listbox() -> None:
        cmd_listbox.delete(0, tk.END)
        for trigger, command in custom_commands.items():
            cmd_listbox.insert(tk.END, f"🎯 '{trigger}' → {command}")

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
            new_trigger = trigger_entry.get().strip().lower()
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
            fg_color="#16a34a",
            hover_color="#15803d",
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

    cmd_btn_frame = make_frame(tab3)
    cmd_btn_frame.pack(fill=tk.X, padx=15, pady=(4, 12))
    make_button(
        cmd_btn_frame,
        text="➕ Triggerwort hinzufügen",
        command=lambda: open_trigger_editor(None),
        fg_color="#2563eb",
        hover_color="#1d4ed8",
        width=180,
    ).pack(side=tk.LEFT, padx=4)
    make_button(
        cmd_btn_frame,
        text="✏️ Bearbeiten",
        command=edit_custom_command,
        fg_color="#d97706",
        hover_color="#b45309",
        width=120,
    ).pack(side=tk.LEFT, padx=4)
    make_button(
        cmd_btn_frame,
        text="➖ Löschen",
        command=remove_custom_command,
        fg_color="#dc2626",
        hover_color="#b91c1c",
        width=110,
    ).pack(side=tk.LEFT, padx=4)

    tab4 = add_tab(tabview, "🗣️ Wakewords")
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
        if save_config(new_config, logging_enabled=new_config["logging_enabled"]):
            if on_saved is not None:
                on_saved()
            messagebox.showinfo(
                "✓ Erfolg", "Einstellungen gespeichert und aktiviert!", parent=window
            )
            window.destroy()
        else:
            messagebox.showerror(
                "✗ Fehler", "Fehler beim Speichern der Einstellungen!", parent=window
            )

    make_button(
        footer_frame,
        text="💾 Speichern",
        command=save_settings,
        font_size=13,
        bold=True,
        fg_color="#16a34a",
        hover_color="#15803d",
        width=200,
        height=38,
    ).pack(pady=8)


def show_initial_setup_window(on_saved: Optional[Callable[[], None]] = None) -> None:
    """Öffnet das Setup-Fenster beim ersten Start."""
    config = load_config()
    logging_flag = bool(config.get("logging_enabled", True))

    try:
        window = create_toplevel(
            title="Sprachassistent - Erster Setup", geometry="820x620"
        )
    except Exception as e:
        print(f"Fehler beim Erstellen des Setup-Fensters: {e}")
        save_config(get_default_config(), logging_enabled=logging_flag)
        return

    header_frame = make_frame(window)
    header_frame.pack(fill=tk.X, side=tk.TOP, padx=12, pady=(12, 4))
    make_label(
        header_frame, text="🚀 Willkommen! Erster Setup", font_size=18, bold=True
    ).pack(pady=8)

    make_label(
        window,
        text="Konfiguriere die Grundeinstellungen für deinen Sprachassistenten.",
        font_size=12,
    ).pack(pady=(2, 8))

    tabview = make_tabview(window)
    tabview.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

    tab1 = add_tab(tabview, "⚙️ Einstellungen")
    tts_var = tk.BooleanVar(value=bool(config.get("tts_enabled", True)))
    make_checkbox(
        tab1, text="Text-to-Speech aktivieren (Sprachausgabe)", variable=tts_var
    ).pack(anchor=tk.W, padx=15, pady=(14, 8))

    logging_var = tk.BooleanVar(value=logging_flag)
    make_checkbox(
        tab1,
        text="Logging aktivieren (Schreibe Logs in sprachlog.txt)",
        variable=logging_var,
    ).pack(anchor=tk.W, padx=15, pady=8)

    make_label(tab1, text="Ollama-Modell:", font_size=12, bold=True).pack(
        anchor=tk.W, padx=15, pady=(14, 4)
    )
    ollama_model_var = tk.StringVar(
        value=config.get("ollama_model", DEFAULT_OLLAMA_MODEL)
    )
    make_entry(
        tab1,
        textvariable=ollama_model_var,
        width=420,
        placeholder=DEFAULT_OLLAMA_MODEL,
    ).pack(anchor=tk.W, padx=15, pady=(0, 8))

    tab2 = add_tab(tabview, "🎵 Musik-Pfade")
    make_label(
        tab2, text="Verwalte deine Musik-Ordner:", font_size=14, bold=True
    ).pack(anchor=tk.W, padx=15, pady=(12, 4))

    _, paths_listbox = make_listbox_with_scrollbar(tab2, height=7)
    music_paths = list(config.get("music_paths", [DEFAULT_MUSIC_PATH]))
    for path in music_paths:
        paths_listbox.insert(tk.END, f"📁 {path}")

    def add_path() -> None:
        folder = filedialog.askdirectory(title="Musikordner auswählen", parent=window)
        if folder:
            expanded = os.path.abspath(os.path.expanduser(folder))
            if expanded not in music_paths:
                music_paths.append(expanded)
                paths_listbox.insert(tk.END, f"📁 {expanded}")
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
        fg_color="#16a34a",
        hover_color="#15803d",
        width=150,
    ).pack(side=tk.LEFT, padx=4)
    make_button(
        path_btn_frame,
        text="➖ Pfad löschen",
        command=remove_path,
        fg_color="#dc2626",
        hover_color="#b91c1c",
        width=140,
    ).pack(side=tk.LEFT, padx=4)

    tab3 = add_tab(tabview, "🗣️ Wakewords")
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
            "ollama_model": ollama_model_var.get().strip() or DEFAULT_OLLAMA_MODEL,
            "ollama_host": config.get("ollama_host", DEFAULT_OLLAMA_HOST),
            "music_paths": music_paths or [DEFAULT_MUSIC_PATH],
            "wakewords": normalize_wakewords(setup_wakewords),
            "custom_commands": dict(config.get("custom_commands", {})),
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
        font_size=13,
        bold=True,
        fg_color="#16a34a",
        hover_color="#15803d",
        width=220,
        height=38,
    ).pack(pady=8)


def show_rezepte_gui(logging_enabled: bool = True) -> bool:
    """Zeigt ein GUI-Fenster zur Rezeptauswahl und Mengenangabe."""
    rezepte_list = get_rezepte()
    root_win = create_toplevel(title="Rezeptauswahl", geometry="420x340")

    make_label(root_win, text="Wähle ein Rezept:", font_size=14, bold=True).pack(
        pady=10
    )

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
                        textbox = ctk.CTkTextbox(result_window, font=("Courier", 11))
                        textbox.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
                        textbox.insert("1.0", result_text)
                        textbox.configure(state="disabled")
                    else:
                        text_widget = tk.Text(
                            result_window, font=("Courier", 10), wrap=tk.WORD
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
        fg_color="#2563eb",
        hover_color="#1d4ed8",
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
        textbox = ctk.CTkTextbox(window, font=("Courier", 12))
        textbox.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        textbox.insert("1.0", result_text)
        textbox.configure(state="disabled")
    else:
        text_widget = tk.Text(window, font=("Courier", 12), wrap=tk.WORD)
        text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        text_widget.insert(tk.END, result_text)
        text_widget.config(state=tk.DISABLED)

    make_button(
        window,
        text="Klick zum Schließen",
        command=window.destroy,
        font_size=13,
        bold=True,
        fg_color="#dc2626",
        hover_color="#b91c1c",
        height=40,
    ).pack(fill=tk.X, padx=12, pady=12)

    log("Rezept-Fenster angezeigt", enabled=logging_enabled)
    return window