"""
utils.py  (StochasticDynamic)
-----------------------------
Shared stochastic-model utilities for the SD-FRVCP.

Includes:
* Arc energy mean and variance (Equations 8–9 from the formulation).
* Probit / z-score helper for chance-constraint evaluation.
* Log-normal travel-time sampling helpers.
* Variance propagation and reset logic (Equations 10–12).
"""

from __future__ import annotations

import math
import random
from typing import Optional


# ---------------------------------------------------------------------------
# Arc energy statistics (SD-FRVCP Equations 8–9)
# ---------------------------------------------------------------------------

def arc_energy_mean(
    distance_km: float,
    payload_kg: float,
    m_veh_kg: float,
    alpha: float,
    beta: float,
) -> float:
    """Expected arc energy consumption μ_ij(w) in kWh.

    μ_ij(w) = d_ij · [α_ij · (M_veh + w) + β_ij]

    Parameters
    ----------
    alpha : float
        Linear mass coefficient (kWh / (km·kg)).
    beta : float
        Speed-independent baseline consumption (kWh / km).
    """
    return distance_km * (alpha * (m_veh_kg + payload_kg) + beta)


def arc_energy_variance(
    distance_km: float,
    payload_kg: float,
    m_veh_kg: float,
    gamma: float,
) -> float:
    """Arc energy variance σ²_ij(w) in kWh².

    σ²_ij(w) = d_ij · γ_ij · (M_veh + w)²

    Parameters
    ----------
    gamma : float
        Quadratic mass-speed uncertainty coefficient.
    """
    return distance_km * gamma * (m_veh_kg + payload_kg) ** 2


# ---------------------------------------------------------------------------
# Battery state propagation (Equations 10–12)
# ---------------------------------------------------------------------------

def update_soc(
    soc: float,
    arc_mean: float,
    energy_recharged: float = 0.0,
) -> float:
    """Update expected SOC after traversing an arc (Equation 10).

    b_j = b_i − μ_ij + q_j
    """
    return soc - arc_mean + energy_recharged


def update_variance(
    variance: float,
    arc_var: float,
    charging_event: bool = False,
) -> float:
    """Propagate energy variance with optional reset at charging station (Eq. 11).

    If a charging event occurs, variance resets to zero (renewal process).

    Δ_j = (1 − y_j) · (Δ_i + σ²_ij)
    """
    if charging_event:
        return 0.0
    return variance + arc_var


def chance_constraint_lhs(
    soc: float,
    variance: float,
    arc_mean: float,
    arc_var: float,
    epsilon: float,
) -> float:
    """Return the LHS of the battery safety chance constraint (Equation 12).

    LHS = (b_i − μ_ij) − Φ⁻¹(1−ε) · √(Δ_i + σ²_ij)

    The constraint requires LHS ≥ B_min.
    """
    z = z_score_probit(1.0 - epsilon)
    return (soc - arc_mean) - z * math.sqrt(max(variance + arc_var, 0.0))


# ---------------------------------------------------------------------------
# Statistical helpers
# ---------------------------------------------------------------------------

def z_score_probit(p: float) -> float:
    """Φ⁻¹(p) — quantile of the standard normal distribution.

    Uses the rational approximation by Peter Acklam (max error < 1.15e-9),
    avoiding any dependency on ``scipy`` or ``math.erfinv`` (Python ≥ 3.12).

    Parameters
    ----------
    p : float
        Probability in (0, 1).  E.g. 0.95 for a 95% confidence level.
    """
    if not (0.0 < p < 1.0):
        raise ValueError(f"p must be in (0, 1), got {p}.")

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


def lognormal_params(mean: float, cv: float) -> tuple[float, float]:
    """Convert (mean, coefficient-of-variation) to log-normal (mu_ln, sigma_ln).

    Parameters
    ----------
    mean : float
        Desired mean of the log-normal distribution.  Must be > 0.
    cv : float
        Coefficient of variation (std / mean).  Must be ≥ 0.

    Returns
    -------
    (mu_ln, sigma_ln) : tuple[float, float]
        Parameters of the underlying normal distribution.

    Raises
    ------
    ValueError
        If *mean* is not positive or *cv* is negative.
    """
    if mean <= 0.0:
        raise ValueError(f"mean must be positive, got {mean}.")
    if cv < 0.0:
        raise ValueError(f"cv must be non-negative, got {cv}.")
    sigma_ln = math.sqrt(math.log(1.0 + cv ** 2))
    mu_ln = math.log(mean) - 0.5 * sigma_ln ** 2
    return mu_ln, sigma_ln


def sample_travel_time(
    mean_min: float,
    cv: float,
    rng: Optional[random.Random] = None,
) -> float:
    """Sample a stochastic travel time from a log-normal distribution.

    Parameters
    ----------
    mean_min : float
        Expected travel time in minutes.
    cv : float
        Coefficient of variation (traffic variability).
    rng : random.Random, optional
        Random number generator instance.  Uses ``random`` module if None.
    """
    if mean_min <= 0.0:
        return 0.0
    mu_ln, sigma_ln = lognormal_params(mean_min, cv)
    gen = rng if rng is not None else random
    return gen.lognormvariate(mu_ln, sigma_ln)
