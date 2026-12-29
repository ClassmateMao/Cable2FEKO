"""Inspect Cable2FEKO parser/topology/exporter results on all test samples.

Usage:
    D:\\Conda\\envs\\DXFtool\\python.exe tests/verify_samples.py
"""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from cable2feko.core.exporter import downsample_branches
from cable2feko.core.parser import parse_cad_file, parse_dxf_records
from cable2feko.core.topology import build_topology, calc_branch_length

DXF_DIR = os.path.join(ROOT_DIR, "tests", "samples", "dxf")
STEP_DIR = os.path.join(ROOT_DIR, "tests", "samples", "step")


def report_case(name: str, path: str, expected: str, detail_fn, layers=None) -> None:
    print(f"\n=== {name} ({os.path.basename(path)}) ===")
    print(f"Expected : {expected}")
    raw = parse_cad_file(path, layers=layers)
    branches = build_topology(raw)
    print(f"Raw edges: {len(raw)} | Extracted branches: {len(branches)}")
    for i, b in enumerate(branches, 1):
        print(
            f"  Branch {i}: pts={len(b):3d}, len={calc_branch_length(b):.4f}, "
            f"start=({b[0][0]:.4f},{b[0][1]:.4f},{b[0][2]:.4f}), "
            f"end=({b[-1][0]:.4f},{b[-1][1]:.4f},{b[-1][2]:.4f})"
        )
    detail_fn(raw, branches)


def main() -> None:
    report_case(
        "DXF-01 Missing Entities & Bulge",
        os.path.join(DXF_DIR, "01_missing_entities.dxf"),
        "6 entities (LINE, ARC, CIRCLE, ELLIPSE, semicircle bulge len~78.54, INSERT block LINE)",
        lambda raw, br: print(
            f"Check: branches={len(br)}/6, lengths={[round(calc_branch_length(b), 2) for b in br]}"
        ),
    )

    def check_dxf02(raw, br):
        spline_edges = [e for e in raw if e[0][1] > 3.5]
        max_y_dev = (
            max(abs(p[1] - 4.0) for e in spline_edges for p in e) if spline_edges else 0.0
        )
        print(
            f"Check: branches={len(br)}/6; spline pts={len(spline_edges[0]) if spline_edges else 0}, "
            f"max Y dev={max_y_dev:.4f} m (true amplitude ~0.008 m)"
        )

    report_case(
        "DXF-02 Meter-Scale Tolerance",
        os.path.join(DXF_DIR, "02_meter_scale_tolerance.dxf"),
        "6 separate branches (3 parallel @0.05m + 2 split @4mm gap + 1 wavy spline)",
        check_dxf02,
    )

    dxf03_path = os.path.join(DXF_DIR, "03_mm_gap_crossing_layers.dxf")
    _, dxf03_layers = parse_dxf_records(dxf03_path)
    report_case(
        "DXF-03 mm Gap, X-Crossing & Layer Filter (CABLE only)",
        dxf03_path,
        "3 cable branches (1 bridged 200mm cable + 2 crossing cables), 0 FRAME lines",
        lambda raw, br: print(
            f"Check: detected layers={dxf03_layers}; filtered(CABLE) branches={len(br)}/3"
        ),
        layers=["CABLE"],
    )

    def check_dxf04(raw, br):
        if not br:
            return
        orig = br[0]
        ds = downsample_branches(br, 10)[0]
        orig_max_x = max(p[0] for p in orig)
        ds_max_x = max(p[0] for p in ds)
        bend_pts_ds = sum(1 for p in ds if p[0] > 499.9)
        straight_pts_ds = len(ds) - bend_pts_ds
        print(
            f"Check (10% RDP downsample): orig={len(orig)} -> ds={len(ds)}; "
            f"straight={straight_pts_ds} pts, bend={bend_pts_ds} pts "
            f"(orig max X={orig_max_x:.2f} vs ds max X={ds_max_x:.2f})"
        )

    report_case(
        "DXF-04 RDP Downsample Preserves Tight Bend",
        os.path.join(DXF_DIR, "04_uniform_downsample_curve.dxf"),
        "Keep tight R=10mm U-turn faithful while discarding collinear straight points",
        check_dxf04,
    )

    report_case(
        "DXF-05 Rounding Bucket Boundary (0.0049 vs 0.0051)",
        os.path.join(DXF_DIR, "05_rounding_boundary.dxf"),
        "1 continuous cable (gap is only 0.0002)",
        lambda raw, br: print(f"Check: branches={len(br)}/1"),
    )

    report_case(
        "STEP-01 Meter-Scale 3D Harness",
        os.path.join(STEP_DIR, "01_meter_scale_harness.stp"),
        "5 separate 3D branches (3 parallel @0.05m + 2 disconnected @0.004m gap), 2 pts per line",
        lambda raw, br: print(
            f"Check: branches={len(br)}/5, raw pts per line={[len(e) for e in raw]}"
        ),
    )

    def check_step02(raw, br):
        helix_pts = [len(b) for b in br if calc_branch_length(b) > 500]
        print(f"Check: branches={len(br)}/5, 10-turn helix pts={helix_pts}")

    report_case(
        "STEP-02 3D Crossing, Loops & 10-Turn Helix",
        os.path.join(STEP_DIR, "02_crossing_loop_helix.stp"),
        "5 branches (2 crossing + 1 circle + 1 ellipse + 1 smooth 10-turn helix)",
        check_step02,
    )

    report_case(
        "STEP-03 Long Aspect Ratio & Short Branches",
        os.path.join(STEP_DIR, "03_aspect_ratio_and_short_branch.stp"),
        "5 raw edges & 3 branches (1010mm trunk + 8mm stub + 0.5mm lead)",
        lambda raw, br: print(f"Check: raw={len(raw)}/5, branches={len(br)}/3"),
    )


if __name__ == "__main__":
    main()
