"""
Company Enrichment Module
Collects publicly available data about a company using:
  1. Website scraping (meta tags, About page, social links)
  2. Claude AI for intelligent analysis and gap-filling
  3. Clearbit Logo API (free, no key needed)
Gracefully degrades when data is unavailable.
"""

import os
import re
import logging
import requests
from bs4 import BeautifulSoup
logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}
TIMEOUT = 10


def _normalize_url(url: str) -> str:
    url = url.strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url.rstrip("/")


def _scrape_website(url: str) -> dict:
    """Scrape homepage and /about for key signals."""
    result = {
        "title": "",
        "description": "",
        "og_description": "",
        "keywords": "",
        "raw_text": "",
        "social_links": [],
        "logo_url": "",
    }
    if not url:
        return result

    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        result["title"] = (soup.title.string or "").strip()[:200]
        for tag in soup.find_all("meta"):
            name = (tag.get("name") or tag.get("property") or "").lower()
            content = (tag.get("content") or "").strip()
            if name in ("description", "twitter:description"):
                result["description"] = content[:500]
            elif name == "og:description":
                result["og_description"] = content[:500]
            elif name == "keywords":
                result["keywords"] = content[:300]

        # Collect social links
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if any(s in href for s in ["linkedin.com", "twitter.com", "x.com", "github.com", "youtube.com"]):
                result["social_links"].append(href)

        # Grab visible body text (limit to avoid huge payloads)
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()
        raw = " ".join(soup.get_text(separator=" ").split())
        result["raw_text"] = raw[:3000]

    except Exception as e:
        logger.warning(f"Homepage scrape failed for {url}: {e}")

    # Try /about page for extra context
    try:
        about_url = url + "/about"
        resp2 = requests.get(about_url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        if resp2.status_code == 200:
            soup2 = BeautifulSoup(resp2.text, "lxml")
            for tag in soup2(["script", "style", "nav", "footer"]):
                tag.decompose()
            about_text = " ".join(soup2.get_text(separator=" ").split())
            result["raw_text"] += " " + about_text[:2000]
    except Exception:
        pass

    return result


def _get_logo_url(company: str, website: str) -> str:
    """Use Clearbit Logo API (free, no key) as primary; favicon as fallback."""
    if website:
        try:
            domain = re.sub(r"https?://", "", website).split("/")[0]
            return f"https://logo.clearbit.com/{domain}"
        except Exception:
            pass
    return ""
