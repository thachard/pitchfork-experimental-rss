#!/usr/bin/env python3
"""
Reuters – Canada / World / Business RSS Feed Generator
-------------------------------------------------------
Scrapes Reuters section pages with Playwright and writes one feed per section.
Dates are parsed from the article URL (Reuters URLs end in -YYYY-MM-DD/).

Usage:
    pip install playwright beautifulsoup4
    playwright install chromium
    python reuters_rss.py
"""

from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from datetime import datetime, timezone
import re
import sys
import time

BASE_URL = "https://www.reuters.com"
MAX_ARTICLES = 20

# NOTE: confirm the Canada URL in your browser; edit here if it differs.
SECTIONS = [
    {"name": "Canada",   "url": f"{BASE_URL}/world/canada/", "output": "reuters_canada_feed.xml"},
    {"name": "World",    "url": f"{BASE_URL}/world/",        "output": "reuters_world_feed.xml"},
    {"name": "Business", "url": f"{BASE_URL}/business/",     "output": "reuters_business_feed.xml"},
]

DATE_IN_URL = re.compile(r"-(\d{4})-(\d{2})-(\d{2})/?$")


def escape_xml(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace('"', "&quot;").replace("'", "&apos;"))


def scrape_section(page, section):
    print(f"Fetching {section['url']} ...")
    page.goto(section["url"], wait_until="domcontentloaded", timeout=60000)
    time.sleep(5)
    html = page.content()
    soup = BeautifulSoup(html, "html.parser")

    print(f"  Page title: {soup.title.get_text(strip=True) if soup.title else None}")
    if soup.title and any(k in soup.title.get_text().lower()
                          for k in ("just a moment", "captcha", "access denied", "robot")):
        print("  Blocked by bot protection.", file=sys.stderr)
        return []

    articles, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = a["href"].split("?")[0]
        m = DATE_IN_URL.search(href)
        if not m or href in seen:
            continue

        title = a.get_text(" ", strip=True)
        if not title:
            # Title may live in a heading inside the card rather than the link
            card = a.parent
            for _ in range(4):
                if card is None:
                    break
                h = card.find(["h2", "h3", "h4"])
                if h:
                    title = h.get_text(" ", strip=True)
                    break
                card = card.parent
        if not title or len(title) < 15:
            continue

        seen.add(href)
        link = href if href.startswith("http") else BASE_URL + href
        dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        articles.append({"title": title, "link": link, "pubDate": dt})
        if len(articles) >= MAX_ARTICLES:
            break

    print(f"  Found {len(articles)} articles.")
    return articles


def write_feed(section, articles):
    now = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        '  <channel>',
        f'    <title>Reuters \u2013 {escape_xml(section["name"])}</title>',
        f'    <link>{section["url"]}</link>',
        f'    <description>Reuters {escape_xml(section["name"])} news.</description>',
        '    <language>en</language>',
        f'    <lastBuildDate>{now}</lastBuildDate>',
        f'    <atom:link href="{section["url"]}" rel="self" type="application/rss+xml"/>',
    ]
    for a in articles:
        lines += [
            '    <item>',
            f'      <title>{escape_xml(a["title"])}</title>',
            f'      <link>{escape_xml(a["link"])}</link>',
            f'      <guid isPermaLink="true">{escape_xml(a["link"])}</guid>',
            f'      <pubDate>{a["pubDate"].strftime("%a, %d %b %Y %H:%M:%S +0000")}</pubDate>',
            '    </item>',
        ]
    lines += ['  </channel>', '</rss>']
    with open(section["output"], "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"  Wrote {section['output']}")


if __name__ == "__main__":
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
            viewport={"width": 1280, "height": 800},
            locale="en-CA",
            timezone_id="America/Toronto",
        )
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', { get: () => undefined });"
        )
        for section in SECTIONS:
            # Fresh page per section (the Quietus lesson)
            page = context.new_page()
            try:
                articles = scrape_section(page, section)
            except Exception as e:
                print(f"  Error on {section['name']}: {e}", file=sys.stderr)
                articles = []
            page.close()
            if articles:
                write_feed(section, articles)
            else:
                failures += 1
            time.sleep(3)
        browser.close()

    # Only fail the step if every section failed, so one bad URL doesn't break the rest
    if failures == len(SECTIONS):
        sys.exit(1)
