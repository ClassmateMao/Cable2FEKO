import os

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtWidgets import QDialog, QHBoxLayout, QLabel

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
        layout.setContentsMargins(20, 20, 20, 20)

        lbl_logo = QLabel()
        if os.path.exists(icon_path):
            pixmap = QPixmap(icon_path)
            lbl_logo.setPixmap(
                pixmap.scaled(110, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        else:
            lbl_logo.setText(APP_NAME)
            lbl_logo.setStyleSheet("color: #1E3A8A; font-weight: bold; font-size: 16px;")

        lbl_logo.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        layout.addWidget(lbl_logo, 1)

        lbl_text = QLabel()
        lbl_text.setText(
            f"<h2 style='color: #1E3A8A; margin-bottom: 5px;'>{APP_NAME} v{APP_VERSION}</h2>"
            f"<p style='color: #4B5563;'>Author: {APP_AUTHOR}<br>"
            "PyQt5 · CadQuery · ezdxf · Matplotlib</p>"
            "<hr style='border: 1px solid #E5E7EB;'>"
            "<p style='color: #374151;'>"
            "面向 FEKO 电磁仿真前处理的轻量化三维线缆路径提取工具。<br><br>"
            "✔ 复杂树状空间线缆网络图论拓扑解析与分支拆分。<br>"
            "✔ 支持 DXF / STEP 多格式 CAD 曲线自适应采样。<br>"
            "✔ 采样点动态抽稀与 3D 节点密度可视化。<br>"
            "✔ 坐标单位动态换算与 FEKO ASCII 批量导出。"
            "</p>"
        )
        lbl_text.setWordWrap(True)
        lbl_text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        layout.addWidget(lbl_text, 3)
