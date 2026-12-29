"""Automated verification tests for Cable2FEKO core modules and sample models.

Run with:
    D:\\Conda\\envs\\DXFtool\\python.exe tests/test_core.py
"""

import math
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from cable2feko.core import (
    build_topology,
    calc_branch_length,
    detect_cad_unit,
    downsample_branches,
    export_feko_lua,
    parse_cad_file,
    parse_dxf_records,
    rdp_simplify,
    sanitize_feko_label,
    transform_branches,
)

DXF_DIR = os.path.join(ROOT_DIR, "tests", "samples", "dxf")
STEP_DIR = os.path.join(ROOT_DIR, "tests", "samples", "step")


def test_dxf_01_entities_and_bulge() -> None:
    path = os.path.join(DXF_DIR, "01_missing_entities.dxf")
    records, layers = parse_dxf_records(path)
    assert len(records) == 6, f"expected 6 records, got {len(records)}"
    assert set(layers) == {
        "CABLE_LINE",
        "CABLE_ARC",
        "CABLE_CIRCLE",
        "CABLE_ELLIPSE",
        "CABLE_BULGE",
        "CABLE_BLOCK",
    }
    bulge_edges = [r.points for r in records if r.layer == "CABLE_BULGE"]
    assert len(bulge_edges) == 1
    assert abs(calc_branch_length(bulge_edges[0]) - math.pi * 25.0) < 0.2

    branches = build_topology([r.points for r in records])
    assert len(branches) == 6


def test_dxf_02_meter_scale_tolerance() -> None:
    path = os.path.join(DXF_DIR, "02_meter_scale_tolerance.dxf")
    raw = parse_cad_file(path)
    branches = build_topology(raw)
    assert len(branches) == 6, f"expected 6 branches, got {len(branches)}"

    spline_edges = [e for e in raw if e[0][1] > 3.5]
    assert len(spline_edges) == 1
    assert len(spline_edges[0]) <= 64, f"spline over-sampled: {len(spline_edges[0])} pts"
    max_dev = max(abs(p[1] - 4.0) for p in spline_edges[0])
    assert abs(max_dev - 0.008) < 0.002


def test_dxf_03_gap_crossing_and_layer_filter() -> None:
    path = os.path.join(DXF_DIR, "03_mm_gap_crossing_layers.dxf")
    records, layers = parse_dxf_records(path)
    assert layers == ["CABLE", "FRAME"]

    # With layer filter = ["CABLE"], FRAME is completely excluded.
    cable_edges = [r.points for r in records if r.layer == "CABLE"]
    branches = build_topology(cable_edges)
    assert len(branches) == 3, f"expected 3 cable branches, got {len(branches)}"
    lengths = sorted(round(calc_branch_length(b), 2) for b in branches)
    assert lengths == [141.42, 141.42, 200.0]


def test_dxf_04_rdp_downsampling() -> None:
    path = os.path.join(DXF_DIR, "04_uniform_downsample_curve.dxf")
    branches = build_topology(parse_cad_file(path))
    assert len(branches) == 1
    orig = branches[0]
    ds = downsample_branches(branches, 10)[0]
    assert len(ds) == 22
    assert ds[0] == orig[0] and ds[-1] == orig[-1]
    assert abs(max(p[0] for p in ds) - 510.0) < 0.01

    # Direct epsilon-based RDP collapses straight collinear points cleanly.
    straight = [(float(i), 0.0, 0.0) for i in range(100)]
    assert rdp_simplify(straight, 0.01) == [(0.0, 0.0, 0.0), (99.0, 0.0, 0.0)]


def test_dxf_05_rounding_boundary() -> None:
    path = os.path.join(DXF_DIR, "05_rounding_boundary.dxf")
    branches = build_topology(parse_cad_file(path))
    assert len(branches) == 1
    assert abs(calc_branch_length(branches[0]) - 20.0) < 1e-3


def test_step_01_meter_scale_harness() -> None:
    path = os.path.join(STEP_DIR, "01_meter_scale_harness.stp")
    raw = parse_cad_file(path)
    assert all(len(e) == 2 for e in raw), f"straight lines over-sampled: {[len(e) for e in raw]}"
    branches = build_topology(raw)
    assert len(branches) == 5


def test_step_02_crossing_loop_helix() -> None:
    path = os.path.join(STEP_DIR, "02_crossing_loop_helix.stp")
    branches = build_topology(parse_cad_file(path))
    assert len(branches) == 5
    helix = max(branches, key=calc_branch_length)
    assert len(helix) >= 300, f"helix resolution too low: {len(helix)} pts"


def test_step_03_short_branches_preserved() -> None:
    path = os.path.join(STEP_DIR, "03_aspect_ratio_and_short_branch.stp")
    raw = parse_cad_file(path)
    assert len(raw) == 5
    branches = build_topology(raw)
    assert len(branches) == 3
    lengths = sorted(round(calc_branch_length(b), 2) for b in branches)
    assert lengths == [0.5, 8.0, 1010.0]

    # When user opts in to 1% short-fragment filter, 8mm and 0.5mm are filtered out.
    filtered = build_topology(raw, min_branch_ratio=0.01)
    assert len(filtered) == 1


