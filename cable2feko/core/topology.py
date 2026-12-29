import math
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

Point3D = Tuple[float, float, float]
BranchPoints = List[Point3D]


def calc_branch_length(pts: BranchPoints) -> float:
    """Calculate total polyline length of a 3D point sequence."""
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def compute_model_diag(raw_edges: List[BranchPoints]) -> float:
    """Compute bounding-box diagonal across all extracted edges."""
    min_x = min_y = min_z = math.inf
    max_x = max_y = max_z = -math.inf
    has_pt = False
    for edge in raw_edges:
        for x, y, z in edge:
            has_pt = True
            if x < min_x:
                min_x = x
            if x > max_x:
                max_x = x
            if y < min_y:
                min_y = y
            if y > max_y:
                max_y = y
            if z < min_z:
                min_z = z
            if z > max_z:
                max_z = z
    if not has_pt:
        return 0.0
    return math.sqrt(
        (max_x - min_x) ** 2 + (max_y - min_y) ** 2 + (max_z - min_z) ** 2
    )


def default_snap_tolerance(raw_edges: List[BranchPoints]) -> float:
    """Compute a unit-independent default endpoint snap tolerance from model scale."""
    diag = compute_model_diag(raw_edges)
    if diag <= 0.0:
        return 1e-6
    return max(1e-9, diag * 1e-4)


class _UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _cluster_endpoints(
    endpoints: List[Point3D], snap_tol: float
) -> List[int]:
    """Cluster endpoints within Euclidean distance <= snap_tol without rounding cracks."""
    n = len(endpoints)
    uf = _UnionFind(n)
    if snap_tol <= 0.0 or n <= 1:
        return list(range(n))

    cell_size = snap_tol
    grid: Dict[Tuple[int, int, int], List[int]] = defaultdict(list)

    for idx, pt in enumerate(endpoints):
        cx = int(math.floor(pt[0] / cell_size))
        cy = int(math.floor(pt[1] / cell_size))
        cz = int(math.floor(pt[2] / cell_size))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for other_idx in grid.get((cx + dx, cy + dy, cz + dz), ()):
                        if math.dist(pt, endpoints[other_idx]) <= snap_tol:
                            uf.union(idx, other_idx)
        grid[(cx, cy, cz)].append(idx)

    # Relabel cluster roots to compact IDs 0..K-1.
    root_to_id: Dict[int, int] = {}
    labels: List[int] = []
    for i in range(n):
        root = uf.find(i)
        if root not in root_to_id:
            root_to_id[root] = len(root_to_id)
        labels.append(root_to_id[root])
    return labels


def _sample_by_arclength(pts: BranchPoints, count: int = 5) -> List[Point3D]:
    """Sample `count` points evenly along a polyline's arc length."""
    if len(pts) <= 1 or count <= 1:
        return [pts[0]] * count
    cum = [0.0]
    for i in range(len(pts) - 1):
        cum.append(cum[-1] + math.dist(pts[i], pts[i + 1]))
    total = cum[-1]
    if total <= 1e-18:
        return [pts[0]] * count

    samples: List[Point3D] = []
    seg = 0
    for k in range(count):
        target = total * k / (count - 1)
        while seg < len(cum) - 2 and cum[seg + 1] < target:
            seg += 1
        d0, d1 = cum[seg], cum[seg + 1]
        t = 0.0 if d1 <= d0 else (target - d0) / (d1 - d0)
        p0, p1 = pts[seg], pts[seg + 1]
        samples.append((
            p0[0] + t * (p1[0] - p0[0]),
            p0[1] + t * (p1[1] - p0[1]),
            p0[2] + t * (p1[2] - p0[2]),
        ))
    return samples


def _is_duplicate_branch(
    sig_a: Tuple[float, List[Point3D]],
    sig_b: Tuple[float, List[Point3D]],
    dup_tol: float,
) -> bool:
    """Check whether two branches geometrically coincide along their entire length."""
    len_a, pts_a = sig_a
    len_b, pts_b = sig_b
    max_len = max(len_a, len_b, 1e-12)
    if abs(len_a - len_b) > max(dup_tol, max_len * 0.01):
        return False

    fwd_match = all(math.dist(pa, pb) <= dup_tol for pa, pb in zip(pts_a, pts_b))
    if fwd_match:
        return True
    rev_match = all(
        math.dist(pa, pb) <= dup_tol for pa, pb in zip(pts_a, reversed(pts_b))
    )
    return rev_match


