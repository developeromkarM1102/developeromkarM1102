
#!/usr/bin/env python3
"""Generate a responsive GitHub contribution graph and streak statistics."""

import datetime as dt
import html
import json
import os
import urllib.request

USERNAME = os.environ["GITHUB_USERNAME"]
TOKEN = os.environ["GITHUB_TOKEN"]

ROOT = os.path.dirname(
    os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
)

# Generated SVGs are written only to the Pages deployment artifact.
OUTPUT_DIR = os.environ.get(
    "OUTPUT_DIR",
    os.path.join(ROOT, "dist", "assets")
)

CONTRIBUTIONS_PATH = os.path.join(
    OUTPUT_DIR, "contributions.svg"
)

STATS_PATH = os.path.join(
    OUTPUT_DIR, "github-stats.svg"
)

# Five blue contribution intensity levels.
BLUE = [
    "#ebedf0",
    "#dce8ff",
    "#a9c6ff",
    "#6f9fff",
    "#3975f6",
]


def request(url, data=None):
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "github-profile-dynamic-stats",
    }

    payload = None

    if data is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(data).encode()

    req = urllib.request.Request(
        url,
        data=payload,
        headers=headers,
    )

    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode())


def graphql(query, variables):
    result = request(
        "https://api.github.com/graphql",
        {
            "query": query,
            "variables": variables,
        },
    )

    if result.get("errors"):
        raise RuntimeError(
            "GitHub GraphQL error: "
            + json.dumps(result["errors"])
        )

    return result["data"]


CALENDAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_calendar(start, end):
    """Fetch contribution data for a date range."""

    data = graphql(
        CALENDAR_QUERY,
        {
            "login": USERNAME,
            "from": dt.datetime.combine(
                start,
                dt.time(),
                dt.timezone.utc,
            ).isoformat(),
            "to": dt.datetime.combine(
                end + dt.timedelta(days=1),
                dt.time(),
                dt.timezone.utc,
            ).isoformat(),
        },
    )

    user = data.get("user")

    if not user:
        raise RuntimeError(
            f"GitHub user not found: {USERNAME}"
        )

    calendar = (
        user["contributionsCollection"]["contributionCalendar"]
    )

    days = {}

    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            date = dt.date.fromisoformat(day["date"])
            days[date] = int(day["contributionCount"])

    return int(calendar["totalContributions"]), days


def fetch_profile():
    """Fetch public GitHub account information."""

    return request(
        f"https://api.github.com/users/{USERNAME}"
    )


def fetch_all_contributions(created_at, today):
    """
    Fetch contribution dates from account creation.

    Requests are divided into chunks of at most 364 days
    to calculate the actual all-time longest streak.
    """

    account_start = dt.datetime.fromisoformat(
        created_at.replace("Z", "+00:00")
    ).date()

    all_days = {}

    cursor = account_start

    while cursor <= today:

        chunk_end = min(
            cursor + dt.timedelta(days=363),
            today,
        )

        _, chunk_days = fetch_calendar(
            cursor,
            chunk_end,
        )

        all_days.update(chunk_days)

        cursor = chunk_end + dt.timedelta(days=1)

    return all_days


def calculate_streaks(days, today):
    """Calculate current and longest contribution streaks."""

    active_dates = sorted(
        date
        for date, count in days.items()
        if count > 0
    )

    if not active_dates:
        return 0, 0

    longest = 0
    run = 0
    previous = None

    for date in active_dates:

        if (
            previous is not None
            and date == previous + dt.timedelta(days=1)
        ):
            run += 1
        else:
            run = 1

        longest = max(longest, run)
        previous = date

    # A current streak can include yesterday if today's
    # contribution activity has not yet been recorded.

    cursor = today

    if days.get(today, 0) == 0:
        cursor = today - dt.timedelta(days=1)

    current = 0

    while days.get(cursor, 0) > 0:
        current += 1
        cursor -= dt.timedelta(days=1)

    return current, longest