def test_true_duplicate_dedup() -> None:
    # Overlapping identical lines (one reversed) should collapse to 1 branch.
    edges = [
        [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0)],
        [(100.0, 0.0, 0.0), (0.0, 0.0, 0.0)],
    ]
    branches = build_topology(edges)
    assert len(branches) == 1


def test_unit_detection() -> None:
    import tempfile
    import ezdxf

    # STEP declared mm
    u, note = detect_cad_unit(os.path.join(STEP_DIR, "01_meter_scale_harness.stp"))
    assert u == "mm" and "mm" in note

    # STEP declared m (OpenCASCADE normalizes coordinates to mm -> effective unit is mm)
    with open(os.path.join(STEP_DIR, "01_meter_scale_harness.stp"), "r", encoding="utf-8") as f:
        txt_m = f.read().replace("SI_UNIT(.MILLI.,.METRE.)", "SI_UNIT($,.METRE.)")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".stp", delete=False, encoding="utf-8") as tmp:
        tmp.write(txt_m)
        tmp_step = tmp.name
    try:
        u_m, note_m = detect_cad_unit(tmp_step)
        assert u_m == "mm" and "m" in note_m and "自动转为 mm" in note_m
    finally:
        os.remove(tmp_step)

    # DXF $INSUNITS = 6 (m) and 0 (unitless)
    for code, expected in [(6, "m"), (5, "cm"), (4, "mm"), (0, None)]:
        doc = ezdxf.new("R2010")
        doc.header["$INSUNITS"] = code
        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tmp:
            tmp_dxf = tmp.name
        try:
            doc.saveas(tmp_dxf)
            du, _ = detect_cad_unit(tmp_dxf)
            assert du == expected, f"INSUNITS={code}: expected {expected}, got {du}"
        finally:
            os.remove(tmp_dxf)


def test_transform_and_lua_export() -> None:
    import tempfile

    # 90 deg rotation around X converts Y-Up (0, 10, 0) -> Z-Up (0, 0, 10)
    raw = [[(1.0, 10.0, 0.0), (1.0, 20.0, 5.0)]]
    t_pts = transform_branches(raw, scale=2.0, rot_x_deg=90, offset=(10.0, 20.0, 30.0))
    assert t_pts[0][0] == (12.0, 20.0, 50.0)
    assert t_pts[0][1] == (12.0, 10.0, 70.0)

    # Label sanitization
    assert sanitize_feko_label("Main Trunk #1", "Branch_1") == "Main_Trunk_1"
    assert sanitize_feko_label("分支 1", "Branch_1") == "B_1"
    assert sanitize_feko_label("纯中文", "Branch_2") == "Branch_2"

    # Lua script generation
    branches = [
        [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0)],
        [(0.0, 10.0, 0.0), (100.0, 10.0, 0.0), (0.0, 10.0, 0.0)],
    ]
    with tempfile.NamedTemporaryFile(suffix=".lua", delete=False) as tmp:
        tmp_lua = tmp.name
    try:
        export_feko_lua(
            branches,
            tmp_lua,
            unit="cm",
            branch_names=["Main Trunk", "Main Trunk"],
            mode="cable_path",
            offset=(1.5, -2.0, 3.0),
        )
        with open(tmp_lua, "r", encoding="utf-8") as f:
            lua = f.read()
        assert 'local MODE = "cable_path"' in lua
        assert "CREATE_NEW_PROJECT" not in lua
        assert "local project = app.Project" in lua
        assert "cf.Enums.ModelUnitEnum.Centimetres" in lua
        assert "local OFFSET_X = 1.500000" in lua
        assert 'label = "Main_Trunk"' in lua
        assert 'label = "Main_Trunk_2"' in lua
        assert ".X" not in lua and ".Y" not in lua and ".Z" not in lua
        assert "cf.Point(p[1], p[2], p[3])" in lua
    finally:
        os.remove(tmp_lua)


def main() -> None:
    tests = [
        test_dxf_01_entities_and_bulge,
        test_dxf_02_meter_scale_tolerance,
        test_dxf_03_gap_crossing_and_layer_filter,
        test_dxf_04_rdp_downsampling,
        test_dxf_05_rounding_boundary,
        test_step_01_meter_scale_harness,
        test_step_02_crossing_loop_helix,
        test_step_03_short_branches_preserved,
        test_true_duplicate_dedup,
        test_unit_detection,
        test_transform_and_lua_export,
    ]
    for fn in tests:
        fn()
        print(f"PASS: {fn.__name__}")
    print(f"\nALL {len(tests)} TESTS PASSED.")


if __name__ == "__main__":
    main()
