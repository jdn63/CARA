"""
Strategic Air Quality Risk Assessment Module (v30.7)

Uses real, measured county-level data from:
  1. NOAA NESDIS Hazard Mapping System (HMS) Wildfire Smoke Polygons (2016-2025+, all 72 WI counties)
  2. US EPA AirData Annual AQI by County (2021-2025+, 29 monitored WI counties)

All legacy hand-typed 9-county baselines, flat 0.40 defaults, viewing-date
seasonal multipliers, and unverified climate projections were retired in v30.7.

Cache-only invariant:
- Never makes external network calls on user request paths.
- Reads from the shared persistent cache or committed snapshot via
  utils.measured_air_quality.get_county_measured_air_quality().
- Returns composite_risk_score = None (unavailable) if a county has no
  measured data rather than fabricating a fallback score.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from utils.measured_air_quality import get_county_measured_air_quality

logger = logging.getLogger(__name__)


class StrategicAirQualityAssessment:
    """Measured, viewing-date-invariant air quality assessment for WI counties."""

    def get_strategic_air_quality_assessment(
        self,
        county_name: str,
        jurisdiction_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        measured = get_county_measured_air_quality(county_name)
        if not measured or measured.get("raw_air_quality_score") is None:
            logger.warning("Measured air quality data unavailable for %s", county_name)
            return {
                "county": county_name,
                "composite_risk_score": None,
                "available": False,
                "scoring_basis": "unavailable",
                "data_sources": [],
                "planning_context": {
                    "assessment_type": "measured_unavailable",
                    "focus": "annual_preparedness_planning",
                },
            }

        recent_win = measured.get("recent_window") or [2021, 2025]
        prior_win = measured.get("prior_window") or [2016, 2020]
        recent_label = f"{recent_win[0]}-{recent_win[-1]}" if len(recent_win) >= 2 else "2021-2025"
        prior_label = f"{prior_win[0]}-{prior_win[-1]}" if len(prior_win) >= 2 else "2016-2020"

        sources = [
            f"NOAA NESDIS HMS Wildfire Smoke Polygons ({prior_win[0]}-{recent_win[-1]})"
        ]
        if measured.get("has_epa_monitor"):
            epa_yrs = measured.get("epa_years_used") or recent_win
            epa_label = f"{epa_yrs[0]}-{epa_yrs[-1]}" if len(epa_yrs) >= 2 else recent_label
            sources.insert(0, f"US EPA AirData Annual AQI by County ({epa_label})")

        return {
            "county": measured["county"],
            "available": True,
            "composite_risk_score": measured["raw_air_quality_score"],
            "air_quality_percentile": measured.get("air_quality_percentile"),
            "scoring_basis": measured.get("scoring_basis"),
            "has_epa_monitor": bool(measured.get("has_epa_monitor")),
            "recent_window_label": recent_label,
            "prior_window_label": prior_label,
            "noaa_hms": {
                "years_used": measured.get("hms_years_used") or [],
                "smoke_score": measured.get("noaa_smoke_score"),
                "med_heavy_days_recent_avg": measured.get("hms_med_heavy_days_recent_5yr_avg"),
                "med_heavy_days_prior_avg": measured.get("hms_med_heavy_days_prior_5yr_avg"),
                "heavy_days_recent_avg": measured.get("hms_heavy_days_recent_5yr_avg"),
                "weighted_days_recent_avg": measured.get("hms_weighted_days_recent_5yr_avg"),
                "weighted_days_prior_avg": measured.get("hms_weighted_days_prior_5yr_avg"),
                "weighted_days_pct_change": measured.get("hms_weighted_days_pct_change"),
            },
            "epa_airdata": {
                "has_monitor": bool(measured.get("has_epa_monitor")),
                "years_used": measured.get("epa_years_used") or [],
                "monitor_score": measured.get("epa_monitor_score"),
                "usg_plus_days_5yr_avg": measured.get("epa_usg_plus_days_5yr_avg"),
                "p90_aqi_5yr_avg": measured.get("epa_p90_aqi_5yr_avg"),
                "max_aqi_5yr": measured.get("epa_max_aqi_5yr"),
                "pm25_dominant_days_avg": measured.get("epa_pm25_dominant_days_avg"),
                "ozone_dominant_days_avg": measured.get("epa_ozone_dominant_days_avg"),
            },
            "data_sources": sources,
            "generated_at": measured.get("generated_at"),
            "planning_context": {
                "assessment_type": "measured_strategic",
                "focus": "annual_preparedness_planning",
                "viewing_date_invariant": True,
            },
        }
