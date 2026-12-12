"""Lifecycle metrics per task, SLA tables and cluster load over time."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .schema import STATE_AFTER, TERMINAL, TIER_ORDER


def lifecycles(log: pd.DataFrame) -> pd.DataFrame:
    """One row per task: waiting time, run time, outcome and how often it was retried.

    * ``wait_s``: first ``SUBMIT`` -> first ``SCHEDULE``
    * ``run_s``: first ``SCHEDULE`` -> first terminal event after it
    * ``outcome``: last terminal event observed (``FINISH``, ``KILL``, ``FAIL``, ``EVICT``,
      ``LOST``), or ``RUNNING`` / ``PENDING`` if the task was still alive at the end of the data
    * ``schedules`` / ``evictions`` / ``failures``: counts of those events (retries show up
      as several schedules)
    """
    ev = log[["case_id", "activity", "timestamp"]]
    g = ev.groupby("case_id", sort=False)
    first = ev.pivot_table(index="case_id", columns="activity", values="timestamp", aggfunc="min")
    counts = ev.pivot_table(index="case_id", columns="activity", values="timestamp", aggfunc="size").fillna(0)

    out = pd.DataFrame(index=first.index)
    sub = first.get("SUBMIT")
    sched = first.get("SCHEDULE")
    out["submitted"] = sub
    out["wait_s"] = (sched - sub).dt.total_seconds() if sub is not None and sched is not None else np.nan

    term = ev[ev["activity"].isin(TERMINAL)]
    if sched is not None and len(term):
        t = term.join(sched.rename("sched"), on="case_id")
        t = t[t["timestamp"] >= t["sched"]]
        first_end = t.groupby("case_id")["timestamp"].min()
        out["run_s"] = (first_end - sched).dt.total_seconds()
    else:
        out["run_s"] = np.nan

    last_term = term.groupby("case_id")["activity"].last()
    last_act = g["activity"].last()
    alive = last_act.map(lambda a: "RUNNING" if a in ("SCHEDULE", "UPDATE_RUNNING") else "PENDING")
    out["outcome"] = last_term.reindex(out.index)
    still = ~last_act.reindex(out.index).isin(TERMINAL)
    out.loc[still, "outcome"] = alive.reindex(out.index)[still]

    for col, act in (("schedules", "SCHEDULE"), ("evictions", "EVICT"), ("failures", "FAIL")):
        out[col] = counts[act].astype(int) if act in counts else 0
    meta = log.groupby("case_id", sort=False)[["job_id", "priority", "tier"]].first()
    return out.join(meta).reset_index()


def _pct(q):
    def f(s):
        s = s.dropna()
        return float(np.percentile(s, q)) if len(s) else np.nan

    f.__name__ = f"p{q}"
    return f


def sla_by_tier(life: pd.DataFrame) -> pd.DataFrame:
    """Waiting / running time percentiles and outcome shares per priority tier."""
    g = life.groupby("tier")
    out = pd.DataFrame({
        "tasks": g.size(),
        "wait_p50_s": g["wait_s"].agg(_pct(50)),
        "wait_p95_s": g["wait_s"].agg(_pct(95)),
        "run_p50_s": g["run_s"].agg(_pct(50)),
        "run_p95_s": g["run_s"].agg(_pct(95)),
        "evicted_at_least_once": g["evictions"].agg(lambda s: (s > 0).mean()),
    })
    shares = pd.crosstab(life["tier"], life["outcome"], normalize="index")
    out = out.join(shares.add_prefix("share_"))
    order = [t for t in TIER_ORDER if t in out.index] + [t for t in out.index if t not in TIER_ORDER]
    return out.loc[order]


def sla_by_hour(life: pd.DataFrame) -> pd.DataFrame:
    """Hourly p50/p95 waiting time and number of submitted tasks."""
    d = life.dropna(subset=["submitted"]).copy()
    d["hour"] = d["submitted"].dt.floor("h")
    g = d.groupby("hour")
    return pd.DataFrame({"submitted": g.size(), "wait_p50_s": g["wait_s"].agg(_pct(50)),
                         "wait_p95_s": g["wait_s"].agg(_pct(95))})


def cluster_load(log: pd.DataFrame, freq: str = "5min") -> pd.DataFrame:
    """Number of PENDING and RUNNING tasks over time (event replay, fully vectorised).

    Each event moves its task into a state (:data:`clusterpm.schema.STATE_AFTER`); the change
    in every state count is +1 for the new state and -1 for the previous one.
    """
    ev = log[["case_id", "activity", "timestamp"]].sort_values(["case_id", "timestamp"], kind="mergesort")
    new = ev["activity"].map(STATE_AFTER).fillna("UNCHANGED")
    # carry the last real state forward for events that don't change state
    new = new.where(new != "UNCHANGED").groupby(ev["case_id"]).ffill().fillna("NONE")
    prev = new.groupby(ev["case_id"]).shift(1).fillna("NONE")
    rows = []
    for state in ("PENDING", "RUNNING"):
        delta = (new == state).astype(int) - (prev == state).astype(int)
        rows.append(pd.Series(delta.to_numpy(), index=ev["timestamp"].to_numpy(), name=state))
    d = pd.concat(rows, axis=1).groupby(level=0).sum().cumsum()
    return d.resample(freq).last().ffill().fillna(0).astype(int)