def contribution_svg(total, days, today):
    """Generate a responsive contribution calendar SVG."""

    first = today - dt.timedelta(days=364)

    # Sunday-first calendar.
    first_sunday = first - dt.timedelta(
        days=(first.weekday() + 1) % 7
    )

    dates = [
        first_sunday + dt.timedelta(days=i)
        for i in range(53 * 7)
    ]

    width = 980
    height = 236

    left = 66
    top = 92

    cell = 12
    step = 16

    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" '
            f'preserveAspectRatio="xMidYMid meet" '
            f'role="img" '
            f'aria-label="GitHub contribution calendar">'
        ),

        '<rect width="980" height="236" rx="16" fill="#ffffff"/>',

        '<rect x="1" y="1" width="978" height="234" '
        'rx="15" fill="none" stroke="#e7eaf0"/>',

        '<text x="32" y="34" fill="#3975F6" '
        'font-family="Arial,sans-serif" font-size="10" '
        'font-weight="700" letter-spacing="2">'
        'GITHUB CONTRIBUTIONS</text>',

        (
            f'<text x="32" y="61" fill="#202124" '
            f'font-family="Georgia,serif" font-size="21">'
            f'{total:,} contributions in the last year'
            f'</text>'
        ),

        '<text x="32" y="78" fill="#858b97" '
        'font-family="Arial,sans-serif" font-size="9">'
        'Daily activity · Last 365 days</text>',
    ]

    # Month labels.
    previous_month = None

    for col in range(53):

        column_dates = dates[col * 7:(col + 1) * 7]

        month_date = next(
            (
                date
                for date in column_dates
                if date >= first
                and date <= today
                and (date.year, date.month) != previous_month
            ),
            None,
        )

        if month_date:

            previous_month = (
                month_date.year,
                month_date.month,
            )

            x = left + col * step

            parts.append(
                f'<text x="{x}" y="88" '
                f'fill="#737987" '
                f'font-family="Arial,sans-serif" '
                f'font-size="9">'
                f'{month_date.strftime("%b")}'
                f'</text>'
            )

    # Weekday labels.
    for row, label in [
        (0, "Sun"),
        (2, "Tue"),
        (4, "Thu"),
        (6, "Sat"),
    ]:

        y = top + row * step + 9

        parts.append(
            f'<text x="30" y="{y}" '
            f'fill="#8b909b" '
            f'font-family="Arial,sans-serif" '
            f'font-size="8">'
            f'{label}</text>'
        )

    # Contribution cells.
    for index, date in enumerate(dates):

        col, row = divmod(index, 7)

        count = (
            days.get(date, 0)
            if first <= date <= today
            else 0
        )

        if count == 0:
            level = 0
        elif count <= 2:
            level = 1
        elif count <= 5:
            level = 2
        elif count <= 9:
            level = 3
        else:
            level = 4

        x = left + col * step
        y = top + row * step

        title = html.escape(
            f"{count} contributions on {date.isoformat()}"
        )

        parts.append(
            f'<rect x="{x}" y="{y}" '
            f'width="{cell}" height="{cell}" '
            f'rx="3" fill="{BLUE[level]}">'
            f'<title>{title}</title>'
            f'</rect>'
        )

    # Activity legend.
    legend_x = 830
    legend_y = 215

    parts.append(
        '<text x="752" y="224" fill="#858b97" '
        'font-family="Arial,sans-serif" font-size="9">'
        'Less</text>'
    )

    for index, color in enumerate(BLUE):

        parts.append(
            f'<rect x="{legend_x + index * 17}" '
            f'y="{legend_y - 10}" '
            f'width="11" height="11" '
            f'rx="3" fill="{color}"/>'
        )

    parts.append(
        '<text x="922" y="224" fill="#858b97" '
        'font-family="Arial,sans-serif" font-size="9">'
        'More</text>'
    )

    parts.append('</svg>')

    return "\n".join(parts)


