"""
utils.py  (DOM)
---------------
Shared utilities for the DOM (Deterministic Optimisation Methods) module.

Includes:
* Piecewise-linear (PWL) charging-curve helpers
* State-space construction utilities
* XML instance parser for standard FRVCP benchmark files
* Miscellaneous numerical helpers
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Piecewise-linear charging helpers
# ---------------------------------------------------------------------------

def pwl_charging_time(
    soc_start: float,
    soc_end: float,
    breakpoints: List[float],
    gradients: List[float],
) -> float:
    """Compute charging time (minutes) from *soc_start* to *soc_end* using a
    piecewise-linear charging function.

    Parameters
    ----------
    soc_start : float
        Starting SOC (kWh).
    soc_end : float
        Target SOC (kWh).  Must be ≥ soc_start.
    breakpoints : list[float]
        SOC values (kWh) delimiting the linear segments, in ascending order.
        Length n+1 for n segments.
    gradients : list[float]
        Charging-time gradient (min/kWh) for each segment.  Length n.

    Returns
    -------
    float
        Total charging time in minutes.
    """
    if soc_end <= soc_start:
        return 0.0

    total_time = 0.0
    soc = soc_start

    for seg in range(len(gradients)):
        seg_lo = breakpoints[seg]
        seg_hi = breakpoints[seg + 1]

        if soc >= seg_hi:
            continue  # segment already passed

        effective_lo = max(soc, seg_lo)
        effective_hi = min(soc_end, seg_hi)

        if effective_lo >= effective_hi:
            if soc_end <= seg_lo:
                break
            continue

        delta_e = effective_hi - effective_lo
        total_time += delta_e * gradients[seg]

        if soc_end <= seg_hi:
            break  # finished within this segment

    return total_time


def pwl_charging_cost(
    soc_start: float,
    soc_end: float,
    breakpoints: List[float],
    cost_per_kwh: List[float],
) -> float:
    """Compute electricity cost for charging from *soc_start* to *soc_end*.

    This function reuses :func:`pwl_charging_time` since cost accumulation
    follows the same piecewise-linear structure: multiplying each energy
    increment (kWh) by the corresponding segment rate gives both time and
    cost.  Here the ``cost_per_kwh`` list plays the role of the per-segment
    rate ($/kWh instead of min/kWh).

    Parameters follow the same convention as :func:`pwl_charging_time`,
    with ``cost_per_kwh`` as the per-segment rate.
    """
    return pwl_charging_time(soc_start, soc_end, breakpoints, cost_per_kwh)


# ---------------------------------------------------------------------------
# Arc-energy computation
# ---------------------------------------------------------------------------

def arc_energy_mean(
    distance_km: float,
    payload_kg: float,
    m_veh_kg: float,
    alpha: float,
    beta: float,
) -> float:
    """Expected arc energy consumption (kWh) from the SD-FRVCP formulation.

    μ(w) = d · [α · (M_veh + w) + β]

    Parameters
    ----------
    alpha : float  Physics constant (kWh / (km·kg)).
    beta : float   Speed-independent baseline (kWh / km).
    """
    return distance_km * (alpha * (m_veh_kg + payload_kg) + beta)


def arc_energy_variance(
    distance_km: float,
    payload_kg: float,
    m_veh_kg: float,
    gamma: float,
) -> float:
    """Arc energy variance (kWh²) from the SD-FRVCP formulation.

    σ²(w) = d · γ · (M_veh + w)²
    """
    return distance_km * gamma * (m_veh_kg + payload_kg) ** 2


# ---------------------------------------------------------------------------
# XML instance parser
# ---------------------------------------------------------------------------

def parse_xml_instance(filepath: str | Path) -> dict:
    """Parse a standard FRVCP benchmark XML instance file.

    Supported format: E-VRPTW / FRVCP benchmarks used in Montoya et al. and
    related work.

    Parameters
    ----------
    filepath : str or Path
        Path to the XML file.

    Returns
    -------
    dict
        Parsed instance dictionary compatible with ``FRVCPModel`` and
        ``DPSolver``.

    TODO: implement parser once XML schema is confirmed.
    """
    raise NotImplementedError(
        "parse_xml_instance() — implement after confirming XML schema "
        "from benchmark files (e.g., tc2c320s38ct4.xml)."
    )


# ---------------------------------------------------------------------------
# Numerical helpers
# ---------------------------------------------------------------------------

def z_score(confidence_level: float) -> float:
    """Return the z-score for a given one-sided confidence level.

    Uses the rational approximation by Peter Acklam (max error < 1.15e-9),
    avoiding any dependency on ``scipy`` or ``math.erfinv`` (Python ≥ 3.12).

    Parameters
    ----------
    confidence_level : float
        Desired probability mass, e.g. 0.95 for a 95% chance constraint.

    Returns
    -------
    float
        Φ⁻¹(confidence_level)
    """
    if not (0.0 < confidence_level < 1.0):
        raise ValueError("confidence_level must be strictly between 0 and 1.")

    # Rational-approximation coefficients (Acklam, 2010)
    a = [-3.969683028665376e+01,  2.209460984245205e+02,
         -2.759285104469687e+02,  1.383577518672690e+02,
         -3.066479806614716e+01,  2.506628277459239e+00]
    b = [-5.447609879822406e+01,  1.615858368580409e+02,
         -1.556989798598866e+02,  6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01,
         -2.400758277161838e+00, -2.549732539343734e+00,
          4.374664141464968e+00,  2.938163982698783e+00]
    d = [ 7.784695709041462e-03,  3.224671290700398e-01,
          2.445134137142996e+00,  3.754408661907416e+00]

    p = confidence_level
    p_low  = 0.02425
    p_high = 1.0 - p_low

    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
               ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0)
    elif p <= p_high:
        q = p - 0.5
        r = q * q
        return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / \
               (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1.0)
    else:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / \
                ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0)
