#!/usr/bin/env python3
"""Fetches public RSS feeds and writes news.json (headline + short summary + link)."""
import json, re, html, sys
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone, timedelta

EN, HI = "English", "हिन्दी"

# (source, category, feed url, language). Feed URLs can change; edit freely.
FEEDS = [
    # Times of India
    ("Times of India", "Top", "https://timesofindia.indiatimes.com/rssfeedstopstories.cms", EN),
    ("Times of India", "India", "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms", EN),
    ("Times of India", "World", "https://timesofindia.indiatimes.com/rssfeeds/296589292.cms", EN),
    ("Times of India", "Business", "https://timesofindia.indiatimes.com/rssfeeds/1898055.cms", EN),
    ("Times of India", "Sports", "https://timesofindia.indiatimes.com/rssfeeds/4719148.cms", EN),
    ("Times of India", "Entertainment", "https://timesofindia.indiatimes.com/rssfeeds/1081479906.cms", EN),
    ("Times of India", "Tech", "https://timesofindia.indiatimes.com/rssfeeds/5880659.cms", EN),
    # Hindustan Times
    ("Hindustan Times", "Top", "https://www.hindustantimes.com/feeds/rss/latest-news/rssfeed.xml", EN),
    ("Hindustan Times", "India", "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml", EN),
    ("Hindustan Times", "World", "https://www.hindustantimes.com/feeds/rss/world-news/rssfeed.xml", EN),
    ("Hindustan Times", "Business", "https://www.hindustantimes.com/feeds/rss/business/rssfeed.xml", EN),
    ("Hindustan Times", "Sports", "https://www.hindustantimes.com/feeds/rss/sports/rssfeed.xml", EN),
    ("Hindustan Times", "Entertainment", "https://www.hindustantimes.com/feeds/rss/entertainment/rssfeed.xml", EN),
    ("Hindustan Times", "Education", "https://www.hindustantimes.com/feeds/rss/education/rssfeed.xml", EN),
    # Economic Times
    ("Economic Times", "Top", "https://economictimes.indiatimes.com/rssfeedstopstories.cms", EN),
    ("Economic Times", "Business", "https://economictimes.indiatimes.com/industry/rssfeeds/13352306.cms", EN),
    ("Economic Times", "Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", EN),
    ("Economic Times", "Tech", "https://economictimes.indiatimes.com/tech/rssfeeds/13357270.cms", EN),
    # The Hindu
    ("The Hindu", "India", "https://www.thehindu.com/news/national/feeder/default.rss", EN),
    ("The Hindu", "World", "https://www.thehindu.com/news/international/feeder/default.rss", EN),
    ("The Hindu", "Business", "https://www.thehindu.com/business/feeder/default.rss", EN),
    ("The Hindu", "Sports", "https://www.thehindu.com/sport/feeder/default.rss", EN),
    ("The Hindu", "Science", "https://www.thehindu.com/sci-tech/science/feeder/default.rss", EN),
    ("The Hindu", "Education", "https://www.thehindu.com/education/feeder/default.rss", EN),
    # NDTV
    ("NDTV", "Top", "https://feeds.feedburner.com/ndtvnews-top-stories", EN),
    ("NDTV", "India", "https://feeds.feedburner.com/ndtvnews-india-news", EN),
    ("NDTV", "World", "https://feeds.feedburner.com/ndtvnews-world-news", EN),
    ("NDTV", "Sports", "https://feeds.feedburner.com/ndtvsports-latest", EN),
    # Indian Express
    ("Indian Express", "Top", "https://indianexpress.com/feed/", EN),
    ("Indian Express", "India", "https://indianexpress.com/section/india/feed/", EN),
    ("Indian Express", "World", "https://indianexpress.com/section/world/feed/", EN),
    ("Indian Express", "Business", "https://indianexpress.com/section/business/feed/", EN),
    # Business papers
    ("Mint", "Business", "https://www.livemint.com/rss/news", EN),
    ("Mint", "Markets", "https://www.livemint.com/rss/markets", EN),
    ("Mint", "Tech", "https://www.livemint.com/rss/technology", EN),
    ("Business Standard", "Top", "https://www.business-standard.com/rss/home_page_top_stories.rss", EN),
    ("Business Standard", "Markets", "https://www.business-standard.com/rss/markets-106.rss", EN),
    ("Moneycontrol", "Markets", "https://www.moneycontrol.com/rss/latestnews.xml", EN),
    # Sports
    ("ESPNcricinfo", "Sports", "https://www.espncricinfo.com/rss/content/story/feeds/0.xml", EN),
    # International
    ("BBC News", "World", "https://feeds.bbci.co.uk/news/world/rss.xml", EN),
    ("BBC News", "Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", EN),
    ("BBC News", "Health", "https://feeds.bbci.co.uk/news/health/rss.xml", EN),
    ("Al Jazeera", "World", "https://www.aljazeera.com/xml/rss/all.xml", EN),
    # Hindi
    ("BBC हिन्दी", "Top", "https://feeds.bbci.co.uk/hindi/rss.xml", HI),
    ("BBC हिन्दी", "India", "https://feeds.bbci.co.uk/hindi/india/rss.xml", HI),
    ("BBC हिन्दी", "World", "https://feeds.bbci.co.uk/hindi/international/rss.xml", HI),
    ("BBC हिन्दी", "Sports", "https://feeds.bbci.co.uk/hindi/sport/rss.xml", HI),
]

MAX_PER_FEED = 25
SUMMARY_CHARS = 220
KEEP_DAYS = 3


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_date(s):
    if not s:
        return datetime.now(timezone.utc)
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return datetime.now(timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (NewsAggregator)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def load_feed(feed):
    source, category, url, lang = feed
    try:
        return feed, ET.fromstring(fetch(url))
    except Exception as e:
        print(f"SKIP {source}/{category}: {e}", file=sys.stderr)
        return feed, None


def norm(title):
    return re.sub(r"[^\w]+", "", title.lower())


def main():
    cutoff = datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(load_feed, FEEDS))

    items, seen_links, seen_titles = [], set(), set()
    for (source, category, url, lang), root in results:
        if root is None:
            continue
        count = 0
        for it in root.iter("item"):
            title = clean(it.findtext("title"))
            link = (it.findtext("link") or "").strip()
            key = norm(title)
            if not title or not link or link in seen_links or key in seen_titles:
                continue
            published = parse_date(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date"))
            if published < cutoff:
                continue
            seen_links.add(link)
            seen_titles.add(key)
            summary = clean(it.findtext("description"))
            if len(summary) > SUMMARY_CHARS:
                summary = summary[:SUMMARY_CHARS].rsplit(" ", 1)[0] + "…"
            items.append({
                "title": title,
                "summary": summary,
                "link": link,
                "source": source,
                "category": category,
                "lang": lang,
                "published": published.isoformat(),
            })
            count += 1
            if count >= MAX_PER_FEED:
                break

    items.sort(key=lambda x: x["published"], reverse=True)
    out = {"generated": datetime.now(timezone.utc).isoformat(), "items": items}
    with open("news.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"Wrote {len(items)} items")


if __name__ == "__main__":
    main()
