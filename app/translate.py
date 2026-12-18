import json
import urllib.error
import urllib.request

OLLAMA_URL = "http://localhost:11434"
MODEL_NAME = "gemma3:4b"

LANG_MAP = {
    "Русский": "Russian",
    "Английский": "English",
    "Немецкий": "German",
    "Японский": "Japanese",
}


def check_ollama_connection() -> str:
    req = urllib.request.Request(f"{OLLAMA_URL}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in data.get("models", [])]
            if any(MODEL_NAME in m for m in models):
                return f"Подключение успешно: сервер Ollama активен, модель {MODEL_NAME} найдена."
            return f"Сервер Ollama работает, но модель {MODEL_NAME} не найдена в списке установленных."
    except urllib.error.URLError:
        raise RuntimeError("Не удалось подключиться к Ollama по адресу localhost:11434.")


def translate_text(text: str, src_lang: str, tgt_lang: str) -> str:
    if src_lang == tgt_lang:
        return text

    src_en = LANG_MAP.get(src_lang, src_lang)
    tgt_en = LANG_MAP.get(tgt_lang, tgt_lang)

    extra_rules = ""
    if src_lang == "Японский":
        extra_rules = (
            "Consider the context of Japanese video games and visual novels. "
            "Translate naturally and idiomatically, keep honorifics (-san, -kun, -chan) "
            "or adapt them naturally, and infer omitted subjects from context. "
        )

    prompt = (
        f"You are a professional video game and software localizer. "
        f"Translate the following text from {src_en} to {tgt_en}. "
        f"{extra_rules}"
        f"Output ONLY the final translation without any explanations, romaji, quotes, or extra comments.\n\n"
        f"Text:\n{text}"
    )

    payload = json.dumps(
        {
            "model": MODEL_NAME,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.0,
                "top_p": 0.9,
                "seed": 42,
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("response", "").strip()
    except urllib.error.URLError:
        raise RuntimeError("Нет связи с локальным сервером Ollama.")
