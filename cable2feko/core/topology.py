import math
from collections import defaultdict
from typing import List, Tuple

Point3D = Tuple[float, float, float]
BranchPoints = List[Point3D]


def calc_branch_length(pts: BranchPoints) -> float:
    """Calculate total polyline length of a 3D point sequence."""
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def build_topology(raw_edges: List[BranchPoints]) -> List[BranchPoints]:
    """Reconstruct continuous cable branches via spatial graph traversal."""
    adj = defaultdict(list)

    def round_pt(pt: Point3D) -> Point3D:
        return (round(pt[0], 2), round(pt[1], 2), round(pt[2], 2))

    for i, pts in enumerate(raw_edges):
        if len(pts) < 2:
            continue
        n1, n2 = round_pt(pts[0]), round_pt(pts[-1])
        adj[n1].append((n2, i))
        adj[n2].append((n1, i))

    breakpoints = [node for node, neighbors in adj.items() if len(neighbors) != 2]
    visited_edges = set()
    branches: List[BranchPoints] = []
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
                pts = raw_edges[curr_edge_idx]

                if round_pt(pts[0]) == curr_node:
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

    branches.sort(key=calc_branch_length, reverse=True)
    max_length = calc_branch_length(branches[0])
    valid_branches = [b for b in branches if calc_branch_length(b) > max_length * 0.01]

    unique_branches: List[BranchPoints] = []
    for branch in valid_branches:
        mid_pt = branch[len(branch) // 2]
        is_dup = any(
            math.dist(mid_pt, ub[len(ub) // 2]) < 1.0 for ub in unique_branches
        )
        if not is_dup:
            unique_branches.append(branch)

    return unique_branches
