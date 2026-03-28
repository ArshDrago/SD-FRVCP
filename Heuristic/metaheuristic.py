"""
metaheuristic.py
----------------
Metaheuristic framework for the (Stochastic) Dynamic FRVCP.

Provides a generic ``Metaheuristic`` base class and two placeholder
sub-classes:

* ``SimulatedAnnealing`` — a standard SA with user-supplied neighbour and
  cost functions.
* ``AdaptiveLNS`` — an Adaptive Large Neighbourhood Search skeleton (destroy
  + repair operators, adaptive weight update).

These are designed to be used as a *second-pass* optimiser after the greedy
insertion heuristic has produced an initial feasible solution.

Usage example
-------------
>>> from Heuristic.metaheuristic import SimulatedAnnealing
>>> sa = SimulatedAnnealing(initial_temp=1000, cooling=0.995, max_iter=5000)
>>> best_route = sa.run(initial_route, cost_fn, neighbour_fn)
"""

from __future__ import annotations

import abc
import math
import random
from typing import Callable, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Abstract base class
# ---------------------------------------------------------------------------

class Metaheuristic(abc.ABC):
    """Abstract base for all metaheuristic solvers.

    Sub-classes must implement :meth:`run`.
    """

    @abc.abstractmethod
    def run(
        self,
        initial_solution: List[int],
        cost_fn: Callable[[List[int]], float],
        **kwargs,
    ) -> List[int]:
        """Optimise *initial_solution* using the metaheuristic.

        Parameters
        ----------
        initial_solution : list[int]
            Starting route (list of node IDs).
        cost_fn : callable
            A function ``cost_fn(route) -> float`` that returns the total
            expected cost of a given route.

        Returns
        -------
        list[int]
            Best route found.
        """
        ...


# ---------------------------------------------------------------------------
# Simulated Annealing
# ---------------------------------------------------------------------------

class SimulatedAnnealing(Metaheuristic):
    """Simulated Annealing for route optimisation.

    Parameters
    ----------
    initial_temp : float
        Starting temperature.  Higher values allow wider exploration.
    cooling : float
        Multiplicative cooling factor applied after each iteration (0 < α < 1).
    max_iter : int
        Maximum number of SA iterations.
    seed : int, optional
        Random seed for reproducibility.
    """

    def __init__(
        self,
        initial_temp: float = 1000.0,
        cooling: float = 0.995,
        max_iter: int = 10_000,
        seed: Optional[int] = None,
    ) -> None:
        self.initial_temp = initial_temp
        self.cooling = cooling
        self.max_iter = max_iter
        self._rng = random.Random(seed)

    # ------------------------------------------------------------------

    def run(
        self,
        initial_solution: List[int],
        cost_fn: Callable[[List[int]], float],
        neighbour_fn: Optional[Callable[[List[int]], List[int]]] = None,
        **kwargs,
    ) -> List[int]:
        """Run SA from *initial_solution*.

        Parameters
        ----------
        neighbour_fn : callable, optional
            ``neighbour_fn(route) -> route``.  Defaults to a random 2-opt swap.
        """
        if neighbour_fn is None:
            neighbour_fn = self._two_opt_swap

        current = list(initial_solution)
        best = list(current)
        current_cost = cost_fn(current)
        best_cost = current_cost
        temp = self.initial_temp

        for _ in range(self.max_iter):
            candidate = neighbour_fn(current)
            candidate_cost = cost_fn(candidate)
            delta = candidate_cost - current_cost

            if delta < 0 or self._rng.random() < math.exp(-delta / max(temp, 1e-12)):
                current = candidate
                current_cost = candidate_cost

            if current_cost < best_cost:
                best = list(current)
                best_cost = current_cost

            temp *= self.cooling

        return best

    # ------------------------------------------------------------------

    def _two_opt_swap(self, route: List[int]) -> List[int]:
        """Return a new route with a random 2-opt reversal applied."""
        if len(route) < 4:
            return list(route)
        i, j = sorted(self._rng.sample(range(1, len(route) - 1), 2))
        return route[:i] + route[i:j + 1][::-1] + route[j + 1:]


# ---------------------------------------------------------------------------
# Adaptive Large Neighbourhood Search (ALNS)
# ---------------------------------------------------------------------------

class AdaptiveLNS(Metaheuristic):
    """Adaptive Large Neighbourhood Search (ALNS) skeleton.

    ALNS iterates between *destroy* operators (removing a subset of nodes from
    the route) and *repair* operators (reinserting them).  Operator selection
    probabilities are updated adaptively based on solution-quality improvements.

    TODO: implement destroy/repair operator library and adaptive weight update.
    """

    def __init__(
        self,
        max_iter: int = 1000,
        segment_size: int = 100,
        reaction_factor: float = 0.1,
        seed: Optional[int] = None,
    ) -> None:
        self.max_iter = max_iter
        self.segment_size = segment_size
        self.reaction_factor = reaction_factor
        self._rng = random.Random(seed)

        # TODO: register destroy and repair operators here
        self._destroy_operators: List[Callable] = []
        self._repair_operators: List[Callable] = []

    # ------------------------------------------------------------------

    def run(
        self,
        initial_solution: List[int],
        cost_fn: Callable[[List[int]], float],
        **kwargs,
    ) -> List[int]:
        """Run ALNS from *initial_solution*.

        TODO: complete implementation once operator library is in place.
        """
        raise NotImplementedError(
            "AdaptiveLNS.run() is a stub.  Register destroy/repair operators "
            "and implement the adaptive weight-update loop."
        )

    def _select_operator(self, weights: List[float]) -> int:
        """Roulette-wheel selection over operator *weights*.

        TODO: used internally once operators are registered.
        """
        total = sum(weights)
        r = self._rng.uniform(0, total)
        cumulative = 0.0
        for i, w in enumerate(weights):
            cumulative += w
            if r <= cumulative:
                return i
        return len(weights) - 1
