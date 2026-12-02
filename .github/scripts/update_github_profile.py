#!/usr/bin/env python3
"""Generate the profile contribution calendar and statistics from GitHub's APIs."""
import datetime as dt
import html
import json
import os
import urllib.request

USERNAME = os.environ["GITHUB_USERNAME"]
TOKEN = os.environ["GITHUB_TOKEN"]
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Write generated files only into the deployment artifact, never into the checked-out
# repository. This keeps scheduled refreshes out of the repository commit history.
OUTPUT_DIR = os.environ.get("OUTPUT_DIR", os.path.join(ROOT, "dist", "assets"))
CONTRIBUTIONS_PATH = os.path.join(OUTPUT_DIR, "contributions.svg")
STATS_PATH = os.path.join(OUTPUT_DIR, "github-stats.svg")
BLUE = ["#ebedf0", "#c6d8ff", "#8db3ff", "#548cff", "#245bd6"]


def request(url, data=None):
    headers = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
               "User-Agent": "github-profile-dynamic-stats"}
    if data is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(data).encode()
    else:
        payload = None
    req = urllib.request.Request(url, data=payload, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode())


def graphql(query, variables):
    result = request("https://api.github.com/graphql",
                     {"query": query, "variables": variables})
    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL error: " + json.dumps(result["errors"]))
    return result["data"]


def fetch_contributions():
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=364)
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    data = graphql(query, {
        "login": USERNAME,
        "from": dt.datetime.combine(start, dt.time(), dt.timezone.utc).isoformat(),
        "to": dt.datetime.combine(today + dt.timedelta(days=1), dt.time(), dt.timezone.utc).isoformat()
    })
    user = data.get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {USERNAME}")
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = {}
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            days[dt.date.fromisoformat(day["date"])] = int(day["contributionCount"])
    return calendar["totalContributions"], days


def fetch_profile_and_repos():
    profile = request(f"https://api.github.com/users/{USERNAME}")
    repos, page = [], 1
    while True:
        batch = request(f"https://api.github.com/users/{USERNAME}/repos?type=owner&per_page=100&page={page}")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    stars = sum(repo.get("stargazers_count", 0) for repo in repos)
    forks = sum(repo.get("forks_count", 0) for repo in repos)
    return profile, repos, stars, forks


def streaks(days, today):
    active_dates = sorted(day for day, count in days.items() if count > 0)
    if not active_dates:
        return 0, 0
    longest = run = 0
    previous = None
    for day in active_dates:
        run = run + 1 if previous and day == previous + dt.timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    # A current streak may include today or yesterday while today's contributions are pending.
    cursor = today if days.get(today, 0) else today - dt.timedelta(days=1)
    current = 0
    while days.get(cursor, 0) > 0:
        current += 1
        cursor -= dt.timedelta(days=1)
    return current, longest


def contribution_svg(total, days):
    today = dt.datetime.now(dt.timezone.utc).date()
    # Display 53 Sunday-starting columns, covering the trailing 365 days.
    first = today - dt.timedelta(days=364)
    first_sunday = first - dt.timedelta(days=(first.weekday() + 1) % 7)
    dates = [first_sunday + dt.timedelta(days=i) for i in range(53 * 7)]
    cell, gap, left, top = 13, 4, 62, 65
    width, height = 980, 190
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="GitHub contributions for the last year">',
             '<rect width="100%" height="100%" rx="14" fill="#f3f3f1"/>',
             '<rect x="1" y="1" width="978" height="188" rx="13" fill="#fff" stroke="#e4e4e1"/>',
             '<text x="30" y="34" fill="#3975F6" font-family="Arial" font-size="10" font-weight="700" letter-spacing="2">GITHUB CONTRIBUTIONS</text>',
             f'<text x="30" y="55" fill="#202124" font-family="Georgia" font-size="15">{total:,} contributions in the last year</text>']
    # Month labels at the first visible day of each month.
    seen_months = set()
    for col in range(53):
        col_dates = dates[col*7:(col+1)*7]
        month_date = next((d for d in col_dates if d.month not in seen_months and d.day <= 7), None)
        if month_date:
            seen_months.add(month_date.month)
            parts.append(f'<text x="{left + col*(cell+gap)}" y="82" fill="#777873" font-family="Arial" font-size="9">{month_date.strftime("%b")}</text>')
    for row, label in enumerate(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]):
        if row in (0, 2, 4, 6):
            parts.append(f'<text x="30" y="{top + row*(cell+gap)+10}" fill="#969791" font-family="Arial" font-size="8">{label}</text>')
    for index, day in enumerate(dates):
        col, row = divmod(index, 7)
        count = days.get(day, 0)
        level = 0 if count == 0 else 1 if count <= 2 else 2 if count <= 5 else 3 if count <= 9 else 4
        x, y = left + col*(cell+gap), top + row*(cell+gap)
        title = html.escape(f"{count} contributions on {day.isoformat()}")
        parts.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{BLUE[level]}"><title>{title}</title></rect>')
    parts += ['<text x="720" y="177" fill="#777873" font-family="Arial" font-size="9">Less</text>']
    for i, color in enumerate(BLUE):
        parts.append(f'<rect x="{755+i*17}" y="167" width="12" height="12" rx="2" fill="{color}"/>')
    parts += ['<text x="850" y="177" fill="#777873" font-family="Arial" font-size="9">More</text>',
              '<text x="30" y="177" fill="#969791" font-family="Arial" font-size="9">Source: GitHub contribution calendar</text>', '</svg>']
    return "\n".join(parts)


