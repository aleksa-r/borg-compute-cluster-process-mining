"""Charts for cluster event logs (matplotlib)."""

from __future__ import annotations

import pandas as pd

OUTCOME_COLORS = {"FINISH": "#a3be8c", "KILL": "#d08770", "FAIL": "#bf616a", "EVICT": "#ebcb8b",
                  "LOST": "#b48ead", "RUNNING": "#5e81ac", "PENDING": "#d8dee9"}


def plot_load(load: pd.DataFrame, ax=None, title: str = "Tasks pending vs running"):
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = plt.subplots(figsize=(11, 3.5))
    ax.fill_between(load.index, load["RUNNING"], color="#5e81ac", alpha=0.35, lw=0)
    ax.plot(load.index, load["RUNNING"], color="#5e81ac", lw=1.2, label="running")
    ax.plot(load.index, load["PENDING"], color="#d08770", lw=1.2, label="pending (backlog)")
    ax.set_ylabel("tasks")
    ax.legend(frameon=False, loc="upper left")
    ax.set_title(title, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(alpha=0.25)
    ax.figure.tight_layout()
    return ax.figure


def plot_outcomes(sla: pd.DataFrame, ax=None):
    """Stacked horizontal bars of task outcomes per priority tier."""
    import matplotlib.pyplot as plt

    shares = sla[[c for c in sla.columns if c.startswith("share_")]].rename(columns=lambda c: c[6:])
    shares = shares[[c for c in OUTCOME_COLORS if c in shares]]
    if ax is None:
        _, ax = plt.subplots(figsize=(8, 0.6 * len(shares) + 1.4))
    left = pd.Series(0.0, index=shares.index)
    for col in shares:
        ax.barh(shares.index, shares[col], left=left, color=OUTCOME_COLORS[col], label=col.lower())
        left += shares[col]
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_xlim(0, 1)
    ax.legend(ncol=len(shares.columns), frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.25))
    ax.set_title("How tasks end, by priority tier", loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.figure.tight_layout()
    return ax.figure


def plot_wait_by_hour(hourly: pd.DataFrame, ax=None):
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = plt.subplots(figsize=(11, 3.2))
    ax.plot(hourly.index, hourly["wait_p95_s"], marker="o", ms=3, color="#bf616a", label="p95 wait")
    ax.plot(hourly.index, hourly["wait_p50_s"], marker="o", ms=3, color="#5e81ac", label="median wait")
    ax.set_yscale("log")
    ax.set_ylabel("seconds (log)")
    ax.legend(frameon=False)
    ax.set_title("Scheduling delay by submission hour", loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(alpha=0.25)
    ax.figure.tight_layout()
    return ax.figure
