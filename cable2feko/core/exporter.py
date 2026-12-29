import math
import os
import re
from typing import List, Optional, Sequence, Tuple

from cable2feko import APP_VERSION

Point3D = Tuple[float, float, float]
BranchPoints = List[Point3D]

UNIT_TO_METERS = {
    "mm": 0.001,
    "cm": 0.01,
    "m": 1.0,
}

FEKO_MODEL_UNIT_ENUM = {
    "mm": "cf.Enums.ModelUnitEnum.Millimetres",
    "cm": "cf.Enums.ModelUnitEnum.Centimetres",
    "m": "cf.Enums.ModelUnitEnum.Metres",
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


def transform_branches(
    branches: Sequence[Sequence[Point3D]],
    scale: float = 1.0,
    rot_x_deg: int = 0,
    offset: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> List[BranchPoints]:
    """Scale, optionally rotate around X axis (Y-Up <-> Z-Up), and translate branches.

    `offset` is expressed in the scaled target unit.
    """
    ox, oy, oz = offset
    angle_mod = rot_x_deg % 360
    rad = math.radians(angle_mod)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)

    result: List[BranchPoints] = []
    for branch in branches:
        out: BranchPoints = []
        for x, y, z in branch:
            sx, sy, sz = x * scale, y * scale, z * scale
            if angle_mod == 90:
                rx, ry, rz = sx, -sz, sy
            elif angle_mod == 180:
                rx, ry, rz = sx, -sy, -sz
            elif angle_mod == 270:
                rx, ry, rz = sx, sz, -sy
            elif angle_mod == 0:
                rx, ry, rz = sx, sy, sz
            else:
                rx = sx
                ry = sy * cos_a - sz * sin_a
                rz = sy * sin_a + sz * cos_a
            out.append((rx + ox, ry + oy, rz + oz))
        result.append(out)
    return result


def sanitize_feko_label(name: str, fallback: str) -> str:
    """Convert a branch name into a clean ASCII label accepted by CADFEKO."""
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (name or "").strip()).strip("_")
    if not cleaned:
        return fallback
    if cleaned[0].isdigit():
        cleaned = f"B_{cleaned}"
    return cleaned


def _unique_feko_labels(branch_names: Optional[Sequence[str]], count: int) -> List[str]:
    used = set()
    labels: List[str] = []
    for i in range(count):
        raw = branch_names[i] if (branch_names and i < len(branch_names)) else ""
        base = sanitize_feko_label(raw, f"Branch_{i + 1}")
        label = base
        suffix = 2
        while label in used:
            label = f"{base}_{suffix}"
            suffix += 1
        used.add(label)
        labels.append(label)
    return labels


