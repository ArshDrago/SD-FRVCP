# S-FRVCP: Stochastic Fixed-Route Vehicle Charging Problem
# End-to-end runner script for Windows PowerShell
#
# Usage:
#   .\run.ps1 [N] [N_CS] [XML] [CONS_RATE] [D] [TR] [RHO] [NUM_SCENARIOS] [EPSILON]
#
# Defaults (used when arguments are omitted):
#   N=10, N_CS=5, XML=montoya/tc2c320s38ct4.xml
#   CONS_RATE=0.000025, D=1500, TR=300
#   RHO=50.0, NUM_SCENARIOS=100, EPSILON=0.05

param(
    [int]   $N            = 10,
    [int]   $N_CS         = 5,
    [string]$XML          = "montoya/tc2c320s38ct4.xml",
    [double]$CONS_RATE    = 0.000025,
    [double]$D            = 1500,
    [double]$TR           = 300,
    [double]$RHO          = 50.0,
    [int]   $NUM_SCENARIOS = 100,
    [double]$EPSILON      = 0.05
)

$ErrorActionPreference = "Stop"

Write-Host "=== S-FRVCP Pipeline ==="
Write-Host "Nodes: $N, CS: $N_CS, Scenarios: $NUM_SCENARIOS"
Write-Host "XML: $XML"
Write-Host "Cons rate: $CONS_RATE, Deadline D: $D, Tr: $TR, Rho: $RHO"
Write-Host "Epsilon: $EPSILON"

Write-Host ""
Write-Host "--- Step 1: Preprocessing ---"
python preprocess_instance.py $N $N_CS $XML
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "--- Step 2: Exact Solver (Stochastic DP) ---"
python exact_solver.py $N $N_CS $XML $CONS_RATE $D $TR $RHO $NUM_SCENARIOS $EPSILON
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "--- Step 3: Heuristic Solver (Stochastic Greedy) ---"
python heuristic_solver.py $N $N_CS $XML $CONS_RATE $D $TR $RHO $NUM_SCENARIOS $EPSILON
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "=== Done. Results in result/ folder ==="
