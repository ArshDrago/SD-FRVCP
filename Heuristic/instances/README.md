# Problem Instances — Heuristic Module

This folder stores problem-instance files used to benchmark and test the
heuristic algorithms in `Heuristic/`.

## File Format

Each instance is a JSON file with the following top-level keys:

```json
{
  "meta": {
    "name": "instance-name",
    "source": "paper / synthetic",
    "num_customers": 10,
    "num_charging_stations": 3
  },
  "nodes": [
    {
      "id": 0,
      "type": "depot",
      "x": 0.0,
      "y": 0.0,
      "demand_kg": 0.0,
      "service_time_min": 0.0,
      "time_window": [0, 480]
    }
  ],
  "chargers": [
    {
      "station_id": 5,
      "types": ["slow", "normal", "fast"],
      "power_kw": [3.3, 7.4, 50.0],
      "cost_per_kwh": [0.15, 0.22, 0.35],
      "fixed_cost": [0.0, 0.0, 1.5]
    }
  ],
  "vehicle": {
    "b_max_kwh": 60.0,
    "b_min_kwh": 12.0,
    "q_cap_kg": 500.0,
    "m_veh_kg": 2000.0,
    "alpha": 0.0005,
    "beta": 2.5e-7
  },
  "arcs": [
    {"from": 0, "to": 1, "distance_km": 12.3}
  ]
}
```

## Provided Instances

> **TODO:** Add sample instances once the benchmark set is finalised.

| File | Nodes | CS | Source |
|------|---------|----|--------|
| *(none yet)* | — | — | — |

## Generating Synthetic Instances

Use `StochasticDynamic/scenario_samples.py` to generate random instances for
testing the heuristic under stochastic conditions.
