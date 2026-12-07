#!/usr/bin/env python3
"""Generate Lo-fi Forest Night GitHub contribution graph SVGs (dark & light)."""

import argparse
import datetime
import json
import os
import sys
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

GRAPHQL_ENDPOINT = "https://api.github.com/graphql"
GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            contributionLevel
            date
            weekday
          }
        }
      }
    }
  }
}
"""

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

PLANT_HEIGHTS = [0.0, 4.0, 6.5, 9.0, 11.0]

THEMES = {
    "dark": {
        "bg": "#0f1a14",
        "border": "#7fb77e",
        "border_opacity": "0.28",
        "soil": "#16241c",
        "levels": ["#16241c", "#2d5a41", "#4f8c66", "#7fb77e", "#b7e4c7"],
        "bud": "#f4d58d",
        "month_text": "#7fb77e",
        "total_text": "#e8dcc4",
        "legend_text": "#7fb77e",
    },
    "light": {
        "bg": "#f8faf8",
        "border": "#52b788",
        "border_opacity": "0.55",
        "soil": "#e8efe9",
        "levels": ["#e8efe9", "#b7e4c7", "#74c69d", "#40916c", "#1b4332"],
        "bud": "#d97706",
        "month_text": "#52796f",
        "total_text": "#1b4332",
        "legend_text": "#52796f",
    },
}

MONTH_ABBR = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


class LCG:
    """Deterministic pseudo-random generator for reproducible SVG animations."""

    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFF

    def next(self) -> float:
        self.state = (self.state * 1664525 + 1013904223) & 0xFFFFFFFF
        return self.state / 4294967296.0


def fetch_calendar(username: str, token: str) -> dict:
    payload = json.dumps({
        "query": GRAPHQL_QUERY,
        "variables": {"login": username},
    }).encode("utf-8")

    req = urllib.request.Request(
        GRAPHQL_ENDPOINT,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "forest-contrib-svg-generator",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {err_body}") from exc

    if body.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {body['errors']}")

    user = (body.get("data") or {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {username}")

    return user["contributionsCollection"]["contributionCalendar"]


def build_demo_calendar() -> dict:
    """Deterministic 52-week sample calendar for local verification."""
    end_date = datetime.date(2026, 11, 20)
    days_since_sunday = (end_date.weekday() + 1) % 7
    start_date = end_date - datetime.timedelta(days=days_since_sunday + 52 * 7)

    weeks = []
    total = 0
    level_names = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    counts = [0, 2, 5, 9, 15]

    for w in range(53):
        days = []
        for d in range(7):
            current = start_date + datetime.timedelta(days=w * 7 + d)
            if current > end_date:
                break
            seed = (w * 11 + d * 7 + (w ^ d)) % 17
            if seed < 6:
                lvl = 0
            elif seed < 10:
                lvl = 1
            elif seed < 13:
                lvl = 2
            elif seed < 15:
                lvl = 3
            else:
                lvl = 4
            cnt = counts[lvl]
            total += cnt
            days.append({
                "contributionCount": cnt,
                "contributionLevel": level_names[lvl],
                "date": current.isoformat(),
                "weekday": d,
            })
        if days:
            weeks.append({"contributionDays": days})

    return {"totalContributions": total, "weeks": weeks}


def render_fireflies(rnd: LCG, count: int, width: int, y_min: int, y_max: int, pad_x: int) -> list:
    nodes = []
    for _ in range(count):
        x = round(pad_x + rnd.next() * (width - pad_x * 2), 1)
        y = round(y_min + rnd.next() * (y_max - y_min), 1)
        dx1 = round((rnd.next() - 0.5) * 42, 1)
        dy1 = round((rnd.next() - 0.5) * 26, 1)
        dx2 = round((rnd.next() - 0.5) * 42, 1)
        dy2 = round((rnd.next() - 0.5) * 26, 1)
        dur_move = round(8 + rnd.next() * 9, 1)
        dur_pulse = round(2.4 + rnd.next() * 3.4, 1)
        begin = round(-rnd.next() * 8, 1)
        r = round(1.3 + rnd.next() * 1.1, 1)
        r_glow = round(r * 3.6, 1)
        nodes.append(
            f'  <g transform="translate({x},{y})">\n'
            f'    <g>\n'
            f'      <animateTransform attributeName="transform" type="translate" '
            f'values="0,0;{dx1},{dy1};{dx2},{dy2};0,0" dur="{dur_move}s" begin="{begin}s" repeatCount="indefinite"/>\n'
            f'      <circle r="{r_glow}" fill="url(#ffGlow)">'
            f'<animate attributeName="opacity" values="0.15;0.95;0.2;0.85;0.15" dur="{dur_pulse}s" begin="{begin}s" repeatCount="indefinite"/>'
            f'</circle>\n'
            f'      <circle r="{r}" fill="#fde68a">'
            f'<animate attributeName="opacity" values="0.3;1;0.35;1;0.3" dur="{dur_pulse}s" begin="{begin}s" repeatCount="indefinite"/>'
            f'</circle>\n'
            f'    </g>\n'
            f'  </g>'
        )
    return nodes


def render_svg(calendar: dict, theme_name: str) -> str:
    theme = THEMES[theme_name]
    weeks = calendar.get("weeks", [])[-53:]
    total = int(calendar.get("totalContributions", 0))

    width = 800
    height = 175
    cell = 11
    gap = 3
    step = cell + gap
    grid_w = max(1, len(weeks)) * step - gap
    origin_x = (width - grid_w) / 2.0
    origin_y = 40

    rnd = LCG(55)

    month_labels = []
    last_month = None
    last_label_x = -100.0
    for idx, week in enumerate(weeks):
        days = week.get("contributionDays") or []
        if not days:
            continue
        first_date = days[0].get("date", "")
        if len(first_date) >= 7:
            month_num = int(first_date[5:7])
            if month_num != last_month:
                x = origin_x + idx * step
                if x - last_label_x >= 34:
                    month_labels.append(
                        f'  <text x="{x:.1f}" y="28" fill="{theme["month_text"]}" '
                        f'font-size="10" font-weight="500">{MONTH_ABBR[month_num - 1]}</text>'
                    )
                    last_label_x = x
                last_month = month_num

    cells = []
    for w_idx, week in enumerate(weeks):
        x = origin_x + w_idx * step
        for day in week.get("contributionDays") or []:
            d_idx = int(day.get("weekday", 0))
            y = origin_y + d_idx * step
            lvl_key = day.get("contributionLevel", "NONE")
            lvl = LEVEL_MAP.get(lvl_key, 0)
            cnt = int(day.get("contributionCount", 0))
            date_str = escape(str(day.get("date", "")))
            if lvl == 0:
                cells.append(
                    f'    <rect x="{x:.1f}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{theme["soil"]}">'
                    f'<title>{cnt} contributions on {date_str}</title></rect>'
                )
            else:
                plant_h = PLANT_HEIGHTS[lvl]
                py = y + cell - plant_h
                bud = ""
                if lvl == 4:
                    dur = round(2.4 + rnd.next() * 2.5, 1)
                    begin = round(-rnd.next() * 4, 1)
                    bud = (
                        f'<circle cx="{x + cell / 2:.1f}" cy="{y + 2.2:.1f}" r="1.8" fill="{theme["bud"]}">'
                        f'<animate attributeName="opacity" values="0.5;1;0.5" dur="{dur}s" begin="{begin}s" repeatCount="indefinite"/>'
                        f'</circle>'
                    )
                cells.append(
                    f'    <g><title>{cnt} contributions on {date_str}</title>'
                    f'<rect x="{x:.1f}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{theme["soil"]}"/>'
                    f'<rect x="{x:.1f}" y="{py:.1f}" width="{cell}" height="{plant_h:g}" rx="2.5" fill="{theme["levels"][lvl]}"/>'
                    f'{bud}</g>'
                )

    right_edge = origin_x + grid_w
    more_x = right_edge
    legend_squares_start = right_edge - 34 - (5 * step - gap)
    less_x = legend_squares_start - 8

    legend_rects = []
    for i, color in enumerate(theme["levels"]):
        lx = legend_squares_start + i * step
        if i == 0:
            legend_rects.append(
                f'    <rect x="{lx:.1f}" y="146" width="{cell}" height="{cell}" rx="2.5" fill="{theme["soil"]}"/>'
            )
        else:
            plant_h = PLANT_HEIGHTS[i]
            ly = 146 + cell - plant_h
            bud = f'<circle cx="{lx + cell / 2:.1f}" cy="148.2" r="1.6" fill="{theme["bud"]}"/>' if i == 4 else ""
            legend_rects.append(
                f'    <rect x="{lx:.1f}" y="146" width="{cell}" height="{cell}" rx="2.5" fill="{theme["soil"]}"/>'
                f'<rect x="{lx:.1f}" y="{ly:.1f}" width="{cell}" height="{plant_h:g}" rx="2.5" fill="{color}"/>{bud}'
            )

    firefly_nodes = render_fireflies(rnd, 6, width, 34, 136, 40) if theme_name == "dark" else []
    total_label = f"{total:,} contributions in the last year"

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="100%" height="100%">',
        '  <style>@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }</style>',
        '  <defs>',
        '    <radialGradient id="ffGlow" cx="50%" cy="50%" r="50%">',
        '      <stop offset="0%" stop-color="#f4d58d" stop-opacity="0.85"/>',
        '      <stop offset="50%" stop-color="#f4d58d" stop-opacity="0.22"/>',
        '      <stop offset="100%" stop-color="#f4d58d" stop-opacity="0"/>',
        '    </radialGradient>',
        '  </defs>',
        f'  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="14" '
        f'fill="{theme["bg"]}" stroke="{theme["border"]}" stroke-opacity="{theme["border_opacity"]}" stroke-width="1.5"/>',
        '  <g font-family="Verdana, Geneva, \'DejaVu Sans\', -apple-system, sans-serif">',
        *month_labels,
        '  </g>',
        '  <g>',
        *cells,
        '  </g>',
        *firefly_nodes,
        '  <g font-family="Verdana, Geneva, \'DejaVu Sans\', -apple-system, sans-serif" font-size="10.5">',
        f'    <text x="{origin_x:.1f}" y="155" fill="{theme["total_text"]}" font-weight="600">{escape(total_label)}</text>',
        f'    <text x="{less_x:.1f}" y="155" fill="{theme["legend_text"]}" text-anchor="end">Less</text>',
        *legend_rects,
        f'    <text x="{more_x:.1f}" y="155" fill="{theme["legend_text"]}" text-anchor="end">More</text>',
        '  </g>',
        '</svg>',
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Lo-fi Forest Night contribution graph SVGs.")
    parser.add_argument("--user", help="GitHub username to fetch contributions for.")
    parser.add_argument("--out-dir", default="dist", help="Output directory (default: dist).")
    parser.add_argument("--demo", action="store_true", help="Generate deterministic sample data without network/token.")
    args = parser.parse_args()

    if args.demo:
        calendar = build_demo_calendar()
    else:
        if not args.user:
            print("Error: --user is required unless --demo is set.", file=sys.stderr)
            return 1
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            print("Error: GITHUB_TOKEN environment variable is required.", file=sys.stderr)
            return 1
        calendar = fetch_calendar(args.user, token)

    os.makedirs(args.out_dir, exist_ok=True)
    for variant in ("dark", "light"):
        svg_content = render_svg(calendar, variant)
        out_path = os.path.join(args.out_dir, f"forest-contrib-{variant}.svg")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(svg_content)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
