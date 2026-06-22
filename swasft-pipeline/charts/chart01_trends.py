"""
Chart 1: Long-run SWASFT vs England response time trends
Cat 1 and Cat 2 mean response, Aug 2017 - May 2026, COVID shaded.
Humanised palette: cream / sage / terracotta / ink.
"""
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.font_manager import FontProperties
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from swasft_pipeline import load_ambsys

# ── Palette ──────────────────────────────────────────────────────────
CREAM      = "#F4EFE6"
SAGE       = "#8A9A7B"
TERRACOTTA = "#C57B57"
INK        = "#2E2B28"
GREY       = "#B8B0A4"
COVID_BAND = "#D9CFC0"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Calibri", "DejaVu Sans"],
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": INK,
    "ytick.color": INK,
})

df = load_ambsys("data/raw/ambsys.csv", verbose=False)

def series(trust_flag, code):
    if trust_flag == "ENG":
        d = df[(df["trust_code"] == "ENG") & (df["indicator"] == code)]
    else:
        d = df[(df["is_swasft"]) & (df["indicator"] == code)]
    d = d[["date", "value"]].dropna().sort_values("date")
    d["minutes"] = d["value"] / 60.0
    return d

fig, axes = plt.subplots(2, 1, figsize=(11, 9), sharex=True)
fig.patch.set_facecolor(CREAM)

panels = [
    ("A25", "Category 1 — mean response time", 7, "7-min target"),
    ("A31", "Category 2 — mean response time", 18, "18-min target"),
]

covid_start = pd.Timestamp("2020-03-01")
covid_end   = pd.Timestamp("2022-02-01")

for ax, (code, title, target, target_lbl) in zip(axes, panels):
    ax.set_facecolor(CREAM)

    eng = series("ENG", code)
    swf = series("SWF", code)

    # Lines first so we can read true y-limits
    ax.plot(eng["date"], eng["minutes"], color=SAGE, lw=2.2, label="England", zorder=3)
    ax.plot(swf["date"], swf["minutes"], color=TERRACOTTA, lw=2.4, label="SWASFT", zorder=4)

    ymin, ymax = ax.get_ylim()

    # COVID shading
    ax.axvspan(covid_start, covid_end, color=COVID_BAND, alpha=0.55, zorder=0)
    ax.text(covid_start + (covid_end - covid_start) / 2, ymax * 0.97, "COVID-19",
            fontsize=8, color=INK, alpha=0.65, va="top", ha="center", style="italic")

    # Target line + label placed just inside the right edge, above the line
    ax.axhline(target, color=GREY, lw=1.0, ls=(0, (4, 3)), zorder=1)
    ax.text(eng["date"].max(), target + (ymax - ymin) * 0.02, target_lbl,
            fontsize=8, color=GREY, va="bottom", ha="right")

    ax.set_title(title, fontsize=13, loc="left", pad=10,
                 fontfamily="serif", fontstyle="italic", color=INK)
    ax.set_ylabel("Minutes", fontsize=10)
    ax.grid(True, axis="y", color=GREY, alpha=0.25, lw=0.6)
    for spine in ["top", "right"]:
        ax.spines[spine].set_visible(False)
    ax.legend(loc="upper left", frameon=False, fontsize=10)

axes[1].xaxis.set_major_locator(mdates.YearLocator())
axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
axes[1].set_xlabel("")

fig.suptitle("SWASFT vs England — ambulance response times, 2017–2026",
             fontsize=16, x=0.07, ha="left", y=0.97,
             fontfamily="serif", fontstyle="italic", color=INK)
fig.text(0.07, 0.925,
         "Monthly mean response time. SWASFT (terracotta) sits consistently above the England average (sage) at both priority levels.",
         fontsize=9.5, color=INK, alpha=0.75)
fig.text(0.07, 0.02,
         "Source: NHS England AmbSYS (A25, A31), Aug 2017–May 2026. Times shown in minutes; national operational standards marked.",
         fontsize=8, color=GREY)

plt.tight_layout(rect=[0.02, 0.04, 0.98, 0.91])
plt.savefig("charts/01_swasft_vs_england_trends.png", dpi=200, facecolor=CREAM)
print("Saved charts/01_swasft_vs_england_trends.png")

# Print a few headline numbers for the writeup
for code, title, *_ in panels:
    eng = series("ENG", code); swf = series("SWF", code)
    latest = swf["date"].max()
    e = eng[eng["date"]==latest]["minutes"].values
    s = swf[swf["date"]==latest]["minutes"].values
    if len(e) and len(s):
        print(f"{code} {title}: SWASFT {s[0]:.1f}m vs England {e[0]:.1f}m  (+{(s[0]/e[0]-1)*100:.0f}%)")
