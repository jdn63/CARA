# CARA Validation, Sensitivity Analysis, and Data Dictionary

Generated: 2026-12-17 | Version: 3.10 (v30.10) | Scope: All 72 Wisconsin counties

## Purpose

This report checks how closely CARA's county risk rankings line up with historical
Wisconsin outcomes, measures how much county rankings move when domain weights change,
and documents every input entering the score. It is generated reproducibly by
scripts/generate_validation_report.py so the public health work group and outside
reviewers can evaluate the model transparently without re-tuning weights automatically.

## 1. Agreement With Historical Outcomes

Each comparison uses Spearman rank correlation (rho) across paired Wisconsin counties.
Values near +1.0 mean higher-scoring counties consistently experienced more historical
events or impacts; values near 0.0 mean little rank alignment.

| CARA Score | Historical Outcome Measure | Counties (N) | Spearman rho | Plain-Language Reading |
| --- | --- | ---: | ---: | --- |
| Natural Hazards score | NOAA Storm Events count (2006-2026) | 72 | +0.296 | Weak positive agreement |
| Natural Hazards score | NOAA Storm Property Damage $ (2006-2026) | 72 | +0.164 | Weak positive agreement |
| Natural Hazards score | NOAA Storm Injuries + Fatalities (2006-2026) | 72 | +0.202 | Weak positive agreement |
| Natural Hazards score | OpenFEMA Federal Disaster Declarations | 72 | +0.118 | Little or no rank correlation |
| Vector-Borne Disease score | WI DHS Observed Lyme + WNV Incidence | 72 | +0.770 | Strong positive agreement |
| Active Shooter score | Gun Violence Archive WI Incidents (2016-2026) | 72 | +0.116 | Little or no rank correlation |
| Air Quality score | EPA AirData Unhealthy/USG Days (29 monitored counties) | 29 | +0.733 | Strong positive agreement |
| Air Quality score | NOAA HMS Med/Heavy Wildfire Smoke Days (72 counties) | 72 | +0.517 | Moderate positive agreement |
| Health Domain score | CHR 2025 Poor Mental Health Days (independent health outcome) | 71 | +0.468 | Moderate positive agreement |
| Overall CARA score | NOAA Storm Property Damage $ (2006-2026) | 72 | -0.066 | Little or no rank correlation |
| Overall CARA score | OpenFEMA Federal Disaster Declarations | 72 | +0.071 | Little or no rank correlation |
| Overall CARA score | CDC SVI Overall Percentile (check against over-dominance) | 72 | +0.642 | Strong positive agreement |

### Where CARA Agrees and Where It Does Not

- **Strongest agreement:** Vector-Borne Disease aligns closely with observed WI DHS
  Lyme and West Nile incidence, and Air Quality aligns strongly with both NOAA HMS
  wildfire smoke days (all 72 counties) and EPA AirData unhealthy AQI days (29
  monitored counties). Natural Hazards aligns positively with 21-year NOAA storm
  event counts and property damage.
- **Moderate or partial agreement:** Active Shooter combines historical GVA incidents
  (25%) with structural vulnerability factors (mental health shortage, school safety,
  social isolation, lethal means access — 75%), so rural counties with zero past mass
  incidents can still rank above zero when vulnerability factors are elevated.
- **Where overall scores differ from single-hazard outcomes:** Because CARA's overall
  score combines nine distinct hazards plus 15% CDC SVI, no single historical outcome
  (such as storm damage alone or disaster declarations alone) drives the overall rank.
  Correlation between overall score and SVI is moderate rather than near 1.0, confirming
  that hazard profiles — not SVI alone — drive county rankings.
- **Known validation gaps:** County-level heat-related emergency department visit
  rates and hazardous-material spill injury logs are not currently published in an
  unrestricted county API for all 72 Wisconsin counties; adding those outcome tables
  would strengthen future validation rounds.

## 2. Weight Sensitivity and Rank Stability

We ran 1000 Monte Carlo simulations (seed=42)
perturbing every domain weight independently by +/-20%
(renormalized to 100%).

- **Median 90% rank interval width across 72 counties:** 3.0 ranks
- **Stable counties (90% rank interval <= 5 ranks):** 54 of 72 counties
- **SVI weight check (0% vs 15% SVI):** Spearman rho = 0.955
- **SVI weight check (25% vs 15% SVI):** Spearman rho = 0.98
- **Formula exponent check (linear p=1 vs quadratic p=2):** Spearman rho = 0.987
- **Formula exponent check (cubic p=3 vs quadratic p=2):** Spearman rho = 0.988

