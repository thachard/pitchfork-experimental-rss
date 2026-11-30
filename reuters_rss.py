#!/usr/bin/env python3
"""
Reuters – Canada / World / Business RSS Feed Generator
-------------------------------------------------------
Reuters blocks scrapers (DataDome), so this reads Google News RSS searches
restricted to reuters.com sections and rewrites them as clean feeds.

Usage:
    pip install feedparser googlenewsdecoder
    python reuters_rss.py
"""

import feedparser
try:
    from googlenewsdecoder import gnewsdecoder
except ImportError:
    gnewsdecoder = None
from datetime import datetime, timezone
from urllib.parse import quote
import re
import sys

MAX_ARTICLES = 100
WINDOW = "7d"  # only articles from the last 7 days

# Edit the site: paths if a section URL differs.
SECTIONS = [
    {"name": "Canada",   "path": "reuters.com/world/canada", "output": "reuters_canada_feed.xml"},
    {"name": "World",    "path": "reuters.com/world",        "output": "reuters_world_feed.xml"},
    {"name": "Business", "path": "reuters.com/business",     "output": "reuters_business_feed.xml"},
]


def gnews_url(path):
    q = quote(f"site:{path} when:{WINDOW}")
    return f"https://news.google.com/rss/search?q={q}&hl=en-CA&gl=CA&ceid=CA:en"


def escape_xml(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace('"', "&quot;").replace("'", "&apos;"))


def resolve_link(url):
    """Resolve a Google News redirect to the real Reuters URL; fall back to the original."""
    if gnewsdecoder is None:
        if not getattr(resolve_link, "_warned", False):
            print("  WARNING: googlenewsdecoder is not installed; keeping Google links. "
                  "Add it to the pip install step.", file=sys.stderr)
            resolve_link._warned = True
        return url
    try:
        result = gnewsdecoder(url, interval=1)
        if (result.get("success") or result.get("status")) and result.get("decoded_url"):
            return result["decoded_url"]
        if not getattr(resolve_link, "_dumped", False):
            print(f"    FIRST FAILURE full result: {result}", file=sys.stderr)
            print(f"    URL was: {url}", file=sys.stderr)
            resolve_link._dumped = True
    except Exception as e:
        print(f"    Decode error: {e}", file=sys.stderr)
    return url


def fetch_section(section):
    url = gnews_url(section["path"])
    print(f"Fetching {section['name']}: {url}")
    feed = feedparser.parse(url)
    if feed.bozo and not feed.entries:
        print(f"  Feed error: {feed.bozo_exception}", file=sys.stderr)
        return []

    articles = []
    for e in feed.entries:
        title = re.sub(r"\s+-\s+Reuters\s*$", "", e.get("title", "").strip())
        link = e.get("link", "").strip()
        if not title or not link or not e.get("published_parsed"):
            continue
        dt = datetime(*e.published_parsed[:6], tzinfo=timezone.utc)
        articles.append({"title": title, "link": link, "pubDate": dt})

    articles.sort(key=lambda a: a["pubDate"], reverse=True)
    articles = articles[:MAX_ARTICLES]
    print(f"  Found {len(articles)} articles. Resolving direct links...")
    for a in articles:
        a["link"] = resolve_link(a["link"])
    direct = sum(1 for a in articles if "news.google.com" not in a["link"])
    print(f"  Resolved {direct}/{len(articles)} to direct Reuters links.")
    return articles


def write_feed(section, articles):
    now = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    page = f"https://www.{section['path']}/"
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        '  <channel>',
        f'    <title>Reuters \u2013 {escape_xml(section["name"])}</title>',
        f'    <link>{page}</link>',
        f'    <description>Reuters {escape_xml(section["name"])} news.</description>',
        '    <language>en</language>',
        f'    <lastBuildDate>{now}</lastBuildDate>',
        f'    <atom:link href="{page}" rel="self" type="application/rss+xml"/>',
    ]
    for a in articles:
        lines += [
            '    <item>',
            f'      <title>{escape_xml(a["title"])}</title>',
            f'      <link>{escape_xml(a["link"])}</link>',
            f'      <guid isPermaLink="{"false" if "news.google.com" in a["link"] else "true"}">{escape_xml(a["link"])}</guid>',
            f'      <pubDate>{a["pubDate"].strftime("%a, %d %b %Y %H:%M:%S +0000")}</pubDate>',
            '    </item>',
        ]
    lines += ['  </channel>', '</rss>']
    with open(section["output"], "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"  Wrote {section['output']}")


if __name__ == "__main__":
    failures = 0
    for section in SECTIONS:
        articles = fetch_section(section)
        if articles:
            write_feed(section, articles)
        else:
            failures += 1
    if failures == len(SECTIONS):
        sys.exit(1)
