#!/usr/bin/env python
"""
CARA Scoring Notebook (executable script)

Recomputes every Wisconsin jurisdiction's domain scores and overall
PHRAT composite risk score from the dated data snapshots and bundled
static datasets, and prints a plain, readable report.

Why this exists
---------------
A reviewer should be able to read one file from top to bottom, see
which dated snapshots and weights go into the scores, run it, and get
the exact same numbers the web app displays.

Usage (from the project root):

    # Print the snapshot inventory, weights, and all 84 jurisdiction scores:
    python scripts/score_from_snapshots.py

    # Print a detailed step-by-step breakdown for one county or jurisdiction:
    python scripts/score_from_snapshots.py --county Dane
    python scripts/score_from_snapshots.py --jurisdiction 13

    # Export all scores to a CSV file:
    python scripts/score_from_snapshots.py --csv /tmp/cara_scores.csv

    # Verify that every recomputed domain and overall score matches the app:
    python scripts/score_from_snapshots.py --verify

Note on method version
----------------------
This script reflects CARA's current scoring method: per-domain EVR and
source-specific calculators, SVI post-adjustments, weighted-RMS natural
hazards, and the PHRAT quadratic mean (p = 2) with weight
renormalization over available domains. When future tasks update the
scoring scale, air quality, or health domain formulas, update this
script and its match test in lockstep.
"""

import argparse
import csv
import logging
import math
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Silence verbose app INFO logs when run as a report script.
logging.basicConfig(level=logging.ERROR)

DOMAIN_COLUMNS = [
    ("total_risk_score", "Overall"),
    ("natural_hazards_risk", "NatHaz"),
    ("health_risk", "Health"),
    ("active_shooter_risk", "ActSht"),
    ("extreme_heat_risk", "Heat"),
    ("air_quality_risk", "AirQ"),
    ("dam_failure_risk", "Dam"),
    ("vector_borne_disease_risk", "VBD"),
    ("hazmat_industrial_risk", "HazInd"),
    ("hazmat_agricultural_risk", "HazAg"),
]


# ---------------------------------------------------------------------------
# Step 1: Helper functions for the exact scoring formulas
# ---------------------------------------------------------------------------

def _coerce_unit(value: Any, default: float = 0.5) -> float:
    try:
        v = float(value)
        if math.isnan(v) or math.isinf(v):
            return default
        return max(0.0, min(1.0, v))
    except (TypeError, ValueError):
        return default


def _is_available(value: Any) -> bool:
    if value is None:
        return False
    try:
        v = float(value)
    except (TypeError, ValueError):
        return False
    return not (math.isnan(v) or math.isinf(v))


def combine_natural_hazards(natural_hazards: Dict[str, Any]) -> Optional[float]:
    """Weighted RMS of the four natural-hazard buckets.

    Thunderstorm (hail + lightning, 0.10) and straight-line wind (0.15)
    are combined first via an inner 40/60 RMS so their joint weight in
    the outer RMS stays 0.25, matching flood (0.25), tornado (0.25),
    and winter storm (0.25). Missing buckets drop out and remaining
    weights renormalize.
    """
    skip = {
        "nri_neutral_fallback",
        "tribal_status",
        "tribal_counties",
        "tribal_primary_county",
        "tribal_trust_land_fraction",
        "tribal_has_trust_land",
    }
    working = {
        k: float(v)
        for k, v in natural_hazards.items()
        if k not in skip and isinstance(v, (int, float)) and v is not None
    }
    if not working:
        return None

    ts = working.pop("thunderstorm", None)
    slw = working.pop("straight_line_wind", None)
    if ts is not None and slw is not None:
        working["_thunderstorm_combined"] = math.sqrt(0.4 * ts * ts + 0.6 * slw * slw)
    elif ts is not None:
        working["_thunderstorm_combined"] = ts
    elif slw is not None:
        working["_thunderstorm_combined"] = slw

    nh_weights = {
        "flood": 0.25,
        "tornado": 0.25,
        "winter_storm": 0.25,
        "_thunderstorm_combined": 0.25,
    }
    pairs = [(working[k], nh_weights[k]) for k in working if k in nh_weights]
    total_w = sum(w for _, w in pairs)
    if not pairs or total_w <= 0:
        return None
    return math.sqrt(sum(w * v * v for v, w in pairs) / total_w)


