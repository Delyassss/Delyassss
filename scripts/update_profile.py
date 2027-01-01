"""Update the public profile using GitHub's APIs and the checked-in SVG art."""

import argparse
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
OWNER = "Delyassss"
API = "https://api.github.com"
DAY = timedelta(days=1)
CASABLANCA = ZoneInfo("Africa/Casablanca")
PALETTE = {
    "NONE": "#efe5d6",
    "FIRST_QUARTILE": "#e5bca2",
    "SECOND_QUARTILE": "#c8825d",
    "THIRD_QUARTILE": "#a45334",
    "FOURTH_QUARTILE": "#73351f",
}
DIGITS = {
    "0": ("01110", "11011", "10001", "10001", "10001", "11011", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "10000", "11110", "00001", "10001", "01110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    ",": ("00000", "00000", "00000", "00000", "00000", "00110", "00100"),
}

CONTRIBUTION_QUERY = """
query ($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""


def github_json(path, token, payload=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "delyassss-profile"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(f"{API}{path}", data=body, headers=headers)
    try:
        with urlopen(request, timeout=20) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"GitHub API returned HTTP {error.code} for {path}.") from None
    except URLError:
        raise RuntimeError(f"GitHub API could not be reached for {path}.") from None


def cat_pose(now, requested):
    if requested != "auto":
        return requested
    return "awake" if 7 <= now.astimezone(CASABLANCA).hour < 22 else "asleep"


def validate_svg(svg):
    root = ElementTree.fromstring(svg)
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Expected a standalone SVG image.")
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] in {"script", "foreignObject", "image"}:
            raise ValueError("The SVG contains scriptable or embedded media.")
        for name, value in node.attrib.items():
            key = name.rsplit("}", 1)[-1]
            if key.startswith("on") or (key == "href" and not value.startswith("#")):
                raise ValueError("The SVG contains an event handler or an external link.")
    if re.search(r"url\(\s*(?!#)|@import|@font-face", svg, flags=re.IGNORECASE):
        raise ValueError("The SVG contains a resource reference.")


def update_cat(now, requested):
    pose = cat_pose(now, requested)
    variant = (ROOT / "assets" / "cat" / f"{pose}.svg").read_text(encoding="utf-8")
    validate_svg(variant)
    banner = ROOT / "assets" / "workbench-cat.svg"
    if banner.read_text(encoding="utf-8") != variant:
        banner.write_text(variant, encoding="utf-8")
    print(f"Selected the {pose} banner for {now.astimezone(CASABLANCA):%H:%M %Z}.")


def contribution_window(today):
    try:
        anniversary = today.replace(year=today.year - 1)
    except ValueError:  # February 29 has no matching date in the preceding year.
        anniversary = today.replace(year=today.year - 1, day=28)
    return anniversary + DAY, today


def load_calendar(token, now):
    start, end = contribution_window(now.date())
    response = github_json("/graphql", token, {
        "query": CONTRIBUTION_QUERY,
        "variables": {
            "login": OWNER,
            "from": f"{start.isoformat()}T00:00:00Z",
            "to": now.isoformat(timespec="seconds"),
        },
    })
    if response.get("errors"):
        # This query requests only a date, count, and level. Keep API errors
        # out of the README and surface only their type in the public log.
        codes = ", ".join(str(error.get("type", "unknown")) for error in response["errors"])
        raise RuntimeError(f"GitHub GraphQL could not read the contribution calendar ({codes}).")
    user = response["data"]["user"]
    if not user:
        raise RuntimeError("GitHub could not find this public profile.")

    days = {}
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    for week in weeks:
        for item in week["contributionDays"]:
            day = date.fromisoformat(item["date"])
            if not start <= day <= end:
                continue
            count = item["contributionCount"]
            level = item["contributionLevel"]
            if day in days or type(count) is not int or count < 0 or level not in PALETTE:
                raise RuntimeError("GitHub returned an invalid contribution day.")
            days[day] = (count, level)

    expected = [start + offset * DAY for offset in range((end - start).days + 1)]
    if any(day not in days for day in expected):
        raise RuntimeError("GitHub returned an incomplete calendar. The current card was kept.")
    return [(day, *days[day]) for day in expected]


def recently_pushed(token):
    repos = []
    page = 1
    while len(repos) < 3:
        params = urlencode({
            "type": "owner", "sort": "pushed", "direction": "desc", "per_page": 100,
            "page": page,
        })
        batch = github_json(f"/users/{OWNER}/repos?{params}", token)
        repos.extend(repo for repo in batch if (
            repo["private"] is False and repo["fork"] is False
            and repo["owner"]["login"].casefold() == OWNER.casefold()
            and repo["name"].casefold() != OWNER.casefold() and repo.get("pushed_at")
        ))
        if len(batch) < 100:
            break
        page += 1
    return repos[:3]


def inline_markdown(value):
    """Keep API text on one line and treat Markdown punctuation as literal."""
    text = escape(" ".join(value.split()), quote=False)
    return re.sub(r"([\\`*_\[\]~|])", r"\\\1", text)


def recent_section(repos):
    lines = []
    for repo in repos:
        name = repo["name"]
        link = f"https://github.com/{OWNER}/{quote(name, safe='')}"
        description = repo.get("description") or ""
        line = f"- [{inline_markdown(name)}]({link})"
        if description.strip():
            line += f" — {inline_markdown(description)}"
        lines.append(line)
    return "\n**Recently pushed**\n\n" + "\n".join(lines) + "\n" if lines else ""


def now_section(values):
    parts = []
    for key, label in (("building", "Building"), ("studying", "Studying")):
        if not isinstance(values[key], str):
            raise ValueError(f"now.json must give '{key}' as a string.")
        value = " ".join(values[key].split()).replace("<", "&lt;").replace(">", "&gt;")
        if value:
            parts.append(f"{label} {value}")
    return "\n**Now** · " + " · ".join(parts) + "\n" if parts else ""


def replace_section(text, key, body):
    pattern = rf"(?ms)^(?P<indent>[ \t]*)<!-- {key}:start -->\n.*?^(?P=indent)<!-- {key}:end -->$"

    def replace(match):
        indent = match["indent"]
        content = f"{body}\n" if body else ""
        return f"{indent}<!-- {key}:start -->\n{content}{indent}<!-- {key}:end -->"

    updated, count = re.subn(pattern, replace, text)
    if count != 1:
        raise ValueError(f"Expected exactly one '{key}' marker pair.")
    return updated


def replace_svg_text(svg, element_id, value):
    pattern = rf'(<(?:text|desc) id="{element_id}"[^>]*>)[^<]*(</(?:text|desc)>)'
    updated, count = re.subn(pattern, lambda m: m[1] + escape(str(value)) + m[2], svg)
    if count != 1:
        raise ValueError(f"Expected one SVG label named '{element_id}'.")
    return updated


def pixel_count(total):
    text = f"{total:,}"
    pitch = min(11, 320 // (6 * len(text)))
    size = pitch - 1
    top = 156 - (6 * pitch + size)
    blocks = []
    for index, character in enumerate(text):
        for row, pattern in enumerate(DIGITS[character]):
            for column, bit in enumerate(pattern):
                if bit == "1":
                    x = 42 + (6 * index + column) * pitch
                    y = top + row * pitch
                    blocks.append(f'    <rect x="{x}" y="{y}" width="{size}" height="{size}" rx="1"/>')
    return "\n".join(blocks)


def chart_rows(days):
    start, end = days[0][0], days[-1][0]
    first_week = start - ((start.weekday() + 1) % 7) * DAY
    pitch = 665.6 / max(52, (end - first_week).days // 7)
    month_labels = []
    for month in range(start.month - 1, start.month + 11, 3):
        first_of_month = date(start.year + month // 12, month % 12 + 1, 1)
        x = 42 + pitch * max(0, (first_of_month - first_week).days // 7)
        month_labels.append(f'    <text x="{x:.1f}" y="221">{first_of_month:%b}</text>')

    cells = []
    for day, count, level in days:
        column, row = divmod((day - first_week).days, 7)
        x, y = 42 + column * pitch, 232 + row * 12
        label = "contribution" if count == 1 else "contributions"
        cells.append(
            f'    <rect x="{x:.1f}" y="{y}" width="9" height="9" rx="1.5" fill="{PALETTE[level]}">'
            f'<title>{day.isoformat()}: {count} {label}</title></rect>'
        )
    return "\n".join(month_labels), "\n".join(cells)


def render_activity(svg, days):
    total = active = streak = longest = 0
    for _, count, _ in days:
        total += count
        active += count > 0
        streak = streak + 1 if count else 0
        longest = max(longest, streak)

    start, end = days[0][0], days[-1][0]
    first = f"{start:%b %d, %Y}" if start.year != end.year else f"{start:%b %d}"
    period = f"{first} – {end:%b %d, %Y}"
    months, cells = chart_rows(days)
    svg = replace_section(svg, "count", pixel_count(total))
    svg = replace_section(svg, "months", months)
    svg = replace_section(svg, "days", cells)
    svg = replace_svg_text(svg, "active-days", active)
    svg = replace_svg_text(svg, "best-streak", longest)
    svg = replace_svg_text(svg, "period", period)
    svg = replace_svg_text(svg, "desc", (
        f"{total:,} contributions on {active:,} days. Longest streak: {longest} days. "
        f"GitHub activity visible on the public profile, {period}. Darker squares represent more contributions."
    ))
    validate_svg(svg)
    return svg


def update_data(now, token):
    if not token:
        raise ValueError("The data update requires the workflow's GITHUB_TOKEN.")
    now_text = now_section(json.loads((ROOT / "now.json").read_text(encoding="utf-8")))
    calendar = load_calendar(token, now)
    repos = recently_pushed(token)

    readme_path = ROOT / "README.md"
    activity_path = ROOT / "assets" / "activity-instrument.svg"
    readme = readme_path.read_text(encoding="utf-8")
    activity = activity_path.read_text(encoding="utf-8")
    rendered = render_activity(activity, calendar)
    updated = replace_section(readme, "recent", recent_section(repos))
    updated = replace_section(updated, "now", now_text)

    # Build both outputs first so an API or template error leaves them intact.
    if rendered != activity:
        activity_path.write_text(rendered, encoding="utf-8")
    if updated != readme:
        readme_path.write_text(updated, encoding="utf-8")
    print(f"Checked {len(calendar)} contribution days and {len(repos)} recent public repos.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("cat", "data", "validate-svg"))
    parser.add_argument("path", type=Path, nargs="?")
    parser.add_argument(
        "--pose", choices=("auto", "awake", "asleep"),
        default=os.getenv("PROFILE_CAT_POSE", "auto"),
    )
    args = parser.parse_args()
    try:
        now = datetime.now(timezone.utc)
        if args.task == "cat":
            update_cat(now, args.pose)
        elif args.task == "data":
            update_data(now, os.getenv("GITHUB_TOKEN"))
        else:
            if args.path is None:
                parser.error("validate-svg requires a file path")
            validate_svg(args.path.read_text(encoding="utf-8"))
            print(f"Validated standalone SVG: {args.path.name}")
    except (OSError, ValueError, RuntimeError, KeyError, ElementTree.ParseError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
