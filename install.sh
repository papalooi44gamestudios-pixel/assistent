#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
VENV_PYTHON="${VENV_DIR}/bin/python"
VENV_PIP="${VENV_DIR}/bin/pip"

PIPER_DIR="${SCRIPT_DIR}/models/piper"
PIPER_MODEL_NAME="de_DE-thorsten-medium.onnx"
PIPER_JSON_NAME="de_DE-thorsten-medium.onnx.json"
PIPER_MODEL_PATH="${PIPER_DIR}/${PIPER_MODEL_NAME}"
PIPER_JSON_PATH="${PIPER_DIR}/${PIPER_JSON_NAME}"

PIPER_BASE_URL="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/de/de_DE/thorsten/medium"
PIPER_MODEL_URL="${PIPER_BASE_URL}/${PIPER_MODEL_NAME}?download=true"
PIPER_JSON_URL="${PIPER_BASE_URL}/${PIPER_JSON_NAME}?download=true"

log_info() {
    echo -e "\033[1;36m[INFO]\033[0m $*"
}

log_ok() {
    echo -e "\033[1;32m[OK]\033[0m $*"
}

log_warn() {
    echo -e "\033[1;33m[WARN]\033[0m $*"
}

log_err() {
    echo -e "\033[1;31m[ERR]\033[0m $*" >&2
}

ensure_venv_exists() {
    if [[ -x "$VENV_PYTHON" ]] && "$VENV_PYTHON" -c "import sys; assert sys.prefix != sys.base_prefix" >/dev/null 2>&1; then
        log_ok "Vorhandenes .venv gefunden und gültig: ${VENV_DIR}"
    else
        if [[ -d "$VENV_DIR" ]]; then
            log_warn "Bestehendes .venv unvollständig oder beschädigt – baue es neu auf..."
            rm -rf "$VENV_DIR"
        else
            log_info "Kein .venv vorhanden – erstelle ${VENV_DIR}..."
        fi
        python3 -m venv "$VENV_DIR"
        log_ok ".venv erstellt: ${VENV_DIR}"
    fi
}

enter_venv_once() {
    ensure_venv_exists
    export VIRTUAL_ENV="$VENV_DIR"
    export PATH="${VENV_DIR}/bin:${PATH}"

    if [[ "${INSTALL_VENV_ACTIVE:-0}" != "1" ]]; then
        export INSTALL_VENV_ACTIVE=1
        log_info "Aktiviere Projekt-.venv (${VENV_DIR}/bin) und starte Einrichtung..."
        exec /bin/bash "$0" "$@"
    fi
}

run_in_venv() {
    VIRTUAL_ENV="$VENV_DIR" PATH="${VENV_DIR}/bin:${PATH}" "$@"
}

python_module_installed() {
    local mod_name="$1"
    run_in_venv "$VENV_PYTHON" -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('${mod_name}') else 1)" >/dev/null 2>&1
}

download_if_missing() {
    local url="$1"
    local dest="$2"
    local label="$3"
    local tmp_dest="${dest}.part"

    if [[ -s "$dest" ]]; then
        log_ok "${label} bereits vorhanden: ${dest} ($(du -h "$dest" | cut -f1))"
        return 0
    fi

    log_info "${label} fehlt – lade herunter..."
    mkdir -p "$(dirname "$dest")"
    rm -f "$tmp_dest"

    if command -v curl >/dev/null 2>&1; then
        curl -fL --progress-bar "$url" -o "$tmp_dest"
    elif command -v wget >/dev/null 2>&1; then
        wget -q --show-progress -O "$tmp_dest" "$url"
    else
        log_err "Weder 'curl' noch 'wget' verfügbar für ${label}."
        return 1
    fi

    if [[ ! -s "$tmp_dest" ]]; then
        rm -f "$tmp_dest"
        log_err "Download leer oder fehlgeschlagen: ${label}"
        return 1
    fi

    mv "$tmp_dest" "$dest"
    log_ok "${label} heruntergeladen: ${dest}"
    return 0
}

