"""Process mining on a real sample of Google's Borg trace (offline).  Run:  python examples/demo.py

Writes a full report (tables, charts, process map) to demo_output/.
"""

import shutil
import subprocess
from pathlib import Path

from clusterpm import analyze, load_sample

log = load_sample()
a = analyze(log)
s = a.summary
print(f"{s['events']:,} events | {s['tasks']:,} tasks | {s['jobs']:,} jobs | {s['hours']:.1f} hours of trace")
print(f"finished {s['finished']:.1%} | killed {s['killed']:.1%} | "
      f"evicted at least once {s['evicted_at_least_once']:.1%}")
print(f"scheduling delay: median {s['wait_p50_s']:.1f} s, p95 {s['wait_p95_s']:.0f} s\n")

print("By priority tier")
cols = ["tasks", "wait_p50_s", "wait_p95_s", "run_p50_s", "evicted_at_least_once", "share_FINISH", "share_KILL"]
print(a.sla_by_tier[cols].round(3).to_string(), "\n")

print("Most common variants")
print(a.variants.head(6).to_string(index=False, formatters={"share": "{:.1%}".format,
                                                             "cumulative_share": "{:.1%}".format}))

out = Path("demo_output")
report = a.write_report(out)
if shutil.which("dot"):  # render the process map if Graphviz is installed
    subprocess.run(["dot", "-Tpng", "-Gdpi=110", str(out / "dfg.dot"), "-o", str(out / "dfg.png")], check=True)
print(f"\nReport written to {report}")
