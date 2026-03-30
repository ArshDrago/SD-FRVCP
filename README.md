# SD-FRVCP — Stochastic Fixed-Route Vehicle Charging Problem

## Overview

**S-FRVCP** extends the classical deterministic Fixed-Route Vehicle Charging Problem (FRVCP) to
handle real-world uncertainty.  Given a fixed delivery route for an electric vehicle, the solver
determines *where* and *how much* to charge at en-route charging stations so as to minimize the
**expected total cost** — electricity cost plus a soft-deadline tardiness penalty — subject to a
battery safety constraint.

### Stochastic Components

| Component | Model |
|---|---|
| Travel speed | `speed_k ~ N(v_base, σ_k · v_base)` per arc |
| Energy coefficient | `alpha_k ~ alpha_base · (1 + N(0, γ_k))` per arc |
| Energy consumption | `e_k = alpha_k · (m_veh + w_k) · d_k` per arc |
| Charging queue wait | `queue_wait_c ~ Exponential(λ_type)` per CS |

### Solution Methods

* **Exact Solver** (`exact_solver.py`) — backward-induction DP (EOTARG style) over Monte Carlo
  scenarios: O(N · n_cs) per scenario.
* **Heuristic Solver** (`heuristic_solver.py`) — greedy forward pass with nearest-CS detour; much
  faster, suitable for large N.

Both solvers share the same Monte Carlo wrapper and output format.

---

## Directory Structure

```
SD-FRVCP/
├── preprocess_instance.py   # XML → instance file converter
├── exact_solver.py          # Stochastic backward-induction DP solver
├── heuristic_solver.py      # Stochastic greedy heuristic solver
├── run.sh                   # End-to-end pipeline script
├── requirements.txt         # Python dependencies
│
├── montoya/                 # Place Montoya XML datasets here
│   └── .gitkeep
│
├── instances/               # Auto-generated instance files (git-ignored)
│   └── .gitkeep
│
└── result/                  # Auto-generated result files (git-ignored)
    └── .gitkeep
```

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Download the Montoya dataset and place it:
#    montoya/tc2c320s38ct4.xml
#    Dataset: https://w1.cirrelt.ca/~vidalt/en/VRP-resources.html

# 3. Run the full pipeline (10 customers, 5 CS, auto-scaled deadline)
bash run.sh 10 5

# Or with all arguments explicit (D and TR are in HOURS):
bash run.sh 10 5 montoya/tc2c320s38ct4.xml 0.000025 25 5 50.0 100 0.05
```

On Windows (PowerShell):

```powershell
# Auto-scaled deadline
.\run.ps1 -N 10 -N_CS 5

# All parameters explicit
.\run.ps1 -N 10 -N_CS 5 -D 25 -TR 5 -RHO 50.0 -NUM_SCENARIOS 100 -EPSILON 0.05

# Large run: 100 customers, 38 CS, custom deadline
.\run.ps1 -N 100 -N_CS 38 -D 400 -TR 13 -RHO 75.0 -NUM_SCENARIOS 500 -EPSILON 0.03
```

Results are written to `result/stochastic_exact_N10_S100.txt` and
`result/stochastic_heuristic_N10_S100.txt`.

---

## Configuration

All scripts share the same nine CLI arguments (in order):

| # | Argument | Default | Description |
|---|---|---|---|
| 1 | `N` | 10 | Number of customers in the route |
| 2 | `n_cs` | 5 | Number of charging stations to include |
| 3 | `xml_path` | `montoya/tc2c320s38ct4.xml` | Path to Montoya XML dataset |
| 4 | `cons_rate` | 0.000025 | Base energy consumption (kWh/km/kg) |
| 5 | `D` | auto (2.5 × N hours) | Hard time deadline (**hours**; e.g. N=10 → 25 h) |
| 6 | `Tr` | auto (D / 5 hours) | Tardiness reference time (**hours**; e.g. N=10 → 5 h) |
| 7 | `rho` | 50.0 | Tardiness penalty coefficient ($/min) |
| 8 | `num_scenarios` | 100 | Number of Monte Carlo scenarios |
| 9 | `epsilon` | 0.05 | Safety margin fraction (heuristic only) |

> **Note:** `D` and `Tr` are always specified and passed in **hours**.  The Python solvers
> convert them to minutes internally (`D_min = D_hours × 60`).  When omitted from
> `run.ps1` / `run.sh`, they are auto-scaled: `D = 2.5 × N` hours, `Tr = D / 5` hours.

The preprocessor (`preprocess_instance.py`) only uses args 1–3.

---

## Instance File Format

`preprocess_instance.py` writes `instances/instance_N{N}.txt` in the following format:

```
Line 1 : N n_cs
Line 2 : route node IDs (space-separated)
Line 3 : residual loads w[k] (space-separated floats, kg)
Line 4 : alpha_ij per-leg vector (space-separated floats)
Line 5 : sigma_speed_ij per-leg vector (space-separated floats)
Line 6 : gamma_ij per-leg vector (space-separated floats)
Line 7 : queue_lambda_slow queue_lambda_normal queue_lambda_fast
Line 8 : speed (km/min)
Line 9 : B_max (kWh)
Line 10: cons_rate (kWh/km/kg)
Line 11: m_veh (empty vehicle mass, kg)
Line 12: CS node IDs (space-separated)
Line 13+: CS coordinates "cs_id x y charge_fn_type" (one per line)
```

The energy formula used by both solvers is:

```
e_k = alpha_k * (m_veh + w_k) * d_k
```

where `m_veh = 3500` kg is the empty vehicle mass, `w_k` is the residual cargo payload on leg k,
and `d_k` is the arc length.  Customer payloads are synthetic (uniform random 20–100 kg, seed 12345).

**Battery capacity**: The Montoya XML reports `16000 Wh = 16 kWh`, but this is far too small for
the load-dependent energy model — a full route consumes ~74 kWh with `m_veh = 3500 kg`, draining
a 16 kWh battery after only 2 legs.  The preprocessor therefore overrides the XML value and uses
`B_max = 77.75 kWh` (matching the MTP-2 reference implementation), giving enough capacity for a
complete route with charging detours.

---

## Dataset

This implementation uses the **Montoya et al. (2017)** E-VRPTW benchmark instances.

> Montoya, A., Guéret, C., Mendoza, J. E., & Villegas, J. G. (2017).
> *The electric vehicle routing problem with nonlinear charging functions.*
> Transportation Research Part B, 103, 87–110.

Download the XML instances from the CIRRELT VRP resources page and place them in the `montoya/`
folder.  The default instance used is `tc2c320s38ct4.xml`.

---

## MTech Thesis

This codebase was developed as part of an MTech thesis on stochastic optimisation for electric
vehicle routing.  The S-FRVCP formulation, solution methods, and computational experiments are
described in the thesis document.
