import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from PySide6.QtCore import QThread, Signal

OLLAMA_STARTED_BY_APP = False
_ollama_process = None
OLLAMA_URL = "http://localhost:11434"
MODEL_NAME = "gemma3:4b"
OLLAMA_INSTALLER_URL = "https://ollama.com"

def was_ollama_started_by_app() -> bool:
    return OLLAMA_STARTED_BY_APP

def stop_ollama_processes() -> None:
    global _ollama_process, OLLAMA_STARTED_BY_APP
    if _ollama_process is not None:
        try:
            _ollama_process.terminate()
            _ollama_process.wait(timeout=3)
        except Exception:
            pass
        _ollama_process = None

    if os.name == "nt":
        creation_flags = subprocess.CREATE_NO_WINDOW
        for proc_name in ("ollama.exe", "ollama app.exe"):
            try:
                subprocess.run(
                    ["taskkill", "/F", "/IM", proc_name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creation_flags,
                )
            except Exception:
                pass
    OLLAMA_STARTED_BY_APP = False

def find_ollama_executable() -> str | None:
    in_path = shutil.which("ollama")
    if in_path:
        return in_path

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidate = Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe"
        if candidate.exists():
            return str(candidate)

    program_files = os.environ.get("ProgramFiles", "")
    if program_files:
        candidate = Path(program_files) / "Ollama" / "ollama.exe"
        if candidate.exists():
            return str(candidate)

    return None


def is_ollama_server_running() -> bool:
    req = urllib.request.Request(f"{OLLAMA_URL}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def is_model_installed() -> bool:
    req = urllib.request.Request(f"{OLLAMA_URL}/api/tags", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in data.get("models", [])]
            return any(MODEL_NAME in m for m in models)
    except Exception:
        return False


def start_ollama_silently(exe_path: str) -> bool:
    global _ollama_process, OLLAMA_STARTED_BY_APP
    if is_ollama_server_running():
        return True

    creation_flags = 0
    if os.name == "nt":
        creation_flags = subprocess.CREATE_NO_WINDOW

    try:
        _ollama_process = subprocess.Popen(
            [exe_path, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creation_flags,
        )
    except Exception:
        return False

    for _ in range(15):
        if is_ollama_server_running():
            OLLAMA_STARTED_BY_APP = True
            return True
        time.sleep(0.5)

    return False



def check_environment_status() -> tuple[str, str]:
    """
    Возвращает кортеж (статус, описание):
    - 'ready': Ollama запущена и модель скачана
    - 'no_model': Ollama запущена, но нужно скачать gemma3:4b
    - 'no_ollama': Ollama не найдена на компьютере
    - 'server_failed': Ollama найдена, но не удалось запустить сервер
    """
    if is_ollama_server_running():
        if is_model_installed():
            return "ready", f"Система готова: Ollama активна, модель {MODEL_NAME} установлена."
        return "no_model", f"Движок Ollama готов, но не скачана языковая модель {MODEL_NAME} (~3 ГБ)."

    exe_path = find_ollama_executable()
    if not exe_path:
        return "no_ollama", "На компьютере не найден движок Ollama (необходим для локального перевода)."

    if start_ollama_silently(exe_path):
        if is_model_installed():
            return "ready", f"Сервер Ollama автоматически запущен, модель {MODEL_NAME} готова."
        return "no_model", f"Сервер Ollama запущен, но требуется скачать модель {MODEL_NAME} (~3 ГБ)."

    return "server_failed", "Ollama установлена, но не удалось запустить локальный сервер."


class SetupWorkerThread(QThread):
    progress_signal = Signal(int, str)
    finished_signal = Signal(str)
    error_signal = Signal(str)

    def __init__(self, task: str):
        super().__init__()
        self.task = task  # 'check', 'install_ollama', 'pull_model'

    def run(self):
        try:
            if self.task == "check":
                status, msg = check_environment_status()
                self.finished_signal.emit(f"{status}|{msg}")
            elif self.task == "install_ollama":
                self._install_ollama()
            elif self.task == "pull_model":
                self._pull_model()
        except Exception as exc:
            self.error_signal.emit(str(exc))

    def _install_ollama(self):
        installer_path = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
        self.progress_signal.emit(0, "Скачивание установщика Ollama с официального сайта...")

        req = urllib.request.Request(
            OLLAMA_INSTALLER_URL,
            headers={"User-Agent": "Ostran-Installer/1.0"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            downloaded = 0
            chunk_size = 1024 * 256
            with open(installer_path, "wb") as f:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = int(downloaded * 100 / total)
                        mb_done = downloaded / (1024 * 1024)
                        mb_tot = total / (1024 * 1024)
                        self.progress_signal.emit(
                            pct,
                            f"Скачивание Ollama: {pct}% ({mb_done:.1f} / {mb_tot:.1f} МБ)...",
                        )

        self.progress_signal.emit(100, "Установка Ollama в систему (подождите 15–30 секунд)...")
        subprocess.run([str(installer_path), "/S"], check=True)

        exe_path = find_ollama_executable()
        if exe_path:
            start_ollama_silently(exe_path)

        self.finished_signal.emit("Ollama успешно установлена!")

    def _pull_model(self):
        if not is_ollama_server_running():
            exe_path = find_ollama_executable()
            if not exe_path or not start_ollama_silently(exe_path):
                raise RuntimeError("Не удалось запустить сервер Ollama перед скачиванием модели.")

        self.progress_signal.emit(0, f"Подключение к репозиторию моделей Ollama для загрузки {MODEL_NAME}...")
        payload = json.dumps({"name": MODEL_NAME, "stream": True}).encode("utf-8")
        req = urllib.request.Request(
            f"{OLLAMA_URL}/api/pull",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=120) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8").strip()
                if not line:
                    continue
                data = json.loads(line)
                if "error" in data:
                    raise RuntimeError(data["error"])

                status_text = data.get("status", "Загрузка...")
                total = data.get("total", 0)
                completed = data.get("completed", 0)
                if total > 0:
                    pct = int(completed * 100 / total)
                    gb_done = completed / (1024 ** 3)
                    gb_tot = total / (1024 ** 3)
                    self.progress_signal.emit(
                        pct,
                        f"Скачивание модели {MODEL_NAME}: {pct}% ({gb_done:.2f} / {gb_tot:.2f} ГБ)",
                    )
                else:
                    self.progress_signal.emit(0, f"Подготовка модели: {status_text}...")

        self.finished_signal.emit(f"Модель {MODEL_NAME} успешно скачана и готова к работе!")
