#!/bin/bash
set -e

echo "=== System-Paketlisten aktualisieren ==="
sudo apt-get update

echo "=== System-Abhängigkeiten installieren ==="

sudo apt-get install -y \
    python3-pip \
    python3-tk \
    portaudio19-dev \
    alsa-utils \
    ffmpeg \
    mpv \
    libgirepository1.0-dev \
    gir1.2-gst-plugins-base-1.0 \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-ugly \
    gstreamer1.0-tools

echo "=== Python-Pakete via pip installieren ==="
# Installing packages into the user's home directory to avoid system-wide conflicts
python3 -m venv .venv
source .venv/bin/activate
pip3 install --user \
    vosk \
    sounddevice \
    numpy \
    playsound \
    google-generativeai \
    gTTS \
    PyGObject

echo "=== Installation abgeschlossen! ==="
echo "WICHTIG: Stellen Sie sicher, dass Sie Ihren GEMINI_API_KEY als Umgebungsvariable gesetzt haben."
echo "Fügen Sie dazu folgendes zu Ihrer ~/.bashrc oder ~/.profile hinzu:"
echo "export GEMINI_API_KEY='IHR_API_SCHLÜSSEL'"