import math
import os
import re
from typing import Iterable, List, NamedTuple, Optional, Set, Tuple

import ezdxf
from ezdxf import path as ezpath

Point3D = Tuple[float, float, float]
EdgePoints = List[Point3D]

_DXF_INSUNITS_MAP = {
    0: None,      # Unitless
    1: "in",      # Inches
    2: "ft",      # Feet
    4: "mm",      # Millimeters
    5: "cm",      # Centimeters
    6: "m",       # Meters
}
_SUPPORTED_SCALE_UNITS = {"mm", "cm", "m"}

_STEP_SI_UNIT_RE = re.compile(
    r"LENGTH_UNIT\s*\(\s*\)\s*NAMED_UNIT\s*\(\s*\*\s*\)\s*SI_UNIT\s*\(\s*([^,]+)\s*,\s*\.METRE\.\s*\)",
    re.IGNORECASE,
)
_STEP_SI_PREFIX_MAP = {
    ".MILLI.": "mm",
    ".CENTI.": "cm",
    "$": "m",
    ".DECI.": "dm",
    ".KILO.": "km",
}

_MAX_BLOCK_DEPTH = 16
_SUPPORTED_DXF_ENTITIES = {
    "LINE",
    "LWPOLYLINE",
    "POLYLINE",
    "ARC",
    "CIRCLE",
    "ELLIPSE",
    "SPLINE",
}


class EdgeRecord(NamedTuple):
    """A single extracted CAD edge tagged with its source layer name."""

    layer: str
    points: EdgePoints


def _bbox_diag(pts: Iterable[Point3D]) -> float:
    it = iter(pts)
    try:
        x0, y0, z0 = next(it)
    except StopIteration:
        return 0.0
    min_x = max_x = x0
    min_y = max_y = y0
    min_z = max_z = z0
    for x, y, z in it:
        if x < min_x:
            min_x = x
        elif x > max_x:
            max_x = x
        if y < min_y:
            min_y = y
        elif y > max_y:
            max_y = y
        if z < min_z:
            min_z = z
        elif z > max_z:
            max_z = z
    return math.sqrt(
        (max_x - min_x) ** 2 + (max_y - min_y) ** 2 + (max_z - min_z) ** 2
    )


def _flatten_dxf_entity(entity) -> List[EdgePoints]:
    """Convert a DXF curve/polyline entity into 3D point sequences with adaptive tolerance."""
    dxftype = entity.dxftype()
    if dxftype == "LINE":
        return [[
            (entity.dxf.start.x, entity.dxf.start.y, entity.dxf.start.z),
            (entity.dxf.end.x, entity.dxf.end.y, entity.dxf.end.z),
        ]]

    # Use ezdxf's Path engine to handle ARC, CIRCLE, ELLIPSE, SPLINE,
    # LWPOLYLINE (with bulge arcs & closed flag), and 2D/3D POLYLINE uniformly.
    try:
        p = ezpath.make_path(entity)
        bbox = p.bbox()
        if bbox.has_data:
            ext = bbox.extmax - bbox.extmin
            diag = math.sqrt(ext.x ** 2 + ext.y ** 2 + ext.z ** 2)
        else:
            diag = 0.0

        # Pure straight single-segment path: keep only 2 endpoints.
        if not p.has_curves:
            pts = [(v.x, v.y, v.z) for v in p.control_vertices()]
            return [pts] if len(pts) >= 2 else []

        # Scale-adaptive sagitta tolerance (0.2% of entity bounding diagonal).
        sagitta = max(1e-7, diag * 0.002) if diag > 0 else 0.01
        pts = [(v.x, v.y, v.z) for v in p.flattening(distance=sagitta, segments=4)]
        if len(pts) >= 2:
            return [pts]
    except Exception:
        pass

    # Fallback for unusual legacy entities.
    try:
        if dxftype == "LWPOLYLINE":
            elev = entity.dxf.elevation
            pts = [(p[0], p[1], elev) for p in entity]
            if entity.closed and len(pts) >= 2:
                pts.append(pts[0])
            return [pts] if len(pts) >= 2 else []
        if dxftype == "POLYLINE":
            pts = [
                (v.dxf.location.x, v.dxf.location.y, v.dxf.location.z)
                for v in entity.vertices
            ]
            if entity.is_closed and len(pts) >= 2:
                pts.append(pts[0])
            return [pts] if len(pts) >= 2 else []
        if dxftype == "SPLINE":
            raw_pts = entity.control_points or entity.fit_points
            if raw_pts and len(raw_pts) > 1:
                return [[(p.x, p.y, p.z) for p in raw_pts]]
    except Exception:
        pass

    return []


