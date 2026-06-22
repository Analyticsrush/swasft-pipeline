"""
NHS Ambulance Dataset Master Parser
Project 7 — SWASFT Dissertation, University of Bath MSc Business Analytics
Rushabh Dave, June–September 2026

Ingests all five NHS ambulance dataset types into clean tidy DataFrames.
Structural breaks are handled explicitly — see STRUCTURAL_BREAKS dict below.
All functions return a standard schema: trust_code, date, indicator, value.

Usage:
    from nhs_parser import load_ambsys, load_ambco, load_old_ambsys,
                           load_c2_by_icb, load_handover, load_all

    ds = load_all(data_dir="data/")  # returns dict of DataFrames
"""

import pandas as pd
import numpy as np
import os
import re
from pathlib import Path
from typing import Optional

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

# Trust code → name mapping (all 11 English ambulance trusts)
TRUST_NAMES = {
    "RYF": "South Western (SWASFT)",
    "RX9": "East Midlands",
    "RYC": "East of England",
    "R1F": "Isle of Wight",
    "RRU": "London",
    "RX6": "North East",
    "RX7": "North West",
    "RYE": "South Central",
    "RYD": "South East Coast",
    "RYA": "West Midlands",
    "RX8": "Yorkshire",
    "ENG": "England (national)",
}

# ICB codes within SWASFT's footprint
ICB_NAMES = {
    "QT6": "Cornwall & IoS",
    "QJK": "Devon",
    "QSL": "Somerset",
    "QVV": "Dorset",
    "QR1": "Gloucestershire",
    "QUY": "Bristol/NS/SGlos (BNSSG)",
    "QOX": "Bath/NES/Swindon/Wilts",
}

# ── Structural breaks in AmbSYS ───────────────────────────────────────────
# Each entry: (date, reason, affected_indicators)
# Code comments throughout flag which era each row belongs to.
STRUCTURAL_BREAKS = {
    "AmbSYS": [
        {
            "date": "2017-08-01",
            "label": "ARP_LAUNCH",
            "note": (
                "Ambulance Response Programme launched Aug 2017. "
                "New four-category system (C1/C2/C3/C4) replaces Cat A/Red 1/Red 2. "
                "Pre/post data NOT directly comparable on response time indicators."
            ),
            "affected": "all response time indicators",
        },
        {
            "date": "2019-10-01",
            "label": "ARP_REVISION_1",
            "note": (
                "Oct 2019 methodology revision — minor definitional changes to "
                "hear-and-treat and see-and-treat recording."
            ),
            "affected": "A14, A15, A16 (hear/see/treat indicators)",
        },
        {
            "date": "2022-10-01",
            "label": "POST_COVID_REBASE",
            "note": (
                "Oct 2022 rebase following pandemic-era operational changes. "
                "Some trusts revised historical submissions."
            ),
            "affected": "A1–A10 (activity and response time indicators)",
        },
        {
            "date": "2023-10-01",
            "label": "HANDOVER_METHODOLOGY",
            "note": (
                "Oct 2023 handover delay methodology update — change in how "
                "handover clock start/stop is recorded."
            ),
            "affected": "handover delay indicators (A80–A90 range)",
        },
        {
            "date": "2025-12-01",
            "label": "SPEC_UPDATE_DEC25",
            "note": (
                "Dec 2025 AmbSYS specification update (v Jan 2026). "
                "New indicators added; some older ones deprecated."
            ),
            "affected": "check Jan 2026 spec for full diff",
        },
    ],
    "AmbCO": [
        {
            "date": "2012-01-01",
            "label": "AMBCO_START",
            "note": "AmbCO series begins Q1 2012. Quarterly collection.",
            "affected": "all clinical outcome bundles",
        },
    ],
    "OldAmbSYS": [
        {
            "date": "2011-04-01",
            "label": "OLD_SERIES_START",
            "note": "Pre-ARP series. Cat A / Red 1 / Red 2 categorisation.",
            "affected": "all",
        },
        {
            "date": "2017-08-01",
            "label": "OLD_SERIES_END",
            "note": "Old series ends. ARP series begins. Do NOT merge raw values across this break.",
            "affected": "all",
        },
    ],
}

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _parse_mmm_yy(val: str) -> pd.Timestamp:
    """Parse 'Apr-17' or 'Apr 17' style month labels to Timestamp."""
    val = str(val).strip().replace(" ", "-")
    return pd.to_datetime(val, format="%b-%y")


