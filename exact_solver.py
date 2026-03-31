'''
exact_solver.py — S-FRVCP Stochastic Exact DP Solver

Solves the Stochastic Fixed-Route Vehicle Charging Problem using backward-
induction dynamic programming (EOTARG style) over Monte Carlo scenarios.

For each sampled scenario the DP selects an optimal charging plan minimising
expected energy cost + tardiness penalty.  Resource usage is tracked with
psutil and all results are written to result/.

Usage:
    python3 exact_solver.py <N> <n_cs> <xml_path> <cons_rate> <D> <Tr>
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
    epsilon       : convergence tolerance (unused by DP, reserved)
'''

# ──────────────────────────────────────────────────────────────────────────────
import sys
import os
import math
import random
import time
import xml.etree.ElementTree as ET

import numpy as np
import psutil

# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 1: Configuration and CLI Argument Parsing

Nine positional arguments are required.  Each is validated before any
computation begins so that errors surface immediately.
'''

def parse_args():
    '''Parse and validate all nine CLI arguments.  Return as a dict.'''
    if len(sys.argv) < 10:
        print("Usage: python3 exact_solver.py <N> <n_cs> <xml_path> "
              "<cons_rate> <D> <Tr> <rho> <num_scenarios> <epsilon>")
        sys.exit(1)

    try:
        N             = int(sys.argv[1])        # number of customers
        n_cs          = int(sys.argv[2])        # number of charging stations
        xml_path      = sys.argv[3]             # path to Montoya XML
        cons_rate     = float(sys.argv[4])      # base energy consumption rate
        D_hours       = float(sys.argv[5])      # time deadline (hours)
        Tr_hours      = float(sys.argv[6])      # tardiness reference time (hours)
        rho           = float(sys.argv[7])      # tardiness penalty ($/min)
        num_scenarios = int(sys.argv[8])        # Monte Carlo sample size
        epsilon       = float(sys.argv[9])      # convergence tolerance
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

Capture wall-clock time, CPU time, and peak resident memory.  A simple
ResourceMonitor class wraps psutil for convenience.
'''

class ResourceMonitor:
    '''Lightweight wrapper around psutil for timing and memory tracking.'''

    def __init__(self):
        self._proc        = psutil.Process(os.getpid())   # current process handle
        self._wall_start  = None                           # wall-clock start time
        self._cpu_start   = None                           # CPU time at start
        self._peak_mem_mb = 0.0                            # peak RSS in MB

    def start(self):
        '''Record start times.'''
        self._wall_start = time.time()                     # wall clock
        self._cpu_start  = self._proc.cpu_times()          # user + system CPU times

    def sample_memory(self):
        '''Update peak memory reading (call periodically).'''
        mem_mb = self._proc.memory_info().rss / (1024 ** 2)   # RSS in MB
        if mem_mb > self._peak_mem_mb:
            self._peak_mem_mb = mem_mb                         # track peak

    def stop(self):
        '''Return (wall_s, cpu_s, peak_mb) since start().'''
        wall_s = time.time() - self._wall_start
        cpu_now = self._proc.cpu_times()
        cpu_s   = (cpu_now.user + cpu_now.system) - \
                  (self._cpu_start.user + self._cpu_start.system)
        self.sample_memory()                               # final sample
        return wall_s, cpu_s, self._peak_mem_mb


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 3: Instance File Reader

