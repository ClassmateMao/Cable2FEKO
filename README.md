# Cable2FEKO

[![CI](https://github.com/ClassmateMao/Cable2FEKO/actions/workflows/ci.yml/badge.svg)](https://github.com/ClassmateMao/Cable2FEKO/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/ClassmateMao/Cable2FEKO)](https://github.com/ClassmateMao/Cable2FEKO/releases)

面向 **FEKO** 电磁仿真前处理的轻量化三维线缆路径提取工具，支持从 CAD（`DXF` / `STEP`）模型自动重建线缆拓扑分支并导出为 FEKO 可直接导入的 ASCII 坐标点阵文件。

## v1.2 更新亮点

- **一键导出 CADFEKO `.lua` 脚本**：基于本机 FEKO 2022.2 API 实测验证，支持 `CablePath`（默认）/ `Polyline` / 两者同时创建，直接追加到当前已打开的 `.cfx` 工程，顶部自带可调 `OFFSET_X/Y/Z` 与 `EXTRA_SCALE`。
- **可选坐标偏移与轴向对齐**：新增 `ΔX/ΔY/ΔZ` 平移与绕 `X` 轴旋转 `±90° / 180°`（适配 `Y-Up ↔ Z-Up`），实时同步 3D 预览及导出结果。
- **启动体验升级**：新增秒开启动画面与动态加载进度条，并同时提供**绿色解压版（`.zip`）**与**带缓存加速的单文件版（`.exe`）**。
- **界面与版权打磨**：重构「关于」弹窗与作者仓库直达超链接，更新版权声明为 `© 2025–2026 ALiang`。

## v1.1 更新亮点

- **迁移至 PySide6 (Qt 6)**：原生支持 Win11 高分屏缩放与更稳定的打包环境，移除冗余 `matplotlib` 依赖。
- **交互式 3D CAD 视口 + ViewCube**：支持光标锚点缩放、平移、无万向锁旋转、双击中键全图适配、六面视图快捷切换及正交/透视投影，操作期间严格保持相机视角与 1:1:1 物理等比。
- **无量纲自适应容差与几何去重**：基于模型包围盒与空间网格并查集重构拓扑，消除单位依赖与四舍五入跨桶断裂；采用双向弧长采样比对精准去重，避免误删平行线或交叉线。
- **完整 DXF 实体与图层过滤**：支持 `LINE`、`LWPOLYLINE`（含 `bulge` 圆弧段）、`POLYLINE`、`ARC`、`CIRCLE`、`ELLIPSE`、`SPLINE` 及递归 `INSERT` 块引用；支持按图层勾选即时重建拓扑。
- **3D RDP 曲率抽稀**：按垂距误差层级优先剔除共线直线点，完整保留急弯几何与首尾端点。
- **自动单位检测与分支管理**：自动读取 DXF `$INSUNITS` 与 STEP `LENGTH_UNIT`（妥善处理 OpenCASCADE 内核归一化为 `mm`）；支持拖拽打开、分支勾选导出、重命名、反转方向、删除/恢复。
- **GitHub Actions CI/CD**：推送代码自动运行单元测试与 UI 冒烟检查；推送 `v*` 标签自动在云端编译并发布 `Cable2FEKO.exe` 到 Releases。

## 核心功能一览

- **多格式 CAD 解析**：支持 `.dxf` 与 `.stp / .step`，直线仅保留 2 端点，曲线采用弦高误差自适应细分。
- **图论拓扑分支拆分**：自动识别端点与分叉点，默认保留全部真实短支线/引线，并支持手动调整吸附容差与碎片过滤比例。
- **3D 视口快捷操作**：
  - `左键拖动` / `Shift + 中键拖动`：旋转视角
  - `中键拖动` / `右键拖动`：平移视图
  - `鼠标滚轮`：以光标为锚点平滑缩放
  - `双击中键` / `F`：全图适配
  - `Home` / `H`：恢复等轴测并全图适配
  - `1 / 2 / 3 / 4 / 7 / 8 / 0`：快速切换前/后/右/左/顶/底/等轴视图
  - `5`：切换正交 / 透视投影
  - 拖拽 `.dxf` / `.stp` / `.step` 文件至窗口即可直接打开
- **FEKO 适配导出**：
  - **CADFEKO Lua 脚本（`.lua`，推荐，已在 FEKO 2022.2 实测验证）**：支持一键生成 `CablePath`（原生线束路径，默认）/ `Polyline`（几何折线）/ 两者同时创建；直接追加至当前已打开的 `.cfx` 工程（若无打开工程则自动兜底新建），顶部自带可调 `OFFSET_X/Y/Z` 与 `EXTRA_SCALE` 变量。
  - **ASCII 点阵（`.txt`）**：支持 `mm / cm / m` 单位换算与 `Tab`（FEKO 默认）/ 逗号 / 空格分隔。
  - **可选坐标偏移与轴向旋转**：支持 `ΔX / ΔY / ΔZ` 平移与绕 `X` 轴旋转 `±90° / 180°`（适配 `Y-Up ↔ Z-Up`），实时同步 3D 预览及导出结果。

## 坐标对齐最佳实践（避免“形状对、位置错”）

1. **同一装配体全局坐标系导出**：在 CAD 软件中建议将壳体（STEP）与线缆路径（STEP/DXF）置于同一装配体全局坐标系下导出，导入 CADFEKO 后位置严格重合。
2. **注意 `Y-Up` 与 `Z-Up` 差异**：若其他 CAD 导出的线缆相对 FEKO 壳体躺倒 90°，可在「参数与视图 → 坐标偏移与对齐」中切换 **绕 X 轴旋转 ±90°**。
3. **优先使用“追加到当前工程”**：在 CADFEKO 中先打开已包含壳体几何的 `.cfx`，再运行导出的 `.lua` 脚本即可直接落位；如需微调偏移，也可以直接修改 `.lua` 顶部的 `OFFSET_X/Y/Z`。

## 系统要求

- **可执行程序（EXE）**：仅支持 **Windows 10 / Windows 11 (64-bit)**（因底层采用 Python 3.10+ 与新版 CadQuery / OpenCASCADE 运行时，不支持 Windows 7）。
- **源码运行**：Python 3.10+。

## 快速开始

### 方式一：下载可执行程序（推荐）

前往 [Releases](https://github.com/ClassmateMao/Cable2FEKO/releases) 页面下载最新版本的 `Cable2FEKO.exe`，双击即可运行（无需安装 Python 环境）。

### 方式二：从源码运行

```bash
pip install -r requirements.txt
python main.py
```

## 运行测试

```bash
python tests/test_core.py
```

`tests/samples/` 提供了 8 个覆盖 DXF 缺失实体、米制容差、缝隙跨桶、十字交叉、RDP 抽稀、3D 螺旋线与短支线场景的测试模型。

## 项目结构

```text
.
├── main.py                       # 应用入口
├── requirements.txt              # 运行依赖清单
├── LICENSE                       # Apache-2.0 开源协议
├── NOTICE                        # 版权与第三方依赖声明
├── README.md                     # 项目说明文档
├── .github/workflows/            # GitHub Actions CI/CD 工作流
│   ├── ci.yml                    # 自动测试与 UI 冒烟检查
│   └── release.yml               # 打标签自动编译 EXE 并发布 Release
├── assets/                       # 静态资源（应用图标与矢量箭头）
├── tests/                        # 单元测试与 DXF/STEP 复现样本
└── cable2feko/                   # 核心源码包
    ├── __init__.py               # 应用元信息与版本号
    ├── core/                     # 核心算法（与 UI 解耦）
    │   ├── parser.py             # DXF / STEP 解析、曲线细分与单位检测
    │   ├── topology.py           # 无量纲空间并查集拓扑拆分与几何去重
    │   └── exporter.py           # 3D RDP 抽稀、单位换算与 ASCII 导出
    ├── workers/                  # 后台异步解析线程 (QThread)
    ├── ui/                       # PySide6 (Qt 6) 界面层
    │   ├── main_window.py        # 主窗口与分支管理交互
    │   ├── viewport3d.py         # 交互式 3D CAD 视口与 ViewCube
    │   ├── about_dialog.py       # 关于对话框
    │   └── styles.py             # 现代 Qt 6 QSS 样式表
    └── utils/                    # 通用工具（资源路径解析）
```

## License

本项目采用 [Apache License 2.0](LICENSE) 协议开源。详见 [NOTICE](NOTICE)。

Developed by **ALiang**
