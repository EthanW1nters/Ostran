from PySide6.QtCore import QBuffer, QIODevice, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

def grab_rect_bytes(rect: QRect) -> bytes:
    screen = QGuiApplication.primaryScreen()
    if not screen or not rect.isValid():
        return b""
    pixmap = screen.grabWindow(
        0, rect.x(), rect.y(), rect.width(), rect.height()
    )
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    return bytes(buffer.data())

class ScreenSnipper(QWidget):
    captured = Signal(bytes, QRect)
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setCursor(Qt.CursorShape.CrossCursor)

        screen = QGuiApplication.primaryScreen()
        self.dpr = screen.devicePixelRatio()
        self.full_pixmap = screen.grabWindow(0)
        self.full_pixmap.setDevicePixelRatio(self.dpr)

        self.setGeometry(screen.geometry())
        self.start_pos = QPoint()
        self.end_pos = QPoint()
        self.is_selecting = False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            self.cancelled.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start_pos = event.position().toPoint()
            self.end_pos = self.start_pos
            self.is_selecting = True
            self.update()

    def mouseMoveEvent(self, event):
        if self.is_selecting:
            self.end_pos = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.is_selecting:
            self.is_selecting = False
            rect = QRect(self.start_pos, self.end_pos).normalized()
            self.close()

            if rect.width() < 10 or rect.height() < 10:
                self.cancelled.emit()
                return

            scaled_rect = QRect(
                int(rect.x() * self.dpr),
                int(rect.y() * self.dpr),
                int(rect.width() * self.dpr),
                int(rect.height() * self.dpr),
            )
            cropped = self.full_pixmap.copy(scaled_rect)
            cropped.setDevicePixelRatio(1.0)

            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            cropped.save(buffer, "PNG")
            self.captured.emit(bytes(buffer.data()), rect)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self.full_pixmap)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 110))

        if self.is_selecting:
            rect = QRect(self.start_pos, self.end_pos).normalized()
            src_rect = QRect(
                int(rect.x() * self.dpr),
                int(rect.y() * self.dpr),
                int(rect.width() * self.dpr),
                int(rect.height() * self.dpr),
            )
            painter.drawPixmap(rect, self.full_pixmap, src_rect)
            pen = QPen(QColor(37, 99, 235), 2)
            painter.setPen(pen)
            painter.drawRect(rect)
