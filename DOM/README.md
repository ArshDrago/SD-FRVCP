# DOM — Deterministic Optimisation Methods for FRVCP

This folder contains exact and deterministic optimisation approaches for the
Fixed-Route Vehicle Charging Problem (FRVCP), serving as the performance
baseline against which heuristic and stochastic-dynamic methods are evaluated.

---

## Module Overview

| File | Description |
|------|-------------|
| `milp_formulation.py` | MILP model for FRVCP-MEBR using PuLP (or CPLEX via `docplex`) |
| `dp_solver.py` | Backward-recursion Dynamic Programming (EOTARG) solver |
| `result_parser.py` | Parses solver output, extracts KPIs, formats results |
| `utils.py` | Shared helpers: PWL charging curves, state-space builders |

---

## Approach

### MILP Formulation
Models the exact FRVCP as a Mixed-Integer Linear Programme.  Key features:

* **Piecewise-linear (PWL) charging curves** — non-linear battery physics
  linearised with a segment-based approximation.
* **Load-dependent energy consumption** — `e_ij(w) = d_ij · (α·(M_veh + w) + β)`.
* **Heterogeneous charger types** — binary assignment of charger type at each
  station visit.
* **Big-M time and energy flow constraints**.

Solver backend: [PuLP](https://coin-or.github.io/pulp/) (open-source default)
or IBM CPLEX (via `docplex`) for larger instances.

### Dynamic Programming (EOTARG)
Backward-recursion DP over a discretised `(battery, time)` state space.
State transitions follow piecewise-linear charging logic.  Scales well to
instances with many charging stations.

---

## Data

Sample instance files and experimental datasets live in `data/`.  XML files
(e.g., `tc2c320s38ct4.xml`) follow the standard FRVCP benchmark format used
in the literature.

---

## Running Experiments

```bash
# MILP solver
python DOM/scripts/run_milp.py --instance DOM/data/small_instance.json

# DP solver
python DOM/scripts/run_dp.py --instance DOM/data/small_instance.json
```

---

## TODO

- [ ] Port MILP formulation from `MILP.ipynb` into `milp_formulation.py`
- [ ] Port EOTARG solver from `EOTARG.ipynb` into `dp_solver.py`
- [ ] Add result-comparison script vs. heuristic solutions
- [ ] Provide at least one worked example in `data/`
