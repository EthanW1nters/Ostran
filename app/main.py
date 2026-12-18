import re
import sys
from difflib import SequenceMatcher
from pathlib import Path
from PySide6.QtCore import QRect, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


from app.capture import ScreenSnipper, grab_rect_bytes
from app.ocr import extract_text
from app.overlay import TranslationOverlay
from app.settings import load_settings, save_settings
from app.setup_manager import (
    SetupWorkerThread,
    is_ollama_server_running,
    stop_ollama_processes,
    was_ollama_started_by_app,
)
from app.translate import translate_text

STYLESHEET = """
QMainWindow, QWidget#CentralWidget {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 14px;
}

QLabel#AppTitle {
    font-size: 22px;
    font-weight: 700;
    color: #0F172A;
}

QLabel#AppSubtitle {
    font-size: 13px;
    color: #475569;
}

QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #1E293B;
}

QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 10px;
}

QComboBox {
    background-color: #FFFFFF;
    border: 1px solid #94A3B8;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 24px;
    color: #0F172A;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #94A3B8;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
    outline: none;
}

QComboBox QAbstractItemView::item {
    min-height: 28px;
    padding: 4px 10px;
    background-color: #FFFFFF;
    color: #0F172A;
}

QComboBox QAbstractItemView::item:selected,
QComboBox QAbstractItemView::item:hover {
    background-color: #2563EB;
    color: #FFFFFF;
}

QComboBox:focus, QTextEdit:focus, QPushButton:focus {
    border: 2px solid #2563EB;
    outline: none;
}

QTextEdit {
    background-color: #FFFFFF;
    border: 1px solid #94A3B8;
    border-radius: 8px;
    padding: 10px;
    font-size: 14px;
    color: #0F172A;
}

QTextEdit#ResultBox {
    background-color: #F1F5F9;
}

QPushButton {
    background-color: #FFFFFF;
    border: 1px solid #94A3B8;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
    color: #0F172A;
    min-height: 24px;
}

QPushButton:hover {
    background-color: #F1F5F9;
}

QPushButton:disabled {
    background-color: #E2E8F0;
    color: #94A3B8;
    border-color: #CBD5E1;
}

QPushButton#PrimaryButton {
    background-color: #2563EB;
    border: 1px solid #1D4ED8;
    color: #FFFFFF;
    font-size: 15px;
    padding: 10px 18px;
}

QPushButton#PrimaryButton:hover {
    background-color: #1D4ED8;
}

QPushButton#PrimaryButton:disabled {
    background-color: #93C5FD;
    border-color: #93C5FD;
    color: #EFF6FF;
}

QPushButton#SetupActionButton {
    background-color: #059669;
    border: 1px solid #047857;
    color: #FFFFFF;
    padding: 6px 14px;
}

QPushButton#SetupActionButton:hover {
    background-color: #047857;
}

QPushButton#LiveActiveButton {
    background-color: #DC2626;
    border: 1px solid #B91C1C;
    color: #FFFFFF;
}

QFrame#StatusBanner[state="idle"] {
    background-color: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 8px;
}

QFrame#StatusBanner[state="loading"] {
    background-color: #FEF3C7;
    border: 1px solid #FDE68A;
    border-radius: 8px;
}

QFrame#StatusBanner[state="success"] {
    background-color: #DCFCE7;
    border: 1px solid #86EFAC;
    border-radius: 8px;
}

QFrame#StatusBanner[state="error"] {
    background-color: #FEE2E2;
    border: 1px solid #FCA5A5;
    border-radius: 8px;
}

QFrame#StatusBanner QLabel {
    color: #0F172A;
    font-weight: 500;
}

QProgressBar {
    border: none;
    background-color: #E2E8F0;
    border-radius: 4px;
    height: 8px;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 4px;
}
"""

class WorkerThread(QThread):
    finished_signal = Signal(str)
    error_signal = Signal(str)

    def __init__(
        self,
        mode: str,
        text: str = "",
        image_bytes: bytes = b"",
        src_lang: str = "",
        tgt_lang: str = "",
    ):
        super().__init__()
        self.mode = mode
        self.text = text
        self.image_bytes = image_bytes
        self.src_lang = src_lang
        self.tgt_lang = tgt_lang

    def run(self):
        try:
            if self.mode == "ocr":
                extracted = extract_text(self.image_bytes)
                self.finished_signal.emit(extracted)
            elif self.mode == "translate":
                result = translate_text(self.text, self.src_lang, self.tgt_lang)
                self.finished_signal.emit(result)
        except Exception as exc:
            self.error_signal.emit(str(exc))

class OstranWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ostran — локальный экранный переводчик")
        self.setMinimumSize(600, 650)
        self.resize(920, 720)

        self.settings = load_settings()
        self.worker = None
        self.setup_worker = None
        self.snipper = None
        self.overlay = TranslationOverlay()
        self.last_capture_rect = QRect()
        self.auto_translate_after_ocr = False
        self.pending_setup_action = None

        self.is_live_mode = False
        self.last_live_ocr_text = ""
        self.pending_live_text = ""
        self.last_frame_bytes = b""
        self.translation_cache = {}
        self.live_timer = QTimer(self)
        self.live_timer.setInterval(400)
        self.live_timer.timeout.connect(self._on_live_tick)

        self._build_ui()
        self._apply_tab_order()
        self._update_translate_button_state()
        QTimer.singleShot(150, self.run_environment_check)

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        header_layout = QVBoxLayout()
        header_layout.setSpacing(2)

        title = QLabel("Ostran — экранный переводчик")
        title.setObjectName("AppTitle")
        subtitle = QLabel(
            "Захват области экрана, локальный OCR и перевод нейросетью gemma3:4b поверх игр и программ"
        )
        subtitle.setObjectName("AppSubtitle")
        subtitle.setWordWrap(True)

        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)
        root.addLayout(header_layout)

        settings_card = QFrame()
        settings_card.setObjectName("Card")
        settings_layout = QHBoxLayout(settings_card)
        settings_layout.setContentsMargins(14, 12, 14, 12)
        settings_layout.setSpacing(12)

        self.src_lang_combo = QComboBox()
        self.src_lang_combo.addItems(["Английский", "Японский", "Немецкий", "Русский"])
        self.src_lang_combo.setCurrentText(self.settings.get("src_lang", "Английский"))
        self.src_lang_combo.setAccessibleName("Язык оригинала")

        self.tgt_lang_combo = QComboBox()
        self.tgt_lang_combo.addItems(["Русский", "Английский", "Японский", "Немецкий"])
        self.tgt_lang_combo.setCurrentText(self.settings.get("tgt_lang", "Русский"))
        self.tgt_lang_combo.setAccessibleName("Язык перевода")

        self.output_mode_combo = QComboBox()
        self.output_mode_combo.addItems(
            ["Поверх оригинала (оверлей)", "В окне приложения"]
        )
        self.output_mode_combo.setCurrentText(
            self.settings.get("output_mode", "Поверх оригинала (оверлей)")
        )
        self.output_mode_combo.setAccessibleName("Режим вывода перевода")

        self.check_model_btn = QPushButton("Проверить систему")
        self.check_model_btn.clicked.connect(self.run_environment_check)

        settings_layout.addWidget(QLabel("Из:"))
        settings_layout.addWidget(self.src_lang_combo, 1)
        settings_layout.addWidget(QLabel("В:"))
        settings_layout.addWidget(self.tgt_lang_combo, 1)
        settings_layout.addWidget(QLabel("Вывод:"))
        settings_layout.addWidget(self.output_mode_combo, 1)
        settings_layout.addWidget(self.check_model_btn)

        root.addWidget(settings_card)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)

        input_card = QFrame()
        input_card.setObjectName("Card")
        input_layout = QVBoxLayout(input_card)
        input_layout.setContentsMargins(14, 12, 14, 12)
        input_layout.setSpacing(8)

        input_top = QHBoxLayout()
        input_label = QLabel("Исходный текст или область экрана")
        input_label.setObjectName("SectionTitle")

        self.live_btn = QPushButton("Автоперевод области (Live)")
        self.live_btn.clicked.connect(self.on_toggle_live)

        self.capture_btn = QPushButton("Разовый захват области")
        self.capture_btn.clicked.connect(self.on_start_single_capture)

        self.load_image_btn = QPushButton("Загрузить файл")
        self.load_image_btn.clicked.connect(self.on_load_image)

        self.clear_btn = QPushButton("Очистить")
        self.clear_btn.clicked.connect(self.on_clear)

        input_top.addWidget(input_label)
        input_top.addStretch()
        input_top.addWidget(self.live_btn)
        input_top.addWidget(self.capture_btn)
        input_top.addWidget(self.load_image_btn)
        input_top.addWidget(self.clear_btn)

        self.input_edit = QTextEdit()
        self.input_edit.setPlaceholderText(
            "Нажмите «Автоперевод области (Live)», выделите зону субтитров в игре, и перевод будет обновляться поверх неё..."
        )
        self.input_edit.textChanged.connect(self._on_input_changed)

        input_layout.addLayout(input_top)
        input_layout.addWidget(self.input_edit)

        output_card = QFrame()
        output_card.setObjectName("Card")
        output_layout = QVBoxLayout(output_card)
        output_layout.setContentsMargins(14, 12, 14, 12)
        output_layout.setSpacing(8)

        output_top = QHBoxLayout()
        output_label = QLabel("Результат перевода")
        output_label.setObjectName("SectionTitle")

        self.copy_btn = QPushButton("Скопировать перевод")
        self.copy_btn.setEnabled(False)
        self.copy_btn.clicked.connect(self.on_copy_result)

        output_top.addWidget(output_label)
        output_top.addStretch()
        output_top.addWidget(self.copy_btn)

        self.output_edit = QTextEdit()
        self.output_edit.setObjectName("ResultBox")
        self.output_edit.setReadOnly(True)
        self.output_edit.setPlaceholderText(
            "Здесь дублируется текст перевода, который отображается в оверлее поверх игры..."
        )

        output_layout.addLayout(output_top)
        output_layout.addWidget(self.output_edit)

        splitter.addWidget(input_card)
        splitter.addWidget(output_card)
        root.addWidget(splitter, 1)

        self.status_banner = QFrame()
        self.status_banner.setObjectName("StatusBanner")
        status_layout = QVBoxLayout(self.status_banner)
        status_layout.setContentsMargins(14, 10, 14, 10)
        status_layout.setSpacing(6)

        status_row = QHBoxLayout()
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)

        self.setup_action_btn = QPushButton()
        self.setup_action_btn.setObjectName("SetupActionButton")
        self.setup_action_btn.hide()
        self.setup_action_btn.clicked.connect(self.on_setup_action_clicked)

        status_row.addWidget(self.status_label, 1)
        status_row.addWidget(self.setup_action_btn)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.hide()

        status_layout.addLayout(status_row)
        status_layout.addWidget(self.progress_bar)
        root.addWidget(self.status_banner)

        action_layout = QHBoxLayout()
        action_layout.addStretch()

        self.translate_btn = QPushButton("Перевести текст")
        self.translate_btn.setObjectName("PrimaryButton")
        self.translate_btn.clicked.connect(self.on_translate)

        action_layout.addWidget(self.translate_btn)
        root.addLayout(action_layout)

    def _apply_tab_order(self):
        self.setTabOrder(self.src_lang_combo, self.tgt_lang_combo)
        self.setTabOrder(self.tgt_lang_combo, self.output_mode_combo)
        self.setTabOrder(self.output_mode_combo, self.check_model_btn)
        self.setTabOrder(self.check_model_btn, self.live_btn)
        self.setTabOrder(self.live_btn, self.capture_btn)
        self.setTabOrder(self.capture_btn, self.load_image_btn)
        self.setTabOrder(self.load_image_btn, self.input_edit)
        self.setTabOrder(self.input_edit, self.translate_btn)
        self.setTabOrder(self.translate_btn, self.copy_btn)
        self.setTabOrder(self.copy_btn, self.clear_btn)

    def set_ui_state(self, state: str, message: str, progress: int | None = None):
        self.status_banner.setProperty("state", state)
        self.status_banner.style().unpolish(self.status_banner)
        self.status_banner.style().polish(self.status_banner)

        self.status_label.setText(message)
        is_loading = state == "loading"

        if is_loading:
            if progress is not None and progress > 0:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(progress)
            else:
                self.progress_bar.setRange(0, 0)
            self.progress_bar.show()
        else:
            self.progress_bar.hide()

        has_text = bool(self.input_edit.toPlainText().strip())
        self.translate_btn.setDisabled(is_loading or not has_text)
        self.check_model_btn.setDisabled(is_loading)
        self.load_image_btn.setDisabled(is_loading or self.is_live_mode)
        self.capture_btn.setDisabled(is_loading or self.is_live_mode)

    def run_environment_check(self):
        self.setup_action_btn.hide()
        self.pending_setup_action = None
        self.set_ui_state("loading", "Проверка и автозапуск локального движка Ollama...")
        self.setup_worker = SetupWorkerThread(task="check")
        self.setup_worker.finished_signal.connect(self._on_env_check_done)
        self.setup_worker.error_signal.connect(self._on_setup_error)
        self.setup_worker.start()

    def _on_env_check_done(self, payload: str):
        status, msg = payload.split("|", 1)
        if status == "ready":
            self.setup_action_btn.hide()
            self.pending_setup_action = None
            self.set_ui_state("success", msg)
        elif status == "no_ollama":
            self.pending_setup_action = "install_ollama"
            self.setup_action_btn.setText("Установить Ollama")
            self.setup_action_btn.show()
            self.set_ui_state("error", msg)
        elif status == "no_model":
            self.pending_setup_action = "pull_model"
            self.setup_action_btn.setText("Скачать модель (3 ГБ)")
            self.setup_action_btn.show()
            self.set_ui_state("error", msg)
        else:
            self.pending_setup_action = "install_ollama"
            self.setup_action_btn.setText("Переустановить Ollama")
            self.setup_action_btn.show()
            self.set_ui_state("error", msg)

    def on_setup_action_clicked(self):
        if not self.pending_setup_action:
            return
        task = self.pending_setup_action
        self.setup_action_btn.hide()
        self.set_ui_state("loading", "Подготовка установки...", progress=0)
        self.setup_worker = SetupWorkerThread(task=task)
        self.setup_worker.progress_signal.connect(self._on_setup_progress)
        self.setup_worker.finished_signal.connect(self._on_setup_task_finished)
        self.setup_worker.error_signal.connect(self._on_setup_error)
        self.setup_worker.start()

    def _on_setup_progress(self, pct: int, msg: str):
        self.set_ui_state("loading", msg, progress=pct)

    def _on_setup_task_finished(self, msg: str):
        self.set_ui_state("success", msg)
        QTimer.singleShot(800, self.run_environment_check)

    def _on_setup_error(self, error_msg: str):
        self.setup_action_btn.show()
        self.set_ui_state(
            "error",
            f"Ошибка настройки: {error_msg} Проверьте подключение к интернету и повторите попытку.",
        )

    def _on_input_changed(self):
        has_text = bool(self.input_edit.toPlainText().strip())
        self._update_translate_button_state()
        if (
            has_text
            and self.status_banner.property("state") == "idle"
            and not self.is_live_mode
        ):
            self.set_ui_state(
                "idle",
                "Текст готов к переводу. Нажмите «Перевести текст».",
            )

    def _update_translate_button_state(self):
        has_text = bool(self.input_edit.toPlainText().strip())
        self.translate_btn.setEnabled(has_text)

    def on_toggle_live(self):
        if self.is_live_mode:
            self._stop_live_mode()
            self.set_ui_state("idle", "Режим автоперевода (Live) остановлен.")
            return

        self.is_live_mode = True
        self.last_live_ocr_text = ""
        self.pending_live_text = ""
        self.live_btn.setText("Остановить Live-перевод")
        self.live_btn.setObjectName("LiveActiveButton")
        self.live_btn.style().unpolish(self.live_btn)
        self.live_btn.style().polish(self.live_btn)

        self.overlay.hide()
        self.showMinimized()
        QTimer.singleShot(250, self._open_snipper)

    def _stop_live_mode(self):
        self.is_live_mode = False
        self.live_timer.stop()
        self.live_btn.setText("Автоперевод области (Live)")
        self.live_btn.setObjectName("")
        self.live_btn.style().unpolish(self.live_btn)
        self.live_btn.style().polish(self.live_btn)

    def on_start_single_capture(self):
        if self.is_live_mode:
            self._stop_live_mode()
        self.overlay.hide()
        self.showMinimized()
        QTimer.singleShot(250, self._open_snipper)

    def _open_snipper(self):
        self.snipper = ScreenSnipper()
        self.snipper.captured.connect(self._on_screen_captured)
        self.snipper.cancelled.connect(self._on_capture_cancelled)
        self.snipper.show()

    def _on_capture_cancelled(self):
        if self.is_live_mode:
            self._stop_live_mode()
        self.showNormal()
        self.activateWindow()
        self.set_ui_state("idle", "Выделение области экрана отменено.")

    def _on_screen_captured(self, image_bytes: bytes, rect: QRect):
        self.last_capture_rect = rect
        if self.is_live_mode:
            self.output_mode_combo.setCurrentText("Поверх оригинала (оверлей)")
            self.pending_live_text = ""
            self.last_live_ocr_text = ""
            self.last_frame_bytes = b""
            self.live_timer.start()
            self.set_ui_state(
                "loading",
                "Ожидание стабилизации текста в выделенной области...",
            )
            return

        if self.output_mode_combo.currentText() == "В окне приложения":
            self.showNormal()
            self.activateWindow()

        self.auto_translate_after_ocr = True
        self.set_ui_state(
            "loading", "Распознавание текста с выделенной области (RapidOCR)..."
        )
        self.worker = WorkerThread(mode="ocr", image_bytes=image_bytes)
        self.worker.finished_signal.connect(self._on_ocr_success)
        self.worker.error_signal.connect(self._on_worker_error)
        self.worker.start()

    def _on_live_tick(self):
        if not self.is_live_mode or not self.last_capture_rect.isValid():
            return
        if self.worker is not None and self.worker.isRunning():
            return

        img_bytes = grab_rect_bytes(self.last_capture_rect)
        if not img_bytes or img_bytes == self.last_frame_bytes:
            return

        self.last_frame_bytes = img_bytes
        self.auto_translate_after_ocr = True
        self.worker = WorkerThread(mode="ocr", image_bytes=img_bytes)
        self.worker.finished_signal.connect(self._on_ocr_success)
        self.worker.error_signal.connect(self._on_worker_error)
        self.worker.start()

    def _normalize_text(self, text: str) -> str:
        cleaned = re.sub(r"\s+", " ", text).strip().lower()
        return re.sub(
            r"^[^\wа-яё\u3040-\u30ff\u4e00-\u9faf]+|[^\wа-яё\u3040-\u30ff\u4e00-\u9faf]+$",
            "",
            cleaned,
        )

    def _is_same_text(self, text1: str, text2: str) -> bool:
        n1 = self._normalize_text(text1)
        n2 = self._normalize_text(text2)
        if not n1 or not n2:
            return False
        if n1 == n2:
            return True
        return SequenceMatcher(None, n1, n2).ratio() >= 0.88

    def _on_ocr_success(self, recognized_text: str):
        clean_text = recognized_text.strip()
        if not clean_text:
            if self.is_live_mode:
                self.pending_live_text = ""
                return
            self.showNormal()
            self.activateWindow()
            self.set_ui_state(
                "error",
                "На изображении не удалось найти текст. Попробуйте выделить область крупнее.",
            )
            return

        if self.is_live_mode:
            if self._is_same_text(clean_text, self.last_live_ocr_text):
                return

            if not self._is_same_text(clean_text, self.pending_live_text):
                self.pending_live_text = clean_text
                return

        self.last_live_ocr_text = clean_text
        self.pending_live_text = ""
        self.input_edit.setPlainText(clean_text)

        if self.auto_translate_after_ocr:
            self.auto_translate_after_ocr = False
            self.on_translate()
        else:
            self.set_ui_state(
                "idle",
                "Текст успешно распознан. Проверьте его и нажмите «Перевести текст».",
            )

    def on_load_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите скриншот с текстом",
            "",
            "Изображения (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if not file_path:
            return

        try:
            data = Path(file_path).read_bytes()
            self.last_capture_rect = QRect()
            self.auto_translate_after_ocr = False
            self.set_ui_state(
                "loading",
                f"Распознавание файла «{Path(file_path).name}» через RapidOCR...",
            )
            self.worker = WorkerThread(mode="ocr", image_bytes=data)
            self.worker.finished_signal.connect(self._on_ocr_success)
            self.worker.error_signal.connect(self._on_worker_error)
            self.worker.start()
        except Exception as exc:
            self.set_ui_state(
                "error",
                f"Ошибка чтения файла: {exc}. Выберите корректное изображение PNG или JPG.",
            )

    def on_clear(self):
        if self.is_live_mode:
            self._stop_live_mode()
        self.last_live_ocr_text = ""
        self.pending_live_text = ""
        self.last_frame_bytes = b""
        self.input_edit.clear()
        self.output_edit.clear()
        self.copy_btn.setEnabled(False)
        self.overlay.hide()
        self.set_ui_state(
            "idle", "Поля очищены. Выделите область экрана или введите новый текст."
        )

    def on_copy_result(self):
        text = self.output_edit.toPlainText()
        if text:
            QGuiApplication.clipboard().setText(text)
            self.set_ui_state("success", "Перевод скопирован в буфер обмена.")

    def on_translate(self):
        source_text = self.input_edit.toPlainText().strip()
        if not source_text:
            self.set_ui_state(
                "error",
                "Поле ввода пустое. Выделите область экрана или введите текст.",
            )
            return

        src_lang = self.src_lang_combo.currentText()
        tgt_lang = self.tgt_lang_combo.currentText()
        output_mode = self.output_mode_combo.currentText()

        save_settings(
            {"src_lang": src_lang, "tgt_lang": tgt_lang, "output_mode": output_mode}
        )

        cache_key = (self._normalize_text(source_text), src_lang, tgt_lang)
        if cache_key in self.translation_cache:
            self._on_translate_success(self.translation_cache[cache_key])
            return

        self.set_ui_state(
            "loading",
            f"Выполняется перевод ({src_lang} -> {tgt_lang})...",
        )
        self.worker = WorkerThread(
            mode="translate",
            text=source_text,
            src_lang=src_lang,
            tgt_lang=tgt_lang,
        )
        self.worker.finished_signal.connect(
            lambda res, k=cache_key: self._cache_and_show(k, res)
        )
        self.worker.error_signal.connect(self._on_worker_error)
        self.worker.start()

    def _cache_and_show(self, cache_key, translated_text: str):
        self.translation_cache[cache_key] = translated_text
        self._on_translate_success(translated_text)

    def _on_translate_success(self, translated_text: str):
        self.output_edit.setPlainText(translated_text)
        self.copy_btn.setEnabled(True)

        if self.output_mode_combo.currentText() == "Поверх оригинала (оверлей)":
            self.overlay.show_translation(translated_text, self.last_capture_rect)
            msg = (
                "Live-режим активен: перевод обновляется поверх выделенной области игры."
                if self.is_live_mode
                else "Перевод выполнен и показан в плавающем окне поверх экрана."
            )
            self.set_ui_state("success", msg)
        else:
            self.showNormal()
            self.activateWindow()
            self.set_ui_state(
                "success",
                "Перевод успешно выполнен. Вы можете скопировать результат.",
            )

    def _on_worker_error(self, error_msg: str):
        if self.is_live_mode:
            self._stop_live_mode()
        self.showNormal()
        self.activateWindow()
        self.set_ui_state(
            "error",
            f"Ошибка: {error_msg} Нажмите «Проверить систему», чтобы автоматически запустить движок.",
        )

    def closeEvent(self, event):
        self.live_timer.stop()
        self.overlay.close()
        if self.worker is not None and self.worker.isRunning():
            self.worker.quit()
            self.worker.wait(1500)
        if self.setup_worker is not None and self.setup_worker.isRunning():
            self.setup_worker.quit()
            self.setup_worker.wait(1500)

        if was_ollama_started_by_app():
            stop_ollama_processes()
        elif is_ollama_server_running():
            reply = QMessageBox.question(
                self,
                "Завершение работы Ollama",
                "Движок Ollama был запущен вручную до открытия Ostran.\n"
                "Закрыть Ollama вместе с приложением, чтобы освободить оперативную память?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                stop_ollama_processes()

        super().closeEvent(event)

def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)
    window = OstranWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
