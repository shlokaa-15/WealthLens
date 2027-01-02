"""Draws the four dashboard charts as one PNG picture, returned as Base64 text."""

import base64
from io import BytesIO
import textwrap

import matplotlib

# A web server has no screen. Agg draws to an image and never opens a window.
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LAKH = 100000

# Each quantity keeps the same colour in every chart.
NOMINAL_COLOR = "#257de0"
INVESTED_COLOR = "#f47230"
REAL_COLOR = "#00b894"
TEXT_COLOR = "#666666"
GRID_COLOR = "#e7e7e7"


def _in_lakh(yearly, field):
    """Return one field for every year, in lakh rupees."""
    return [row[field] / LAKH for row in yearly]


def _style(ax, title, xlabel, ylabel):
    """Give a chart its title, axis names and a light look."""
    ax.set_title(title, loc="left", fontweight="bold")
    ax.set_xlabel(xlabel, color=TEXT_COLOR)
    ax.set_ylabel(ylabel, color=TEXT_COLOR)
    ax.tick_params(colors=TEXT_COLOR)
    ax.spines[["top", "right"]].set_visible(False)


def _draw_growth(ax, yearly):
    """Likely range and median of the corpus, against the money invested."""
    years = [row["year"] for row in yearly]
    ax.fill_between(years, _in_lakh(yearly, "p10"), _in_lakh(yearly, "p90"),
                    color=NOMINAL_COLOR, alpha=0.15, linewidth=0,
                    label="Likely range (p10 to p90)")
    ax.plot(years, _in_lakh(yearly, "nominal_median"), color=NOMINAL_COLOR,
            linewidth=2, label="Median corpus")
    ax.plot(years, _in_lakh(yearly, "invested"), color=INVESTED_COLOR,
            linewidth=2, label="Invested")
    ax.grid(color=GRID_COLOR)
    ax.legend(frameon=False, loc="upper left")
    _style(ax, "How the money may grow", "Year", "₹ lakh")


def _draw_inflation(ax, yearly):
    """Median corpus before and after removing inflation."""
    years = [row["year"] for row in yearly]
    ax.plot(years, _in_lakh(yearly, "nominal_median"), color=NOMINAL_COLOR,
            linewidth=2, label="Median corpus")
    ax.plot(years, _in_lakh(yearly, "real_median"), color=REAL_COLOR,
            linewidth=2, label="In today's money")
    ax.grid(color=GRID_COLOR)
    ax.legend(frameon=False, loc="upper left")
    _style(ax, "What inflation takes away", "Year", "₹ lakh")


def _draw_final_corpus(ax, result):
    """Histogram of where every path ended, with three marker lines."""
    # Each row is a path and each column a month, so [:, -1] is the last month.
    final_corpus = result["paths"][:, -1] / LAKH
    ax.hist(final_corpus, bins=30, color=NOMINAL_COLOR, edgecolor="white")

    # (name, result key, label height). Heights differ so labels do not overlap.
    markers = [("p10", "p10_corpus", 1.00),
               ("Median", "nominal_median", 0.93),
               ("p90", "p90_corpus", 0.86)]
    for name, key, height in markers:
        value = result[key] / LAKH
        # Each line stops at its own label, so it never crosses a higher one.
        ax.axvline(value, ymax=height, color=TEXT_COLOR, linestyle="--",
                   linewidth=1.5)
        # This transform means x is in lakh, and y is 0 (bottom) to 1 (top).
        ax.text(value, height, f"  {name}: {value:,.1f}", va="top",
                transform=ax.get_xaxis_transform())
    ax.margins(y=0.3)  # Empty space above the bars for the labels.
    _style(ax, "Where the simulated paths end", "Final corpus (₹ lakh)",
           "Number of paths")


def _draw_allocation(ax, allocations):
    """One bar per fund, showing its share of the SIP."""
    # Wrap long fund names onto two lines so they never crowd the neighbour chart.
    names = [textwrap.fill(scheme.name, width=16) for scheme, _ in allocations]
    percentages = [fraction * 100 for _, fraction in allocations]
    bars = ax.barh(names, percentages, height=0.5, color=NOMINAL_COLOR)
    ax.bar_label(bars, fmt="%.1f%%", padding=4)
    ax.set_xlim(0, 115)  # Room for the label of a 100% bar.
    ax.set_xticks([0, 25, 50, 75, 100])
    # Keep space for 4 rows, so one fund is not a huge bar. First fund on top.
    ax.set_ylim(max(len(names), 4) - 0.5, -0.5)
    _style(ax, "Where each SIP goes", "Share of SIP (%)", "")


def render_dashboard(result, allocations):
    """Draw the 2x2 figure and return it as a Base64 PNG string."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.35, h_pad=0.25, wspace=0.12, hspace=0.12)
    try:
        _draw_growth(axes[0, 0], result["yearly"])
        _draw_inflation(axes[0, 1], result["yearly"])
        _draw_final_corpus(axes[1, 0], result)
        _draw_allocation(axes[1, 1], allocations)

        buffer = BytesIO()  # A file kept in memory, so nothing is saved to disk.
        fig.savefig(buffer, format="png", dpi=100)
    finally:
        # Close even after an error, or open figures would fill up the memory.
        plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("ascii")
