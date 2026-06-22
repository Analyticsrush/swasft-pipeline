# SWASFT Ambulance Performance Pipeline

A reproducible Python pipeline for analysing South Western Ambulance Service
Foundation Trust (SWASFT) performance against national benchmarks, using
NHS England's published ambulance data.

Built as part of **Project 7**, an MSc Business Analytics dissertation
(University of Bath), in partnership with **NHS England South West** and
**SWASFT** — June to September 2026.

---

## What this does

It ingests the raw NHS ambulance data files exactly as published and turns
them into clean, analysis-ready tables — handling the awkward bits (changing
methodologies, missing-value codes, mixed time formats) automatically and
transparently. A future analyst can clone this, drop in next month's data
release, and reproduce every figure without re-doing the cleaning by hand.

The analytical focus is **geographic inequality in response times** across
SWASFT's seven Integrated Care Board (ICB) areas — specifically the persistent
gap between the slowest area (Cornwall & Isles of Scilly) and the fastest
(Dorset), which holds across four years despite major operational change.

---

## The five datasets

| Dataset | What it is | Period | Loader |
|---|---|---|---|
| **AmbSYS** | Monthly systems indicators by trust (148 indicators, A0–A148) | Aug 2017 – present | `load_ambsys` |
| **AmbCO** | Quarterly clinical outcomes (cardiac, STEMI, stroke, sepsis, post-ROSC) | Jan 2012 – present | `load_ambco` |
| **Old AmbSYS** | Pre-ARP series (Cat A / Red 1 / Red 2 system) | Apr 2011 – Mar 2018 | `load_old_ambsys` |
| **C2 by ICB** | Category 2 response times at sub-trust ICB geography | 2023-24 – present | `load_c2_by_icb` |
| **Handover** | Hospital handover delays by trust | varies | `load_handover` |

All loaders return the same tidy schema, so they join cleanly:

```
date | trust_code | trust_name | indicator | value | era | is_swasft
```

---

## Structural breaks (read this before comparing across time)

NHS ambulance reporting has changed methodology several times. Comparing raw
values across these breaks is misleading, so the pipeline tags every row with
its reporting *era* and documents each break in code:

| Date | What changed |
|---|---|
| **Aug 2017** | Ambulance Response Programme (ARP) launched — new C1–C4 categories replace Cat A / Red 1 / Red 2. **Response times are not comparable across this break.** |
| **Oct 2019** | Minor revision to hear-and-treat / see-and-treat recording. |
| **Oct 2022** | Post-pandemic rebase; some trusts revised historical submissions. |
| **Oct 2023** | Handover delay clock definition changed. |
| **Dec 2025** | Specification update (Jan 2026 version) — indicators added/deprecated. |

Run `python -c "from swasft_pipeline import print_structural_breaks; print_structural_breaks()"`
for the full reference.

---

## Quick start

```bash
# 1. Clone and enter
git clone https://github.com/<your-username>/swasft-pipeline.git
cd swasft-pipeline

# 2. Install
pip install -r requirements.txt

# 3. Put the raw NHS files in data/raw/ (see naming below)

# 4. Load everything
python -c "from swasft_pipeline import load_all; ds = load_all('data/raw/'); print(ds['ambsys'].head())"
```

### Expected file names in `data/raw/`

The loaders auto-detect format, but `load_all()` looks for these names by
default (rename your downloads to match, or pass explicit paths):

```
data/raw/ambsys.csv
data/raw/ambco.csv
data/raw/old_ambsys.csv
data/raw/handover.csv
data/raw/c2_icb_2023-24.csv
data/raw/c2_icb_2024-25.csv
data/raw/c2_icb_2025-26.csv
data/raw/c2_icb_2026-27-ytd.csv
data/raw/indicator_list.xlsx
```

---

## Reproducing the figures

```bash
python charts/chart01_trends.py   # SWASFT vs England, Cat 1 & Cat 2, 2017–2026
```

Charts are written to `charts/` as 200 dpi PNGs.

---

## Key findings so far

- SWASFT sits **~19% above** the England average on Category 1 mean response
  and **~38% above** on Category 2 (May 2026).
- The SWASFT–England gap **opened up during and after COVID** — the two series
  tracked together through 2018–2020.
- Across SWASFT's seven ICBs, the rank order (Cornwall slowest → Dorset
  fastest) is **stable across all four years**, even though Cornwall roughly
  halved its mean Category 2 response time between 2024-25 and 2025-26. This
  stability points to **structural drivers** (geography, demand, resourcing)
  rather than performance variability — and is the analytical spine of the
  dissertation. *Statistical validation (Kendall's tau) is planned for Week 5.*

---

## Project structure

```
swasft-pipeline/
├── swasft_pipeline/        # the installable package
│   ├── __init__.py
│   └── parser.py           # all five dataset loaders + break handling
├── data/
│   ├── raw/                # raw NHS files (public AQI data)
│   ├── processed/          # cached tidy tables (gitignored)
│   └── internal/           # SWASFT internal data — NEVER committed
├── charts/                 # figure-generation scripts + PNG output
├── notebooks/              # exploratory analysis
├── outputs/                # briefing packs, exports
├── tests/                  # data-integrity checks
├── requirements.txt
└── README.md
```

---

## Data & licensing note

The AmbSYS, AmbCO, and ICB files are **public open data** published by NHS
England under the Open Government Licence. Any **SWASFT internal administrative
data** shared during the project is **not** public and must never be committed
to this repository — `.gitignore` is configured to exclude `data/internal/`
and similarly-named paths by default. Check before pushing if in doubt.

---

*Author: Rushabh Dave · MSc Business Analytics, University of Bath · 2026*