def _walk_dxf_entity(
    entity,
    parent_layer: Optional[str],
    records: List[EdgeRecord],
    depth: int = 0,
) -> None:
    dxftype = entity.dxftype()
    raw_layer = getattr(entity.dxf, "layer", "0") or "0"
    # Per DXF specification, geometry on layer "0" inside a block inherits the INSERT layer.
    effective_layer = (
        parent_layer if (parent_layer is not None and raw_layer == "0") else raw_layer
    )

    if dxftype == "INSERT":
        if depth >= _MAX_BLOCK_DEPTH:
            return
        try:
            for sub in entity.virtual_entities():
                _walk_dxf_entity(sub, effective_layer, records, depth + 1)
        except Exception:
            pass
        return

    if dxftype not in _SUPPORTED_DXF_ENTITIES:
        return

    for pts in _flatten_dxf_entity(entity):
        if len(pts) >= 2:
            records.append(EdgeRecord(layer=effective_layer, points=pts))


def parse_dxf_records(file_path: str) -> Tuple[List[EdgeRecord], List[str]]:
    """Extract all supported DXF entities with layer tags and sorted layer list."""
    doc = ezdxf.readfile(file_path)
    records: List[EdgeRecord] = []
    for entity in doc.modelspace():
        _walk_dxf_entity(entity, None, records, depth=0)
    layers = sorted({rec.layer for rec in records})
    return records, layers


def _point_to_segment_dist(p: Point3D, a: Point3D, b: Point3D) -> float:
    ax, ay, az = a
    bx, by, bz = b
    px, py, pz = p
    vx, vy, vz = bx - ax, by - ay, bz - az
    len_sq = vx * vx + vy * vy + vz * vz
    if len_sq <= 1e-24:
        return math.sqrt((px - ax) ** 2 + (py - ay) ** 2 + (pz - az) ** 2)
    t = ((px - ax) * vx + (py - ay) * vy + (pz - az) * vz) / len_sq
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    cx, cy, cz = ax + t * vx, ay + t * vy, az + t * vz
    return math.sqrt((px - cx) ** 2 + (py - cy) ** 2 + (pz - cz) ** 2)


def _sample_stp_edge(edge, length: float) -> EdgePoints:
    """Adaptively discretize a STEP edge: 2 pts for lines, chord-error subdivision for curves."""
    p_start = edge.startPoint()
    p_end = edge.endPoint()
    start_t: Point3D = (p_start.x, p_start.y, p_start.z)
    end_t: Point3D = (p_end.x, p_end.y, p_end.z)

    # Straight edges require only their two endpoints.
    try:
        if str(edge.geomType()).upper() == "LINE":
            return [start_t, end_t]
    except Exception:
        pass

    # Adaptive recursive midpoint chord-error subdivision for curved edges
    # (arcs, circles, ellipses, splines, helices) without a harsh 200-segment cap.
    straight_len = math.dist(start_t, end_t)
    ratio = length / straight_len if straight_len > 1e-9 else 10.0

    # Ensure enough base resolution for closed loops and multi-turn helices.
    if straight_len <= 1e-9:
        min_depth = 5  # >= 32 segments for closed circles/ellipses
    elif ratio > 3.0:
        min_depth = min(8, max(4, int(math.ceil(math.log2(ratio * 16)))))
    else:
        min_depth = 3  # >= 8 segments

    max_depth = 10  # up to 1024 segments if required by curvature
    tol = max(1e-7, length * 0.0005)

    def pos_at(u: float) -> Point3D:
        pt = edge.positionAt(u)
        return (pt.x, pt.y, pt.z)

    pts: EdgePoints = [start_t]

    def subdivide(u0: float, p0: Point3D, u1: float, p1: Point3D, depth: int) -> None:
        um = 0.5 * (u0 + u1)
        pm = pos_at(um)
        if depth < min_depth:
            need_split = True
        elif depth >= max_depth:
            need_split = False
        else:
            err = _point_to_segment_dist(pm, p0, p1)
            need_split = err > tol

        if need_split:
            subdivide(u0, p0, um, pm, depth + 1)
            subdivide(um, pm, u1, p1, depth + 1)
        else:
            pts.append(pm)
            pts.append(p1)

    # Use parameter range [0.0, 1.0] via CadQuery's normalized positionAt().
    subdivide(0.0, start_t, 1.0, end_t, 0)
    return pts


