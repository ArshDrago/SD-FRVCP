# SD-FRVCP — Stochastic and Dynamic Fixed-Route Vehicle Charging Problem

## Research Overview

**SD-FRVCP** (Stochastic and Dynamic Fixed-Route Vehicle Charging Problem) extends the classical
deterministic FRVCP to handle real-world uncertainty and dynamic customer requests.

The classical FRVCP asks: given a fixed delivery route and a fleet of electric vehicles, where and
how much should each vehicle charge to minimise total charging cost while respecting battery and
time-window constraints?  SD-FRVCP adds:

* **Stochastic travel times** — vehicle speed is traffic-dependent and modelled as a random variable.
* **Stochastic energy consumption** — load-dependent consumption with a quadratic speed term and
  zero-mean noise.
* **Stochastic charging queues** — heterogeneous charger types (Slow / Normal / Fast) with random
  wait times.
* **Dynamic customer requests** — new delivery, return, or exchange requests arrive while the
  vehicle is en route and must be inserted (or rejected) in real time.

The objective is to **minimise expected total expenditure** — charging cost plus soft-deadline
tardiness penalty — subject to:

1. A **chance constraint** on battery safety (`P(SOC ≥ B_min) ≥ 1 − ε`).
2. A **hard deadline** on total route time.
3. **Capacity** and **precedence** constraints induced by dynamic request types.

Seven distinct dynamic-request cases are supported (see `StochasticDynamic/README.md`).

---

## Repository Structure

```
SD-FRVCP/
│
├── Heuristic/                  # Fast heuristic solvers for FRVCP variants
│   ├── greedy_insertion.py
│   ├── metaheuristic.py
│   ├── rolling_horizon.py
│   ├── utils.py
│   ├── instances/              # Sample problem-instance files
│   └── README.md
│
├── DOM/                        # Deterministic Optimisation Methods (MILP / DP)
│   ├── milp_formulation.py
│   ├── dp_solver.py
│   ├── result_parser.py
│   ├── utils.py
│   ├── data/                   # Experimental datasets and instance XML files
│   ├── scripts/                # Entry-point scripts for running experiments
│   └── README.md
│
├── StochasticDynamic/          # SD-FRVCP core research code
│   ├── request_stream.py       # Dynamic-request generator (7 cases)
│   ├── dynamic_router.py       # Insertion heuristic & feasibility checker
│   ├── stochastic_simulator.py # Monte-Carlo simulation environment
│   ├── scenario_samples.py     # Scenario-generation utilities
│   ├── utils.py
│   └── README.md
│
└── README.md                   # ← you are here
```

---

## Relevant Papers and References

> **TODO:** Add paper links once preprint / publication is available.

* [ ] SD-FRVCP problem definition and formulation (this project)
* [ ] Keskin & Çatay (2016) — Partial recharge strategies for the EVRPTW
* [ ] Pelletier et al. (2017) — Battery degradation and charging models for EVs
* [ ] Gendreau et al. (1999) — Classical dynamic vehicle routing survey
* [ ] Laporte et al. (2002) — Robust routing under uncertainty

---

## Getting Started

```bash
# (Recommended) create a virtual environment
python -m venv .venv && source .venv/bin/activate

# Install dependencies (requirements.txt forthcoming)
pip install numpy scipy pulp

# Run the deterministic MILP baseline
python DOM/scripts/run_milp.py

# Run the stochastic-dynamic simulator
python StochasticDynamic/stochastic_simulator.py
```

---

## Contributing

Contributions, bug reports, and discussion are welcome.  Please open an issue or pull request.
Follow the per-folder `README.md` files for module-level guidance and TODO markers.
