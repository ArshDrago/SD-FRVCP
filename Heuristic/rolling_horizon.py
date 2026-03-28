"""
rolling_horizon.py
------------------
Rolling-horizon (receding-horizon) re-optimisation loop for the SD-FRVCP.

The vehicle operates over a planning horizon that advances as it completes
deliveries.  At each *decision epoch* (triggered by a node arrival or a new
dynamic request) the solver re-optimises the *remaining* sub-route using a
chosen backend (greedy insertion or metaheuristic) with updated state
information (SOC, payload, stochastic traffic data).

Design
------
1. ``RollingHorizon`` orchestrates the epoch loop.
2. At each epoch it calls an injected *optimiser* (any callable matching the
   ``Optimiser`` protocol) to (re)solve the remaining sub-problem.
3. Results, decisions, and KPIs are logged per epoch for post-hoc analysis.

Usage example
-------------
>>> from Heuristic.rolling_horizon import RollingHorizon
>>> from Heuristic.greedy_insertion import GreedyInsertion
>>>
>>> optimiser = GreedyInsertion(vehicle_params, network_params)
>>> rh = RollingHorizon(optimiser, horizon_minutes=60)
>>> history = rh.run(initial_route, initial_state, event_stream)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

# TODO: import request and state types from StochasticDynamic once available
# from StochasticDynamic.request_stream import RequestEvent


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class EpochResult:
    """Recorded outcome of a single decision epoch."""

    epoch: int
    trigger: str                  # "arrival" | "request" | "schedule"
    route_before: List[int]
    route_after: List[int]
    soc_at_epoch: float
    payload_at_epoch: float
    elapsed_time: float
    requests_inserted: List[str] = field(default_factory=list)
    requests_rejected: List[str] = field(default_factory=list)
    optimiser_cost: float = float("inf")
    notes: str = ""


# ---------------------------------------------------------------------------
# Rolling-horizon controller
# ---------------------------------------------------------------------------

class RollingHorizon:
    """Rolling-horizon controller for SD-FRVCP.

    Parameters
    ----------
    optimiser : callable
        Any object with an ``insert(remaining_route, vehicle_state, request)``
        method (conforming to the ``GreedyInsertion`` interface) or a
        ``solve(remaining_route, vehicle_state)`` method for re-optimisation
        without a specific request.
    horizon_minutes : float
        Look-ahead window used by the optimiser (minutes into the future).
        Passed to the optimiser as a hint; interpretation is solver-specific.
    replan_on_request : bool
        If ``True``, trigger a full re-plan whenever a new request arrives
        (in addition to arrival-based epochs).
    """

    def __init__(
        self,
        optimiser: Any,
        horizon_minutes: float = 60.0,
        replan_on_request: bool = True,
    ) -> None:
        self.optimiser = optimiser
        self.horizon_minutes = horizon_minutes
        self.replan_on_request = replan_on_request

    # ------------------------------------------------------------------

    def run(
        self,
        initial_route: List[int],
        initial_state: Any,           # VehicleState from greedy_insertion
        event_stream: List[Dict],     # Ordered list of event dicts
    ) -> List[EpochResult]:
        """Execute the rolling-horizon loop over *event_stream*.

        Parameters
        ----------
        initial_route : list[int]
            Full planned route at departure time (node IDs).
        initial_state : VehicleState
            Vehicle state at departure.
        event_stream : list[dict]
            Time-ordered list of events.  Each dict should have at least:
            ``{"time": float, "type": "arrival"|"request", ...}``.

        Returns
        -------
        list[EpochResult]
            One record per decision epoch for logging and analysis.

        TODO: implement full epoch loop once state-transition models are ready.
        """
        history: List[EpochResult] = []
        remaining_route = list(initial_route)
        state = initial_state
        epoch = 0

        for event in event_stream:
            epoch += 1
            event_type = event.get("type", "unknown")

            # TODO: advance vehicle state to event["time"] using the
            #       stochastic travel-time model
            # TODO: handle "arrival" events — update SOC, payload, time
            # TODO: handle "request" events — call self.optimiser.insert(...)
            # TODO: handle "schedule" epochs — call self.optimiser.solve(...)

            result = EpochResult(
                epoch=epoch,
                trigger=event_type,
                route_before=list(remaining_route),
                route_after=list(remaining_route),   # updated by optimiser
                soc_at_epoch=getattr(state, "soc", float("nan")),
                payload_at_epoch=getattr(state, "payload", float("nan")),
                elapsed_time=event.get("time", 0.0),
                notes="Stub epoch — full implementation pending.",
            )
            history.append(result)

        return history
