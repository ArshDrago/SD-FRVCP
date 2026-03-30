'''
preprocess_instance.py — S-FRVCP Instance Preprocessor

Reads a Montoya-format XML dataset and generates a structured instance
file used by both exact_solver.py and heuristic_solver.py.

Usage:
    python3 preprocess_instance.py <N> <n_cs> <xml_path>

Arguments:
    N        : number of customers to include in the route
    n_cs     : number of charging stations to include
    xml_path : path to the Montoya XML dataset file

Output:
    instances/instance_N{N}.txt
'''

# ──────────────────────────────────────────────────────────────────────────────
import sys
import os
import math
import random
import xml.etree.ElementTree as ET

# Default consumption rate (kWh/km/kg): derived from MTP-2 (theta_cons_rate = 0.000025).
# The Montoya XML stores a raw Wh/km value (125) that excludes vehicle/cargo mass;
# this per-unit-mass coefficient is the model parameter actually used in the DP.
DEFAULT_CONS_RATE = 0.000025

# Fallback CS type used when a charging-station node has no <custom><cs_type> tag.
DEFAULT_CS_TYPE = 'fast'

# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 1: Configuration and CLI Argument Parsing

Parse the three mandatory positional arguments.  Any missing or malformed
argument causes an informative error and a clean exit.
'''

def parse_args():
    '''Return (N, n_cs, xml_path) from sys.argv.'''
    if len(sys.argv) < 4:
        print("Usage: python3 preprocess_instance.py <N> <n_cs> <xml_path>")
        print("  N        : number of customers")
        print("  n_cs     : number of charging stations")
        print("  xml_path : path to Montoya XML file")
        sys.exit(1)

    try:
        N       = int(sys.argv[1])          # number of customers in the route
        n_cs    = int(sys.argv[2])          # number of charging stations to use
        xml_path = sys.argv[3]              # path to the Montoya XML dataset
    except ValueError as exc:
        print(f"[ERROR] Could not parse arguments: {exc}")
        sys.exit(1)

    if N <= 0:
        print("[ERROR] N must be a positive integer.")
        sys.exit(1)
    if n_cs < 0:
        print("[ERROR] n_cs must be non-negative.")
        sys.exit(1)

    return N, n_cs, xml_path


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 2: Utility — Euclidean Distance

A simple helper used throughout the script.
'''

def euclidean(x1, y1, x2, y2):
    '''Euclidean distance between two 2-D points.'''
    return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 3: Preparing Data from Montoya Dataset

