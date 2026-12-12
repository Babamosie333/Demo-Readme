#!/usr/bin/env python3
"""Generate assets/stats-dark.svg and assets/stats-light.svg from PUBLIC GitHub pages.

No API key needed. If GitHub changes its HTML and parsing fails, the script
exits with an error and leaves the existing SVG files untouched.

Usage:  python3 scripts/gen_stats.py            (GH_USER env var overrides the username)
"""
import collections
import datetime as dt
import html
import os
import re
import sys
import urllib.request

USER = os.environ.get("GH_USER", "Babamosie333")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")

THEMES = {
    "dark": dict(bg="#0b1220", panel="#111b2e", line="#2a3d63", text="#e6edf7", muted="#8fa3c4",
                 accent="#f5b942", mint="#34d399", violet="#a78bfa", chip="#16233d"),
    "light": dict(bg="#faf6ec", panel="#fffdf7", line="#d6cbb2", text="#1f2937", muted="#5b6472",
                  accent="#c2410c", mint="#0f766e", violet="#6d28d9", chip="#f1eadb"),
}
SANS = "Segoe UI, Helvetica, Arial, sans-serif"
MONO = "SFMono-Regular, Menlo, Consolas, monospace"
LANG_COLORS = {"JavaScript": "#f1e05a", "HTML": "#e34c26", "CSS": "#563d7c", "Python": "#3572A5",
               "TypeScript": "#3178c6", "Jupyter Notebook": "#DA5B0B", "C": "#8a8a8a", "C++": "#f34b7d",
               "Java": "#b07219", "PHP": "#4F5D95", "Shell": "#89e051", "Rust": "#dea584"}
FALLBACK = ["#34d399", "#a78bfa", "#f5b942", "#60a5fa", "#f87171"]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (profile-stats-script)"})
    return urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")


def parse_contributions():
    h = get(f"https://github.com/users/{USER}/contributions")
    cells = dict(re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*?id="(contribution-day-component-\d+-\d+)"', h))
    cells = {v: k for k, v in cells.items()}  # id -> date
    levels = {}
    for date, lvl in re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*?data-level="(\d)"', h):
        levels[date] = int(lvl)
    counts = {}
    for cid, text in re.findall(r'for="(contribution-day-component-\d+-\d+)"[^>]*>([^<]*)</tool-tip>', h):
        m = re.match(r"\s*(No|\d+)\s+contributions?", text)
        if cid in cells and m:
            counts[cells[cid]] = 0 if m.group(1) == "No" else int(m.group(1))
    days = sorted(counts)
    if len(days) < 300:
        raise RuntimeError(f"contribution parse looks wrong ({len(days)} days)")
    series = [(d, counts[d], levels.get(d, 0)) for d in days]
    return series


def streaks(series):
    longest = run = 0
    for _, c, _ in series:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)
    cur = 0
    seq = [c for _, c, _ in series]
    if seq and seq[-1] == 0:  # today may not have activity yet
        seq = seq[:-1]
    for c in reversed(seq):
        if c > 0:
            cur += 1
        else:
            break
    return cur, longest


def parse_profile():
    h = get(f"https://github.com/{USER}")
    m = re.search(r'text-bold color-fg-default">\s*([\d.,k]+)\s*</span>\s*followers', h)
    followers = m.group(1) if m else "-"
    m = re.search(r'Repositories\s*<span[^>]*class="Counter"[^>]*>\s*(\d+)', h)
    repos = m.group(1) if m else "-"
    return followers, repos


def parse_languages():
    langs = collections.Counter()
    for page in range(1, 8):
        try:
            h = get(f"https://github.com/{USER}?tab=repositories&type=source&page={page}")
        except Exception:
            break
        names = re.findall(r'itemprop="name codeRepository"', h)
        if not names:
            break
        for block in h.split('itemprop="name codeRepository"')[1:]:
            m = re.search(r'itemprop="programmingLanguage">([^<]+)<', block[:6000])
            if m:
                langs[html.unescape(m.group(1)).strip()] += 1
    return langs


def fmt(n):
    return f"{n:,}"


