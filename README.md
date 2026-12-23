# outage-trend-map

How much longer are US power outages getting, and is it storms or everyday failures? This repo answers that with 13 years of public utility reliability filings (EIA Form 861, 2013 to 2025).

## Why this exists

[Evardi](https://www.ycombinator.com/companies/evardi) (YC Fall 2026, San Francisco) builds AI agents for distribution utility outage engineering. Per its [site](https://evardi.ai) and [YC page](https://www.ycombinator.com/companies/evardi), it builds a power flow digital twin of each feeder, transformer, and switch from data the utility already has, then drafts and checks switching orders, outages, and storm restorations before crews act. Its pitch starts from the claim that utilities can't engineer the grid fast enough, so outages keep rising.

I wanted to see what the public record says about that trend, and where the extra outage minutes actually come from.

## What I built

`outage_trends.py` reads every EIA-861 reliability file from 2013 to 2025 and does four things.

1. Parses the IEEE 1366 columns by position, because EIA changed the header layout three times (a Short Form column added in 2019, and three header rows in 2025). The "Other Standard" block is never used.
2. Builds a balanced panel of utility and state pairs that reported IEEE SAIDI in all 13 years, so the trend is not driven by which utilities happened to report.
3. Splits outage minutes into major event days (MED, mostly storms) and everything else, customer weighted.
4. Breaks the day to day change into frequency (SAIFI) and duration (CAIDI), and compares each utility's 2023 to 2025 average with its 2013 to 2015 average.

## Results

The panel has <!--panel_utility_states-->364 utility and state pairs covering <!--panel_customers_2025_m-->99.4 million customers in 2025. "Base" is the 2013 to 2015 average and "recent" is the 2023 to 2025 average.

| Metric (customer weighted) | Base | Recent |
|---|---|---|
| SAIDI with major events, minutes per customer per year | <!--saidi_all_base-->227.8 | <!--saidi_all_recent-->426.7 |
| SAIDI without major events | <!--saidi_nomed_base-->112.2 | <!--saidi_nomed_recent-->124.5 |
| Share of outage minutes from major event days | <!--med_share_base_pct-->50.7% | <!--med_share_recent_pct-->70.8% |
| CAIDI without major events, minutes per interruption | <!--caidi_nomed_base-->113.6 | <!--caidi_nomed_recent-->123.6 |

What it shows

- Total outage minutes per customer rose <!--saidi_all_change_pct-->87.3% between the two windows. Everyday outage minutes (excluding major event days) rose only <!--saidi_nomed_change_pct-->11.0%.
- So the growth is mostly storm days. Major event days went from about half of all outage minutes to about seven in ten.
- Even in the everyday number, the rise is mostly about duration, not count. Only <!--nomed_change_from_frequency_pct-->19.3% of the log change in everyday SAIDI comes from more interruptions per customer (SAIFI). The rest comes from each interruption lasting longer (CAIDI).
- It is broad, not a few bad utilities. <!--pct_utilities_worse_all-->66.5% of panel utilities, serving <!--pct_customers_worse_all-->77.5% of panel customers, had more total outage minutes in the recent window than the base window.

Robustness checks

- 2024 was an extreme storm year (Beryl, Helene, and Milton). Swapping it out and using 2022, 2023, and 2025 as the recent window, total SAIDI is still up <!--saidi_all_change_pct_ex2024-->40.8% and major event days are still <!--med_share_ex2024_pct-->61.6% of outage minutes.
- The unweighted median utility moved from <!--saidi_all_median_base-->161.5 to <!--saidi_all_median_recent-->213.1 total minutes, so the rise is not only the big investor owned utilities.

Why that matters for outage engineering. If most of the growth is storm restoration time, the lever is how fast a utility can find what is dark and safely switch around it during a major event, which is the workflow Evardi is built for. Better day to day failure prediction alone would touch a smaller slice of the minutes.

Full outputs are in `results/`. `yearly.json` has the panel by year, `by_ownership.json` splits cooperatives, investor owned, and municipal utilities, `by_auto_recording.json` splits utilities by whether they record outages automatically, and `per_utility_change.csv` has each panel utility's base and recent numbers straight from the filings.

## How to run

```
python3.12 -m venv .venv
.venv/bin/pip install pandas openpyxl pytest
.venv/bin/python outage_trends.py
.venv/bin/python -m pytest -q
```

The 13 `raw/Reliability_<year>.xlsx` files are extracted from EIA's public zips at `https://www.eia.gov/electricity/data/eia861/` (2013 to 2023 under `archive/zip/`). The tests check every year parses, the panel is balanced, a rerun matches the saved results, and every number in this README matches `results/headline.json`.

## Limits

- Only utilities that file the full EIA-861 and report IEEE SAIDI every year are in the panel. Short form filers and small utilities with gaps drop out.
- Each utility picks its own major event day threshold under IEEE 1366 (2.5 beta method), so the MED split is self-reported.
- The frequency vs duration split is a log decomposition of customer weighted averages, not an outage level analysis.
- EIA data is annual and utility wide, so this can't see the feeder or transformer level where Evardi works. It describes the backdrop, not anything about Evardi's product.
- 2025 data is from the EIA release dated October 2026.

Data is from the U.S. Energy Information Administration and is public domain.
