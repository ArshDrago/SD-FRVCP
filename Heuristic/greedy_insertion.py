"""
greedy_insertion.py
-------------------
Greedy cheapest-insertion heuristic for the (Stochastic) Dynamic FRVCP.

For each incoming dynamic customer request the algorithm evaluates every
feasible insertion position in the *remaining* (unvisited) portion of the
current route and selects the position that yields the minimum marginal
increase in expected total cost (charging expenditure + tardiness penalty).

If no feasible position exists the request is rejected (Case 7 in the
SD-FRVCP classification).

Usage example
-------------
>>> from Heuristic.greedy_insertion import GreedyInsertion
>>> heuristic = GreedyInsertion(vehicle_params, network_params)
>>> best_route, insertion_idx = heuristic.insert(current_route, new_request)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

# TODO: import stochastic energy model once StochasticDynamic is implemented
# from StochasticDynamic.stochastic_simulator import StochasticEnergyModel


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class VehicleState:
    """Snapshot of the vehicle state at a given decision epoch."""

    current_node: int
    soc: float          # State-of-charge in kWh
    payload: float      # Current payload in kg
    elapsed_time: float # Minutes elapsed since depot departure

    # Accumulated energy-variance (for chance-constraint evaluation)
    variance: float = 0.0


@dataclass
class CustomerRequest:
    """A dynamic customer request arriving while the vehicle is en route.

    Attributes
    ----------
    request_id : str
        Unique identifier for the request.
    case : int
        SD-FRVCP case number (1–6; 7 = Rejection).
    delivery_node : Optional[int]
        Node to deliver an item to (Cases 2–6).
    pickup_node : Optional[int]
        Node to collect a return from (Cases 1, 4, 6).
    depot_node : Optional[int]
        Intermediate depot node required before delivery (Cases 5–6).
    demand_weight : float
        Net weight change caused by this request (kg).  Positive for pickups,
        negative for deliveries.
    arrival_time : float
        Simulation time (minutes) at which the request arrived.
    """

    request_id: str
    case: int
    delivery_node: Optional[int] = None
    pickup_node: Optional[int] = None
    depot_node: Optional[int] = None
    demand_weight: float = 0.0
    arrival_time: float = 0.0


@dataclass
class InsertionResult:
    """Result returned by the greedy-insertion procedure."""

    feasible: bool
    route: List[int] = field(default_factory=list)
    insertion_indices: List[int] = field(default_factory=list)
    marginal_cost: float = float("inf")
    rejection_reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Main heuristic class
# ---------------------------------------------------------------------------

class GreedyInsertion:
    """Greedy cheapest-insertion heuristic for dynamic FRVCP requests.

    Parameters
    ----------
    vehicle_params : dict
        Keys: ``b_max``, ``b_min``, ``q_cap``, ``m_veh``.
    network_params : dict
        Keys: ``distances`` (2-D list), ``base_travel_time`` (2-D list),
        ``charging_stations`` (list of node ids).
    solver_params : dict, optional
        Keys: ``epsilon`` (chance-constraint confidence, default 0.05),
        ``rho`` (tardiness penalty $/min, default 1.0),
        ``d_soft``, ``d_hard`` (soft/hard deadline in minutes).
    """

    def __init__(
        self,
        vehicle_params: dict,
        network_params: dict,
        solver_params: Optional[dict] = None,
    ) -> None:
        self.vehicle = vehicle_params
        self.network = network_params
        self.solver = solver_params or {}

        # Default solver parameters
        self.solver.setdefault("epsilon", 0.05)
        self.solver.setdefault("rho", 1.0)
        self.solver.setdefault("d_soft", float("inf"))
        self.solver.setdefault("d_hard", float("inf"))

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def insert(
        self,
        remaining_route: List[int],
        vehicle_state: VehicleState,
        request: CustomerRequest,
    ) -> InsertionResult:
        """Attempt to insert *request* into *remaining_route*.

        The method iterates over all candidate insertion positions, evaluates
        feasibility, and returns the best (minimum marginal cost) feasible
        insertion.  If no feasible position exists, it returns an
        ``InsertionResult`` with ``feasible=False``.

        Parameters
        ----------
        remaining_route : list[int]
            Ordered list of node IDs still to be visited (does NOT include the
            vehicle's current position).
        vehicle_state : VehicleState
            Current vehicle state at the decision epoch.
        request : CustomerRequest
            The incoming dynamic request to insert.

        Returns
        -------
        InsertionResult
        """
        new_nodes = self._nodes_for_request(request)
        if not new_nodes:
            return InsertionResult(
                feasible=False,
                rejection_reason="Could not determine nodes for request case.",
            )

        best: InsertionResult = InsertionResult(feasible=False)

        # Enumerate insertion positions for the (possibly multiple) new nodes
        # TODO: extend to multi-node insertion with precedence enforcement
        for idx in range(len(remaining_route) + 1):
            candidate_route = (
                remaining_route[:idx] + new_nodes + remaining_route[idx:]
            )
            feasible, cost, reason = self._evaluate_route(
                candidate_route, vehicle_state
            )
            if feasible and cost < best.marginal_cost:
                best = InsertionResult(
                    feasible=True,
                    route=candidate_route,
                    insertion_indices=list(range(idx, idx + len(new_nodes))),
                    marginal_cost=cost,
                )

        if not best.feasible:
            best.rejection_reason = "No feasible insertion position found (Case 7)."

        return best

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _nodes_for_request(self, request: CustomerRequest) -> List[int]:
        """Return the ordered list of nodes that must be added for *request*."""
        # TODO: implement full case logic (Cases 1-6)
        nodes: List[int] = []
        if request.depot_node is not None:
            nodes.append(request.depot_node)
        if request.delivery_node is not None:
            nodes.append(request.delivery_node)
        if request.pickup_node is not None:
            nodes.append(request.pickup_node)
        return nodes

    def _evaluate_route(
        self,
        route: List[int],
        state: VehicleState,
    ) -> Tuple[bool, float, Optional[str]]:
        """Forward-simulate *route* from *state* and return (feasible, cost, reason).

        TODO: Replace stub with full stochastic forward simulation using
        ``StochasticDynamic.stochastic_simulator``.
        """
        # --- Stub implementation ---
        # A real implementation would propagate SOC, payload, time, and
        # variance along every arc using Equations (8)-(17) from the
        # SD-FRVCP formulation document.
        raise NotImplementedError(
            "_evaluate_route is a stub.  Implement stochastic forward "
            "simulation before using GreedyInsertion in production."
        )

    def _marginal_cost(
        self,
        base_route: List[int],
        new_route: List[int],
        state: VehicleState,
    ) -> float:
        """Return the marginal cost of inserting new nodes into the route.

        TODO: implement once _evaluate_route is available.
        """
        raise NotImplementedError