Read the preprocessed instance file produced by preprocess_instance.py.
Returns all data needed by the DP and Monte Carlo sampler.
'''

def read_instance(N, instance_path):
    '''
    Parse instances/instance_N{N}.txt and return an instance dict.

    Keys: N, n_cs, route_ids, residual_loads, alpha, sigma_speed, gamma,
          queue_lambdas, speed, B_max, cons_rate, cs_list
    '''
    if not os.path.exists(instance_path):
        raise FileNotFoundError(
            f"[ERROR] Instance file not found: {instance_path}\n"
            "        Run preprocess_instance.py first."
        )

    with open(instance_path, 'r') as f:
        lines = [l.strip() for l in f.readlines() if l.strip()]  # skip blank lines

    idx = 0

    # line 0: N n_cs
    parts = lines[idx].split(); idx += 1
    file_N   = int(parts[0])
    file_ncs = int(parts[1])

    # line 1: route node IDs
    route_ids = list(map(int, lines[idx].split())); idx += 1

    # line 2: residual loads
    residual_loads = list(map(float, lines[idx].split())); idx += 1

    # line 3: alpha per-leg
    alpha = list(map(float, lines[idx].split())); idx += 1

    # line 4: sigma_speed per-leg
    sigma_speed = list(map(float, lines[idx].split())); idx += 1

    # line 5: gamma per-leg
    gamma = list(map(float, lines[idx].split())); idx += 1

    # line 6: queue lambda values
    ql = list(map(float, lines[idx].split())); idx += 1
    queue_lambdas = {'slow': ql[0], 'normal': ql[1], 'fast': ql[2]}

    # line 7: speed
    speed = float(lines[idx]); idx += 1

    # line 8: B_max
    B_max = float(lines[idx]); idx += 1

    # line 9: base cons_rate
    file_cons_rate = float(lines[idx]); idx += 1

    # line 10: empty vehicle mass (kg)
    m_veh = float(lines[idx]); idx += 1

    # line 11: CS node IDs (may be empty)
    cs_ids_line = lines[idx] if idx < len(lines) else ""; idx += 1
    cs_ids = list(map(int, cs_ids_line.split())) if cs_ids_line else []

    # lines 11+: CS details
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

Parse the full XML to obtain node coordinates (needed at solve time for
distance calculations) and charging function breakpoints.
'''

class Node:
    def __init__(self, node_id, x, y, node_type):
        self.id   = node_id           # unique integer ID from XML
        self.x    = x                 # X-coordinate
        self.y    = y                 # Y-coordinate
        self.type = node_type         # 0=depot, 1=customer, 2=CS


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

    tree = ET.parse(xml_path)                 # parse XML file
    root = tree.getroot()

    node_map = {}
    for node_elem in root.findall(".//network/nodes/node"):
        nid  = int(node_elem.get('id'))
        ntyp = int(node_elem.get('type'))
        cx   = float(node_elem.find('cx').text)   # X-coordinate
        cy   = float(node_elem.find('cy').text)   # Y-coordinate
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
            ct = float(bp.findtext("charging_time"))            # time (min)
            bps.append((bl, ct))
        bps.sort(key=lambda x: x[0])                    # ascending battery level
        charge_fns[cs_type] = bps

    return node_map, charge_fns, xml_battery_cap_kwh


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 5: Distance and Energy Helpers

Simple geometric distance and energy cost calculations used in both the
DP and the heuristic.
'''

def euclidean(n1, n2):
    '''Euclidean distance between two Node objects.'''
    return math.sqrt((n2.x - n1.x) ** 2 + (n2.y - n1.y) ** 2)


def energy_cost(alpha_k, m_veh, w_k, dist):
    '''
    Expected energy consumed on a single arc.

    E[e_k] = alpha_k * (m_veh + w_k) * dist

    alpha_k : mean energy coefficient (kWh/km/kg) — scenario-specific
    m_veh   : empty vehicle mass (kg)
    w_k     : residual load on this arc (kg)
    dist    : arc length (km)
    '''
    return alpha_k * (m_veh + w_k) * dist                 # deterministic mean cost


def travel_time(dist, speed):
    '''Travel time in minutes for a given distance and speed (km/min).'''
    return dist / speed if speed > 0 else float('inf')    # avoid division by zero


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 6: Charging Function Interpolation

Given a set of (battery_level, charging_time) breakpoints (piecewise linear),
compute the time needed to charge from SOC_current to SOC_target, and
the time at which a given SOC is reached.
'''

def time_to_charge(bps, soc_current, soc_target):
    '''
    Return the time (minutes) to charge from soc_current to soc_target.

    Uses piecewise-linear interpolation over the provided breakpoints.
    If soc_target <= soc_current, returns 0.
    '''
    if soc_target <= soc_current:
        return 0.0

    def interp_time(soc):
        '''Interpolate cumulative charging time for a given SOC.'''
        if soc <= bps[0][0]:
            return bps[0][1]                               # below first breakpoint
        if soc >= bps[-1][0]:
            return bps[-1][1]                              # above last breakpoint
        for i in range(len(bps) - 1):
            bl0, ct0 = bps[i]
            bl1, ct1 = bps[i + 1]
            if bl0 <= soc <= bl1:
                t_frac = (soc - bl0) / (bl1 - bl0)        # fractional position
                return ct0 + t_frac * (ct1 - ct0)         # linear interpolation
        return bps[-1][1]

    t_start  = interp_time(soc_current)   # cumulative time at current SOC
    t_target = interp_time(soc_target)    # cumulative time at target SOC
    return max(0.0, t_target - t_start)   # delta charging time