def _parse_yyyymm(val) -> pd.Timestamp:
    """Parse 202305 or '2023-05' to Timestamp (first of month)."""
    val = str(val).strip().replace("-", "")
    return pd.to_datetime(val, format="%Y%m")


def _flag_break_era(dates: pd.Series, dataset: str = "AmbSYS") -> pd.Series:
    """
    Return a string Series labelling which structural-break era each date falls in.
    E.g. 'PRE_ARP', 'ARP_LAUNCH→ARP_REVISION_1', etc.
    """
    breaks = STRUCTURAL_BREAKS.get(dataset, [])
    break_dates = sorted([pd.Timestamp(b["date"]) for b in breaks])

    def _era(dt):
        era_idx = sum(1 for bd in break_dates if dt >= bd) - 1
        if era_idx < 0:
            return "PRE_SERIES"
        if era_idx >= len(break_dates):
            return f"POST_{breaks[-1]['label']}"
        return breaks[era_idx]["label"]

    return dates.apply(_era)


def _add_swasft_flag(df: pd.DataFrame, trust_col: str = "trust_code") -> pd.DataFrame:
    """Add boolean is_swasft column for easy filtering."""
    df = df.copy()
    df["is_swasft"] = df[trust_col] == "RYF"
    return df


def _add_trust_name(df: pd.DataFrame, trust_col: str = "trust_code") -> pd.DataFrame:
    df = df.copy()
    df["trust_name"] = df[trust_col].map(TRUST_NAMES).fillna(df[trust_col])
    return df


# ─────────────────────────────────────────────────────────────────────────────
# DATASET 1: AmbSYS (Aug 2017 → May 2026)
# ─────────────────────────────────────────────────────────────────────────────

