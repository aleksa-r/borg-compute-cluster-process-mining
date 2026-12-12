"""Command line interface.

    clusterpm report                       # bundled real sample -> report/
    clusterpm report events.csv --out out/ # 2011 part file, 2019 export or generic log
    clusterpm download --parts 0-9         # fetch 2011 task_events parts from Google
    clusterpm sql --jobs 20000             # print the BigQuery query for the 2019 trace
"""

from __future__ import annotations

import argparse

from .io import download_2011_parts, load_sample, read_2011_parts, read_any
from .report import analyze
from .schema import BIGQUERY_2019_SQL


def _parts(spec: str) -> list[int]:
    out: list[int] = []
    for chunk in spec.split(","):
        a, _, b = chunk.partition("-")
        out.extend(range(int(a), int(b or a) + 1))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="clusterpm", description="Process mining for cluster scheduler traces.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report", help="analyse an event log and write a report folder")
    r.add_argument("files", nargs="*", help="input CSV(s); default: bundled 2011 sample")
    r.add_argument("--version", choices=["2011", "2019"], help="force the trace version")
    r.add_argument("--out", default="report")
    d = sub.add_parser("download", help="download 2011 task_events parts (~4 MB each)")
    d.add_argument("--parts", default="0-4", help="e.g. 0-9 or 0,5,10")
    d.add_argument("--dest", default="data/clusterdata-2011")
    q = sub.add_parser("sql", help="print the BigQuery SQL for sampling the 2019 trace")
    q.add_argument("--jobs", type=int, default=20000)
    args = p.parse_args(argv)

    if args.cmd == "sql":
        print(BIGQUERY_2019_SQL.format(n_jobs=args.jobs))
        return 0
    if args.cmd == "download":
        for path in download_2011_parts(_parts(args.parts), args.dest):
            print(path)
        return 0

    if not args.files:
        log = load_sample()
    elif len(args.files) > 1:
        log = read_2011_parts(args.files)
    else:
        log = read_any(args.files[0], args.version)
    a = analyze(log)
    s = a.summary
    print(f"{s['events']:,} events, {s['tasks']:,} tasks, {s['jobs']:,} jobs over {s['hours']:.1f} h")
    print(a.sla_by_tier.round(3).to_string())
    print(f"\nreport written to {a.write_report(args.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