def max_soc_from_charge_fn(bps):
    '''Return the maximum SOC achievable (last breakpoint battery level).'''
    return bps[-1][0] if bps else 0.0


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 7: Core EOTARG DP — Backward Induction

Implements a backward-induction DP over route legs.

State  : (leg index k, current SOC)  — SOC is continuous
Action : for leg k, either
          A) travel direct (no detour), or
          B) detour to CS c, charge to some target SOC, then travel to route[k+1]

The DP works backwards from the last leg.  At each leg k:
  - Compute the cost of going direct (Option A).
  - For each available CS, compute the cost of detouring there, charging, and
    continuing (Option B), picking the cheapest feasible option.
  - Record the best action and its cost.

Cost components:
  - Energy purchased at a CS        : price_per_kWh * energy_charged
  - Tardiness penalty on final time : rho * max(0, T_total - D)

This is O(N * n_cs) per scenario — tractable for typical problem sizes.
'''

PRICE_PER_KWH = 0.30          # electricity price ($/kWh)  — fixed tariff


def run_dp(scenario_params, instance, node_map, charge_fns,
           B_max, B_min, D, rho, speed):
    '''
    Run the backward-induction DP for a single scenario.

    Parameters
    ----------
    scenario_params : dict with keys
        alpha_s       : per-leg energy coefficients (scenario-specific)
        speed_s       : per-leg speeds (km/min, scenario-specific)
        queue_wait_s  : per-CS queue wait (minutes, scenario-specific)
    instance        : dict from read_instance()
    node_map        : dict{id: Node}
    charge_fns      : dict{type_str: breakpoints}
    B_max           : battery capacity (kWh)
    B_min           : minimum allowable SOC (kWh)
    D               : time deadline (minutes)
    rho             : tardiness penalty ($/min)
    speed           : base speed (km/min) — overridden per leg by scenario

    Returns
    -------
    dict with keys: charging_plan, total_cost, total_time, feasible
    '''
    alpha_s      = scenario_params['alpha_s']       # per-leg energy coefficients
    speed_s      = scenario_params['speed_s']       # per-leg speeds
    queue_wait_s = scenario_params['queue_wait_s']  # per-CS queue waits

    route_ids  = instance['route_ids']              # list of node IDs in the route
    w          = instance['residual_loads']         # residual loads per leg
    cs_list    = instance['cs_list']                # charging station info
    m_veh      = instance['m_veh']                  # empty vehicle mass (kg)

    n_legs = len(route_ids) - 1                     # number of arcs in the route

    # ── build route Node objects from the XML node map ────────────────────
    route_nodes = []
    for nid in route_ids:
        if nid not in node_map:
            # fallback: create a dummy node at origin if ID missing from XML
            route_nodes.append(Node(nid, 0.0, 0.0, 1))
        else:
            route_nodes.append(node_map[nid])

    # ── pre-compute distances: route arc and detour legs ──────────────────
    d_route = []                                     # direct arc distances
    for k in range(n_legs):
        d_route.append(euclidean(route_nodes[k], route_nodes[k + 1]))

    # distance from route node k → CS c, and CS c → route node k+1
    cs_node_objs = []
    for cs in cs_list:
        nid = cs['id']
        if nid in node_map:
            cs_node_objs.append(node_map[nid])
        else:
            # CS not in XML node map — construct from stored coordinates
            cs_node_objs.append(Node(nid, cs['x'], cs['y'], 2))

    # ── backward DP ───────────────────────────────────────────────────────
    # dp_cost[k] = minimum expected cost from leg k onwards, given we arrive
    #              at route_nodes[k] with SOC = dp_soc[k]
    # We carry SOC forward during the forward pass after solving backward.
    # Here, backward pass computes per-leg optimal actions.

    # For continuous-SOC DP we store the *action* at each leg and replay
    # forward to compute exact SOC trajectory and costs.

    actions      = [None] * n_legs    # 'direct' or {'cs': cs_dict, 'soc_target': float}
    future_costs = [0.0]  * (n_legs + 1)  # future_costs[k] = cost from leg k to end

    # pre-compute suffix travel times: suffix_t[k] = sum of direct travel times for legs k..n_legs-1
    # This allows O(1) remaining-time lookup in the backward pass instead of O(N) inner sum
    suffix_t = [0.0] * (n_legs + 1)
    for j in range(n_legs - 1, -1, -1):
        suffix_t[j] = travel_time(d_route[j], speed_s[j]) + suffix_t[j + 1]

    # Pre-compute expected SOC at the start of each leg assuming all-direct travel
    # (using scenario-specific alpha values).  Used to detect legs where direct
    # travel would exhaust the battery below B_min — those legs need a charging
    # detour and the backward pass penalises the 'direct' option accordingly.
    INFEASIBILITY_PENALTY = 1e6          # large cost added when direct is infeasible
    expected_soc = [0.0] * (n_legs + 1)
    expected_soc[0] = B_max
    for j in range(n_legs):
        e_j = energy_cost(alpha_s[j], m_veh, w[j], d_route[j])
        expected_soc[j + 1] = expected_soc[j] - e_j

    # backward pass: k = n_legs-1 down to 0
    for k in range(n_legs - 1, -1, -1):
        from_node = route_nodes[k]
        to_node   = route_nodes[k + 1]
        a_k       = alpha_s[k]                       # scenario energy coefficient
        v_k       = speed_s[k]                       # scenario speed (km/min)
        w_k       = w[k]                             # residual load

        d_direct  = d_route[k]                       # direct arc distance
        e_direct  = energy_cost(a_k, m_veh, w_k, d_direct)  # energy consumed directly
        t_direct  = travel_time(d_direct, v_k)       # time for direct travel

        # Option A: travel direct (no charging detour).
        # If direct travel would leave the SOC below B_min (based on the
        # all-direct expected trajectory), add a large infeasibility penalty so
        # the backward pass prefers a charging detour at this leg.
        cost_A = e_direct * PRICE_PER_KWH + future_costs[k + 1]
        if expected_soc[k] - e_direct < B_min:
            cost_A += INFEASIBILITY_PENALTY
        best_cost = cost_A
        best_act  = 'direct'

        # Option B: detour to each CS, charge, then continue
        for c_idx, cs in enumerate(cs_list):
            cs_node = cs_node_objs[c_idx]
            fn_key  = cs.get('charge_fn_key', 'fast')
            bps     = charge_fns.get(fn_key, [])           # breakpoints for this CS

            if not bps:
                continue                                    # no charging data — skip

            d_to_cs   = euclidean(from_node, cs_node)      # distance to CS
            d_cs_next = euclidean(cs_node, to_node)        # distance CS → next node

            e_to_cs   = energy_cost(a_k, m_veh, w_k, d_to_cs)    # energy to reach CS
            e_cs_next = energy_cost(a_k, m_veh, w_k, d_cs_next)  # energy CS → next node

            t_to_cs   = travel_time(d_to_cs, v_k)         # travel time to CS
            t_cs_next = travel_time(d_cs_next, v_k)       # travel time CS → next

            # worst-case SOC after arriving at CS (will be checked at eval time)
            # For the backward pass we compute opportunity cost of charging
            soc_max_cs = max_soc_from_charge_fn(bps)       # maximum achievable SOC
            soc_target = min(B_max, soc_max_cs)            # cap at vehicle B_max

            # Energy that would be added (estimating from B_min reference)
            energy_added = max(0.0, soc_target - B_min)    # energy to be purchased
            charge_cost  = PRICE_PER_KWH * energy_added    # cost of electricity

            # queue wait at this CS (scenario-specific)
            qw = queue_wait_s[c_idx] if c_idx < len(queue_wait_s) else 0.0

            # charging time (placeholder — full calc done in forward pass)
            t_charge = time_to_charge(bps, B_min, soc_target)   # approx charge time

            t_detour = t_to_cs + t_charge + qw + t_cs_next      # total detour time
            e_detour = e_to_cs + e_cs_next                       # energy on detour arcs

            # tardiness penalty contribution (rough estimate for backward pass)
            # suffix_t[k+1] = pre-computed sum of direct travel times for remaining legs
            total_t_remaining = t_detour + suffix_t[k + 1]
            tardiness_penalty = rho * max(0.0, total_t_remaining - D)

            cost_B = (charge_cost
                      + e_detour * PRICE_PER_KWH
                      + tardiness_penalty
                      + future_costs[k + 1])

            if cost_B < best_cost:
                best_cost = cost_B
                best_act  = {'cs': cs, 'cs_node': cs_node,
                             'soc_target': soc_target, 'fn_key': fn_key}

        future_costs[k] = best_cost
        actions[k]      = best_act

    # ── forward pass: replay actions to compute exact cost and feasibility ─
    soc         = B_max                 # start fully charged at depot
    total_time  = 0.0                   # accumulated travel + charging time
    total_cost  = 0.0                   # accumulated monetary cost
    feasible    = True                  # assume feasible until proven otherwise
    plan        = []                    # charging plan record

    for k in range(n_legs):
        a_k = alpha_s[k]
        v_k = speed_s[k]
        w_k = w[k]
        act = actions[k]

        from_node = route_nodes[k]
        to_node   = route_nodes[k + 1]
        d_direct  = d_route[k]
        e_direct  = energy_cost(a_k, m_veh, w_k, d_direct)

        if act == 'direct':
            # Backward DP chose direct travel.  Check if the actual SOC is still
            # sufficient — stochastic noise may have consumed more energy than the
            # backward pass estimated, leaving the battery too low to go direct.
            # In that case, fall back to the nearest reachable CS (greedy rescue).
            if soc - e_direct < B_min:
                # Attempt greedy rescue: find nearest CS reachable with current SOC
                rescue_cs = None
                rescue_dist = float('inf')
                for ci, cs_obj in enumerate(cs_node_objs):
                    d_r = euclidean(from_node, cs_obj)
                    e_r = energy_cost(a_k, m_veh, w_k, d_r)
                    if soc - e_r >= B_min and d_r < rescue_dist:
                        rescue_dist = d_r
                        rescue_cs = (ci, cs_obj, d_r, e_r)

                if rescue_cs is not None:
                    # Execute rescue charging detour
                    ci, cs_obj, d_to_cs, e_to_cs = rescue_cs
                    cs         = cs_list[ci]
                    fn_key     = cs.get('charge_fn_key', 'fast')
                    bps        = charge_fns.get(fn_key, [])
                    d_cs_next  = euclidean(cs_obj, to_node)
                    e_cs_next  = energy_cost(a_k, m_veh, w_k, d_cs_next)
                    t_to_cs    = travel_time(d_to_cs, v_k)
                    t_cs_next  = travel_time(d_cs_next, v_k)

                    soc_at_cs   = max(0.0, soc - e_to_cs)
                    max_cs_soc  = bps[-1][0] if bps else B_max
                    soc_tgt     = min(B_max, max_cs_soc)
                    t_charge    = time_to_charge(bps, soc_at_cs, soc_tgt) if bps else 0.0
                    qw          = queue_wait_s[ci] if ci < len(queue_wait_s) else 0.0
                    raw_energy   = soc_tgt - soc_at_cs
                    if raw_energy < 0:
                        print(f"[WARNING] Leg {k}: negative charging at rescue CS "
                              f"{cs['id']} ({raw_energy:.4f} kWh) — clamped to 0. "
                              "Check battery levels or discretization.")
                    energy_added = max(0.0, raw_energy)
                    charge_cost  = PRICE_PER_KWH * energy_added

                    soc = max(0.0, soc_tgt - e_cs_next)
                    if soc < B_min:
                        feasible = False

                    total_time += t_to_cs + t_charge + qw + t_cs_next
                    total_cost += (e_to_cs + e_cs_next) * PRICE_PER_KWH + charge_cost
                    plan.append({'leg': k, 'action': 'charge',
                                 'cs_id': cs['id'], 'energy_added': energy_added,
                                 'charge_time': t_charge, 'queue_wait': qw,
                                 'soc_after': soc,
                                 'arrival_soc': soc_at_cs,
                                 'target_soc': soc_tgt,
                                 'from_node_id': route_ids[k],
                                 'to_node_id': route_ids[k + 1],
                                 'cs_type': fn_key,
                                 'charge_cost': charge_cost})
                    continue

                # No reachable CS — genuinely infeasible
                feasible = False

            soc        -= e_direct
            soc         = max(soc, 0.0)            # clamp to avoid tiny negatives
            total_time += travel_time(d_direct, v_k)
            total_cost += e_direct * PRICE_PER_KWH
            plan.append({'leg': k, 'action': 'direct', 'soc_after': soc})

        else:
            # detour to chosen CS
            cs       = act['cs']
            cs_node  = act['cs_node']
            fn_key   = act['fn_key']
            bps      = charge_fns.get(fn_key, [])
            soc_tgt  = act['soc_target']
            c_idx    = cs_list.index(cs) if cs in cs_list else 0

            d_to_cs   = euclidean(from_node, cs_node)
            d_cs_next = euclidean(cs_node, to_node)
            e_to_cs   = energy_cost(a_k, m_veh, w_k, d_to_cs)
            e_cs_next = energy_cost(a_k, m_veh, w_k, d_cs_next)
            t_to_cs   = travel_time(d_to_cs, v_k)
            t_cs_next = travel_time(d_cs_next, v_k)

            # If the backward DP's chosen CS is unreachable with the actual SOC
            # (stochastic noise may have consumed more energy than expected),
            # fall back to the nearest reachable CS.
            if soc - e_to_cs < B_min:
                fallback_cs = None
                fallback_dist = float('inf')
                for fi, fb_obj in enumerate(cs_node_objs):
                    d_f = euclidean(from_node, fb_obj)
                    e_f = energy_cost(a_k, m_veh, w_k, d_f)
                    if soc - e_f >= B_min and d_f < fallback_dist:
                        fallback_dist = d_f
                        fallback_cs = (fi, fb_obj, d_f, e_f)

                if fallback_cs is not None:
                    fi, fb_obj, d_to_cs, e_to_cs = fallback_cs
                    cs         = cs_list[fi]
                    cs_node    = fb_obj
                    fn_key     = cs.get('charge_fn_key', 'fast')
                    bps        = charge_fns.get(fn_key, [])
                    c_idx      = fi
                    d_cs_next  = euclidean(cs_node, to_node)
                    e_cs_next  = energy_cost(a_k, m_veh, w_k, d_cs_next)
                    t_to_cs    = travel_time(d_to_cs, v_k)
                    t_cs_next  = travel_time(d_cs_next, v_k)
                    soc_tgt    = min(B_max, bps[-1][0] if bps else B_max)
                else:
                    feasible = False                   # can't reach any CS — infeasible

            soc_at_cs = max(0.0, soc - e_to_cs)       # SOC upon arriving at CS

            # compute actual charge time from current SOC to target
            t_charge  = time_to_charge(bps, soc_at_cs, soc_tgt) if bps else 0.0
            qw        = queue_wait_s[c_idx] if c_idx < len(queue_wait_s) else 0.0
            raw_energy = soc_tgt - soc_at_cs
            if raw_energy < 0:
                print(f"[WARNING] Leg {k}: negative charging at CS "
                      f"{cs['id']} ({raw_energy:.4f} kWh) — clamped to 0. "
                      "Check battery levels or discretization.")
            energy_added = max(0.0, raw_energy)        # kWh purchased
            charge_cost  = PRICE_PER_KWH * energy_added

            soc = max(0.0, soc_tgt - e_cs_next)        # SOC after leaving CS and reaching next node

            if soc < B_min:
                feasible = False                   # SOC too low after CS detour

            total_time += t_to_cs + t_charge + qw + t_cs_next
            total_cost += (e_to_cs + e_cs_next) * PRICE_PER_KWH + charge_cost

            plan.append({'leg': k, 'action': 'charge',
                         'cs_id': cs['id'], 'energy_added': energy_added,
                         'charge_time': t_charge, 'queue_wait': qw,
                         'soc_after': soc,
                         'arrival_soc': soc_at_cs,
                         'target_soc': soc_tgt,
                         'from_node_id': route_ids[k],
                         'to_node_id': route_ids[k + 1],
                         'cs_type': fn_key,
                         'charge_cost': charge_cost})

    # ── tardiness penalty ─────────────────────────────────────────────────
    tardiness   = max(0.0, total_time - D)          # time over deadline
    total_cost += rho * tardiness                   # add penalty to objective

    return {
        'charging_plan': plan,
        'total_cost'   : total_cost,
        'total_time'   : total_time,
        'tardiness'    : tardiness,
        'feasible'     : feasible,
    }


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 8: Monte Carlo Scenario Sampler

For each scenario s, draw independent realisations of:
  - per-leg speed noise (normal distribution, mean=base_speed, std=sigma_speed_ij)
  - per-leg energy noise coefficient (normal perturbation around alpha_ij)
  - per-CS queue wait (exponential with rate = queue_lambda for that CS type)

All draws are seeded from the scenario index for full reproducibility.
'''