def load_ambsys(filepath: str, verbose: bool = True) -> pd.DataFrame:
    """
    Load the AmbSYS monthly Systems Indicators CSV.

    Expected raw format:
        Rows = months, Columns = (trust_code, indicator_code, ...) or
        wide format with indicator columns A0–A148.

    Returns tidy DataFrame with columns:
        date | trust_code | trust_name | indicator | value | era | is_swasft

    STRUCTURAL BREAK NOTE:
        ARP launched Aug 2017 — response time indicators NOT comparable
        with pre-ARP (Old AmbSYS). This function tags all rows with their
        structural-break era via _flag_break_era().
    """
    if verbose:
        print(f"[AmbSYS] Loading: {filepath}")

    # NHS files code missing values as a literal '.' — treat as NaN on read.
    raw = pd.read_csv(filepath, encoding="utf-8-sig", low_memory=False,
                      na_values=["."])

    if verbose:
        print(f"[AmbSYS] Raw shape: {raw.shape}")
        print(f"[AmbSYS] Columns sample: {list(raw.columns[:8])}")

    cols_lower = [c.lower().strip() for c in raw.columns]

    # ── Real NHS AmbSYS format ───────────────────────────────────────────
    # Columns: Year | Month | Region | Org Code | Org Name | A0 | A1 | ... | A148
    # Wide format, one row per (trust, month), indicators as A-coded columns.
    has_year_month = "year" in cols_lower and "month" in cols_lower
    has_org = "org code" in cols_lower

    if has_year_month and has_org:
        # Identify metadata vs indicator columns
        meta_map = {}
        for orig, lower in zip(raw.columns, cols_lower):
            if lower == "year":
                meta_map[orig] = "year"
            elif lower == "month":
                meta_map[orig] = "month"
            elif lower == "region":
                meta_map[orig] = "region"
            elif lower == "org code":
                meta_map[orig] = "trust_code"
            elif lower == "org name":
                meta_map[orig] = "org_name"
        raw = raw.rename(columns=meta_map)

        # Indicator columns are everything matching A-code pattern
        id_vars = [c for c in ["year", "month", "region", "trust_code", "org_name"] if c in raw.columns]
        indicator_cols = [c for c in raw.columns if re.fullmatch(r"A\d+", str(c))]

        if verbose:
            print(f"[AmbSYS] Detected NHS wide format: {len(indicator_cols)} indicator columns")

        df = raw.melt(id_vars=id_vars, value_vars=indicator_cols,
                      var_name="indicator", value_name="value")

        # Build date from Year + Month
        df["date"] = pd.to_datetime(
            df["year"].astype(str) + "-" + df["month"].astype(str).str.zfill(2) + "-01",
            errors="coerce"
        )
    else:
        # ── Fallback: long format [Period, Org Code, Indicator, Value] ────
        col_map = {}
        for orig, lower in zip(raw.columns, cols_lower):
            if lower in ("period", "month", "date"):
                col_map[orig] = "date_raw"
            elif lower in ("org code", "org_code", "trust code", "trust_code"):
                col_map[orig] = "trust_code"
            elif lower in ("indicator", "indicator code", "indicator_code"):
                col_map[orig] = "indicator"
            elif lower in ("value", "count", "figure"):
                col_map[orig] = "value"
        df = raw.rename(columns=col_map)
        df["date"] = pd.to_datetime(df["date_raw"], errors="coerce")
        if df["date"].isna().mean() > 0.5:
            df["date"] = df["date_raw"].apply(
                lambda x: _parse_mmm_yy(x) if pd.notna(x) else pd.NaT
            )

    # ── Clean up ──────────────────────────────────────────────────────────
    df["trust_code"] = df["trust_code"].astype(str).str.strip().str.upper()
    df["indicator"] = df["indicator"].astype(str).str.strip()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    # Tag structural break era
    # NOTE: Oct 2019, Oct 2022, Oct 2023, Dec 2025 breaks are all within this series.
    # Cross-era comparison of response time indicators requires caution.
    df["era"] = _flag_break_era(df["date"], dataset="AmbSYS")

    df = _add_swasft_flag(df)
    df = _add_trust_name(df)

    df = df[["date", "trust_code", "trust_name", "indicator", "value", "era", "is_swasft"]]
    df = df.sort_values(["trust_code", "indicator", "date"]).reset_index(drop=True)

    if verbose:
        print(f"[AmbSYS] Tidy shape: {df.shape}")
        print(f"[AmbSYS] Date range: {df['date'].min()} → {df['date'].max()}")
        print(f"[AmbSYS] Trusts: {sorted(df['trust_code'].unique())}")
        print(f"[AmbSYS] Indicators: {df['indicator'].nunique()} unique")
        _print_break_summary(df, "AmbSYS")

    return df


# ─────────────────────────────────────────────────────────────────────────────
# DATASET 2: AmbCO (Jan 2012 → Jan 2026, quarterly)
# ─────────────────────────────────────────────────────────────────────────────

