# list_models.py
import google.generativeai as genai
import os

try:
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
    if not GEMINI_API_KEY:
        print("Fehler: GEMINI_API_KEY Umgebungsvariable nicht gesetzt.")
    else:
        genai.configure(api_key=GEMINI_API_KEY)
        print("Verfügbare Modelle, die 'generateContent' unterstützen:")
        for m in genai.list_models():
            if 'generateContent' in m.supported_generation_methods:
                print(m.name)
except Exception as e:
    print(f"Ein Fehler ist aufgetreten: {e}")