def stats_svg(total, current, longest):
    """Generate a three-metric GitHub statistics SVG."""

    parts = [

        '<svg xmlns="http://www.w3.org/2000/svg" '
        'width="980" height="230" '
        'viewBox="0 0 980 230" '
        'preserveAspectRatio="xMidYMid meet" '
        'role="img" '
        'aria-label="GitHub contribution statistics">',

        '<rect width="980" height="230" '
        'rx="16" fill="#ffffff"/>',

        '<rect x="1" y="1" width="978" height="228" '
        'rx="15" fill="none" stroke="#e7eaf0"/>',

        '<text x="32" y="35" fill="#3975F6" '
        'font-family="Arial,sans-serif" font-size="10" '
        'font-weight="700" letter-spacing="2">'
        'GITHUB ANALYTICS · LIVE DATA</text>',

        '<text x="32" y="68" fill="#202124" '
        'font-family="Georgia,serif" font-size="25">'
        'Consistency creates progress.</text>',

        '<text x="32" y="91" fill="#7b8190" '
        'font-family="Arial,sans-serif" font-size="11">'
        'Your contribution activity, calculated directly from GitHub.'
        '</text>',

        '<line x1="32" y1="112" x2="948" y2="112" '
        'stroke="#e8ebf1"/>',

        '<line x1="338" y1="130" x2="338" y2="199" '
        'stroke="#e8ebf1"/>',

        '<line x1="646" y1="130" x2="646" y2="199" '
        'stroke="#e8ebf1"/>',

        # Total contributions.
        f'<text x="55" y="161" fill="#3975F6" '
        f'font-family="Arial,sans-serif" font-size="37" '
        f'font-weight="700">{total:,}</text>',

        '<text x="55" y="184" fill="#535b69" '
        'font-family="Arial,sans-serif" font-size="10" '
        'font-weight="700" letter-spacing="0.8">'
        'TOTAL CONTRIBUTIONS</text>',

        '<text x="55" y="199" fill="#8a909b" '
        'font-family="Arial,sans-serif" font-size="9">'
        'Last 365 days</text>',

        # Current streak.
        f'<text x="372" y="161" fill="#3975F6" '
        f'font-family="Arial,sans-serif" font-size="37" '
        f'font-weight="700">{current}</text>',

        '<text x="372" y="184" fill="#535b69" '
        'font-family="Arial,sans-serif" font-size="10" '
        'font-weight="700" letter-spacing="0.8">'
        'CURRENT STREAK</text>',

        '<text x="372" y="199" fill="#8a909b" '
        'font-family="Arial,sans-serif" font-size="9">'
        'Consecutive days</text>',

        # Longest streak.
        f'<text x="680" y="161" fill="#3975F6" '
        f'font-family="Arial,sans-serif" font-size="37" '
        f'font-weight="700">{longest}</text>',

        '<text x="680" y="184" fill="#535b69" '
        'font-family="Arial,sans-serif" font-size="10" '
        'font-weight="700" letter-spacing="0.8">'
        'LONGEST STREAK</text>',

        '<text x="680" y="199" fill="#8a909b" '
        'font-family="Arial,sans-serif" font-size="9">'
        'Account history · days</text>',

        '</svg>',
    ]

    return "\n".join(parts)


def main():

    today = dt.datetime.now(
        dt.timezone.utc
    ).date()

    # Fetch actual contribution data for the latest 365 days.
    start = today - dt.timedelta(days=364)

    total, recent_days = fetch_calendar(
        start,
        today,
    )

    # Fetch profile creation date for the all-time streak calculation.
    profile = fetch_profile()

    # Fetch contribution history from account creation.
    all_days = fetch_all_contributions(
        profile["created_at"],
        today,
    )

    current, longest = calculate_streaks(
        all_days,
        today,
    )

    os.makedirs(
        OUTPUT_DIR,
        exist_ok=True,
    )

    # Generate contribution graph.
    with open(
        CONTRIBUTIONS_PATH,
        "w",
        encoding="utf-8",
    ) as file:

        file.write(
            contribution_svg(
                total,
                recent_days,
                today,
            )
        )

    # Generate three-metric statistics card.
    with open(
        STATS_PATH,
        "w",
        encoding="utf-8",
    ) as file:

        file.write(
            stats_svg(
                total,
                current,
                longest,
            )
        )

    print(
        f"Updated GitHub profile analytics: "
        f"{total} contributions in the last 365 days, "
        f"current streak {current} days, "
        f"longest streak {longest} days."
    )


if __name__ == "__main__":
    main()
