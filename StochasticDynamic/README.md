# StochasticDynamic — SD-FRVCP Core Research Module

This folder contains the core research code for the **Stochastic and Dynamic
Fixed-Route Vehicle Charging Problem (SD-FRVCP)**.

---

## Research Context

Classical FRVCP and its DP/MILP solutions assume that a vehicle follows a
**fixed, fully known route** with **deterministic** travel times, energy
consumption, and demand.

SD-FRVCP relaxes both assumptions simultaneously:

| Dimension | Classical FRVCP | SD-FRVCP |
|-----------|----------------|----------|
| Travel time | Deterministic | Stochastic (traffic-dependent speed) |
| Energy | Deterministic | Stochastic (speed + payload noise) |
| Requests | Fixed a priori | Dynamic arrivals during execution |
| Charging wait | Zero / known | Stochastic queue (heterogeneous chargers) |
| Objective | Min charging cost | Min **expected** (charging cost + tardiness) |

---

## Module Overview

| File | Description |
|------|-------------|
| `request_stream.py` | Dynamic-request generator — produces the 7 SD-FRVCP cases |
| `dynamic_router.py` | Insertion feasibility checker and route updater |
| `stochastic_simulator.py` | Monte-Carlo simulation environment |
| `scenario_samples.py` | Scenario-generation utilities for benchmarking |
| `utils.py` | Shared stochastic helpers (distributions, chance-constraint tools) |

---

## The Seven Dynamic-Request Cases

When a new customer request arrives while the vehicle is en route, it is
classified into one of seven cases:

| Case | Type | Description | Extra stops |
|------|------|-------------|-------------|
| 1 | Return (R) | Pick up a return from the customer | +1 (pickup) |
| 2 | Delivery (D) — on-board stock | Item is already on the vehicle | +1 (delivery) |
| 3 | Inventory-Ready Delivery (D) | Spare stock on truck (e.g. cancellation) | +1 (delivery) |
| 4 | Inventory-Ready Exchange (D+R) | Deliver new item, collect old | +2 (delivery + pickup) |
| 5 | Depot-Dependent Delivery (P+D) | Item not on truck — detour to depot first | +2 (depot + delivery) |
| 6 | Depot-Dependent Exchange (P+D+R) | Fetch from depot, deliver, collect return | +3 (depot + delivery + pickup) |
| 7 | Rejection | Request is infeasible — battery or deadline violated | 0 |

---

## Mathematical Formulation (Summary)

### Stochastic Energy Model

Expected arc energy (kWh):

    μ_ij(w) = d_ij · [α_ij · (M_veh + w) + β_ij]

Variance:

    σ²_ij(w) = d_ij · γ_ij · (M_veh + w)²

### Battery Chance Constraint

    (b_i − μ_ij) − Φ⁻¹(1−ε) · √(Δ_i + σ²_ij) ≥ B_min

where Δ_i is the accumulated energy variance and ε is the risk tolerance
(e.g., 5% for a 95% confidence level).

### Objective

    min Z = Σ_{s,k} β_{sk} · q_{sk}  +  ρ · τ_late

See the LaTeX formulation document for full notation and all constraints.

---

## Planned Research Extensions

- [ ] Implement chance-constraint evaluation in `stochastic_simulator.py`
- [ ] Add scenario-tree approach for multi-stage stochastic decisions
- [ ] Integrate with rolling-horizon controller in `Heuristic/rolling_horizon.py`
- [ ] Benchmark against DOM deterministic baselines
- [ ] Add charger-availability model (Bernoulli / Markov on/off)

---

## References

> **TODO:** Add paper links once preprint is available.

* SD-FRVCP formulation — this project
* Laporte et al. — Dynamic vehicle routing survey
* Bent & Van Hentenryck — Scenario-based approaches for online VRP
