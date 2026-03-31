'''
heuristic_solver.py — S-FRVCP Stochastic Greedy Heuristic Solver

Solves the Stochastic Fixed-Route Vehicle Charging Problem using a greedy
forward-pass heuristic: travel direct when possible; when the battery is
too low, detour to the nearest reachable charging station.

The heuristic is wrapped in a Monte Carlo loop to estimate expected cost
and feasibility over stochastic speed and energy noise.

Usage:
    python3 heuristic_solver.py <N> <n_cs> <xml_path> <cons_rate> <D> <Tr>
                                <rho> <num_scenarios> <epsilon>

Arguments:
    N             : number of customers
    n_cs          : number of charging stations
    xml_path      : path to Montoya XML file
    cons_rate     : base energy consumption rate (kWh/km/kg)
    D             : time deadline (hours) — converted to minutes internally
    Tr            : time at which tardiness penalty begins (hours) — converted to minutes internally
    rho           : tardiness penalty coefficient ($/min)
    num_scenarios : number of Monte Carlo scenarios
    epsilon       : safety margin parameter (fraction of B_max)
'''

# ──────────────────────────────────────────────────────────────────────────────
import sys
import os
import math
import time
import xml.etree.ElementTree as ET

import numpy as np
import psutil

# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 1: Configuration and CLI Argument Parsing

Identical interface to exact_solver.py so the two solvers are interchangeable
from the run.sh pipeline.
'''

def parse_args():
    '''Parse and validate all nine CLI arguments.  Return as a dict.'''
    if len(sys.argv) < 10:
        print("Usage: python3 heuristic_solver.py <N> <n_cs> <xml_path> "
              "<cons_rate> <D> <Tr> <rho> <num_scenarios> <epsilon>")
        sys.exit(1)

    try:
        N             = int(sys.argv[1])        # number of customers
        n_cs          = int(sys.argv[2])        # number of charging stations
        xml_path      = sys.argv[3]             # path to Montoya XML dataset
        cons_rate     = float(sys.argv[4])      # base energy consumption rate
        D_hours       = float(sys.argv[5])      # time deadline (hours)
        Tr_hours      = float(sys.argv[6])      # tardiness reference time (hours)
        rho           = float(sys.argv[7])      # tardiness penalty ($/min)
        num_scenarios = int(sys.argv[8])        # Monte Carlo sample count
        epsilon       = float(sys.argv[9])      # safety margin fraction
    except ValueError as exc:
        print(f"[ERROR] Argument parse error: {exc}")
        sys.exit(1)

    # Convert hours → minutes for internal use
    D  = D_hours  * 60.0
    Tr = Tr_hours * 60.0

    return dict(N=N, n_cs=n_cs, xml_path=xml_path, cons_rate=cons_rate,
                D=D, Tr=Tr, rho=rho, num_scenarios=num_scenarios, epsilon=epsilon,
                D_hours=D_hours, Tr_hours=Tr_hours)


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 2: Resource Monitoring Setup (psutil)

Same ResourceMonitor class as exact_solver.py — tracks wall time, CPU
time, and peak resident memory.
'''

class ResourceMonitor:
    '''Lightweight wrapper around psutil for timing and memory tracking.'''

    def __init__(self):
        self._proc        = psutil.Process(os.getpid())   # this process handle
        self._wall_start  = None
        self._cpu_start   = None
        self._peak_mem_mb = 0.0

    def start(self):
        '''Record start times.'''
        self._wall_start = time.time()
        self._cpu_start  = self._proc.cpu_times()

    def sample_memory(self):
        '''Update peak memory (call periodically during long loops).'''
        mem_mb = self._proc.memory_info().rss / (1024 ** 2)   # RSS in MB
        if mem_mb > self._peak_mem_mb:
            self._peak_mem_mb = mem_mb

    def stop(self):
        '''Return (wall_s, cpu_s, peak_mb).'''
        wall_s  = time.time() - self._wall_start
        cpu_now = self._proc.cpu_times()
        cpu_s   = (cpu_now.user + cpu_now.system) - \
                  (self._cpu_start.user + self._cpu_start.system)
        self.sample_memory()
        return wall_s, cpu_s, self._peak_mem_mb


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 3: Instance File Reader

