"""
utils.py  (Heuristic)
---------------------
Shared utility functions for the Heuristic module.

Includes:
* Graph / distance helpers
* Marginal-cost computation stubs
* Feasibility-check wrappers
* Simple pretty-printing for routes
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Graph helpers
# ---------------------------------------------------------------------------

def euclidean_distance(coord_a: Tuple[float, float], coord_b: Tuple[float, float]) -> float:
    """Return the Euclidean distance between two 2-D coordinates."""
    return math.sqrt((coord_a[0] - coord_b[0]) ** 2 + (coord_a[1] - coord_b[1]) ** 2)


def build_distance_matrix(coords: List[Tuple[float, float]]) -> List[List[float]]:
    """Build a full n×n Euclidean distance matrix from a list of (x, y) coordinates."""
    n = len(coords)
    return [
        [euclidean_distance(coords[i], coords[j]) for j in range(n)]
        for i in range(n)
    ]


def route_distance(route: List[int], dist_matrix: List[List[float]]) -> float:
    """Return the total arc distance for a given route sequence."""
    if len(route) < 2:
        return 0.0
    return sum(dist_matrix[route[i]][route[i + 1]] for i in range(len(route) - 1))


# ---------------------------------------------------------------------------
# Marginal insertion cost
# ---------------------------------------------------------------------------

def marginal_insertion_cost(
    route: List[int],
    new_nodes: List[int],
    insert_at: int,
    dist_matrix: List[List[float]],
) -> float:
    """Estimate the extra arc-distance cost of inserting *new_nodes* at *insert_at*.

    This is a simple distance-based proxy.  Replace with a full stochastic
    cost evaluation (charging + tardiness) once the simulation layer is ready.

    Parameters
    ----------
    route : list[int]
        Current route (node IDs).
    new_nodes : list[int]
        Ordered list of nodes to insert.
    insert_at : int
        Position in *route* before which the new nodes are inserted.
    dist_matrix : list[list[float]]
        Symmetric arc-distance matrix.

    Returns
    -------
    float
        Marginal distance increase.
    """
    if not route:
        return route_distance(new_nodes, dist_matrix)

    # Nodes that bracket the insertion point
    before = route[insert_at - 1] if insert_at > 0 else None
    after = route[insert_at] if insert_at < len(route) else None

    chain = new_nodes
    cost_added = route_distance(chain, dist_matrix)

    if before is not None:
        cost_added += dist_matrix[before][chain[0]]
    if after is not None:
        cost_added += dist_matrix[chain[-1]][after]
    if before is not None and after is not None:
        cost_added -= dist_matrix[before][after]

    return max(cost_added, 0.0)


# ---------------------------------------------------------------------------
# Feasibility checks (stubs)
# ---------------------------------------------------------------------------

def check_capacity(payload: float, delta_weight: float, q_cap: float) -> bool:
    """Return True if adding *delta_weight* kg keeps payload within *q_cap*."""
    return 0.0 <= payload + delta_weight <= q_cap


def check_hard_deadline(
    expected_completion_time: float,
    d_hard: float,
) -> bool:
    """Return True if *expected_completion_time* does not exceed *d_hard*."""
    return expected_completion_time <= d_hard


# ---------------------------------------------------------------------------
# Pretty printing
# ---------------------------------------------------------------------------

def route_to_str(route: List[int], node_labels: Optional[Dict[int, str]] = None) -> str:
    """Return a human-readable string representation of a route.

    Parameters
    ----------
    route : list[int]
        Ordered node IDs.
    node_labels : dict, optional
        Mapping from node ID to display label (e.g. ``{0: "Depot", 5: "CS-A"}``).

    Returns
    -------
    str
        Arrow-separated route string, e.g. ``"Depot → 1 → CS-A → 3 → Depot"``.
    """
    labels = node_labels or {}
    parts = [labels.get(n, str(n)) for n in route]
    return " → ".join(parts)
