# Cable2FEKO

[![CI](https://github.com/ClassmateMao/Cable2FEKO/actions/workflows/ci.yml/badge.svg)](https://github.com/ClassmateMao/Cable2FEKO/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/ClassmateMao/Cable2FEKO)](https://github.com/ClassmateMao/Cable2FEKO/releases)

面向 **FEKO** 电磁仿真前处理的轻量化三维线缆路径提取工具，支持从 CAD（`DXF` / `STEP`）模型自动重建线缆拓扑分支并导出为 FEKO 可直接导入的 ASCII 坐标点阵文件。

## v1.1 更新亮点

- **迁移至 PySide6 (Qt 6)**：原生支持 Win11 高分屏缩放与更稳定的打包环境，移除冗余 `matplotlib` 依赖。
- **Fusion 360 风格 3D 视口 + 交互式 ViewCube**：支持光标锚点缩放、平移、无万向锁旋转、双击中键全图适配、六面视图快捷切换及正交/透视投影，操作期间严格保持相机视角与 1:1:1 物理等比。
- **无量纲自适应容差与几何去重**：基于模型包围盒与空间网格并查集重构拓扑，消除单位依赖与四舍五入跨桶断裂；采用双向弧长采样比对精准去重，避免误删平行线或交叉线。
- **完整 DXF 实体与图层过滤**：支持 `LINE`、`LWPOLYLINE`（含 `bulge` 圆弧段）、`POLYLINE`、`ARC`、`CIRCLE`、`ELLIPSE`、`SPLINE` 及递归 `INSERT` 块引用；支持按图层勾选即时重建拓扑。
- **3D RDP 曲率抽稀**：按垂距误差层级优先剔除共线直线点，完整保留急弯几何与首尾端点。
- **自动单位检测与分支管理**：自动读取 DXF `$INSUNITS` 与 STEP `LENGTH_UNIT`（妥善处理 OpenCASCADE 内核归一化为 `mm`）；支持拖拽打开、分支勾选导出、重命名、反转方向、删除/恢复。
- **GitHub Actions CI/CD**：推送代码自动运行单元测试与 UI 冒烟检查；推送 `v*` 标签自动在云端编译并发布 `Cable2FEKO.exe` 到 Releases。

## 核心功能一览

- **多格式 CAD 解析**：支持 `.dxf` 与 `.stp / .step`，直线仅保留 2 端点，曲线采用弦高误差自适应细分。
- **图论拓扑分支拆分**：自动识别端点与分叉点，默认保留全部真实短支线/引线，并支持手动调整吸附容差与碎片过滤比例。
- **Fusion 360 交互体验**：
  - `左键拖动` / `Shift + 中键拖动`：旋转视角
  - `中键拖动` / `右键拖动`：平移视图
  - `鼠标滚轮`：以光标为锚点平滑缩放
  - `双击中键` / `F`：全图适配
  - `Home` / `H`：恢复等轴测并全图适配
  - `1 / 2 / 3 / 4 / 7 / 8 / 0`：快速切换前/后/右/左/顶/底/等轴视图
  - `5`：切换正交 / 透视投影
  - 拖拽 `.dxf` / `.stp` / `.step` 文件至窗口即可直接打开
- **FEKO 适配导出**：支持 `mm / cm / m` 单位动态换算，支持 `Tab`（FEKO 默认）/ 逗号 / 空格分隔，仅导出勾选分支，导出后可一键打开输出目录。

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
    │   ├── viewport3d.py         # Fusion 360 风格 3D 视口与 ViewCube
    │   ├── about_dialog.py       # 关于对话框
    │   └── styles.py             # 现代 Qt 6 QSS 样式表
    └── utils/                    # 通用工具（资源路径解析）
```

## 自动化发版流程

每次需要发布新版本时，只需更新版本号、提交代码并推送 `v*` 标签，GitHub Actions 会自动在云端完成测试、Nuitka 编译与 Release 上传：

```bash
git tag -a v1.1 -m "Cable2FEKO v1.1"
git push origin main
git push origin v1.1
```

## License

本项目采用 [Apache License 2.0](LICENSE) 协议开源。详见 [NOTICE](NOTICE)。

Developed by **ALiang**
