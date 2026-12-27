"""Flicker-free click-through transparent overlay window for move recommendations."""

from __future__ import annotations

import math
import sys
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from solver.search import MoveRecommendation


def _enable_windows_click_through(hwnd: int) -> None:
    """Apply WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE on Windows only."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_NOACTIVATE = 0x08000000
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)
    except Exception:
        pass


class OverlayWindow(QWidget):
    """Frameless, always-on-top click-through canvas drawing recommendation arrows."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Candy Crush Tavsiye Katmanı")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )

        self._recommendations: list[MoveRecommendation] = []
        self._show_alternatives: bool = True
        self._roi_rect: tuple[int, int, int, int] = (0, 0, 640, 640)
        self._cell_size: tuple[float, float] = (64.0, 64.0)
        self._last_signature: Optional[tuple] = None
        self.resize(640, 640)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        _enable_windows_click_through(int(self.winId()))

    def set_roi_geometry(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        cell_w: float = 64.0,
        cell_h: float = 64.0,
    ) -> None:
        pad_top = 48  # Extra room for single-line Turkish tactical banner
        new_rect = (int(left), max(0, int(top) - pad_top), int(width), int(height) + pad_top)
        self._roi_rect = (int(left), int(top), int(width), int(height))
        self._cell_size = (max(16.0, cell_w), max(16.0, cell_h))
        self.setGeometry(*new_rect)

    def set_show_alternatives(self, enabled: bool) -> None:
        if self._show_alternatives != enabled:
            self._show_alternatives = enabled
            self.update()

    def update_recommendations(self, recommendations: list[MoveRecommendation]) -> None:
        """Repaint only when the recommendation set actually changes (0 flicker)."""
        sig = tuple(
            (r.rank, r.move.r1, r.move.c1, r.move.r2, r.move.c2, r.explanation_tr, r.pixel_p1, r.pixel_p2)
            for r in recommendations
        )
        if sig == self._last_signature:
            return
        self._last_signature = sig
        self._recommendations = list(recommendations)
        self.update()

    def clear_recommendations(self) -> None:
        if self._recommendations:
            self._recommendations = []
            self._last_signature = None
            self.update()

    def _to_local(self, screen_pt: tuple[int, int]) -> QPointF:
        g = self.geometry()
        return QPointF(float(screen_pt[0] - g.x()), float(screen_pt[1] - g.y()))

    def _draw_arrow(
        self,
        painter: QPainter,
        p1: QPointF,
        p2: QPointF,
        color: QColor,
        width: float,
        highlight_cells: bool,
        badge_text: str,
    ) -> None:
        cw, ch = self._cell_size
        if highlight_cells:
            cell_pen = QPen(color, 3.0)
            painter.setPen(cell_pen)
            fill = QColor(color.red(), color.green(), color.blue(), 42)
            painter.setBrush(QBrush(fill))
            for pt in (p1, p2):
                rect = QRectF(pt.x() - cw * 0.44, pt.y() - ch * 0.44, cw * 0.88, ch * 0.88)
                painter.drawRoundedRect(rect, 10.0, 10.0)

        dx = p2.x() - p1.x()
        dy = p2.y() - p1.y()
        dist = math.hypot(dx, dy)
        if dist < 4.0:
            return
        ux, uy = dx / dist, dy / dist

        # Line shaft
        pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        head_len = max(10.0, min(cw, ch) * 0.24)
        shaft_end = QPointF(p2.x() - ux * head_len * 0.65, p2.y() - uy * head_len * 0.65)
        painter.drawLine(p1, shaft_end)

        # Arrow head
        px, py = -uy, ux
        head = QPolygonF(
            [
                p2,
                QPointF(p2.x() - ux * head_len + px * head_len * 0.52, p2.y() - uy * head_len + py * head_len * 0.52),
                QPointF(p2.x() - ux * head_len - px * head_len * 0.52, p2.y() - uy * head_len - py * head_len * 0.52),
            ]
        )
        painter.setBrush(QBrush(color))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(head)

        # Small rank badge near p1
        if badge_text:
            badge_rect = QRectF(p1.x() - 12, p1.y() - 12, 24, 24)
            painter.setBrush(QBrush(QColor(15, 23, 42, 215)))
            painter.setPen(QPen(color, 2.0))
            painter.drawEllipse(badge_rect)
            painter.setPen(QPen(QColor(255, 255, 255)))
            font = QFont("Segoe UI", 9, QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_text)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if not self._recommendations:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Draw alternatives first (#2, #3) so #1 always stands out on top
        if self._show_alternatives:
            alt_colors = {
                2: QColor(56, 189, 248, 155),  # Sky blue translucent
                3: QColor(167, 139, 250, 125),  # Soft violet translucent
            }
            for rec in reversed(self._recommendations[1:3]):
                if rec.pixel_p1 and rec.pixel_p2:
                    self._draw_arrow(
                        painter,
                        self._to_local(rec.pixel_p1),
                        self._to_local(rec.pixel_p2),
                        alt_colors.get(rec.rank, QColor(200, 200, 200, 120)),
                        width=3.0,
                        highlight_cells=False,
                        badge_text=str(rec.rank),
                    )

        # Draw primary recommendation (#1)
        best = self._recommendations[0]
        if best.pixel_p1 and best.pixel_p2:
            primary_color = QColor(239, 68, 68, 240) if best.emergency_tier >= 2 else QColor(34, 211, 153, 245)
            # Subtle dark outline for contrast over bright yellow/green candies
            self._draw_arrow(
                painter,
                self._to_local(best.pixel_p1),
                self._to_local(best.pixel_p2),
                QColor(10, 15, 28, 190),
                width=9.0,
                highlight_cells=False,
                badge_text="",
            )
            self._draw_arrow(
                painter,
                self._to_local(best.pixel_p1),
                self._to_local(best.pixel_p2),
                primary_color,
                width=5.5,
                highlight_cells=True,
                badge_text="1",
            )

        # Draw single-line Turkish tactical explanation banner at top of overlay
        banner_rect = QRectF(6, 4, max(120, self.width() - 12), 36)
        painter.setBrush(QBrush(QColor(15, 23, 42, 224)))
        border_col = QColor(239, 68, 68, 230) if best.emergency_tier >= 2 else QColor(34, 211, 153, 220)
        painter.setPen(QPen(border_col, 1.8))
        painter.drawRoundedRect(banner_rect, 8.0, 8.0)
        painter.setPen(QPen(QColor(248, 250, 252)))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        painter.drawText(
            banner_rect.adjusted(12, 0, -12, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            best.explanation_tr,
        )
        painter.end()
