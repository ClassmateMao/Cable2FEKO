import os
import sys


def resource_path(relative_path: str) -> str:
    """Resolve resource paths across dev mode, PyInstaller, and Nuitka builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = sys._MEIPASS
    else:
        # cable2feko/utils/paths.py -> project root
        base_path = os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        )
    return os.path.join(base_path, relative_path)
