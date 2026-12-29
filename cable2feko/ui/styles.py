"""Modern Qt 6 / PySide6 design system stylesheet for Cable2FEKO."""

import os

from cable2feko.utils.paths import resource_path


def _qss_asset_url(filename: str) -> str:
    path = resource_path(os.path.join("assets", filename)).replace("\\", "/")
    return f"url({path})"


def build_stylesheet() -> str:
    """Build the application stylesheet with resolved vector icon paths."""
    up_icon = _qss_asset_url("chevron_up.svg")
    down_icon = _qss_asset_url("chevron_down.svg")
    up_icon_dis = _qss_asset_url("chevron_up_disabled.svg")
    down_icon_dis = _qss_asset_url("chevron_down_disabled.svg")

    return f"""
QMainWindow {{
    background-color: #EEF2F6;
}}
QWidget {{
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 12.5px;
    color: #1E293B;
}}

/* Panels & Cards */
QFrame#sidePanel, QFrame#viewportPanel {{
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
}}
QFrame#softCard {{
    background-color: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
}}
QFrame#fileBadge {{
    background-color: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 7px;
}}
QFrame#exportCard {{
    background-color: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
}}

/* Typography helpers */
QLabel#brandTitle {{
    font-size: 17px;
    font-weight: 700;
    color: #0F172A;
}}
QLabel#versionBadge {{
    font-size: 11px;
    font-weight: 600;
    color: #1D4ED8;
    background-color: #DBEAFE;
    border-radius: 4px;
    padding: 2px 6px;
}}
QLabel#sectionTitle {{
    font-size: 12px;
    font-weight: 700;
    color: #334155;
}}
QLabel#mutedHint {{
    font-size: 11px;
    color: #64748B;
}}
QLabel#fileNameLabel {{
    font-size: 12px;
    font-weight: 600;
    color: #1E3A8A;
}}
QLabel#fileStatsLabel {{
    font-size: 11px;
    color: #3B82F6;
}}

/* Buttons */
QPushButton {{
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 12px;
    background-color: #FFFFFF;
    color: #334155;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: #F1F5F9;
    border-color: #94A3B8;
}}
QPushButton:pressed {{
    background-color: #E2E8F0;
}}
QPushButton:disabled {{
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}}

QPushButton#primaryButton {{
    background-color: #2563EB;
    border: 1px solid #1D4ED8;
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 700;
    border-radius: 7px;
    padding: 9px 14px;
}}
QPushButton#primaryButton:hover {{
    background-color: #1D4ED8;
}}
QPushButton#primaryButton:pressed {{
    background-color: #1E40AF;
}}
QPushButton#primaryButton:disabled {{
    background-color: #93C5FD;
    border-color: #93C5FD;
    color: #EFF6FF;
}}

QPushButton#exportButton {{
    background-color: #059669;
    border: 1px solid #047857;
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 700;
    border-radius: 7px;
    padding: 9px 14px;
}}
QPushButton#exportButton:hover {{
    background-color: #047857;
}}
QPushButton#exportButton:pressed {{
    background-color: #065F46;
}}
QPushButton#exportButton:disabled {{
    background-color: #E2E8F0;
    border-color: #E2E8F0;
    color: #94A3B8;
}}

QPushButton#miniButton {{
    padding: 3px 9px;
    font-size: 11.5px;
    border-radius: 5px;
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    color: #475569;
}}
QPushButton#miniButton:hover {{
    background-color: #EFF6FF;
    border-color: #93C5FD;
    color: #1D4ED8;
}}

QPushButton#toolbarButton {{
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
    border-radius: 5px;
    background-color: #F8FAFC;
    border: 1px solid #CBD5E1;
    color: #334155;
}}
QPushButton#toolbarButton:hover {{
    background-color: #DBEAFE;
    border-color: #60A5FA;
    color: #1E40AF;
}}
QPushButton#toolbarButton:checked {{
    background-color: #2563EB;
    border-color: #1D4ED8;
    color: #FFFFFF;
}}

QPushButton#linkButton {{
    background: transparent;
    border: none;
    color: #2563EB;
    font-size: 11.5px;
    font-weight: 600;
    padding: 0;
}}
QPushButton#linkButton:hover {{
    color: #1D4ED8;
    text-decoration: underline;
}}

/* Tabs */
QTabWidget::pane {{
    border: none;
    background: transparent;
    margin-top: 6px;
}}
QTabBar::tab {{
    background: #F1F5F9;
    color: #475569;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 6px 16px;
    margin-right: 6px;
    font-weight: 600;
    font-size: 12px;
}}
QTabBar::tab:hover {{
    background: #E2E8F0;
    color: #1E293B;
}}
QTabBar::tab:selected {{
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    color: #1D4ED8;
}}

/* Lists */
QListWidget {{
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    background-color: #FFFFFF;
    padding: 4px;
    outline: none;
}}
QListWidget::item {{
    padding: 6px 6px;
    border-radius: 5px;
    margin-bottom: 2px;
}}
QListWidget::item:hover {{
    background-color: #F1F5F9;
}}
QListWidget::item:selected {{
    background-color: #DBEAFE;
    color: #1E3A8A;
    font-weight: 600;
}}

/* ComboBox — clean modern Fluent/Tailwind style */
QComboBox {{
    min-height: 28px;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 2px 28px 2px 10px;
    background-color: #FFFFFF;
    color: #1E293B;
}}
QComboBox:hover {{
    border-color: #94A3B8;
}}
QComboBox:on, QComboBox:focus {{
    border-color: #2563EB;
}}
QComboBox:disabled {{
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 24px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: {down_icon};
    width: 11px;
    height: 11px;
    margin-right: 6px;
}}
QComboBox::down-arrow:disabled {{
    image: {down_icon_dis};
}}
QComboBox QAbstractItemView {{
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 4px;
    outline: none;
    selection-background-color: #DBEAFE;
    selection-color: #1E3A8A;
}}
QComboBox QAbstractItemView::item {{
    min-height: 26px;
    padding: 4px 10px;
    border-radius: 4px;
    color: #1E293B;
}}
QComboBox QAbstractItemView::item:hover {{
    background-color: #F1F5F9;
}}
QComboBox QAbstractItemView::item:selected {{
    background-color: #DBEAFE;
    color: #1E3A8A;
    font-weight: 600;
}}

/* DoubleSpinBox — explicit button geometry + crisp SVG chevrons */
QDoubleSpinBox {{
    min-height: 28px;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 2px 28px 2px 8px;
    background-color: #FFFFFF;
    color: #1E293B;
}}
QDoubleSpinBox:hover {{
    border-color: #94A3B8;
}}
QDoubleSpinBox:focus {{
    border-color: #2563EB;
}}
QDoubleSpinBox:disabled {{
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}}
QDoubleSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 22px;
    border-left: 1px solid #E2E8F0;
    border-bottom: 1px solid #E2E8F0;
    border-top-right-radius: 6px;
    background-color: #F8FAFC;
}}
QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 22px;
    border-left: 1px solid #E2E8F0;
    border-bottom-right-radius: 6px;
    background-color: #F8FAFC;
}}
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: #EFF6FF;
}}
QDoubleSpinBox::up-button:pressed, QDoubleSpinBox::down-button:pressed {{
    background-color: #DBEAFE;
}}
QDoubleSpinBox::up-button:disabled, QDoubleSpinBox::down-button:disabled {{
    background-color: #F1F5F9;
}}
QDoubleSpinBox::up-arrow {{
    image: {up_icon};
    width: 10px;
    height: 10px;
}}
QDoubleSpinBox::down-arrow {{
    image: {down_icon};
    width: 10px;
    height: 10px;
}}
QDoubleSpinBox::up-arrow:disabled {{
    image: {up_icon_dis};
}}
QDoubleSpinBox::down-arrow:disabled {{
    image: {down_icon_dis};
}}

/* Slider */
QSlider::groove:horizontal {{
    height: 6px;
    background: #E2E8F0;
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: #2563EB;
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 2px solid #2563EB;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{
    background: #DBEAFE;
}}
QSlider::handle:horizontal:disabled {{
    background: #F1F5F9;
    border-color: #CBD5E1;
}}

/* Progress bar */
QProgressBar {{
    border: none;
    border-radius: 4px;
    background-color: #E2E8F0;
    height: 6px;
}}
QProgressBar::chunk {{
    background-color: #2563EB;
    border-radius: 4px;
}}

/* Scrollbar */
QScrollBar:vertical {{
    background: transparent;
    width: 7px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #CBD5E1;
    border-radius: 3px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: #94A3B8;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

/* Splitter handle */
QSplitter::handle {{
    background: transparent;
    width: 8px;
}}

/* Checkboxes & Radio buttons */
QCheckBox, QRadioButton {{
    spacing: 6px;
    color: #334155;
}}
"""


APP_STYLESHEET = build_stylesheet()