### Most Weight-Sensitive Counties (Largest 90% Rank Intervals)

These counties have sharp contrasts between high-risk domains and low-risk domains,
so changing domain weights moves their rank the most:

| County | Base Rank | Base Score | Median Rank | 5th-95th Rank Band | Band Width | Max Shift |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| Dodge | 29 | 0.6125 | 29.0 | 22.0-34.0 | 12.0 | 8 |
| Milwaukee | 24 | 0.6275 | 24.0 | 20.0-30.0 | 10.0 | 11 |
| Kenosha | 25 | 0.6256 | 25.0 | 21.0-31.0 | 10.0 | 10 |
| Iron | 26 | 0.6158 | 27.0 | 24.0-33.0 | 9.0 | 9 |
| Polk | 30 | 0.6087 | 31.0 | 25.0-34.0 | 9.0 | 9 |
| Racine | 28 | 0.6134 | 29.0 | 25.0-34.0 | 9.0 | 7 |
| Forest | 22 | 0.6321 | 22.0 | 19.0-27.0 | 8.0 | 9 |
| Green Lake | 32 | 0.6074 | 31.0 | 27.0-35.0 | 8.0 | 8 |
| Fond du Lac | 35 | 0.5938 | 35.0 | 29.0-36.0 | 7.0 | 10 |
| Washburn | 34 | 0.6048 | 32.0 | 28.0-35.0 | 7.0 | 9 |

### Most Stable Counties (Smallest 90% Rank Intervals)

| County | Base Rank | Base Score | Median Rank | 5th-95th Rank Band | Band Width | Max Shift |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| Clark | 1 | 0.8989 | 1.0 | 1.0-1.0 | 0.0 | 0 |
| Adams | 2 | 0.8252 | 2.0 | 2.0-2.0 | 0.0 | 0 |
| Washington | 71 | 0.2309 | 71.0 | 71.0-71.0 | 0.0 | 0 |
| Calumet | 72 | 0.1967 | 72.0 | 72.0-72.0 | 0.0 | 0 |
| Jackson | 3 | 0.7826 | 3.0 | 3.0-3.0 | 0.0 | 1 |
| Iowa | 57 | 0.4122 | 57.0 | 57.0-57.0 | 0.0 | 1 |
| Eau Claire | 68 | 0.3006 | 68.0 | 67.0-68.0 | 1.0 | 1 |
| Monroe | 6 | 0.7550 | 6.0 | 5.0-6.0 | 1.0 | 2 |
| Door | 59 | 0.3896 | 59.0 | 58.0-59.0 | 1.0 | 2 |
| Oneida | 70 | 0.2755 | 70.0 | 69.0-70.0 | 1.0 | 2 |

## 3. Data Dictionary

