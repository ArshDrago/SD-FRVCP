#!/usr/bin/env python3
"""
run_milp.py
-----------
Entry-point script: solve an FRVCP instance with the MILP formulation.

Usage
-----
    python DOM/scripts/run_milp.py --instance DOM/data/small_instance.json

TODO: implement once FRVCPModel.solve() is complete.
"""

import argparse
import json
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Solve an FRVCP instance using the MILP formulation."
    )
    parser.add_argument(
        "--instance",
        required=True,
        type=Path,
        help="Path to the problem-instance JSON file.",
    )
    parser.add_argument(
        "--time-limit",
        type=float,
        default=300.0,
        help="Solver time limit in seconds (default: 300).",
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

    # TODO: uncomment once FRVCPModel is implemented
    # from DOM.milp_formulation import FRVCPModel
    # from DOM.result_parser import ResultParser
    #
    # model = FRVCPModel(instance, time_limit=args.time_limit)
    # result = model.solve()
    # print(f"Status       : {result.status}")
    # print(f"Total cost   : {result.total_cost:.4f}")
    # print(f"Completion   : {result.route_completion_time:.1f} min")
    #
    # if args.output:
    #     rp = ResultParser()
    #     rp.to_json([result], args.output, labels=["MILP"])
    #     print(f"Results written to {args.output}")

    print("run_milp.py: MILP solver not yet implemented.  See DOM/milp_formulation.py.")


if __name__ == "__main__":
    main()
