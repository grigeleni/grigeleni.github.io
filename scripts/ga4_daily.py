"""Daily traffic report for grigeleni.github.io, built by GitHub Actions.

Reads the last 28 days from the Google Analytics Data API with a read-only
service account, saves the raw numbers to data/traffic.json and writes
traffic.html. If the API call fails, nothing is overwritten: the last good page
stays online and the workflow run fails loudly.

Env: GA4_PROPERTY_ID, GOOGLE_APPLICATION_CREDENTIALS (path to the key file).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "traffic.json"
PAGE = ROOT / "traffic.html"
DAYS = 28


def fetch(property_id: str) -> dict:
    from google.analytics.data_v1beta import BetaAnalyticsDataClient
    from google.analytics.data_v1beta.types import DateRange, Dimension, Metric, OrderBy, RunReportRequest

    client = BetaAnalyticsDataClient()
    prop = f"properties/{property_id}"
    rng = [DateRange(start_date=f"{DAYS}daysAgo", end_date="yesterday")]

    def run(dims, mets, order=None, limit=0):
        req = RunReportRequest(property=prop, date_ranges=rng, dimensions=[Dimension(name=d) for d in dims],
                               metrics=[Metric(name=m) for m in mets], limit=limit or None,
                               order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name=order), desc=True)] if order else None)
        res = client.run_report(req)
        return [[v.value for v in r.dimension_values] + [float(v.value) for v in r.metric_values] for r in res.rows]

    return {
        "daily": sorted(run(["date"], ["activeUsers", "sessions", "screenPageViews"])),
        "pages": run(["pagePath"], ["screenPageViews", "activeUsers"], "screenPageViews", 8),
        "sources": run(["sessionDefaultChannelGroup"], ["sessions"], "sessions", 6),
        "countries": run(["country"], ["activeUsers"], "activeUsers", 6),
    }


PAGE_NAMES = {"/": "CV", "/index.html": "CV", "/portfolio.html": "Portfolio", "/agents.html": "AI agents write-up",
              "/job-search.html": "Job search page", "/traffic.html": "This page", "/monogram.html": "Monogram"}


def tidy(d: dict) -> dict:
    """Fold "/" into the CV page, and label unknown countries."""
    pages = {}
    for path, views, users in d["pages"]:
        key = "/index.html" if path == "/" else path
        v, u = pages.get(key, (0, 0))
        pages[key] = (v + views, u + users)
    d = dict(d, pages=sorted(([k, v, u] for k, (v, u) in pages.items()), key=lambda r: -r[1]))
    d["countries"] = [[c if c and c != "(not set)" else "Unknown", n] for c, n in d["countries"]]
    # one slot per day for the whole window, so a quiet day shows as an empty slot
    have = {r[0]: r for r in d["daily"]}
    end = dt.datetime.strptime(max(have), "%Y%m%d").date() if have else dt.date.today() - dt.timedelta(days=1)
    days = [(end - dt.timedelta(days=i)).strftime("%Y%m%d") for i in range(DAYS - 1, -1, -1)]
    d["daily"] = [have.get(k, [k, 0.0, 0.0, 0.0]) for k in days]
    return d


def render(d: dict, today: dt.date) -> str:
    esc = lambda v: html.escape(str(v))
    d = tidy(d)
    daily = d["daily"]
    users = [r[1] for r in daily]
    last7, prev7 = sum(users[-7:]), sum(users[-14:-7])
    change = "" if not prev7 else f"{'+' if last7 >= prev7 else ''}{round(100 * (last7 - prev7) / prev7)}% vs the week before"
    views = sum(r[3] for r in daily)
    ranked = [r for r in d["pages"] if r[0] != "/monogram.html"]  # mostly views of the logo embedded in the CV
    top_page = PAGE_NAMES.get(ranked[0][0], ranked[0][0]) if ranked else "-"

    h, bw, gap = 120, 16, 4
    vmax = max(users + [1])
    bars = []
    for i, r in enumerate(daily):
        day = dt.datetime.strptime(r[0], "%Y%m%d").date()
        n = int(r[1])
        bh = 0 if n == 0 else max(3, round(h * n / vmax))
        x = i * (bw + gap)
        bars.append(f'<g class="bar"><title>{day:%a %d.%m}: {n} visitor{"s" if n != 1 else ""}</title>'
                    f'<rect x="{x}" y="0" width="{bw}" height="{h + 4}" fill="transparent"/>'
                    + (f'<rect x="{x}" y="{h - bh}" width="{bw}" height="{bh}" rx="3"/>' if bh else "")
                    + (f'<text x="{x + bw / 2}" y="{h + 16}" text-anchor="middle">{day:%d.%m}</text>' if i % 7 == 0 else "")
                    + "</g>")
    svg_w = max(len(daily) * (bw + gap) - gap, 10)
    chart = (f'<svg viewBox="0 0 {svg_w} {h + 22}" role="img" aria-label="Visitors per day, last {DAYS} days">'
             f'<line x1="0" x2="{svg_w}" y1="{h}" y2="{h}" stroke="#d9d2c4"/>' + "".join(bars) + "</svg>")

    def table(rows, label, unit, names=None):
        if not rows:
            return '<p class="muted">No data yet.</p>'
        top = max(r[1] for r in rows) or 1
        return "".join(f'<div class="mrow"><span>{esc((names or {}).get(r[0], r[0]))}</span><div class="mtrack"><div style="width:{round(100 * r[1] / top)}%"></div></div><b>{int(r[1])}</b></div>' for r in rows)

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-DQGB65PWVB"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag('js',new Date());gtag('config','G-DQGB65PWVB');</script>
<title>Eleni Grigoriou · Site traffic, rebuilt daily</title>
<meta name="description" content="Daily traffic report for this site, pulled from the Google Analytics Data API by a scheduled GitHub Action.">
<link rel="canonical" href="https://grigeleni.github.io/traffic.html">
<link href="https://fonts.googleapis.com/css2?family=Source+Sans+3:ital,wght@0,400;0,600;0,700;1,400&display=swap" rel="stylesheet">
<style>
:root{{--text:#26324a;--muted:#667085;--line:#ebe4d7;--soft:#f5f1e8;--bg:#fbf8f2;--card:#fffdf9;--accent:#2B3A55;--rose:#c9677c;--powder:#A9C6EA}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 'Source Sans 3',system-ui,-apple-system,'Segoe UI',sans-serif}}
a{{color:var(--accent);text-decoration-color:var(--powder);text-underline-offset:3px}}
.wrap{{max-width:860px;margin:0 auto;padding:0 20px}}
.bar{{position:sticky;top:0;z-index:5;background:rgba(251,248,242,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}}
.bar .wrap{{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px 16px;min-height:56px;padding-top:8px;padding-bottom:8px}}
.bar .me{{display:flex;align-items:center;gap:10px;font-weight:600;color:var(--text);text-decoration:none}}
.bar .me img{{width:30px;height:30px;border-radius:50%;object-fit:cover}}
.bar nav a{{color:var(--muted);font-size:.92rem;padding:0;text-decoration:none}}
.bar nav{{display:flex;flex-wrap:wrap;gap:4px 20px}}
.eyebrow{{font-size:.92rem;font-weight:600;color:var(--muted);margin:48px 0 8px}}
h1{{font-family:'Source Sans 3',system-ui,-apple-system,'Segoe UI',sans-serif;font-weight:600;font-size:2.2rem;line-height:1.15;margin:0 0 12px}}
h2{{font-family:'Source Sans 3',system-ui,-apple-system,'Segoe UI',sans-serif;font-weight:600;font-size:1.2rem;margin:0 0 12px}}
.live{{display:inline-flex;align-items:center;gap:7px;font-size:.84rem;color:var(--muted);margin:4px 0 22px}}
.live i{{width:8px;height:8px;border-radius:50%;background:#8cc5a6;box-shadow:0 0 0 4px #e3f2ea}}
.tiles{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:14px}}
.tile{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}}
.tile small{{display:block;font-size:.7rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}}
.tile b{{display:block;font-family:'Source Sans 3',system-ui,-apple-system,'Segoe UI',sans-serif;font-size:1.8rem;font-weight:600;line-height:1.25;margin-top:4px}}
.tile span{{font-size:.8rem;color:var(--muted)}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:14px}} .card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px}} .full{{grid-column:1/-1}}
svg{{display:block;width:100%;height:auto;max-height:220px;overflow:visible}} svg rect{{fill:#86A9D6}} svg .bar:hover rect{{fill:#2B3A55}} svg .bar rect[fill=transparent]{{fill:transparent}}
svg text{{font:10px 'Source Sans 3',system-ui,-apple-system,'Segoe UI',sans-serif;fill:var(--muted)}}
.mrow{{display:grid;grid-template-columns:150px 1fr 36px;gap:8px;align-items:center;font-size:.88rem;margin-bottom:7px}}
.mtrack{{height:8px;border-radius:5px;background:#f1ece2}} .mtrack div{{height:100%;border-radius:5px;background:var(--accent)}} .mrow b{{text-align:right}}
.muted{{color:var(--muted)}} ul{{margin:0;padding-left:20px}} li{{margin-bottom:5px}}
footer{{color:var(--muted);font-size:.85rem;padding:28px 0 40px}}
@media (max-width:700px){{.tiles{{grid-template-columns:1fr 1fr}}.grid{{grid-template-columns:1fr}}h1{{font-size:1.8rem}}.mrow{{grid-template-columns:110px 1fr 36px}}}}
</style></head><body>
<div class="bar"><div class="wrap"><a class="me" href="index.html"><img src="photo.jpg" alt="">Eleni Grigoriou</a>
<nav><a href="index.html">Profile</a><a href="portfolio.html">Portfolio</a><a href="agents.html">AI agents</a><a href="index.html#contact">Contact</a></nav></div></div>
<main class="wrap">
<p class="eyebrow">Live side project</p>
<h1>Who visits this site</h1>
<p>The same Google Analytics export I built at work, pointed at my own site. A GitHub Action runs every morning, reads the last {DAYS} days through a read-only service account and rebuilds this page. If the API call fails, the last good page stays up and the run fails loudly.</p>
<p class="live"><i></i>Rebuilt {today:%A %d %B %Y}</p>
<div class="tiles">
  <div class="tile"><small>Visitors, last 7 days</small><b>{int(last7)}</b><span>{esc(change)}</span></div>
  <div class="tile"><small>Page views, {DAYS} days</small><b>{int(views)}</b></div>
  <div class="tile"><small>Most visited</small><b style="font-size:1.25rem">{esc(top_page)}</b></div>
</div>
<div class="grid">
  <div class="card full"><h2>Visitors per day</h2>{chart}</div>
  <div class="card"><h2>Pages</h2>{table(d["pages"], "Pages", "views", PAGE_NAMES)}</div>
  <div class="card"><h2>How people arrive</h2>{table(d["sources"], "Sources", "sessions")}</div>
  <div class="card"><h2>Countries</h2>{table(d["countries"], "Countries", "visitors")}</div>
  <div class="card"><h2>How it works</h2><ul>
    <li><b>Read only.</b> The service account has Viewer access to this one property and nothing else.</li>
    <li><b>Key kept out of the code.</b> It lives in a GitHub secret and is written to a temporary file only during the run.</li>
    <li><b>Raw data kept.</b> Every run also saves the numbers it used, so the page can be checked against its source.</li>
    <li><b>Aggregates only.</b> Google Analytics reports counts, never who a visitor is.</li>
  </ul></div>
</div>
<footer>Eleni Grigoriou · Geneva, Switzerland · <a href="agents.html">How I build these agents</a></footer>
</main></body></html>"""


def main():
    pid = os.environ.get("GA4_PROPERTY_ID", "").strip()
    if not pid.isdigit():
        sys.exit("GA4_PROPERTY_ID is missing or not a number.")
    data = fetch(pid)
    if not data["daily"]:
        sys.exit("The API returned no daily rows. Keeping the last page.")
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps({"fetched": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z", **data}, indent=1))
    PAGE.write_text(render(data, dt.date.today()), encoding="utf-8")
    print(f"traffic.html rebuilt: {len(data['daily'])} days")


if __name__ == "__main__":
    main()
