import os
from typing import List

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from cable2feko import APP_AUTHOR, APP_NAME, APP_TITLE, APP_VERSION
from cable2feko.core.exporter import (
    downsample_branches,
    export_branches_ascii,
    export_feko_lua,
    get_scale_factor,
    transform_branches,
)
from cable2feko.core.topology import (
    build_topology,
    calc_branch_length,
    default_snap_tolerance,
)
from cable2feko.ui.about_dialog import AboutDialog
from cable2feko.ui.styles import APP_STYLESHEET
from cable2feko.ui.viewport3d import Viewport3DWidget
from cable2feko.utils.paths import resource_path
from cable2feko.workers.parse_worker import ParsingWorker

_SUPPORTED_EXTS = {".dxf", ".stp", ".step"}


class MainWindow(QMainWindow):
    """Main application window for Cable2FEKO (PySide6 / Qt 6)."""

    def __init__(self):
        super().__init__()

        self.setWindowTitle(APP_TITLE)
        self.resize(1380, 880)
        self.setAcceptDrops(True)

        icon_path = resource_path(os.path.join("assets", "icon.png"))
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.current_file_path: str = ""
        self.unit_note: str = ""
        self.raw_records = []  # EdgeRecord(layer, points) list
        self.layers: List[str] = []
        self.file_type: str = ""

        # Branch state
        self._base_branches = []  # Unmodified topology output (for restore)
        self.original_branches = []  # Active working branches (after delete/reverse)
        self.branches = []  # RDP-downsampled branches matching original_branches
        self.branch_names: List[str] = []
        self.branch_checked: List[bool] = []
        self.active_branch_idx = -1
        self.worker = None

        self.setStyleSheet(APP_STYLESHEET)
        self._init_ui()

    def _init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(12, 12, 12, 12)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        main_layout.addWidget(splitter)

        # ================= Left Control Panel =================
        left_panel = QFrame()
        left_panel.setObjectName("sidePanel")
        left_panel.setMinimumWidth(380)
        left_panel.setMaximumWidth(460)

        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(14, 14, 14, 12)
        left_layout.setSpacing(10)

        # 1) Brand Header + Import CTA
        header_row = QHBoxLayout()
        header_row.setSpacing(8)
        lbl_brand = QLabel(APP_NAME)
        lbl_brand.setObjectName("brandTitle")
        lbl_ver = QLabel(f"v{APP_VERSION}")
        lbl_ver.setObjectName("versionBadge")
        header_row.addWidget(lbl_brand)
        header_row.addWidget(lbl_ver)
        header_row.addStretch()
        lbl_sub = QLabel("FEKO 线缆路径提取")
        lbl_sub.setObjectName("mutedHint")
        header_row.addWidget(lbl_sub)
        left_layout.addLayout(header_row)

        self.btn_import = QPushButton("导入 CAD 模型  (DXF / STP)")
        self.btn_import.setObjectName("primaryButton")
        self.btn_import.setCursor(Qt.PointingHandCursor)
        self.btn_import.clicked.connect(self.import_file)
        left_layout.addWidget(self.btn_import)

        # Loaded file summary pill
        self.file_badge = QFrame()
        self.file_badge.setObjectName("fileBadge")
        badge_layout = QVBoxLayout(self.file_badge)
        badge_layout.setContentsMargins(10, 6, 10, 6)
        badge_layout.setSpacing(2)
        self.lbl_file_name = QLabel("")
        self.lbl_file_name.setObjectName("fileNameLabel")
        self.lbl_file_stats = QLabel("")
        self.lbl_file_stats.setObjectName("fileStatsLabel")
        badge_layout.addWidget(self.lbl_file_name)
        badge_layout.addWidget(self.lbl_file_stats)
        self.file_badge.hide()
        left_layout.addWidget(self.file_badge)

        # Progress status (shown only during background load)
        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("mutedHint")
        self.lbl_status.hide()
        left_layout.addWidget(self.lbl_status)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.hide()
        left_layout.addWidget(self.progress_bar)

        # 2) Organized Tabbed Workspace (no cramped nested scrollbar!)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_branches_tab(), "线缆分支")
        self.tabs.addTab(self._build_settings_tab(), "参数与视图")
        left_layout.addWidget(self.tabs, 1)

        # 3) Pinned Bottom Export Card (always accessible!)
        export_card = QFrame()
        export_card.setObjectName("exportCard")
        export_layout = QVBoxLayout(export_card)
        export_layout.setContentsMargins(12, 10, 12, 10)
        export_layout.setSpacing(8)

        unit_row = QHBoxLayout()
        unit_row.setSpacing(6)
        lbl_unit = QLabel("单位换算:")
        lbl_unit.setObjectName("sectionTitle")
        self.combo_src = QComboBox()
        self.combo_src.setView(QListView())
        self.combo_src.setMinimumHeight(30)
        self.combo_src.addItems(["mm", "cm", "m"])
        lbl_arrow = QLabel("→")
        lbl_arrow.setStyleSheet("color: #64748B; font-weight: bold;")
        self.combo_tgt = QComboBox()
        self.combo_tgt.setView(QListView())
        self.combo_tgt.setMinimumHeight(30)
        self.combo_tgt.addItems(["mm", "cm", "m"])
        self.combo_src.currentIndexChanged.connect(lambda _i: self.update_ui_units(auto_fit=False))
        self.combo_tgt.currentIndexChanged.connect(lambda _i: self.update_ui_units(auto_fit=False))

        unit_row.addWidget(lbl_unit)
        unit_row.addWidget(self.combo_src, 1)
        unit_row.addWidget(lbl_arrow)
        unit_row.addWidget(self.combo_tgt, 1)
        export_layout.addLayout(unit_row)

        # Export format switcher (Lua default for FEKO 2022.2 one-click import)
        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(10)
        lbl_fmt = QLabel("导出格式:")
        lbl_fmt.setObjectName("sectionTitle")
        fmt_row.addWidget(lbl_fmt)
        self.radio_fmt_lua = QRadioButton("CADFEKO 脚本 (.lua)")
        self.radio_fmt_txt = QRadioButton("ASCII 点阵 (.txt)")
        self.radio_fmt_lua.setChecked(True)
        self.fmt_group = QButtonGroup(self)
        self.fmt_group.addButton(self.radio_fmt_lua)
        self.fmt_group.addButton(self.radio_fmt_txt)
        self.radio_fmt_lua.toggled.connect(self._on_export_format_changed)
        fmt_row.addWidget(self.radio_fmt_lua)
        fmt_row.addWidget(self.radio_fmt_txt)
        fmt_row.addStretch()
        export_layout.addLayout(fmt_row)

        # Lua-specific options
        self.widget_lua_opts = QWidget()
        lua_opts_layout = QVBoxLayout(self.widget_lua_opts)
        lua_opts_layout.setContentsMargins(0, 0, 0, 0)
        lua_opts_layout.setSpacing(6)
        lua_mode_row = QHBoxLayout()
        lua_mode_row.setSpacing(6)
        lbl_lua_mode = QLabel("对象类型:")
        lbl_lua_mode.setObjectName("sectionTitle")
        self.combo_lua_mode = QComboBox()
        self.combo_lua_mode.setView(QListView())
        self.combo_lua_mode.setMinimumHeight(30)
        self.combo_lua_mode.addItem("CablePath (线束路径)", "cable_path")
        self.combo_lua_mode.addItem("Polyline (几何折线)", "polyline")
        self.combo_lua_mode.addItem("两者同时创建", "both")
        lua_mode_row.addWidget(lbl_lua_mode)
        lua_mode_row.addWidget(self.combo_lua_mode, 1)
        lua_opts_layout.addLayout(lua_mode_row)
        lbl_lua_note = QLabel("脚本将直接追加导入当前已打开的 FEKO 工程。")
        lbl_lua_note.setObjectName("mutedHint")
        lua_opts_layout.addWidget(lbl_lua_note)
        export_layout.addWidget(self.widget_lua_opts)

        # TXT-specific options
        self.widget_txt_opts = QWidget()
        delim_row = QHBoxLayout(self.widget_txt_opts)
        delim_row.setContentsMargins(0, 0, 0, 0)
        delim_row.setSpacing(10)
        lbl_delim = QLabel("分隔符:")
        lbl_delim.setObjectName("sectionTitle")
        delim_row.addWidget(lbl_delim)
        self.radio_tab = QRadioButton("Tab (FEKO)")
        self.radio_comma = QRadioButton("逗号")
        self.radio_space = QRadioButton("空格")
        self.radio_tab.setChecked(True)
        self.btn_group = QButtonGroup(self)
        self.btn_group.addButton(self.radio_tab)
        self.btn_group.addButton(self.radio_comma)
        self.btn_group.addButton(self.radio_space)
        delim_row.addWidget(self.radio_tab)
        delim_row.addWidget(self.radio_comma)
        delim_row.addWidget(self.radio_space)
        delim_row.addStretch()
        self.widget_txt_opts.hide()
        export_layout.addWidget(self.widget_txt_opts)

        self.export_card = export_card
        self.export_card.setEnabled(False)
        left_layout.addWidget(export_card)

        self.btn_export = QPushButton("导出 CADFEKO 脚本 (.lua)")
        self.btn_export.setObjectName("exportButton")
        self.btn_export.setCursor(Qt.PointingHandCursor)
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self.export_output)
        left_layout.addWidget(self.btn_export)

        # Footer
        footer_row = QHBoxLayout()
        lbl_author = QLabel(
            '© 2025–2026 Developed by '
            f'<a href="https://github.com/ClassmateMao/Cable2FEKO" '
            f'style="color: #64748B; text-decoration: none; font-weight: 600;">{APP_AUTHOR}</a>'
        )
        lbl_author.setObjectName("mutedHint")
        lbl_author.setOpenExternalLinks(True)
        lbl_author.setCursor(Qt.PointingHandCursor)
        lbl_author.setToolTip("打开 GitHub 仓库: https://github.com/ClassmateMao/Cable2FEKO")
        btn_about = QPushButton("关于工具")
        btn_about.setObjectName("linkButton")
        btn_about.setCursor(Qt.PointingHandCursor)
        btn_about.clicked.connect(self.show_about)
        footer_row.addWidget(lbl_author)
        footer_row.addStretch()
        footer_row.addWidget(btn_about)
        left_layout.addLayout(footer_row)

        splitter.addWidget(left_panel)

        # ================= Right 3D CAD Viewport =================
        right_panel = QFrame()
        right_panel.setObjectName("viewportPanel")
        view_layout = QVBoxLayout(right_panel)
        view_layout.setContentsMargins(10, 10, 10, 10)
        view_layout.setSpacing(8)

        view_bar = QHBoxLayout()
        view_bar.setSpacing(4)

        btn_home = QPushButton("Home (F)")
        btn_home.setObjectName("toolbarButton")
        btn_home.setToolTip("重置等轴测并全图适配")
        btn_home.clicked.connect(lambda: self.viewport.go_home(animate=True))
        view_bar.addWidget(btn_home)

        btn_fit = QPushButton("全图")
        btn_fit.setObjectName("toolbarButton")
        btn_fit.setToolTip("保持当前角度并适配全部可见分支 (双击中键)")
        btn_fit.clicked.connect(lambda: self.viewport.fit_all(animate=True))
        view_bar.addWidget(btn_fit)

        view_bar.addWidget(self._make_vline())

        for label, view_key, tip in [
            ("前", "front", "前视图 (1)"),
            ("后", "back", "后视图 (2)"),
            ("左", "left", "左视图 (4)"),
            ("右", "right", "右视图 (3)"),
            ("顶", "top", "顶视图 (7)"),
            ("底", "bottom", "底视图 (8)"),
            ("等轴", "iso", "等轴测视图 (0)"),
        ]:
            btn = QPushButton(label)
            btn.setObjectName("toolbarButton")
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _c=False, k=view_key: self.viewport.set_view(k))
            view_bar.addWidget(btn)

        view_bar.addStretch()

        # Quick display toggles right where the user is looking!
        self.btn_toggle_grid = QPushButton("网格")
        self.btn_toggle_grid.setObjectName("toolbarButton")
        self.btn_toggle_grid.setCheckable(True)
        self.btn_toggle_grid.setChecked(True)
        self.btn_toggle_grid.setToolTip("显示/隐藏背景网格")
        self.btn_toggle_grid.toggled.connect(lambda c: self._set_grid_visible(c))
        view_bar.addWidget(self.btn_toggle_grid)

        self.btn_toggle_nodes = QPushButton("节点")
        self.btn_toggle_nodes.setObjectName("toolbarButton")
        self.btn_toggle_nodes.setCheckable(True)
        self.btn_toggle_nodes.setChecked(False)
        self.btn_toggle_nodes.setToolTip("显示/隐藏离散采样点")
        self.btn_toggle_nodes.toggled.connect(lambda c: self._set_nodes_visible(c))
        view_bar.addWidget(self.btn_toggle_nodes)

        view_bar.addWidget(self._make_vline())

        self.btn_proj = QPushButton("正交视图")
        self.btn_proj.setObjectName("toolbarButton")
        self.btn_proj.setCheckable(True)
        self.btn_proj.setChecked(False)
        self.btn_proj.setToolTip("切换正交 / 透视投影 (5)")
        self.btn_proj.toggled.connect(self._on_projection_toggled)
        view_bar.addWidget(self.btn_proj)

        view_layout.addLayout(view_bar)

        self.viewport = Viewport3DWidget(self)
        self.viewport.branch_clicked.connect(self._on_viewport_branch_clicked)
        view_layout.addWidget(self.viewport, 1)

        splitter.addWidget(right_panel)
        splitter.setSizes([400, 950])

    @staticmethod
    def _make_vline() -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setStyleSheet("color: #CBD5E1; margin: 3px 4px;")
        return line

    def _build_branches_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)

        # DXF layer card (auto-hidden when viewing STEP files!)
        self.card_layers = QFrame()
        self.card_layers.setObjectName("softCard")
        layer_layout = QVBoxLayout(self.card_layers)
        layer_layout.setContentsMargins(10, 8, 10, 8)
        layer_layout.setSpacing(6)

        layer_hdr = QHBoxLayout()
        lbl_layers = QLabel("DXF 图层过滤")
        lbl_layers.setObjectName("sectionTitle")
        btn_l_all = QPushButton("全选")
        btn_l_all.setObjectName("miniButton")
        btn_l_all.clicked.connect(self._select_all_layers)
        btn_l_inv = QPushButton("反选")
        btn_l_inv.setObjectName("miniButton")
        btn_l_inv.clicked.connect(self._invert_layers)
        layer_hdr.addWidget(lbl_layers)
        layer_hdr.addStretch()
        layer_hdr.addWidget(btn_l_all)
        layer_hdr.addWidget(btn_l_inv)
        layer_layout.addLayout(layer_hdr)

        self.list_layers = QListWidget()
        self.list_layers.setMaximumHeight(96)
        self.list_layers.itemChanged.connect(lambda _item: self.rebuild_topology())
        layer_layout.addWidget(self.list_layers)

        self.card_layers.hide()
        layout.addWidget(self.card_layers)

        # Branch network card (gets the lion's share of height!)
        branch_card = QFrame()
        branch_card.setObjectName("softCard")
        br_layout = QVBoxLayout(branch_card)
        br_layout.setContentsMargins(10, 8, 10, 8)
        br_layout.setSpacing(6)

        br_hdr = QHBoxLayout()
        lbl_br = QLabel("分支网络")
        lbl_br.setObjectName("sectionTitle")
        lbl_br_hint = QLabel("右键可重命名 / 反转 / 删除")
        lbl_br_hint.setObjectName("mutedHint")
        br_hdr.addWidget(lbl_br)
        br_hdr.addWidget(lbl_br_hint)
        br_hdr.addStretch()
        br_layout.addLayout(br_hdr)

        br_btns = QHBoxLayout()
        br_btns.setSpacing(5)
        self.btn_br_all = QPushButton("全选")
        self.btn_br_all.setObjectName("miniButton")
        self.btn_br_all.clicked.connect(self._select_all_branches)
        self.btn_br_invert = QPushButton("反选")
        self.btn_br_invert.setObjectName("miniButton")
        self.btn_br_invert.clicked.connect(self._invert_branches)
        self.btn_br_restore = QPushButton("恢复已删")
        self.btn_br_restore.setObjectName("miniButton")
        self.btn_br_restore.clicked.connect(self._restore_branches)
        br_btns.addWidget(self.btn_br_all)
        br_btns.addWidget(self.btn_br_invert)
        br_btns.addWidget(self.btn_br_restore)
        br_btns.addStretch()
        br_layout.addLayout(br_btns)

        self.list_branches = QListWidget()
        self.list_branches.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_branches.customContextMenuRequested.connect(self._show_branch_context_menu)
        self.list_branches.currentRowChanged.connect(self.on_branch_selected)
        self.list_branches.itemChanged.connect(self._on_branch_item_changed)
        br_layout.addWidget(self.list_branches, 1)

        layout.addWidget(branch_card, 1)

        # RDP downsampling card
        self.card_nodes = QFrame()
        self.card_nodes.setObjectName("softCard")
        rdp_layout = QVBoxLayout(self.card_nodes)
        rdp_layout.setContentsMargins(10, 8, 10, 8)
        rdp_layout.setSpacing(6)

        rdp_hdr = QHBoxLayout()
        lbl_rdp = QLabel("RDP 曲率抽稀")
        lbl_rdp.setObjectName("sectionTitle")
        self.lbl_point_summary = QLabel("未加载")
        self.lbl_point_summary.setObjectName("mutedHint")
        rdp_hdr.addWidget(lbl_rdp)
        rdp_hdr.addStretch()
        rdp_hdr.addWidget(self.lbl_point_summary)
        rdp_layout.addLayout(rdp_hdr)

        slider_row = QHBoxLayout()
        slider_row.setSpacing(8)
        self.slider_density = QSlider(Qt.Horizontal)
        self.slider_density.setRange(1, 100)
        self.slider_density.setValue(100)
        self.lbl_density_val = QLabel("100%")
        self.lbl_density_val.setFixedWidth(40)
        self.lbl_density_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_density_val.setStyleSheet("font-weight: 700; color: #1D4ED8;")
        self.slider_density.valueChanged.connect(
            lambda v: self.lbl_density_val.setText(f"{v}%")
        )
        self.slider_density.sliderReleased.connect(lambda: self.apply_density(auto_fit=False))
        slider_row.addWidget(self.slider_density, 1)
        slider_row.addWidget(self.lbl_density_val)
        rdp_layout.addLayout(slider_row)

        lbl_rdp_tip = QLabel("优先剔除共线直线点，完整保留弯道与首尾端点。")
        lbl_rdp_tip.setObjectName("mutedHint")
        rdp_layout.addWidget(lbl_rdp_tip)

        self.card_nodes.setEnabled(False)
        layout.addWidget(self.card_nodes)
        return page

    def _build_settings_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        page = QWidget()
        page.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 2, 2, 2)
        layout.setSpacing(10)

        # Topology tolerance card
        self.card_topo = QFrame()
        self.card_topo.setObjectName("softCard")
        self.card_topo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        topo_layout = QVBoxLayout(self.card_topo)
        topo_layout.setContentsMargins(12, 12, 12, 12)
        topo_layout.setSpacing(10)

        lbl_topo = QLabel("拓扑容差与过滤")
        lbl_topo.setObjectName("sectionTitle")
        topo_layout.addWidget(lbl_topo)

        self.cb_auto_tol = QCheckBox("自动计算无量纲吸附容差 (按模型尺寸)")
        self.cb_auto_tol.setChecked(True)
        self.cb_auto_tol.stateChanged.connect(self._on_auto_tol_toggled)
        topo_layout.addWidget(self.cb_auto_tol)

        tol_row = QHBoxLayout()
        tol_row.setSpacing(8)
        lbl_tol = QLabel("端点吸附容差:")
        lbl_tol.setMinimumWidth(88)
        tol_row.addWidget(lbl_tol)
        self.spin_tol = QDoubleSpinBox()
        self.spin_tol.setMinimumHeight(30)
        self.spin_tol.setDecimals(6)
        self.spin_tol.setRange(0.0, 10000.0)
        self.spin_tol.setSingleStep(0.001)
        self.spin_tol.setValue(0.01)
        self.spin_tol.setEnabled(False)
        self.spin_tol.valueChanged.connect(self._on_manual_topo_changed)
        tol_row.addWidget(self.spin_tol, 1)
        topo_layout.addLayout(tol_row)

        frag_row = QHBoxLayout()
        frag_row.setSpacing(8)
        lbl_frag = QLabel("短碎片过滤 (%):")
        lbl_frag.setMinimumWidth(88)
        frag_row.addWidget(lbl_frag)
        self.spin_min_ratio = QDoubleSpinBox()
        self.spin_min_ratio.setMinimumHeight(30)
        self.spin_min_ratio.setDecimals(2)
        self.spin_min_ratio.setRange(0.0, 50.0)
        self.spin_min_ratio.setSingleStep(0.1)
        self.spin_min_ratio.setValue(0.0)
        self.spin_min_ratio.valueChanged.connect(self._on_manual_topo_changed)
        frag_row.addWidget(self.spin_min_ratio, 1)
        topo_layout.addLayout(frag_row)

        lbl_topo_tip = QLabel(
            "设为 0% 可保留所有真实短支线与端子引线；\n模型存在较大缝隙时可取消自动并手动调大容差。"
        )
        lbl_topo_tip.setObjectName("mutedHint")
        lbl_topo_tip.setWordWrap(True)
        lbl_topo_tip.setMinimumHeight(34)
        lbl_topo_tip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        topo_layout.addWidget(lbl_topo_tip)

        self.card_topo.setEnabled(False)
        layout.addWidget(self.card_topo)

        # 3D view options card
        view_card = QFrame()
        view_card.setObjectName("softCard")
        view_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        v_layout = QVBoxLayout(view_card)
        v_layout.setContentsMargins(12, 12, 12, 12)
        v_layout.setSpacing(10)

        lbl_view = QLabel("3D 视图显示")
        lbl_view.setObjectName("sectionTitle")
        v_layout.addWidget(lbl_view)

        self.cb_grid = QCheckBox("显示背景网格 (Grid)")
        self.cb_grid.setChecked(True)
        self.cb_grid.toggled.connect(lambda c: self._set_grid_visible(c))
        v_layout.addWidget(self.cb_grid)

        self.cb_origin = QCheckBox("在 (0,0,0) 显示坐标系原点")
        self.cb_origin.setChecked(True)
        self.cb_origin.toggled.connect(lambda c: self.viewport.set_display_options(show_origin=c))
        v_layout.addWidget(self.cb_origin)

        self.cb_show_nodes = QCheckBox("展示底层离散采样点 (Nodes)")
        self.cb_show_nodes.setChecked(False)
        self.cb_show_nodes.toggled.connect(lambda c: self._set_nodes_visible(c))
        v_layout.addWidget(self.cb_show_nodes)

        layout.addWidget(view_card)

        # Optional coordinate alignment card (syncs with 3D preview & TXT/LUA export)
        self.card_align = QFrame()
        self.card_align.setObjectName("softCard")
        self.card_align.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        a_layout = QVBoxLayout(self.card_align)
        a_layout.setContentsMargins(12, 12, 12, 12)
        a_layout.setSpacing(8)

        a_hdr = QHBoxLayout()
        lbl_align = QLabel("坐标偏移与对齐 (可选)")
        lbl_align.setObjectName("sectionTitle")
        btn_reset_align = QPushButton("重置为 0")
        btn_reset_align.setObjectName("miniButton")
        btn_reset_align.clicked.connect(self._reset_alignment)
        a_hdr.addWidget(lbl_align)
        a_hdr.addStretch()
        a_hdr.addWidget(btn_reset_align)
        a_layout.addLayout(a_hdr)

        rot_row = QHBoxLayout()
        rot_row.setSpacing(8)
        lbl_rot = QLabel("绕 X 轴旋转:")
        lbl_rot.setMinimumWidth(78)
        self.combo_rot_x = QComboBox()
        self.combo_rot_x.setView(QListView())
        self.combo_rot_x.setMinimumHeight(30)
        self.combo_rot_x.addItem("0° (保持原始朝向)", 0)
        self.combo_rot_x.addItem("+90° (Y-Up → Z-Up)", 90)
        self.combo_rot_x.addItem("-90° (Z-Up → Y-Up)", -90)
        self.combo_rot_x.addItem("180°", 180)
        self.combo_rot_x.currentIndexChanged.connect(lambda _i: self._on_alignment_changed())
        rot_row.addWidget(lbl_rot)
        rot_row.addWidget(self.combo_rot_x, 1)
        a_layout.addLayout(rot_row)

        self.spin_off_x = self._make_offset_spinbox()
        self.spin_off_y = self._make_offset_spinbox()
        self.spin_off_z = self._make_offset_spinbox()
        for axis_label, spin in [("ΔX 偏移:", self.spin_off_x), ("ΔY 偏移:", self.spin_off_y), ("ΔZ 偏移:", self.spin_off_z)]:
            row = QHBoxLayout()
            row.setSpacing(8)
            lbl = QLabel(axis_label)
            lbl.setMinimumWidth(78)
            row.addWidget(lbl)
            row.addWidget(spin, 1)
            a_layout.addLayout(row)

        lbl_align_tip = QLabel("偏移量单位与底部“目标导出单位”一致，会同步作用于 3D 预览及导出的 TXT / Lua 文件。")
        lbl_align_tip.setObjectName("mutedHint")
        lbl_align_tip.setWordWrap(True)
        lbl_align_tip.setMinimumHeight(32)
        lbl_align_tip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        a_layout.addWidget(lbl_align_tip)

        self.card_align.setEnabled(False)
        layout.addWidget(self.card_align)
        layout.addStretch(1)

        scroll.setWidget(page)
        return scroll

    def _make_offset_spinbox(self) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setMinimumHeight(30)
        spin.setDecimals(4)
        spin.setRange(-1_000_000.0, 1_000_000.0)
        spin.setSingleStep(1.0)
        spin.setValue(0.0)
        spin.valueChanged.connect(lambda _v: self._on_alignment_changed())
        return spin

    def _reset_alignment(self):
        self.combo_rot_x.blockSignals(True)
        self.combo_rot_x.setCurrentIndex(0)
        self.combo_rot_x.blockSignals(False)
        for sp in (self.spin_off_x, self.spin_off_y, self.spin_off_z):
            sp.blockSignals(True)
            sp.setValue(0.0)
            sp.blockSignals(False)
        self._on_alignment_changed()

    def _on_alignment_changed(self):
        self._sync_viewport(auto_fit=False)

    def _on_export_format_changed(self):
        is_lua = self.radio_fmt_lua.isChecked()
        self.widget_lua_opts.setVisible(is_lua)
        self.widget_txt_opts.setVisible(not is_lua)
        self._update_export_button()

    # ================= Drag & Drop Support =================
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    ext = os.path.splitext(url.toLocalFile())[1].lower()
                    if ext in _SUPPORTED_EXTS:
                        self.viewport.set_drag_highlight(True)
                        event.acceptProposedAction()
                        return
        event.ignore()

    def dragLeaveEvent(self, event):
        self.viewport.set_drag_highlight(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.viewport.set_drag_highlight(False)
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                ext = os.path.splitext(path)[1].lower()
                if ext in _SUPPORTED_EXTS:
                    self._start_import(path)
                    return

    # ================= View & Display Sync =================
    def _set_grid_visible(self, visible: bool):
        self.cb_grid.blockSignals(True)
        self.btn_toggle_grid.blockSignals(True)
        self.cb_grid.setChecked(visible)
        self.btn_toggle_grid.setChecked(visible)
        self.cb_grid.blockSignals(False)
        self.btn_toggle_grid.blockSignals(False)
        self.viewport.set_display_options(show_grid=visible)

    def _set_nodes_visible(self, visible: bool):
        self.cb_show_nodes.blockSignals(True)
        self.btn_toggle_nodes.blockSignals(True)
        self.cb_show_nodes.setChecked(visible)
        self.btn_toggle_nodes.setChecked(visible)
        self.cb_show_nodes.blockSignals(False)
        self.btn_toggle_nodes.blockSignals(False)
        self.viewport.set_display_options(show_nodes=visible)

    def _on_projection_toggled(self, is_persp: bool):
        self.btn_proj.setText("透视视图" if is_persp else "正交视图")
        self.viewport.set_display_options(perspective=is_persp)

    def _on_viewport_branch_clicked(self, idx: int):
        self.active_branch_idx = idx
        self.list_branches.blockSignals(True)
        if 0 <= idx < self.list_branches.count():
            self.list_branches.setCurrentRow(idx)
        else:
            self.list_branches.clearSelection()
            self.list_branches.setCurrentRow(-1)
        self.list_branches.blockSignals(False)
        self.viewport.set_active_branch(idx)

    def show_about(self):
        dialog = AboutDialog(self)
        dialog.exec()

    # ================= Layer Controls =================
    def _populate_layers(self):
        self.list_layers.blockSignals(True)
        self.list_layers.clear()
        for layer in self.layers:
            item = QListWidgetItem(layer)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            self.list_layers.addItem(item)
        self.list_layers.blockSignals(False)

        is_dxf = self.file_type == ".dxf" and len(self.layers) > 0
        self.card_layers.setVisible(is_dxf)

    def _selected_layers(self):
        if self.list_layers.count() == 0:
            return None
        return {
            self.list_layers.item(i).text()
            for i in range(self.list_layers.count())
            if self.list_layers.item(i).checkState() == Qt.Checked
        }

    def _select_all_layers(self):
        self.list_layers.blockSignals(True)
        for i in range(self.list_layers.count()):
            self.list_layers.item(i).setCheckState(Qt.Checked)
        self.list_layers.blockSignals(False)
        self.rebuild_topology()

    def _invert_layers(self):
        self.list_layers.blockSignals(True)
        for i in range(self.list_layers.count()):
            item = self.list_layers.item(i)
            item.setCheckState(
                Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked
            )
        self.list_layers.blockSignals(False)
        self.rebuild_topology()

    # ================= Topology Controls =================
    def _on_auto_tol_toggled(self):
        auto = self.cb_auto_tol.isChecked()
        self.spin_tol.setEnabled(not auto)
        self.rebuild_topology()

    def _on_manual_topo_changed(self):
        if self.raw_records:
            self.rebuild_topology()

    def rebuild_topology(self, auto_fit: bool = False):
        if not self.raw_records:
            return

        allowed = self._selected_layers()
        if allowed is None:
            raw_edges = [r.points for r in self.raw_records]
        else:
            raw_edges = [r.points for r in self.raw_records if r.layer in allowed]

        if not raw_edges:
            self._base_branches = []
            self.original_branches = []
            self.branches = []
            self.branch_names = []
            self.branch_checked = []
            self.active_branch_idx = -1
            self.list_branches.clear()
            self._update_export_button()
            self._update_file_summary()
            self._sync_viewport(auto_fit=False)
            return

        auto_tol = default_snap_tolerance(raw_edges)
        if self.cb_auto_tol.isChecked():
            self.spin_tol.blockSignals(True)
            self.spin_tol.setValue(auto_tol)
            self.spin_tol.blockSignals(False)
            snap_tol = auto_tol
        else:
            snap_tol = self.spin_tol.value()

        min_ratio = self.spin_min_ratio.value() / 100.0
        rebuilt = build_topology(
            raw_edges,
            snap_tol=snap_tol,
            min_branch_ratio=min_ratio,
        )
        self._base_branches = [list(b) for b in rebuilt]
        self.original_branches = [list(b) for b in rebuilt]
        self.branch_names = [f"分支 {i + 1}" for i in range(len(rebuilt))]
        self.branch_checked = [True] * len(rebuilt)
        self.active_branch_idx = -1
        self._update_export_button()
        self.apply_density(auto_fit=auto_fit)

    # ================= Branch List & Context Menu =================
    def _on_branch_item_changed(self, item: QListWidgetItem):
        row = self.list_branches.row(item)
        if 0 <= row < len(self.branch_checked):
            self.branch_checked[row] = item.checkState() == Qt.Checked
            self._update_export_button()
            self._update_file_summary()
            self._sync_viewport(auto_fit=False)

    def _select_all_branches(self):
        self.branch_checked = [True] * len(self.original_branches)
        self.update_ui_units(auto_fit=False)
        self._update_export_button()

    def _invert_branches(self):
        self.branch_checked = [not c for c in self.branch_checked]
        self.update_ui_units(auto_fit=False)
        self._update_export_button()

    def _restore_branches(self):
        if not self._base_branches:
            return
        self.original_branches = [list(b) for b in self._base_branches]
        self.branch_names = [f"分支 {i + 1}" for i in range(len(self.original_branches))]
        self.branch_checked = [True] * len(self.original_branches)
        self.active_branch_idx = -1
        self.apply_density(auto_fit=False)
        self._update_export_button()

    def _show_branch_context_menu(self, pos):
        item = self.list_branches.itemAt(pos)
        if item is None:
            return
        idx = self.list_branches.row(item)
        if not (0 <= idx < len(self.original_branches)):
            return

        menu = QMenu(self)
        act_fit = menu.addAction("聚焦至此分支 (Fit)")
        act_rename = menu.addAction("重命名分支")
        act_reverse = menu.addAction("反转起止方向 (起点 ↔ 终点)")
        menu.addSeparator()
        act_delete = menu.addAction("删除此分支")

        chosen = menu.exec(self.list_branches.mapToGlobal(pos))
        if chosen == act_fit:
            self.list_branches.setCurrentRow(idx)
            self.viewport.fit_branch(idx, animate=True)
        elif chosen == act_rename:
            new_name, ok = QInputDialog.getText(
                self, "重命名分支", "请输入新的分支名称:", text=self.branch_names[idx]
            )
            if ok and new_name.strip():
                self.branch_names[idx] = new_name.strip()
                self.update_ui_units(auto_fit=False)
        elif chosen == act_reverse:
            self.original_branches[idx] = list(reversed(self.original_branches[idx]))
            self.apply_density(auto_fit=False)
        elif chosen == act_delete:
            self.original_branches.pop(idx)
            self.branch_names.pop(idx)
            self.branch_checked.pop(idx)
            if self.active_branch_idx == idx:
                self.active_branch_idx = -1
            elif self.active_branch_idx > idx:
                self.active_branch_idx -= 1
            self.apply_density(auto_fit=False)
            self._update_export_button()

    def _update_export_button(self):
        checked_count = sum(1 for c in self.branch_checked if c)
        self.btn_export.setEnabled(checked_count > 0)
        is_lua = self.radio_fmt_lua.isChecked()
        if is_lua:
            if checked_count > 0:
                self.btn_export.setText(f"导出 CADFEKO 脚本 (.lua)  ({checked_count} 条)")
            else:
                self.btn_export.setText("导出 CADFEKO 脚本 (.lua)")
        else:
            if checked_count > 0:
                self.btn_export.setText(f"导出勾选分支为 TXT  ({checked_count} 条)")
            else:
                self.btn_export.setText("导出勾选分支为 TXT")

    def _update_file_summary(self):
        total_orig = sum(len(b) for b in self.original_branches)
        total_cur = sum(len(b) for b in self.branches)
        visible_pts = sum(
            len(self.branches[i])
            for i in range(len(self.branches))
            if i < len(self.branch_checked) and self.branch_checked[i]
        )
        checked_count = sum(1 for c in self.branch_checked if c)
        self.lbl_point_summary.setText(
            f"共 {total_cur} / {total_orig} 点" if total_orig else "未加载"
        )
        if self.current_file_path:
            fname = os.path.basename(self.current_file_path)
            self.lbl_file_name.setText(f"当前模型: {fname}")
            self.file_badge.setToolTip(self.current_file_path)
            stats = f"已选 {checked_count}/{len(self.branches)} 条分支  ·  可见 {visible_pts} 点"
            if self.unit_note:
                stats = f"{stats}\n{self.unit_note}"
            self.lbl_file_stats.setText(stats)
            self.file_badge.show()

    # ================= Density & Units =================
    def apply_density(self, auto_fit: bool = False):
        if not self.original_branches:
            self.branches = []
            self.list_branches.clear()
            self._update_file_summary()
            self._sync_viewport(auto_fit=False)
            return
        self.branches = downsample_branches(
            self.original_branches, self.slider_density.value()
        )
        self.update_ui_units(auto_fit=auto_fit)

    def _get_current_scale(self):
        src_unit = self.combo_src.currentText()
        tgt_unit = self.combo_tgt.currentText()
        return get_scale_factor(src_unit, tgt_unit), tgt_unit

    def update_ui_units(self, auto_fit: bool = False):
        if not self.branches:
            self.list_branches.clear()
            self._update_file_summary()
            self._sync_viewport(auto_fit=False)
            return

        self.list_branches.blockSignals(True)
        scale, tgt_unit = self._get_current_scale()

        old_idx = self.active_branch_idx
        self.list_branches.clear()

        for i, branch in enumerate(self.branches):
            length = calc_branch_length(branch) * scale
            name = self.branch_names[i] if i < len(self.branch_names) else f"分支 {i + 1}"
            item = QListWidgetItem(f"{name}  ({length:.2f} {tgt_unit} · {len(branch)} 点)")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            checked = self.branch_checked[i] if i < len(self.branch_checked) else True
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.list_branches.addItem(item)

        if 0 <= old_idx < self.list_branches.count():
            self.list_branches.setCurrentRow(old_idx)
            self.active_branch_idx = old_idx

        self.list_branches.blockSignals(False)
        self._update_file_summary()
        self._sync_viewport(auto_fit=auto_fit)

    def _get_transform_params(self):
        scale, tgt_unit = self._get_current_scale()
        rot_x = int(self.combo_rot_x.currentData() or 0)
        offset = (
            self.spin_off_x.value(),
            self.spin_off_y.value(),
            self.spin_off_z.value(),
        )
        return scale, tgt_unit, rot_x, offset

    def _sync_viewport(self, auto_fit: bool = False):
        scale, tgt_unit, rot_x, offset = self._get_transform_params()
        display_branches = transform_branches(
            self.branches, scale=scale, rot_x_deg=rot_x, offset=offset
        )
        self.viewport.set_scene(
            display_branches,
            scale=1.0,
            unit=tgt_unit,
            visible_mask=self.branch_checked,
            active_idx=self.active_branch_idx,
            auto_fit=auto_fit,
        )

    # ================= File Import =================
    def import_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 CAD 模型文件",
            "",
            "Supported Files (*.dxf *.stp *.step);;DXF Files (*.dxf);;STEP Files (*.stp *.step)",
        )
        if not file_path:
            return
        self._start_import(file_path)

    def _start_import(self, file_path: str):
        self.current_file_path = file_path
        self.btn_import.setEnabled(False)
        self.btn_export.setEnabled(False)
        self.card_nodes.setEnabled(False)
        self.card_topo.setEnabled(False)
        self.card_align.setEnabled(False)
        self.card_layers.hide()
        self.list_branches.clear()
        self.list_layers.clear()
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

    def on_parsing_finished(self, result):
        self.raw_records = result["records"]
        self.layers = result["layers"]
        self.file_type = result["file_type"]
        loaded_branches = result["branches"]
        detected_unit = result.get("detected_unit")
        self.unit_note = result.get("unit_note", "")

        # Auto-select source unit when reliably detected from file metadata.
        if detected_unit in ("mm", "cm", "m"):
            idx = self.combo_src.findText(detected_unit)
            if idx >= 0:
                self.combo_src.blockSignals(True)
                self.combo_src.setCurrentIndex(idx)
                self.combo_src.blockSignals(False)

        self._base_branches = [list(b) for b in loaded_branches]
        self.original_branches = [list(b) for b in loaded_branches]
        self.branch_names = [f"分支 {i + 1}" for i in range(len(loaded_branches))]
        self.branch_checked = [True] * len(loaded_branches)
        self.active_branch_idx = -1

        self.export_card.setEnabled(True)
        self.card_nodes.setEnabled(True)
        self.card_topo.setEnabled(True)
        self.card_align.setEnabled(True)
        self._update_export_button()

        self._populate_layers()

        self.slider_density.blockSignals(True)
        self.slider_density.setValue(100)
        self.lbl_density_val.setText("100%")
        self.slider_density.blockSignals(False)

        self._reset_ui_state()

        if self.cb_auto_tol.isChecked():
            auto_tol = default_snap_tolerance([r.points for r in self.raw_records])
            self.spin_tol.blockSignals(True)
            self.spin_tol.setValue(auto_tol)
            self.spin_tol.blockSignals(False)

        self.tabs.setCurrentIndex(0)
        self.apply_density(auto_fit=True)

    def _reset_ui_state(self):
        self.btn_import.setEnabled(True)
        self.lbl_status.hide()
        self.progress_bar.hide()

    def on_branch_selected(self, index):
        self.active_branch_idx = index
        self.viewport.set_active_branch(index)

    # ================= Export =================
    def export_output(self):
        if self.radio_fmt_lua.isChecked():
            self.export_lua()
        else:
            self.export_ascii()

    def _show_export_success(self, title_msg: str, out_dir: str):
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowTitle("导出成功")
        msg.setText(title_msg)
        msg.setInformativeText(f"输出目录: {out_dir}")
        btn_open = msg.addButton("打开输出文件夹", QMessageBox.ActionRole)
        msg.addButton("确定", QMessageBox.AcceptRole)
        msg.exec()
        if msg.clickedButton() == btn_open:
            QDesktopServices.openUrl(QUrl.fromLocalFile(out_dir))

    def export_lua(self):
        selected_indices = [
            i for i, checked in enumerate(self.branch_checked) if checked and i < len(self.branches)
        ]
        if not selected_indices:
            QMessageBox.warning(self, "提示", "请至少勾选一条需要导出的分支。")
            return

        default_name = "cable_harness.lua"
        if self.current_file_path:
            stem = os.path.splitext(os.path.basename(self.current_file_path))[0]
            default_name = f"{stem}_feko.lua"

        save_path, _ = QFileDialog.getSaveFileName(
            self, "保存 CADFEKO Lua 脚本", default_name, "Lua Script (*.lua)"
        )
        if not save_path:
            return

        scale, tgt_unit, rot_x, offset = self._get_transform_params()
        transformed = transform_branches(
            [self.branches[i] for i in selected_indices],
            scale=scale,
            rot_x_deg=rot_x,
            offset=offset,
        )
        export_names = [self.branch_names[i] for i in selected_indices]
        mode = self.combo_lua_mode.currentData() or "cable_path"

        try:
            written_path = export_feko_lua(
                transformed,
                save_path,
                unit=tgt_unit,
                branch_names=export_names,
                mode=mode,
                offset=(0.0, 0.0, 0.0),
            )
            out_dir = os.path.dirname(os.path.abspath(written_path))
            self._show_export_success(
                f"已生成 CADFEKO Lua 脚本（{len(transformed)} 条分支，单位: {tgt_unit}）。\n"
                "在 CADFEKO 中通过 Script → Run script 运行即可一键导入。",
                out_dir,
            )
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出 Lua 脚本失败:\n{e}")

    def export_ascii(self):
        selected_indices = [
            i for i, checked in enumerate(self.branch_checked) if checked and i < len(self.branches)
        ]
        if not selected_indices:
            QMessageBox.warning(self, "提示", "请至少勾选一条需要导出的分支。")
            return

        save_path, _ = QFileDialog.getSaveFileName(
            self, "保存路径点阵", "cable_path.txt", "Text Files (*.txt)"
        )
        if not save_path:
            return

        scale, tgt_unit, rot_x, offset = self._get_transform_params()
        delimiter = (
            ","
            if self.radio_comma.isChecked()
            else "\t"
            if self.radio_tab.isChecked()
            else " "
        )

        export_branches = transform_branches(
            [self.branches[i] for i in selected_indices],
            scale=scale,
            rot_x_deg=rot_x,
            offset=offset,
        )
        export_names = [self.branch_names[i] for i in selected_indices]

        try:
            written = export_branches_ascii(
                export_branches, save_path, scale=1.0, delimiter=delimiter, branch_names=export_names
            )
            out_dir = os.path.dirname(os.path.abspath(written[0]))
            self._show_export_success(
                f"成功导出 {len(written)} 个 TXT 文件（单位: {tgt_unit}）。", out_dir
            )
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出文件失败:\n{e}")
