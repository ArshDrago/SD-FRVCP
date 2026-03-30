#!/bin/bash
# S-FRVCP: Stochastic Fixed-Route Vehicle Charging Problem
# End-to-end runner script
#
# Usage:
#   bash run.sh [N] [N_CS] [XML] [CONS_RATE] [D] [TR] [RHO] [NUM_SCENARIOS] [EPSILON]
#
# Defaults (used when arguments are omitted):
#   N=10, N_CS=5, XML=montoya/tc2c320s38ct4.xml
#   CONS_RATE=0.000025, RHO=50.0, NUM_SCENARIOS=100, EPSILON=0.05
#
# Auto-scaling (applied when D / TR are NOT explicitly provided):
#   D  = 150 * N   (e.g. N=10 -> D=1500, N=50 -> D=7500, N=100 -> D=15000)
#   TR = D / 5     (e.g. N=10 -> TR=300,  N=50 -> TR=1500, N=100 -> TR=3000)

set -e

N=${1:-10}
N_CS=${2:-5}
XML=${3:-montoya/tc2c320s38ct4.xml}
CONS_RATE=${4:-0.000025}
D_ARG=${5:-}
TR_ARG=${6:-}
RHO=${7:-50.0}
NUM_SCENARIOS=${8:-100}
EPSILON=${9:-0.05}

# Auto-scale D and TR when not explicitly provided
if [ -z "$D_ARG" ]; then
    D=$((150 * N))
    D_AUTO=1
else
    D=$D_ARG
    D_AUTO=0
fi

if [ -z "$TR_ARG" ]; then
    TR=$((D / 5))
    TR_AUTO=1
else
    TR=$TR_ARG
    TR_AUTO=0
fi

echo "=== S-FRVCP Pipeline ==="
echo "Nodes (N): $N  |  Charging Stations (N_CS): $N_CS"
echo "XML: $XML"
echo "Cons rate: $CONS_RATE  |  Deadline D: $D  |  Tr: $TR  |  Rho: $RHO"
echo "Scenarios: $NUM_SCENARIOS  |  Epsilon: $EPSILON"
if [ "$D_AUTO" -eq 1 ]; then
    echo "(D auto-scaled: 150 x $N = $D)"
fi
if [ "$TR_AUTO" -eq 1 ]; then
    echo "(TR auto-scaled: D / 5 = $TR)"
fi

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