def load_ambco(filepath: str, verbose: bool = True) -> pd.DataFrame:
    """
    Load AmbCO clinical outcomes time series.

    Five quarterly-collected clinical bundles:
        R = Cardiac arrest (ROSC outcomes)
        K = STEMI (heart attack)
        M = Stroke
        F = Sepsis
        P = Post-ROSC care

    Returns tidy DataFrame:
        date | trust_code | trust_name | bundle | indicator | value | is_swasft

    NOTE: Quarterly data — dates represent quarter start month.
    Jan 2012 series start. No major structural breaks within AmbCO itself,
    but align quarters carefully when joining to monthly AmbSYS.
    """
    if verbose:
        print(f"[AmbCO] Loading: {filepath}")

    raw = pd.read_csv(filepath, encoding="utf-8-sig", low_memory=False)

    if verbose:
        print(f"[AmbCO] Raw shape: {raw.shape}")

    cols_lower = [c.lower().strip() for c in raw.columns]

    # Try to detect period, org, indicator, value columns
    col_map = {}
    for orig, lower in zip(raw.columns, cols_lower):
        if any(k in lower for k in ("period", "quarter", "date", "month")):
            col_map[orig] = "date_raw"
        elif any(k in lower for k in ("org", "trust", "provider")):
            col_map[orig] = "trust_code"
        elif "indicator" in lower:
            col_map[orig] = "indicator"
        elif lower in ("value", "count", "figure", "number"):
            col_map[orig] = "value"

    df = raw.rename(columns=col_map)

    # Parse dates
    if "date_raw" in df.columns:
        df["date"] = pd.to_datetime(df["date_raw"], errors="coerce")
        if df["date"].isna().mean() > 0.5:
            df["date"] = df["date_raw"].apply(
                lambda x: _parse_mmm_yy(x) if pd.notna(x) else pd.NaT
            )
    else:
        raise ValueError("[AmbCO] Could not detect a date column. Check raw column names.")

    # Infer bundle from indicator code prefix (R, K, M, F, P)
    BUNDLE_MAP = {
        "R": "Cardiac (ROSC)",
        "K": "STEMI",
        "M": "Stroke",
        "F": "Sepsis",
        "P": "Post-ROSC Care",
    }
    if "indicator" in df.columns:
        df["bundle"] = df["indicator"].str[0].str.upper().map(BUNDLE_MAP).fillna("Unknown")

    df["trust_code"] = df.get("trust_code", pd.Series(dtype=str)).astype(str).str.strip().str.upper()
    df["value"] = pd.to_numeric(df.get("value", pd.Series(dtype=float)), errors="coerce")

    df = _add_swasft_flag(df)
    df = _add_trust_name(df)

    keep = [c for c in ["date", "trust_code", "trust_name", "bundle", "indicator", "value", "is_swasft"] if c in df.columns]
    df = df[keep].sort_values(["trust_code", "indicator", "date"]).reset_index(drop=True)

    if verbose:
        print(f"[AmbCO] Tidy shape: {df.shape}")
        print(f"[AmbCO] Date range: {df['date'].min()} → {df['date'].max()}")
        print(f"[AmbCO] Bundles: {df['bundle'].unique() if 'bundle' in df.columns else 'N/A'}")

    return df


# ─────────────────────────────────────────────────────────────────────────────
# DATASET 3: Old AmbSYS (Apr 2011 → Mar 2018)
# ─────────────────────────────────────────────────────────────────────────────

