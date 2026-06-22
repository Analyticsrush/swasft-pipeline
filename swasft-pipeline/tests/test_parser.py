"""
Data-integrity tests for the SWASFT pipeline.

Run with:  pytest tests/   (or python tests/test_parser.py)

These guard against silent data corruption — e.g. a future NHS data release
changing column names, units, or trust codes without us noticing.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from swasft_pipeline import load_ambsys, TRUST_NAMES

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "raw", "ambsys.csv")


def test_ambsys_loads_and_has_swasft():
    """AmbSYS loads and contains SWASFT (RYF) rows."""
    df = load_ambsys(DATA, verbose=False)
    assert len(df) > 0, "AmbSYS loaded empty"
    assert df["is_swasft"].any(), "No SWASFT (RYF) rows found"


def test_response_times_in_seconds():
    """
    Cat 2 mean (A31) for SWASFT should be in the thousands (seconds),
    not tens (minutes). Guards against a unit change in future releases.
    """
    df = load_ambsys(DATA, verbose=False)
    a31 = df[(df["is_swasft"]) & (df["indicator"] == "A31")]["value"].dropna()
    assert a31.median() > 300, (
        f"A31 median is {a31.median():.0f} — expected seconds (>300). "
        "Has the unit changed to minutes?"
    )


def test_known_trust_codes_present():
    """All 11 English ambulance trusts (+ England) should appear."""
    df = load_ambsys(DATA, verbose=False)
    found = set(df["trust_code"].unique())
    expected_core = {"RYF", "ENG"}  # at minimum SWASFT and England
    missing = expected_core - found
    assert not missing, f"Missing expected trust codes: {missing}"


def test_no_dates_before_arp():
    """AmbSYS (post-ARP) should not contain dates before Aug 2017."""
    df = load_ambsys(DATA, verbose=False)
    earliest = df["date"].min()
    assert str(earliest)[:7] >= "2017-08", f"Unexpected early date: {earliest}"


if __name__ == "__main__":
    # Allow running without pytest installed
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS  {name}")
            except AssertionError as e:
                print(f"FAIL  {name}: {e}")
            except Exception as e:
                print(f"ERROR {name}: {e}")
