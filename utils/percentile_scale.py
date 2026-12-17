"""
One Wisconsin County Percentile Scale (v30.6).

Puts every CARA risk domain onto the same 72-county Wisconsin midpoint
percentile scale (0-1, equivalent to 0-100 percentile divided by 100)
before weighting, and applies CDC Social Vulnerability Index (SVI)
exactly once at the composite layer with a documented weight.

Scale rules:
  1. Midpoint percentile: for each county with a finite numeric raw score x
     among N valid Wisconsin counties (N <= 72),
         percentile(x) = (count(v < x) + 0.5 * count(v == x)) / N
     - Range for N=72 with no ties is [0.5/72, 71.5/72] = [0.0069, 0.9931].
     - No county is forced to 0.0 or 1.0 (unlike min-max scaling).
     - Ties receive the exact average rank (no arbitrary alphabetical ordering).
     - Missing values (None/NaN/inf) are excluded from N and remain None.
  2. Single SVI step: CDC SVI is NOT applied inside individual hazard
     calculators. Instead, overall CDC SVI is itself placed on the 72-county
     Wisconsin midpoint percentile scale and blended once into the overall
     composite:
         total_risk_score = (1 - w_svi) * hazard_composite + w_svi * svi_pct
     where w_svi defaults to 0.15 (configured in config/risk_weights.yaml).
  3. Risk labels (recalibrated to the percentile scale):
         < 0.33  -> Low Risk      (bottom third of Wisconsin counties)
         < 0.67  -> Moderate Risk (middle third of Wisconsin counties)
         >= 0.67 -> High Risk     (top third of Wisconsin counties)
"""

from __future__ import annotations

import logging
import math
import threading
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# Canonical 72 Wisconsin counties (alphabetical)
WI_72_COUNTIES = (
    "Adams", "Ashland", "Barron", "Bayfield", "Brown", "Buffalo", "Burnett",
    "Calumet", "Chippewa", "Clark", "Columbia", "Crawford", "Dane", "Dodge",
    "Door", "Douglas", "Dunn", "Eau Claire", "Florence", "Fond du Lac",
    "Forest", "Grant", "Green", "Green Lake", "Iowa", "Iron", "Jackson",
    "Jefferson", "Juneau", "Kenosha", "Kewaunee", "La Crosse", "Lafayette",
    "Langlade", "Lincoln", "Manitowoc", "Marathon", "Marinette", "Marquette",
    "Menominee", "Milwaukee", "Monroe", "Oconto", "Oneida", "Outagamie",
    "Ozaukee", "Pepin", "Pierce", "Polk", "Portage", "Price", "Racine",
    "Richland", "Rock", "Rusk", "Sauk", "Sawyer", "Shawano", "Sheboygan",
    "St. Croix", "Taylor", "Trempealeau", "Vernon", "Vilas", "Walworth",
    "Washburn", "Washington", "Waukesha", "Waupaca", "Waushara", "Winnebago",
    "Wood",
)

_COUNTY_CANONICAL = {c.lower(): c for c in WI_72_COUNTIES}
_COUNTY_CANONICAL["st croix"] = "St. Croix"
_COUNTY_CANONICAL["saint croix"] = "St. Croix"
_COUNTY_CANONICAL["fond du lac"] = "Fond du Lac"
_COUNTY_CANONICAL["green lake"] = "Green Lake"
_COUNTY_CANONICAL["la crosse"] = "La Crosse"
_COUNTY_CANONICAL["eau claire"] = "Eau Claire"

# Percentile thresholds for Low / Moderate / High risk labels
LOW_THRESHOLD = 0.33
HIGH_THRESHOLD = 0.67

_cache_lock = threading.Lock()
_statewide_table_cache: Optional[Dict[str, Dict[str, Optional[float]]]] = None


def normalize_county_name(county_name: str) -> str:
    """Normalize a Wisconsin county name to its canonical WI_72_COUNTIES spelling."""
    if not county_name:
        return ""
    cleaned = str(county_name).replace(" County", "").replace(" county", "").strip()
    return _COUNTY_CANONICAL.get(cleaned.lower(), cleaned)


def _is_finite_number(val: Any) -> bool:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    return math.isfinite(float(val))


def midpoint_percentiles(
    values_by_county: Dict[str, Optional[float]],
) -> Dict[str, Optional[float]]:
    """Convert raw county values to Wisconsin midpoint percentiles on (0, 1).

    For each county with a finite numeric value x among N valid counties:
        pct = (count(v < x) + 0.5 * count(v == x)) / N

    Missing/None/NaN entries are excluded from N and returned as None.
    """
    valid = {
        k: float(v)
        for k, v in values_by_county.items()
        if _is_finite_number(v)
    }
    n = len(valid)
    out: Dict[str, Optional[float]] = {}
    if n == 0:
        for k in values_by_county:
            out[k] = None
        return out

    vals = list(valid.values())
    for k in values_by_county:
        if k not in valid:
            out[k] = None
            continue
        x = valid[k]
        below = sum(1 for v in vals if v < x)
        equal = sum(1 for v in vals if v == x)
        out[k] = (below + 0.5 * equal) / n
    return out