def parse_stp_records(file_path: str) -> Tuple[List[EdgeRecord], List[str]]:
    """Extract adaptively sampled 3D edges from a STEP/STP file."""
    import cadquery as cq

    workplane = cq.importers.importStep(file_path)

    try:
        edges = workplane.val().Edges()
    except Exception:
        edges = workplane.edges().vals()

    edge_data = []
    max_edge_len = 0.0
    for edge in edges:
        try:
            length = edge.Length()
            edge_data.append((edge, length))
            if length > max_edge_len:
                max_edge_len = length
        except Exception:
            edge_data.append((edge, -1.0))

    # Keep genuine short leads/stubs; drop only truly degenerate micro-slivers.
    threshold = max(1e-9, max_edge_len * 1e-6)

    records: List[EdgeRecord] = []
    for edge, length in edge_data:
        if 0.0 <= length < threshold:
            continue

        try:
            eff_len = length if length > 0.0 else 0.0
            pts = _sample_stp_edge(edge, eff_len)
        except Exception:
            try:
                p1, p2 = edge.startPoint(), edge.endPoint()
                pts = [(p1.x, p1.y, p1.z), (p2.x, p2.y, p2.z)]
            except Exception:
                pts = []

        if pts and len(pts) >= 2:
            records.append(EdgeRecord(layer="STEP", points=pts))

    layers = ["STEP"] if records else []
    return records, layers


def detect_dxf_unit(file_path: str) -> Tuple[Optional[str], str]:
    """Read DXF $INSUNITS header and return (effective_src_unit, display_note)."""
    try:
        doc = ezdxf.readfile(file_path)
        code = int(doc.header.get("$INSUNITS", 0) or 0)
    except Exception:
        return None, "单位: 未能读取 DXF 单位 (请手动确认)"

    unit = _DXF_INSUNITS_MAP.get(code)
    if unit in _SUPPORTED_SCALE_UNITS:
        return unit, f"单位: DXF 声明 {unit} (已自动设置)"
    if unit is not None:
        return None, f"单位: DXF 声明 {unit} (暂不支持自动换算，请手动确认)"
    return None, "单位: DXF 未指定 (请手动确认)"


def detect_step_unit(file_path: str) -> Tuple[Optional[str], str]:
    """Inspect STEP LENGTH_UNIT header.

    Note: CadQuery / OpenCASCADE always normalizes imported STEP coordinates to mm,
    so `effective_src_unit` is always `"mm"` when import succeeds.
    """
    declared: Optional[str] = None
    try:
        # Read first ~256 KB (covers header + unit entities even on huge STEP files).
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            head = f.read(262144)
        match = _STEP_SI_UNIT_RE.search(head)
        if match:
            prefix = match.group(1).strip().upper()
            declared = _STEP_SI_PREFIX_MAP.get(prefix)
    except Exception:
        declared = None

    if declared == "mm":
        return "mm", "单位: STEP 声明 mm"
    if declared is not None:
        return "mm", f"单位: STEP 声明 {declared} (内核已自动转为 mm)"
    return "mm", "单位: STEP (按内核默认 mm 处理)"


def detect_cad_unit(file_path: str) -> Tuple[Optional[str], str]:
    """Detect CAD file unit metadata according to file extension."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".dxf":
        return detect_dxf_unit(file_path)
    if ext in (".stp", ".step"):
        return detect_step_unit(file_path)
    return None, "单位: 未知"


def parse_cad_with_layers(file_path: str) -> Tuple[List[EdgeRecord], List[str]]:
    """Dispatch CAD parsing with layer metadata according to file extension."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".dxf":
        return parse_dxf_records(file_path)
    if ext in (".stp", ".step"):
        return parse_stp_records(file_path)
    raise ValueError("不支持的文件格式！")


def parse_dxf(
    file_path: str, layers: Optional[Iterable[str]] = None
) -> List[EdgePoints]:
    """Extract 3D polyline edge sequences from a DXF file, optionally filtered by layers."""
    records, _ = parse_dxf_records(file_path)
    if layers is None:
        return [r.points for r in records]
    allowed: Set[str] = set(layers)
    return [r.points for r in records if r.layer in allowed]


def parse_stp(file_path: str) -> List[EdgePoints]:
    """Extract adaptively discretized 3D edges from a STEP/STP file."""
    records, _ = parse_stp_records(file_path)
    return [r.points for r in records]


def parse_cad_file(
    file_path: str, layers: Optional[Iterable[str]] = None
) -> List[EdgePoints]:
    """Dispatch CAD parsing according to file extension."""
    records, _ = parse_cad_with_layers(file_path)
    if layers is None:
        return [r.points for r in records]
    allowed: Set[str] = set(layers)
    return [r.points for r in records if r.layer in allowed]