Identical to exact_solver.py — reads instances/instance_N{N}.txt.
'''

def read_instance(N, instance_path):
    '''Parse instance file and return a dict of all instance data.'''
    if not os.path.exists(instance_path):
        raise FileNotFoundError(
            f"[ERROR] Instance file not found: {instance_path}\n"
            "        Run preprocess_instance.py first."
        )

    with open(instance_path, 'r') as f:
        lines = [l.strip() for l in f.readlines() if l.strip()]

    idx = 0

    parts    = lines[idx].split(); idx += 1
    file_N   = int(parts[0])                                   # N from file
    file_ncs = int(parts[1])                                   # n_cs from file

    route_ids      = list(map(int,   lines[idx].split())); idx += 1
    residual_loads = list(map(float, lines[idx].split())); idx += 1
    alpha          = list(map(float, lines[idx].split())); idx += 1
    sigma_speed    = list(map(float, lines[idx].split())); idx += 1
    gamma          = list(map(float, lines[idx].split())); idx += 1

    ql = list(map(float, lines[idx].split())); idx += 1
    queue_lambdas  = {'slow': ql[0], 'normal': ql[1], 'fast': ql[2]}

    speed          = float(lines[idx]); idx += 1
    B_max          = float(lines[idx]); idx += 1
    # line 9: base cons_rate
    file_cons_rate = float(lines[idx]); idx += 1

    # line 10: empty vehicle mass (kg)
    m_veh = float(lines[idx]); idx += 1

    cs_ids_line = lines[idx] if idx < len(lines) else ""; idx += 1
    cs_ids      = list(map(int, cs_ids_line.split())) if cs_ids_line else []

    cs_list = []
    for _ in range(len(cs_ids)):
        if idx >= len(lines):
            break
        parts = lines[idx].split(); idx += 1
        cs_list.append({
            'id'           : int(parts[0]),
            'x'            : float(parts[1]),
            'y'            : float(parts[2]),
            'charge_fn_key': parts[3] if len(parts) > 3 else 'fast',
        })

    return {
        'N'              : file_N,
        'n_cs'           : file_ncs,
        'route_ids'      : route_ids,
        'residual_loads' : residual_loads,
        'alpha'          : alpha,
        'sigma_speed'    : sigma_speed,
        'gamma'          : gamma,
        'queue_lambdas'  : queue_lambdas,
        'speed'          : speed,
        'B_max'          : B_max,
        'cons_rate'      : file_cons_rate,
        'm_veh'          : m_veh,
        'cs_list'        : cs_list,
    }


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 4: Montoya XML Parser

Identical to exact_solver.py — extracts node coordinates and piecewise-
linear charging function breakpoints.
'''

class Node:
    def __init__(self, node_id, x, y, node_type):
        self.id   = node_id       # unique integer ID
        self.x    = x             # X-coordinate
        self.y    = y             # Y-coordinate
        self.type = node_type     # 0=depot, 1=customer, 2=CS


def parse_xml(xml_path):
    '''
    Return (node_map, charge_fns).

    node_map   : dict{id: Node}
    charge_fns : dict{type_str: list[(battery_level, charging_time)]}
    '''
    if not os.path.exists(xml_path):
        raise FileNotFoundError(
            f'[ERROR] XML file not found: "{xml_path}"\n'
            "        Place the Montoya dataset in the montoya/ folder."
        )

    tree = ET.parse(xml_path)
    root = tree.getroot()

    node_map = {}
    for node_elem in root.findall(".//network/nodes/node"):
        nid  = int(node_elem.get('id'))
        ntyp = int(node_elem.get('type'))
        cx   = float(node_elem.find('cx').text)
        cy   = float(node_elem.find('cy').text)
        node_map[nid] = Node(nid, cx, cy, ntyp)

    vehicle_profile = root.find('.//vehicle_profile')
    custom = vehicle_profile.find("custom")
    # XML battery capacity in kWh (used to scale charging functions)
    xml_battery_cap_kwh = float(custom.findtext("battery_capacity")) / 1000.0

    charge_fns = {}
    for function in custom.findall(".//charging_functions/function"):
        cs_type = function.get("cs_type")
        bps = []
        for bp in function.findall("breakpoint"):
            bl = float(bp.findtext("battery_level")) / 1000.0  # Wh → kWh
            ct = float(bp.findtext("charging_time"))            # charging time (min)
            bps.append((bl, ct))
        bps.sort(key=lambda x: x[0])
        charge_fns[cs_type] = bps

    return node_map, charge_fns, xml_battery_cap_kwh


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 5: Greedy Forward Pass Solver

The greedy heuristic makes a single forward sweep through the route:

  For each leg k:
    1. Compute energy needed for direct travel (deterministic under scenario).
    2. If current SOC − energy_needed ≥ B_min + safety_margin:
         → travel direct (no charging stop)
    3. Else:
         → find the nearest CS reachable from the current node with current SOC
         → charge to min(B_max, needed + safety_margin)
         → continue to the next route node
    4. If no reachable CS exists: mark infeasible.

