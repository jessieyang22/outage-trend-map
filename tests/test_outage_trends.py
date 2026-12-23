import json
import re
from pathlib import Path

import pytest

import outage_trends as ot

ROOT = Path(__file__).resolve().parents[1]
H = json.loads((ROOT / "results" / "headline.json").read_text())
README = (ROOT / "README.md").read_text()


@pytest.mark.parametrize("year", ot.YEARS)
def test_each_year_parses_ieee_columns(year):
    df = ot.load_year(year)
    assert len(df) > 400
    assert (df["customers"] > 0).all()
    assert (df["saidi_all"] >= df["saidi_nomed"] - 1e-6).all()
    # SAIFI is interruptions per customer, so it should sit in a sane range.
    assert df["saifi_nomed"].median() < 5
    assert set(df["auto"].dropna().unique()) <= {"Y", "N", "NAN", ""}


def test_panel_is_balanced_and_rerun_matches_results():
    res = ot.analyze(ot.load_all())
    assert {y["utilities"] for y in res["yearly"]} == {H["panel_utility_states"]}
    for k, v in res["headline"].items():
        assert H[k] == v, k


def test_identities():
    assert H["med_minutes_recent"] == pytest.approx(H["saidi_all_recent"] - H["saidi_nomed_recent"], abs=0.15)
    assert H["caidi_nomed_recent"] == pytest.approx(H["saidi_nomed_recent"] / H["saifi_nomed_recent"], abs=0.2)


README_KEYS = [
    "panel_utility_states", "panel_customers_2025_m",
    "saidi_all_base", "saidi_all_recent", "saidi_all_change_pct",
    "saidi_nomed_base", "saidi_nomed_recent", "saidi_nomed_change_pct",
    "med_share_base_pct", "med_share_recent_pct",
    "caidi_nomed_base", "caidi_nomed_recent", "nomed_change_from_frequency_pct",
    "saidi_all_median_base", "saidi_all_median_recent",
    "saidi_all_change_pct_ex2024", "med_share_ex2024_pct",
    "pct_customers_worse_all", "pct_utilities_worse_all",
]


@pytest.mark.parametrize("key", README_KEYS)
def test_readme_numbers_match_results(key):
    tag = f"<!--{key}-->"
    m = re.search(re.escape(tag) + r"([0-9.,]+)", README)
    assert m, f"README missing tagged number for {key}"
    shown = float(m.group(1).replace(",", "").rstrip("."))
    assert shown == pytest.approx(float(H[key]), abs=1e-9), (key, shown, H[key])
