# CARA v30.6 One Wisconsin Percentile Scale - Before and After Comparison

Date: 2026-12-17

## Why Scores Moved

Before v30.6, CARA's nine hazard domains sat on different numeric scales, and
CDC Social Vulnerability Index (SVI) was applied inside most individual hazard
calculators as well as in post-multipliers. As a result:

- Overall score correlation with SVI was 0.79, meaning rankings largely
  mirrored SVI rather than the combined hazard profile.
- Domains with higher raw averages (like Air Quality) supplied far more of the
  composite than their stated weight, while domains with low raw averages (like
  Dam Failure) barely moved the composite.

In v30.6, every domain is converted to its 72-county Wisconsin midpoint percentile
(0-100, stored as 0.00-1.00) before weighting, FEMA NRI tract scores are
population-weighted and used once per hazard, Active Shooter loses its 15% shrink
and 0.10 floor, Extreme Heat is no longer min-max forced to 0.0, and CDC SVI is
applied once at the composite layer with a 15% weight (overall SVI correlation: 0.69).

## Stated Weight vs Actual Share of Hazard Composite (72 Wisconsin Counties)

| Domain | Stated Weight | Before (v30.5) | After (v30.6) | Difference |
| --- | ---: | ---: | ---: | ---: |
| natural_hazards | 26.0% | 11.5% | 22.8% | -3.2% |
| health_metrics | 16.0% | 29.6% | 16.4% | +0.4% |
| active_shooter | 17.0% | 3.6% | 16.0% | -1.0% |
| extreme_heat | 10.0% | 13.9% | 10.8% | +0.8% |
| air_quality | 11.0% | 33.0% | 11.9% | +0.9% |
| dam_failure | 7.0% | 0.2% | 6.9% | -0.1% |
| vector_borne_disease | 7.0% | 4.1% | 7.4% | +0.4% |
| hazmat_industrial | 3.0% | 0.4% | 4.3% | +1.3% |
| hazmat_agricultural | 3.0% | 0.9% | 3.7% | +0.7% |

## Local Public Health Jurisdictions (84 agencies, ranked highest to lowest in v30.6)

