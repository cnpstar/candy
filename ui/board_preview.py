"""Interactive live mini preview of the recognized board for instant error checks and 1-click calibration."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QMenu, QWidget

from engine.models import BlockerType, BoardState, CandyColor, Cell, SpecialType
from solver.search import MoveRecommendation

_COLOR_QT: dict[CandyColor, QColor] = {
    CandyColor.RED: QColor(232, 42, 42),
    CandyColor.BLUE: QColor(36, 138, 240),
    CandyColor.GREEN: QColor(42, 190, 62),
    CandyColor.YELLOW: QColor(246, 212, 34),
    CandyColor.ORANGE: QColor(248, 134, 24),
    CandyColor.PURPLE: QColor(186, 62, 224),
    CandyColor.NONE: QColor(71, 85, 105),
    CandyColor.UNKNOWN: QColor(100, 116, 139),
}

CALIBRATION_MENU_ITEMS: list[tuple[str, str]] = [
    ("Kırmızı Şeker", "red"),
    ("Mavi Şeker", "blue"),
    ("Yeşil Şeker", "green"),
    ("Sarı Şeker", "yellow"),
    ("Turuncu Şeker", "orange"),
    ("Mor Şeker", "purple"),
    ("Yatay Çizgili (Kırmızı)", "red_striped_h"),
    ("Yatay Çizgili (Mavi)", "blue_striped_h"),
    ("Yatay Çizgili (Yeşil)", "green_striped_h"),
    ("Yatay Çizgili (Sarı)", "yellow_striped_h"),
    ("Yatay Çizgili (Turuncu)", "orange_striped_h"),
    ("Yatay Çizgili (Mor)", "purple_striped_h"),
    ("Dikey Çizgili (Kırmızı)", "red_striped_v"),
    ("Dikey Çizgili (Mavi)", "blue_striped_v"),
    ("Dikey Çizgili (Yeşil)", "green_striped_v"),
    ("Dikey Çizgili (Sarı)", "yellow_striped_v"),
    ("Dikey Çizgili (Turuncu)", "orange_striped_v"),
    ("Dikey Çizgili (Mor)", "purple_striped_v"),
    ("Paketli (Kırmızı)", "red_wrapped"),
    ("Paketli (Mavi)", "blue_wrapped"),
    ("Paketli (Yeşil)", "green_wrapped"),
    ("Paketli (Sarı)", "yellow_wrapped"),
    ("Paketli (Turuncu)", "orange_wrapped"),
    ("Paketli (Mor)", "purple_wrapped"),
    ("Renk Bombası", "color_bomb"),
    ("Jöle Balığı", "jelly_fish"),
    ("Krema (Frosting)", "frosting_1"),
    ("Çikolata", "chocolate"),
    ("Meyankökü Girdabı", "licorice_swirl"),
    ("Malzeme", "ingredient"),
    ("Delik / Boşluk", "hole"),
]


class BoardPreviewWidget(QWidget):
    """Clickable mini matrix preview highlighting low-confidence cells and best move."""

    cell_calibrated = Signal(int, int, str)  # row, col, class_key

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(250, 250)
        self._board: Optional[BoardState] = None
        self._best_move: Optional[MoveRecommendation] = None
        self._cell_px: float = 24.0
        self._offset_x: float = 0.0
        self._offset_y: float = 0.0
        self.setToolTip("Hatalı okunan bir hücreye tıklayıp tek tık şablon kalibrasyonu yapabilirsiniz.")

    def set_state(
        self,
        board: Optional[BoardState],
        best_move: Optional[MoveRecommendation] = None,
    ) -> None:
        self._board = board
        self._best_move = best_move
        self.update()

    def _hit_test(self, x: float, y: float) -> Optional[tuple[int, int]]:
        if self._board is None or self._cell_px <= 1.0:
            return None
        c = int((x - self._offset_x) / self._cell_px)
        r = int((y - self._offset_y) / self._cell_px)
        if 0 <= r < self._board.rows and 0 <= c < self._board.cols:
            return (r, c)
        return None

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if self._board is None:
            return
        pos = self._hit_test(event.position().x(), event.position().y())
        if pos is None:
            return
        r, c = pos
        menu = QMenu(self)
        header = menu.addAction(f"Hücre ({r + 1}, {c + 1}) Şablon Kaydet:")
        header.setEnabled(False)
        menu.addSeparator()
        for label, key in CALIBRATION_MENU_ITEMS:
            act = menu.addAction(label)
            act.triggered.connect(lambda _checked=False, rr=r, cc=c, kk=key: self.cell_calibrated.emit(rr, cc, kk))
        menu.exec(event.globalPosition().toPoint())

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(15, 23, 42))

        if self._board is None or self._board.rows == 0 or self._board.cols == 0:
            painter.setPen(QColor(148, 163, 184))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Tahta görüntüsü bekleniyor...")
            painter.end()
            return

        rows, cols = self._board.rows, self._board.cols
        pad = 8.0
        cell_w = (self.width() - 2 * pad) / cols
        cell_h = (self.height() - 2 * pad) / rows
        self._cell_px = max(10.0, min(cell_w, cell_h))
        self._offset_x = (self.width() - self._cell_px * cols) * 0.5
        self._offset_y = (self.height() - self._cell_px * rows) * 0.5

        best_cells = set()
        if self._best_move is not None:
            mv = self._best_move.move
            best_cells = {(mv.r1, mv.c1), (mv.r2, mv.c2)}

        font = QFont("Segoe UI", max(6, int(self._cell_px * 0.30)), QFont.Weight.Bold)
        painter.setFont(font)

        for r in range(rows):
            for c in range(cols):
                cell = self._board.cell(r, c)
                x = self._offset_x + c * self._cell_px
                y = self._offset_y + r * self._cell_px
                rect = QRectF(x + 1, y + 1, self._cell_px - 2, self._cell_px - 2)

                if cell.is_hole:
                    painter.fillRect(rect, QColor(30, 41, 59))
                    continue

                # Jelly backing highlight
                bg = QColor(51, 65, 85)
                if cell.jelly_layers == 1:
                    bg = QColor(148, 163, 184)
                elif cell.jelly_layers >= 2:
                    bg = QColor(226, 232, 240)
                painter.fillRect(rect, bg)

                self._paint_cell_token(painter, rect, cell)

                if (r, c) in best_cells:
                    painter.setPen(QPen(QColor(34, 211, 153), 2.2))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(rect)
                elif cell.confidence < 0.72:
                    painter.setPen(QPen(QColor(250, 204, 21), 1.6, Qt.PenStyle.DashLine))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(rect)

        painter.end()

    def _paint_cell_token(self, painter: QPainter, rect: QRectF, cell: Cell) -> None:
        inner = rect.adjusted(2.5, 2.5, -2.5, -2.5)
        if cell.blocker == BlockerType.FROSTING:
            painter.setBrush(QBrush(QColor(241, 245, 249)))
            painter.setPen(QPen(QColor(148, 163, 184), 1))
            painter.drawRoundedRect(inner, 3, 3)
            painter.setPen(QColor(30, 41, 59))
            painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, f"F{cell.blocker_layers or 1}")
        elif cell.blocker in (BlockerType.CHOCOLATE, BlockerType.DARK_CHOCOLATE):
            painter.setBrush(QBrush(QColor(92, 52, 28)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(inner, 3, 3)
            painter.setPen(QColor(254, 243, 199))
            painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, "CH")
        elif cell.blocker == BlockerType.LICORICE_SWIRL:
            painter.setBrush(QBrush(QColor(24, 24, 27)))
            painter.setPen(QPen(QColor(113, 113, 122), 1))
            painter.drawEllipse(inner)
            painter.setPen(QColor(228, 228, 231))
            painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, "L")
        elif cell.special == SpecialType.COLOR_BOMB:
            painter.setBrush(QBrush(QColor(39, 39, 42)))
            painter.setPen(QPen(QColor(244, 114, 182), 1.5))
            painter.drawEllipse(inner)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, "*")
        elif cell.is_ingredient:
            painter.setBrush(QBrush(QColor(16, 185, 129)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(inner, 4, 4)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, "IN")
        else:
            col = _COLOR_QT.get(cell.candy_color, QColor(100, 116, 139))
            painter.setBrush(QBrush(col))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(inner)
            glyph = ""
            if cell.special == SpecialType.STRIPED_H:
                glyph = "="
            elif cell.special == SpecialType.STRIPED_V:
                glyph = "||"
            elif cell.special == SpecialType.WRAPPED:
                glyph = "W"
            elif cell.special == SpecialType.JELLY_FISH:
                glyph = "F"
            elif cell.bomb_timer is not None:
                glyph = str(cell.bomb_timer)
            if glyph:
                painter.setPen(QColor(15, 23, 42) if cell.candy_color == CandyColor.YELLOW else QColor(255, 255, 255))
                painter.drawText(inner, Qt.AlignmentFlag.AlignCenter, glyph)
