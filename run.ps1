# S-FRVCP: Stochastic Fixed-Route Vehicle Charging Problem
# End-to-end runner script for Windows PowerShell
#
# Usage:
#   .\run.ps1 [-N <int>] [-N_CS <int>] [-XML <path>] [-CONS_RATE <float>]
#             [-D <float>] [-TR <float>] [-RHO <float>]
#             [-NUM_SCENARIOS <int>] [-EPSILON <float>]
#
# Defaults (used when arguments are omitted):
#   N=10, N_CS=5, XML=montoya/tc2c320s38ct4.xml
#   CONS_RATE=0.000025, RHO=50.0, NUM_SCENARIOS=100, EPSILON=0.05
#
# D and TR are specified in HOURS.
#
# Auto-scaling (applied when -D / -TR are NOT explicitly provided):
#   D  = 2.5 * N   hours (e.g. N=10 -> D=25h, N=50 -> D=125h, N=100 -> D=250h)
#   TR = D / 5     hours (e.g. N=10 -> TR=5h,  N=50 -> TR=25h, N=100 -> TR=50h)

param(
    [int]   $N            = 10,
    [int]   $N_CS         = 5,
    [string]$XML          = "montoya/tc2c320s38ct4.xml",
    [double]$CONS_RATE    = 0.000025,
    [double]$D            = 0,    # sentinel; auto-scaled below if not supplied by caller
    [double]$TR           = 0,    # sentinel; auto-scaled below if not supplied by caller
    [double]$RHO          = 50.0,
    [int]   $NUM_SCENARIOS = 100,
    [double]$EPSILON      = 0.05
)

$ErrorActionPreference = "Stop"

# Auto-scale D and TR when not explicitly provided by the caller
if (-not $PSBoundParameters.ContainsKey('D')) {
    $D = 2.5 * $N
}
if (-not $PSBoundParameters.ContainsKey('TR')) {
    $TR = [math]::Round($D / 5, 2)
}

Write-Host "=== S-FRVCP Pipeline ==="
Write-Host "Nodes (N): $N  |  Charging Stations (N_CS): $N_CS"
Write-Host "XML: $XML"
Write-Host "Cons rate: $CONS_RATE  |  Deadline D: ${D}h  |  Tr: ${TR}h  |  Rho: $RHO"
Write-Host "Scenarios: $NUM_SCENARIOS  |  Epsilon: $EPSILON"
if (-not $PSBoundParameters.ContainsKey('D')) {
    Write-Host "(D auto-scaled: 2.5 x $N = ${D}h)"
}
if (-not $PSBoundParameters.ContainsKey('TR')) {
    Write-Host "(TR auto-scaled: D / 5 = ${TR}h)"
}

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
