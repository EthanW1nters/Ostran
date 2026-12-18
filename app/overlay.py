import ctypes
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

WDA_EXCLUDEFROMCAPTURE = 0x00000011

class TranslationOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.drag_pos = None

        self.container = QWidget(self)
        self.container.setObjectName("OverlayBox")
        self.container.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.container.setStyleSheet(
            """
            QWidget#OverlayBox {
                background-color: rgba(15, 23, 42, 215);
                border: 2px solid #2563EB;
                border-radius: 8px;
            }
            QLabel {
                color: #93C5FD;
                font-family: "Segoe UI", Arial, sans-serif;
                font-size: 11px;
                font-weight: 700;
            }
            QTextEdit {
                background-color: transparent;
                border: none;
                padding: 0px;
                margin: 0px;
                color: #F8FAFC;
                font-family: "Segoe UI", Arial, sans-serif;
                font-size: 17px;
                font-weight: 700;
            }
            QPushButton {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #475569;
                border-radius: 4px;
                padding: 0px 6px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: #DC2626;
                border-color: #DC2626;
            }
            """
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.container)

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(10, 4, 10, 6)
        layout.setSpacing(2)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        title = QLabel("Ostran")
        close_btn = QPushButton("X")
        close_btn.setFixedSize(20, 18)
        close_btn.clicked.connect(self.hide)
        top.addWidget(title)
        top.addStretch()
        top.addWidget(close_btn)

        self.text_area = QTextEdit()
        self.text_area.setReadOnly(True)
        self.text_area.setFrameStyle(0)
        self.text_area.document().setDocumentMargin(0)
        self.text_area.setWordWrapMode(QTextOption.WrapMode.WordWrap)
        self.text_area.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        layout.addLayout(top)
        layout.addWidget(self.text_area, 1)

    def showEvent(self, event):
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        except Exception:
            pass

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.container.setGeometry(0, 0, self.width(), self.height())
        self.text_area.setLineWrapColumnOrWidth(max(100, self.width() - 24))

    def show_translation(self, text: str, target_rect: QRect = None):
        clean_single_block = " ".join(text.split())
        self.text_area.setPlainText(clean_single_block)
        if target_rect and target_rect.isValid():
            w = max(160, target_rect.width())
            h = max(70, target_rect.height())
            self.setGeometry(target_rect.x(), target_rect.y(), w, h)
        else:
            self.resize(520, 140)
        if not self.isVisible():
            self.show()
        self.raise_()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None