def risk_label_from_percentile(score: Optional[float]) -> str:
    """Return Low / Moderate / High Risk from a 0-1 Wisconsin percentile score."""
    if not _is_finite_number(score):
        return "Unavailable"
    s = float(score)
    if s >= HIGH_THRESHOLD:
        return "High"
    if s >= LOW_THRESHOLD:
        return "Moderate"
    return "Low"


def apply_single_svi_composite(
    hazard_composite: Optional[float],
    svi_percentile: Optional[float],
    svi_weight: float = 0.15,
) -> Optional[float]:
    """Apply CDC SVI once at the composite layer with documented weight w_svi.

    Returns (1 - w_svi) * hazard_composite + w_svi * svi_percentile.
    If svi_percentile is unavailable, returns hazard_composite unchanged.
    """
    if not _is_finite_number(hazard_composite):
        return None
    h = float(hazard_composite)
    w = max(0.0, min(0.5, float(svi_weight)))
    if not _is_finite_number(svi_percentile) or w == 0.0:
        return max(0.0, min(1.0, h))
    s = float(svi_percentile)
    return max(0.0, min(1.0, (1.0 - w) * h + w * s))


def clear_percentile_cache() -> None:
    """Clear the cached 72-county statewide percentile table (used by tests)."""
    global _statewide_table_cache
    with _cache_lock:
        _statewide_table_cache = None


