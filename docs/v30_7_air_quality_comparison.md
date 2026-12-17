# CARA v30.7 Measured Air Quality Data - Before and After Comparison

Date: 2026-12-17

## What Changed

In v30.6, 63 of Wisconsin's 72 counties were tied at the same flat 0.40 air quality
placeholder, leaving Air Quality with 0 Low, 63 Moderate, and 9 High counties.
In v30.7, every county is scored from 10 years of measured NOAA HMS satellite wildfire
smoke polygons (2016-2025, all 72 counties) plus 5 years of US EPA AirData ground-monitor
AQI summaries (2021-2025, 29 monitored counties), splitting Air Quality cleanly into
24 Low, 24 Moderate, and 24 High counties with zero viewing-date drift.

## Local Public Health Jurisdictions (84 agencies, ranked highest to lowest in v30.7)

| Rank (v30.7) | Rank (v30.6) | Shift | Jurisdiction | AQ Before | AQ After | Overall Before | Overall After | EPA Monitor |
| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 1 | 1 | +0 | Clark County Health Department | 0.438 | 0.812 | 0.8178 | 0.8450 | No |
| 2 | 2 | +0 | Jackson County Public Health Department | 0.438 | 0.549 | 0.7886 | 0.7953 | Yes |
| 3 | 3 | +0 | Adams County Health & Human Services | 0.438 | 0.104 | 0.7832 | 0.7719 | No |
| 4 | 5 | +1 | Price County Health & Human Services | 0.438 | 0.618 | 0.7076 | 0.7200 | No |
| 5 | 21 | +16 | Trempealeau County Health Department | 0.438 | 0.785 | 0.6834 | 0.7113 | No |
| 6 | 9 | +3 | Richland County Health & Human Services | 0.438 | 0.493 | 0.7002 | 0.7037 | No |
| 7 | 8 | +1 | Juneau County Health Department | 0.438 | 0.410 | 0.7022 | 0.7005 | No |
| 8 | 6 | -2 | Monroe County Health Department | 0.438 | 0.285 | 0.7066 | 0.6989 | Yes |
| 9 | 24 | +15 | Vernon County Public Health Department | 0.438 | 0.799 | 0.6662 | 0.6986 | No |
| 10 | 20 | +10 | Grant County Health Department | 0.438 | 0.576 | 0.6846 | 0.6941 | Yes |
| 11 | 4 | -7 | Kenosha County Division of Health | 0.951 | 0.757 | 0.7106 | 0.6871 | Yes |
| 12 | 26 | +14 | Sawyer County Health & Human Services | 0.438 | 0.868 | 0.6416 | 0.6825 | No |
| 13 | 22 | +9 | Waushara County Health Department | 0.438 | 0.049 | 0.6830 | 0.6695 | No |
| 14 | 32 | +18 | Bayfield County Health Department | 0.438 | 0.979 | 0.6176 | 0.6681 | No |
| 15 | 23 | +8 | Marquette County Health Department | 0.438 | 0.132 | 0.6780 | 0.6659 | No |
| 16 | 7 | -9 | Rock County Public Health Department | 0.924 | 0.521 | 0.7049 | 0.6646 | Yes |
| 17 | 10 | -7 | Cudahy Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 18 | 11 | -7 | Franklin Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 19 | 12 | -7 | Greendale Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 20 | 13 | -7 | Hales Corners Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 21 | 14 | -7 | Milwaukee City Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 22 | 15 | -7 | North Shore Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 23 | 16 | -7 | Oak Creek Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 24 | 17 | -7 | South Milwaukee/St. Francis Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 25 | 18 | -7 | Southwest Suburban Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 26 | 19 | -7 | Wauwatosa Health Department | 0.993 | 0.688 | 0.6909 | 0.6519 | Yes |
| 27 | 36 | +9 | Burnett County Department of Health & Human Services | 0.438 | 0.951 | 0.5987 | 0.6518 | No |
| 28 | 34 | +6 | Rusk County Health & Human Services | 0.438 | 0.840 | 0.6111 | 0.6495 | No |
| 29 | 25 | -4 | Waupaca County Department of Public Health | 0.438 | 0.076 | 0.6545 | 0.6422 | No |
| 30 | 29 | -1 | Dodge County Human Services & Health Department | 0.438 | 0.535 | 0.6351 | 0.6417 | Yes |
| 31 | 30 | -1 | Watertown Department of Public Health | 0.438 | 0.535 | 0.6351 | 0.6417 | Yes |
| 32 | 40 | +8 | Polk County Health Department | 0.438 | 0.910 | 0.5865 | 0.6304 | No |
| 33 | 43 | +10 | Barron County Department of Health & Human Services | 0.438 | 0.896 | 0.5762 | 0.6271 | No |
| 34 | 31 | -3 | Taylor County Health Department | 0.438 | 0.451 | 0.6222 | 0.6231 | Yes |
| 35 | 41 | +6 | Buffalo County Health & Human Services Department | 0.438 | 0.826 | 0.5790 | 0.6133 | No |
| 36 | 35 | -1 | Vilas County Public Health Department | 0.438 | 0.354 | 0.6084 | 0.6038 | Yes |
| 37 | 27 | -10 | City of Racine Public Health Department | 0.965 | 0.674 | 0.6415 | 0.6027 | Yes |
| 38 | 28 | -10 | Racine County Public Health Division | 0.965 | 0.674 | 0.6415 | 0.6027 | Yes |
| 39 | 33 | -6 | Green Lake County Department of Health & Human Services | 0.438 | 0.090 | 0.6166 | 0.6015 | No |
| 40 | 50 | +10 | Washburn County Health Department | 0.438 | 0.938 | 0.5444 | 0.5971 | No |
| 41 | 42 | +1 | Crawford County Health & Human Services | 0.438 | 0.604 | 0.5768 | 0.5913 | No |
| 42 | 37 | -5 | Marinette County Health & Human Services | 0.438 | 0.312 | 0.5944 | 0.5876 | No |
| 43 | 56 | +13 | Douglas County Department of Health & Human Services | 0.438 | 0.993 | 0.5118 | 0.5838 | No |
| 44 | 39 | -5 | Marathon County Health Department | 0.438 | 0.271 | 0.5889 | 0.5799 | Yes |
| 45 | 38 | -7 | Fond du Lac County Health Department | 0.438 | 0.118 | 0.5937 | 0.5796 | Yes |
| 46 | 51 | +5 | Iron County Health Department | 0.438 | 0.743 | 0.5439 | 0.5714 | No |
| 47 | 48 | +1 | Lafayette County Health Department | 0.438 | 0.562 | 0.5530 | 0.5629 | No |
| 48 | 45 | -3 | Jefferson County Health Department | 0.438 | 0.215 | 0.5685 | 0.5572 | Yes |
| 49 | 44 | -5 | Lincoln County Health Department | 0.438 | 0.201 | 0.5687 | 0.5563 | No |
| 50 | 46 | -4 | Shawano-Menominee Counties Health Department | 0.438 | 0.161 | 0.5670 | 0.5532 | No |
| 51 | 47 | -4 | Columbia County Health & Human Services | 0.438 | 0.396 | 0.5556 | 0.5529 | Yes |
| 52 | 49 | -3 | Forest County Health Department | 0.438 | 0.479 | 0.5474 | 0.5509 | Yes |
| 53 | 61 | +8 | Chippewa County Department of Public Health | 0.438 | 0.924 | 0.4958 | 0.5505 | No |
| 54 | 52 | -2 | Walworth County Department of Health & Human Services | 0.438 | 0.368 | 0.5431 | 0.5381 | Yes |
| 55 | 59 | +4 | Pepin County Health Department | 0.438 | 0.771 | 0.5002 | 0.5326 | No |
| 56 | 54 | -2 | Sauk County Health Department | 0.438 | 0.465 | 0.5292 | 0.5316 | Yes |
| 57 | 53 | -4 | Florence County Health Department | 0.438 | 0.021 | 0.5355 | 0.5197 | No |
| 58 | 66 | +8 | St. Croix County Health & Human Services | 0.438 | 0.882 | 0.4518 | 0.5014 | No |
| 59 | 55 | -4 | Oconto County Health & Human Services Department, Public Health Division | 0.438 | 0.160 | 0.5138 | 0.5004 | No |
| 60 | 71 | +11 | Dunn County Health Department | 0.438 | 0.965 | 0.4177 | 0.4966 | No |
| 61 | 67 | +6 | Ashland County Health & Human Services | 0.438 | 0.701 | 0.4506 | 0.4865 | Yes |
| 62 | 60 | -2 | Langlade County Health Department | 0.438 | 0.146 | 0.4981 | 0.4820 | No |
| 63 | 64 | +1 | Wood County Health Department | 0.438 | 0.257 | 0.4727 | 0.4598 | No |
| 64 | 69 | +5 | Iowa County Health Department | 0.438 | 0.729 | 0.4259 | 0.4566 | No |
| 65 | 65 | +0 | Manitowoc County Health Department | 0.438 | 0.243 | 0.4583 | 0.4449 | Yes |
| 66 | 72 | +6 | Sheboygan County Health & Human Services | 0.438 | 0.715 | 0.4056 | 0.4414 | Yes |
| 67 | 57 | -10 | Brown County Health & Human Services Department | 0.938 | 0.424 | 0.5022 | 0.4226 | Yes |
| 68 | 58 | -10 | DePere Department of Public Health | 0.938 | 0.424 | 0.5022 | 0.4226 | Yes |
| 69 | 63 | -6 | Outagamie County Health & Human Services | 0.896 | 0.326 | 0.4827 | 0.4171 | Yes |
| 70 | 62 | -8 | Winnebago County Health Department | 0.910 | 0.062 | 0.4850 | 0.3984 | No |
| 71 | 73 | +2 | Portage County Health & Human Services | 0.438 | 0.299 | 0.4056 | 0.3941 | No |
| 72 | 78 | +6 | Pierce County Public Health Department | 0.438 | 0.854 | 0.3292 | 0.3913 | No |
| 73 | 75 | +2 | Green County Public Health | 0.438 | 0.507 | 0.3807 | 0.3881 | No |
| 74 | 77 | +3 | Eau Claire City-County Health Department | 0.438 | 0.646 | 0.3534 | 0.3837 | Yes |
| 75 | 74 | -1 | La Crosse County Health Department | 0.438 | 0.340 | 0.3865 | 0.3766 | Yes |
| 76 | 68 | -8 | Waukesha County Department of Health & Human Services | 0.979 | 0.632 | 0.4262 | 0.3686 | Yes |
| 77 | 76 | -1 | Door County Department of Health & Human Services | 0.438 | 0.382 | 0.3726 | 0.3674 | Yes |
| 78 | 70 | -8 | Public Health - Madison & Dane County | 0.882 | 0.590 | 0.4213 | 0.3666 | Yes |
| 79 | 79 | +0 | Kewaunee County Public Health Department | 0.438 | 0.188 | 0.3183 | 0.2980 | Yes |
| 80 | 80 | +0 | Washington Ozaukee Public Health Department | 0.438 | 0.403 | 0.3009 | 0.2969 | No |
| 81 | 81 | +0 | Oneida County Health Department | 0.438 | 0.438 | 0.2916 | 0.2916 | No |
| 82 | 82 | +0 | Appleton City Health Department | 0.438 | 0.007 | 0.2213 | 0.1817 | No |
| 83 | 83 | +0 | Calumet County Health & Human Services | 0.438 | 0.007 | 0.2213 | 0.1817 | No |
| 84 | 84 | +0 | City of Menasha Health Department | 0.438 | 0.007 | 0.2213 | 0.1817 | No |
