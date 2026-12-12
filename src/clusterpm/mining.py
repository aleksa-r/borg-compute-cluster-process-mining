"""Process discovery: directly-follows graphs, trace variants and (optionally) Petri nets.

The directly-follows graph (DFG) is computed with plain pandas: for every pair of
consecutive events ``a -> b`` of the same case we count how often it happens and how long
it takes. It renders to Graphviz DOT text, which the web app displays without needing the
Graphviz binaries. Petri-net discovery with the Inductive Miner is available through the
optional ``pm4py`` dependency (``pip install 'clusterpm[pm4py]'``; note pm4py is AGPL).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

START, END = "▶ start", "■ end"


def _ordered(log: pd.DataFrame) -> pd.DataFrame:
    return log[["case_id", "activity", "timestamp"]].sort_values(["case_id", "timestamp"], kind="mergesort")


def dfg(log: pd.DataFrame, include_start_end: bool = True) -> pd.DataFrame:
    """Directly-follows relations with frequency and median transition time (seconds)."""
    ev = _ordered(log)
    nxt = ev.groupby("case_id")[["activity", "timestamp"]].shift(-1)
    pairs = pd.DataFrame({"source": ev["activity"], "target": nxt["activity"],
                          "dt": (nxt["timestamp"] - ev["timestamp"]).dt.total_seconds()}).dropna(subset=["target"])
    out = pairs.groupby(["source", "target"]).agg(count=("dt", "size"), median_s=("dt", "median")).reset_index()
    if include_start_end:
        g = ev.groupby("case_id")["activity"]
        starts = g.first().value_counts().rename_axis("target").reset_index(name="count").assign(source=START)
        ends = g.last().value_counts().rename_axis("source").reset_index(name="count").assign(target=END)
        out = pd.concat([out, starts, ends], ignore_index=True)
    return out.sort_values("count", ascending=False).reset_index(drop=True)


def variants(log: pd.DataFrame, top: int = 15, collapse_repeats: bool = True) -> pd.DataFrame:
    """Most frequent traces (sequence of activities per case).

    With ``collapse_repeats`` consecutive duplicates (``UPDATE_RUNNING`` x 5) count once.
    """
    ev = _ordered(log)
    if collapse_repeats:
        same = ev["activity"].eq(ev.groupby("case_id")["activity"].shift())
        ev = ev[~same]
    seq = ev.groupby("case_id")["activity"].agg(" → ".join)
    vc = seq.value_counts()
    out = vc.head(top).rename_axis("variant").reset_index(name="cases")
    out["share"] = out["cases"] / vc.sum()
    out["cumulative_share"] = out["share"].cumsum()
    return out


def _fmt_dur(s: float) -> str:
    if not np.isfinite(s):
        return ""
    for unit, sec in (("d", 86400), ("h", 3600), ("min", 60)):
        if s >= sec:
            return f"{s / sec:.1f} {unit}"
    return f"{s:.0f} s"


def dfg_to_dot(edges: pd.DataFrame, min_share: float = 0.005, title: str = "") -> str:
    """Graphviz DOT of a DFG. Edges below ``min_share`` of all transitions are hidden."""
    total = edges["count"].sum()
    e = edges[edges["count"] >= min_share * total]
    nodes = pd.unique(e[["source", "target"]].to_numpy().ravel())
    freq = edges.groupby("target")["count"].sum()
    maxc = e["count"].max() if len(e) else 1
    colors = {"FINISH": "#a3be8c", "FAIL": "#bf616a", "KILL": "#d08770", "EVICT": "#ebcb8b", "LOST": "#b48ead"}
    lines = ["digraph DFG {", '  rankdir=LR; bgcolor="transparent";',
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, fillcolor="#e5e9f0"];',
             '  edge [fontname="Helvetica", fontsize=9, color="#4c566a"];']
    if title:
        lines.append(f'  label="{title}"; labelloc=t; fontname="Helvetica";')
    for n in nodes:
        if n in (START, END):
            lines.append(f'  "{n}" [shape=circle, label="{n[0]}", fillcolor="#4c566a", fontcolor=white, width=0.4];')
        else:
            c = colors.get(n, "#e5e9f0")
            lines.append(f'  "{n}" [label="{n}\\n{int(freq.get(n, 0)):,}", fillcolor="{c}"];')
    for _, r in e.iterrows():
        w = 0.6 + 5 * r["count"] / maxc
        dur = _fmt_dur(r.get("median_s", np.nan)) if pd.notna(r.get("median_s", np.nan)) else ""
        label = f"{int(r['count']):,}" + (f"\\n{dur}" if dur else "")
        lines.append(f'  "{r["source"]}" -> "{r["target"]}" [label="{label}", penwidth={w:.2f}];')
    lines.append("}")
    return "\n".join(lines)


def petri_net(log: pd.DataFrame, max_cases: int = 5000, seed: int = 0):
    """Inductive-Miner Petri net ``(net, initial_marking, final_marking)`` via pm4py (optional)."""
    try:
        import pm4py
    except ImportError as e:  # pragma: no cover - optional dependency
        raise ImportError("Petri nets need pm4py: pip install 'clusterpm[pm4py]'") from e
    cases = log["case_id"].drop_duplicates()
    if len(cases) > max_cases:
        cases = cases.sample(max_cases, random_state=seed)
    sub = log[log["case_id"].isin(cases)]
    df = pm4py.format_dataframe(sub, case_id="case_id", activity_key="activity", timestamp_key="timestamp")
    return pm4py.discover_petri_net_inductive(df)
