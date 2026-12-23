#!/usr/bin/env python3
"""Generate animated textless Nordic Winter contribution graph SVGs (dark & light)."""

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
        "bg": "#12171f",
        "border": "#263241",
        "accent": "#88c0d0",
        "snow": "#d8e9f5",
        "snow_stroke": "none",
        "snow_opacity": "0.28",
        "grad_start": "#5e81ac",
        "grad_mid": "#88c0d0",
        "grad_end": "#a3be8c",
        "levels": ["#19222e", "#1f3747", "#2d576e", "#568fa8", "#88c0d0"],
        "base_active_op": "0.56",
        "wave_tint": "#6ee7b7",
        "wave_tint_op": "0.62",
        "curtain_stops": [
            ("0%", "#5e81ac", "0"),
            ("26%", "#5e81ac", "0.14"),
            ("52%", "#6ee7b7", "0.28"),
            ("76%", "#88c0d0", "0.18"),
            ("100%", "#88c0d0", "0"),
        ],
    },
    "light": {
        "bg": "#f6f9fc",
        "border": "#c8d8e6",
        "accent": "#2b728e",
        "snow": "#ffffff",
        "snow_stroke": "#8aa8c4",
        "snow_opacity": "0.65",
        "grad_start": "#4c739c",
        "grad_mid": "#2b728e",
        "grad_end": "#3f7d68",
        "levels": ["#e6edf5", "#c4dbe8", "#87b7cf", "#4a8cad", "#246482"],
        "base_active_op": "0.64",
        "wave_tint": "#1b5978",
        "wave_tint_op": "0.46",
        "curtain_stops": [
            ("0%", "#fef3c7", "0"),
            ("28%", "#fde68a", "0.34"),
            ("54%", "#ffffff", "0.58"),
            ("78%", "#bae6fd", "0.28"),
            ("100%", "#bae6fd", "0"),
        ],
    },
}

