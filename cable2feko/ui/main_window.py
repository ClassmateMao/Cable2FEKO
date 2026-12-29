import os

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QIcon
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSlider,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

from cable2feko import APP_AUTHOR, APP_TITLE
from cable2feko.core.exporter import (
    downsample_branches,
    export_branches_ascii,
    get_scale_factor,
)
from cable2feko.core.topology import calc_branch_length
from cable2feko.ui.about_dialog import AboutDialog
from cable2feko.ui.styles import APP_STYLESHEET, configure_matplotlib_fonts
from cable2feko.utils.paths import resource_path
from cable2feko.workers.parse_worker import ParsingWorker


class MainWindow(QMainWindow):
    """Main application window for Cable2FEKO."""

    def __init__(self):
        super().__init__()
        configure_matplotlib_fonts()

        self.setWindowTitle(APP_TITLE)
        self.resize(1300, 850)

        icon_path = resource_path(os.path.join("assets", "icon.png"))
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.original_branches = []  # 原始 100% 高密度点阵
        self.branches = []  # 抽稀后用于显示与导出的点阵
        self.active_branch_idx = -1
        self.worker = None

        self.setStyleSheet(APP_STYLESHEET)
        self._init_ui()

    def _init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(15, 15, 15, 15)

        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        bold_font = QFont()
        bold_font.setBold(True)
        bold_font.setPointSize(11)

        left_panel = QFrame()
        left_panel.setStyleSheet("background-color: #FFFFFF; border-radius: 8px;")
        left_panel.setMinimumWidth(360)

        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(15, 15, 15, 15)

        self.btn_import = QPushButton("导入 CAD 模型 (DXF/STP)")
        self.btn_import.setFixedHeight(50)
        self.btn_import.setFont(bold_font)
        self.btn_import.clicked.connect(self.import_file)
        left_layout.addWidget(self.btn_import)

        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet("color: #6B7280; font-size: 12px; margin-top: 5px;")
        self.lbl_status.hide()
        left_layout.addWidget(self.lbl_status)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(12)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        left_layout.addWidget(self.progress_bar)

        self.group_view = QGroupBox("3D 视图设置")
        vbox_view = QVBoxLayout()
        self.cb_grid = QCheckBox("显示背景网格 (Grid)")
        self.cb_grid.setChecked(True)
        self.cb_grid.stateChanged.connect(self.update_plot)
        vbox_view.addWidget(self.cb_grid)
        self.cb_origin = QCheckBox("在 (0,0,0) 显示坐标系原点")
        self.cb_origin.setChecked(True)
        self.cb_origin.stateChanged.connect(self.update_plot)
        vbox_view.addWidget(self.cb_origin)
        self.group_view.setLayout(vbox_view)
        left_layout.addWidget(self.group_view)

        # 采样点密度与显示控制
        self.group_nodes = QGroupBox("采样点密度与显示控制")
        vbox_nodes = QVBoxLayout()

        self.cb_show_nodes = QCheckBox("展示底层离散采样点 (Nodes)")
        self.cb_show_nodes.setChecked(False)
        self.cb_show_nodes.stateChanged.connect(self.update_plot)
        vbox_nodes.addWidget(self.cb_show_nodes)

        hbox_slider = QHBoxLayout()
        lbl_density = QLabel("节点抽稀保留:")
        self.slider_density = QSlider(Qt.Horizontal)
        self.slider_density.setRange(1, 100)
        self.slider_density.setValue(100)
        self.lbl_density_val = QLabel("100%")
        self.lbl_density_val.setFixedWidth(40)

        self.slider_density.valueChanged.connect(
            lambda v: self.lbl_density_val.setText(f"{v}%")
        )
        self.slider_density.sliderReleased.connect(self.apply_density)

        hbox_slider.addWidget(lbl_density)
        hbox_slider.addWidget(self.slider_density)
        hbox_slider.addWidget(self.lbl_density_val)

        vbox_nodes.addLayout(hbox_slider)
        self.group_nodes.setLayout(vbox_nodes)
        left_layout.addWidget(self.group_nodes)
        self.group_nodes.setEnabled(False)

        self.label_list = QLabel("识别到的分支网络 (点击列表项可高亮):")
        self.label_list.setStyleSheet("margin-top: 10px; font-weight: bold; color: #374151;")
        left_layout.addWidget(self.label_list)

        self.list_branches = QListWidget()
        self.list_branches.currentRowChanged.connect(self.on_branch_selected)
        left_layout.addWidget(self.list_branches)

        self.group_settings = QGroupBox("FEKO 导出设定 (ASCII)")
        vbox_settings = QVBoxLayout()

        hbox_scale = QHBoxLayout()
        lbl_src = QLabel("源文件:")
        self.combo_src = QComboBox()
        self.combo_src.addItems(["mm", "cm", "m"])
        self.combo_src.setCurrentIndex(0)
        lbl_tgt = QLabel("➡ 导出至:")
        self.combo_tgt = QComboBox()
        self.combo_tgt.addItems(["mm", "cm", "m"])
        self.combo_tgt.setCurrentIndex(0)

        self.combo_src.currentIndexChanged.connect(self.update_ui_units)
        self.combo_tgt.currentIndexChanged.connect(self.update_ui_units)

        hbox_scale.addWidget(lbl_src)
        hbox_scale.addWidget(self.combo_src)
        hbox_scale.addWidget(lbl_tgt)
        hbox_scale.addWidget(self.combo_tgt)
        vbox_settings.addLayout(hbox_scale)

        self.radio_comma = QRadioButton("Comma (逗号)")
        self.radio_tab = QRadioButton("Tab (制表符, FEKO默认)")
        self.radio_space = QRadioButton("Space (空格)")
        self.radio_tab.setChecked(True)

        self.btn_group = QButtonGroup(self)
        self.btn_group.addButton(self.radio_comma)
        self.btn_group.addButton(self.radio_tab)
        self.btn_group.addButton(self.radio_space)
        vbox_settings.addWidget(self.radio_comma)
        vbox_settings.addWidget(self.radio_tab)
        vbox_settings.addWidget(self.radio_space)
        self.group_settings.setLayout(vbox_settings)
        left_layout.addWidget(self.group_settings)
        self.group_settings.setEnabled(False)

        self.btn_export = QPushButton("批量导出独立 TXT 文件")
        self.btn_export.setFixedHeight(50)
        self.btn_export.setFont(bold_font)
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self.export_ascii)
        left_layout.addWidget(self.btn_export)

        footer_layout = QHBoxLayout()
        lbl_author = QLabel(f"© 2026 Developed by {APP_AUTHOR}")
        lbl_author.setStyleSheet("color: #9CA3AF; font-size: 11px;")

        btn_about = QPushButton("关于工具")
        btn_about.setCursor(Qt.PointingHandCursor)
        btn_about.setStyleSheet(
            "background: transparent; color: #3B82F6; font-size: 11px; border: none; padding: 0;"
        )
        btn_about.clicked.connect(self.show_about)

        footer_layout.addWidget(lbl_author)
        footer_layout.addStretch()
        footer_layout.addWidget(btn_about)
        left_layout.addLayout(footer_layout)

        splitter.addWidget(left_panel)

        right_panel = QFrame()
        right_panel.setStyleSheet("background-color: #FFFFFF; border-radius: 8px;")
        view_layout = QVBoxLayout(right_panel)
        view_layout.setContentsMargins(10, 10, 10, 10)

        self.figure = Figure(facecolor="white")
        self.canvas = FigureCanvas(self.figure)
        self.ax = self.figure.add_subplot(111, projection="3d")
        self._style_3d_axes()

        self.toolbar = NavigationToolbar(self.canvas, self)
        self.toolbar.setStyleSheet("background-color: white; border: none;")

        view_layout.addWidget(self.toolbar)
        view_layout.addWidget(self.canvas)

        splitter.addWidget(right_panel)
        splitter.setSizes([380, 900])

    def _style_3d_axes(self):
        self.ax.set_facecolor("white")
        self.ax.xaxis.pane.fill = False
        self.ax.yaxis.pane.fill = False
        self.ax.zaxis.pane.fill = False
        self.ax.xaxis.pane.set_edgecolor("#E5E7EB")
        self.ax.yaxis.pane.set_edgecolor("#E5E7EB")
        self.ax.zaxis.pane.set_edgecolor("#E5E7EB")

    def show_about(self):
        dialog = AboutDialog(self)
        dialog.exec_()

    def apply_density(self):
        if not self.original_branches:
            return
        self.branches = downsample_branches(
            self.original_branches, self.slider_density.value()
        )
        self.update_ui_units()

    def _get_current_scale(self):
        src_unit = self.combo_src.currentText()
        tgt_unit = self.combo_tgt.currentText()
        return get_scale_factor(src_unit, tgt_unit), tgt_unit

    def update_ui_units(self):
        if not self.branches:
            return

        self.list_branches.blockSignals(True)
        scale, tgt_unit = self._get_current_scale()

        old_idx = self.active_branch_idx
        self.list_branches.clear()

        for i, branch in enumerate(self.branches):
            length = calc_branch_length(branch) * scale
            self.list_branches.addItem(f"分支 {i + 1}  (长度: {length:.2f} {tgt_unit})")

        if 0 <= old_idx < self.list_branches.count():
            self.list_branches.setCurrentRow(old_idx)
            self.active_branch_idx = old_idx

        self.list_branches.blockSignals(False)
        self.update_plot()

    def import_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 CAD 模型文件",
            "",
            "Supported Files (*.dxf *.stp *.step);;DXF Files (*.dxf);;STEP Files (*.stp *.step)",
        )
        if not file_path:
            return

        self.btn_import.setEnabled(False)
        self.btn_export.setEnabled(False)
        self.group_nodes.setEnabled(False)
        self.list_branches.clear()
        self.active_branch_idx = -1

        self.lbl_status.setText("准备加载...")
        self.lbl_status.show()
        self.progress_bar.setValue(0)
        self.progress_bar.show()

        self.worker = ParsingWorker(file_path)
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.on_parsing_finished)
        self.worker.error.connect(self.on_parsing_error)
        self.worker.start()

    def update_progress(self, val, msg):
        self.progress_bar.setValue(val)
        self.lbl_status.setText(msg)

    def on_parsing_error(self, err_msg):
        self._reset_ui_state()
        QMessageBox.critical(self, "解析错误", err_msg)

    def on_parsing_finished(self, branches):
        self.original_branches = branches
        self.group_settings.setEnabled(True)
        self.btn_export.setEnabled(True)
        self.group_nodes.setEnabled(True)

        self.slider_density.blockSignals(True)
        self.slider_density.setValue(100)
        self.lbl_density_val.setText("100%")
        self.slider_density.blockSignals(False)

        self._reset_ui_state()
        self.apply_density()

    def _reset_ui_state(self):
        self.btn_import.setEnabled(True)
        self.lbl_status.hide()
        self.progress_bar.hide()

    def on_branch_selected(self, index):
        self.active_branch_idx = index
        self.update_plot()

    def update_plot(self):
        self.ax.clear()
        self._style_3d_axes()

        scale, tgt_unit = self._get_current_scale()

        axis_len = 10.0 * scale
        if self.branches:
            all_pts = [pt for b in self.branches for pt in b]
            max_val = (
                max(max(abs(pt[0]), abs(pt[1]), abs(pt[2])) for pt in all_pts) * scale
            )
            axis_len = max_val * 0.15 if max_val > 0 else 10.0 * scale

        if self.cb_grid.isChecked():
            self.ax.grid(color="#F3F4F6", linestyle="-", linewidth=1)
            self.ax.set_xlabel(f"X Axis ({tgt_unit})", color="#6B7280")
            self.ax.set_ylabel(f"Y Axis ({tgt_unit})", color="#6B7280")
            self.ax.set_zlabel(f"Z Axis ({tgt_unit})", color="#6B7280")
            self.ax.set_axis_on()
        else:
            self.ax.grid(False)
            self.ax.set_axis_off()

        self.ax.set_title("3D 拓扑空间网络预览", color="#374151", fontweight="bold", pad=15)

        if self.cb_origin.isChecked():
            self.ax.plot([0, axis_len], [0, 0], [0, 0], color="red", linewidth=2.5, zorder=10)
            self.ax.plot([0, 0], [0, axis_len], [0, 0], color="green", linewidth=2.5, zorder=10)
            self.ax.plot([0, 0], [0, 0], [0, axis_len], color="blue", linewidth=2.5, zorder=10)
            self.ax.text(axis_len * 1.1, 0, 0, "X", color="red", fontweight="bold")
            self.ax.text(0, axis_len * 1.1, 0, "Y", color="green", fontweight="bold")
            self.ax.text(0, 0, axis_len * 1.1, "Z", color="blue", fontweight="bold")

        show_nodes = self.cb_show_nodes.isChecked()
        marker_style = "o" if show_nodes else "None"
        m_size = 4 if show_nodes else 0

        for i, branch in enumerate(self.branches):
            xs = [p[0] * scale for p in branch]
            ys = [p[1] * scale for p in branch]
            zs = [p[2] * scale for p in branch]

            if self.active_branch_idx == -1:
                self.ax.plot(
                    xs,
                    ys,
                    zs,
                    color="#3B82F6",
                    linewidth=2.5,
                    marker=marker_style,
                    markersize=m_size,
                    markeredgecolor="none",
                    markerfacecolor="#1E3A8A",
                )
            elif self.active_branch_idx == i:
                self.ax.plot(
                    xs,
                    ys,
                    zs,
                    color="#EF4444",
                    linewidth=4.0,
                    zorder=5,
                    marker=marker_style,
                    markersize=m_size + 1,
                    markeredgecolor="none",
                    markerfacecolor="#7F1D1D",
                )
                self.ax.plot(
                    [xs[0], xs[-1]],
                    [ys[0], ys[-1]],
                    [zs[0], zs[-1]],
                    color="#EF4444",
                    marker="o",
                    markersize=6,
                    markeredgecolor="white",
                    linestyle="None",
                    zorder=6,
                )
            else:
                self.ax.plot(
                    xs,
                    ys,
                    zs,
                    color="#D1D5DB",
                    linewidth=1.5,
                    linestyle="--",
                    alpha=0.5,
                )

        try:
            self.ax.set_box_aspect([1, 1, 1])
        except Exception:
            pass
        self.canvas.draw()

    def export_ascii(self):
        save_path, _ = QFileDialog.getSaveFileName(
            self, "保存路径点阵", "cable_path.txt", "Text Files (*.txt)"
        )
        if not save_path:
            return

        scale, tgt_unit = self._get_current_scale()
        delimiter = (
            ","
            if self.radio_comma.isChecked()
            else "\t"
            if self.radio_tab.isChecked()
            else " "
        )

        try:
            written = export_branches_ascii(self.branches, save_path, scale, delimiter)
            QMessageBox.information(
                self,
                "导出成功",
                f"成功分离并导出了 {len(written)} 个独立的 TXT 文件！\n"
                f"(所有坐标数据已转换为 {tgt_unit})",
            )
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出文件失败:\n{e}")