def phrat_quadratic_mean(
    raw_values: Dict[str, Optional[float]],
    weights_full: Dict[str, float],
) -> Tuple[Optional[float], Dict[str, float], List[str], List[str]]:
    """Drexel PHRAT quadratic mean (p = 2) with dropout renormalization.

        Total = sqrt( sum(w_i * risk_i^2) )  over available domains,
        where w_i are renormalized to sum to 1.0.
    """
    included = []
    excluded = []
    clamped = {}
    for key in weights_full:
        val = raw_values.get(key)
        if _is_available(val):
            clamped[key] = max(0.0, min(1.0, float(val)))
            included.append(key)
        else:
            excluded.append(key)

    present_w = sum(weights_full[k] for k in included)
    if not included or present_w <= 0:
        return None, {}, included, excluded

    renorm = {k: weights_full[k] / present_w for k in included}
    weighted_sq = sum(renorm[k] * (clamped[k] ** 2) for k in included)
    score = max(0.0, min(1.0, math.sqrt(weighted_sq)))
    return score, renorm, included, excluded


# ---------------------------------------------------------------------------
# Step 2: Recompute one jurisdiction directly from snapshots and calculators
# ---------------------------------------------------------------------------

def recompute_jurisdiction(
    jurisdiction: Dict[str, Any],
    county_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Recompute all domain scores and the overall PHRAT score for one jurisdiction."""
    from utils.config_manager import get_config_manager
    from utils.request_context import cache_only_context
    from utils.data_processor import calculate_jurisdiction_risk
    from utils.tribal_boundaries import calculate_tribal_risk
    from utils.svi_data import get_svi_data
    from utils.svi_helpers import apply_svi_multiplier
    from utils.disease_surveillance import calculate_infectious_disease_risk
    from utils.active_shooter_risk import calculate_active_shooter_risk
    from utils.climate_adjusted_risk import calculate_enhanced_extreme_heat_risk
    from utils.strategic_assessments import get_strategic_air_quality_assessment
    from utils.air_quality_data import get_air_quality_risk
    from utils.dam_failure_risk import calculate_dam_failure_risk
    from utils.vector_borne_disease_risk import calculate_vector_borne_disease_risk
    from utils.hazmat_industrial_risk import calculate_hazmat_industrial_risk
    from utils.hazmat_agricultural_risk import calculate_hazmat_agricultural_risk
    from utils.jurisdiction_mapping_code import get_counties_for_jurisdiction
    from utils.census_data_loader import wisconsin_census

    jid = jurisdiction["id"]

    # Multi-county health departments: population-weighted average across served counties
    if county_override is None and not jid.startswith("T"):
        served_counties = get_counties_for_jurisdiction(jid)
        if len(served_counties) > 1:
            per_c = {c: recompute_jurisdiction(jurisdiction, county_override=c) for c in served_counties}
            pops = {c: float(wisconsin_census.get_county_population(c) or 1.0) for c in served_counties}
            tot_pop = sum(pops.values())
            pw = {c: pops[c] / tot_pop for c in served_counties}

            def _wm(vals):
                num = sum(pw[c] * float(v) for c, v in vals.items() if isinstance(v, (int, float)) and not isinstance(v, bool))
                den = sum(pw[c] for c, v in vals.items() if isinstance(v, (int, float)) and not isinstance(v, bool))
                return (num / den) if den > 0 else None

            nh_sub = {}
            for k in ("flood", "tornado", "winter_storm", "thunderstorm", "straight_line_wind"):
                v = _wm({c: (per_c[c].get("natural_hazards_subscores") or {}).get(k) for c in served_counties})
                if v is not None:
                    nh_sub[k] = float(v)
            nh_score = (sum(nh_sub.values()) / len(nh_sub)) if nh_sub else None

            domain_out = {
                "natural_hazards_risk": nh_score,
                "health_risk": _wm({c: per_c[c].get("health_risk") for c in served_counties}),
                "active_shooter_risk": _wm({c: per_c[c].get("active_shooter_risk") for c in served_counties}),
                "extreme_heat_risk": _wm({c: per_c[c].get("extreme_heat_risk") for c in served_counties}),
                "air_quality_risk": _wm({c: per_c[c].get("air_quality_risk") for c in served_counties}),
                "dam_failure_risk": _wm({c: per_c[c].get("dam_failure_risk") for c in served_counties}),
                "vector_borne_disease_risk": _wm({c: per_c[c].get("vector_borne_disease_risk") for c in served_counties}),
                "hazmat_industrial_risk": _wm({c: per_c[c].get("hazmat_industrial_risk") for c in served_counties}),
                "hazmat_agricultural_risk": _wm({c: per_c[c].get("hazmat_agricultural_risk") for c in served_counties}),
            }
            cfg = get_config_manager()
            weights_full = cfg.get_overall_weights(jurisdiction_id=jid)
            raw_vals = {
                "natural_hazards": domain_out["natural_hazards_risk"],
                "health_metrics": domain_out["health_risk"],
                "active_shooter": domain_out["active_shooter_risk"],
                "extreme_heat": domain_out["extreme_heat_risk"],
                "air_quality": domain_out["air_quality_risk"],
                "dam_failure": domain_out["dam_failure_risk"],
                "vector_borne_disease": domain_out["vector_borne_disease_risk"],
                "hazmat_industrial": domain_out["hazmat_industrial_risk"],
                "hazmat_agricultural": domain_out["hazmat_agricultural_risk"],
            }
            from utils.percentile_scale import apply_single_svi_composite
            hazard_score, renorm_weights, included, excluded = phrat_quadratic_mean(raw_vals, weights_full)
            svi_pct = _wm({c: per_c[c].get("svi_percentile") for c in served_counties})
            svi_w = cfg.get_svi_composite_weight()
            total_score = (
                apply_single_svi_composite(hazard_score, svi_pct, svi_w)
                if hazard_score is not None else 0.0
            )
            return {
                "jurisdiction_id": jid,
                "name": jurisdiction["name"],
                "county": " / ".join(served_counties),
                "total_risk_score": float(total_score) if total_score is not None else 0.0,
                "hazard_composite_score": float(hazard_score) if hazard_score is not None else None,
                "svi_percentile": float(svi_pct) if svi_pct is not None else None,
                **domain_out,
                "natural_hazards_subscores": nh_sub,
                "weights_used": renorm_weights,
                "included_domains": included,
                "excluded_domains": excluded,
            }

    county_name = county_override or jurisdiction.get("county") or ""
    if not county_name:
        name = jurisdiction.get("name", "")
        county_name = name.split("County")[0].strip() if "County" in name else "Milwaukee"
    if not isinstance(county_name, str) or not county_name:
        county_name = "Milwaukee"

    with cache_only_context(label=f"score_from_snapshots:{jid}"):
        # 2a. Social Vulnerability Index (CDC SVI 2022 snapshot)
        svi_raw = get_svi_data(county_name) or {}
        svi_src = svi_raw.get("themes") if isinstance(svi_raw.get("themes"), dict) else svi_raw
        svi_themes = {
            "socioeconomic": _coerce_unit(svi_src.get("socioeconomic", 0.5)),
            "household_composition": _coerce_unit(svi_src.get("household_composition", 0.5)),
            "minority_status": _coerce_unit(svi_src.get("minority_status", 0.5)),
            "housing_transportation": _coerce_unit(svi_src.get("housing_transportation", 0.5)),
        }

        # 2b. Natural Hazards (FEMA NRI CSV + NOAA Storm Events snapshot + nClimDiv trends)
        if jid.startswith("T"):
            natural_hazards = calculate_tribal_risk(jid, calculate_jurisdiction_risk)
            if not natural_hazards:
                natural_hazards = calculate_jurisdiction_risk(county_name)
        else:
            natural_hazards = calculate_jurisdiction_risk(county_name)
        natural_hazards_score = combine_natural_hazards(natural_hazards)

        # 2c. Health Metrics / Infectious Disease (CHR, PLACES, MMR snapshots + live NSSP/NNDSS/NHSN)
        hm = calculate_infectious_disease_risk(jid)
        health_metrics_score = None
        if isinstance(hm, dict) and isinstance(hm.get("risk_score"), (int, float)):
            health_metrics_score = float(hm["risk_score"])

        # 2d. Active Shooter (raw model; no 15% shrink / 0.10 floor / SVI)
        active_shooter_score = calculate_active_shooter_risk(county_name).get("active_shooter_risk")

        # 2e. Extreme Heat (WI DHS HVI snapshot; keep None when unavailable)
        heat_raw = calculate_enhanced_extreme_heat_risk(county_name, jid)
        heat_overall = heat_raw.get("overall_risk")
        extreme_heat_score = (
            max(0.0, min(1.0, float(heat_overall)))
            if heat_overall is not None else None
        )

        # 2f. Air Quality (strategic baseline; no SVI post-multiplier)
        try:
            air_quality_score = get_strategic_air_quality_assessment(county_name, jid).get("composite_risk_score", 0.5)
        except Exception:
            air_quality_score = get_air_quality_risk(county_name).get("risk_score", 0.5)

        # 2g. Dam Failure (hazard-only; no SVI post-multiplier)
        dam_failure_score = calculate_dam_failure_risk(county_name).get("overall", 0.3)

        # 2h. Vector-Borne Disease (hazard-only; no SVI post-multiplier)
        vbd_score = calculate_vector_borne_disease_risk(county_name).get("overall", 0.3)

        # 2i. Industrial and Agricultural Hazmat (hazard-only; no SVI)
        hazmat_ind_score = calculate_hazmat_industrial_risk(county_name).get("overall")
        hazmat_ag_score = calculate_hazmat_agricultural_risk(county_name).get("overall")

        # 2i-bis. Map all available domains to the common 72-county Wisconsin
        # midpoint percentile scale (v30.6).
        from utils.percentile_scale import (
            get_county_domain_percentiles,
            apply_single_svi_composite,
        )
        wi_pct = get_county_domain_percentiles(county_name)
        svi_pct = wi_pct.get("svi_overall")
        for _k in ("flood", "tornado", "winter_storm", "thunderstorm", "straight_line_wind"):
            if natural_hazards.get(_k) is not None and wi_pct.get(_k) is not None:
                natural_hazards[_k] = float(wi_pct[_k])
        if natural_hazards_score is not None and wi_pct.get("natural_hazards") is not None:
            natural_hazards_score = float(wi_pct["natural_hazards"])
        if health_metrics_score is not None and wi_pct.get("health_metrics") is not None:
            health_metrics_score = float(wi_pct["health_metrics"])
        if active_shooter_score is not None and wi_pct.get("active_shooter") is not None:
            active_shooter_score = float(wi_pct["active_shooter"])
        if extreme_heat_score is not None and wi_pct.get("extreme_heat") is not None:
            extreme_heat_score = float(wi_pct["extreme_heat"])
        if air_quality_score is not None and wi_pct.get("air_quality") is not None:
            air_quality_score = float(wi_pct["air_quality"])
        if dam_failure_score is not None and wi_pct.get("dam_failure") is not None:
            dam_failure_score = float(wi_pct["dam_failure"])
        if vbd_score is not None and wi_pct.get("vector_borne_disease") is not None:
            vbd_score = float(wi_pct["vector_borne_disease"])
        if hazmat_ind_score is not None and wi_pct.get("hazmat_industrial") is not None:
            hazmat_ind_score = float(wi_pct["hazmat_industrial"])
        if hazmat_ag_score is not None and wi_pct.get("hazmat_agricultural") is not None:
            hazmat_ag_score = float(wi_pct["hazmat_agricultural"])

    # 2j. PHRAT composite + single-pass CDC SVI step (v30.6)
    cfg = get_config_manager()
    weights_full = cfg.get_overall_weights(jurisdiction_id=jid)
    raw_values = {
        "natural_hazards": natural_hazards_score,
        "health_metrics": health_metrics_score,
        "active_shooter": active_shooter_score,
        "extreme_heat": extreme_heat_score,
        "air_quality": air_quality_score,
        "dam_failure": dam_failure_score,
        "vector_borne_disease": vbd_score,
        "hazmat_industrial": hazmat_ind_score,
        "hazmat_agricultural": hazmat_ag_score,
    }

    hazard_score, renorm_weights, included, excluded = phrat_quadratic_mean(raw_values, weights_full)
    svi_w = cfg.get_svi_composite_weight()
    total_score = (
        apply_single_svi_composite(hazard_score, svi_pct, svi_w)
        if hazard_score is not None else None
    )

    return {
        "jurisdiction_id": jid,
        "name": jurisdiction["name"],
        "county": county_name,
        "total_risk_score": float(total_score) if total_score is not None else 0.0,
        "hazard_composite_score": float(hazard_score) if hazard_score is not None else None,
        "svi_percentile": float(svi_pct) if svi_pct is not None else None,
        "natural_hazards_risk": float(natural_hazards_score) if natural_hazards_score is not None else None,
        "health_risk": float(health_metrics_score) if health_metrics_score is not None else None,
        "active_shooter_risk": float(active_shooter_score),
        "extreme_heat_risk": float(extreme_heat_score) if extreme_heat_score is not None else None,
        "air_quality_risk": float(air_quality_score),
        "dam_failure_risk": float(dam_failure_score),
        "vector_borne_disease_risk": float(vbd_score),
        "hazmat_industrial_risk": float(hazmat_ind_score) if hazmat_ind_score is not None else None,
        "hazmat_agricultural_risk": float(hazmat_ag_score) if hazmat_ag_score is not None else None,
        "svi_themes": svi_themes,
        "natural_hazards_subscores": natural_hazards,
        "weights_used": renorm_weights,
        "included_domains": included,
        "excluded_domains": excluded,
    }


def verify_against_app(
    tolerance: float = 1e-9,
    jurisdictions: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Recompute every jurisdiction and compare against process_risk_data().

    Returns (recomputed_rows, mismatches). Empty mismatches means exact
    agreement on every domain and overall score.
    """
    from utils.data_processor import get_wi_jurisdictions, process_risk_data

    js = jurisdictions if jurisdictions is not None else get_wi_jurisdictions()
    rows = []
    mismatches = []
    score_keys = [k for k, _ in DOMAIN_COLUMNS]

    for j in js:
        rec = recompute_jurisdiction(j)
        app_res = process_risk_data(j["id"])
        rows.append(rec)

        for key in score_keys:
            a = rec.get(key)
            b = app_res.get(key)
            if a is None and b is None:
                continue
            if a is None or b is None or abs(float(a) - float(b)) > tolerance:
                mismatches.append(
                    f"{j['id']} ({j['name']}) {key}: notebook={a} vs app={b}"
                )

    return rows, mismatches


# ---------------------------------------------------------------------------
# Step 3: Plain-text report printing
# ---------------------------------------------------------------------------

def _fmt(val: Optional[float]) -> str:
    return "  n/a " if val is None else f"{val:6.4f}"


def print_snapshot_header() -> None:
    from utils.snapshots import inventory
    print("CARA SCORING REPORT (FROM DATED SNAPSHOTS)")
    print("=" * 72)
    print("\n1. Dated snapshots in use (data/snapshots/):")
    for sid, meta in inventory().items():
        dl = meta.get("downloaded", "MISSING")
        ver = meta.get("dataset_version", "")
        cnt = meta.get("record_count", 0)
        print(f"   - {sid:16s}  downloaded {dl}  ({cnt} records)  {ver}")


def print_weights() -> None:
    from utils.config_manager import get_config_manager
    cfg = get_config_manager()
    weights = cfg.get_overall_weights()
    print("\n2. PHRAT quadratic-mean weights (Public Health):")
    for k, w in weights.items():
        print(f"   - {k:24s}  {w * 100:5.1f}%")
    print(f"   Total: {sum(weights.values()) * 100:.1f}%  (formula: sqrt(sum(w_i * risk_i^2)))")


def print_table(rows: List[Dict[str, Any]]) -> None:
    print(f"\n3. Recomputed scores ({len(rows)} jurisdictions):")
    hdr = f"{'ID':>4s}  {'Jurisdiction':32s} " + " ".join(f"{lbl:>6s}" for _, lbl in DOMAIN_COLUMNS)
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        name = r["name"][:32]
        vals = " ".join(_fmt(r.get(k)) for k, _ in DOMAIN_COLUMNS)
        print(f"{r['jurisdiction_id']:>4s}  {name:32s} {vals}")


def print_single_detail(row: Dict[str, Any]) -> None:
    print(f"\nDetailed breakdown: {row['name']} (ID {row['jurisdiction_id']}, county {row['county']})")
    print("-" * 72)
    print("SVI themes (CDC SVI 2022):")
    for k, v in row["svi_themes"].items():
        print(f"   - {k:24s}: {v:.4f}")
    print("\nNatural-hazard sub-scores:")
    for k in ("flood", "tornado", "winter_storm", "thunderstorm", "straight_line_wind"):
        v = row["natural_hazards_subscores"].get(k)
        if isinstance(v, (int, float)):
            print(f"   - {k:24s}: {v:.4f}")
    print("\nDomain scores and PHRAT weights:")
    for key, label in DOMAIN_COLUMNS:
        print(f"   - {label:12s} ({key:26s}): {_fmt(row.get(key)).strip()}")
    if row["excluded_domains"]:
        print(f"   Excluded (no data): {', '.join(row['excluded_domains'])}")


def write_csv(path: str, rows: List[Dict[str, Any]]) -> None:
    fields = ["jurisdiction_id", "name", "county"] + [k for k, _ in DOMAIN_COLUMNS]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"\nWrote {len(rows)} rows to {path}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county", help="show detailed breakdown for one county name")
    ap.add_argument("--jurisdiction", help="show detailed breakdown for one jurisdiction ID")
    ap.add_argument("--csv", help="write scores table to a CSV file")
    ap.add_argument("--verify", action="store_true",
                    help="verify exact match against process_risk_data() for all selected jurisdictions")
    args = ap.parse_args()

    from main import app
    from utils.data_processor import get_wi_jurisdictions

    with app.app_context():
        js = get_wi_jurisdictions()
        if args.jurisdiction:
            js = [j for j in js if j["id"] == args.jurisdiction]
        elif args.county:
            target = args.county.strip().lower()
            js = [j for j in js if (j.get("county") or "").strip().lower() == target]

        if not js:
            print("No matching jurisdiction found.")
            return 2

        print_snapshot_header()
        print_weights()

        if args.verify:
            rows, mismatches = verify_against_app(jurisdictions=js)
        else:
            rows = [recompute_jurisdiction(j) for j in js]
            mismatches = []

        if len(rows) == 1 and (args.county or args.jurisdiction):
            print_single_detail(rows[0])
        else:
            print_table(rows)

        if args.csv:
            write_csv(args.csv, rows)

        if args.verify:
            print("\n4. App match check:")
            if mismatches:
                print(f"   FAILED: {len(mismatches)} mismatch(es):")
                for m in mismatches[:20]:
                    print("   -", m)
                return 1
            print(f"   PASSED: all {len(rows)} jurisdictions matched the app exactly "
                  f"(within 1e-9 across all {len(DOMAIN_COLUMNS)} scores).")

    return 0


if __name__ == "__main__":
    sys.exit(main())
