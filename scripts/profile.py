"""Build the profile's terminal card, stats card and latest-posts list.

A GitHub Action runs this every day. It needs only the Python standard library and a
GitHub token (GITHUB_TOKEN in the Action; locally it falls back to `gh auth token`).

    python3 scripts/profile.py            # writes assets/*.svg and updates README.md
    python3 scripts/profile.py --no-readme

Everything shown is public: public repos and the contribution calendar.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

USER = "Z35Tyyyy"
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
POSTS = "https://api.github.com/repos/Z35Tyyyy/blog_blob/contents/content/posts.json"
POST_URL = "https://www.kanishkkkk.xyz/#blog/{slug}"

# Night blue and lamp light, taken from the avatar. Text never uses a series colour.
THEMES = {
    "dark": {"bg": "#0b1026", "edge": "#1c2550", "text": "#c9d4f5", "muted": "#56619a", "faint": "#2b3566",
             "key": "#f2c98a", "value": "#e4e9ff", "accent": "#8da4ff",
             "langs": ["#7d97ff", "#f2c98a", "#5ec4b6", "#ee8fa8", "#b9a2ff", "#6f789e"]},
    "light": {"bg": "#f7f3ea", "edge": "#e4dccb", "text": "#1b2140", "muted": "#8a8371", "faint": "#d8d0bd",
              "key": "#9a4f12", "value": "#141a3a", "accent": "#2f4fd6",
              "langs": ["#2f4fd6", "#b8650f", "#12806f", "#c2416a", "#6a4cc9", "#8f8873"]},
}
# A language keeps its colour whatever its rank, so a new repo never repaints the others.
LANG_SLOTS = {"Python": 0, "JavaScript": 1, "TypeScript": 2, "HTML": 3, "CSS": 4}
FONT = "ui-monospace,'SF Mono',SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono','Liberation Mono',monospace"
CHAR = 9.6        # width of one 16px monospace character; each line is pinned to this with textLength

# The fixed half of the card. Live numbers are added under "GitHub".
ABOUT = [
    ("Role", "Agentic AI developer"),
    ("Base", "Bangalore, India"),
    ("Uptime", "{uptime}"),
    ("Builds", "LLM agents, evals, grounded RAG"),
    ("Shipping", "Hive, my first app, on AWS"),
    ("Off-hours", "F1, CTFs, breaking my own code"),
    None,
    ("Languages.Code", "Python, TypeScript, JavaScript"),
    ("Stack", "FastAPI, LangGraph, Next.js, Supabase"),
    ("Cloud", "AWS, Vercel, Docker, Cloudflare"),
    None,
    "Contact",
    ("Web", "kanishkkkk.xyz"),
    ("Blog", "kanishkkkk.xyz/#blog"),
    ("X", "@KanishkS40568"),
    ("LinkedIn", "in/kanishk-singh-a097a2117"),
    None,
    "GitHub",
]


# ── data ────────────────────────────────────────────────────────────────────

def token():
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    return subprocess.check_output(["gh", "auth", "token"], text=True).strip()


def graphql(query, **variables):
    req = urllib.request.Request("https://api.github.com/graphql", method="POST",
                                 data=json.dumps({"query": query, "variables": variables}).encode(),
                                 headers={"Authorization": "Bearer " + token(), "User-Agent": "profile-card"})
    with urllib.request.urlopen(req, timeout=60) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit("GitHub GraphQL error: " + json.dumps(body["errors"])[:400])
    return body["data"]


def fetch():
    q = """query($login:String!){ user(login:$login){
      createdAt
      repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE], includeUserRepositories:false){totalCount}
      repositories(ownerAffiliations:OWNER, privacy:PUBLIC, isFork:false, first:100){ totalCount
        nodes{ name languages(first:12, orderBy:{field:SIZE,direction:DESC}){ edges{size node{name}} } } } } }"""
    user = graphql(q, login=USER)["user"]
    created = dt.datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)

    years, days = {}, {}
    yq = """query($login:String!,$from:DateTime!,$to:DateTime!){ user(login:$login){ contributionsCollection(from:$from,to:$to){
      totalCommitContributions totalPullRequestContributions totalIssueContributions
      contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }"""
    for year in range(created.year, now.year + 1):
        start = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        end = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        c = graphql(yq, login=USER, **{"from": start.isoformat(), "to": end.isoformat()})["user"]["contributionsCollection"]
        years[year] = c
        for week in c["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]

    langs = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            langs[edge["node"]["name"]] = langs.get(edge["node"]["name"], 0) + edge["size"]

    today = now.date()
    last_year = sum(n for d, n in days.items() if dt.date.fromisoformat(d) > today - dt.timedelta(days=365))
    return {
        "created": created, "now": now,
        "repos": user["repositories"]["totalCount"],
        "contributed": user["repositoriesContributedTo"]["totalCount"],
        "commits": sum(y["totalCommitContributions"] for y in years.values()),
        "prs": sum(y["totalPullRequestContributions"] for y in years.values()),
        "issues": sum(y["totalIssueContributions"] for y in years.values()),
        "last_year": last_year,
        "active_days": sum(1 for d, n in days.items() if n and dt.date.fromisoformat(d) > today - dt.timedelta(days=365)),
        "best_day": max(days.values(), default=0),
        "streaks": streaks(days, today),
        "langs": langs,
    }


def streaks(days, today):
    """Current and longest run of days with at least one contribution.

    Today doesn't break the current streak until it's over."""
    longest = run = 0
    for d in sorted(days):
        run = run + 1 if days[d] > 0 else 0
        longest = max(longest, run)
    current, day = 0, today
    if days.get(day.isoformat(), 0) == 0:
        day -= dt.timedelta(days=1)
    while days.get(day.isoformat(), 0) > 0:
        current += 1
        day -= dt.timedelta(days=1)
    return current, longest


def uptime(created, now):
    y, m, d = now.year - created.year, now.month - created.month, now.day - created.day
    if d < 0:
        m -= 1
        prev = (now.replace(day=1) - dt.timedelta(days=1))
        d += prev.day
    if m < 0:
        y -= 1
        m += 12
    part = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
    return ", ".join([part(y, "year"), part(m, "month"), part(d, "day")])


def posts(limit=3):
    req = urllib.request.Request(POSTS, headers={"Accept": "application/vnd.github.raw+json",
                                                 "Authorization": "Bearer " + token(), "User-Agent": "profile-card"})
    with urllib.request.urlopen(req, timeout=60) as res:
        items = json.load(res)
    return sorted(items, key=lambda p: p.get("date", ""), reverse=True)[:limit]


# ── svg helpers ─────────────────────────────────────────────────────────────

def esc(s):
    return html.escape(str(s), quote=True)


def line(x, y, parts, chars, size=16):
    """One monospace line pinned to `chars` cells wide, so every font lays it out the same."""
    spans = "".join(f'<tspan class="{cls}">{esc(text)}</tspan>' if cls else esc(text) for text, cls in parts)
    width = chars * CHAR * size / 16
    return (f'<text x="{x}" y="{y}" textLength="{width:.1f}" lengthAdjust="spacingAndGlyphs" '
            f'font-size="{size}">{spans}</text>')


def leader(key, value, width):
    dots = max(2, width - len(key) - len(value) - 3)
    return [(key, "key"), (":", "muted"), (" " + "." * dots + " ", "faint"), (value, "value")]


def rule(title, width):
    title = f" {title} " if title else ""
    return [("─", "faint"), (title, "accent"), ("─" * (width - 1 - len(title)), "faint")]


def svg(w, h, theme, body, label):
    t = THEMES[theme]
    style = (f"text{{white-space:pre;font-family:{FONT};fill:{t['text']}}}tspan{{white-space:pre}}"
             f".key{{fill:{t['key']}}}.value{{fill:{t['value']}}}.muted{{fill:{t['muted']}}}"
             f".faint{{fill:{t['faint']}}}.accent{{fill:{t['accent']}}}.bold{{font-weight:700}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{esc(label)}"><title>{esc(label)}</title><style>{style}</style>'
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14" fill="{t["bg"]}" stroke="{t["edge"]}"/>'
            f'{body}</svg>\n')


# ── the two cards ───────────────────────────────────────────────────────────

def terminal_card(data, theme):
    art = json.loads((ROOT / "scripts" / "portrait.json").read_text())
    out, y = [], 36
    art_w = 452
    for row in art[theme]:
        spans = "".join(f'<tspan style="fill:{c}">{esc(t)}</tspan>' if c else esc(t) for t, c in row)
        out.append(f'<text x="26" y="{y}" textLength="{art_w}" lengthAdjust="spacingAndGlyphs" font-size="15">{spans}</text>')
        y += 19

    width, x, y = 48, 506, 36
    out.append(line(x, y, [("kanishk", "key bold"), ("@", "muted"), ("z35tyyyy", "accent bold"), (" ", None),
                           ("─" * (width - 17), "faint")], width))
    y += 21
    fill = {"uptime": uptime(data["created"], data["now"])}
    for item in ABOUT:
        if item is None:
            y += 11
            continue
        if isinstance(item, str):
            out.append(line(x, y, rule(item, width), width))
        else:
            out.append(line(x, y, leader(item[0], item[1].format(**fill), width), width))
        y += 21

    def pair(k1, v1, k2, v2):
        left = leader(k1, v1, 23)
        right = leader(k2, v2, 23)
        return left + [("  ", None)] + right

    out.append(line(x, y, pair("Repos", f"{data['repos']}", "Commits", f"{data['commits']:,}"), width))
    y += 21
    out.append(line(x, y, leader("Contributions", f"{data['last_year']:,} in the last year", width), width))
    height = max(y + 26, 36 + 19 * art["rows"])
    return svg(985, height, theme, "".join(out), "Kanishk Singh, agentic AI developer: profile card")


def stats_card(data, theme):
    t = THEMES[theme]
    out = []
    width = 46
    out.append(line(26, 38, rule("Languages", width), width))
    out.append(line(518, 38, rule("Activity", width), width))

    # Languages: one stacked bar plus a legend. Small languages fold into "Other".
    total = sum(data["langs"].values()) or 1
    ranked = sorted(data["langs"].items(), key=lambda kv: kv[1], reverse=True)
    shown = [(n, s) for n, s in ranked if n in LANG_SLOTS and s / total >= 0.02][:5]
    other = total - sum(s for _, s in shown)
    rows = [(n, s, t["langs"][LANG_SLOTS[n]]) for n, s in shown]
    if other > 0:
        rows.append(("Other", other, t["langs"][5]))
    bar_x, bar_y, bar_w, gap = 26, 62, 441, 2
    usable = bar_w - gap * (len(rows) - 1)
    cx = bar_x
    out.append(f'<clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="12" rx="4"/></clipPath><g clip-path="url(#bar)">')
    for i, (name, size, color) in enumerate(rows):
        w = usable * size / total if i < len(rows) - 1 else bar_x + bar_w - cx
        out.append(f'<rect x="{cx:.1f}" y="{bar_y}" width="{max(w, 1):.1f}" height="12" fill="{color}"><title>{esc(name)} {100 * size / total:.1f}%</title></rect>')
        cx += w + gap
    out.append("</g>")
    for i, (name, size, color) in enumerate(rows):
        col, r = i % 2, i // 2
        lx, ly = 26 + col * 226, 104 + r * 30
        out.append(f'<circle cx="{lx + 6}" cy="{ly - 5}" r="5" fill="{color}"/>')
        pct = f"{100 * size / total:.1f}%"
        label = name.ljust(19 - len(pct)) + pct
        out.append(line(lx + 20, ly, [(name, "value"), (" " * (19 - len(pct) - len(name)), None), (pct, "muted")], 19))

    # Activity: six numbers in a grid, complementing the card above. Values in text colours; labels muted.
    _, longest = data["streaks"]
    plural = lambda n, w: f"{n:,} {w}{'' if n == 1 else 's'}"
    tiles = [  # labels stay under 19 characters so three fit side by side
        ("active days, 12 mo", f"{data['active_days']}"),
        ("longest streak", plural(longest, "day")),
        ("most in one day", f"{data['best_day']:,}"),
        ("pull requests", f"{data['prs']:,}"),
        ("issues opened", f"{data['issues']:,}"),
        ("repos contributed to", f"{data['contributed']:,}"),
    ]
    for i, (label, value) in enumerate(tiles):
        col, r = i % 3, i // 3
        tx, ty = 518 + col * 152, 84 + r * 66
        out.append(f'<text x="{tx}" y="{ty + 8}" font-size="24" class="value bold">{esc(value)}</text>')
        out.append(f'<text x="{tx}" y="{ty + 30}" font-size="12.5" class="muted">{esc(label)}</text>')
    return svg(985, 212, theme, "".join(out), "Languages and activity from public GitHub repos")


# ── readme ──────────────────────────────────────────────────────────────────

def update_readme(items):
    readme = ROOT / "README.md"
    text = readme.read_text()
    lines = []
    for p in items:
        when = dt.date.fromisoformat(p["date"]).strftime("%b %-d, %Y")
        mins = f" · {p['readingTime']} min read" if p.get("readingTime") else ""
        lines.append(f"- [{p['title']}]({POST_URL.format(slug=p['slug'])})  \n  <sub>{when}{mins}</sub>")
    block = "<!-- blog:start -->\n" + "\n".join(lines) + "\n<!-- blog:end -->"
    new = re.sub(r"<!-- blog:start -->.*?<!-- blog:end -->", lambda _: block, text, flags=re.S)
    if new != text:
        readme.write_text(new)
    return new != text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-readme", action="store_true", help="Leave README.md alone")
    args = parser.parse_args()

    data = fetch()
    ASSETS.mkdir(exist_ok=True)
    for theme in THEMES:
        (ASSETS / f"card-{theme}.svg").write_text(terminal_card(data, theme))
        (ASSETS / f"stats-{theme}.svg").write_text(stats_card(data, theme))
    print(f"Cards written: {data['repos']} repos, {data['commits']} commits, {data['last_year']} contributions "
          f"in the last year, streaks {data['streaks']}.")
    if not args.no_readme:
        print("README posts updated." if update_readme(posts()) else "README posts unchanged.")


if __name__ == "__main__":
    main()