def load_old_ambsys(filepath: str, verbose: bool = True) -> pd.DataFrame:
    """
    Load pre-ARP AmbSYS (Apr 2011 – Mar 2018).

    ⚠ CRITICAL: Different categorisation system — Cat A / Red 1 / Red 2.
       DO NOT directly concatenate values with post-Aug-2017 AmbSYS.
       Use only for long-run *trend shape* analysis, not level comparison.

    Returns tidy DataFrame:
        date | trust_code | trust_name | indicator | value | era | is_swasft

    The overlap period (Aug 2017 → Mar 2018) allows some cross-validation
    but definitions differ — treat with caution.
    """
    if verbose:
        print(f"[OldAmbSYS] Loading: {filepath}")
        print(f"[OldAmbSYS] ⚠ Pre-ARP series — Cat A/Red 1/Red 2, NOT comparable with post-Aug 2017 AmbSYS")

    raw = pd.read_csv(filepath, encoding="utf-8-sig", low_memory=False)

    if verbose:
        print(f"[OldAmbSYS] Raw shape: {raw.shape}")

    # Same format detection logic as AmbSYS
    cols_lower = [c.lower().strip() for c in raw.columns]
    col_map = {}
    for orig, lower in zip(raw.columns, cols_lower):
        if any(k in lower for k in ("period", "month", "date")):
            col_map[orig] = "date_raw"
        elif any(k in lower for k in ("org code", "org_code", "trust")):
            col_map[orig] = "trust_code"
        elif "indicator" in lower:
            col_map[orig] = "indicator"
        elif lower in ("value", "count", "figure"):
            col_map[orig] = "value"

    df = raw.rename(columns=col_map)

    if "date_raw" in df.columns:
        df["date"] = pd.to_datetime(df["date_raw"], errors="coerce")
        if df["date"].isna().mean() > 0.5:
            df["date"] = df["date_raw"].apply(lambda x: _parse_mmm_yy(x) if pd.notna(x) else pd.NaT)

    df["trust_code"] = df.get("trust_code", pd.Series(dtype=str)).astype(str).str.strip().str.upper()
    df["value"] = pd.to_numeric(df.get("value", pd.Series(dtype=float)), errors="coerce")

    # All rows in this file are pre-ARP by definition
    df["era"] = df["date"].apply(
        lambda d: "PRE_ARP" if pd.notna(d) and d < pd.Timestamp("2017-08-01") else "ARP_OVERLAP"
    )
    df["categorisation"] = "Pre-ARP (Cat A / Red 1 / Red 2)"  # explicit reminder column

    df = _add_swasft_flag(df)
    df = _add_trust_name(df)

    keep = [c for c in ["date", "trust_code", "trust_name", "indicator", "value", "era", "categorisation", "is_swasft"] if c in df.columns]
    df = df[keep].sort_values(["trust_code", "indicator", "date"]).reset_index(drop=True)

    if verbose:
        print(f"[OldAmbSYS] Tidy shape: {df.shape}")
        print(f"[OldAmbSYS] Date range: {df['date'].min()} → {df['date'].max()}")

    return df


# ─────────────────────────────────────────────────────────────────────────────
# DATASET 4: C2 Times by ICB (2023-24 → 2026-27 YTD)
# ─────────────────────────────────────────────────────────────────────────────

def _parse_mm_ss(time_str: str) -> Optional[float]:
    """
    Convert 'MM:SS' ambulance response time string to total minutes (float).
    E.g. '28:19' → 28.317 minutes.
    Returns NaN if unparseable.
    """
    try:
        parts = str(time_str).strip().split(":")
        if len(parts) == 2:
            return int(parts[0]) + int(parts[1]) / 60
        elif len(parts) == 3:  # HH:MM:SS edge case
            return int(parts[0]) * 60 + int(parts[1]) + int(parts[2]) / 60
    except Exception:
        pass
    return np.nan