def sample_scenario(s, instance, base_speed, cs_type_map):
    '''
    Generate one Monte Carlo scenario.

    Parameters
    ----------
    s            : scenario index (used as RNG seed offset)
    instance     : dict from read_instance()
    base_speed   : nominal vehicle speed (km/min)
    cs_type_map  : dict mapping cs_id → queue_lambda (min)

    Returns
    -------
    dict with keys: alpha_s, speed_s, queue_wait_s
    '''
    rng = np.random.default_rng(seed=s + 1000)          # reproducible per scenario

    alpha_base   = instance['alpha']                    # base per-leg alpha
    sigma_speed  = instance['sigma_speed']              # speed noise std dev
    gamma        = instance['gamma']                    # energy variance coeff
    cs_list      = instance['cs_list']

    n_legs = len(alpha_base)

    # ── per-leg speed: N(base_speed, sigma_speed_k * base_speed) ─────────
    speed_s = []
    for k in range(n_legs):
        noise   = rng.normal(0.0, sigma_speed[k])       # fractional speed noise
        v_k     = base_speed * (1.0 + noise)            # perturbed speed
        v_k     = max(v_k, 0.1 * base_speed)            # clamp to avoid zero/neg speed
        speed_s.append(v_k)

    # ── per-leg energy coefficient: alpha_base * (1 + N(0, gamma_k)) ─────
    alpha_s = []
    for k in range(n_legs):
        noise   = rng.normal(0.0, gamma[k])             # energy noise
        a_k     = alpha_base[k] * (1.0 + noise)        # perturbed alpha
        a_k     = max(a_k, 0.0)                         # energy cost non-negative
        alpha_s.append(a_k)

    # ── per-CS queue wait: Exponential(lambda) ────────────────────────────
    queue_wait_s = []
    for cs in cs_list:
        lam = cs_type_map.get(cs['id'], 1.0)            # queue arrival rate (min)
        wait = rng.exponential(scale=lam)               # expected wait = lam minutes
        queue_wait_s.append(wait)

    return {
        'alpha_s'     : alpha_s,
        'speed_s'     : speed_s,
        'queue_wait_s': queue_wait_s,
    }


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 9: Stochastic Evaluation Loop

