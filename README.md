# 🖥️ clusterpm: process mining for cluster schedulers

[![CI](https://github.com/aleksa-r/borg-compute-cluster-process-mining/actions/workflows/ci.yml/badge.svg)](https://github.com/aleksa-r/borg-compute-cluster-process-mining/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://cluster-process-explorer.streamlit.app)

**How do jobs really move through a compute cluster?** `clusterpm` turns scheduler event
logs, such as Google's public **Borg traces**, into process maps, trace variants, SLA
tables per priority tier and cluster-load curves. It ships with a real sample of the
Google 2011 trace, so it works out of the box, and includes a web app for people who
don't want to write code.

**▶ Try it online, no installation: [cluster-process-explorer.streamlit.app](https://cluster-process-explorer.streamlit.app)**

![Web app](docs/app_screenshot.png)

## Quick start

```bash
git clone https://github.com/aleksa-r/borg-compute-cluster-process-mining.git
cd borg-compute-cluster-process-mining
pip install -e ".[app]"              # or: conda env create -f environment.yml
streamlit run app/streamlit_app.py   # web app
python examples/demo.py              # report on the bundled Borg sample -> demo_output/
```

### Python

```python
from clusterpm import analyze, load_sample

a = analyze(load_sample())          # or from_2011(...), from_2019(...), from_generic(...)
print(a.summary)                    # finished / killed / evicted shares, scheduling delay
print(a.sla_by_tier)                # p50/p95 wait & run time and outcomes per priority tier
print(a.variants.head())            # most common task paths
a.write_report("report/")           # CSVs, PNG charts, Graphviz process map, report.md
```

### Command line

```bash
clusterpm report                          # bundled sample
clusterpm report part-00000-of-00500.csv.gz --out report/
clusterpm download --parts 0-19           # 2011 task_events from Google's public bucket
clusterpm sql --jobs 20000                # BigQuery query for the 2019 trace
```

## What it computes

| output | meaning |
|---|---|
| **Process map** (directly-follows graph) | which event follows which, how often, and the median time in between |
| **Variants** | the most frequent complete task paths (e.g. `SUBMIT → SCHEDULE → FINISH`) |
| **Lifecycles** | per task: wait to start, run time, outcome, number of retries and evictions |
| **SLA by tier** | p50 / p95 wait and run times and outcome shares for free / middle / production priorities |
| **Cluster load** | pending vs running tasks over time, from a vectorised event replay |
| **Petri net** (optional) | Inductive-Miner model via `pm4py` (`pip install -e ".[pm4py]"`, AGPL) |

Event logs can come from the 2011 trace (`task_events`), a 2019 BigQuery export
(`instance_events`), or **any** CSV with case / activity / timestamp columns, e.g. Slurm,
Kubernetes or CI-pipeline logs.

> **Trace versions use different event codes.** In 2011, code 1 is `SCHEDULE` and 4 is
> `FINISH`. In 2019, code 1 is `QUEUE`, 3 is `SCHEDULE`, 4 is `EVICT` and 6 is `FINISH`.
> `clusterpm` keeps the version explicit (`from_2011` / `from_2019`). The earlier notebook
> in this repository applied the 2011 codes to 2019 data, so its conclusions were drawn
> from mislabelled events and have been withdrawn.

## Findings on the real Borg sample

The bundled sample has 3,000 jobs drawn at random from those submitted during the first
28 hours of the 2011 trace: 82,838 tasks and 315,892 events.

* **Most tasks take the happy path**: `SUBMIT → SCHEDULE → FINISH` covers 57.6 % of tasks;
  the top 6 variants cover 91 %.
* **Killing is common**: 31 % of tasks end killed (by users or because a parent job died),
  while only 0.5 % end in `FAIL`.
* **Low priority means being preempted, not waiting longer.** Free-tier tasks are evicted at
  least once **23 %** of the time, versus **0.2 %** for middle and **1.4 %** for production.
  Their scheduling delay is about the same (median ≈ 2.5 s, p95 ≈ 45 s). Evicted tasks are
  resubmitted immediately (median gap 0 s) after running a median 51 minutes.
* **Production tasks are long-running services**: 55 % were still running when the sample
  window ended.

The eviction gap holds on the full first 28 hours as well (all 20 parts, 7.2 M events,
976 k tasks: 28 % free vs 0.8 % middle vs 1.1 % production). Reproduce with
`python examples/full_trace.py 0-19`.

<p align="center"><img src="docs/dfg.png" width="70%"></p>
<p align="center"><img src="docs/outcomes.png" width="49%"> <img src="docs/load.png" width="49%"></p>

## Data

| dataset | used for | source / licence |
|---|---|---|
| `src/clusterpm/data/google_2011_task_events_sample.csv.gz` | demo, tests, web app | Sample of the [Google cluster-usage trace 2011](https://github.com/google/cluster-data/blob/master/ClusterData2011_2.md) `task_events` (parts 0–19), **CC-BY 4.0**, © Google LLC. 3,000 random jobs submitted inside the window. |
| 2011 trace, any parts | larger analyses | `clusterpm download` / `download_2011_parts()` from `gs://clusterdata-2011-2` |
| 2019 trace (8 cells) | larger analyses | BigQuery `google.com:google-cluster-data.clusterdata_2019_*`; `clusterpm sql` prints a ready query, and `from_2019()` reads the export. Needs a Google Cloud project. |

Please cite the trace authors when publishing results: Reiss, Wilkes & Hellerstein,
*Google cluster-usage traces: format + schema* (2011), and Tirmazi et al., *Borg: the Next
Generation* (EuroSys 2020).

## Project layout

```
src/clusterpm/
    schema.py    event codes for both trace versions, priority tiers, BigQuery SQL
    io.py        readers for 2011 / 2019 / generic logs, bundled sample, downloader
    metrics.py   task lifecycles, SLA tables, vectorised cluster-load replay
    mining.py    directly-follows graph, variants, DOT export, optional Petri nets
    report.py    one-call analyze() and Markdown/PNG report writer
    plotting.py  load, outcome and waiting-time charts
    cli.py       `clusterpm` command
app/streamlit_app.py   web app (process map, variants, SLAs, load)
examples/              demo.py (bundled sample), full_trace.py (download & analyse more parts)
tests/                 unit tests on hand-built logs with known answers + real-sample and app tests
```

## Development

```bash
pip install -e ".[dev]"
ruff check . && pytest
```

## License

Code: [MIT](LICENSE). The bundled trace sample stays under Google's CC-BY 4.0 licence.
