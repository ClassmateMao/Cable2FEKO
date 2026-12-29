import os

from PySide6.QtCore import QThread, Signal

from cable2feko.core.parser import detect_cad_unit, parse_cad_with_layers
from cable2feko.core.topology import build_topology


class ParsingWorker(QThread):
    """Background worker for CAD parsing and initial spatial topology check."""

    progress = Signal(int, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, file_path: str):
        super().__init__()
        self.file_path = file_path

    def run(self):
        try:
            self.progress.emit(15, "正在读取 CAD 底层数据...")
            records, layers = parse_cad_with_layers(self.file_path)

            if not records:
                self.error.emit(
                    "未在文件中找到任何有效的几何线段。模型可能因为比例过小或包含不支持的曲面被忽略。"
                )
                return

            self.progress.emit(50, "读取成功，正在进行空间图论拓扑分析...")
            raw_edges = [rec.points for rec in records]
            branches = build_topology(raw_edges)

            if not branches:
                self.error.emit("路径解析与提取失败，模型可能存在严重的几何断层。")
                return

            ext = os.path.splitext(self.file_path)[1].lower()
            detected_unit, unit_note = detect_cad_unit(self.file_path)
            self.progress.emit(100, "解析与拆分完成！")
            self.finished.emit({
                "records": records,
                "layers": layers,
                "branches": branches,
                "file_type": ext,
                "detected_unit": detected_unit,
                "unit_note": unit_note,
            })

        except Exception as e:
            self.error.emit(f"发生异常: {str(e)}")