def load_c2_by_icb(filepaths: list, verbose: bool = True) -> pd.DataFrame:
    """
    Load Category 2 response times by ICB (sub-trust geography).

    Pass a list of up to four file paths:
        [2023-24 file, 2024-25 file, 2025-26 file, 2026-27 YTD file]

    This is SWASFT's key sub-trust geographic data covering seven ICBs:
        QT6 Cornwall & IoS  |  QJK Devon  |  QSL Somerset  |  QVV Dorset
        QR1 Gloucestershire  |  QUY BNSSG  |  QOX Bath/NES/Swindon/Wilts

    Returns tidy DataFrame:
        year_label | icb_code | icb_name | month | date |
        mean_response_min | mean_response_raw | trust_code | is_swasft

    KEY FINDING (from Week 2 inspection):
        Rank order Cornwall (slowest) → Dorset (fastest) is STABLE across all four years
        despite Cornwall halving its mean response time 2024-25 → 2025-26 (62 → 42 min).
        This stability is the dissertation spine. Statistical validation (Kendall's tau)
        is planned for Week 5.
    """
    if isinstance(filepaths, str):
        filepaths = [filepaths]

    year_labels = ["2023-24", "2024-25", "2025-26", "2026-27 YTD"]
    all_dfs = []

    for i, fp in enumerate(filepaths):
        year_label = year_labels[i] if i < len(year_labels) else f"Year {i+1}"
        if verbose:
            print(f"[C2_ICB] Loading {year_label}: {fp}")

        raw = pd.read_csv(fp, encoding="utf-8-sig", low_memory=False)

        if verbose:
            print(f"[C2_ICB] {year_label} raw shape: {raw.shape}")
            print(f"[C2_ICB] {year_label} columns: {list(raw.columns[:8])}")

        # Attempt to detect ICB, month, and response time columns
        # Adjust these patterns to match actual column names in your files
        cols_lower = {c: c.lower().strip() for c in raw.columns}

        icb_col = next((c for c, cl in cols_lower.items()
                        if any(k in cl for k in ("icb", "area", "region", "geography"))), None)
        month_col = next((c for c, cl in cols_lower.items()
                          if any(k in cl for k in ("month", "period", "date"))), None)
        time_col = next((c for c, cl in cols_lower.items()
                         if any(k in cl for k in ("mean", "average", "response", "time"))), None)

        if verbose:
            print(f"[C2_ICB] Detected — ICB col: {icb_col}, Month col: {month_col}, Time col: {time_col}")

        df = raw.copy()
        df["year_label"] = year_label

        # Rename detected columns
        rename = {}
        if icb_col:
            rename[icb_col] = "icb_raw"
        if month_col:
            rename[month_col] = "month_raw"
        if time_col:
            rename[time_col] = "mean_response_raw"
        df = df.rename(columns=rename)

        # Parse response time (MM:SS → minutes)
        if "mean_response_raw" in df.columns:
            df["mean_response_min"] = df["mean_response_raw"].apply(_parse_mm_ss)
        else:
            df["mean_response_min"] = np.nan

        # Map ICB codes/names
        if "icb_raw" in df.columns:
            df["icb_raw_upper"] = df["icb_raw"].astype(str).str.strip().str.upper()
            df["icb_code"] = df["icb_raw_upper"].where(
                df["icb_raw_upper"].isin(ICB_NAMES.keys()), other=np.nan
            )
            df["icb_name"] = df["icb_code"].map(ICB_NAMES).fillna(df["icb_raw"])
        else:
            df["icb_code"] = "UNKNOWN"
            df["icb_name"] = "UNKNOWN"

        # Parse month to date
        if "month_raw" in df.columns:
            df["date"] = pd.to_datetime(df["month_raw"], errors="coerce")
            if df["date"].isna().mean() > 0.5:
                df["date"] = df["month_raw"].apply(
                    lambda x: _parse_mmm_yy(x) if pd.notna(x) else pd.NaT
                )
        else:
            df["date"] = pd.NaT

        df["trust_code"] = "RYF"   # all C2-by-ICB data is SWASFT
        df["is_swasft"] = True

        keep = ["year_label", "icb_code", "icb_name", "date", "mean_response_min", "mean_response_raw", "trust_code", "is_swasft"]
        keep = [c for c in keep if c in df.columns]
        all_dfs.append(df[keep])

    result = pd.concat(all_dfs, ignore_index=True)
    result = result.sort_values(["icb_name", "date"]).reset_index(drop=True)

    if verbose:
        print(f"[C2_ICB] Combined tidy shape: {result.shape}")
        print(f"[C2_ICB] ICBs found: {sorted(result['icb_name'].unique())}")
        print(f"[C2_ICB] ── Key finding: rank stability Cornwall→Dorset across all years ──")
        _print_icb_summary(result)

    return result


