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
#   D  = 2.5 * N   hours (e.g. N=10 -> D=25h, N=50 -> D=125h, N=100 -> D=250h)
#   TR = D / 5     hours (e.g. N=10 -> TR=5h,  N=50 -> TR=25h, N=100 -> TR=50h)
#
# D and TR are specified in HOURS.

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
    D=$(echo "2.5 * $N" | bc)
    D_AUTO=1
else
    D=$D_ARG
    D_AUTO=0
fi

if [ -z "$TR_ARG" ]; then
    TR=$(echo "$D / 5" | bc -l | xargs printf '%.2f')
    TR_AUTO=1
else
    TR=$TR_ARG
    TR_AUTO=0
fi

echo "=== S-FRVCP Pipeline ==="
echo "Nodes (N): $N  |  Charging Stations (N_CS): $N_CS"
echo "XML: $XML"
echo "Cons rate: $CONS_RATE  |  Deadline D: ${D}h  |  Tr: ${TR}h  |  Rho: $RHO"
echo "Scenarios: $NUM_SCENARIOS  |  Epsilon: $EPSILON"
if [ "$D_AUTO" -eq 1 ]; then
    echo "(D auto-scaled: 2.5 x $N = ${D}h)"
fi
if [ "$TR_AUTO" -eq 1 ]; then
    echo "(TR auto-scaled: D / 5 = ${TR}h)"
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