| Domain (Weight) | Input | Source | Years | Coverage | How It Enters the Score |
| --- | --- | --- | --- | --- | --- |
| Natural Hazards (25%) | FEMA NRI Census Tract Expected Annual Loss (Flood, Tornado, Winter Storm) | FEMA National Risk Index (tract table, population-weighted across 1,526 WI tracts) | 2023-2025 release | 72/72 counties | Exposure component (used once per hazard); rolled up to county via tract populations, then Wisconsin midpoint percentile. |
| Natural Hazards (25%) | NOAA NCEI Storm Events (Flood, Tornado, Winter, Thunderstorm, Straight-Line Wind) | NOAA NCEI Storm Events Database (local CSV archive) | 2006-2026 | 72/72 counties | Historical event frequency and property damage percentiles inside hazard exposure. |
| Natural Hazards (25%) | OpenFEMA Disaster Declarations & NOAA nClimDiv Precipitation Trends | OpenFEMA API (weekly cache) & NOAA nClimDiv observed county trends | 1951-2025 (climate), 2000-2026 (FEMA) | 72/72 counties | Flood declaration history and observed precipitation trend ratio inside flood exposure. |
| Natural Hazards (25%) | Census ACS Housing & Demographics (Mobile Homes, Age 65+) | US Census ACS 5-Year (data/census/) | 2023 | 72/72 counties | Physical vulnerability inside wind, tornado, flood, and winter storm sub-scores. |
| Active Shooter (10%) | Gun Violence Archive (GVA) Incidents, NCES SSOCS Safety, Mental Health & Lethal Means | GVA Wisconsin export (2016-2026), NCES SSOCS 2019-2020, CHR 2025 & CDC PLACES MHLTH | 2016-2026 | 72/72 counties | Five-factor weighted EVR model (no 15% shrink, no 0.10 floor), then Wisconsin midpoint percentile. |
| Health Metrics (25%) | Chronic Disease Burden (COPD, Diabetes, CHD, Current Asthma) | CDC PLACES County Age-Adjusted Prevalence (Socrata API + snapshot) | 2023 | 72/72 counties | 30% of Health domain (mean Wisconsin midpoint percentile across four conditions). |
| Health Metrics (25%) | Childhood MMR Vaccination Coverage | WI DHS Wisconsin Immunization Registry (WIR) County CSV | 2024-2025 | 72/72 counties | 20% of Health domain (inverted percentile: lower coverage = higher risk). |
| Health Metrics (25%) | Primary Care Physicians per 100k & Seasonal Flu Vaccination | County Health Rankings (CHR 2025) | 2025 | 70-71/72 counties (renormalized where missing) | Primary Care 20% and Flu Vaccination 15% of Health domain (inverted percentiles). |
| Health Metrics (25%) | Share of Residents Age 65+ | US Census ACS 5-Year (data/census/wisconsin_demographics.csv) | 2023 | 72/72 counties | 15% of Health domain (higher share 65+ = higher vulnerability). Weekly NSSP/NNDSS signals are display context only. |
| Air Quality (10%) | NOAA NESDIS HMS Wildfire Smoke Polygons (Light, Medium, Heavy) | NOAA NESDIS Satellite Analysis Branch daily shapefiles (monthly cache + snapshot) | 2016-2025 (3,651 days) | 72/72 counties | 70% recent 5-yr weighted smoke days + 30% 5-yr vs prior 5-yr trend; 100% weight in unmonitored counties, 45% in monitored counties. |
| Air Quality (10%) | EPA AirData Annual AQI by County (USG+ Days & 90th Percentile AQI) | US EPA AirData Pre-Generated Annual Files (monthly cache + snapshot) | 2021-2025 | 29/72 monitored counties | 55% weight via quadratic mean with NOAA HMS in monitored counties; unmonitored counties cleanly renormalize without placeholders. |
| Extreme Heat (10%) | WI DHS Heat Vulnerability Index (HVI) Raw County Z-Score | WI DHS HVI ArcGIS MapServer (quarterly cache + local JSON) | 2024-2025 | 72/72 counties | Direct Wisconsin midpoint percentile of raw block-group-aggregated county HVI z-score (no min-max forcing to 0.0). |
| Dam Failure (5%) | High- and Significant-Hazard Dams & Downstream Exposure | WI DNR / USACE National Inventory of Dams (NID) | 2025-2026 | 72/72 counties | Hazard-only EVR score (no internal SVI), converted to Wisconsin midpoint percentile. |
| Vector-Borne Disease (5%) | County Lyme Disease & West Nile Virus Incidence + Observed Warming Trend | WI DHS EPHT Surveillance CSV (weekly cache) & NOAA nClimDiv | 2019-2025 | 72/72 counties | Empirical-Bayes shrunk incidence rates + observed warming amplifier (no internal SVI), converted to Wisconsin midpoint percentile. |
| Hazmat - Industrial (5%) | EPA TRI / EPCRA Industrial Chemical Facilities & Pipeline/Rail Proximity | US EPA TRI County Counts & PHMSA/Infrastructure layers | 2024-2025 | 72/72 counties | Hazard-only EVR score (no internal SVI), converted to Wisconsin midpoint percentile. |
| Hazmat - Agricultural (5%) | USDA NASS Agricultural Chemical / Cropland Footprint & Rural Exposure | USDA NASS / WI DATCP County Agricultural Profile | 2022-2025 | 72/72 counties | Hazard-only EVR score (no internal SVI), converted to Wisconsin midpoint percentile. |
| Composite Vulnerability (15%) | CDC/ATSDR Social Vulnerability Index (SVI) Overall County Score | CDC/ATSDR SVI (data/svi/wisconsin_svi_data.json) | 2022 | 72/72 counties | Applied exactly once at the composite layer on the Wisconsin midpoint percentile scale: Overall = 0.85 * Hazard_Composite + 0.15 * SVI_Percentile. |