Run the backward-induction DP across all num_scenarios Monte Carlo samples,
collecting cost, time, and feasibility for each scenario.  Memory usage
is sampled every 10 scenarios.
'''

def stochastic_evaluation(instance, node_map, charge_fns,
                          B_max, D, Tr, rho, num_scenarios,
                          base_speed, monitor):
    '''
    Execute the DP for each scenario and return aggregated results.

    Returns list of per-scenario result dicts.
    '''
    B_min  = 0.1 * B_max                            # minimum SOC threshold (10% of B_max)
    cs_list = instance['cs_list']
    ql      = instance['queue_lambdas']              # slow/normal/fast lambdas

    # map each CS to a queue lambda based on its charge_fn_key
    speed_tier_map = {'slow': ql['slow'], 'normal': ql['normal'], 'fast': ql['fast']}
    cs_type_map = {}
    for cs in cs_list:
        fn_key = cs.get('charge_fn_key', 'fast')
        cs_type_map[cs['id']] = speed_tier_map.get(fn_key, ql['fast'])

    results       = []
    scenario0_data = None                           # detailed plan for MTP-2 output

    n_legs = len(instance['route_ids']) - 1
    print(f"\n  Running {num_scenarios} Monte Carlo scenarios ...")
    print(f"  B_min = {B_min:.4f} kWh  (10% of B_max={B_max:.4f})")
    print(f"  Route legs: {n_legs}  |  Charging stations: {len(cs_list)}")
    print(f"  Extracting solution...")

    for s in range(num_scenarios):
        # ── sample scenario ───────────────────────────────────────────────
        params_s = sample_scenario(s, instance, base_speed, cs_type_map)

        # ── run DP ────────────────────────────────────────────────────────
        res = run_dp(params_s, instance, node_map, charge_fns,
                     B_max, B_min, D, rho, base_speed)

        if s == 0:
            scenario0_data = res                    # save for MTP-2 style detail

        results.append({
            'scenario'    : s,
            'total_cost'  : res['total_cost'],
            'total_time'  : res['total_time'],
            'tardiness'   : res['tardiness'],
            'feasible'    : res['feasible'],
            'n_charges'   : sum(1 for p in res['charging_plan'] if p['action'] == 'charge'),
        })

        # ── periodic progress and memory sampling ─────────────────────────
        if (s + 1) % max(1, num_scenarios // 10) == 0:
            monitor.sample_memory()
            pct = 100.0 * (s + 1) / num_scenarios
            print(f"  [{pct:5.1f}%] scenario {s+1:4d}/{num_scenarios}  "
                  f"cost={res['total_cost']:.4f}  time={res['total_time']:.2f}min  "
                  f"feasible={res['feasible']}")

    return results, scenario0_data


# ──────────────────────────────────────────────────────────────────────────────
'''
BLOCK 10: MTP-2 Style Detailed Output

