"""Analyse many parts of the 2011 trace instead of the bundled sample (needs internet).

    python examples/full_trace.py 0-19      # first ~28 hours of the cell, ~80 MB download

Each part is ~4 MB of gzipped CSV from Google's public bucket ``clusterdata-2011-2``.
"""

import sys

from clusterpm import analyze, download_2011_parts, read_2011_parts
from clusterpm.cli import _parts

spec = sys.argv[1] if len(sys.argv) > 1 else "0-4"
paths = download_2011_parts(_parts(spec))
log = read_2011_parts(paths)
a = analyze(log, load_freq="10min")
print(a.summary)
print(a.sla_by_tier.round(3).to_string())
a.write_report(f"report_parts_{spec}")