def build(t, series, cur, longest, followers, repos, langs):
    c = THEMES[t]
    total = sum(x[1] for x in series)
    active = sum(1 for x in series if x[1] > 0)
    busiest = max(series, key=lambda x: x[1])
    today = dt.date.today().isoformat()
    tiles = [
        (fmt(total), "CONTRIBUTIONS · 1YR", c["accent"]),
        (f"{cur}d", "CURRENT STREAK", c["mint"]),
        (f"{longest}d", "LONGEST STREAK", c["violet"]),
        (str(repos), "PUBLIC REPOS", c["accent"]),
        (str(followers), "FOLLOWERS", c["mint"]),
    ]
    out = []
    for i, (num, label, col) in enumerate(tiles):
        x = 28 + i * 170
        out.append(f'<g transform="translate({x},60)">'
                   f'<rect width="160" height="86" rx="12" fill="{c["chip"]}" stroke="{c["line"]}" stroke-width="1.5"/>'
                   f'<rect x="0" y="0" width="160" height="5" rx="2.5" fill="{col}" opacity="0.9"/>'
                   f'<text x="16" y="50" font-family="{SANS}" font-size="30" font-weight="800" fill="{c["text"]}">{html.escape(num)}</text>'
                   f'<text x="16" y="72" font-family="{MONO}" font-size="10" letter-spacing="1" fill="{c["muted"]}">{label}</text>'
                   f'<circle cx="142" cy="30" r="5" fill="{col}"><animate attributeName="opacity" values="1;0.25;1" dur="{2+i*0.4:.1f}s" repeatCount="indefinite"/></circle>'
                   f'</g>')
    # heatmap: last 26 weeks, aligned to Sunday
    last = series[-182:]
    first_date = dt.date.fromisoformat(last[0][0])
    offset = (first_date.weekday() + 1) % 7
    cells = []
    alpha = [0, 0.25, 0.45, 0.7, 1.0]
    for idx, (d, cnt, lvl) in enumerate(last):
        pos = idx + offset
        col, row = pos // 7, pos % 7
        x, y = 28 + col * 17, 196 + row * 17
        if lvl == 0:
            cells.append(f'<rect x="{x}" y="{y}" width="14" height="14" rx="3" fill="{c["line"]}" opacity="0.45"/>')
        else:
            cells.append(f'<rect x="{x}" y="{y}" width="14" height="14" rx="3" fill="{c["mint"]}" opacity="{alpha[lvl]}"/>')
    heat = "\n".join(cells)
    # languages
    total_l = sum(langs.values()) or 1
    rows = []
    for i, (name, n) in enumerate(langs.most_common(5)):
        y = 202 + i * 25
        pct = n / total_l
        w = max(6, int(pct * 220))
        col = LANG_COLORS.get(name, FALLBACK[i % len(FALLBACK)])
        rows.append(
            f'<text x="520" y="{y+11}" font-family="{MONO}" font-size="12" fill="{c["text"]}">{html.escape(name)}</text>'
            f'<rect x="640" y="{y}" width="220" height="14" rx="7" fill="{c["line"]}" opacity="0.4"/>'
            f'<rect x="640" y="{y}" width="{w}" height="14" rx="7" fill="{col}">'
            f'<animate attributeName="width" from="0" to="{w}" dur="1.4s" begin="0.3s"/></rect>'
            f'<text x="872" y="{y+11}" text-anchor="end" font-family="{MONO}" font-size="11" fill="{c["muted"]}">{round(pct*100)}%</text>')
    if not rows:
        rows.append(f'<text x="520" y="214" font-family="{MONO}" font-size="12" fill="{c["muted"]}">language data unavailable</text>')
    lang_svg = "\n".join(rows)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="350" viewBox="0 0 900 350" role="img" aria-label="GitHub stats for {USER}: {total} contributions in the last year, current streak {cur} days, longest streak {longest} days, {repos} public repositories, {followers} followers.">
<title>GitHub stats for {USER}</title>
<defs>
  <linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="0.5" stop-color="#fff" stop-opacity="0.22"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <clipPath id="hc"><rect x="28" y="196" width="442" height="119"/></clipPath>
</defs>
<rect width="900" height="350" rx="18" fill="{c['bg']}"/>
<rect x="1" y="1" width="898" height="348" rx="17" fill="none" stroke="{c['line']}" stroke-width="2"/>
<text x="28" y="40" font-family="{MONO}" font-size="13" letter-spacing="3" fill="{c['accent']}">// LIVE STATS</text>
<text x="872" y="40" text-anchor="end" font-family="{MONO}" font-size="11" fill="{c['muted']}">updated {today}</text>
{chr(10).join(out)}
<text x="28" y="176" font-family="{MONO}" font-size="11" letter-spacing="2" fill="{c['muted']}">LAST 26 WEEKS · {active} ACTIVE DAYS · BEST DAY {busiest[1]}</text>
{heat}
<g clip-path="url(#hc)"><rect x="-80" y="196" width="80" height="119" fill="url(#sh)">
  <animateTransform attributeName="transform" type="translate" from="0 0" to="600 0" dur="4s" repeatCount="indefinite"/></rect></g>
<text x="520" y="176" font-family="{MONO}" font-size="11" letter-spacing="2" fill="{c['muted']}">TOP LANGUAGES · BY REPO COUNT</text>
{lang_svg}
<text x="28" y="338" font-family="{MONO}" font-size="10" fill="{c['muted']}" opacity="0.8">self-hosted · generated by scripts/gen_stats.py from public data</text>
</svg>
'''


def main():
    series = parse_contributions()
    cur, longest = streaks(series)
    followers, repos = parse_profile()
    langs = parse_languages()
    os.makedirs(OUT, exist_ok=True)
    for t in THEMES:
        with open(os.path.join(OUT, f"stats-{t}.svg"), "w", encoding="utf-8") as f:
            f.write(build(t, series, cur, longest, followers, repos, langs))
    print(f"ok: {sum(x[1] for x in series)} contributions, streak {cur}/{longest}, repos {repos}, followers {followers}, langs {dict(langs.most_common(5))}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # leave existing files untouched
        print("stats generation failed:", e, file=sys.stderr)
        sys.exit(1)
