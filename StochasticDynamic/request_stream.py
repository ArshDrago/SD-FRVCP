"""
request_stream.py
-----------------
Dynamic-request generator for the SD-FRVCP.

This module simulates an incoming stream of customer requests that arrive
while the vehicle is en route.  Each request is classified into one of the
seven SD-FRVCP cases (see StochasticDynamic/README.md) based on:

* The request type (Return, Delivery, Exchange).
* Whether the required item is already on board the vehicle.
* Whether a depot detour is necessary.

The generator supports:
* **Poisson arrival process** — requests arrive at rate λ (requests/hour).
* **Case-probability weights** — control the mix of request types.
* **Random demand weights** — payload of each request drawn from a
  user-specified distribution.

Usage
-----
>>> from StochasticDynamic.request_stream import RequestStream
>>> stream = RequestStream(
...     route_duration_min=240,
...     arrival_rate=2.0,
...     seed=42,
... )
>>> events = stream.generate()
>>> for req in events:
...     print(req.arrival_time, req.case, req.demand_weight)
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Case enumeration
# ---------------------------------------------------------------------------

class RequestCase(IntEnum):
    """SD-FRVCP dynamic-request case numbers."""
    RETURN_ONLY = 1
    DELIVERY_ON_BOARD = 2
    INVENTORY_READY_DELIVERY = 3
    INVENTORY_READY_EXCHANGE = 4
    DEPOT_DEPENDENT_DELIVERY = 5
    DEPOT_DEPENDENT_EXCHANGE = 6
    REJECTED = 7


# ---------------------------------------------------------------------------
# Request data class
# ---------------------------------------------------------------------------

@dataclass
class DynamicRequest:
    """A single dynamic customer request.

    Attributes
    ----------
    request_id : str
        Unique identifier (e.g. "REQ-0042").
    case : RequestCase
        SD-FRVCP case classification.
    arrival_time : float
        Simulation time (minutes) at which the request arrives.
    delivery_node : Optional[int]
        Node ID for item delivery (Cases 2–6).
    pickup_node : Optional[int]
        Node ID for return/pickup (Cases 1, 4, 6).
    depot_node : Optional[int]
        Intermediate depot node (Cases 5–6).
    demand_weight : float
        Net payload change (kg).  Positive = pickup, negative = delivery.
    service_time : float
        Service time at the customer node (minutes).
    """

    request_id: str
    case: RequestCase
    arrival_time: float
    delivery_node: Optional[int] = None
    pickup_node: Optional[int] = None
    depot_node: Optional[int] = None
    demand_weight: float = 0.0
    service_time: float = 5.0


# ---------------------------------------------------------------------------
# Request stream generator
# ---------------------------------------------------------------------------

class RequestStream:
    """Generates a Poisson stream of dynamic customer requests.

    Parameters
    ----------
    route_duration_min : float
        Total expected route duration in minutes.  Requests arrive only
        within [0, route_duration_min].
    arrival_rate : float
        Mean number of requests per hour (Poisson process).
    case_weights : dict, optional
        Probability weights for each case 1–6.  Must sum to 1.  Defaults
        to a uniform distribution.
    demand_mean : float
        Mean demand weight per request (kg).
    demand_std : float
        Standard deviation of demand weight (kg).
    depot_node : int, optional
        Node ID of the depot, used for Cases 5 and 6.
    customer_nodes : list[int], optional
        Pool of node IDs from which new customer nodes are sampled.
    seed : int, optional
        Random seed for reproducibility.
    """

    _DEFAULT_CASE_WEIGHTS: Dict[RequestCase, float] = {
        RequestCase.RETURN_ONLY: 0.15,
        RequestCase.DELIVERY_ON_BOARD: 0.25,
        RequestCase.INVENTORY_READY_DELIVERY: 0.15,
        RequestCase.INVENTORY_READY_EXCHANGE: 0.15,
        RequestCase.DEPOT_DEPENDENT_DELIVERY: 0.15,
        RequestCase.DEPOT_DEPENDENT_EXCHANGE: 0.15,
    }

    def __init__(
        self,
        route_duration_min: float,
        arrival_rate: float = 1.0,
        case_weights: Optional[Dict[RequestCase, float]] = None,
        demand_mean: float = 20.0,
        demand_std: float = 5.0,
        depot_node: int = 0,
        customer_nodes: Optional[List[int]] = None,
        seed: Optional[int] = None,
    ) -> None:
        self.route_duration_min = route_duration_min
        self.arrival_rate = arrival_rate
        self.case_weights = case_weights or dict(self._DEFAULT_CASE_WEIGHTS)
        self.demand_mean = demand_mean
        self.demand_std = demand_std
        self.depot_node = depot_node
        self.customer_nodes = customer_nodes or list(range(1, 20))
        self._rng = random.Random(seed)

        # Validate weights
        total = sum(self.case_weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(
                f"case_weights must sum to 1.0, got {total:.4f}."
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self) -> List[DynamicRequest]:
        """Generate a Poisson stream of dynamic requests.

        Returns
        -------
        list[DynamicRequest]
            Time-ordered list of requests (arrival_time ascending).
        """
        arrival_times = self._poisson_arrivals()
        requests: List[DynamicRequest] = []

        for i, t in enumerate(arrival_times):
            case = self._sample_case()
            req = self._build_request(
                request_id=f"REQ-{i:04d}",
                case=case,
                arrival_time=t,
            )
            requests.append(req)

        return requests

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _poisson_arrivals(self) -> List[float]:
        """Generate Poisson inter-arrival times over the route horizon."""
        rate_per_min = self.arrival_rate / 60.0
        arrivals: List[float] = []
        t = 0.0
        while True:
            inter = self._rng.expovariate(rate_per_min)
            t += inter
            if t > self.route_duration_min:
                break
            arrivals.append(round(t, 4))
        return arrivals

    def _sample_case(self) -> RequestCase:
        """Sample a request case according to case_weights."""
        cases = list(self.case_weights.keys())
        weights = [self.case_weights[c] for c in cases]
        return self._rng.choices(cases, weights=weights, k=1)[0]

    def _build_request(
        self,
        request_id: str,
        case: RequestCase,
        arrival_time: float,
    ) -> DynamicRequest:
        """Build a DynamicRequest for the given case."""
        demand = max(0.0, self._rng.gauss(self.demand_mean, self.demand_std))
        cust_node = self._rng.choice(self.customer_nodes)

        delivery_node: Optional[int] = None
        pickup_node: Optional[int] = None
        depot_node_val: Optional[int] = None

        if case == RequestCase.RETURN_ONLY:
            pickup_node = cust_node
            demand = +demand  # weight added to vehicle
        elif case in (RequestCase.DELIVERY_ON_BOARD,
                      RequestCase.INVENTORY_READY_DELIVERY):
            delivery_node = cust_node
            demand = -demand  # weight removed from vehicle
        elif case == RequestCase.INVENTORY_READY_EXCHANGE:
            delivery_node = cust_node
            pickup_node = cust_node  # same node: deliver and collect
            demand = 0.0             # approximately net-zero
        elif case == RequestCase.DEPOT_DEPENDENT_DELIVERY:
            delivery_node = cust_node
            depot_node_val = self.depot_node
            demand = -demand
        elif case == RequestCase.DEPOT_DEPENDENT_EXCHANGE:
            delivery_node = cust_node
            pickup_node = cust_node
            depot_node_val = self.depot_node
            demand = 0.0

        return DynamicRequest(
            request_id=request_id,
            case=case,
            arrival_time=arrival_time,
            delivery_node=delivery_node,
            pickup_node=pickup_node,
            depot_node=depot_node_val,
            demand_weight=demand,
        )
