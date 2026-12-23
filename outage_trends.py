"""Outage trend map from EIA Form 861 reliability files, 2013 to 2025.

Reads raw/Reliability_<year>.xlsx, keeps IEEE 1366 fields only, builds a
balanced panel of utility-state pairs that reported IEEE SAIDI every year,
and writes results/*.json and results/*.csv.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw"
OUT = ROOT / "results"
YEARS = list(range(2013, 2026))
BASE = [2013, 2014, 2015]
RECENT = [2023, 2024, 2025]

# Offsets from the first SAIDI column (IEEE SAIDI with MED).
OFFSETS = {
    "saidi_all": 0, "saifi_all": 1, "caidi_all": 2,
    "saidi_nomed": 3, "saifi_nomed": 4, "caidi_nomed": 5,
    "customers": 9, "auto": 11,
}


def load_year(year: int) -> pd.DataFrame:
    raw = pd.read_excel(RAW / f"Reliability_{year}.xlsx", header=None, dtype=object)
    hdr_row = next(i for i in range(6) if str(raw.iat[i, 0]).strip() == "Data Year")
    hdr = [str(v) for v in raw.iloc[hdr_row].tolist()]
    first_saidi = next(i for i, h in enumerate(hdr) if h.startswith("SAIDI"))
    assert hdr[first_saidi + OFFSETS["customers"]] == "Number of Customers", (year, hdr)
    assert hdr[first_saidi + OFFSETS["auto"]].startswith("Outages Recorded"), (year, hdr)
    body = raw.iloc[hdr_row + 1:].reset_index(drop=True)
    df = pd.DataFrame({
        "year": pd.to_numeric(body[0], errors="coerce"),
        "utility_id": pd.to_numeric(body[1], errors="coerce"),
        "utility": body[2].astype(str).str.strip(),
        "state": body[3].astype(str).str.strip(),
        "ownership": body[4].astype(str).str.strip(),
    })
    for name, off in OFFSETS.items():
        col = body[first_saidi + off]
        df[name] = col.astype(str).str.strip().str.upper() if name == "auto" else pd.to_numeric(col, errors="coerce")
    df = df[df["year"] == year]
    df = df[(df["customers"] > 0) & df["saidi_all"].notna() & df["saidi_nomed"].notna()]
    # Drop rows that break the IEEE identity badly (with-MED below without-MED).
    df = df[df["saidi_all"] + 1e-6 >= df["saidi_nomed"]]
    return df.reset_index(drop=True)


def load_all() -> pd.DataFrame:
    return pd.concat([load_year(y) for y in YEARS], ignore_index=True)


def wavg(v: pd.Series, w: pd.Series) -> float:
    return float((v * w).sum() / w.sum())


def r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def analyze(df: pd.DataFrame) -> dict:
    df = df.copy()
    df["key"] = df["utility_id"].astype(int).astype(str) + "-" + df["state"]
    counts = df.groupby("key")["year"].nunique()
    panel_keys = counts[counts == len(YEARS)].index
    panel = df[df["key"].isin(panel_keys)].copy()

    yearly = []
    for y, g in panel.groupby("year"):
        w = g["customers"]
        all_m = wavg(g["saidi_all"], w)
        nomed = wavg(g["saidi_nomed"], w)
        yearly.append({
            "year": int(y),
            "utilities": int(len(g)),
            "customers_m": r(w.sum() / 1e6, 2),
            "saidi_all_wavg": r(all_m),
            "saidi_nomed_wavg": r(nomed),
            "med_minutes_wavg": r(all_m - nomed),
            "med_share_pct": r(100 * (all_m - nomed) / all_m),
            "saifi_nomed_wavg": r(wavg(g["saifi_nomed"], w), 3),
            "caidi_nomed_implied": r(nomed / wavg(g["saifi_nomed"], w)),
            "saidi_all_median": r(g["saidi_all"].median()),
            "saidi_nomed_median": r(g["saidi_nomed"].median()),
        })
    yearly_df = pd.DataFrame(yearly)

    def window(cols, years):
        return yearly_df[yearly_df["year"].isin(years)][cols].mean()

    b = window(["saidi_all_wavg", "saidi_nomed_wavg", "med_minutes_wavg", "saifi_nomed_wavg"], BASE)
    t = window(["saidi_all_wavg", "saidi_nomed_wavg", "med_minutes_wavg", "saifi_nomed_wavg"], RECENT)
    b_caidi = b["saidi_nomed_wavg"] / b["saifi_nomed_wavg"]
    t_caidi = t["saidi_nomed_wavg"] / t["saifi_nomed_wavg"]
    # Log split of the day-to-day SAIDI change into frequency (SAIFI) and duration (CAIDI).
    total_log = math.log(t["saidi_nomed_wavg"] / b["saidi_nomed_wavg"])
    freq_log = math.log(t["saifi_nomed_wavg"] / b["saifi_nomed_wavg"])
    freq_share = 100 * freq_log / total_log if total_log else float("nan")

    # Per utility-state, recent vs base window, customer weights from the recent window.
    per = []
    for key, g in panel.groupby("key"):
        gb = g[g["year"].isin(BASE)]
        gt = g[g["year"].isin(RECENT)]
        auto_recent = (gt["auto"] == "Y").all()
        per.append({
            "key": key,
            "utility": gt["utility"].iloc[-1],
            "state": gt["state"].iloc[-1],
            "ownership": gt["ownership"].iloc[-1],
            "customers_2025": int(gt[gt["year"] == 2025]["customers"].iloc[0]),
            "saidi_all_base": r(gb["saidi_all"].mean()),
            "saidi_all_recent": r(gt["saidi_all"].mean()),
            "saidi_nomed_base": r(gb["saidi_nomed"].mean()),
            "saidi_nomed_recent": r(gt["saidi_nomed"].mean()),
            "med_min_base": r((gb["saidi_all"] - gb["saidi_nomed"]).mean()),
            "med_min_recent": r((gt["saidi_all"] - gt["saidi_nomed"]).mean()),
            "auto_all_recent_years": bool(auto_recent),
        })
    per_df = pd.DataFrame(per)
    per_df["worse_all"] = per_df["saidi_all_recent"] > per_df["saidi_all_base"]
    per_df["worse_nomed"] = per_df["saidi_nomed_recent"] > per_df["saidi_nomed_base"]
    per_df["worse_med"] = per_df["med_min_recent"] > per_df["med_min_base"]
    cust = per_df["customers_2025"]

    by_owner = []
    for own, g in per_df.groupby("ownership"):
        if len(g) < 10:
            continue
        by_owner.append({
            "ownership": own,
            "utilities": int(len(g)),
            "pct_worse_all": r(100 * g["worse_all"].mean()),
            "pct_worse_nomed": r(100 * g["worse_nomed"].mean()),
            "saidi_all_base_wavg": r(wavg(g["saidi_all_base"], g["customers_2025"])),
            "saidi_all_recent_wavg": r(wavg(g["saidi_all_recent"], g["customers_2025"])),
        })

    by_auto = []
    for flag, g in per_df.groupby("auto_all_recent_years"):
        by_auto.append({
            "auto_recorded_all_recent_years": bool(flag),
            "utilities": int(len(g)),
            "customers_m": r(g["customers_2025"].sum() / 1e6, 2),
            "saidi_nomed_recent_wavg": r(wavg(g["saidi_nomed_recent"], g["customers_2025"])),
            "saidi_nomed_recent_median": r(g["saidi_nomed_recent"].median()),
        })

    headline = {
        "years": f"{YEARS[0]}-{YEARS[-1]}",
        "panel_utility_states": int(len(panel_keys)),
        "panel_customers_2025_m": r(cust.sum() / 1e6, 1),
        "saidi_all_base": r(b["saidi_all_wavg"]),
        "saidi_all_recent": r(t["saidi_all_wavg"]),
        "saidi_all_change_pct": r(100 * (t["saidi_all_wavg"] / b["saidi_all_wavg"] - 1)),
        "saidi_nomed_base": r(b["saidi_nomed_wavg"]),
        "saidi_nomed_recent": r(t["saidi_nomed_wavg"]),
        "saidi_nomed_change_pct": r(100 * (t["saidi_nomed_wavg"] / b["saidi_nomed_wavg"] - 1)),
        "med_minutes_base": r(b["med_minutes_wavg"]),
        "med_minutes_recent": r(t["med_minutes_wavg"]),
        "med_share_base_pct": r(100 * b["med_minutes_wavg"] / b["saidi_all_wavg"]),
        "med_share_recent_pct": r(100 * t["med_minutes_wavg"] / t["saidi_all_wavg"]),
        "caidi_nomed_base": r(b_caidi),
        "caidi_nomed_recent": r(t_caidi),
        "saifi_nomed_base": r(b["saifi_nomed_wavg"], 3),
        "saifi_nomed_recent": r(t["saifi_nomed_wavg"], 3),
        "nomed_change_from_frequency_pct": r(freq_share),
        "saidi_all_median_base": r(yearly_df[yearly_df["year"].isin(BASE)]["saidi_all_median"].mean()),
        "saidi_all_median_recent": r(yearly_df[yearly_df["year"].isin(RECENT)]["saidi_all_median"].mean()),
        "saidi_all_change_pct_ex2024": r(100 * (yearly_df[yearly_df["year"].isin([2022, 2023, 2025])]["saidi_all_wavg"].mean() / b["saidi_all_wavg"] - 1)),
        "med_share_ex2024_pct": r(100 * yearly_df[yearly_df["year"].isin([2022, 2023, 2025])]["med_minutes_wavg"].mean() / yearly_df[yearly_df["year"].isin([2022, 2023, 2025])]["saidi_all_wavg"].mean()),
        "pct_utilities_worse_all": r(100 * per_df["worse_all"].mean()),
        "pct_utilities_worse_nomed": r(100 * per_df["worse_nomed"].mean()),
        "pct_customers_worse_all": r(100 * cust[per_df["worse_all"]].sum() / cust.sum()),
        "pct_customers_worse_med": r(100 * cust[per_df["worse_med"]].sum() / cust.sum()),
    }
    return {"headline": headline, "yearly": yearly, "by_ownership": by_owner,
            "by_auto_recording": by_auto, "per_utility": per_df}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    df = load_all()
    res = analyze(df)
    raw_counts = df.groupby("year").size().to_dict()
    res["headline"]["rows_parsed_by_year"] = {str(k): int(v) for k, v in raw_counts.items()}
    (OUT / "headline.json").write_text(json.dumps(res["headline"], indent=2) + "\n")
    (OUT / "yearly.json").write_text(json.dumps(res["yearly"], indent=2) + "\n")
    (OUT / "by_ownership.json").write_text(json.dumps(res["by_ownership"], indent=2) + "\n")
    (OUT / "by_auto_recording.json").write_text(json.dumps(res["by_auto_recording"], indent=2) + "\n")
    res["per_utility"].sort_values("customers_2025", ascending=False).to_csv(OUT / "per_utility_change.csv", index=False)
    print(json.dumps(res["headline"], indent=2))


if __name__ == "__main__":
    main()
