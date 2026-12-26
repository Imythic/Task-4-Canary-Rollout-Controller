"""Draw the error share per minute, old vs new version, as SVG charts.

    python make_charts.py           # writes charts/R01.svg and charts/R26.svg

Standard library only, so the chart is written as plain SVG by hand.
"""
from pathlib import Path

from canary_rule import error_share, load_metrics, load_outcomes

W, H, LEFT, RIGHT, TOP, BOTTOM = 720, 400, 70, 20, 50, 60
COLORS = {"baseline": "#2b6cb0", "canary": "#d9480f"}
LABELS = {"baseline": "old version (baseline)", "canary": "new version (canary)"}


def chart(run_id, minutes, outcome, path):
    shares = {g: [(m, 100 * error_share(*v[g])) for m, v in minutes.items()] for g in COLORS}
    max_minute = max(minutes)
    top = max(1.0, max(s for pts in shares.values() for _, s in pts))
    top = (int(top * 1.2 * 2) + 1) / 2            # round up to the next 0.5 %
    x = lambda m: LEFT + (W - LEFT - RIGHT) * m / max_minute
    y = lambda s: TOP + (H - TOP - BOTTOM) * (1 - s / top)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
           f'font-family="Arial, sans-serif" font-size="13">',
           f'<rect width="{W}" height="{H}" fill="white"/>',
           f'<text x="{LEFT}" y="25" font-size="16" font-weight="bold">'
           f'{run_id} ({outcome}): share of 5xx errors per minute</text>']
    steps = 8
    for i in range(steps + 1):                       # horizontal grid and y labels
        s = top * i / steps
        out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{y(s):.1f}" y2="{y(s):.1f}" stroke="#e5e5e5"/>')
        out.append(f'<text x="{LEFT - 8}" y="{y(s) + 4:.1f}" text-anchor="end">{s:.2f}%</text>')
    for m in range(max_minute + 1):                  # x labels
        out.append(f'<text x="{x(m):.1f}" y="{H - BOTTOM + 18}" text-anchor="middle">{m}</text>')
    out.append(f'<text x="{(LEFT + W - RIGHT) / 2}" y="{H - 15}" text-anchor="middle">minute of the rollout '
               f'(gaps = minutes missing in the data)</text>')
    for group, pts in shares.items():
        # break the line where a minute is missing
        segments, current = [], []
        for m, s in pts:
            if current and m != current[-1][0] + 1:
                segments.append(current)
                current = []
            current.append((m, s))
        segments.append(current)
        for seg in segments:
            d = " ".join(f"{x(m):.1f},{y(s):.1f}" for m, s in seg)
            out.append(f'<polyline points="{d}" fill="none" stroke="{COLORS[group]}" stroke-width="2.5"/>')
        for m, s in pts:
            out.append(f'<circle cx="{x(m):.1f}" cy="{y(s):.1f}" r="3.5" fill="{COLORS[group]}"/>')
    for i, group in enumerate(COLORS):               # legend
        lx = W - RIGHT - 230
        ly = TOP + 10 + i * 20
        out.append(f'<rect x="{lx}" y="{ly - 9}" width="14" height="4" fill="{COLORS[group]}"/>')
        out.append(f'<text x="{lx + 20}" y="{ly}">{LABELS[group]}</text>')
    out.append("</svg>")
    path.write_text("\n".join(out), encoding="utf-8")


def main():
    metrics, outcomes = load_metrics(), load_outcomes()
    Path("charts").mkdir(exist_ok=True)
    for run in ("R01", "R26"):
        chart(run, metrics[run], outcomes[run], Path("charts") / f"{run}.svg")
        print(f"{run} ({outcomes[run]})  minute: old % / new %")
        for m, v in metrics[run].items():
            print(f"  {m:2}: {100 * error_share(*v['baseline']):5.2f} / {100 * error_share(*v['canary']):5.2f}")


if __name__ == "__main__":
    main()
