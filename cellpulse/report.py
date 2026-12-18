"""Markdown report and plots for one operations run."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .network import KPI_LABELS, KPIS, Network  # noqa: E402

FAULT_KPI = {
    "antenna_tilt": "rsrp_dbm",
    "interference": "sinr_db",
    "congestion": "prb_util_pct",
    "sleeping_cell": "throughput_mbps",
    "handover_misconfig": "ho_success_pct",
}


def plot_faults(net: Network, rows: list[dict], incidents, out: Path) -> Path:
    n = len(rows)
    cols = 2
    fig, axes = plt.subplots((n + 1) // cols, cols, figsize=(12, 2.6 * ((n + 1) // cols)), squeeze=False)
    by_id = {inc.id: inc for inc in incidents}
    for ax, row, fault in zip(axes.flat, rows, net.faults):
        kpi = FAULT_KPI[row["fault"]]
        k = KPIS.index(kpi)
        hours = list(range(fault.start - 24, fault.end + 12))
        ax.plot(hours, [net.observe(fault.cell, h)[KPIS[k]] for h in hours], lw=1.2, color="#1f4e79")
        stop = fault.fixed_at if fault.fixed_at is not None else fault.end
        ax.axvspan(fault.start, stop, color="#c0392b", alpha=0.15, label="fault active")
        if fault.fixed_at is not None and fault.fixed_at < fault.end:
            ax.axvspan(fault.fixed_at, fault.end, color="#27ae60", alpha=0.12, label="fault time saved")
        inc = by_id.get(row["incident"])
        if inc is not None:
            ax.axvline(inc.opened_at, color="black", ls="--", lw=1, label="incident opened")
        ax.set_title(f"cell {row['cell']} · {row['fault']} · {row['outcome']}", fontsize=9)
        ax.set_ylabel(KPI_LABELS[kpi], fontsize=7)
        ax.tick_params(labelsize=7)
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path = out / "faults.png"
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


def write_report(net: Network, metrics: dict, rows: list[dict], incidents, out: Path, *,
                 diagnoser_name: str, severity: float, make_plots: bool = True) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    lines = [
        "# CellPulse: operations run report",
        "",
        f"Cells: **{net.n_cells}** · Faults injected: **{len(rows)}** · Fault severity: **{severity:g}** · "
        f"Diagnoser: **{diagnoser_name}** · Seed: **{net.seed}**",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Faults detected (recall) | {metrics['recall']:.0%} |",
        f"| Incidents that were real faults (precision) | {metrics['precision']:.0%} |",
        f"| False incidents | {metrics['false_incidents']} |",
        f"| Mean time to detect | {metrics['mean_detection_delay_h']:.1f} h |",
        f"| Correct root cause | {metrics['diagnosis_accuracy']:.0%} |",
        f"| Fixable faults resolved automatically and verified | {metrics['auto_fix_rate']:.0%} |",
        f"| Escalated to an engineer | {metrics['escalated']} |",
        f"| Fault-hours avoided by automatic fixes | {metrics['fault_hours_saved']} |",
        "",
        "## Faults and what the agent did",
        "",
        "| Cell | True fault | Detected after | Diagnosis | Action | Outcome |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        delay = f"{r['delay_h']} h" if r["delay_h"] is not None else "missed"
        lines.append(f"| {r['cell']} | {r['fault']} | {delay} | {r['diagnosis'] or '-'} | "
                     f"{r['action'] or '-'} | {r['outcome']} |")
    if make_plots:
        plot_faults(net, rows, incidents, out)
        lines += ["", "## The faults, KPI by KPI", "", "![faults](faults.png)"]
    lines += ["", "## Agent log", "", "```"]
    for inc in incidents:
        lines += inc.log
    lines += ["```", ""]
    path = out / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    (out / "incidents.json").write_text(json.dumps({"metrics": metrics, "faults": rows}, indent=2), encoding="utf-8")
    return path
