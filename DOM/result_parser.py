"""
result_parser.py
----------------
Parses and analyses solver output from the MILP and DP solvers.

Provides utilities to:
* Extract KPIs (total cost, charging time, tardiness) from solver results.
* Compare solutions from multiple methods side-by-side.
* Export results to CSV / JSON for downstream analysis.

Usage
-----
>>> from DOM.result_parser import ResultParser
>>> rp = ResultParser()
>>> summary = rp.summarise(milp_result)
>>> rp.to_csv([milp_result, dp_result], filepath="results/comparison.csv")
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union


# ---------------------------------------------------------------------------
# KPI summary container
# ---------------------------------------------------------------------------

@dataclass
class SolutionSummary:
    """Flat KPI summary extracted from a solver result."""

    method: str
    status: str
    total_cost: float
    charging_cost: float
    tardiness_penalty: float
    route_completion_time: float
    num_charging_stops: int
    total_energy_recharged_kwh: float
    solver_wall_time: float


# ---------------------------------------------------------------------------
# Parser class
# ---------------------------------------------------------------------------

class ResultParser:
    """Parses solver results into standardised KPI summaries.

    TODO: extend once MILPResult and DPResult are fully populated by their
    respective solvers.
    """

    # ------------------------------------------------------------------
    # Summarise
    # ------------------------------------------------------------------

    def summarise(
        self,
        result: Any,
        method_label: str = "unknown",
    ) -> SolutionSummary:
        """Extract KPIs from *result*.

        Supports ``MILPResult`` and ``DPResult`` objects (duck-typed).

        TODO: add penalty decomposition once charging schedule is fully
        returned by solvers.
        """
        charging_schedule: dict = getattr(result, "charging_schedule", {})
        total_energy = sum(
            (sum(v.values()) if isinstance(v, dict) else v)
            for v in charging_schedule.values()
        )
        num_stops = sum(1 for v in charging_schedule.values() if v)

        return SolutionSummary(
            method=method_label,
            status=getattr(result, "status", "unknown"),
            total_cost=getattr(result, "total_cost", math.nan),
            charging_cost=math.nan,       # TODO: decompose from schedule
            tardiness_penalty=math.nan,   # TODO: derive from completion time
            route_completion_time=getattr(result, "route_completion_time", math.nan),
            num_charging_stops=num_stops,
            total_energy_recharged_kwh=total_energy,
            solver_wall_time=getattr(result, "solver_wall_time", math.nan),
        )

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def to_csv(
        self,
        results: List[Any],
        filepath: Union[str, Path],
        labels: Optional[List[str]] = None,
    ) -> None:
        """Write a CSV comparison table for a list of solver results.

        Parameters
        ----------
        results : list
            Solver result objects (MILPResult or DPResult).
        filepath : str or Path
            Output file path.
        labels : list[str], optional
            Method label for each result.  Defaults to ``["method_0", ...]``.
        """
        labels = labels or [f"method_{i}" for i in range(len(results))]
        summaries = [self.summarise(r, lbl) for r, lbl in zip(results, labels)]

        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        with filepath.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(asdict(summaries[0]).keys()))
            writer.writeheader()
            for s in summaries:
                writer.writerow(asdict(s))

    def to_json(
        self,
        results: List[Any],
        filepath: Union[str, Path],
        labels: Optional[List[str]] = None,
    ) -> None:
        """Write a JSON comparison file for a list of solver results."""
        labels = labels or [f"method_{i}" for i in range(len(results))]
        summaries = [asdict(self.summarise(r, lbl)) for r, lbl in zip(results, labels)]

        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        with filepath.open("w") as fh:
            json.dump(summaries, fh, indent=2)
