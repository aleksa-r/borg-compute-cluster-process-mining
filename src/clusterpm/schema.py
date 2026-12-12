"""Google cluster-trace schemas, event codes and priority tiers.

The two public Borg traces use **different event codes**. Mixing them up silently relabels
events (in the 2019 trace code 1 is ``QUEUE``, not ``SCHEDULE``, and code 4 is ``EVICT``,
not ``FINISH``), so the trace version is always explicit here.

* 2011 trace (``clusterdata-2011-2``, one cell, 29 days): see *Google cluster-usage traces:
  format + schema* (Reiss, Wilkes, Hellerstein, 2011).
* 2019 trace (``clusterdata_2019_[a-h]``, eight cells, BigQuery): see
  ``clusterdata_trace_format_v3.proto`` in https://github.com/google/cluster-data.
"""

from __future__ import annotations

EVENTS_2011 = {
    0: "SUBMIT", 1: "SCHEDULE", 2: "EVICT", 3: "FAIL", 4: "FINISH",
    5: "KILL", 6: "LOST", 7: "UPDATE_PENDING", 8: "UPDATE_RUNNING",
}

EVENTS_2019 = {
    0: "SUBMIT", 1: "QUEUE", 2: "ENABLE", 3: "SCHEDULE", 4: "EVICT", 5: "FAIL",
    6: "FINISH", 7: "KILL", 8: "LOST", 9: "UPDATE_PENDING", 10: "UPDATE_RUNNING",
}

EVENT_CODES = {"2011": EVENTS_2011, "2019": EVENTS_2019}

#: Events that end an instance's current attempt (it may be resubmitted afterwards).
TERMINAL = ("EVICT", "FAIL", "FINISH", "KILL", "LOST")

#: Lifecycle state *after* each event, used to replay cluster load over time.
STATE_AFTER = {
    "SUBMIT": "PENDING", "QUEUE": "PENDING", "ENABLE": "PENDING", "UPDATE_PENDING": "PENDING",
    "SCHEDULE": "RUNNING", "UPDATE_RUNNING": "RUNNING",
    "EVICT": "DEAD", "FAIL": "DEAD", "FINISH": "DEAD", "KILL": "DEAD", "LOST": "DEAD",
}


def priority_tier(priority, version: str = "2011") -> str:
    """Map a numeric priority to the tiers described in the trace documentation.

    2011: 0-1 *free*, 2-8 *middle*, 9-11 *production* (with 11 = monitoring).
    2019: <=99 *free*, 100-115 *best-effort batch*, 116-119 *mid*, 120-359 *production*,
    >=360 *monitoring*.
    """
    p = int(priority)
    if version == "2011":
        return "free" if p <= 1 else ("production" if p >= 9 else "middle")
    if p <= 99:
        return "free"
    if p <= 115:
        return "best-effort batch"
    if p <= 119:
        return "mid"
    if p <= 359:
        return "production"
    return "monitoring"


TIER_ORDER = ["free", "best-effort batch", "middle", "mid", "production", "monitoring"]

#: Raw column layout of the 2011 ``task_events`` CSV files (no header row).
TASK_EVENTS_2011_COLUMNS = [
    "time", "missing_info", "job_id", "task_index", "machine_id", "event_type", "user",
    "scheduling_class", "priority", "cpu_request", "memory_request", "disk_request",
    "different_machines",
]

#: BigQuery SQL for a deterministic sample of the 2019 trace (cell ``a``), with the
#: columns :func:`clusterpm.io.from_2019` expects. Instance events only (``collection_type = 0``
#: = jobs). Running it requires a Google Cloud project with BigQuery enabled.
BIGQUERY_2019_SQL = """
WITH sampled_jobs AS (
  SELECT collection_id
  FROM `google.com:google-cluster-data.clusterdata_2019_a.instance_events`
  WHERE collection_type = 0
  GROUP BY collection_id
  ORDER BY FARM_FINGERPRINT(CAST(collection_id AS STRING))
  LIMIT {n_jobs}
)
SELECT ie.time, ie.type, ie.collection_id, ie.instance_index, ie.machine_id, ie.priority,
       ie.scheduling_class
FROM `google.com:google-cluster-data.clusterdata_2019_a.instance_events` AS ie
JOIN sampled_jobs USING (collection_id)
WHERE ie.collection_type = 0
"""