This block defines the Node class and functions to parse the XML file,
extracting node coordinates, charging functions, and fleet parameters.
'''

class Node:
    def __init__(self, node_id, x, y, node_type):
        self.id   = node_id          # Unique identifier from XML
        self.x    = x                # X-coordinate in problem space
        self.y    = y                # Y-coordinate in problem space
        self.type = node_type        # 0=depot, 1=customer, 2=charging station


def parse_xml(xml_path, N, n_cs):
    '''
    Parse the Montoya XML file and return all problem data.

    Returns
    -------
    depot        : Node
    customers    : list[Node]   (first N customer nodes)
    cs_nodes     : list[Node]   (first n_cs charging-station nodes)
    demands      : dict{node_id: float}
    speed        : float  (vehicle speed, km/min)
    B_max        : float  (battery capacity, kWh)
    cons_rate    : float  (energy consumption rate, kWh/km/kg)
    m_veh        : float  (empty vehicle mass, kg)
    charge_fns   : dict{cs_id: list[(battery_level, charging_time)]}
    '''
    if not os.path.exists(xml_path):
        raise FileNotFoundError(
            f'[ERROR] XML file not found: "{xml_path}"\n'
            "        Please download the Montoya dataset and place it in the montoya/ folder.\n"
            '        Example: montoya/tc2c320s38ct4.xml'
        )

    tree = ET.parse(xml_path)            # parse the XML file into an element tree
    root = tree.getroot()                # root element of the XML document

    # ── extract all nodes ──────────────────────────────────────────────────
    all_nodes = []
    for node_elem in root.findall(".//network/nodes/node"):
        node_id   = int(node_elem.get('id'))
        node_type = int(node_elem.get('type'))
        cx        = float(node_elem.find('cx').text)   # X-coordinate
        cy        = float(node_elem.find('cy').text)   # Y-coordinate
        node_obj  = Node(node_id, cx, cy, node_type)
        if node_type == 2:  # CS node: read cs_type from <custom>
            cs_type_elem = node_elem.find(".//custom/cs_type")
            if cs_type_elem is not None:
                node_obj.charge_fn_type = cs_type_elem.text
            else:
                node_obj.charge_fn_type = 'fast'  # fallback if tag missing
        all_nodes.append(node_obj)

    # ── separate by type ──────────────────────────────────────────────────
    depot_list   = [n for n in all_nodes if n.type == 0]   # exactly one depot
    cust_list    = [n for n in all_nodes if n.type == 1]   # customer nodes
    cs_list      = [n for n in all_nodes if n.type == 2]   # charging stations

    if not depot_list:
        raise ValueError("[ERROR] No depot node (type=0) found in XML.")
    depot = depot_list[0]                                  # use the first depot

    # ── validate requested sizes against available nodes ──────────────────
    if N > len(cust_list):
        raise ValueError(
            f"[ERROR] Requested N={N} customers but XML only has {len(cust_list)}."
        )
    if n_cs > len(cs_list):
        raise ValueError(
            f"[ERROR] Requested n_cs={n_cs} CS but XML only has {len(cs_list)}."
        )

    customers = cust_list[:N]            # take first N customers
    cs_nodes  = cs_list[:n_cs]           # take first n_cs charging stations

    # ── generate synthetic payloads (Montoya XML has no <quantity> element) ──
    # Match MTP-2: random.Random(12345).randint(20, 100) kg per customer node.
    payload_rng = random.Random(12345)
    demands = {n.id: payload_rng.randint(20, 100) for n in cust_list}

    # ── extract fleet / vehicle parameters ────────────────────────────────
    vehicle_profile = root.find('.//vehicle_profile')
    speed_factor    = float(vehicle_profile.findtext("speed_factor"))       # speed (km/min)
    custom          = vehicle_profile.find("custom")
    # XML reports 16000 Wh = 16.0 kWh, but that is far too small for the
    # load-dependent energy model with m_veh = 3500 kg (total route energy
    # ≈ 74 kWh, exhausting a 16 kWh battery after ~2 legs).  Override with
    # the realistic 77.75 kWh EV battery capacity used in MTP-2.
    B_max           = 77.75                                                 # kWh, realistic EV battery matching MTP-2
    cons_rate       = 0.000025                                              # hardcoded default
    m_veh           = 3500.0                                                # empty vehicle mass (kg)

    # ── extract charging functions (piecewise linear breakpoints) ─────────
    charge_fns = {}
    for function in custom.findall(".//charging_functions/function"):
        cs_type = function.get("cs_type")                    # CS type label
        bps = []
        for bp in function.findall("breakpoint"):
            bl = float(bp.findtext("battery_level")) / 1000.0  # Wh → kWh
            ct = float(bp.findtext("charging_time"))           # charging time (min)
            bps.append((bl, ct))
        bps.sort(key=lambda x: x[0])                          # sort by battery level
        charge_fns[cs_type] = bps

    # cs_type already assigned from XML <custom><cs_type> during node parsing

    return depot, customers, cs_nodes, demands, speed_factor, B_max, cons_rate, m_veh, charge_fns


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 4: Route Generation and Residual Load Computation

Generate a random route (depot → customers → depot) with seed 42,
and compute the residual load w[k] at each leg of the route.

Residual load w[k] = total demand still on the vehicle at leg k,
i.e., the sum of demands of customers not yet served.  This matches
the MTP-2 formulation: energy consumption scales with vehicle weight.
'''