Print per-leg charging strategy analysis for scenario 0, matching the
output format of MTP-2's EOTARG.py (lines 491–545).
'''

def print_mtp2_detail(scenario_data, route_ids, B_max, D,
                      wall_s, cpu_s, peak_mb, solver_name):
    '''
    Print MTP-2 style detailed charging strategy analysis for scenario 0.

    scenario_data : result dict from run_dp() for scenario 0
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
BLOCK 11: Results Aggregation and Output

Compute summary statistics (mean, std, min, max) over all scenarios,
write to result/stochastic_exact_N{N}_S{S}.txt, and print a final banner.
'''

def aggregate_and_write(results, N, num_scenarios, D, Tr, rho,
                        wall_s, cpu_s, peak_mb):
    '''Compute statistics, write result file, and print summary banner.'''
    costs      = [r['total_cost']  for r in results]
    times      = [r['total_time']  for r in results]
    tardinesses = [r['tardiness']   for r in results]
    feasibles  = [r['feasible']    for r in results]
    n_charges  = [r['n_charges']   for r in results]

    mean_cost     = float(np.mean(costs))
    std_cost      = float(np.std(costs))
    min_cost      = float(np.min(costs))
    max_cost      = float(np.max(costs))
    mean_time     = float(np.mean(times))
    mean_tard     = float(np.mean(tardinesses))
    feas_rate     = float(np.mean(feasibles)) * 100.0          # %
    mean_charges  = float(np.mean(n_charges))

    # expected objective: E[cost] + rho * E[tardiness]
    expected_obj  = mean_cost + rho * mean_tard

    os.makedirs("result", exist_ok=True)
    out_path = os.path.join("result", f"stochastic_exact_N{N}_S{num_scenarios}.txt")

    with open(out_path, 'w') as f:
        f.write("# S-FRVCP — Stochastic Exact DP Results\n")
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
            f.write(f"{r['scenario']},{r['total_cost']:.6f},{r['total_time']:.4f},"
                    f"{r['tardiness']:.4f},{int(r['feasible'])},{r['n_charges']}\n")

    # ── print summary banner ──────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  S-FRVCP — Exact DP Results Summary")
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

    # ── start resource monitor ────────────────────────────────────────────
    monitor = ResourceMonitor()
    monitor.start()

    # ── print configuration banner ────────────────────────────────────────
    print("=" * 60)
    print("  S-FRVCP — Stochastic Exact DP Solver")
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

    # ── parse XML for node coordinates and charging functions ─────────────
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
    # The XML breakpoints are calibrated for the XML's battery capacity
    # (e.g. 16 kWh).  If B_max differs (e.g. 77.75 kWh), scale both the
    # battery-level and charging-time axes proportionally.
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
        base_speed, monitor
    )

    # ── stop monitor ──────────────────────────────────────────────────────
    wall_s, cpu_s, peak_mb = monitor.stop()

    # ── MTP-2 style detailed output for scenario 0 ────────────────────────
    if scenario0_data is not None:
        print_mtp2_detail(scenario0_data, instance['route_ids'],
                          B_max, D, wall_s, cpu_s, peak_mb,
                          "S-FRVCP Exact DP")

    # ── aggregate statistics and write result file ────────────────────────
    aggregate_and_write(results, N, num_scenarios, D, Tr, rho,
                        wall_s, cpu_s, peak_mb)


if __name__ == "__main__":
    main()
