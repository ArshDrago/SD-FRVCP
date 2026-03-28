# Heuristic Methods for SD-FRVCP

This folder contains fast heuristic algorithms for the Fixed-Route Vehicle Charging Problem
(FRVCP) and its stochastic/dynamic extension (SD-FRVCP).

Heuristics are designed for cases where an optimal solution is too expensive to compute in
real time — for example, when a new dynamic request arrives and a re-routing decision must
be made within seconds.

---

## Module Overview

| File | Description |
|------|-------------|
| `greedy_insertion.py` | Greedy cheapest-insertion heuristic for static and dynamic FRVCP |
| `metaheuristic.py` | Metaheuristic framework (placeholder for SA, GA, or ALNS variants) |
| `rolling_horizon.py` | Rolling-horizon / receding-horizon re-optimisation loop |
| `utils.py` | Shared utilities: graph helpers, cost functions, feasibility checks |

---

## Heuristic Approaches in the SD-FRVCP Context

### Greedy Insertion
For each new dynamic request, evaluate all feasible insertion positions in the remaining
(unvisited) route and select the one with minimum **marginal charging + tardiness cost**.
Time complexity: O(n) per request arrival, making it suitable for real-time dispatch.

### Metaheuristic Search
When the greedy solution is insufficient (e.g., multiple concurrent requests), a
metaheuristic (Simulated Annealing, Genetic Algorithm, or Adaptive Large Neighbourhood
Search) can re-optimise the entire remaining route.  The `metaheuristic.py` module provides
a generic interface so different backends can be plugged in.

### Rolling Horizon
The vehicle operates over a planning horizon that slides forward as it completes stops.
The `rolling_horizon.py` module re-solves the FRVCP sub-problem at each decision epoch,
allowing the solver to react to new information (updated traffic, new requests, SOC readings)
without re-solving the full problem from scratch.

---

## Problem Instances

Sample instances live in `instances/`.  Each file is a JSON document describing:

* Node coordinates and identifiers
* Arc distances and base travel times
* Charging station locations and charger types
* Customer demands and time windows

See `instances/README.md` for the exact file schema.

---

## TODO

- [ ] Implement `GreedyInsertion.insert()` for all 7 dynamic-request cases
- [ ] Benchmark against DOM baselines on standard instances
- [ ] Add parameter-tuning utilities for metaheuristic operators
- [ ] Integrate stochastic energy model from `StochasticDynamic/`
