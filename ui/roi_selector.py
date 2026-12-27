"""One-drag screen region (ROI) selector dialog."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QDialog, QWidget

from vision.capture import ROI


class ROISelectorDialog(QDialog):
    """Fullscreen translucent drag-to-select widget returning a screen ROI."""

    roi_selected = Signal(int, int, int, int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tahta Alanını Seç")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)

        screen = QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.virtualGeometry())
        else:
            self.resize(1280, 720)

        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None
        self.selected_roi: Optional[ROI] = None

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.globalPosition().toPoint()
            self._current = self._origin
            self.update()
        elif event.button() == Qt.MouseButton.RightButton:
            self.reject()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._origin is not None:
            self._current = event.globalPosition().toPoint()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._origin is not None and self._current is not None:
            rect = QRect(self._origin, self._current).normalized()
            if rect.width() >= 48 and rect.height() >= 48:
                self.selected_roi = ROI(rect.x(), rect.y(), rect.width(), rect.height())
                self.roi_selected.emit(rect.x(), rect.y(), rect.width(), rect.height())
                self.accept()
            else:
                self._origin = None
                self._current = None
                self.update()

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            self.reject()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(15, 23, 42, 110))
        painter.setPen(QColor(248, 250, 252))
        painter.drawText(24, 34, "Candy Crush tahtasını fareyle sürükleyip seçin (İptal: ESC / Sağ Tık)")

        if self._origin is not None and self._current is not None:
            top_left = self.mapFromGlobal(self._origin)
            bot_right = self.mapFromGlobal(self._current)
            rect = QRect(top_left, bot_right).normalized()
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(rect, Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setPen(QPen(QColor(34, 211, 153), 2.5))
            painter.setBrush(QBrush(QColor(34, 211, 153, 25)))
            painter.drawRect(rect)
        painter.end()
