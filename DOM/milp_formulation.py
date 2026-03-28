"""
milp_formulation.py
-------------------
MILP formulation for the Fixed-Route Vehicle Charging Problem with Minimum
Expenditure and Bounded Route (FRVCP-MEBR).

The model is implemented using `PuLP` (open-source) but is designed to be
easily ported to `docplex` (IBM CPLEX) for larger industrial instances.

Problem summary
---------------
Given a fixed sequence of customer nodes, a set of charging stations, and an
electric vehicle with a known battery and payload, find the optimal charging
schedule — which stations to charge at, which charger type to use, and how
much energy to take — so as to minimise total charging cost while satisfying:

  * Battery safety (SOC always in [B_min, B_max]).
  * Route-completion deadline.
  * Payload capacity at each node.

References
----------
* Froger et al. (2019) — FRVCP exact methods.
* Original MILP.ipynb notebook in this repository (source of the formulation).

Usage
-----
>>> from DOM.milp_formulation import FRVCPModel
>>> model = FRVCPModel(instance)
>>> result = model.solve()
>>> print(result.total_cost, result.charging_schedule)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------

@dataclass
class MILPResult:
    """Solution output from the MILP solver."""

    status: str                          # "Optimal" | "Infeasible" | "Timeout" | ...
    total_cost: float = float("inf")
    charging_schedule: Dict[int, Dict[str, float]] = field(default_factory=dict)
    """Mapping: station_id → {charger_type: energy_kwh}."""
    route_completion_time: float = float("nan")
    solver_wall_time: float = float("nan")


# ---------------------------------------------------------------------------
# Main model class
# ---------------------------------------------------------------------------

class FRVCPModel:
    """MILP model for FRVCP-MEBR.

    Parameters
    ----------
    instance : dict
        Problem instance dictionary.  Expected keys mirror the JSON schema
        described in ``Heuristic/instances/README.md``.
    time_limit : float
        Solver time limit in seconds (default: 300).
    mip_gap : float
        Acceptable relative MIP optimality gap (default: 1e-4).
    """

    def __init__(
        self,
        instance: dict,
        time_limit: float = 300.0,
        mip_gap: float = 1e-4,
    ) -> None:
        self.instance = instance
        self.time_limit = time_limit
        self.mip_gap = mip_gap

        # Parsed instance data (populated in _parse_instance)
        self._nodes: List[dict] = []
        self._chargers: List[dict] = []
        self._vehicle: dict = {}
        self._arcs: List[dict] = []

        self._parse_instance()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build(self) -> None:
        """Construct the PuLP LP/MIP model.

        TODO: port the full MILP from MILP.ipynb:
          1. Define binary variables x_{sk} and continuous q_s.
          2. Add PWL charging-time constraints (segment variables Δq_{ikb}).
          3. Add battery SOC propagation constraints.
          4. Add time-tracking and deadline constraints.
          5. Set objective: min Σ (F_sk + P_sk * q_s) * x_sk.
        """
        # TODO: import pulp and build model
        raise NotImplementedError("FRVCPModel.build() — port from MILP.ipynb.")

    def solve(self) -> MILPResult:
        """Build and solve the MILP.

        Returns
        -------
        MILPResult
            Solution status and charging schedule.
        """
        self.build()
        # TODO: call solver and extract results
        raise NotImplementedError("FRVCPModel.solve() — pending build() implementation.")

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _parse_instance(self) -> None:
        """Parse the instance dictionary into internal data structures."""
        self._nodes = self.instance.get("nodes", [])
        self._chargers = self.instance.get("chargers", [])
        self._vehicle = self.instance.get("vehicle", {})
        self._arcs = self.instance.get("arcs", [])

    def _pwl_charging_cost(
        self,
        station_id: int,
        charger_type: str,
        energy_kwh: float,
    ) -> float:
        """Return the cost of charging *energy_kwh* at a given station/charger.

        TODO: implement piecewise cost lookup from the charger table.
        """
        raise NotImplementedError

    def _energy_consumption(
        self,
        arc_distance_km: float,
        payload_kg: float,
        alpha: Optional[float] = None,
        beta: Optional[float] = None,
    ) -> float:
        """Compute deterministic arc energy consumption (kWh).

        e(w) = d * (α * (M_veh + w) + β)
        """
        v = self._vehicle
        a = alpha if alpha is not None else v.get("alpha", 5e-4)
        b = beta if beta is not None else v.get("beta", 2.5e-7)
        m_veh = v.get("m_veh_kg", 0.0)
        return arc_distance_km * (a * (m_veh + payload_kg) + b)
