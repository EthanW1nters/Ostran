import json
from pathlib import Path

SETTINGS_FILE = Path("settings.json")


def load_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "src_lang": "Английский",
        "tgt_lang": "Русский",
        "output_mode": "В окне приложения",
    }


def save_settings(data: dict) -> None:
    SETTINGS_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