def export_feko_lua(
    branches: Sequence[Sequence[Point3D]],
    save_path: str,
    unit: str = "mm",
    branch_names: Optional[Sequence[str]] = None,
    mode: str = "cable_path",
    offset: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> str:
    """Generate a CADFEKO 2022.2-compatible Lua script appending paths into the open project.

    Args:
        branches: Branch point lists already converted to `unit` (and transformed if desired).
        save_path: Destination `.lua` file path.
        unit: Target unit string ("mm", "cm", or "m").
        branch_names: Optional human-readable names (sanitized to unique ASCII FEKO labels).
        mode: "cable_path", "polyline", or "both".
        offset: Optional extra Lua-side offset (OFFSET_X/Y/Z) written at script header.
    """
    if mode not in ("cable_path", "polyline", "both"):
        raise ValueError(f"Unsupported Lua export mode: {mode}")

    unit_enum = FEKO_MODEL_UNIT_ENUM.get(unit, FEKO_MODEL_UNIT_ENUM["mm"])
    labels = _unique_feko_labels(branch_names, len(branches))
    ox, oy, oz = offset

    header = f'''-- ============================================================================
-- Generated by Cable2FEKO v{APP_VERSION} for Altair FEKO / CADFEKO (verified on 2022.2)
-- Branches: {len(branches)}  |  Unit: {unit}
-- ============================================================================

-- Adjustable import settings
local MODE = "{mode}"              -- "cable_path" | "polyline" | "both"
local OFFSET_X = {ox:.6f}
local OFFSET_Y = {oy:.6f}
local OFFSET_Z = {oz:.6f}
local EXTRA_SCALE = 1.0
local MODEL_UNIT = {unit_enum}

local app = cf.GetApplication()
local project = app.Project
if project == nil then
    project = app:NewProject()
    pcall(function()
        project.ModelAttributes.Unit = MODEL_UNIT
    end)
else
    -- Keep existing project unit; warn user if it differs from script unit.
    pcall(function()
        if project.ModelAttributes.Unit ~= MODEL_UNIT then
            print("[WARN] Current project unit differs from script unit ({unit}). Verify scaling!")
        end
    end)
end

local geom = (project.Contents and project.Contents.Geometry) or project.Geometry
local cable_paths = (project.Definitions and project.Definitions.Cables and project.Definitions.Cables.Paths)
    or (project.Cables and project.Cables.Paths)

local function to_cf_points(coords, drop_closing_dup)
    local cleaned = {{}}
    for i = 1, #coords do
        local p = coords[i]
        local x = p[1] * EXTRA_SCALE + OFFSET_X
        local y = p[2] * EXTRA_SCALE + OFFSET_Y
        local z = p[3] * EXTRA_SCALE + OFFSET_Z
        local prev = cleaned[#cleaned]
        if prev == nil
            or math.abs(x - prev[1]) > 1e-9
            or math.abs(y - prev[2]) > 1e-9
            or math.abs(z - prev[3]) > 1e-9
        then
            table.insert(cleaned, {{x, y, z}})
        end
    end
    if drop_closing_dup and #cleaned > 2 then
        local first, last = cleaned[1], cleaned[#cleaned]
        if math.abs(first[1] - last[1]) <= 1e-9
            and math.abs(first[2] - last[2]) <= 1e-9
            and math.abs(first[3] - last[3]) <= 1e-9
        then
            table.remove(cleaned, #cleaned)
        end
    end

    local out = {{}}
    for i = 1, #cleaned do
        local p = cleaned[i]
        table.insert(out, cf.Point(p[1], p[2], p[3]))
    end
    return out
end

local function add_branch(label, raw_coords)
    print(string.format("[INFO] Importing %s (%d pts)...", label, #raw_coords))

    if MODE == "polyline" or MODE == "both" then
        local poly_pts = to_cf_points(raw_coords, false)
        local ok, res = pcall(function()
            local props = cf.Polyline.GetDefaultProperties()
            props.Label = (MODE == "both") and ("Geo_" .. label) or label
            props.Corners = poly_pts
            return geom:AddPolyline(props)
        end)
        if not ok then
            ok, res = pcall(function()
                local p = geom:AddPolyline(poly_pts)
                p.Label = (MODE == "both") and ("Geo_" .. label) or label
                return p
            end)
        end
        if ok then
            print("  [OK] Polyline: " .. label)
        else
            print("  [ERR] Polyline failed: " .. tostring(res))
        end
    end

    if MODE == "cable_path" or MODE == "both" then
        local cp_pts = to_cf_points(raw_coords, true)
        local ok, res = pcall(function()
            local cp = cable_paths:Add(cp_pts)
            cp.Label = (MODE == "both") and ("Path_" .. label) or label
            return cp
        end)
        if not ok then
            ok, res = pcall(function()
                local props = cf.CablePath.GetDefaultProperties()
                props.Label = (MODE == "both") and ("Path_" .. label) or label
                props.Corners = cp_pts
                return cable_paths:Add(props)
            end)
        end
        if ok then
            print("  [OK] CablePath: " .. label)
        else
            print("  [ERR] CablePath failed: " .. tostring(res))
        end
    end
end

-- Extracted branch coordinates (unit: {unit})
local branches = {{
'''

    blocks: List[str] = []
    for label, pts in zip(labels, branches):
        coord_lines = "\n".join(
            f"      {{{pt[0]:.6f}, {pt[1]:.6f}, {pt[2]:.6f}}}," for pt in pts
        )
        blocks.append(
            f'  {{\n    label = "{label}",\n    points = {{\n{coord_lines}\n    }},\n  }},'
        )

    footer = '''}

for _, b in ipairs(branches) do
    add_branch(b.label, b.points)
end

pcall(function()
    if app.Views and #app.Views >= 1 then
        app.Views[1]:ZoomToExtents()
    end
end)

print("[DONE] Cable2FEKO import finished.")
'''

    with open(save_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(blocks) + "\n" + footer)

    return save_path