def stats_svg(profile, repos, stars, forks, total, days):
    today = dt.datetime.now(dt.timezone.utc).date()
    current, longest = streaks(days, today)
    metrics = [
        (str(profile.get("public_repos", 0)), "PUBLIC REPOSITORIES"),
        (str(stars), "TOTAL STARS"),
        (str(forks), "TOTAL FORKS"),
        (str(profile.get("followers", 0)), "FOLLOWERS"),
        (str(profile.get("following", 0)), "FOLLOWING"),
        (f"{total:,}", "CONTRIBUTIONS · 1 YEAR"),
        (str(current), "CURRENT STREAK · DAYS"),
        (str(longest), "LONGEST STREAK · DAYS"),
    ]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="980" height="260" viewBox="0 0 980 260" role="img" aria-label="Live GitHub statistics">',
             '<rect width="980" height="260" rx="14" fill="#f3f3f1"/>',
             '<rect x="1" y="1" width="978" height="258" rx="13" fill="#fff" stroke="#e4e4e1"/>',
             '<text x="30" y="34" fill="#3975F6" font-family="Arial" font-size="10" font-weight="700" letter-spacing="2">GITHUB ANALYTICS · LIVE DATA</text>',
             '<text x="30" y="65" fill="#202124" font-family="Georgia" font-size="25">Consistency creates progress.</text>',
             '<text x="30" y="88" fill="#777873" font-family="Arial" font-size="11">Automatically generated from GitHub profile and contribution APIs.</text>',
             '<line x1="30" y1="105" x2="950" y2="105" stroke="#e8e8e5"/>']
    positions = [(30 + (i % 4)*235, 132 + (i // 4)*77) for i in range(8)]
    for (value, label), (x, y) in zip(metrics, positions):
        parts.append(f'<text x="{x}" y="{y}" fill="#3975F6" font-family="Arial" font-size="25" font-weight="700">{html.escape(value)}</text>')
        parts.append(f'<text x="{x}" y="{y+22}" fill="#777873" font-family="Arial" font-size="9" letter-spacing=".8">{html.escape(label)}</text>')
    parts += ['<line x1="30" y1="235" x2="950" y2="235" stroke="#e8e8e5"/>',
              '<text x="30" y="250" fill="#969791" font-family="Arial" font-size="8">DEVELOPER OMKAR · REFRESHED AUTOMATICALLY BY GITHUB ACTIONS</text>', '</svg>']
    return "\n".join(parts)


def main():
    total, days = fetch_contributions()
    profile, repos, stars, forks = fetch_profile_and_repos()
    os.makedirs(os.path.dirname(CONTRIBUTIONS_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(STATS_PATH), exist_ok=True)
    with open(CONTRIBUTIONS_PATH, "w", encoding="utf-8") as f:
        f.write(contribution_svg(total, days))
    with open(STATS_PATH, "w", encoding="utf-8") as f:
        f.write(stats_svg(profile, repos, stars, forks, total, days))
    print(f"Updated contribution graph ({total} contributions), {len(repos)} public repositories, {stars} stars.")


if __name__ == "__main__":
    main()
