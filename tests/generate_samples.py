"""Generate DXF and STEP test samples that reproduce known Cable2FEKO v1.0 bugs.

Run with the project Conda environment:
    D:\\Conda\\envs\\DXFtool\\python.exe tests/generate_samples.py
"""

import math
import os

import cadquery as cq
import ezdxf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DXF_DIR = os.path.join(BASE_DIR, "samples", "dxf")
STEP_DIR = os.path.join(BASE_DIR, "samples", "step")


def ensure_dirs() -> None:
    os.makedirs(DXF_DIR, exist_ok=True)
    os.makedirs(STEP_DIR, exist_ok=True)


# ============================================================
# DXF Test Samples
# ============================================================
def gen_dxf_01_missing_entities() -> str:
    """Reproduces missing ARC / CIRCLE / ELLIPSE / INSERT & LWPOLYLINE bulge bugs."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # 1) Plain LINE (baseline - SHOULD be extracted)
    msp.add_line((0, 0, 0), (100, 0, 0), dxfattribs={"layer": "CABLE_LINE"})

    # 2) ARC (SHOULD be extracted, currently IGNORED)
    msp.add_arc(
        center=(50, 30, 0),
        radius=25,
        start_angle=0,
        end_angle=180,
        dxfattribs={"layer": "CABLE_ARC"},
    )

    # 3) CIRCLE (SHOULD be extracted, currently IGNORED)
    msp.add_circle(
        center=(140, 30, 0),
        radius=20,
        dxfattribs={"layer": "CABLE_CIRCLE"},
    )

    # 4) ELLIPSE (SHOULD be extracted, currently IGNORED)
    msp.add_ellipse(
        center=(210, 30, 0),
        major_axis=(25, 0, 0),
        ratio=0.5,
        dxfattribs={"layer": "CABLE_ELLIPSE"},
    )

    # 5) LWPOLYLINE with bulge=1.0 (semicircle arc of length pi*25 ≈ 78.54 mm)
    #    Current code drops bulge and reads only vertices -> straight line of length 50.00 mm!
    msp.add_lwpolyline(
        [(0, 80, 1.0), (50, 80, 0.0)],
        format="xyb",
        dxfattribs={"layer": "CABLE_BULGE"},
    )

    # 6) INSERT block reference containing a LINE (currently IGNORED)
    blk = doc.blocks.new(name="CABLE_BLOCK")
    blk.add_line((0, 0, 0), (80, 0, 0))
    msp.add_blockref("CABLE_BLOCK", (100, 80, 0), dxfattribs={"layer": "CABLE_BLOCK"})

    path = os.path.join(DXF_DIR, "01_missing_entities.dxf")
    doc.saveas(path)
    return path


def gen_dxf_02_meter_scale_tolerance() -> str:
    """Reproduces hardcoded round(2), mid_pt < 1.0 dedup, and SPLINE distance=0.01 in meter units."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # 1) Three parallel independent cables in meters (length 0.8 m, spaced 0.05 m apart).
    #    Midpoint distances are 0.05 m and 0.10 m — all < 1.0!
    #    Current code wrongly deletes 2 of the 3 cables as "duplicates".
    msp.add_line((0.0, 0.00, 0.0), (0.8, 0.00, 0.0), dxfattribs={"layer": "PARALLEL"})
    msp.add_line((0.0, 0.05, 0.0), (0.8, 0.05, 0.0), dxfattribs={"layer": "PARALLEL"})
    msp.add_line((0.0, 0.10, 0.0), (0.8, 0.10, 0.0), dxfattribs={"layer": "PARALLEL"})

    # 2) Two separate collinear cables separated by a 4 mm (0.004 m) gap,
    #    placed far away in Y so midpoint dedup does not hide this bug.
    #    round(0.400, 2) == round(0.404, 2) == 0.40 -> WRONGLY welded into 1 continuous cable!
    msp.add_line((0.0, 2.0, 0.0), (0.400, 2.0, 0.0), dxfattribs={"layer": "FALSE_MERGE"})
    msp.add_line((0.404, 2.0, 0.0), (0.800, 2.0, 0.0), dxfattribs={"layer": "FALSE_MERGE"})

    # 3) Subtle meter-scale SPLINE (0.5 m long, amplitude 0.008 m = 8 mm).
    #    Hardcoded flattening(distance=0.01) > curve amplitude (0.008) -> flattened to almost a straight line!
    fit_pts = [
        (0.0, 4.000, 0.0),
        (0.125, 4.008, 0.0),
        (0.250, 4.000, 0.0),
        (0.375, 3.992, 0.0),
        (0.500, 4.000, 0.0),
    ]
    msp.add_spline(fit_pts, dxfattribs={"layer": "SMALL_SPLINE"})

    path = os.path.join(DXF_DIR, "02_meter_scale_tolerance.dxf")
    doc.saveas(path)
    return path


