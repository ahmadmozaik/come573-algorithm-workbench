from __future__ import annotations

from html import escape
import math
from pathlib import Path
from typing import Sequence

from team_workbench.members.zoona import Zoona
from team_workbench.models import RUN_OK, AggregateRecord, ExperimentResult

_PALETTE = [
    "#2563eb",
    "#dc2626",
    "#16a34a",
    "#d97706",
    "#7c3aed",
    "#0891b2",
    "#db2777",
    "#4f46e5",
    "#059669",
    "#ea580c",
    "#64748b",
    "#0d9488",
]


def _render_grouped_bar_svg(
    *,
    title: str,
    y_label: str,
    groups: Sequence[str],
    series: Sequence[str],
    values: dict[tuple[str, str], float],
    log_scale: bool = True,
) -> str:
    """Pure-Python SVG chart with optional log y-axis and labeled units (Section 3.9)."""
    width = max(760, 140 + len(groups) * max(90, len(series) * 18))
    height = 460
    margin_left = 90
    margin_right = 210
    margin_top = 56
    margin_bottom = 115
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom

    pos_vals = [v for v in values.values() if v > 0]
    if not pos_vals:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
            f'<rect width="100%" height="100%" fill="#ffffff"/>'
            f'<text x="40" y="60" font-family="sans-serif" font-size="16">{escape(title)} (no data)</text>'
            f"</svg>"
        )

    max_v = max(pos_vals)
    min_v = min(pos_vals)

    if log_scale:
        y_min_exp = math.floor(math.log10(max(1e-9, min_v)))
        y_max_exp = math.ceil(math.log10(max(1e-9, max_v)))
        if y_max_exp == y_min_exp:
            y_max_exp += 1

        def y_px(val: float) -> float:
            clamped = max(10**y_min_exp, val)
            frac = (math.log10(clamped) - y_min_exp) / (y_max_exp - y_min_exp)
            return margin_top + plot_h * (1.0 - frac)

        ticks = [(10**e, f"10^{e}") for e in range(y_min_exp, y_max_exp + 1)]
    else:
        y_max = max_v * 1.15

        def y_px(val: float) -> float:
            frac = max(0.0, val) / max(1e-9, y_max)
            return margin_top + plot_h * (1.0 - frac)

        ticks = [(y_max * i / 5, f"{y_max * i / 5:,.0f}") for i in range(6)]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{margin_left}" y="30" font-family="sans-serif" font-size="16" font-weight="bold" fill="#0f172a">{escape(title)}</text>',
        f'<text x="20" y="{margin_top + plot_h / 2:.1f}" transform="rotate(-90 20 {margin_top + plot_h / 2:.1f})" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#334155">{escape(y_label)}</text>',
    ]

    for tick_val, tick_label in ticks:
        py = y_px(tick_val)
        parts.append(
            f'<line x1="{margin_left}" y1="{py:.1f}" x2="{margin_left + plot_w}" y2="{py:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{margin_left - 8}" y="{py + 4:.1f}" text-anchor="end" font-family="sans-serif" font-size="11" fill="#475569">{escape(tick_label)}</text>'
        )

    # Axes
    parts.append(
        f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{margin_top + plot_h}" stroke="#334155" stroke-width="1.5"/>'
    )
    parts.append(
        f'<line x1="{margin_left}" y1="{margin_top + plot_h}" x2="{margin_left + plot_w}" y2="{margin_top + plot_h}" stroke="#334155" stroke-width="1.5"/>'
    )

    group_step = plot_w / max(1, len(groups))
    bar_group_w = group_step * 0.78
    bar_w = bar_group_w / max(1, len(series))

    for g_idx, g_name in enumerate(groups):
        gx = margin_left + g_idx * group_step + (group_step - bar_group_w) / 2
        for s_idx, s_name in enumerate(series):
            val = values.get((g_name, s_name))
            if val is None or val <= 0:
                continue
            bx = gx + s_idx * bar_w
            by = y_px(val)
            bh = max(1.0, (margin_top + plot_h) - by)
            color = _PALETTE[s_idx % len(_PALETTE)]
            parts.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{max(2.0, bar_w - 1.5):.1f}" height="{bh:.1f}" fill="{color}">'
                f"<title>{escape(s_name)} | {escape(g_name)}: {val:,.4g}</title></rect>"
            )

        lx = margin_left + (g_idx + 0.5) * group_step
        ly = margin_top + plot_h + 16
        parts.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" transform="rotate(25 {lx:.1f} {ly:.1f})" text-anchor="start" font-family="sans-serif" font-size="10" fill="#334155">{escape(g_name)}</text>'
        )

    # Legend
    leg_x = margin_left + plot_w + 18
    for s_idx, s_name in enumerate(series):
        ly = margin_top + s_idx * 20
        color = _PALETTE[s_idx % len(_PALETTE)]
        parts.append(f'<rect x="{leg_x}" y="{ly}" width="12" height="12" fill="{color}"/>')
        parts.append(
            f'<text x="{leg_x + 18}" y="{ly + 10}" font-family="sans-serif" font-size="11" fill="#1e293b">{escape(s_name)}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def generate_separate_charts(
    result: ExperimentResult,
    output_dir: str | Path = "benchmark-output",
    *,
    zoona: Zoona | None = None,
) -> dict[str, Path]:
    """Section 3.9: Runtime and operation counts are exported as SEPARATE labeled charts."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{result.task}_{result.experiment_id}"

    valid: list[AggregateRecord] = [
        a for a in result.aggregates if a.status == RUN_OK and a.median_time_ns is not None
    ]
    groups = list(dict.fromkeys(
        f"{a.dataset_label} [{a.target_mode}]" if a.target_mode else a.dataset_label
        for a in valid
    ))
    series = list(dict.fromkeys(a.algorithm_name for a in valid))

    time_vals: dict[tuple[str, str], float] = {}
    comp_vals: dict[tuple[str, str], float] = {}
    mem_vals: dict[tuple[str, str], float] = {}

    for a in valid:
        g = f"{a.dataset_label} [{a.target_mode}]" if a.target_mode else a.dataset_label
        if a.median_time_ns is not None:
            time_vals[(g, a.algorithm_name)] = a.median_time_ns / 1e6  # ms
        if a.median_comparisons is not None and a.median_comparisons > 0:
            comp_vals[(g, a.algorithm_name)] = a.median_comparisons
        if a.median_memory_bytes is not None and a.median_memory_bytes > 0:
            mem_vals[(g, a.algorithm_name)] = a.median_memory_bytes / 1024.0  # KiB

    created: dict[str, Path] = {}

    runtime_svg = out / f"{stem}_runtime_ms.svg"
    runtime_svg.write_text(
        _render_grouped_bar_svg(
            title=f"{result.task.title()} — Median Elapsed Time (ms, log scale)",
            y_label="Median Elapsed Time (ms)",
            groups=groups,
            series=series,
            values=time_vals,
            log_scale=True,
        ),
        encoding="utf-8",
    )
    created["runtime_svg"] = runtime_svg

    if comp_vals:
        comp_svg = out / f"{stem}_comparisons.svg"
        comp_svg.write_text(
            _render_grouped_bar_svg(
                title=f"{result.task.title()} — Median Key Comparisons (log scale)",
                y_label="Median Key Comparisons (count)",
                groups=groups,
                series=series,
                values=comp_vals,
                log_scale=True,
            ),
            encoding="utf-8",
        )
        created["comparisons_svg"] = comp_svg

    if mem_vals:
        mem_svg = out / f"{stem}_memory_kib.svg"
        mem_svg.write_text(
            _render_grouped_bar_svg(
                title=f"{result.task.title()} — Peak Traced Python Memory (KiB, log scale)",
                y_label="Peak Traced Memory (KiB)",
                groups=groups,
                series=series,
                values=mem_vals,
                log_scale=True,
            ),
            encoding="utf-8",
        )
        created["memory_svg"] = mem_svg

    # If matplotlib is available, also generate Zoona's grouped Matplotlib PNG chart!
    if zoona is not None and groups and series:
        try:
            times_sec = {
                g: {s: time_vals.get((g, s), 1e-9) / 1000.0 for s in series}
                for g in groups
            }
            png_path = out / f"{stem}_zoona_comparison.png"
            zoona.plot_comparison(times_sec, save_path=str(png_path), show=False)
            created["zoona_matplotlib_png"] = png_path
        except ImportError:
            pass

    return created
