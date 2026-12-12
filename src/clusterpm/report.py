"""One-call analysis that bundles every table and figure, plus a Markdown report writer."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .metrics import cluster_load, lifecycles, sla_by_hour, sla_by_tier
from .mining import dfg, dfg_to_dot, variants


@dataclass
class Analysis:
    log: pd.DataFrame
    lifecycles: pd.DataFrame
    sla_by_tier: pd.DataFrame
    sla_by_hour: pd.DataFrame
    load: pd.DataFrame
    dfg: pd.DataFrame
    variants: pd.DataFrame

    @property
    def summary(self) -> dict[str, float]:
        life = self.lifecycles
        return {
            "events": len(self.log),
            "tasks": len(life),
            "jobs": self.log["job_id"].nunique(),
            "hours": (self.log["timestamp"].max() - self.log["timestamp"].min()).total_seconds() / 3600,
            "finished": float((life["outcome"] == "FINISH").mean()),
            "killed": float((life["outcome"] == "KILL").mean()),
            "evicted_at_least_once": float((life["evictions"] > 0).mean()),
            "wait_p50_s": float(life["wait_s"].median()),
            "wait_p95_s": float(life["wait_s"].quantile(0.95)),
        }

    def dot(self, min_share: float = 0.005) -> str:
        return dfg_to_dot(self.dfg, min_share)

    def write_report(self, out_dir: str | Path) -> Path:
        """Write tables (CSV), figures (PNG), the DFG (DOT) and a ``report.md``."""
        from .plotting import plot_load, plot_outcomes, plot_wait_by_hour

        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        self.sla_by_tier.to_csv(out / "sla_by_tier.csv")
        self.variants.to_csv(out / "variants.csv", index=False)
        self.dfg.to_csv(out / "dfg.csv", index=False)
        (out / "dfg.dot").write_text(self.dot())
        plot_load(self.load).savefig(out / "load.png", dpi=120)
        plot_outcomes(self.sla_by_tier).savefig(out / "outcomes.png", dpi=120)
        plot_wait_by_hour(self.sla_by_hour).savefig(out / "wait_by_hour.png", dpi=120)

        s = self.summary
        md = [
            "# Cluster process-mining report", "",
            f"{s['events']:,} events · {s['tasks']:,} tasks · {s['jobs']:,} jobs · {s['hours']:.1f} hours", "",
            f"* finished: {s['finished']:.1%}, killed: {s['killed']:.1%}",
            f"* evicted at least once: {s['evicted_at_least_once']:.1%}",
            f"* scheduling delay: median {s['wait_p50_s']:.1f} s, p95 {s['wait_p95_s']:.1f} s", "",
            "## By priority tier", "", self.sla_by_tier.round(3).to_markdown(), "",
            "## Most common variants", "", self.variants.round(3).to_markdown(index=False), "",
            "![load](load.png)", "", "![outcomes](outcomes.png)", "", "![wait](wait_by_hour.png)", "",
            "The process map is in `dfg.dot` (render with `dot -Tpng dfg.dot -o dfg.png`).",
        ]
        path = out / "report.md"
        path.write_text("\n".join(md))
        return path


def analyze(log: pd.DataFrame, load_freq: str = "5min", top_variants: int = 15) -> Analysis:
    """Compute lifecycles, SLA tables, load curve, DFG and variants for an event log."""
    life = lifecycles(log)
    return Analysis(
        log=log,
        lifecycles=life,
        sla_by_tier=sla_by_tier(life),
        sla_by_hour=sla_by_hour(life),
        load=cluster_load(log, load_freq),
        dfg=dfg(log),
        variants=variants(log, top_variants),
    )
