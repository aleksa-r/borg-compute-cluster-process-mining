"""Cluster Process Explorer - run with:  streamlit run app/streamlit_app.py"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clusterpm import analyze, from_2011, from_2019, from_generic, load_sample  # noqa: E402
from clusterpm.plotting import plot_load, plot_outcomes, plot_wait_by_hour  # noqa: E402
from clusterpm.schema import TASK_EVENTS_2011_COLUMNS  # noqa: E402

st.set_page_config(page_title="Cluster Process Explorer", page_icon="🖥️", layout="wide")
st.title("🖥️ Cluster Process Explorer")
st.write(
    "See **how jobs flow through a compute cluster's scheduler**: from submission to running to "
    "finishing, failing, being killed or evicted. Explore a real sample of **Google's Borg trace** "
    "or upload your own scheduler log."
)


@st.cache_data(show_spinner=False)
def _sample():
    return load_sample()


@st.cache_data(show_spinner=False)
def _upload(data: bytes, kind: str, case: str = "", act: str = "", ts: str = ""):
    if kind == "Google 2011 task_events part":
        return from_2011(pd.read_csv(io.BytesIO(data), header=None, names=TASK_EVENTS_2011_COLUMNS))
    df = pd.read_csv(io.BytesIO(data))
    if kind == "Google 2019 instance_events export":
        return from_2019(df)
    return from_generic(df, case, act, ts)


@st.cache_data(show_spinner=False)
def _analyze(log: pd.DataFrame):
    return analyze(log)


with st.sidebar:
    st.header("Data")
    source = st.radio("Event log", ["Google Borg 2011 sample (bundled)", "Upload"])
    if source == "Upload":
        kind = st.selectbox("Format", ["Google 2011 task_events part", "Google 2019 instance_events export",
                                       "Generic: case / activity / timestamp"])
        up = st.file_uploader("CSV (or .csv.gz)", type=["csv", "gz"])
        if up is None:
            st.info("Upload a file to continue.")
            st.stop()
        raw = up.getvalue()
        if up.name.endswith(".gz"):
            import gzip

            raw = gzip.decompress(raw)
        if kind.startswith("Generic"):
            cols = list(pd.read_csv(io.BytesIO(raw), nrows=2).columns)
            case = st.selectbox("Case id column", cols)
            act = st.selectbox("Activity column", cols, index=min(1, len(cols) - 1))
            ts = st.selectbox("Timestamp column", cols, index=min(2, len(cols) - 1))
            log = _upload(raw, kind, case, act, ts)
        else:
            log = _upload(raw, kind)
    else:
        log = _sample()
        st.caption("3,000 random jobs (82,838 tasks, 316k events) from the first 28 hours of the "
                   "Google cluster-usage trace 2011 (CC-BY 4.0).")
    tiers = sorted(log["tier"].dropna().unique())
    chosen = st.multiselect("Priority tiers", tiers, default=tiers)
    min_share = st.slider("Hide process-map edges rarer than", 0.0, 0.05, 0.005, 0.001, format="%.3f")

log = log[log["tier"].isin(chosen)]
if log.empty:
    st.warning("No events for this selection.")
    st.stop()
with st.spinner("Mining the process..."):
    a = _analyze(log)
s = a.summary

k = st.columns(5)
k[0].metric("Tasks", f"{s['tasks']:,}")
k[1].metric("Finished", f"{s['finished']:.0%}")
k[2].metric("Killed", f"{s['killed']:.0%}")
k[3].metric("Evicted at least once", f"{s['evicted_at_least_once']:.1%}")
k[4].metric("Typical wait to start", f"{s['wait_p50_s']:.1f} s", help=f"p95: {s['wait_p95_s']:.0f} s")

t_map, t_var, t_sla, t_load = st.tabs(["🔀 Process map", "🧬 Variants", "⏱️ SLAs by priority", "📈 Cluster load"])
with t_map:
    st.write("Boxes are events, arrows show what happens next (count and median time between them).")
    st.graphviz_chart(a.dot(min_share), use_container_width=True)
with t_var:
    st.write("The most common paths a task takes through the scheduler.")
    st.dataframe(a.variants.style.format({"share": "{:.1%}", "cumulative_share": "{:.1%}"}),
                 use_container_width=True, hide_index=True)
with t_sla:
    st.pyplot(plot_outcomes(a.sla_by_tier), use_container_width=False)
    st.dataframe(a.sla_by_tier.round(3), use_container_width=True)
    st.pyplot(plot_wait_by_hour(a.sla_by_hour), use_container_width=True)
with t_load:
    st.pyplot(plot_load(a.load), use_container_width=True)
    st.caption("Counts refer to the tasks in this log (a sample of the cluster), replayed event by event.")

st.download_button("⬇️ Per-task lifecycles (CSV)", a.lifecycles.to_csv(index=False), "lifecycles.csv", "text/csv")