def build_route(depot, customers, seed=42):
    '''
    Return a route as a list of Node objects: [depot, c1, c2, ..., cN, depot].
    Customer order is randomised with the given seed for reproducibility.
    '''
    rng    = random.Random(seed)                    # seeded RNG for reproducibility
    shuffled_customers = rng.sample(customers, len(customers))  # shuffle customers
    return [depot] + shuffled_customers + [depot]               # wrap with depot at both ends


def compute_residual_loads(route, demands):
    '''
    Compute residual loads for each leg of the route.

    w[k] is the total load on the vehicle at the START of leg k (before
    serving the destination node of that leg).  The vehicle carries all
    demanded goods; each customer reduces the load after visit.

    Returns a list of length len(route)-1 (one value per arc).
    '''
    total_demand = sum(demands.get(n.id, 0.0) for n in route[1:-1])  # exclude depot
    cumulative   = 0.0                             # demand served so far
    w = []
    for k in range(len(route) - 1):               # leg k goes from route[k] → route[k+1]
        w.append(total_demand - cumulative)        # load carried on this leg
        node = route[k + 1]                        # destination of this leg
        if node.type == 1:                         # only customers reduce the load
            cumulative += demands.get(node.id, 0.0)
    return w


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 5: Stochastic Parameter Generation

For each arc (leg) of the route, sample stochastic parameters:

  alpha_ij     : mean energy consumption coefficient (base × small perturbation)
  sigma_speed  : standard deviation of speed noise on this arc
  gamma_ij     : energy variance coefficient for this arc

These are stored as per-leg vectors (length = number of arcs = N+1).
'''

def generate_stochastic_params(route, cons_rate, seed=42):
    '''
    Return per-leg vectors (alpha, sigma_speed, gamma) with small random
    perturbations sampled from uniform distributions.

    All random draws use the given seed so that instances are reproducible.
    '''
    rng      = random.Random(seed + 100)        # separate seed from route RNG
    n_legs   = len(route) - 1                   # number of arcs in the route

    alpha      = []
    sigma_speed = []
    gamma      = []

    for _ in range(n_legs):
        # alpha: base consumption_rate perturbed by ±5 %
        perturb = rng.uniform(-0.05, 0.05)                      # small perturbation
        alpha.append(cons_rate * (1.0 + perturb))               # mean energy coeff

        # sigma_speed: speed noise std dev drawn from [0.05, 0.15]
        sigma_speed.append(rng.uniform(0.05, 0.15))             # speed variability

        # gamma: energy variance coefficient drawn from [0.01, 0.05]
        gamma.append(rng.uniform(0.01, 0.05))                   # energy variance

    return alpha, sigma_speed, gamma


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 6: Instance File Writer

Write the preprocessed instance to instances/instance_N{N}.txt.

File format (line-by-line):
  Line 1 : N n_cs
  Line 2 : route node IDs (space-separated)
  Line 3 : residual loads w[k] (space-separated floats)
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
'''

def write_instance(filepath, N, n_cs, route, residual_loads,
                   alpha, sigma_speed, gamma,
                   speed, B_max, cons_rate, m_veh,
                   cs_nodes):
    '''Write all instance data to filepath.'''
    os.makedirs(os.path.dirname(filepath), exist_ok=True)   # ensure directory exists

    # fixed queue arrival rates (mean waiting time in minutes per CS speed tier)
    queue_lambda_slow   = 2.0    # slow charger: longer average queue wait
    queue_lambda_normal = 1.5    # normal charger
    queue_lambda_fast   = 1.0    # fast charger: shortest average queue wait

    with open(filepath, 'w') as f:
        # line 1: problem dimensions
        f.write(f"{N} {n_cs}\n")

        # line 2: route node IDs
        f.write(" ".join(str(node.id) for node in route) + "\n")

        # line 3: residual loads
        f.write(" ".join(f"{w:.6f}" for w in residual_loads) + "\n")

        # line 4: alpha per-leg vector
        f.write(" ".join(f"{a:.8f}" for a in alpha) + "\n")

        # line 5: sigma_speed per-leg vector
        f.write(" ".join(f"{s:.6f}" for s in sigma_speed) + "\n")

        # line 6: gamma per-leg vector
        f.write(" ".join(f"{g:.6f}" for g in gamma) + "\n")

        # line 7: queue lambda values
        f.write(f"{queue_lambda_slow} {queue_lambda_normal} {queue_lambda_fast}\n")

        # line 8: vehicle speed
        f.write(f"{speed:.6f}\n")

        # line 9: battery capacity
        f.write(f"{B_max:.6f}\n")

        # line 10: base consumption rate
        f.write(f"{cons_rate:.8f}\n")

        # line 11: empty vehicle mass (kg)
        f.write(f"{m_veh:.1f}\n")

        # line 12: CS node IDs
        if cs_nodes:
            f.write(" ".join(str(cs.id) for cs in cs_nodes) + "\n")
        else:
            f.write("\n")

        # lines 13+: CS details (one per line)
        for cs in cs_nodes:
            fn_type = getattr(cs, 'charge_fn_type', 'fast')   # default to fast
            f.write(f"{cs.id} {cs.x:.6f} {cs.y:.6f} {fn_type}\n")

    return filepath


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 7: Main Entry Point

