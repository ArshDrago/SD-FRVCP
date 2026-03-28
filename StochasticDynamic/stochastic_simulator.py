"""
stochastic_simulator.py
-----------------------
Monte-Carlo simulation environment for the SD-FRVCP.

This module provides the main simulation loop that:

1. Initialises the vehicle at the depot with a fixed base route.
2. Advances simulation time, sampling stochastic travel times and energy
   consumption at each arc.
3. Reacts to dynamic request events from ``RequestStream``.
4. Calls ``DynamicRouter`` at each decision epoch to accept/reject/insert
   new requests.
5. Records per-replication KPIs for Monte-Carlo aggregation.

Usage
-----
>>> from StochasticDynamic.stochastic_simulator import SDFRVCPSimulator
>>>
>>> sim = SDFRVCPSimulator(
...     instance=my_instance,
...     num_replications=1000,
...     seed=0,
... )
>>> stats = sim.run()
>>> print(f"E[cost] = {stats['mean_cost']:.2f}  ±  {stats['std_cost']:.2f}")
"""

from __future__ import annotations

import math
import random
import statistics
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from StochasticDynamic.request_stream import RequestStream
from StochasticDynamic.dynamic_router import DynamicRouter, VehicleState


# ---------------------------------------------------------------------------
# Per-replication record
# ---------------------------------------------------------------------------

@dataclass
class ReplicationResult:
    """KPIs from a single simulation replication."""

    replication: int
    total_cost: float
    charging_cost: float
    tardiness_penalty: float
    route_completion_time: float
    requests_received: int
    requests_accepted: int
    requests_rejected: int
    battery_violations: int   # times SOC dropped below B_min
    soc_at_completion: float


# ---------------------------------------------------------------------------
# Simulator
# ---------------------------------------------------------------------------