The safety margin is epsilon * B_max, adding a buffer above B_min.
'''

PRICE_PER_KWH = 0.30       # electricity tariff ($/kWh) — fixed


def euclidean_nodes(n1, n2):
    '''Euclidean distance between two Node-like objects with .x and .y.'''
    return math.sqrt((n2.x - n1.x) ** 2 + (n2.y - n1.y) ** 2)


def energy_needed(alpha_k, m_veh, w_k, dist):
    '''Energy consumed on an arc: alpha_k * (m_veh + w_k) * dist (kWh).'''
    return alpha_k * (m_veh + w_k) * dist


def travel_time_min(dist, speed):
    '''Travel time in minutes for distance dist at speed speed (km/min).'''
    return dist / speed if speed > 1e-9 else float('inf')


def time_to_charge_interp(bps, soc_current, soc_target):
    '''
    Piecewise-linear interpolation of charging time from soc_current to soc_target.

    bps : list of (battery_level, charging_time) sorted by battery_level
    '''
    if soc_target <= soc_current or not bps:
        return 0.0

    def interp(soc):
        '''Cumulative charging time at a given SOC level.'''
        if soc <= bps[0][0]:
            return bps[0][1]
        if soc >= bps[-1][0]:
            return bps[-1][1]
        for i in range(len(bps) - 1):
            bl0, ct0 = bps[i]
            bl1, ct1 = bps[i + 1]
            if bl0 <= soc <= bl1:
                frac = (soc - bl0) / (bl1 - bl0)          # linear fraction
                return ct0 + frac * (ct1 - ct0)
        return bps[-1][1]

    return max(0.0, interp(soc_target) - interp(soc_current))


def greedy_forward(scenario_params, instance, node_map, charge_fns,
                   B_max, B_min, D, rho, base_speed, epsilon):
    '''
    Run one greedy forward pass for a single scenario.

    Parameters
    ----------
    scenario_params : dict with keys alpha_s, speed_s, queue_wait_s
    instance        : dict from read_instance()
    node_map        : dict{id: Node}
    charge_fns      : dict{type_str: breakpoints}
    B_max           : battery capacity (kWh)
    B_min           : minimum SOC threshold (kWh)
    D               : deadline (min)
    rho             : tardiness penalty ($/min)
    base_speed      : nominal speed (km/min)
    epsilon         : safety margin fraction (0..1)

    Returns
    -------
    dict: charging_plan, total_cost, total_time, feasible
    '''
    alpha_s      = scenario_params['alpha_s']
    speed_s      = scenario_params['speed_s']
    queue_wait_s = scenario_params['queue_wait_s']

    route_ids  = instance['route_ids']
    w          = instance['residual_loads']
    cs_list    = instance['cs_list']
    m_veh      = instance['m_veh']                  # empty vehicle mass (kg)

    safety_margin = epsilon * B_max                        # extra SOC buffer

    # ── build route Node objects ──────────────────────────────────────────
    route_nodes = []
    for nid in route_ids:
        if nid in node_map:
            route_nodes.append(node_map[nid])
        else:
            route_nodes.append(Node(nid, 0.0, 0.0, 1))    # fallback dummy node

    # ── build CS Node objects ─────────────────────────────────────────────
    cs_node_objs = []
    for cs in cs_list:
        nid = cs['id']
        if nid in node_map:
            cs_node_objs.append(node_map[nid])
        else:
            cs_node_objs.append(Node(nid, cs['x'], cs['y'], 2))

    n_legs     = len(route_nodes) - 1       # number of arcs
    soc        = B_max                      # start fully charged
    total_time = 0.0                        # accumulated time (min)
    total_cost = 0.0                        # accumulated cost ($)
    feasible   = True
    plan       = []                         # record of decisions

    # pre-compute per-CS charging configuration (static, independent of leg state)
    cs_fn_keys  = [cs.get('charge_fn_key', 'fast') for cs in cs_list]
    cs_bps      = [charge_fns.get(fk, []) for fk in cs_fn_keys]
    cs_max_soc  = [min(B_max, bps[-1][0]) if bps else B_max for bps in cs_bps]

    for k in range(n_legs):
        from_node = route_nodes[k]
        to_node   = route_nodes[k + 1]
        a_k       = alpha_s[k]              # scenario energy coefficient
        scenario_speed = speed_s[k]        # scenario speed (km/min)
        w_k       = w[k]                   # residual load this leg (kg)

        d_direct  = euclidean_nodes(from_node, to_node)    # direct arc distance
        e_direct  = energy_needed(a_k, m_veh, w_k, d_direct)      # energy for direct travel

        # check if direct travel is feasible with safety margin
        if soc - e_direct >= B_min + safety_margin:
            # ── Option: travel direct ─────────────────────────────────────
            soc        -= e_direct
            total_time += travel_time_min(d_direct, scenario_speed)
            total_cost += e_direct * PRICE_PER_KWH         # energy cost
            plan.append({'leg': k, 'action': 'direct', 'soc_after': soc})

        else:
            # ── Option: find nearest reachable CS ─────────────────────────
            best_cs_idx  = None
            best_cs_dist = float('inf')

            for c_idx, cs_node in enumerate(cs_node_objs):
                d_to_cs  = euclidean_nodes(from_node, cs_node)   # distance to CS
                e_to_cs  = energy_needed(a_k, m_veh, w_k, d_to_cs)     # energy to reach CS

                # (a) must have enough SOC to reach the CS
                if soc - e_to_cs < B_min:
                    continue                                      # CS unreachable

                # (b) must have enough SOC after charging to reach the next node
                soc_tgt_c  = cs_max_soc[c_idx]           # precomputed max SOC for this CS
                d_cs_nxt   = euclidean_nodes(cs_node, to_node)
                e_cs_nxt   = energy_needed(a_k, m_veh, w_k, d_cs_nxt)
                if soc_tgt_c - e_cs_nxt < B_min:
                    continue                                      # can't reach next node after charging

                if d_to_cs < best_cs_dist:
                    best_cs_dist = d_to_cs
                    best_cs_idx  = c_idx                         # nearest viable CS

            if best_cs_idx is None:
                # no reachable CS found — route is infeasible for this scenario
                feasible = False
                plan.append({'leg': k, 'action': 'infeasible', 'soc_after': soc})
                # still account for remaining direct travel (may fail)
                soc        -= e_direct
                soc         = max(soc, 0.0)
                total_time += travel_time_min(d_direct, scenario_speed)
                total_cost += e_direct * PRICE_PER_KWH
                continue

            # ── detour to best CS ─────────────────────────────────────────
            cs         = cs_list[best_cs_idx]
            cs_node    = cs_node_objs[best_cs_idx]
            fn_key     = cs_fn_keys[best_cs_idx]              # precomputed charge fn key
            bps        = cs_bps[best_cs_idx]                  # precomputed breakpoints
            soc_target = cs_max_soc[best_cs_idx]              # precomputed max achievable SOC

            d_to_cs    = euclidean_nodes(from_node, cs_node)
            d_cs_next  = euclidean_nodes(cs_node, to_node)
            e_to_cs    = energy_needed(a_k, m_veh, w_k, d_to_cs)
            e_cs_next  = energy_needed(a_k, m_veh, w_k, d_cs_next)
            t_to_cs    = travel_time_min(d_to_cs, scenario_speed)
            t_cs_next  = travel_time_min(d_cs_next, scenario_speed)

            soc_at_cs  = soc - e_to_cs                            # arrive at CS with this SOC
            soc_at_cs  = max(soc_at_cs, 0.0)

            # charge to full capacity to maximise range for subsequent legs
            t_charge     = time_to_charge_interp(bps, soc_at_cs, soc_target)
            raw_energy   = soc_target - soc_at_cs
            if raw_energy < 0:
                print(f"[WARNING] Leg {k}: negative charging at CS "
                      f"{cs['id']} ({raw_energy:.4f} kWh) — clamped to 0. "
                      "Check battery levels or discretization.")
            energy_added = max(0.0, raw_energy)                # kWh purchased
            charge_cost  = PRICE_PER_KWH * energy_added

            # queue wait at this CS
            qw = queue_wait_s[best_cs_idx] if best_cs_idx < len(queue_wait_s) else 0.0

            soc        = soc_target - e_cs_next                   # SOC after leaving CS
            soc        = max(soc, 0.0)

            if soc < B_min:
                feasible = False                                   # still insufficient

            total_time += t_to_cs + t_charge + qw + t_cs_next
            total_cost += (e_to_cs + e_cs_next) * PRICE_PER_KWH + charge_cost

            plan.append({'leg': k, 'action': 'charge',
                         'cs_id'       : cs['id'],
                         'energy_added': energy_added,
                         'charge_time' : t_charge,
                         'queue_wait'  : qw,
                         'soc_after'   : soc,
                         'arrival_soc' : soc_at_cs,
                         'target_soc'  : soc_target,
                         'from_node_id': route_ids[k],
                         'to_node_id'  : route_ids[k + 1],
                         'cs_type'     : fn_key,
                         'charge_cost' : charge_cost})

    # ── tardiness penalty ─────────────────────────────────────────────────
    tardiness   = max(0.0, total_time - D)
    total_cost += rho * tardiness                                  # add to objective

    return {
        'charging_plan': plan,
        'total_cost'   : total_cost,
        'total_time'   : total_time,
        'tardiness'    : tardiness,
        'feasible'     : feasible,
    }


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 6: Monte Carlo Wrapper

Identical scenario-sampling logic as exact_solver.py — draws per-leg speed
and energy noise plus per-CS queue waits for each Monte Carlo scenario.
'''