Orchestrate all blocks, print a configuration banner, and report the
output file path on success.
'''

def main():
    N, n_cs, xml_path = parse_args()

    # ── banner ────────────────────────────────────────────────────────────
    print("=" * 60)
    print("  S-FRVCP — Instance Preprocessor")
    print("=" * 60)
    print(f"  Customers (N)       : {N}")
    print(f"  Charging stations   : {n_cs}")
    print(f"  XML path            : {xml_path}")
    print("-" * 60)

    # ── parse XML ─────────────────────────────────────────────────────────
    try:
        depot, customers, cs_nodes, demands, speed, B_max, cons_rate, m_veh, charge_fns = \
            parse_xml(xml_path, N, n_cs)
    except FileNotFoundError as exc:
        print(exc)
        sys.exit(1)
    except Exception as exc:
        print(f"[ERROR] Failed to parse XML: {exc}")
        sys.exit(1)

    print(f"  Depot               : node {depot.id}  ({depot.x:.2f}, {depot.y:.2f})")
    print(f"  Speed factor        : {speed:.4f} km/min")
    print(f"  Battery capacity    : {B_max:.4f} kWh")
    print(f"  Consumption rate    : {cons_rate:.6f} kWh/km/kg")
    print(f"  Vehicle mass (m_veh): {m_veh:.0f} kg")
    print(f"  Charging fn types   : {list(charge_fns.keys())}")
    print("-" * 60)

    # ── build route ───────────────────────────────────────────────────────
    route = build_route(depot, customers, seed=42)
    print(f"  Route length        : {len(route)} nodes  ({len(route)-1} arcs)")
    print(f"  Route IDs           : {[n.id for n in route]}")

    # ── residual loads ────────────────────────────────────────────────────
    residual_loads = compute_residual_loads(route, demands)
    total_demand   = sum(demands.get(n.id, 0.0) for n in customers)
    print(f"  Total demand        : {total_demand:.2f} kg")
    print(f"  Residual loads      : {[round(w,2) for w in residual_loads]}")
    print("-" * 60)

    # ── stochastic parameters ─────────────────────────────────────────────
    alpha, sigma_speed, gamma = generate_stochastic_params(route, cons_rate, seed=42)
    print(f"  Alpha (first 3)     : {[round(a,6) for a in alpha[:3]]}")
    print(f"  Sigma speed (first3): {[round(s,4) for s in sigma_speed[:3]]}")
    print(f"  Gamma (first 3)     : {[round(g,4) for g in gamma[:3]]}")
    print("-" * 60)

    # ── write instance ────────────────────────────────────────────────────
    out_path = os.path.join("instances", f"instance_N{N}.txt")
    write_instance(out_path, N, n_cs, route, residual_loads,
                   alpha, sigma_speed, gamma,
                   speed, B_max, cons_rate, m_veh, cs_nodes)

    print(f"  Instance file       : {out_path}")
    print("=" * 60)
    print("  Preprocessing complete.")
    print("=" * 60)


if __name__ == "__main__":
    main()
