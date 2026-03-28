"""
dynamic_router.py
-----------------
Insertion feasibility checker and route updater for the SD-FRVCP.

When a dynamic request arrives the ``DynamicRouter`` evaluates every candidate
insertion position in the remaining route and decides:

1. **Which positions are feasible** — battery chance constraint, payload
   capacity, hard deadline, and precedence constraints are all satisfied.
2. **Which feasible position minimises expected total cost** (charging +
   tardiness).
3. **Whether to reject** (Case 7) if no feasible position exists.

The router uses a *forward-simulation* approach: starting from the current
vehicle state it propagates expected SOC, payload, time, and energy variance
along each candidate route using the SD-FRVCP state-transition equations.

Usage
-----
>>> from StochasticDynamic.dynamic_router import DynamicRouter
>>> from StochasticDynamic.request_stream import DynamicRequest, RequestCase
>>>
>>> router = DynamicRouter(vehicle_params, network_params, solver_params)
>>> result = router.route(remaining_route, vehicle_state, request)
>>> if result.accepted:
...     print("Inserted at positions:", result.insertion_indices)
... else:
...     print("Rejected:", result.rejection_reason)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from StochasticDynamic.request_stream import DynamicRequest, RequestCase
from StochasticDynamic.utils import z_score_probit


# ---------------------------------------------------------------------------
# Vehicle state
# ---------------------------------------------------------------------------

@dataclass
class VehicleState:
    """Vehicle state at a given decision epoch."""

    node: int
    soc: float           # Expected SOC (kWh)
    payload: float       # Current payload (kg)
    time: float          # Elapsed time (minutes)
    variance: float = 0.0  # Accumulated energy variance (kWh²)


# ---------------------------------------------------------------------------
# Routing result
# ---------------------------------------------------------------------------

@dataclass
class RoutingResult:
    """Outcome of a dynamic routing decision."""

    accepted: bool
    route: List[int] = field(default_factory=list)
    insertion_indices: List[int] = field(default_factory=list)
    expected_cost: float = float("inf")
    rejection_reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Dynamic router
# ---------------------------------------------------------------------------

class DynamicRouter:
    """Forward-simulation insertion feasibility checker.

    Parameters
    ----------
    vehicle_params : dict
        Keys: ``b_max`` (kWh), ``b_min`` (kWh), ``q_cap`` (kg),
        ``m_veh`` (kg), ``alpha``, ``beta``, ``gamma``.
    network_params : dict
        Keys: ``distances`` (n×n list, km), ``mean_travel_time`` (n×n, min),
        ``charging_stations`` (list of node IDs).
    solver_params : dict
        Keys: ``epsilon`` (risk tolerance, default 0.05), ``rho`` ($/min),
        ``d_soft`` (min), ``d_hard`` (min).
    """

    def __init__(
        self,
        vehicle_params: dict,
        network_params: dict,
        solver_params: Optional[dict] = None,
    ) -> None:
        self.vp = vehicle_params
        self.np = network_params
        self.sp = solver_params or {}
        self.sp.setdefault("epsilon", 0.05)
        self.sp.setdefault("rho", 1.0)
        self.sp.setdefault("d_soft", float("inf"))
        self.sp.setdefault("d_hard", float("inf"))

        self._z = z_score_probit(1.0 - self.sp["epsilon"])

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def route(
        self,
        remaining_route: List[int],
        state: VehicleState,
        request: DynamicRequest,
    ) -> RoutingResult:
        """Evaluate all insertion positions for *request* and return the best.

        Parameters
        ----------
        remaining_route : list[int]
            Ordered node IDs still to be visited.
        state : VehicleState
            Current vehicle state at the decision epoch.
        request : DynamicRequest
            The incoming dynamic request.

        Returns
        -------
        RoutingResult
        """
        new_nodes = self._nodes_for_request(request)
        if not new_nodes:
            return RoutingResult(
                accepted=False,
                rejection_reason="Cannot determine insertion nodes for request.",
            )

        best = RoutingResult(accepted=False)

        for idx in range(len(remaining_route) + 1):
            candidate = remaining_route[:idx] + new_nodes + remaining_route[idx:]

            # Enforce precedence for Cases 5 and 6 (depot must come before delivery)
            if request.case in (RequestCase.DEPOT_DEPENDENT_DELIVERY,
                                 RequestCase.DEPOT_DEPENDENT_EXCHANGE):
                if not self._check_precedence(candidate, new_nodes):
                    continue

            ok, cost, reason = self._forward_simulate(candidate, state)
            if ok and cost < best.expected_cost:
                best = RoutingResult(
                    accepted=True,
                    route=candidate,
                    insertion_indices=list(range(idx, idx + len(new_nodes))),
                    expected_cost=cost,
                )

        if not best.accepted:
            best.rejection_reason = "No feasible insertion — Case 7 (Rejection)."

        return best

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _nodes_for_request(self, request: DynamicRequest) -> List[int]:
        """Return the ordered node list to insert for *request*."""
        nodes: List[int] = []
        if request.depot_node is not None:
            nodes.append(request.depot_node)
        if request.delivery_node is not None:
            nodes.append(request.delivery_node)
        if request.pickup_node is not None and request.pickup_node != request.delivery_node:
            nodes.append(request.pickup_node)
        return nodes

    def _check_precedence(self, route: List[int], ordered_nodes: List[int]) -> bool:
        """Return True if *ordered_nodes* appear in the correct order in *route*."""
        positions = []
        for n in ordered_nodes:
            try:
                positions.append(route.index(n))
            except ValueError:
                return False
        return positions == sorted(positions)

    def _forward_simulate(
        self,
        route: List[int],
        init_state: VehicleState,
    ) -> Tuple[bool, float, Optional[str]]:
        """Propagate vehicle state along *route* and evaluate feasibility + cost.

        Returns
        -------
        tuple (feasible: bool, cost: float, reason: str|None)

        TODO: implement full SD-FRVCP state transition (Equations 8–17).
        For now, raises NotImplementedError to signal that it is a stub.
        """
        raise NotImplementedError(
            "_forward_simulate() is a stub.  Implement the stochastic "
            "state-transition equations from the SD-FRVCP formulation."
        )

    def _chance_constraint_ok(
        self,
        soc: float,
        variance: float,
        arc_mean: float,
        arc_var: float,
    ) -> bool:
        """Evaluate the battery safety chance constraint (Equation 12).

        (soc − arc_mean) − z · sqrt(variance + arc_var) ≥ B_min
        """
        b_min = self.vp.get("b_min", 0.0)
        lhs = (soc - arc_mean) - self._z * math.sqrt(variance + arc_var)
        return lhs >= b_min

    def _arc_energy_mean(
        self, from_node: int, to_node: int, payload: float
    ) -> float:
        """Expected arc energy consumption (kWh) — Equation (8)."""
        d = self.np["distances"][from_node][to_node]
        alpha = self.vp.get("alpha", 5e-4)
        beta = self.vp.get("beta", 2.5e-7)
        m_veh = self.vp.get("m_veh", 2000.0)
        return d * (alpha * (m_veh + payload) + beta)

    def _arc_energy_variance(
        self, from_node: int, to_node: int, payload: float
    ) -> float:
        """Arc energy variance (kWh²) — Equation (9)."""
        d = self.np["distances"][from_node][to_node]
        gamma = self.vp.get("gamma", 1e-8)
        m_veh = self.vp.get("m_veh", 2000.0)
        return d * gamma * (m_veh + payload) ** 2
