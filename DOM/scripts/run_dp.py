#!/usr/bin/env python3
"""
run_dp.py
---------
Entry-point script: solve an FRVCP instance with the DP (EOTARG) solver.

Usage
-----
    python DOM/scripts/run_dp.py --instance DOM/data/small_instance.json

TODO: implement once DPSolver.solve() is complete.
"""

import argparse
import json
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Solve an FRVCP instance using the DP (EOTARG) solver."
    )
    parser.add_argument(
        "--instance",
        required=True,
        type=Path,
        help="Path to the problem-instance JSON file.",
    )
    parser.add_argument(
        "--b-steps",
        type=int,
        default=200,
        help="Battery SOC discretisation steps (default: 200).",
    )
    parser.add_argument(
        "--t-steps",
        type=int,
        default=300,
        help="Time discretisation steps (default: 300).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write the solution JSON.",
    )
    args = parser.parse_args()

    if not args.instance.exists():
        print(f"ERROR: instance file not found: {args.instance}", file=sys.stderr)
        sys.exit(1)

    with args.instance.open() as fh:
        instance = json.load(fh)

    # TODO: uncomment once DPSolver is implemented
    # from DOM.dp_solver import DPSolver
    # from DOM.result_parser import ResultParser
    #
    # solver = DPSolver(instance, b_steps=args.b_steps, t_steps=args.t_steps)
    # result = solver.solve()
    # print(f"Status       : {result.status}")
    # print(f"Optimal cost : {result.optimal_cost:.4f}")
    #
    # if args.output:
    #     rp = ResultParser()
    #     rp.to_json([result], args.output, labels=["DP"])
    #     print(f"Results written to {args.output}")

    print("run_dp.py: DP solver not yet implemented.  See DOM/dp_solver.py.")


if __name__ == "__main__":
    main()
