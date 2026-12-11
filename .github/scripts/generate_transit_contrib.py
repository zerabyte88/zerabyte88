#!/usr/bin/env python3
"""Generate Japanese Transit LED Departure Matrix contribution graph SVGs (dark & light)."""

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

THEMES = {
    "dark": {
        "bg": "#0f1419",
        "header_bg": "#161d24",
        "border": "#2a3642",
        "divider": "#2a3642",
        "primary": "#f4f7f9",
        "secondary": "#8b9cb0",
        "muted": "#5c6f82",
        "green": "#00b871",
        "orange": "#f97316",
        "levels": ["#18212b", "#0b4f3a", "#008f5d", "#00c87d", "#f97316"],
    },
    "light": {
        "bg": "#f7f8fa",
        "header_bg": "#ffffff",
        "border": "#cfd8e3",
        "divider": "#cfd8e3",
        "primary": "#0f172a",
        "secondary": "#475569",
        "muted": "#64748b",
        "green": "#008f56",
        "orange": "#ea580c",
        "levels": ["#e8edf2", "#a7f3d0", "#34d399", "#008f56", "#ea580c"],
    },
}

MONTH_ABBR = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

WEEKDAY_LABELS = {
    1: "Mon",
    3: "Wed",
    5: "Fri",
}

MONO_FONT = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"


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
            "User-Agent": "transit-contrib-svg-generator",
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
    end_date = datetime.date(2026, 12, 10)
    days_since_sunday = (end_date.weekday() + 1) % 7
    start_date = end_date - datetime.timedelta(days=days_since_sunday + 52 * 7)

    weeks = []
    total = 0
    level_names = [
        "NONE",
        "FIRST_QUARTILE",
        "SECOND_QUARTILE",
        "THIRD_QUARTILE",
        "FOURTH_QUARTILE",
    ]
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


def render_svg(calendar: dict, theme_name: str) -> str:
    theme = THEMES[theme_name]
    weeks = calendar.get("weeks", [])[-53:]
    total = int(calendar.get("totalContributions", 0))

    width = 920
    height = 222
    cell = 12.0
    gap = 3.5
    step = cell + gap
    origin_x = 64.0
    origin_y = 74.0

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
                if x - last_label_x >= 36.0:
                    month_labels.append(
                        f'    <text x="{x:.1f}" y="66" fill="{theme["secondary"]}" '
                        f'font-size="10" font-weight="600">{MONTH_ABBR[month_num - 1]}</text>'
                    )
                    last_label_x = x
                last_month = month_num

    weekday_labels = []
    for d_idx, label in WEEKDAY_LABELS.items():
        ly = origin_y + d_idx * step + 9.5
        weekday_labels.append(
            f'    <text x="28" y="{ly:.1f}" fill="{theme["muted"]}" '
            f'font-size="9.5" font-weight="600">{label}</text>'
        )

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
            color = theme["levels"][lvl]
            noun = "departure" if cnt == 1 else "departures"
            cells.append(
                f'    <rect x="{x:.1f}" y="{y:.1f}" width="{cell:g}" height="{cell:g}" rx="2.5" fill="{color}">'
                f'<title>{cnt} {noun} on {date_str}</title></rect>'
            )

    right_edge = 892.0
    express_x = right_edge
    legend_squares_start = right_edge - 58.0 - (5.0 * step - gap)
    quiet_x = legend_squares_start - 8.0

    legend_rects = []
    for i, color in enumerate(theme["levels"]):
        lx = legend_squares_start + i * step
        legend_rects.append(
            f'    <rect x="{lx:.1f}" y="189" width="{cell:g}" height="{cell:g}" rx="2.5" fill="{color}" />'
        )

    total_label = f"{total:,} DEPARTURES · PAST 12 MONTHS"
    clip_id = f"contrib-clip-{theme_name}"

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="100%" height="100%" role="img" aria-label="Tokyo Station Departure Matrix ({escape(theme_name)})">',
        '  <style>@media (prefers-reduced-motion: reduce) { * { animation: none !important; } }</style>',
        '  <defs>',
        f'    <clipPath id="{clip_id}">',
        f'      <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="12" />',
        '    </clipPath>',
        '  </defs>',
        f'  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="12" fill="{theme["bg"]}" stroke="{theme["border"]}" stroke-width="1.5" />',
        f'  <g clip-path="url(#{clip_id})">',
        f'    <rect x="1" y="1" width="918" height="47" fill="{theme["header_bg"]}" />',
        f'    <rect x="1" y="1" width="688" height="4" fill="{theme["green"]}" />',
        f'    <rect x="689" y="1" width="230" height="4" fill="{theme["orange"]}" />',
        f'    <line x1="1" y1="48" x2="919" y2="48" stroke="{theme["divider"]}" stroke-width="1" />',
        '  </g>',
        f'  <g font-family="{MONO_FONT}">',
        f'    <circle cx="33" cy="27" r="4" fill="{theme["green"]}">',
        '      <animate attributeName="opacity" values="1;0.3;1" dur="2.2s" repeatCount="indefinite" />',
        '    </circle>',
        f'    <text x="45" y="30.5" fill="{theme["primary"]}" font-size="11" font-weight="700" letter-spacing="1.4">JY-01 · DEPARTURE MATRIX</text>',
        f'    <text x="892" y="30.5" text-anchor="end" fill="{theme["secondary"]}" font-size="10.5" font-weight="700" letter-spacing="1">{escape(total_label)}</text>',
        '  </g>',
        f'  <g font-family="{MONO_FONT}">',
        *month_labels,
        *weekday_labels,
        '  </g>',
        '  <g>',
        *cells,
        '  </g>',
        f'  <g font-family="{MONO_FONT}" font-size="10" font-weight="600">',
        f'    <text x="28" y="198.5" fill="{theme["muted"]}" letter-spacing="1.2">SERVICE LOG · DAILY SCHEDULE</text>',
        f'    <text x="{quiet_x:.1f}" y="198.5" fill="{theme["secondary"]}" text-anchor="end">Quiet</text>',
        *legend_rects,
        f'    <text x="{express_x:.1f}" y="198.5" fill="{theme["orange"]}" text-anchor="end">Express</text>',
        '  </g>',
        '</svg>',
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Japanese Transit contribution graph SVGs.")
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
        out_path = os.path.join(args.out_dir, f"transit-contrib-{variant}.svg")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(svg_content)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
