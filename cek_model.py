import json
import os
import urllib.request
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# 1. Cek model aktif di Groq
groq_key = os.getenv("GROQ_API_KEY", "").strip()
if groq_key:
    print("=== MODEL AKTIF GROQ ===")
    try:
        client = OpenAI(api_key=groq_key, base_url="https://api.groq.com/openai/v1")
        models = sorted(m.id for m in client.models.list().data)
        for m in models:
            if not any(x in m.lower() for x in ("whisper", "tts", "guard", "prompt-guard")):
                print(" -", m)
    except Exception as e:
        print("Gagal cek Groq:", e)

# 2. Cek model gratis (:free) aktif di OpenRouter
print("\n=== MODEL :free AKTIF OPENROUTER (20 Teratas) ===")
try:
    req = urllib.request.Request("https://openrouter.ai/api/v1/models")
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8")).get("data", [])
    free_models = [m["id"] for m in data if m["id"].endswith(":free")]
    for m in free_models[:20]:
        print(" -", m)
    print(f"(Total ditemukan {len(free_models)} model :free)")
except Exception as e:
    print("Gagal cek OpenRouter:", e)

# 3. Cek model aktif di Gemini
gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
if gemini_key:
    print("\n=== MODEL AKTIF GEMINI ===")
    try:
        from google import genai
        c = genai.Client(api_key=gemini_key)
        for m in c.models.list():
            if "gemini" in m.name.lower():
                print(" -", m.name.replace("models/", ""))
    except Exception as e:
        print("Gagal cek Gemini:", e)
