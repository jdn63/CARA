# CARA Data Snapshots and Yearly Refresh Guide

## Why CARA uses dated snapshots

Many of CARA's data inputs only change once a year (or every two years), such as CDC SVI, County Health Rankings, CDC PLACES, WI DHS immunization and heat vulnerability tables, Census CBP and ACS tables, EPA SDWIS, USACE NID dam summaries, and NOAA Storm Events county summaries. Previously, the background scheduler re-fetched these sources into the shared database cache, which made it hard for a reviewer to re-run the scores later and get the exact same numbers.

Yearly inputs are now stored as dated JSON files committed to the repository under `data/snapshots/<source_id>/<YYYY-MM-DD>.json`. Every file records the publisher, dataset version, source URL, release cadence, download date, and record count alongside the data. The app reads the newest dated file automatically, and the background scheduler only runs for feeds that genuinely change day-to-day or week-to-week.

## Complete data inventory

### 1. Dated yearly snapshots (`data/snapshots/`)

Managed by `utils/snapshots.py` and refreshed once a year by hand using `scripts/refresh_snapshot.py`. Retired from the background scheduler.

| Source ID | Publisher | Dataset version | Upstream cadence |
| --- | --- | --- | --- |
| `svi` | CDC / ATSDR | SVI 2022, county level | Every two years |
| `storm_events` | NOAA NCEI | Storm Events Database bulk CSV details, county summaries | Monthly upstream; frozen yearly |
| `dam_inventory` | USACE NID / WI DNR | NID public feature service, Wisconsin county summaries | About once a year |
| `places_copd` | CDC PLACES | County COPD prevalence (Socrata `swc5-untb`) | Yearly |
| `places_mhlth` | CDC PLACES | County frequent mental distress (Socrata `swc5-untb`) | Yearly |
| `chr` | County Health Rankings (UW PHI) | CHR 2025 analytic data (`analytic_data2025_v3.csv`) | Yearly (March) |
| `mmr` | WI DHS WIR | County MMR (1) coverage, children 24 months | Yearly |
| `hvi` | WI DHS | Block-group Heat Vulnerability Index aggregated to county | Irregular (multi-year) |
| `epa_sdwis` | US EPA | SDWIS public water systems by county | Quarterly upstream; frozen yearly |
| `census_cbp_fuel` | US Census Bureau | CBP 2023, NAICS 447 gasoline stations | Yearly |
| `acs_broadband` | US Census Bureau | ACS 2023 5-year, table B28002 broadband subscriptions | Yearly (December) |

### 2. Bundled static datasets already in `data/`

These files are already committed to the repository and read directly from disk (no live network call on user requests):

| Path | Publisher | Contents | Typical refresh |
| --- | --- | --- | --- |
| `data/nri/NRI_Table_CensusTracts_Wisconsin_FloodTornadoWinterOnly.csv` | FEMA | National Risk Index Wisconsin census tracts | Yearly (FEMA release) |
| `data/census/wisconsin_demographics.csv` | US Census Bureau | County population, age 65+ share | Yearly / Decennial |
| `data/census/wisconsin_housing_data.csv` | US Census Bureau | County mobile home percentage | Yearly (ACS 5-year) |
| `data/climate/nclimdiv_county_climate_trends.json` | NOAA NCEI nClimDiv | Observed county temperature and precipitation trends vs 1951-2000 | Yearly |
| `data/climate/natural_hazard_climate_projections.json` | NOAA Storm Events | Measured thunderstorm severity index | Yearly |
| `data/gva_reports/gva_data_wisconsin.json` | Gun Violence Archive | Wisconsin firearm mass incidents (2016-2026) | Yearly manual export |
| `data/usda_rucc/wi_rucc_2023.json` | USDA ERS | Rural-Urban Continuum Codes 2023 | Every 10 years |
| `data/nces/` | NCES SSOCS | National urbanicity-class school safety averages | Every 2 years |
| `data/hazmat/` | EPA TRI, EPCRA, USDA | Industrial and agricultural hazmat county inputs | Yearly |
| `data/electrical/eagle_i_county_outages.json` | DOE EAGLE-I | County power outage summaries | Yearly |
| `data/forest/wisconsin_county_forest_cover.json` | USFS FIA | County forest cover percentages | Multi-year |

### 3. Live scheduled feeds (`data/config/scheduler_config.json`)

These sources change frequently (daily or weekly) or run internal maintenance, so they remain in the background scheduler:

- Daily: `airnow` (EPA AirNow daily AQI)
- Weekly: `nssp` (CDC NSSP respiratory ED visits), `nndss` (CDC NNDSS communicable disease), `nndss_enteric` (CDC NNDSS enteric and legionellosis), `nhsn` (CDC NHSN hospital capacity), `vbd` (WI DHS vector-borne disease surveillance), `nws_heat` (NWS heat advisories), `fema_declarations` (OpenFEMA disaster declarations), `fema_hma` (OpenFEMA hazard mitigation projects), `dhs_health` (WI DHS health umbrella)
- Internal maintenance: `herc_risk_cache` (4-hour regional rollup cache), `nri` (local CSV freshness check only; makes no external HTTP calls), `action_plan_source_verifier` (quarterly URL link check)

## How to refresh a snapshot each year

Run these commands from the project root when a publisher releases a new annual dataset (for example, County Health Rankings each March or ACS 5-year each December):

1. Check what snapshots are currently active:

   ```bash
   python scripts/refresh_snapshot.py --list
   ```

2. Download fresh data from the publisher and freeze it into a new dated file:

   ```bash
   python scripts/refresh_snapshot.py chr --fetch --version "CHR 2026" --note "March 2026 annual release"
   ```

   This writes `data/snapshots/chr/<today>.json` without deleting older dated files, so previous years remain reproducible.

   If a source's fetcher hardcodes a release year (for example `ACS_YEAR` in `utils/acs_broadband.py`, `CBP_YEAR` in `utils/census_cbp_fuel.py`, or `CHR_CSV_URL` in `utils/health_metrics_data.py`), update that constant first before running `--fetch`.

3. Recompute all scores and verify that the scoring script and app agree:

   ```bash
   python scripts/score_from_snapshots.py --verify
   ```

   To compare county scores before and after the refresh, export a CSV before refreshing (`--csv before.csv`) and after (`--csv after.csv`).

4. Run the test suite:

   ```bash
   pytest -q
   ```

5. Restart the app so the new snapshot is loaded into memory, commit the new snapshot file, and push the release.

## Reproducing scores with the scoring script

`scripts/score_from_snapshots.py` is a single readable script that lists the active snapshots and PHRAT weights, recomputes every Wisconsin jurisdiction's domain scores and overall composite score, and prints a plain report:

```bash
# Full table of all 84 jurisdictions (Public Health weights)
python scripts/score_from_snapshots.py

# Detailed step-by-step breakdown for one county
python scripts/score_from_snapshots.py --county Dane

# Export all scores to CSV for external review
python scripts/score_from_snapshots.py --csv /tmp/cara_scores.csv

# Verify exact agreement with the web app (fails on any difference > 1e-9)
python scripts/score_from_snapshots.py --verify
```

To temporarily bypass the snapshot layer during debugging and read from the database cache instead, set `CARA_DISABLE_SNAPSHOTS=1` in the environment.