if [[ ! -f "${SCRIPT_DIR}/assistent.py" ]]; then
    log_err "assistent.py wurde in ${SCRIPT_DIR} nicht gefunden."
    exit 1
fi

# Schritt 1: .venv prüfen/erstellen und genau einmal mit gesetztem .venv-PATH neu starten
enter_venv_once "$@"

ACTIVE_PY="$(run_in_venv command -v python3)"
log_ok "Umgebung aktiv: VIRTUAL_ENV=${VIRTUAL_ENV} | python3=${ACTIVE_PY}"

# Schritt 2: Python-Pakete nur bei Bedarf im .venv installieren
missing_pkgs=()
declare -A pkg_module_map=(
    ["piper-tts"]="piper"
    ["vosk"]="vosk"
    ["requests"]="requests"
    ["customtkinter"]="customtkinter"
)

if [[ -f "${SCRIPT_DIR}/requirements.txt" ]]; then
    log_info "Prüfe Abhängigkeiten aus requirements.txt im .venv..."
    if ! run_in_venv "$VENV_PIP" install --upgrade --no-input -r "${SCRIPT_DIR}/requirements.txt"; then
        log_warn "requirements.txt konnte nicht vollständig installiert werden – prüfe Kernpakete einzeln."
    fi
fi

for pkg in "${!pkg_module_map[@]}"; do
    mod="${pkg_module_map[$pkg]}"
    if python_module_installed "$mod"; then
        log_ok "Python-Modul '${mod}' bereits im .venv installiert."
    else
        log_warn "Python-Modul '${mod}' fehlt im .venv – markiere '${pkg}' zur Installation."
        missing_pkgs+=("$pkg")
    fi
done

if ((${#missing_pkgs[@]} > 0)); then
    log_info "Installiere fehlende Pakete im .venv: ${missing_pkgs[*]}"
    run_in_venv "$VENV_PIP" install --upgrade --no-input "${missing_pkgs[@]}"
else
    log_ok "Alle benötigten Python-Pakete sind bereits im .venv vorhanden."
fi

# Schritt 3: Verzeichnisse und Dateien prüfen/ergänzen
for dir_path in "${SCRIPT_DIR}/models" "$PIPER_DIR"; do
    if [[ -d "$dir_path" ]]; then
        log_ok "Verzeichnis vorhanden: ${dir_path}"
    else
        mkdir -p "$dir_path"
        log_info "Verzeichnis angelegt: ${dir_path}"
    fi
done

if [[ -s "${SCRIPT_DIR}/agent.md" ]]; then
    log_ok "agent.md bereits vorhanden: ${SCRIPT_DIR}/agent.md"
else
    log_info "agent.md fehlt oder ist leer – initialisiere über .venv..."
    run_in_venv "$VENV_PYTHON" -c "from config_manager import ensure_agent_file; ensure_agent_file()"
fi

# Schritt 4: Piper-Modell & JSON nur herunterladen, wenn noch nicht vorhanden
download_if_missing "$PIPER_MODEL_URL" "$PIPER_MODEL_PATH" "Piper-Modell (${PIPER_MODEL_NAME})" || true
download_if_missing "$PIPER_JSON_URL" "$PIPER_JSON_PATH" "Piper-Config (${PIPER_JSON_NAME})" || true

# Schritt 5: Start-Skript erzeugen
START_SCRIPT="${SCRIPT_DIR}/start_assistent.sh"
cat > "$START_SCRIPT" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"

if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
    echo "Fehler: .venv nicht gefunden unter ${VENV_DIR}. Bitte zuerst ./install.sh ausführen." >&2
    exit 1
fi

export VIRTUAL_ENV="$VENV_DIR"
export PATH="${VENV_DIR}/bin:${PATH}"
exec "${VENV_DIR}/bin/python" "${SCRIPT_DIR}/assistent.py" "$@"
EOF
chmod +x "$START_SCRIPT"
log_ok "Starter bereit: ${START_SCRIPT}"

log_ok "Prüfung und Einrichtung im .venv abgeschlossen."