def sample_scenario(s, instance, base_speed, cs_type_map):
    '''
    Sample stochastic parameters for scenario s.

    Returns dict: alpha_s, speed_s, queue_wait_s
    '''
    rng = np.random.default_rng(seed=s + 1000)              # reproducible per scenario

    alpha_base  = instance['alpha']
    sigma_speed = instance['sigma_speed']
    gamma       = instance['gamma']
    cs_list     = instance['cs_list']
    n_legs      = len(alpha_base)

    # per-leg speed: N(base_speed, sigma_speed_k * base_speed)
    speed_s = []
    for k in range(n_legs):
        noise = rng.normal(0.0, sigma_speed[k])             # fractional noise
        v_k   = base_speed * (1.0 + noise)
        v_k   = max(v_k, 0.1 * base_speed)                  # clamp to avoid zero speed
        speed_s.append(v_k)

    # per-leg energy coefficient: alpha_base * (1 + N(0, gamma_k))
    alpha_s = []
    for k in range(n_legs):
        noise = rng.normal(0.0, gamma[k])
        a_k   = alpha_base[k] * (1.0 + noise)
        a_k   = max(a_k, 0.0)                               # non-negative
        alpha_s.append(a_k)

    # per-CS queue wait: Exponential(lambda)
    queue_wait_s = []
    for cs in cs_list:
        lam  = cs_type_map.get(cs['id'], 1.0)               # mean wait (min)
        wait = rng.exponential(scale=lam)
        queue_wait_s.append(wait)

    return {'alpha_s': alpha_s, 'speed_s': speed_s, 'queue_wait_s': queue_wait_s}


