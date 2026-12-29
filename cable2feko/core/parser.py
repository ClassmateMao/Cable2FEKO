import math
import os
from typing import List, Tuple

import ezdxf

Point3D = Tuple[float, float, float]
EdgePoints = List[Point3D]


def parse_cad_file(file_path: str) -> List[EdgePoints]:
    """Dispatch CAD parsing according to file extension."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".dxf":
        return parse_dxf(file_path)
    if ext in (".stp", ".step"):
        return parse_stp(file_path)
    raise ValueError("不支持的文件格式！")


def parse_dxf(file_path: str) -> List[EdgePoints]:
    """Extract 3D polyline edge sequences from a DXF file."""
    doc = ezdxf.readfile(file_path)
    edges: List[EdgePoints] = []

    for entity in doc.modelspace():
        dxftype = entity.dxftype()
        if dxftype == "LINE":
            edges.append([
                (entity.dxf.start.x, entity.dxf.start.y, entity.dxf.start.z),
                (entity.dxf.end.x, entity.dxf.end.y, entity.dxf.end.z),
            ])
        elif dxftype == "LWPOLYLINE":
            edges.append([(p[0], p[1], entity.dxf.elevation) for p in entity])
        elif dxftype == "POLYLINE":
            edges.append([
                (v.dxf.location.x, v.dxf.location.y, v.dxf.location.z)
                for v in entity.vertices
            ])
        elif dxftype == "SPLINE":
            try:
                pts = list(entity.flattening(distance=0.01, segments=100))
                if len(pts) > 1:
                    edges.append([(p.x, p.y, p.z) for p in pts])
            except Exception:
                try:
                    pts = entity.control_points or entity.fit_points
                    if pts and len(pts) > 1:
                        edges.append([(p.x, p.y, p.z) for p in pts])
                except Exception:
                    pass

    return edges


def parse_stp(file_path: str) -> List[EdgePoints]:
    """Extract adaptive discretized 3D edges from a STEP/STP file."""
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
            edge_data.append((edge, 9999.0))

    threshold = max(1e-6, max_edge_len * 0.001)

    raw_edges: List[EdgePoints] = []
    for edge, length in edge_data:
        if length < threshold:
            continue

        try:
            p1, p2 = edge.startPoint(), edge.endPoint()
            p1_t, p2_t = (p1.x, p1.y, p1.z), (p2.x, p2.y, p2.z)
            straight_len = math.dist(p1_t, p2_t)

            curve_len = length if length != 9999.0 else straight_len * 1.5
            curvature_ratio = curve_len / straight_len if straight_len > 1e-6 else 10.0

            segments = int(max(5, min(200, 30 * curvature_ratio)))
            pts = [
                (
                    edge.positionAt(i / float(segments)).x,
                    edge.positionAt(i / float(segments)).y,
                    edge.positionAt(i / float(segments)).z,
                )
                for i in range(segments + 1)
            ]
        except Exception:
            try:
                pts = [
                    (edge.startPoint().x, edge.startPoint().y, edge.startPoint().z),
                    (edge.endPoint().x, edge.endPoint().y, edge.endPoint().z),
                ]
            except Exception:
                pts = []

        if pts and len(pts) >= 2:
            raw_edges.append(pts)

    return raw_edges