| Rank (v30.6) | Rank (v30.5) | Rank Shift | Jurisdiction | Before (v30.5) | After (v30.6) |
| ---: | ---: | ---: | --- | ---: | ---: |
| 1 | 11 | +10 | Clark County Health Department | 0.3960 | 0.8178 |
| 2 | 13 | +11 | Jackson County Public Health Department | 0.3734 | 0.7893 |
| 3 | 12 | +9 | Adams County Health & Human Services | 0.3772 | 0.7844 |
| 4 | 14 | +10 | Kenosha County Division of Health | 0.3534 | 0.7106 |
| 5 | 46 | +41 | Price County Health & Human Services | 0.2697 | 0.7076 |
| 6 | 19 | +13 | Monroe County Health Department | 0.3284 | 0.7069 |
| 7 | 21 | +14 | Rock County Public Health Department | 0.3151 | 0.7028 |
| 8 | 17 | +9 | Juneau County Health Department | 0.3406 | 0.7027 |
| 9 | 22 | +13 | Richland County Health & Human Services | 0.3124 | 0.7007 |
| 10 | 1 | -9 | Cudahy Health Department | 0.4628 | 0.6909 |
| 11 | 2 | -9 | Franklin Health Department | 0.4628 | 0.6909 |
| 12 | 3 | -9 | Greendale Health Department | 0.4628 | 0.6909 |
| 13 | 4 | -9 | Hales Corners Health Department | 0.4628 | 0.6909 |
| 14 | 5 | -9 | Milwaukee City Health Department | 0.4628 | 0.6909 |
| 15 | 6 | -9 | North Shore Health Department | 0.4628 | 0.6909 |
| 16 | 7 | -9 | Oak Creek Health Department | 0.4628 | 0.6909 |
| 17 | 8 | -9 | South Milwaukee/St. Francis Health Department | 0.4628 | 0.6909 |
| 18 | 9 | -9 | Southwest Suburban Health Department | 0.4628 | 0.6909 |
| 19 | 10 | -9 | Wauwatosa Health Department | 0.4628 | 0.6909 |
| 20 | 20 | +0 | Grant County Health Department | 0.3185 | 0.6846 |
| 21 | 23 | +2 | Waushara County Health Department | 0.3111 | 0.6842 |
| 22 | 37 | +15 | Trempealeau County Health Department | 0.2754 | 0.6834 |
| 23 | 28 | +5 | Marquette County Health Department | 0.2952 | 0.6782 |
| 24 | 18 | -6 | Vernon County Public Health Department | 0.3305 | 0.6662 |
| 25 | 42 | +17 | Waupaca County Department of Public Health | 0.2722 | 0.6549 |
| 26 | 29 | +3 | Sawyer County Health & Human Services | 0.2905 | 0.6416 |
| 27 | 15 | -12 | City of Racine Public Health Department | 0.3478 | 0.6415 |
| 28 | 16 | -12 | Racine County Public Health Division | 0.3478 | 0.6415 |
| 29 | 44 | +15 | Dodge County Human Services & Health Department | 0.2702 | 0.6351 |
| 30 | 45 | +15 | Watertown Department of Public Health | 0.2702 | 0.6351 |
| 31 | 58 | +27 | Taylor County Health Department | 0.2564 | 0.6230 |
| 32 | 67 | +35 | Bayfield County Health Department | 0.2470 | 0.6177 |
| 33 | 27 | -6 | Green Lake County Department of Health & Human Services | 0.3009 | 0.6172 |
| 34 | 48 | +14 | Rusk County Health & Human Services | 0.2689 | 0.6119 |
| 35 | 53 | +18 | Vilas County Public Health Department | 0.2641 | 0.6085 |
| 36 | 47 | +11 | Burnett County Department of Health & Human Services | 0.2696 | 0.5993 |
| 37 | 51 | +14 | Marinette County Health & Human Services | 0.2666 | 0.5947 |
| 38 | 40 | +2 | Fond du Lac County Health Department | 0.2735 | 0.5926 |
| 39 | 71 | +32 | Polk County Health Department | 0.2431 | 0.5875 |
| 40 | 69 | +29 | Marathon County Health Department | 0.2448 | 0.5864 |
| 41 | 64 | +23 | Buffalo County Health & Human Services Department | 0.2500 | 0.5798 |
| 42 | 26 | -16 | Crawford County Health & Human Services | 0.3042 | 0.5779 |
| 43 | 32 | -11 | Barron County Department of Health & Human Services | 0.2837 | 0.5767 |
| 44 | 62 | +18 | Lincoln County Health Department | 0.2508 | 0.5691 |
| 45 | 54 | +9 | Jefferson County Health Department | 0.2595 | 0.5685 |
| 46 | 33 | -13 | Shawano-Menominee Counties Health Department | 0.2819 | 0.5666 |
| 47 | 50 | +3 | Columbia County Health & Human Services | 0.2674 | 0.5556 |
| 48 | 41 | -7 | Lafayette County Health Department | 0.2722 | 0.5536 |
| 49 | 30 | -19 | Forest County Health Department | 0.2872 | 0.5475 |
| 50 | 57 | +7 | Washburn County Health Department | 0.2567 | 0.5447 |
| 51 | 55 | +4 | Iron County Health Department | 0.2595 | 0.5440 |
| 52 | 39 | -13 | Walworth County Department of Health & Human Services | 0.2744 | 0.5427 |
| 53 | 66 | +13 | Florence County Health Department | 0.2483 | 0.5356 |
| 54 | 60 | +6 | Sauk County Health Department | 0.2542 | 0.5292 |
| 55 | 68 | +13 | Oconto County Health & Human Services Department, Public Health Division | 0.2460 | 0.5141 |
| 56 | 35 | -21 | Douglas County Department of Health & Human Services | 0.2789 | 0.5118 |
| 57 | 76 | +19 | Pepin County Health Department | 0.2355 | 0.5014 |
| 58 | 24 | -34 | Brown County Health & Human Services Department | 0.3047 | 0.4996 |
| 59 | 25 | -34 | DePere Department of Public Health | 0.3047 | 0.4996 |
| 60 | 63 | +3 | Langlade County Health Department | 0.2505 | 0.4983 |
| 61 | 72 | +11 | Chippewa County Department of Public Health | 0.2421 | 0.4953 |
| 62 | 31 | -31 | Winnebago County Health Department | 0.2850 | 0.4837 |
| 63 | 38 | -25 | Outagamie County Health & Human Services | 0.2753 | 0.4800 |
| 64 | 73 | +9 | Wood County Health Department | 0.2420 | 0.4719 |
| 65 | 49 | -16 | Manitowoc County Health Department | 0.2677 | 0.4570 |
| 66 | 61 | -5 | St. Croix County Health & Human Services | 0.2529 | 0.4523 |
| 67 | 36 | -31 | Ashland County Health & Human Services | 0.2786 | 0.4507 |
| 68 | 77 | +9 | Iowa County Health Department | 0.2336 | 0.4271 |
| 69 | 34 | -35 | Waukesha County Department of Health & Human Services | 0.2800 | 0.4262 |
| 70 | 52 | -18 | Dunn County Health Department | 0.2643 | 0.4185 |
| 71 | 59 | -12 | Public Health - Madison & Dane County | 0.2542 | 0.4139 |
| 72 | 70 | -2 | Portage County Health & Human Services | 0.2440 | 0.4056 |
| 73 | 43 | -30 | Sheboygan County Health & Human Services | 0.2706 | 0.4029 |
| 74 | 56 | -18 | La Crosse County Health Department | 0.2588 | 0.3871 |
| 75 | 74 | -1 | Green County Public Health | 0.2399 | 0.3815 |
| 76 | 75 | -1 | Door County Department of Health & Human Services | 0.2383 | 0.3733 |
| 77 | 65 | -12 | Eau Claire City-County Health Department | 0.2489 | 0.3545 |
| 78 | 79 | +1 | Pierce County Public Health Department | 0.2301 | 0.3298 |
| 79 | 80 | +1 | Kewaunee County Public Health Department | 0.2219 | 0.3191 |
| 80 | 81 | +1 | Washington Ozaukee Public Health Department | 0.2166 | 0.3010 |
| 81 | 78 | -3 | Oneida County Health Department | 0.2322 | 0.2917 |
| 82 | 82 | +0 | Appleton City Health Department | 0.2140 | 0.2222 |
| 83 | 83 | +0 | Calumet County Health & Human Services | 0.2140 | 0.2222 |
| 84 | 84 | +0 | City of Menasha Health Department | 0.2140 | 0.2222 |

## HERC Regions (7 regions)

| HERC ID | Region | Before (v30.5) | After (v30.6) | Change |
| --- | --- | ---: | ---: | ---: |
| 1 | HERC Region 1 (Northwest) | 0.2187 | 0.4345 | +0.2158 |
| 2 | HERC Region 2 (North Central) | 0.2104 | 0.4115 | +0.2011 |
| 3 | HERC Region 3 (Northeast) | 0.2250 | 0.4016 | +0.1766 |
| 4 | HERC Region 4 (Western) | 0.2582 | 0.5281 | +0.2699 |
| 5 | HERC Region 5 (South Central) | 0.2281 | 0.4530 | +0.2249 |
| 6 | HERC Region 6 (Fox Valley) | 0.2202 | 0.4367 | +0.2165 |
| 7 | HERC Region 7 (Southeast) | 0.2820 | 0.4650 | +0.1830 |
