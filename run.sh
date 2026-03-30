#!/bin/bash
# S-FRVCP: Stochastic Fixed-Route Vehicle Charging Problem
# End-to-end runner script
#
# Usage:
#   bash run.sh [N] [N_CS] [XML] [CONS_RATE] [D] [TR] [RHO] [NUM_SCENARIOS] [EPSILON]
#
# Defaults (used when arguments are omitted):
#   N=10, N_CS=5, XML=montoya/tc2c320s38ct4.xml
#   CONS_RATE=0.000025, D=1500, TR=300
#   RHO=50.0, NUM_SCENARIOS=100, EPSILON=0.05

set -e

N=${1:-10}
N_CS=${2:-5}
XML=${3:-montoya/tc2c320s38ct4.xml}
CONS_RATE=${4:-0.000025}
D=${5:-1500}
TR=${6:-300}
RHO=${7:-50.0}
NUM_SCENARIOS=${8:-100}
EPSILON=${9:-0.05}

echo "=== S-FRVCP Pipeline ==="
echo "Nodes: $N, CS: $N_CS, Scenarios: $NUM_SCENARIOS"
echo "XML: $XML"
echo "Cons rate: $CONS_RATE, Deadline D: $D, Tr: $TR, Rho: $RHO"
echo "Epsilon: $EPSILON"

echo ""
echo "--- Step 1: Preprocessing ---"
python3 preprocess_instance.py $N $N_CS $XML

echo ""
echo "--- Step 2: Exact Solver (Stochastic DP) ---"
python3 exact_solver.py $N $N_CS $XML $CONS_RATE $D $TR $RHO $NUM_SCENARIOS $EPSILON

echo ""
echo "--- Step 3: Heuristic Solver (Stochastic Greedy) ---"
python3 heuristic_solver.py $N $N_CS $XML $CONS_RATE $D $TR $RHO $NUM_SCENARIOS $EPSILON

echo ""
echo "=== Done. Results in result/ folder ==="
