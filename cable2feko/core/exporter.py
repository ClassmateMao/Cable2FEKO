import math
import os
from typing import List, Tuple

Point3D = Tuple[float, float, float]
BranchPoints = List[Point3D]

UNIT_TO_METERS = {
    "mm": 0.001,
    "cm": 0.01,
    "m": 1.0,
}


def get_scale_factor(src_unit: str, tgt_unit: str) -> float:
    """Compute coordinate scale factor from source unit to target unit."""
    return UNIT_TO_METERS[src_unit] / UNIT_TO_METERS[tgt_unit]


def _point_to_segment_dist_3d(p: Point3D, a: Point3D, b: Point3D) -> float:
    """Perpendicular distance from 3D point `p` to line segment `a-b`."""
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


def rdp_simplify(pts: BranchPoints, epsilon: float) -> BranchPoints:
    """Simplify a 3D polyline using iterative Ramer-Douglas-Peucker with tolerance `epsilon`."""
    n = len(pts)
    if n <= 2 or epsilon <= 0.0:
        return list(pts)

    keep = [False] * n
    keep[0] = True
    keep[n - 1] = True

    stack = [(0, n - 1)]
    while stack:
        start, end = stack.pop()
        if end - start <= 1:
            continue

        a, b = pts[start], pts[end]
        max_dist = -1.0
        max_idx = -1
        for i in range(start + 1, end):
            d = _point_to_segment_dist_3d(pts[i], a, b)
            if d > max_dist:
                max_dist = d
                max_idx = i

        if max_dist > epsilon and max_idx != -1:
            keep[max_idx] = True
            stack.append((start, max_idx))
            stack.append((max_idx, end))

    return [pts[i] for i in range(n) if keep[i]]


def rdp_simplify_to_count(pts: BranchPoints, target_n: int) -> BranchPoints:
    """Simplify a 3D polyline to at most `target_n` points using RDP error ranking.

    Collinear straight-segment points (near-zero perpendicular error) are dropped
    first, while high-curvature bend vertices are preserved intact.
    """
    n = len(pts)
    if target_n >= n:
        return list(pts)
    if target_n <= 2 or n <= 2:
        return [pts[0], pts[-1]] if n >= 2 else list(pts)

    # Compute hierarchical RDP importance score for every interior vertex iteratively.
    importance = [0.0] * n
    importance[0] = math.inf
    importance[n - 1] = math.inf

    # Special case: closed loop (start == end) -> seed split with farthest vertex first
    # so chord start->end isn't degenerate.
    stack: List[Tuple[int, int, float]] = [(0, n - 1, math.inf)]
    while stack:
        start, end, parent_err = stack.pop()
        if end - start <= 1:
            continue

        a, b = pts[start], pts[end]
        max_dist = -1.0
        max_idx = -1
        for i in range(start + 1, end):
            d = _point_to_segment_dist_3d(pts[i], a, b)
            if d > max_dist:
                max_dist = d
                max_idx = i

        if max_idx == -1:
            continue

        score = min(max_dist, parent_err)
        importance[max_idx] = score
        stack.append((start, max_idx, score))
        stack.append((max_idx, end, score))

    # Keep the top `target_n` points ordered by original polyline index.
    top_indices = sorted(
        sorted(range(n), key=lambda idx: (importance[idx], -idx), reverse=True)[
            :target_n
        ]
    )
    if top_indices[0] != 0:
        top_indices.insert(0, 0)
    if top_indices[-1] != n - 1:
        top_indices.append(n - 1)
    return [pts[i] for i in top_indices]


def downsample_branches(
    original_branches: List[BranchPoints], density_percent: int
) -> List[BranchPoints]:
    """Simplify branch points via 3D RDP while locking start/end coordinates."""
    if density_percent >= 100:
        return [list(branch) for branch in original_branches]

    factor = max(0.0, density_percent) / 100.0
    result: List[BranchPoints] = []

    for branch in original_branches:
        n = len(branch)
        target_n = max(2, int(round(n * factor)))
        if target_n >= n:
            result.append(list(branch))
        else:
            result.append(rdp_simplify_to_count(branch, target_n))

    return result


def _sanitize_filename_part(name: str) -> str:
    invalid = '<>:"/\\|?*'
    cleaned = "".join("_" if ch in invalid else ch for ch in name).strip()
    return cleaned or "branch"


def export_branches_ascii(
    branches: List[BranchPoints],
    save_path: str,
    scale: float,
    delimiter: str,
    branch_names: List[str] = None,
) -> List[str]:
    """Export each branch to an ASCII coordinate file compatible with FEKO."""
    base_name, ext = os.path.splitext(save_path)
    written_files: List[str] = []

    for i, branch_pts in enumerate(branches):
        if len(branches) > 1:
            if branch_names and i < len(branch_names) and branch_names[i].strip():
                suffix = _sanitize_filename_part(branch_names[i])
                filename = f"{base_name}_{suffix}{ext}"
            else:
                filename = f"{base_name}_Branch_{i + 1}{ext}"
        else:
            filename = save_path

        with open(filename, "w", encoding="utf-8") as f:
            for pt in branch_pts:
                f.write(
                    f"{pt[0] * scale:.6f}{delimiter}"
                    f"{pt[1] * scale:.6f}{delimiter}"
                    f"{pt[2] * scale:.6f}\n"
                )
        written_files.append(filename)

    return written_files
