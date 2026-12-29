# Cable2FEKO

面向 **FEKO** 电磁仿真前处理的轻量化三维线缆路径提取工具，支持从 CAD（`DXF` / `STEP`）模型自动重建线缆拓扑分支并导出为 FEKO 可直接导入的 ASCII 坐标点阵文件。

## 核心功能

- **多格式 CAD 解析**：支持 `.dxf`（`LINE`、`LWPOLYLINE`、`POLYLINE`、`SPLINE`）与 `.stp / .step` 三维模型，自动完成曲线自适应离散采样。
- **图论拓扑分支拆分**：基于空间端点邻接关系自动识别端点与分叉点，将复杂树状线束网络拆分为独立分支，并自动过滤碎片与重复路径。
- **3D 交互式预览**：内置 Matplotlib 3D 视图，支持网格与原点坐标轴切换、分支高亮定位以及离散采样点显示。
- **采样点动态抽稀**：支持 1%–100% 均匀降采样，强制锁定首尾端点坐标，在精简点数的同时保证拓扑连通性。
- **FEKO 适配导出**：支持 `mm / cm / m` 单位动态换算，支持 Tab（FEKO 默认）/ 逗号 / 空格分隔，多分支自动批量导出为独立 `.txt` 文件。

## 项目结构

```text
.
├── main.py                       # 应用入口
├── requirements.txt              # Python 依赖清单
├── README.md                     # 项目说明文档
├── assets/                       # 静态资源
│   └── icon.png                  # 应用图标
└── cable2feko/                   # 核心源码包
    ├── __init__.py               # 应用元信息与版本号
    ├── core/                     # 核心算法（与 UI 解耦）
    │   ├── parser.py             # DXF / STEP 几何读取与曲线采样
    │   ├── topology.py           # 图论拓扑拼接与分支拆分
    │   └── exporter.py           # 降采样抽稀、单位换算与 ASCII 导出
    ├── workers/                  # 后台工作线程
    │   └── parse_worker.py       # 异步解析线程 (QThread)
    ├── ui/                       # PyQt5 界面层
    │   ├── main_window.py        # 主窗口与 3D 视图交互
    │   ├── about_dialog.py       # 关于对话框
    │   └── styles.py             # QSS 样式与字体配置
    └── utils/                    # 通用工具
        └── paths.py              # 资源路径解析（兼容开发 / Nuitka / PyInstaller）
```

## 系统要求

- **可执行程序（EXE）**：仅支持 **Windows 10 / Windows 11 (64-bit)**（因底层采用 Python 3.10+ 与新版 CadQuery / OpenCASCADE 运行时，不支持 Windows 7）。
- **源码运行**：Python 3.10+（Windows / Linux / macOS 均可按依赖安装运行）。

## 快速开始

### 方式一：直接下载可执行程序（推荐）

前往右侧 [Releases](../../releases) 页面下载最新版本的 `Cable2FEKO.exe`，双击即可运行（无需安装 Python 环境）。

### 方式二：从源码运行

#### 1. 安装依赖

```bash
pip install -r requirements.txt
```

#### 2. 运行程序

```bash
python main.py
```

## 使用流程

1. 点击 **导入 CAD 模型 (DXF/STP)** 加载三维线缆模型。
2. 在左侧分支列表中点击条目，在右侧 3D 视图中核对各分支路径与起止点。
3. 如需精简点数，拖动 **节点抽稀保留** 滑块（可勾选展示采样点进行直观对比）。
4. 选择源文件与导出目标单位（`mm / cm / m`）及分隔符（FEKO 默认 `Tab`）。
5. 点击 **批量导出独立 TXT 文件**，在 CADFEKO 中导入生成的坐标点阵构建线缆路径。

## Author

Developed by **ALiang**
