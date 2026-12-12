import importlib.util

import pandas as pd
import pytest

from clusterpm import (
    EVENTS_2011,
    EVENTS_2019,
    analyze,
    cluster_load,
    dfg,
    dfg_to_dot,
    from_2011,
    from_2019,
    from_generic,
    lifecycles,
    load_sample,
    priority_tier,
    variants,
)
from clusterpm.cli import main


def raw_2011(rows):
    """rows: (time_s, job, task, event_code, priority)"""
    return pd.DataFrame([{"time": int(t * 1e6), "job_id": j, "task_index": k, "machine_id": 1,
                          "event_type": e, "priority": p} for t, j, k, e, p in rows])


@pytest.fixture
def toy():
    return from_2011(raw_2011([
        (1000, 1, 0, 0, 0), (1010, 1, 0, 1, 0), (1100, 1, 0, 2, 0),   # submit, schedule, evict
        (1100, 1, 0, 0, 0), (1200, 1, 0, 1, 0), (1300, 1, 0, 4, 0),   # resubmit, schedule, finish
        (1000, 2, 0, 0, 9), (1002, 2, 0, 1, 9),                       # production task still running
        (1050, 3, 0, 0, 5),                                           # middle task still pending
    ]))


def test_event_codes_differ_between_versions():
    assert EVENTS_2011[1] == "SCHEDULE" and EVENTS_2019[1] == "QUEUE"
    assert EVENTS_2011[4] == "FINISH" and EVENTS_2019[4] == "EVICT"
    raw = pd.DataFrame({"time": [0, 1], "type": [3, 6], "collection_id": [7, 7], "instance_index": [0, 0],
                        "priority": [200, 200], "machine_id": [1, 1]})
    assert from_2019(raw)["activity"].tolist() == ["SCHEDULE", "FINISH"]


def test_priority_tiers():
    assert [priority_tier(p, "2011") for p in (0, 2, 8, 9, 11)] == ["free", "middle", "middle", "production",
                                                                      "production"]
    assert [priority_tier(p, "2019") for p in (25, 110, 117, 200, 400)] == [
        "free", "best-effort batch", "mid", "production", "monitoring"]


def test_lifecycles(toy):
    life = lifecycles(toy).set_index("case_id")
    assert life.loc["1-0", "wait_s"] == pytest.approx(10)
    assert life.loc["1-0", "run_s"] == pytest.approx(90)  # until the eviction
    assert life.loc["1-0", "outcome"] == "FINISH"
    assert life.loc["1-0", "schedules"] == 2 and life.loc["1-0", "evictions"] == 1
    assert life.loc["2-0", "outcome"] == "RUNNING"
    assert life.loc["3-0", "outcome"] == "PENDING"
    assert life.loc["2-0", "tier"] == "production"


def test_cluster_load_replay(toy):
    load = cluster_load(toy, freq="10s")
    at = load.asof(pd.Timestamp("2011-05-01") + pd.Timedelta(seconds=1060))
    assert at["RUNNING"] == 2 and at["PENDING"] == 1  # tasks 1 & 2 running, task 3 pending
    end = load.iloc[-1]
    assert end["RUNNING"] == 1 and end["PENDING"] == 1


def test_dfg_and_variants(toy):
    e = dfg(toy).set_index(["source", "target"])
    assert e.loc[("SUBMIT", "SCHEDULE"), "count"] == 3
    assert e.loc[("EVICT", "SUBMIT"), "count"] == 1
    v = variants(toy)
    assert v["cases"].sum() == 3 and v["share"].sum() == pytest.approx(1)
    dot = dfg_to_dot(dfg(toy), min_share=0)
    assert dot.startswith("digraph") and '"SUBMIT" -> "SCHEDULE"' in dot


def test_generic_log():
    raw = pd.DataFrame({"case": ["a", "a", "b"], "act": ["x", "y", "x"],
                        "ts": ["2024-01-01 10:00", "2024-01-01 10:05", "2024-01-01 11:00"]})
    log = from_generic(raw, "case", "act", "ts")
    assert dfg(log, include_start_end=False).iloc[0][["source", "target"]].tolist() == ["x", "y"]


def test_bundled_sample_is_real_and_consistent():
    log = load_sample()
    assert log["case_id"].nunique() > 80_000 and log["job_id"].nunique() == 3000
    assert set(log["activity"]) <= set(EVENTS_2011.values())
    a = analyze(log)
    assert 0.5 < a.summary["finished"] < 0.75
    # documented finding: free-tier tasks are evicted far more often than others
    ev = a.sla_by_tier["evicted_at_least_once"]
    assert ev["free"] > 10 * ev["middle"]


@pytest.mark.skipif(importlib.util.find_spec("pm4py") is None, reason="pm4py not installed")
def test_petri_net(toy):
    from clusterpm import petri_net

    net, im, fm = petri_net(toy)
    assert len(net.transitions) > 0


def test_cli(tmp_path, capsys):
    assert main(["report", "--out", str(tmp_path / "r")]) == 0
    assert (tmp_path / "r" / "report.md").exists() and (tmp_path / "r" / "dfg.dot").exists()
    assert main(["sql", "--jobs", "10"]) == 0
    assert "LIMIT 10" in capsys.readouterr().out
