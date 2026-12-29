"""Frameless Adobe-style startup splash screen with live progress bar."""

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QPointF, QRectF

from cable2feko import APP_AUTHOR, APP_NAME, APP_VERSION
from cable2feko.utils.paths import resource_path


class SplashScreen(QWidget):
    """Lightweight startup splash matching assets/splash.bmp for seamless transition."""

    def __init__(self):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFixedSize(640, 340)
        self.setAttribute(Qt.WA_DeleteOnClose, True)

        self._progress: int = 18
        self._status: str = "正在初始化界面引擎..."

        icon_path = resource_path(os.path.join("assets", "icon.png"))
        self._icon = QPixmap(icon_path) if os.path.exists(icon_path) else QPixmap()

        # Center on primary screen
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(
                geo.x() + (geo.width() - self.width()) // 2,
                geo.y() + (geo.height() - self.height()) // 2,
            )

    def set_progress(self, value: int, message: str) -> None:
        self._progress = max(0, min(100, int(value)))
        self._status = message
        self.repaint()
        QApplication.processEvents()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w, h = self.width(), self.height()

        # Deep slate -> royal navy gradient matching assets/splash.bmp
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor(15, 23, 42))
        grad.setColorAt(1.0, QColor(24, 48, 98))
        p.fillRect(0, 0, w, h, QBrush(grad))

        # Subtle stylized cable traces on the right side
        traces = [
            ([(390, 60), (470, 60), (520, 120), (640, 120)], QColor(59, 130, 246, 170)),
            ([(420, 170), (500, 170), (550, 210), (640, 210)], QColor(37, 99, 235, 190)),
            ([(360, 260), (480, 260), (540, 195), (640, 195)], QColor(96, 165, 250, 150)),
        ]
        for pts, col in traces:
            pen = QPen(col, 2.0)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in pts]))
            p.setBrush(QBrush(QColor(219, 234, 254)))
            for x, y in pts[1:-1]:
                p.drawEllipse(QPointF(x, y), 4.0, 4.0)

        # App icon
        if not self._icon.isNull():
            p.drawPixmap(QRectF(48, 86, 86, 86), self._icon, QRectF(self._icon.rect()))

        # Title + dynamic version pill + subtitle
        title_font = QFont("Microsoft YaHei", 24, QFont.Bold)
        p.setPen(QColor(248, 250, 252))
        p.setFont(title_font)
        title_w = p.fontMetrics().horizontalAdvance(APP_NAME)
        p.drawText(QRectF(156, 88, title_w + 8, 48), Qt.AlignLeft | Qt.AlignVCenter, APP_NAME)

        # Version pill placed dynamically right next to title across all DPIs/fonts
        ver_text = f"v{APP_VERSION}"
        ver_font = QFont("Microsoft YaHei", 9, QFont.Bold)
        p.setFont(ver_font)
        ver_w = max(44, p.fontMetrics().horizontalAdvance(ver_text) + 16)
        ver_rect = QRectF(156 + title_w + 12, 101, ver_w, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(37, 99, 235, 210)))
        p.drawRoundedRect(ver_rect, 5, 5)
        p.setPen(QColor(239, 246, 255))
        p.drawText(ver_rect, Qt.AlignCenter, ver_text)

        p.setPen(QColor(191, 219, 254))
        p.setFont(QFont("Microsoft YaHei", 11))
        p.drawText(
            QRectF(158, 138, 340, 28),
            Qt.AlignLeft | Qt.AlignVCenter,
            "CAD 线缆路径提取与 FEKO 导出工具",
        )

        # Progress bar track & live fill
        bar_rect = QRectF(48, 266, w - 96, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(30, 58, 138)))
        p.drawRoundedRect(bar_rect, 3, 3)

        fill_w = max(8.0, bar_rect.width() * (self._progress / 100.0))
        fill_grad = QLinearGradient(bar_rect.left(), 0, bar_rect.left() + fill_w, 0)
        fill_grad.setColorAt(0.0, QColor(59, 130, 246))
        fill_grad.setColorAt(1.0, QColor(147, 197, 253))
        p.setBrush(QBrush(fill_grad))
        p.drawRoundedRect(QRectF(bar_rect.left(), bar_rect.top(), fill_w, bar_rect.height()), 3, 3)

        # Bottom status text & author credit
        p.setFont(QFont("Microsoft YaHei", 9))
        p.setPen(QColor(191, 219, 254))
        p.drawText(QRectF(48, 282, 420, 24), Qt.AlignLeft | Qt.AlignVCenter, self._status)

        p.setPen(QColor(100, 116, 139))
        p.drawText(
            QRectF(w - 220, 282, 172, 24),
            Qt.AlignRight | Qt.AlignVCenter,
            f"Developed by {APP_AUTHOR}",
        )

        # Crisp border frame
        p.setPen(QPen(QColor(59, 130, 246, 180), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(0.5, 0.5, w - 1, h - 1))
        p.end()