def build_topology(
    raw_edges: List[BranchPoints],
    snap_tol: Optional[float] = None,
    min_branch_ratio: float = 0.0,
) -> List[BranchPoints]:
    """Reconstruct continuous cable branches via unit-independent spatial graph traversal.

    Args:
        raw_edges: List of 3D polyline edge point lists.
        snap_tol: Maximum Euclidean distance to weld endpoints. When None,
            computed automatically as ``model_diag * 1e-4``.
        min_branch_ratio: Filter out branches shorter than ``max_length * min_branch_ratio``.
            Defaults to ``0.0`` so real short stubs/leads are preserved.
    """
    valid_edges = [pts for pts in raw_edges if len(pts) >= 2]
    if not valid_edges:
        return []

    diag = compute_model_diag(valid_edges)
    eff_tol = default_snap_tolerance(valid_edges) if snap_tol is None else max(0.0, snap_tol)

    # Collect start/end endpoints and cluster them with spatial Union-Find.
    endpoints: List[Point3D] = []
    for pts in valid_edges:
        endpoints.append(pts[0])
        endpoints.append(pts[-1])
    labels = _cluster_endpoints(endpoints, eff_tol)

    adj: Dict[int, List[Tuple[int, int]]] = defaultdict(list)
    edge_nodes: List[Tuple[int, int]] = []
    self_loops: List[BranchPoints] = []

    for i, pts in enumerate(valid_edges):
        n1, n2 = labels[2 * i], labels[2 * i + 1]
        edge_nodes.append((n1, n2))
        if n1 == n2:
            # Closed loop edge (e.g., circle, ellipse, closed polyline).
            self_loops.append(pts)
        else:
            adj[n1].append((n2, i))
            adj[n2].append((n1, i))

    breakpoints = {node for node, neighbors in adj.items() if len(neighbors) != 2}
    visited_edges = set()
    branches: List[BranchPoints] = list(self_loops)
    all_nodes = set(adj.keys())

    while True:
        unvisited_nodes = {
            n for n in all_nodes if any(e[1] not in visited_edges for e in adj[n])
        }
        if not unvisited_nodes:
            break

        available_bps = [n for n in breakpoints if n in unvisited_nodes]
        start_node = available_bps[0] if available_bps else next(iter(unvisited_nodes))

        for neighbor, edge_idx in adj[start_node]:
            if edge_idx in visited_edges:
                continue

            branch_pts: BranchPoints = []
            curr_node, next_node, curr_edge_idx = start_node, neighbor, edge_idx

            while True:
                visited_edges.add(curr_edge_idx)
                pts = valid_edges[curr_edge_idx]
                e_n1, _ = edge_nodes[curr_edge_idx]

                if e_n1 == curr_node:
                    branch_pts.extend(pts if not branch_pts else pts[1:])
                else:
                    reversed_pts = list(reversed(pts))
                    branch_pts.extend(
                        reversed_pts if not branch_pts else reversed_pts[1:]
                    )

                curr_node = next_node
                if curr_node in breakpoints:
                    break

                next_edges = [e for e in adj[curr_node] if e[1] != curr_edge_idx]
                if not next_edges:
                    break

                next_node, next_edge_idx = next_edges[0]
                if next_edge_idx in visited_edges:
                    break
                curr_edge_idx = next_edge_idx

            if branch_pts:
                branches.append(branch_pts)

    if not branches:
        return []

    branch_lengths = [(calc_branch_length(b), b) for b in branches]
    branch_lengths.sort(key=lambda item: item[0], reverse=True)

    max_length = branch_lengths[0][0]
    if max_length <= 1e-12:
        return []

    length_cutoff = max(1e-9, max_length * max(0.0, min_branch_ratio))
    filtered = [(L, b) for L, b in branch_lengths if L > length_cutoff]

    # Geometric deduplication using length + 5 arc-length sample points.
    dup_tol = max(1e-9, eff_tol * 2.0, diag * 1e-4)
    unique_branches: List[BranchPoints] = []
    unique_sigs: List[Tuple[float, List[Point3D]]] = []

    for length, branch in filtered:
        sig = (length, _sample_by_arclength(branch, count=5))
        if not any(_is_duplicate_branch(sig, u_sig, dup_tol) for u_sig in unique_sigs):
            unique_branches.append(branch)
            unique_sigs.append(sig)

    return unique_branches
