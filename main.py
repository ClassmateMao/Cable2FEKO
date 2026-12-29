import ctypes
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from cable2feko import APP_ID


def main() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass

    # Qt 6 enables high-DPI scaling by default; PassThrough keeps 125%/150% displays razor-sharp.
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei", 9))

    # Show lightweight splash screen immediately before importing heavy CAD/UI modules.
    from cable2feko.ui.splash_screen import SplashScreen

    splash = SplashScreen()
    splash.show()
    splash.set_progress(25, "正在加载几何解析与拓扑分析模块...")

    import ezdxf  # noqa: F401
    import numpy  # noqa: F401

    splash.set_progress(62, "正在构建 3D CAD 视口与主界面...")
    from cable2feko.ui.main_window import MainWindow

    window = MainWindow()
    splash.set_progress(92, "准备就绪，正在打开窗口...")

    window.showMaximized()
    app.processEvents()
    splash.close()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
