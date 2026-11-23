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
