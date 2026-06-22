"""
swasft_pipeline
───────────────
Reproducible analysis pipeline for the SWASFT ambulance performance
dissertation (Project 7, University of Bath MSc Business Analytics,
in partnership with NHS England South West and SWASFT).

Parses all five NHS ambulance dataset types into tidy DataFrames with
structural-break handling, and provides analysis + charting utilities.

Quick start
-----------
    from swasft_pipeline import load_all
    ds = load_all(data_dir="data/raw/")
    swasft = ds["ambsys"][ds["ambsys"]["is_swasft"]]
"""

from .parser import (
    load_ambsys,
    load_ambco,
    load_old_ambsys,
    load_c2_by_icb,
    load_handover,
    load_all,
    print_structural_breaks,
    swasft_snapshot,
    TRUST_NAMES,
    ICB_NAMES,
    STRUCTURAL_BREAKS,
)

__version__ = "0.1.0"
__author__ = "Rushabh Dave"

__all__ = [
    "load_ambsys",
    "load_ambco",
    "load_old_ambsys",
    "load_c2_by_icb",
    "load_handover",
    "load_all",
    "print_structural_breaks",
    "swasft_snapshot",
    "TRUST_NAMES",
    "ICB_NAMES",
    "STRUCTURAL_BREAKS",
]
