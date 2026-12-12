"""Turning raw trace files into a tidy *event log*.

An event log has one row per event and the three columns process mining needs, plus
context:

=============  ==============================================================
``case_id``    one task / instance (``"<job>-<index>"``)
``activity``   event name (``SUBMIT``, ``SCHEDULE``, ``FINISH``, ...)
``timestamp``  ``datetime64`` (trace time is offset from a nominal start date)
``job_id``     parent job / collection
``priority``   numeric priority and ``tier`` (free / middle / production / ...)
``machine_id`` machine the event happened on (if any)
=============  ==============================================================
"""

from __future__ import annotations

from collections.abc import Iterable
from importlib import resources
from pathlib import Path

import numpy as np
import pandas as pd

from .schema import EVENT_CODES, TASK_EVENTS_2011_COLUMNS, priority_tier

#: Nominal trace start dates (the traces only publish offsets).
TRACE_START = {"2011": pd.Timestamp("2011-05-01"), "2019": pd.Timestamp("2019-05-01 07:00")}
#: Events before the trace window are stamped 0; real events start 600 s in.
START_OFFSET_US = 600_000_000

GCS_2011 = "https://storage.googleapis.com/clusterdata-2011-2/task_events/part-{:05d}-of-00500.csv.gz"


def _finish(df: pd.DataFrame, version: str) -> pd.DataFrame:
    codes = EVENT_CODES[version]
    t = pd.to_numeric(df["time"], errors="coerce")
    out = pd.DataFrame({
        "case_id": df["job_id"].astype("int64").astype(str) + "-" + df["task_index"].astype("int64").astype(str),
        "activity": df["event_type"].astype(int).map(codes).fillna("OTHER"),
        "timestamp": TRACE_START[version] + pd.to_timedelta(t, unit="us"),
        "job_id": df["job_id"].astype("int64"),
        "priority": df["priority"].astype("int64"),
        "machine_id": pd.to_numeric(df.get("machine_id"), errors="coerce"),
    })
    for extra in ("cpu_request", "memory_request", "scheduling_class"):
        if extra in df:
            out[extra] = pd.to_numeric(df[extra], errors="coerce")
    out["tier"] = out["priority"].map(lambda p: priority_tier(p, version))
    # very large sentinel times mark events after the trace window; drop them
    out = out[t.between(0, 2**62)]
    out = out.sort_values(["timestamp", "case_id"], kind="mergesort").reset_index(drop=True)
    out.attrs["version"] = version
    return out


def from_2011(raw: pd.DataFrame) -> pd.DataFrame:
    """Event log from 2011 ``task_events`` rows (raw columns or :data:`TASK_EVENTS_2011_COLUMNS`)."""
    df = raw.copy()
    if list(df.columns[:3]) == [0, 1, 2]:  # header-less raw file
        df.columns = TASK_EVENTS_2011_COLUMNS[: df.shape[1]]
    df = df.rename(columns={"cpu_req": "cpu_request", "mem_req": "memory_request", "sched_class": "scheduling_class"})
    return _finish(df, "2011")


def from_2019(raw: pd.DataFrame) -> pd.DataFrame:
    """Event log from a 2019 ``instance_events`` export (e.g. :data:`BIGQUERY_2019_SQL`).

    Accepts the BigQuery column names (``type``, ``collection_id``, ``instance_index``) or the
    names used by the original notebook (``event_type``, ``time_us``).
    """
    df = raw.rename(columns={"type": "event_type", "collection_id": "job_id", "instance_index": "task_index",
                             "time_us": "time"})
    return _finish(df, "2019")


def from_generic(raw: pd.DataFrame, case: str, activity: str, timestamp: str) -> pd.DataFrame:
    """Event log from any table with case / activity / timestamp columns."""
    out = pd.DataFrame({
        "case_id": raw[case].astype(str),
        "activity": raw[activity].astype(str),
        "timestamp": pd.to_datetime(raw[timestamp]),
    })
    for c in ("job_id", "priority", "tier", "machine_id"):
        out[c] = raw[c].to_numpy() if c in raw else (np.nan if c != "tier" else "all")
    out["job_id"] = out["job_id"].fillna(out["case_id"])
    return out.sort_values(["timestamp", "case_id"], kind="mergesort").reset_index(drop=True)


def load_sample() -> pd.DataFrame:
    """Bundled real sample: 3,000 jobs (82,838 tasks, ~316k events) from the first 28 hours
    of Google's 2011 Borg trace (CC-BY 4.0). Jobs were drawn at random among those submitted
    inside the window, so their lifecycles are observed from the start."""
    with resources.files("clusterpm.data").joinpath("google_2011_task_events_sample.csv.gz").open("rb") as f:
        return from_2011(pd.read_csv(f, compression="gzip"))


def read_2011_parts(paths: Iterable[str | Path]) -> pd.DataFrame:
    """Read 2011 ``task_events/part-*.csv.gz`` files (local paths or URLs)."""
    frames = [pd.read_csv(p, header=None, names=TASK_EVENTS_2011_COLUMNS) for p in paths]
    return from_2011(pd.concat(frames, ignore_index=True))


def download_2011_parts(parts: Iterable[int], dest: str | Path = "data/clusterdata-2011") -> list[Path]:
    """Download 2011 ``task_events`` parts (~4 MB each) from Google's public bucket."""
    import urllib.request

    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    paths = []
    for k in parts:
        p = dest / f"part-{k:05d}-of-00500.csv.gz"
        if not p.exists():
            urllib.request.urlretrieve(GCS_2011.format(k), p)
        paths.append(p)
    return paths


def read_any(path: str | Path, version: str | None = None) -> pd.DataFrame:
    """Read a CSV and guess its format (2011 raw parts, 2019 export, or a generic event log)."""
    path = Path(path)
    head = pd.read_csv(path, nrows=5, header=None)
    if version == "2011" or (version is None and head.shape[1] == 13 and pd.api.types.is_numeric_dtype(head[0])):
        return read_2011_parts([path])
    df = pd.read_csv(path)
    cols = set(df.columns)
    if version == "2019" or {"collection_id", "instance_index"} <= cols:
        return from_2019(df)
    if {"job_id", "task_index", "event_type"} <= cols:
        return from_2011(df)
    if {"case_id", "activity", "timestamp"} <= cols:
        return from_generic(df, "case_id", "activity", "timestamp")
    raise ValueError("unrecognised format: expected 2011 task_events, a 2019 instance_events export, "
                     "or columns case_id / activity / timestamp")