def gen_dxf_03_mm_gap_crossing_layers() -> str:
    """Reproduces 0.02 mm gap break, X-crossing midpoint dedup deletion, and layer pollution."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # 1) Collinear cable with a tiny 0.02 mm CAD export gap.
    #    round(100.00, 2) != round(100.02, 2) -> broken into 2 branches instead of 1!
    msp.add_line((0.0, 0.0, 0.0), (100.0, 0.0, 0.0), dxfattribs={"layer": "CABLE"})
    msp.add_line((100.02, 0.0, 0.0), (200.0, 0.0, 0.0), dxfattribs={"layer": "CABLE"})

    # 2) Two crossing (X-shaped) 3-point cables sharing the exact same middle vertex (50, 150, 0).
    #    Note: for 2-pt LINEs, b[len(b)//2] actually picks the END vertex b[1] instead of the midpoint!
    #    With 3 points, b[len(b)//2] is (50, 150, 0) for both -> distance 0.0 < 1.0 -> 1 cable silently deleted!
    msp.add_lwpolyline([(0.0, 100.0), (50.0, 150.0), (100.0, 200.0)], dxfattribs={"layer": "CABLE"})
    msp.add_lwpolyline([(0.0, 200.0), (50.0, 150.0), (100.0, 100.0)], dxfattribs={"layer": "CABLE"})

    # 3) Drawing border / frame rectangle on a non-cable layer "FRAME".
    #    No layer filtering -> frame edges get extracted as cable branches!
    msp.add_lwpolyline(
        [(-50, -50), (250, -50), (250, 250), (-50, 250), (-50, -50)],
        dxfattribs={"layer": "FRAME"},
    )

    path = os.path.join(DXF_DIR, "03_mm_gap_crossing_layers.dxf")
    doc.saveas(path)
    return path


def gen_dxf_04_uniform_downsample_curve() -> str:
    """Reproduces uniform-index downsampling losing a tight bend while keeping collinear straight points."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    pts = []
    # Long straight segment (500 mm) with 100 collinear points
    for i in range(100):
        pts.append((i * 5.0, 0.0, 0.0))

    # Tight U-turn / sharp bend (radius 10 mm) with only 20 points
    cx, cy, r = 500.0, 10.0, 10.0
    for i in range(1, 21):
        theta = -math.pi / 2 + (math.pi * i / 20.0)
        pts.append((cx + r * math.cos(theta), cy + r * math.sin(theta), 0.0))

    # Second long straight segment (500 mm) with 100 collinear points
    for i in range(1, 101):
        pts.append((500.0 - i * 5.0, 20.0, 0.0))

    msp.add_polyline3d(pts, dxfattribs={"layer": "BEND_TEST"})

    path = os.path.join(DXF_DIR, "04_uniform_downsample_curve.dxf")
    doc.saveas(path)
    return path