def _build_statewide_percentile_table() -> Dict[str, Dict[str, Optional[float]]]:
    """Compute raw hazard-only scores for all 72 WI counties and convert every
    domain, natural-hazard sub-score, and overall SVI to its Wisconsin county
    midpoint percentile on (0, 1).
    """
    from utils.request_context import cache_only_context
    from utils.natural_hazards_risk import (
        calculate_enhanced_flood_risk,
        calculate_enhanced_tornado_risk,
        calculate_enhanced_winter_storm_risk,
        calculate_enhanced_thunderstorm_risk,
        calculate_enhanced_straight_line_wind_risk,
    )
    from utils.active_shooter_risk import calculate_active_shooter_risk
    from utils.wi_dhs_hvi import get_hvi_data
    from utils.strategic_assessments import get_strategic_air_quality_assessment
    from utils.dam_failure_risk import calculate_dam_failure_risk
    from utils.vector_borne_disease_risk import calculate_vector_borne_disease_risk
    from utils.hazmat_industrial_risk import calculate_hazmat_industrial_risk
    from utils.hazmat_agricultural_risk import calculate_hazmat_agricultural_risk
    from utils.disease_surveillance import calculate_infectious_disease_risk
    from utils.svi_data import get_svi_data
    from utils.data_processor import load_nri_data, get_wi_jurisdictions
    from utils.config_manager import get_config_manager

    raw: Dict[str, Dict[str, Optional[float]]] = {
        "flood": {},
        "tornado": {},
        "winter_storm": {},
        "thunderstorm": {},
        "straight_line_wind": {},
        "active_shooter": {},
        "extreme_heat": {},
        "air_quality": {},
        "dam_failure": {},
        "vector_borne_disease": {},
        "hazmat_industrial": {},
        "hazmat_agricultural": {},
        "health_metrics": {},
        "svi_overall": {},
    }

    # Map canonical county -> representative jurisdiction_id for health_metrics lookup
    county_to_jid: Dict[str, str] = {}
    try:
        for j in get_wi_jurisdictions():
            c = normalize_county_name(j.get("county", ""))
            if c and c not in county_to_jid and not str(j.get("id", "")).startswith("T"):
                county_to_jid[c] = j["id"]
    except Exception:
        pass

    with cache_only_context(label="percentile_scale:build_72_county_table"):
        nri_data = load_nri_data()
        neutral_nri = nri_data.get("_neutral_fallback") or {
            "flood_risk": 0.33,
            "tornado_risk": 0.35,
            "winter_storm_risk": 0.40,
        }

        for county in WI_72_COUNTIES:
            c_nri = nri_data.get(county, neutral_nri)

            # 1. Natural Hazards sub-scores (hazard-only, no SVI, NRI once)
            raw["flood"][county] = calculate_enhanced_flood_risk(county).get("overall")
            raw["tornado"][county] = calculate_enhanced_tornado_risk(county).get("overall")
            raw["winter_storm"][county] = calculate_enhanced_winter_storm_risk(county).get("overall")
            raw["thunderstorm"][county] = calculate_enhanced_thunderstorm_risk(
                county
            ).get("overall")
            raw["straight_line_wind"][county] = calculate_enhanced_straight_line_wind_risk(
                county
            ).get("overall")

            # 2. Active Shooter (raw model output, no 15% shrink / 0.10 floor / SVI)
            raw["active_shooter"][county] = calculate_active_shooter_risk(county).get(
                "active_shooter_risk"
            )

            # 3. Extreme Heat (raw WI DHS HVI z-score, no min-max forcing to 0.0)
            hvi = get_hvi_data(county)
            if isinstance(hvi, dict) and _is_finite_number(hvi.get("hvi_zscore_mean")):
                raw["extreme_heat"][county] = float(hvi["hvi_zscore_mean"])
            elif isinstance(hvi, dict) and _is_finite_number(hvi.get("vulnerability_score")):
                raw["extreme_heat"][county] = float(hvi["vulnerability_score"])
            else:
                raw["extreme_heat"][county] = None

            # 4. Air Quality (raw strategic baseline, no SVI multiplier)
            jid = county_to_jid.get(county, "1")
            try:
                aq = get_strategic_air_quality_assessment(county, jid)
                raw["air_quality"][county] = aq.get("composite_risk_score") if isinstance(aq, dict) else None
            except Exception:
                raw["air_quality"][county] = None

            # 5. Dam Failure (hazard-only, no SVI)
            raw["dam_failure"][county] = calculate_dam_failure_risk(county).get("overall")

            # 6. Vector-Borne Disease (hazard-only, no SVI)
            raw["vector_borne_disease"][county] = calculate_vector_borne_disease_risk(
                county
            ).get("overall")

            # 7. Industrial & Agricultural Hazmat (hazard-only, no SVI)
            raw["hazmat_industrial"][county] = calculate_hazmat_industrial_risk(
                county
            ).get("overall")
            raw["hazmat_agricultural"][county] = calculate_hazmat_agricultural_risk(
                county
            ).get("overall")

            # 8. Health Metrics (v30.8: county-specific strategic health indicators,
            #    independent of weekly statewide surveillance signals)
            from utils.county_health_domain import get_county_strategic_health
            sh = get_county_strategic_health(county)
            raw["health_metrics"][county] = (
                float(sh["raw_health_score"])
                if isinstance(sh, dict) and _is_finite_number(sh.get("raw_health_score"))
                else None
            )

            # 9. CDC SVI overall (for single composite SVI step)
            svi = get_svi_data(county) or {}
            svi_src = svi.get("themes") if isinstance(svi.get("themes"), dict) else svi
            svi_overall = svi.get("overall")
            if not _is_finite_number(svi_overall):
                # Average of 4 themes if overall is not explicitly stored
                tvals = [
                    float(svi_src[k])
                    for k in ("socioeconomic", "household_composition", "minority_status", "housing_transportation")
                    if _is_finite_number(svi_src.get(k))
                ]
                svi_overall = (sum(tvals) / len(tvals)) if tvals else None
            raw["svi_overall"][county] = float(svi_overall) if _is_finite_number(svi_overall) else None

    # Convert every domain & sub-hazard to Wisconsin county midpoint percentiles
    pct: Dict[str, Dict[str, Optional[float]]] = {
        key: midpoint_percentiles(cmap) for key, cmap in raw.items()
    }

    # Combine the 5 natural-hazard sub-percentiles via YAML natural_hazards_weights
    # (weighted RMS), then percentile-rank that combined natural_hazards score
    # across all 72 Wisconsin counties so natural_hazards sits on the exact same
    # uniform 0-1 Wisconsin percentile scale as every other domain.
    cfg = get_config_manager()
    nh_weights = cfg.config.get("natural_hazards_weights") or {
        "flood": 0.25,
        "tornado": 0.25,
        "winter_storm": 0.25,
        "thunderstorm": 0.10,
        "straight_line_wind": 0.15,
    }
    nh_combined_raw: Dict[str, Optional[float]] = {}
    for county in WI_72_COUNTIES:
        w_sum = 0.0
        sq_sum = 0.0
        for sub_k, w in nh_weights.items():
            v = pct.get(sub_k, {}).get(county)
            if w > 0 and _is_finite_number(v):
                w_sum += w
                sq_sum += w * (float(v) ** 2)
        nh_combined_raw[county] = math.sqrt(sq_sum / w_sum) if w_sum > 0 else None

    pct["natural_hazards"] = midpoint_percentiles(nh_combined_raw)
    logger.info(
        "Built 72-county Wisconsin midpoint percentile table across %d domains/sub-hazards",
        len(pct),
    )
    return pct


def get_statewide_domain_percentiles() -> Dict[str, Dict[str, Optional[float]]]:
    """Return the cached 72-county Wisconsin midpoint percentile table."""
    global _statewide_table_cache
    if _statewide_table_cache is not None:
        return _statewide_table_cache
    with _cache_lock:
        if _statewide_table_cache is None:
            _statewide_table_cache = _build_statewide_percentile_table()
        return _statewide_table_cache


def get_county_domain_percentiles(county_name: str) -> Dict[str, Optional[float]]:
    """Return all domain & sub-hazard Wisconsin percentiles for one county."""
    canonical = normalize_county_name(county_name)
    table = get_statewide_domain_percentiles()
    return {domain: cmap.get(canonical) for domain, cmap in table.items()}
