import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from cable2feko import APP_AUTHOR, APP_NAME, APP_VERSION
from cable2feko.utils.paths import resource_path

_REPO_URL = "https://github.com/ClassmateMao/Cable2FEKO"


class AboutDialog(QDialog):
    """Modern About dialog matching the Cable2FEKO design system."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle(f"关于 {APP_NAME}")
        self.setFixedWidth(500)
        self.setStyleSheet("""
            QDialog { background-color: #FFFFFF; }
            QLabel { color: #334155; font-family: "Microsoft YaHei", "Segoe UI", sans-serif; }
            QFrame#divider { border: none; background-color: #E2E8F0; min-height: 1px; max-height: 1px; }
            QFrame#infoCard {
                background-color: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
            }
            QPushButton#primaryClose {
                background-color: #2563EB;
                border: 1px solid #1D4ED8;
                color: #FFFFFF;
                font-weight: 600;
                border-radius: 6px;
                padding: 6px 20px;
            }
            QPushButton#primaryClose:hover { background-color: #1D4ED8; }
            QPushButton#repoBtn {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                color: #334155;
                font-weight: 600;
                border-radius: 6px;
                padding: 6px 14px;
            }
            QPushButton#repoBtn:hover {
                background-color: #EFF6FF;
                border-color: #93C5FD;
                color: #1D4ED8;
            }
        """)

        icon_path = resource_path(os.path.join("assets", "icon.png"))
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 20)
        root.setSpacing(16)

        # Header row: icon + title + version badge + subtitle
        header = QHBoxLayout()
        header.setSpacing(16)

        lbl_logo = QLabel()
        lbl_logo.setFixedSize(72, 72)
        lbl_logo.setAlignment(Qt.AlignCenter)
        if os.path.exists(icon_path):
            pixmap = QPixmap(icon_path)
            lbl_logo.setPixmap(
                pixmap.scaled(68, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        header.addWidget(lbl_logo)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)

        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        lbl_name = QLabel(APP_NAME)
        lbl_name.setStyleSheet("font-size: 20px; font-weight: 700; color: #0F172A;")
        lbl_ver = QLabel(f"v{APP_VERSION}")
        lbl_ver.setStyleSheet(
            "font-size: 11px; font-weight: 600; color: #1D4ED8; "
            "background-color: #DBEAFE; border-radius: 4px; padding: 2px 7px;"
        )
        name_row.addWidget(lbl_name)
        name_row.addWidget(lbl_ver)
        name_row.addStretch()
        title_col.addLayout(name_row)

        lbl_desc = QLabel("面向 FEKO 电磁仿真前处理的轻量化三维线缆路径提取工具")
        lbl_desc.setStyleSheet("font-size: 12px; color: #64748B;")
        lbl_desc.setWordWrap(True)
        title_col.addWidget(lbl_desc)

        lbl_author = QLabel(
            f'© 2025–2026 <a href="{_REPO_URL}" style="color: #2563EB; text-decoration: none; font-weight: 600;">{APP_AUTHOR}</a>'
            '  ·  Apache License 2.0'
        )
        lbl_author.setOpenExternalLinks(True)
        lbl_author.setCursor(Qt.PointingHandCursor)
        lbl_author.setStyleSheet("font-size: 11.5px; color: #475569; margin-top: 2px;")
        title_col.addWidget(lbl_author)

        header.addLayout(title_col, 1)
        root.addLayout(header)

        # Feature summary card
        card = QFrame()
        card.setObjectName("infoCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 12, 14, 12)
        card_layout.setSpacing(6)

        lbl_feat_title = QLabel("核心特性")
        lbl_feat_title.setStyleSheet("font-size: 12px; font-weight: 700; color: #1E293B;")
        card_layout.addWidget(lbl_feat_title)

        lbl_features = QLabel(
            "•  支持 DXF / STEP 全实体解析、图层过滤与自动单位识别\n"
            "•  无量纲空间并查集拓扑拆分与双向弧长几何去重\n"
            "•  3D RDP 曲率抽稀，优先剔除冗余直线点并保留弯道精度\n"
            "•  交互式 3D CAD 视口、六面视图立方体（ViewCube）与坐标对齐\n"
            "•  一键导出 CADFEKO .lua 脚本与 FEKO ASCII 点阵文件"
        )
        lbl_features.setStyleSheet("font-size: 12px; color: #475569; line-height: 1.55;")
        card_layout.addWidget(lbl_features)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFrameShape(QFrame.HLine)
        card_layout.addWidget(divider)

        lbl_stack = QLabel("技术栈：PySide6 (Qt 6)  ·  CadQuery  ·  ezdxf  ·  NumPy")
        lbl_stack.setStyleSheet("font-size: 11px; color: #64748B;")
        card_layout.addWidget(lbl_stack)

        lbl_compat = QLabel("支持环境：Windows 10 / 11 (64-bit)  ·  已在 CADFEKO 2022.2 验证")
        lbl_compat.setStyleSheet("font-size: 11px; color: #64748B;")
        card_layout.addWidget(lbl_compat)

        root.addWidget(card)

        # Action footer
        footer = QHBoxLayout()
        btn_repo = QPushButton("访问 GitHub 仓库")
        btn_repo.setObjectName("repoBtn")
        btn_repo.setCursor(Qt.PointingHandCursor)
        btn_repo.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(_REPO_URL)))

        btn_close = QPushButton("关闭")
        btn_close.setObjectName("primaryClose")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.accept)

        footer.addWidget(btn_repo)
        footer.addStretch()
        footer.addWidget(btn_close)
        root.addLayout(footer)