def stochastic_evaluation(instance, node_map, charge_fns,
                          B_max, D, Tr, rho, num_scenarios,
                          base_speed, epsilon, monitor):
    '''
    Run greedy heuristic over all Monte Carlo scenarios.

    Returns list of per-scenario result dicts.
    '''
    B_min   = 0.1 * B_max                               # minimum SOC (10%)
    cs_list = instance['cs_list']
    ql      = instance['queue_lambdas']

    speed_tier_map = {'slow': ql['slow'], 'normal': ql['normal'], 'fast': ql['fast']}
    cs_type_map = {}
    for cs in cs_list:
        fn_key = cs.get('charge_fn_key', 'fast')
        cs_type_map[cs['id']] = speed_tier_map.get(fn_key, ql['fast'])

    results        = []
    scenario0_data = None                           # detailed plan for MTP-2 output

    n_legs = len(instance['route_ids']) - 1
    print(f"\n  Running {num_scenarios} Monte Carlo scenarios (greedy heuristic) ...")
    print(f"  B_min = {B_min:.4f} kWh  epsilon (safety margin frac) = {epsilon}")
    print(f"  Route legs: {n_legs}  |  Charging stations: {len(cs_list)}")
    print(f"  Extracting solution...")

    for s in range(num_scenarios):
        params_s = sample_scenario(s, instance, base_speed, cs_type_map)

        res = greedy_forward(params_s, instance, node_map, charge_fns,
                             B_max, B_min, D, rho, base_speed, epsilon)

        if s == 0:
            scenario0_data = res                    # save for MTP-2 style detail

        results.append({
            'scenario' : s,
            'total_cost': res['total_cost'],
            'total_time': res['total_time'],
            'tardiness' : res['tardiness'],
            'feasible'  : res['feasible'],
            'n_charges' : sum(1 for p in res['charging_plan']
                              if p['action'] == 'charge'),
        })

        if (s + 1) % max(1, num_scenarios // 10) == 0:
            monitor.sample_memory()                          # track peak memory
            pct = 100.0 * (s + 1) / num_scenarios
            print(f"  [{pct:5.1f}%] scenario {s+1:4d}/{num_scenarios}  "
                  f"cost={res['total_cost']:.4f}  "
                  f"time={res['total_time']:.2f}min  "
                  f"feasible={res['feasible']}")

    return results, scenario0_data


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 7: MTP-2 Style Detailed Output

Print per-leg charging strategy analysis for scenario 0, matching the
output format of MTP-2's EOTARG.py (lines 491–545).
'''

def print_mtp2_detail(scenario_data, route_ids, B_max, D,
                      wall_s, cpu_s, peak_mb, solver_name):
    '''
    Print MTP-2 style detailed charging strategy analysis for scenario 0.

    scenario_data : result dict from greedy_forward() for scenario 0
    route_ids     : list of node IDs in the route
    B_max         : battery capacity (kWh)
    D             : time deadline (minutes)
    wall_s        : wall-clock time (seconds)
    cpu_s         : CPU time (seconds)
    peak_mb       : peak memory (MB)
    solver_name   : short label for the header
    '''
    plan       = scenario_data['charging_plan']
    total_cost = scenario_data['total_cost']
    total_time = scenario_data['total_time']
    feasible   = scenario_data['feasible']

    charges = [p for p in plan if p.get('action') == 'charge']

    print("\n" + "=" * 62)
    print(f"  {solver_name} — Scenario 0 Detailed Analysis")
    print("=" * 62)

    if feasible:
        print("\n--- OPTIMAL SOLUTION FOUND ---\n")
    else:
        print("\n--- SOLUTION NOT FOUND ---\n")

    # ── ROUTE PRINTOUT ────────────────────────────────────────────────────
    route_str = " -> ".join(str(nid) for nid in route_ids)
    print(f"ROUTE: {route_str}\n")

    # ── OPTIMIZATION RESULTS ──────────────────────────────────────────────
    total_time_h = total_time / 60.0
    time_util    = (total_time / D * 100.0) if D > 0 else 0.0
    print("OPTIMIZATION RESULTS:")
    print(f"   Minimum Total Cost: ${total_cost:.2f}")
    print(f"   Total Route Time: {total_time_h:.2f} hours ({total_time:.1f} min)")
    print(f"   Time Utilization: {time_util:.1f}% of deadline")

    # ── COMPUTATIONAL PERFORMANCE ─────────────────────────────────────────
    try:
        cpu_pct = psutil.cpu_percent(interval=None)
    except Exception:
        cpu_pct = 0.0
    print(f"\nCOMPUTATIONAL PERFORMANCE:")
    print(f"   Wall-Clock Time: {wall_s:.3f} seconds")
    print(f"   CPU Time: {cpu_s:.3f} seconds")
    print(f"   Peak Memory Usage: {peak_mb:.2f} MB")
    print(f"   CPU Load: {cpu_pct:.1f}%")

    if feasible and charges:
        # ── CHARGING STRATEGY ANALYSIS ────────────────────────────────────
        print(f"\nCHARGING STRATEGY ANALYSIS:")
        for entry in charges:
            leg      = entry['leg']
            from_id  = entry.get('from_node_id',
                                 route_ids[leg] if leg < len(route_ids) else '?')
            to_id    = entry.get('to_node_id',
                                 route_ids[leg + 1] if leg + 1 < len(route_ids) else '?')
            cs_id    = entry['cs_id']
            raw_type = entry.get('cs_type', 'fast')
            cs_label = raw_type.capitalize() + ' Charger'
            arr_soc  = entry.get('arrival_soc', 0.0)
            energy   = entry.get('energy_added', 0.0)
            tgt_soc  = entry.get('target_soc', arr_soc + energy)
            ch_time  = entry.get('charge_time', 0.0)
            qw       = entry.get('queue_wait', 0.0)
            cost     = entry.get('charge_cost', energy * PRICE_PER_KWH)
            arr_pct  = (arr_soc / B_max * 100.0) if B_max > 0 else 0.0
            tgt_pct  = (tgt_soc / B_max * 100.0) if B_max > 0 else 0.0

            print(f"\n   Leg {leg + 1} (Node {from_id} -> Node {to_id}):")
            print(f"      Detour to Station {cs_id} ({cs_label})")
            print(f"      Arrival SOC: {arr_soc:.2f} kWh ({arr_pct:.1f}% of {B_max:.2f} kWh)")
            print(f"      Energy Purchased: {energy:.2f} kWh")
            print(f"      Target SOC: {tgt_soc:.2f} kWh ({tgt_pct:.1f}%)")
            print(f"      Charging Time: {ch_time:.1f} minutes")
            print(f"      Queue Wait Time: {qw:.1f} minutes")
            print(f"      Station Cost: ${cost:.2f}")

        # ── TOTALS ────────────────────────────────────────────────────────
        total_energy  = sum(p.get('energy_added', 0.0) for p in charges)
        total_ch_time = sum(p.get('charge_time',  0.0) for p in charges)
        total_qw_time = sum(p.get('queue_wait',   0.0) for p in charges)
        total_ch_cost = sum(p.get('charge_cost',
                                  p.get('energy_added', 0.0) * PRICE_PER_KWH)
                            for p in charges)
        avg_rate = total_energy / total_ch_time if total_ch_time > 0 else 0.0

        print(f"\n   TOTALS:")
        print(f"      Number of Charging Stops: {len(charges)}")
        print(f"      Total Energy Purchased: {total_energy:.2f} kWh")
        print(f"      Total Charging Time: {total_ch_time:.1f} minutes")
        print(f"      Total Queue Wait Time: {total_qw_time:.1f} minutes")
        print(f"      Total Charging Cost: ${total_ch_cost:.2f}")
        print(f"      Average Charging Rate: {avg_rate:.4f} kWh/min")

    elif feasible:
        print(f"\nCHARGING STRATEGY ANALYSIS:")
        print(f"   No charging stops required — battery sufficient for full route.")

    else:
        print(f"\nDIAGNOSIS:")
        print(f"   Scenario 0 was infeasible: no charging station could be reached")
        print(f"   with the available SOC on one or more legs.")
        print(f"\nRECOMMENDED PARAMETER ADJUSTMENTS:")
        print(f"   - Increase B_max (current: {B_max:.2f} kWh) to extend vehicle range")
        print(f"   - Reduce cons_rate to lower per-leg energy consumption")
        print(f"   - Relax time deadline D (current: {D:.0f} min) to allow longer detours")
        print(f"   - Add more charging stations or reposition existing ones")

    print("=" * 62)


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 8: Results Aggregation and Output

Compute summary statistics, write result file to
result/stochastic_heuristic_N{N}_S{S}.txt, and print a final banner.
'''

def aggregate_and_write(results, N, num_scenarios, D, Tr, rho,
                        wall_s, cpu_s, peak_mb):
    '''Compute statistics, write result file, print banner.'''
    costs       = [r['total_cost'] for r in results]
    times       = [r['total_time'] for r in results]
    tardinesses = [r['tardiness']  for r in results]
    feasibles   = [r['feasible']   for r in results]
    n_charges   = [r['n_charges']  for r in results]

    mean_cost    = float(np.mean(costs))
    std_cost     = float(np.std(costs))
    min_cost     = float(np.min(costs))
    max_cost     = float(np.max(costs))
    mean_time    = float(np.mean(times))
    mean_tard    = float(np.mean(tardinesses))
    feas_rate    = float(np.mean(feasibles)) * 100.0
    mean_charges = float(np.mean(n_charges))

    expected_obj = mean_cost + rho * mean_tard                 # total objective: mean charging cost + weighted mean tardiness

    os.makedirs("result", exist_ok=True)
    out_path = os.path.join("result",
                            f"stochastic_heuristic_N{N}_S{num_scenarios}.txt")

    with open(out_path, 'w') as f:
        f.write("# S-FRVCP — Stochastic Heuristic Results\n")
        f.write(f"# N={N}  num_scenarios={num_scenarios}\n")
        f.write(f"# D={D}  Tr={Tr}  rho={rho}\n")
        f.write(f"# wall_time_s={wall_s:.3f}  cpu_time_s={cpu_s:.3f}  "
                f"peak_memory_mb={peak_mb:.2f}\n")
        f.write("#\n")
        f.write("metric,value\n")
        f.write(f"expected_objective,{expected_obj:.6f}\n")
        f.write(f"mean_cost,{mean_cost:.6f}\n")
        f.write(f"std_cost,{std_cost:.6f}\n")
        f.write(f"min_cost,{min_cost:.6f}\n")
        f.write(f"max_cost,{max_cost:.6f}\n")
        f.write(f"mean_time_min,{mean_time:.4f}\n")
        f.write(f"mean_tardiness_min,{mean_tard:.4f}\n")
        f.write(f"feasibility_rate_pct,{feas_rate:.2f}\n")
        f.write(f"mean_charges_per_route,{mean_charges:.4f}\n")
        f.write(f"wall_time_s,{wall_s:.3f}\n")
        f.write(f"cpu_time_s,{cpu_s:.3f}\n")
        f.write(f"peak_memory_mb,{peak_mb:.2f}\n")
        f.write("#\n# Per-scenario results\n")
        f.write("scenario,cost,time,tardiness,feasible,n_charges\n")
        for r in results:
            f.write(f"{r['scenario']},{r['total_cost']:.6f},"
                    f"{r['total_time']:.4f},{r['tardiness']:.4f},"
                    f"{int(r['feasible'])},{r['n_charges']}\n")

    # ── print summary banner ──────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  S-FRVCP — Heuristic Results Summary")
    print("=" * 60)
    print(f"  Expected Objective      : {expected_obj:.4f}")
    print(f"  Mean Cost ($/route)     : {mean_cost:.4f}  ±{std_cost:.4f}")
    print(f"  Min / Max Cost          : {min_cost:.4f} / {max_cost:.4f}")
    print(f"  Mean Travel Time (min)  : {mean_time:.2f}")
    print(f"  Mean Tardiness (min)    : {mean_tard:.4f}")
    print(f"  Feasibility Rate        : {feas_rate:.1f}%")
    print(f"  Mean Charges / Route    : {mean_charges:.2f}")
    print("-" * 60)
    print(f"  Wall Time               : {wall_s:.3f} s")
    print(f"  CPU Time                : {cpu_s:.3f} s")
    print(f"  Peak Memory             : {peak_mb:.2f} MB")
    print(f"  Result File             : {out_path}")
    print("=" * 60)

    return out_path


# ──────────────────────────────────────────────────────────────────────────────
def main():
    cfg = parse_args()

    monitor = ResourceMonitor()
    monitor.start()

    # ── print configuration banner ────────────────────────────────────────
    print("=" * 60)
    print("  S-FRVCP — Stochastic Greedy Heuristic Solver")
    print("=" * 60)
    for k, v in cfg.items():
        print(f"  {k:<20}: {v}")
    print("-" * 60)

    N             = cfg['N']
    n_cs          = cfg['n_cs']
    xml_path      = cfg['xml_path']
    D             = cfg['D']
    Tr            = cfg['Tr']
    rho           = cfg['rho']
    num_scenarios = cfg['num_scenarios']
    epsilon       = cfg['epsilon']

    # ── read instance file ────────────────────────────────────────────────
    instance_path = os.path.join("instances", f"instance_N{N}.txt")
    print(f"\n  Reading instance : {instance_path}")
    try:
        instance = read_instance(N, instance_path)
    except FileNotFoundError as exc:
        print(exc)
        sys.exit(1)

    print(f"  Route length     : {len(instance['route_ids'])} nodes")
    print(f"  CS count         : {len(instance['cs_list'])}")

    # ── parse XML ─────────────────────────────────────────────────────────
    print(f"\n  Parsing XML      : {xml_path}")
    try:
        node_map, charge_fns, xml_battery_cap_kwh = parse_xml(xml_path)
    except FileNotFoundError as exc:
        print(exc)
        sys.exit(1)

    print(f"  Nodes in XML     : {len(node_map)}")
    print(f"  Charging fn types: {list(charge_fns.keys())}")

    B_max      = instance['B_max']
    base_speed = instance['speed']

    # ── scale charging function breakpoints to match actual B_max ─────────
    if xml_battery_cap_kwh > 0 and abs(B_max - xml_battery_cap_kwh) > 0.01:
        scale = B_max / xml_battery_cap_kwh
        print(f"  Scaling charge fns: XML {xml_battery_cap_kwh:.2f} kWh "
              f"-> B_max {B_max:.2f} kWh  (x{scale:.4f})")
        for cs_type in charge_fns:
            charge_fns[cs_type] = [
                (bl * scale, ct * scale) for bl, ct in charge_fns[cs_type]
            ]

    print("-" * 60)

    # ── run stochastic evaluation ─────────────────────────────────────────
    results, scenario0_data = stochastic_evaluation(
        instance, node_map, charge_fns,
        B_max, D, Tr, rho, num_scenarios,
        base_speed, epsilon, monitor
    )

    # ── stop monitor ──────────────────────────────────────────────────────
    wall_s, cpu_s, peak_mb = monitor.stop()

    # ── MTP-2 style detailed output for scenario 0 ────────────────────────
    if scenario0_data is not None:
        print_mtp2_detail(scenario0_data, instance['route_ids'],
                          B_max, D, wall_s, cpu_s, peak_mb,
                          "S-FRVCP Greedy Heuristic")

    # ── aggregate statistics and write result file ────────────────────────
    aggregate_and_write(results, N, num_scenarios, D, Tr, rho,
                        wall_s, cpu_s, peak_mb)


if __name__ == "__main__":
    main()