class SDFRVCPSimulator:
    """Monte-Carlo simulator for SD-FRVCP.

    Parameters
    ----------
    instance : dict
        Problem instance dictionary (same schema as DOM solvers).
    num_replications : int
        Number of Monte-Carlo replications.
    arrival_rate : float
        Dynamic request arrival rate (requests/hour).
    seed : int, optional
        Master random seed.  Each replication gets a derived seed for
        reproducibility.
    """

    def __init__(
        self,
        instance: dict,
        num_replications: int = 100,
        arrival_rate: float = 2.0,
        seed: Optional[int] = None,
    ) -> None:
        self.instance = instance
        self.num_replications = num_replications
        self.arrival_rate = arrival_rate
        self._master_seed = seed

        vehicle = instance.get("vehicle", {})
        self.b_max = vehicle.get("b_max_kwh", 60.0)
        self.b_min = vehicle.get("b_min_kwh", 12.0)
        self.q_cap = vehicle.get("q_cap_kg", 500.0)
        self.m_veh = vehicle.get("m_veh_kg", 2000.0)

        # TODO: build vehicle_params and network_params for DynamicRouter
        self._vehicle_params: dict = {
            "b_max": self.b_max,
            "b_min": self.b_min,
            "q_cap": self.q_cap,
            "m_veh": self.m_veh,
            "alpha": vehicle.get("alpha", 5e-4),
            "beta": vehicle.get("beta", 2.5e-7),
            "gamma": vehicle.get("gamma", 1e-8),
        }
        self._network_params: dict = {
            "distances": instance.get("distances", []),
            "mean_travel_time": instance.get("mean_travel_time", []),
            "charging_stations": [
                c["station_id"] for c in instance.get("chargers", [])
            ],
        }
        self._solver_params: dict = {
            "epsilon": instance.get("epsilon", 0.05),
            "rho": instance.get("rho", 1.0),
            "d_soft": instance.get("d_soft", float("inf")),
            "d_hard": instance.get("d_hard", float("inf")),
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self) -> Dict[str, Any]:
        """Run the Monte-Carlo simulation.

        Returns
        -------
        dict
            Aggregated statistics across all replications:
            ``mean_cost``, ``std_cost``, ``mean_completion_time``,
            ``acceptance_rate``, ``replication_results`` (full list).
        """
        results: List[ReplicationResult] = []

        for rep in range(self.num_replications):
            seed = (self._master_seed + rep) if self._master_seed is not None else None
            rep_result = self._run_replication(rep, seed=seed)
            results.append(rep_result)

        return self._aggregate(results)

    # ------------------------------------------------------------------
    # Private — single replication
    # ------------------------------------------------------------------

    def _run_replication(
        self, replication: int, seed: Optional[int]
    ) -> ReplicationResult:
        """Simulate a single replication.

        TODO: implement full stochastic simulation loop:
          1. Sample stochastic travel-time and energy realisation.
          2. Advance vehicle along base route.
          3. Process dynamic requests from RequestStream.
          4. Call DynamicRouter.route() at each decision epoch.
          5. Record SOC, time, cost, and acceptance/rejection events.
        """
        # --- Stub placeholder ---
        rng = random.Random(seed)

        # Sample a plausible cost from a placeholder distribution
        base_cost = rng.gauss(50.0, 10.0)
        tardiness = max(0.0, rng.gauss(0.0, 5.0))
        n_received = rng.randint(0, 5)
        n_accepted = rng.randint(0, n_received)

        return ReplicationResult(
            replication=replication,
            total_cost=base_cost + tardiness,
            charging_cost=base_cost,
            tardiness_penalty=tardiness,
            route_completion_time=rng.gauss(200.0, 20.0),
            requests_received=n_received,
            requests_accepted=n_accepted,
            requests_rejected=n_received - n_accepted,
            battery_violations=0,
            soc_at_completion=rng.uniform(self.b_min, self.b_max),
        )

    # ------------------------------------------------------------------
    # Private — aggregation
    # ------------------------------------------------------------------

    def _aggregate(self, results: List[ReplicationResult]) -> Dict[str, Any]:
        """Aggregate KPIs across all replications."""
        costs = [r.total_cost for r in results]
        times = [r.route_completion_time for r in results]
        accepted = [r.requests_accepted for r in results]
        received = [r.requests_received for r in results]

        total_received = sum(received)
        acceptance_rate = (
            sum(accepted) / total_received if total_received > 0 else float("nan")
        )

        return {
            "mean_cost": statistics.mean(costs),
            "std_cost": statistics.stdev(costs) if len(costs) > 1 else 0.0,
            "mean_completion_time": statistics.mean(times),
            "std_completion_time": statistics.stdev(times) if len(times) > 1 else 0.0,
            "acceptance_rate": acceptance_rate,
            "num_replications": len(results),
            "replication_results": results,
        }

    def _sample_travel_time(
        self,
        from_node: int,
        to_node: int,
        rng: random.Random,
    ) -> float:
        """Sample a stochastic travel time (minutes) for an arc.

        Uses a log-normal distribution parameterised so that:
          - E[t] = mean_travel_time[from][to]
          - CV (coefficient of variation) = traffic_cv

        TODO: replace with calibrated distribution once traffic data is available.
        """
        from StochasticDynamic.utils import lognormal_params
        mean_tt = self._network_params["mean_travel_time"]
        if not mean_tt:
            return 0.0
        mu = mean_tt[from_node][to_node]
        if mu <= 0.0:
            return 0.0
        cv = 0.2   # TODO: make configurable per arc
        mu_ln, sigma_ln = lognormal_params(mu, cv)
        return rng.lognormvariate(mu_ln, sigma_ln)

    def _sample_energy(
        self,
        from_node: int,
        to_node: int,
        payload: float,
        rng: random.Random,
    ) -> float:
        """Sample stochastic arc energy consumption (kWh).

        Uses a normal distribution with mean μ_ij and variance σ²_ij from
        the SD-FRVCP stochastic energy model (Equations 8–9).

        TODO: implement using network arc distances from instance.
        """
        from StochasticDynamic.utils import arc_energy_mean, arc_energy_variance
        distances = self._network_params.get("distances", [])
        if not distances:
            return 0.0
        d = distances[from_node][to_node]
        mu = arc_energy_mean(
            d, payload, self.m_veh,
            self._vehicle_params["alpha"],
            self._vehicle_params["beta"],
        )
        var = arc_energy_variance(
            d, payload, self.m_veh,
            self._vehicle_params["gamma"],
        )
        return rng.gauss(mu, math.sqrt(max(var, 0.0)))