SNOW_FLAKES = [
    (74, 1.3, 18, "11s", "-2.0s"),
    (196, 1.6, 22, "9.5s", "-5.4s"),
    (342, 1.2, 16, "12s", "-8.1s"),
    (488, 1.5, 20, "10.2s", "-3.3s"),
    (634, 1.3, 18, "11.4s", "-6.7s"),
    (778, 1.6, 22, "9.8s", "-1.2s"),
    (862, 1.2, 16, "11.8s", "-4.9s"),
]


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
            "User-Agent": "nordic-contrib-svg-generator",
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
    end_date = datetime.date(2026, 12, 23)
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

    width = 920
    height = 176
    cell = 13.0
    gap = 3.2
    step = cell + gap
    grid_width = 52 * step + cell
    origin_x = (width - grid_width) / 2.0
    origin_y = 26.0
    cycle_s = 13.0

    empty_cells = []
    active_col_groups = []
    tint_col_groups = []

    for w_idx, week in enumerate(weeks):
        x = origin_x + w_idx * step
        col_active = []
        col_tint = []

        for day in week.get("contributionDays") or []:
            d_idx = int(day.get("weekday", 0))
            y = origin_y + d_idx * step
            lvl_key = day.get("contributionLevel", "NONE")
            lvl = LEVEL_MAP.get(lvl_key, 0)
            cnt = int(day.get("contributionCount", 0))
            date_str = escape(str(day.get("date", "")))
            color = theme["levels"][lvl]
            noun = "contribution" if cnt == 1 else "contributions"

            rect_str = (
                f'      <rect x="{x:.1f}" y="{y:.1f}" width="{cell:g}" height="{cell:g}" rx="3" fill="{color}">'
                f'<title>{cnt} {noun} on {date_str}</title></rect>'
            )
            if lvl == 0:
                empty_cells.append(rect_str)
            else:
                col_active.append(rect_str)
                if lvl >= 2:
                    col_tint.append(
                        f'      <rect x="{x:.1f}" y="{y:.1f}" width="{cell:g}" height="{cell:g}" rx="3" fill="{theme["wave_tint"]}" />'
                    )

        # Synchronize column pulse with the sweeping curtain (-220 -> 960 across 13s)
        # Curtain center (x + 110) hits column x at t = ((x + 110) / 1180) * 13s
        arrival_s = ((x + 110.0) / 1180.0) * cycle_s
        begin_s = arrival_s - cycle_s
        base_op = theme["base_active_op"]

        if col_active:
            active_col_groups.append(
                f'    <g class="active-col" opacity="{base_op}">\n'
                f'      <animate attributeName="opacity" values="{base_op};1;0.94;{base_op};{base_op}" '
                f'keyTimes="0;0.11;0.21;0.38;1" dur="{cycle_s:g}s" begin="{begin_s:.2f}s" repeatCount="indefinite" />\n'
                + "\n".join(col_active)
                + "\n    </g>"
            )

        if col_tint:
            tint_col_groups.append(
                f'    <g class="tint-col" opacity="0">\n'
                f'      <animate attributeName="opacity" values="0;{theme["wave_tint_op"]};0;0" '
                f'keyTimes="0;0.13;0.30;1" dur="{cycle_s:g}s" begin="{begin_s:.2f}s" repeatCount="indefinite" />\n'
                + "\n".join(col_tint)
                + "\n    </g>"
            )

    legend_size = 10.0
    legend_gap = 4.0
    legend_total_w = 5 * legend_size + 4 * legend_gap
    legend_start = origin_x + grid_width - legend_total_w
    legend_rects = []
    for i, color in enumerate(theme["levels"]):
        lx = legend_start + i * (legend_size + legend_gap)
        legend_rects.append(
            f'    <rect x="{lx:.1f}" y="150" width="{legend_size:g}" height="{legend_size:g}" rx="2.4" fill="{color}" />'
        )

    snow_stroke_attr = (
        f' stroke="{theme["snow_stroke"]}" stroke-width="0.35"'
        if theme["snow_stroke"] != "none"
        else ""
    )
    snow_nodes = []
    for cx, radius, drift_x, dur, begin in SNOW_FLAKES:
        snow_nodes.append(
            f'    <circle cx="{cx}" cy="0" r="{radius}" opacity="{theme["snow_opacity"]}">'
            f'<animateTransform attributeName="transform" type="translate" from="0 -8" to="{drift_x} {height + 12}" dur="{dur}" begin="{begin}" repeatCount="indefinite" />'
            f'</circle>'
        )

    curtain_stops = "\n".join(
        f'      <stop offset="{off}" stop-color="{col}" stop-opacity="{op}" />'
        for off, col, op in theme["curtain_stops"]
    )

    clip_id = f"nordic-contrib-clip-{theme_name}"
    grid_clip_id = f"nordic-grid-clip-{theme_name}"
    grad_id = f"nordic-top-accent-{theme_name}"
    curtain_id = f"nordic-curtain-{theme_name}"
    blur_id = f"nordic-curtain-blur-{theme_name}"

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="100%" height="100%" role="img" aria-label="Nordic Winter Contribution Matrix ({escape(theme_name)})">',
        '  <style>',
        '    @media (prefers-reduced-motion: reduce) {',
        '      * { animation: none !important; }',
        '      .active-col { opacity: 1 !important; }',
        '      .tint-col, .wave-curtain { opacity: 0 !important; }',
        '    }',
        '  </style>',
        '  <defs>',
        f'    <clipPath id="{clip_id}">',
        f'      <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="14" />',
        '    </clipPath>',
        f'    <clipPath id="{grid_clip_id}">',
        f'      <rect x="{origin_x - 6:.1f}" y="{origin_y - 6:.1f}" width="{grid_width + 12:.1f}" height="{6 * step + cell + 12:.1f}" rx="8" />',
        '    </clipPath>',
        f'    <linearGradient id="{grad_id}" x1="0" y1="0" x2="1" y2="0">',
        f'      <stop offset="0%" stop-color="{theme["grad_start"]}" />',
        f'      <stop offset="55%" stop-color="{theme["grad_mid"]}" />',
        f'      <stop offset="100%" stop-color="{theme["grad_end"]}" />',
        '    </linearGradient>',
        f'    <linearGradient id="{curtain_id}" x1="0" y1="0" x2="1" y2="0">',
        curtain_stops,
        '    </linearGradient>',
        f'    <filter id="{blur_id}" x="-20%" y="-20%" width="140%" height="140%">',
        '      <feGaussianBlur stdDeviation="7" />',
        '    </filter>',
        '  </defs>',
        f'  <g clip-path="url(#{clip_id})">',
        f'    <rect x="0" y="0" width="{width}" height="{height}" fill="{theme["bg"]}" />',
        f'    <rect x="0" y="0" width="{width}" height="2.5" fill="url(#{grad_id})" opacity="0.85" />',
        f'    <g fill="{theme["snow"]}"{snow_stroke_attr}>',
        *snow_nodes,
        '    </g>',
        '  </g>',
        '  <g>',
        *empty_cells,
        '  </g>',
        '  <g>',
        *active_col_groups,
        '  </g>',
        '  <g pointer-events="none">',
        *tint_col_groups,
        '  </g>',
        f'  <g clip-path="url(#{grid_clip_id})" pointer-events="none" class="wave-curtain">',
        f'    <g filter="url(#{blur_id})">',
        f'      <polygon points="28,14 248,14 210,148 -10,148" fill="url(#{curtain_id})">',
        f'        <animateTransform attributeName="transform" type="translate" from="-220 0" to="960 0" dur="{cycle_s:g}s" repeatCount="indefinite" />',
        '      </polygon>',
        '    </g>',
        '  </g>',
        f'  <g transform="translate({origin_x + 6:.1f}, 155)" stroke="{theme["accent"]}" stroke-width="1.1" stroke-linecap="round" opacity="0.75">',
        '    <line x1="0" y1="-5.5" x2="0" y2="5.5" />',
        '    <line x1="-4.8" y1="-2.8" x2="4.8" y2="2.8" />',
        '    <line x1="-4.8" y1="2.8" x2="4.8" y2="-2.8" />',
        '  </g>',
        '  <g>',
        *legend_rects,
        '  </g>',
        f'  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="14" fill="none" stroke="{theme["border"]}" stroke-width="1.5" />',
        '</svg>',
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate animated Nordic Winter contribution graph SVGs.")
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
        out_path = os.path.join(args.out_dir, f"nordic-contrib-{variant}.svg")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(svg_content)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
