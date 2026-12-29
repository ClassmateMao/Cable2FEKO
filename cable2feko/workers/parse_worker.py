from PyQt5.QtCore import QThread, pyqtSignal

from cable2feko.core.parser import parse_cad_file
from cable2feko.core.topology import build_topology


class ParsingWorker(QThread):
    """Background worker for CAD parsing and spatial topology reconstruction."""

    progress = pyqtSignal(int, str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, file_path: str):
        super().__init__()
        self.file_path = file_path

    def run(self):
        try:
            self.progress.emit(15, "正在读取 CAD 底层数据...")
            raw_edges = parse_cad_file(self.file_path)

            if not raw_edges:
                self.error.emit(
                    "未在文件中找到任何有效的几何线段。模型可能因为比例过小或包含不支持的曲面被忽略。"
                )
                return

            self.progress.emit(50, "读取成功，正在进行空间图论拓扑分析...")
            branches = build_topology(raw_edges)

            if not branches:
                self.error.emit("路径解析与提取失败，模型可能存在严重的几何断层。")
                return

            self.progress.emit(100, "解析与拆分完成！")
            self.finished.emit(branches)

        except Exception as e:
            self.error.emit(f"发生异常: {str(e)}")