def gen_dxf_05_rounding_boundary() -> str:
    """Reproduces bucket-boundary crack where even a 0.0002 gap (0.0049 vs 0.0051) breaks a cable."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # round(10.0049, 2) == 10.00, round(10.0051, 2) == 10.01 -> gap of ONLY 0.0002 splits the cable!
    msp.add_line((0.0, 0.0, 0.0), (10.0049, 0.0, 0.0), dxfattribs={"layer": "BOUNDARY"})
    msp.add_line((10.0051, 0.0, 0.0), (20.0, 0.0, 0.0), dxfattribs={"layer": "BOUNDARY"})

    path = os.path.join(DXF_DIR, "05_rounding_boundary.dxf")
    doc.saveas(path)
    return path


# ============================================================
# STEP Test Samples (via CadQuery)
# ============================================================
def _export_edges_to_step(edges, filename: str) -> str:
    compound = cq.Compound.makeCompound(edges)
    path = os.path.join(STEP_DIR, filename)
    cq.exporters.export(compound, path, exportType="STEP")
    return path


def gen_step_01_meter_scale_harness() -> str:
    """Reproduces mid_pt < 1.0 deletion & round(2) false merge in a 3D meter-scale harness."""
    edges = [
        # 3 parallel 3D cables (0.5 m long, spaced 0.05 m apart -> midpoints < 1.0 m)
        cq.Edge.makeLine((0.0, 0.00, 0.00), (0.5, 0.00, 0.00)),
        cq.Edge.makeLine((0.0, 0.05, 0.00), (0.5, 0.05, 0.05)),
        cq.Edge.makeLine((0.0, 0.10, 0.00), (0.5, 0.10, 0.10)),
        # 2 disconnected cables separated by 0.004 m (4 mm) gap, far away in Y
        cq.Edge.makeLine((0.0, 2.0, 0.0), (0.400, 2.0, 0.0)),
        cq.Edge.makeLine((0.404, 2.0, 0.0), (0.800, 2.0, 0.0)),
    ]
    return _export_edges_to_step(edges, "01_meter_scale_harness.stp")


def gen_step_02_crossing_loop_helix() -> str:
    """Reproduces 3D crossing midpoint deletion, closed circle/ellipse loops, and tight helix sampling."""
    edges = [
        # Two 3D crossing lines with exact same midpoint (50, 50, 50)
        cq.Edge.makeLine((0, 0, 0), (100, 100, 100)),
        cq.Edge.makeLine((0, 100, 0), (100, 0, 100)),
        # Closed 3D circle loop (no degree!=2 breakpoints, start==end)
        cq.Edge.makeCircle(radius=25.0, pnt=cq.Vector(200, 50, 50), dir=cq.Vector(0, 0, 1)),
        # Closed 3D ellipse loop
        cq.Edge.makeEllipse(
            x_radius=35.0,
            y_radius=15.0,
            pnt=cq.Vector(300, 50, 50),
            dir=cq.Vector(0, 0, 1),
        ),
        # High-curvature 10-turn 3D helix (curvature_ratio >> 7 -> hits segments=200 cap -> only 20 pts/turn!)
        cq.Edge.makeSpline([
            cq.Vector(
                400.0 + 15.0 * math.cos(2 * math.pi * t / 16.0),
                50.0 + 15.0 * math.sin(2 * math.pi * t / 16.0),
                t * 0.5,
            )
            for t in range(161)
        ]),
    ]
    return _export_edges_to_step(edges, "02_crossing_loop_helix.stp")


def gen_step_03_aspect_ratio_and_short_branch() -> str:
    """Reproduces cube box aspect distortion & short real branch dropped by 1% length filter."""
    edges = [
        # Very long slender cable (1000 mm along X, only 5 mm wide in Y/Z)
        cq.Edge.makeLine((0, 0, 0), (1000, 0, 0)),
        cq.Edge.makeLine((1000, 0, 0), (1000, 5, 0)),
        cq.Edge.makeLine((1000, 5, 0), (1000, 5, 5)),
        # Real short connector stub branch (8 mm = 0.8% of 1000 mm trunk)
        # Dropped silently by `calc_branch_length(b) > max_length * 0.01`!
        cq.Edge.makeLine((500, 0, 0), (500, 8, 0)),
        # Even shorter terminal lead (0.5 mm = 0.05% of 1000 mm max edge)
        # Dropped earlier in parse_stp by `length < max_edge_len * 0.001`!
        cq.Edge.makeLine((200, 0, 0), (200, 0, 0.5)),
    ]
    return _export_edges_to_step(edges, "03_aspect_ratio_and_short_branch.stp")


def main() -> None:
    ensure_dirs()
    generated = [
        gen_dxf_01_missing_entities(),
        gen_dxf_02_meter_scale_tolerance(),
        gen_dxf_03_mm_gap_crossing_layers(),
        gen_dxf_04_uniform_downsample_curve(),
        gen_dxf_05_rounding_boundary(),
        gen_step_01_meter_scale_harness(),
        gen_step_02_crossing_loop_helix(),
        gen_step_03_aspect_ratio_and_short_branch(),
    ]
    print(f"Generated {len(generated)} test sample files:")
    for p in generated:
        print(f"  - {os.path.relpath(p, os.path.dirname(BASE_DIR))}")


if __name__ == "__main__":
    main()
