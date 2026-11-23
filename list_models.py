import os
import ollama

host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")

try:
    client = ollama.Client(host=host)
    listing = client.list()
    models = (
        listing.get("models", [])
        if isinstance(listing, dict)
        else getattr(listing, "models", [])
    )
    print(f"Verfügbare lokale Ollama-Modelle ({host}):")
    for m in models:
        name = (
            m.get("model") or m.get("name")
            if isinstance(m, dict)
            else (getattr(m, "model", None) or getattr(m, "name", None))
        )
        if name:
            print(f"- {name}")
except Exception as e:
    print(f"Fehler beim Abrufen der Ollama-Modelle: {e}")