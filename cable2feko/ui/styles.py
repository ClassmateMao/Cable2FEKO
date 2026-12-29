import matplotlib

APP_STYLESHEET = """
QMainWindow { background-color: #F3F4F6; }
QWidget { font-family: "Microsoft YaHei", "Segoe UI"; font-size: 13px; }

QPushButton {
    border: 1px solid #CBD5E1; border-radius: 6px; padding: 10px;
    background-color: #F8FAFC; color: #1E293B; font-weight: bold;
}
QPushButton:hover { background-color: #E2E8F0; }
QPushButton:pressed { background-color: #CBD5E1; }
QPushButton:disabled { background-color: #F1F5F9; color: #94A3B8; border: 1px solid #E2E8F0; }

QListWidget {
    border: 1px solid #D1D5DB; border-radius: 6px; background-color: white;
    padding: 5px; outline: none;
}
QListWidget::item { padding: 8px; border-radius: 4px; margin-bottom: 2px; }
QListWidget::item:hover { background-color: #F3F4F6; }
QListWidget::item:selected { background-color: #DBEAFE; color: #1E40AF; font-weight: bold; }

QGroupBox {
    font-weight: bold; border: 1px solid #D1D5DB; border-radius: 6px;
    margin-top: 15px; background-color: white; padding-top: 15px;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #4B5563; }

QProgressBar {
    border: 1px solid #D1D5DB; border-radius: 4px; text-align: center;
    background-color: #F3F4F6; color: #374151; font-weight: bold;
}
QProgressBar::chunk { background-color: #3B82F6; border-radius: 3px; }

QComboBox { border: 1px solid #D1D5DB; border-radius: 4px; padding: 4px; background: white; }
"""


def configure_matplotlib_fonts() -> None:
    """Configure Matplotlib to render Chinese labels and minus signs cleanly."""
    matplotlib.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "Arial Unicode MS",
    ]
    matplotlib.rcParams["axes.unicode_minus"] = False