def _print_icb_summary(df: pd.DataFrame):
    """Print mean response time by ICB and year (replicates the Week 2 table)."""
    try:
        pivot = (
            df.groupby(["icb_name", "year_label"])["mean_response_min"]
            .mean()
            .unstack("year_label")
        )
        # Convert decimal minutes back to MM:SS for readability
        def to_mmss(x):
            if pd.isna(x):
                return "–"
            m = int(x)
            s = int((x - m) * 60)
            return f"{m}:{s:02d}"
        print("\n[C2_ICB] Mean Cat 2 Response Time by ICB (MM:SS):")
        print(pivot.applymap(to_mmss).to_string())
    except Exception as e:
        print(f"[C2_ICB] Could not produce summary table: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# DATASET 5: Average Handover Time Series
# ─────────────────────────────────────────────────────────────────────────────

def load_handover(filepath: str, verbose: bool = True) -> pd.DataFrame:
    """
    Load hospital handover delay time series by trust.

    ⚠ STRUCTURAL BREAK: Oct 2023 methodology update — handover clock
      start/stop definition changed. Cross-break comparisons require caution.

    Returns tidy DataFrame:
        date | trust_code | trust_name | metric | value_minutes | era | is_swasft
    """
    if verbose:
        print(f"[Handover] Loading: {filepath}")
        print(f"[Handover] ⚠ Oct 2023 methodology break — pre/post not directly comparable")

    raw = pd.read_csv(filepath, encoding="utf-8-sig", low_memory=False)

    if verbose:
        print(f"[Handover] Raw shape: {raw.shape}")

    cols_lower = {c: c.lower().strip() for c in raw.columns}

    col_map = {}
    for orig, lower in cols_lower.items():
        if any(k in lower for k in ("period", "month", "date")):
            col_map[orig] = "date_raw"
        elif any(k in lower for k in ("org", "trust", "provider")):
            col_map[orig] = "trust_code"
        elif any(k in lower for k in ("metric", "indicator", "measure")):
            col_map[orig] = "metric"
        elif lower in ("value", "minutes", "average", "mean", "delay"):
            col_map[orig] = "value_raw"

    df = raw.rename(columns=col_map)

    if "date_raw" in df.columns:
        df["date"] = pd.to_datetime(df["date_raw"], errors="coerce")
        if df["date"].isna().mean() > 0.5:
            df["date"] = df["date_raw"].apply(lambda x: _parse_mmm_yy(x) if pd.notna(x) else pd.NaT)

    if "value_raw" in df.columns:
        # Values may be in MM:SS or decimal minutes — handle both
        df["value_minutes"] = df["value_raw"].apply(
            lambda x: _parse_mm_ss(x) if isinstance(x, str) and ":" in str(x)
            else pd.to_numeric(x, errors="coerce")
        )
    else:
        df["value_minutes"] = np.nan

    if "trust_code" in df.columns:
        df["trust_code"] = df["trust_code"].astype(str).str.strip().str.upper()

    # Oct 2023 break
    df["era"] = df["date"].apply(
        lambda d: "PRE_OCT23_METHODOLOGY" if pd.notna(d) and d < pd.Timestamp("2023-10-01")
        else "POST_OCT23_METHODOLOGY"
    )

    df = _add_swasft_flag(df)
    df = _add_trust_name(df)

    keep = [c for c in ["date", "trust_code", "trust_name", "metric", "value_minutes", "era", "is_swasft"] if c in df.columns]
    df = df[keep].sort_values(["trust_code", "date"]).reset_index(drop=True)

    if verbose:
        print(f"[Handover] Tidy shape: {df.shape}")
        print(f"[Handover] Date range: {df['date'].min()} → {df['date'].max()}")

    return df


# ─────────────────────────────────────────────────────────────────────────────
# MASTER LOADER
# ─────────────────────────────────────────────────────────────────────────────

def load_all(
    data_dir: str = "data/",
    ambsys_file: str = "ambsys.csv",
    ambco_file: str = "ambco.csv",
    old_ambsys_file: str = "old_ambsys.csv",
    c2_icb_files: list = None,
    handover_file: str = "handover.csv",
    verbose: bool = True,
) -> dict:
    """
    Load all five dataset types and return as a dict of DataFrames.

    Returns:
        {
            "ambsys":     DataFrame,
            "ambco":      DataFrame,
            "old_ambsys": DataFrame,
            "c2_icb":     DataFrame,
            "handover":   DataFrame,
        }

    Missing files are skipped with a warning rather than raising an error,
    so you can load subsets during development.

    Example:
        ds = load_all(data_dir="data/", c2_icb_files=[
            "data/c2_icb_2023-24.csv",
            "data/c2_icb_2024-25.csv",
            "data/c2_icb_2025-26.csv",
            "data/c2_icb_2026-27-ytd.csv",
        ])
        swasft_ambsys = ds["ambsys"][ds["ambsys"]["is_swasft"]]
    """
    if c2_icb_files is None:
        c2_icb_files = [
            os.path.join(data_dir, f"c2_icb_{yr}.csv")
            for yr in ["2023-24", "2024-25", "2025-26", "2026-27-ytd"]
        ]

    results = {}

    loaders = {
        "ambsys":     (os.path.join(data_dir, ambsys_file),     load_ambsys),
        "ambco":      (os.path.join(data_dir, ambco_file),      load_ambco),
        "old_ambsys": (os.path.join(data_dir, old_ambsys_file), load_old_ambsys),
        "handover":   (os.path.join(data_dir, handover_file),   load_handover),
    }

    for name, (fp, loader) in loaders.items():
        if os.path.exists(fp):
            try:
                results[name] = loader(fp, verbose=verbose)
            except Exception as e:
                print(f"[load_all] ⚠ Failed to load {name}: {e}")
        else:
            print(f"[load_all] ⚠ Skipping {name} — file not found: {fp}")

    # C2 by ICB (list of files)
    existing_c2 = [f for f in c2_icb_files if os.path.exists(f)]
    if existing_c2:
        try:
            results["c2_icb"] = load_c2_by_icb(existing_c2, verbose=verbose)
        except Exception as e:
            print(f"[load_all] ⚠ Failed to load c2_icb: {e}")
    else:
        print(f"[load_all] ⚠ Skipping c2_icb — no files found in: {c2_icb_files}")

    if verbose:
        print(f"\n[load_all] ✓ Loaded {len(results)} datasets: {list(results.keys())}")

    return results


# ─────────────────────────────────────────────────────────────────────────────
# DIAGNOSTIC HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _print_break_summary(df: pd.DataFrame, dataset: str):
    """Print row counts per structural-break era."""
    if "era" in df.columns:
        counts = df.groupby("era").size()
        print(f"[{dataset}] Rows by structural-break era:")
        for era, n in counts.items():
            print(f"    {era}: {n:,} rows")


def print_structural_breaks():
    """Pretty-print all documented structural breaks for reference."""
    print("=" * 60)
    print("NHS AMBULANCE DATA — STRUCTURAL BREAKS REFERENCE")
    print("=" * 60)
    for dataset, breaks in STRUCTURAL_BREAKS.items():
        print(f"\n▸ {dataset}")
        for b in breaks:
            print(f"  {b['date']}  [{b['label']}]")
            print(f"    {b['note']}")
            print(f"    Affected: {b['affected']}")
    print("=" * 60)


def swasft_snapshot(ds: dict, date: str = "2026-05-01") -> dict:
    """
    Pull SWASFT's latest available figures for a given month.
    Returns dict of {dataset_name: filtered_df}.

    Useful for quickly recreating the Week 1 rankings table.
    """
    snap_date = pd.Timestamp(date)
    out = {}
    for name, df in ds.items():
        if "date" in df.columns and "is_swasft" in df.columns:
            month_df = df[
                (df["is_swasft"]) &
                (df["date"] == snap_date)
            ]
            if not month_df.empty:
                out[name] = month_df
    return out


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT (quick smoke test)
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print_structural_breaks()
    print("\nParser ready. Drop CSV files into data/ and call load_all().")
    print("Example:")
    print("  from nhs_parser import load_all")
    print("  ds = load_all(data_dir='data/')")
    print("  print(ds['ambsys'].head())")
