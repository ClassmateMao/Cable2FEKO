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


def downsample_branches(
    original_branches: List[BranchPoints], density_percent: int
) -> List[BranchPoints]:
    """Uniformly downsample branch points while locking start/end coordinates."""
    factor = density_percent / 100.0
    result: List[BranchPoints] = []

    for branch in original_branches:
        n = len(branch)
        target_n = max(2, int(n * factor))

        if target_n >= n:
            result.append(branch)
        else:
            indices = [
                int(round(i * (n - 1) / (target_n - 1))) for i in range(target_n)
            ]
            indices = sorted(set(indices))

            if 0 not in indices:
                indices.insert(0, 0)
            if (n - 1) not in indices:
                indices.append(n - 1)

            result.append([branch[i] for i in indices])

    return result


def export_branches_ascii(
    branches: List[BranchPoints],
    save_path: str,
    scale: float,
    delimiter: str,
) -> List[str]:
    """Export each branch to an ASCII coordinate file compatible with FEKO."""
    base_name, ext = os.path.splitext(save_path)
    written_files: List[str] = []

    for i, branch_pts in enumerate(branches):
        filename = (
            f"{base_name}_Branch_{i + 1}{ext}" if len(branches) > 1 else save_path
        )
        with open(filename, "w", encoding="utf-8") as f:
            for pt in branch_pts:
                f.write(
                    f"{pt[0] * scale:.6f}{delimiter}"
                    f"{pt[1] * scale:.6f}{delimiter}"
                    f"{pt[2] * scale:.6f}\n"
                )
        written_files.append(filename)

    return written_files
