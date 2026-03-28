"""
scenario_samples.py
-------------------
Scenario-generation utilities for the SD-FRVCP.

Provides tools to:
* Generate random FRVCP problem instances for benchmarking.
* Build scenario trees for multi-stage stochastic optimisation.
* Sample traffic-speed realisations conditioned on time-of-day.
* Export scenario sets to JSON for reproducibility.

Usage
-----
>>> from StochasticDynamic.scenario_samples import ScenarioGenerator
>>> gen = ScenarioGenerator(num_nodes=15, num_cs=4, seed=0)
>>> instance = gen.random_instance()
>>> scenarios = gen.traffic_scenarios(instance, num_scenarios=50)
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Scenario container
# ---------------------------------------------------------------------------

@dataclass
class TrafficScenario:
    """One traffic-speed realisation for an entire instance.

    Attributes
    ----------
    scenario_id : int
    probability : float
        Scenario weight (for scenario-based SAA).
    speed_matrix : list[list[float]]
        Sampled travel speed (km/h) for each arc (i, j).
    travel_time_matrix : list[list[float]]
        Derived travel time (minutes) = distance / speed * 60.
    energy_matrix : list[list[float]]
        Derived expected energy consumption (kWh) per arc.
    """

    scenario_id: int
    probability: float
    speed_matrix: List[List[float]]
    travel_time_matrix: List[List[float]]
    energy_matrix: List[List[float]]


# ---------------------------------------------------------------------------
# Scenario generator
# ---------------------------------------------------------------------------

class ScenarioGenerator:
    """Generates random FRVCP instances and stochastic traffic scenarios.

    Parameters
    ----------
    num_nodes : int
        Total number of nodes (including depot and charging stations).
    num_cs : int
        Number of charging stations to include.
    area_km : float
        Side length of the square area in which nodes are placed (km).
    seed : int, optional
        Random seed.
    """

    # Charger-type catalogue
    CHARGER_TYPES = [
        {"type": "slow",   "power_kw": 3.3,  "cost_per_kwh": 0.12, "fixed_cost": 0.0},
        {"type": "normal", "power_kw": 7.4,  "cost_per_kwh": 0.20, "fixed_cost": 0.0},
        {"type": "fast",   "power_kw": 50.0, "cost_per_kwh": 0.32, "fixed_cost": 1.5},
    ]

    def __init__(
        self,
        num_nodes: int = 20,
        num_cs: int = 4,
        area_km: float = 50.0,
        seed: Optional[int] = None,
    ) -> None:
        self.num_nodes = num_nodes
        self.num_cs = num_cs
        self.area_km = area_km
        self._rng = random.Random(seed)

    # ------------------------------------------------------------------
    # Instance generation
    # ------------------------------------------------------------------

    def random_instance(self) -> dict:
        """Generate a random FRVCP instance dictionary.

        Returns
        -------
        dict
            Instance dictionary compatible with ``FRVCPModel`` and
            ``DPSolver``.
        """
        coords = self._random_coords()
        dist_matrix = self._distance_matrix(coords)
        nodes = self._build_nodes(coords)
        chargers = self._build_chargers()
        vehicle = self._default_vehicle()
        arcs = self._build_arcs(dist_matrix)

        return {
            "meta": {
                "source": "synthetic",
                "num_customers": self.num_nodes - 1 - self.num_cs,
                "num_charging_stations": self.num_cs,
            },
            "nodes": nodes,
            "chargers": chargers,
            "vehicle": vehicle,
            "arcs": arcs,
            "distances": dist_matrix,
            # Mean travel time (minutes) at a nominal speed of 60 km/h
            "mean_travel_time": [
                [d / 60.0 * 60.0 for d in row] for row in dist_matrix
            ],
        }

    # ------------------------------------------------------------------
    # Traffic-scenario generation
    # ------------------------------------------------------------------

    def traffic_scenarios(
        self,
        instance: dict,
        num_scenarios: int = 50,
        speed_mean: float = 60.0,
        speed_cv: float = 0.25,
    ) -> List[TrafficScenario]:
        """Generate *num_scenarios* independent traffic-speed realisations.

        Each scenario samples arc speeds from a log-normal distribution
        with mean *speed_mean* km/h and coefficient of variation *speed_cv*.

        Parameters
        ----------
        instance : dict
            Problem instance (must contain ``"distances"`` matrix).
        num_scenarios : int
            Number of scenarios to generate.
        speed_mean : float
            Mean vehicle speed (km/h).
        speed_cv : float
            Coefficient of variation of speed.

        Returns
        -------
        list[TrafficScenario]
        """
        distances = instance["distances"]
        n = len(distances)

        from StochasticDynamic.utils import lognormal_params
        mu_ln, sigma_ln = lognormal_params(speed_mean, speed_cv)

        vehicle = instance.get("vehicle", {})
        alpha = vehicle.get("alpha", 5e-4)
        beta_v = vehicle.get("beta", 2.5e-7)
        m_veh = vehicle.get("m_veh_kg", 2000.0)
        payload = vehicle.get("q_cap_kg", 250.0) / 2  # assume half-load

        prob = 1.0 / num_scenarios
        scenarios: List[TrafficScenario] = []

        for sid in range(num_scenarios):
            speeds = [
                [self._rng.lognormvariate(mu_ln, sigma_ln) for _ in range(n)]
                for _ in range(n)
            ]
            travel_times = [
                [
                    (distances[i][j] / speeds[i][j] * 60.0) if speeds[i][j] > 0 else 0.0
                    for j in range(n)
                ]
                for i in range(n)
            ]
            energies = [
                [
                    distances[i][j] * (alpha * (m_veh + payload) + beta_v)
                    for j in range(n)
                ]
                for i in range(n)
            ]
            scenarios.append(
                TrafficScenario(
                    scenario_id=sid,
                    probability=prob,
                    speed_matrix=speeds,
                    travel_time_matrix=travel_times,
                    energy_matrix=energies,
                )
            )

        return scenarios

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def export_scenarios(
        self,
        scenarios: List[TrafficScenario],
        filepath: str | Path,
    ) -> None:
        """Write scenarios to a JSON file."""
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with filepath.open("w") as fh:
            json.dump([asdict(s) for s in scenarios], fh, indent=2)

    def export_instance(self, instance: dict, filepath: str | Path) -> None:
        """Write a generated instance to a JSON file."""
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with filepath.open("w") as fh:
            json.dump(instance, fh, indent=2)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _random_coords(self) -> List[Tuple[float, float]]:
        return [
            (self._rng.uniform(0, self.area_km), self._rng.uniform(0, self.area_km))
            for _ in range(self.num_nodes)
        ]

    def _distance_matrix(self, coords: List[Tuple[float, float]]) -> List[List[float]]:
        n = len(coords)
        return [
            [
                math.sqrt((coords[i][0] - coords[j][0]) ** 2
                          + (coords[i][1] - coords[j][1]) ** 2)
                for j in range(n)
            ]
            for i in range(n)
        ]

    def _build_nodes(
        self, coords: List[Tuple[float, float]]
    ) -> List[Dict]:
        nodes = []
        cs_ids = set(
            self._rng.sample(range(1, self.num_nodes), min(self.num_cs, self.num_nodes - 1))
        )
        for i, (x, y) in enumerate(coords):
            node_type = "depot" if i == 0 else ("cs" if i in cs_ids else "customer")
            nodes.append({
                "id": i,
                "type": node_type,
                "x": round(x, 3),
                "y": round(y, 3),
                "demand_kg": 0.0 if node_type != "customer"
                             else round(self._rng.uniform(5, 50), 1),
                "service_time_min": 0.0 if node_type == "depot"
                                    else round(self._rng.uniform(3, 10), 1),
            })
        return nodes

    def _build_chargers(self) -> List[Dict]:
        cs_nodes = list(range(1, self.num_cs + 1))
        chargers = []
        for sid in cs_nodes:
            types = self._rng.sample(self.CHARGER_TYPES, k=self._rng.randint(1, 3))
            chargers.append({
                "station_id": sid,
                "types": [t["type"] for t in types],
                "power_kw": [t["power_kw"] for t in types],
                "cost_per_kwh": [t["cost_per_kwh"] for t in types],
                "fixed_cost": [t["fixed_cost"] for t in types],
            })
        return chargers

    def _default_vehicle(self) -> Dict:
        return {
            "b_max_kwh": 60.0,
            "b_min_kwh": 12.0,
            "q_cap_kg": 500.0,
            "m_veh_kg": 2000.0,
            "alpha": 5e-4,
            "beta": 2.5e-7,
            "gamma": 1e-8,
        }

    def _build_arcs(self, dist_matrix: List[List[float]]) -> List[Dict]:
        n = len(dist_matrix)
        arcs = []
        for i in range(n):
            for j in range(n):
                if i != j:
                    arcs.append({
                        "from": i,
                        "to": j,
                        "distance_km": round(dist_matrix[i][j], 4),
                    })
        return arcs
