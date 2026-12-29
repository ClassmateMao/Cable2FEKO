import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel

from cable2feko import APP_AUTHOR, APP_NAME, APP_VERSION
from cable2feko.utils.paths import resource_path


class AboutDialog(QDialog):
    """About dialog displaying application info and feature summary."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle(f"关于 {APP_NAME}")
        self.setMinimumWidth(520)
        self.setStyleSheet("background-color: white;")

        icon_path = resource_path(os.path.join("assets", "icon.png"))
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(18)

        lbl_logo = QLabel()
        if os.path.exists(icon_path):
            pixmap = QPixmap(icon_path)
            lbl_logo.setPixmap(
                pixmap.scaled(108, 108, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        else:
            lbl_logo.setText(APP_NAME)
            lbl_logo.setStyleSheet("color: #1E3A8A; font-weight: bold; font-size: 16px;")

        lbl_logo.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        layout.addWidget(lbl_logo, 1)

        lbl_text = QLabel()
        lbl_text.setText(
            f"<h2 style='color: #0F172A; margin-bottom: 4px;'>{APP_NAME} v{APP_VERSION}</h2>"
            f"<p style='color: #475569; margin-top: 0;'>Author: {APP_AUTHOR}<br>"
            "PySide6 (Qt 6) · CadQuery · ezdxf · NumPy</p>"
            "<hr style='border: none; border-top: 1px solid #E2E8F0;'>"
            "<p style='color: #334155; line-height: 1.55;'>"
            "面向 FEKO 电磁仿真前处理的轻量化三维线缆路径提取工具。<br><br>"
            "✔ DXF / STEP 多格式解析（含圆弧、圆、椭圆、块引用与曲线自适应采样）。<br>"
            "✔ 无量纲图论拓扑拆分与几何去重（支持 DXF 图层过滤）。<br>"
            "✔ 3D RDP 曲率抽稀与 Fusion 360 风格交互式视口 / ViewCube。<br>"
            "✔ 分支勾选、重命名、方向反转与 FEKO ASCII 批量导出。"
            "</p>"
        )
        lbl_text.setWordWrap(True)
        lbl_text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        layout.addWidget(lbl_text, 3)
