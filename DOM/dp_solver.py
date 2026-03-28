"""
dp_solver.py
------------
Backward-recursion Dynamic Programming solver (EOTARG) for the FRVCP.

The algorithm discretises the joint (battery SOC, time) state space and
solves the Bellman recursion backwards from the destination depot to the
current vehicle position.

Key properties
--------------
* Handles piecewise-linear charging curves at each station.
* Supports multiple charger types per station (by enumerating charging
  decisions at each state).
* Returns the optimal value function and a forward-traceable policy.

References
----------
* Original EOTARG.ipynb notebook in this repository.
* Montoya et al. (2017) — The Electric Vehicle Routing Problem with
  Nonlinear Charging Functions.

Usage
-----
>>> from DOM.dp_solver import DPSolver
>>> solver = DPSolver(instance, b_steps=200, t_steps=300)
>>> result = solver.solve()
>>> print(result.optimal_cost)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------

@dataclass
class DPResult:
    """Solution output from the DP backward recursion."""

    status: str                           # "Solved" | "Infeasible"
    optimal_cost: float = float("inf")
    charging_schedule: Dict[int, float] = field(default_factory=dict)
    """Mapping: station_id → energy_kwh recharged."""
    policy_trace: List[Dict] = field(default_factory=list)
    """Forward trace of optimal decisions (node, soc_before, soc_after, time)."""
    solver_wall_time: float = float("nan")


# ---------------------------------------------------------------------------
# Main solver class
# ---------------------------------------------------------------------------

class DPSolver:
    """Backward-recursion DP (EOTARG) for FRVCP.

    Parameters
    ----------
    instance : dict
        Problem instance dictionary (same schema as FRVCPModel).
    b_steps : int
        Number of discretisation steps for the battery SOC dimension.
    t_steps : int
        Number of discretisation steps for the time dimension.
    """

    def __init__(
        self,
        instance: dict,
        b_steps: int = 200,
        t_steps: int = 300,
    ) -> None:
        self.instance = instance
        self.b_steps = b_steps
        self.t_steps = t_steps

        vehicle = instance.get("vehicle", {})
        self.b_max = vehicle.get("b_max_kwh", 60.0)
        self.b_min = vehicle.get("b_min_kwh", 12.0)

        # Grid resolutions
        self.db = (self.b_max - self.b_min) / max(b_steps - 1, 1)
        # TODO: derive time bounds from instance
        self.dt = 1.0  # minutes per step (placeholder)

        # Value function V[node][b_idx][t_idx] = min cost to reach destination
        self._V: Optional[Any] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def solve(self) -> DPResult:
        """Run the backward recursion and return the optimal solution.

        TODO: port the full EOTARG algorithm from EOTARG.ipynb:
          1. Initialise V at the destination depot.
          2. Iterate backwards through the route.
          3. At each node, enumerate SOC/time states and charging decisions.
          4. Propagate V using arc-energy and charging-time functions.
          5. Trace the optimal forward policy.
        """
        raise NotImplementedError(
            "DPSolver.solve() — port from EOTARG.ipynb."
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _soc_index(self, soc: float) -> int:
        """Map a SOC value (kWh) to the nearest grid index."""
        idx = round((soc - self.b_min) / self.db)
        return max(0, min(self.b_steps - 1, idx))

    def _soc_value(self, idx: int) -> float:
        """Map a grid index back to a SOC value (kWh)."""
        return self.b_min + idx * self.db

    def _charging_time(
        self,
        station_id: int,
        charger_type: str,
        soc_start: float,
        soc_end: float,
    ) -> float:
        """Return the time (minutes) to charge from *soc_start* to *soc_end*.

        Uses piecewise-linear approximation.
        TODO: implement from the charger table in the instance.
        """
        raise NotImplementedError

    def _arc_energy(
        self,
        from_node: int,
        to_node: int,
        payload_kg: float,
    ) -> float:
        """Return deterministic energy consumption (kWh) for an arc.

        e = d * (α * (M_veh + w) + β)
        TODO: look up distance from instance arc table.
        """
        raise NotImplementedError
