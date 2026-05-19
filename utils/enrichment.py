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
import json
import logging
import requests
from bs4 import BeautifulSoup
logger = logging.getLogger(__name__)

def _claude_client():
    """Lazy Anthropic client — only when ANTHROPIC_API_KEY is set."""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        return None
    from anthropic import Anthropic
    return Anthropic(api_key=api_key)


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


def _scrape_based_enrich(lead: dict, scraped: dict) -> dict:
    """Build structured report fields from scraped site data when AI is unavailable."""
    company = lead["company"]
    industry = lead.get("industry") or "their sector"
    role = lead.get("role") or "your team"
    pain = lead.get("pain_points") or ""

    desc = (
        scraped.get("description")
        or scraped.get("og_description")
        or scraped.get("title")
        or ""
    ).strip()
    title = (scraped.get("title") or "").strip()

    if desc:
        company_summary = (
            f"{company} — {desc[:400]}"
            if company.lower() not in desc.lower()[:80]
            else desc[:500]
        )
    elif title:
        company_summary = f"{company} ({title}) operates in the {industry} space."
    else:
        company_summary = (
            f"{company} is a {industry} organization. "
            f"We prepared this brief using the details you shared at intake."
        )

    pain_lower = pain.lower()
    challenges = []
    if pain:
        challenges.append(f"Addressing: {pain}")
    challenges.extend([
        "Scaling personalized outreach without adding headcount",
        "Turning operational data into timely client-facing insights",
        "Reducing manual research before every sales conversation",
    ])

    opportunities = []
    if "lead" in pain_lower or "follow" in pain_lower or "outreach" in pain_lower:
        opportunities.append({
            "area": "Lead intake & follow-up",
            "opportunity": "Automate enrichment, audit PDFs, and personalized first-touch emails on form submit",
            "impact": "Same-day, on-brand responses for every inbound lead",
        })
    if "report" in pain_lower or "audit" in pain_lower:
        opportunities.append({
            "area": "Reporting & audits",
            "opportunity": "Generate domain-specific audit packs from public signals + CRM context",
            "impact": "Hours saved per prospect; consistent executive-ready deliverables",
        })
    if not opportunities:
        opportunities = [
            {
                "area": "Lead operations",
                "opportunity": "End-to-end intake → research → PDF → email with zero manual steps",
                "impact": "Faster time-to-first-value for inbound prospects",
            },
            {
                "area": "Client intelligence",
                "opportunity": "Continuous company monitoring and refreshed talking points",
                "impact": "Sharper discovery calls and higher reply rates",
            },
            {
                "area": "Workflow automation",
                "opportunity": "Connect forms, enrichment, document generation, and delivery",
                "impact": "Team capacity redirected to closing, not admin",
            },
        ]

    hook_parts = [f"Hi {lead['name'].split()[0]},"]
    if desc:
        hook_parts.append(
            f"After reviewing {company}'s positioning — {desc[:220].rstrip('.')} — "
            f"we mapped a few high-impact automation opportunities for {role}."
        )
    elif pain:
        hook_parts.append(
            f"Based on what you shared about {pain[:120]}, "
            f"we put together a tailored intelligence brief for {company}."
        )
    else:
        hook_parts.append(
            f"We prepared a focused automation intelligence brief for {company} "
            f"to support your next growth initiatives."
        )

    confidence = "medium" if desc or scraped.get("raw_text") else "low"
    if scraped.get("raw_text") and len(scraped["raw_text"]) > 500:
        confidence = "medium-high"

    return {
        "company_summary": company_summary,
        "industry": lead.get("industry") or "Not publicly available",
        "target_customers": "Inferred from website positioning and sector signals",
        "key_value_proposition": desc[:200] if desc else f"Growth and efficiency for {industry} teams",
        "estimated_size": "SMB to mid-market (inferred from public footprint)",
        "likely_tech_stack": ["Web", "CRM", "Email automation", "Analytics"],
        "business_model": "B2B services / SaaS (inferred)",
        "key_challenges": challenges[:3],
        "ai_automation_opportunities": opportunities[:3],
        "competitive_context": (
            f"Organizations like {company} in {industry} increasingly compete on speed-to-insight "
            f"and personalized first impressions."
        ),
        "personalized_hook": " ".join(hook_parts),
        "recommended_next_steps": [
            f"Pilot automated intake → report delivery for {company}",
            "Integrate with your existing form or CRM webhook",
            "Review ROI on manual research hours reclaimed per lead",
        ],
        "data_confidence": confidence,
        "_enrichment_source": "scrape",
    }


def _ai_enrich(lead: dict, scraped: dict) -> dict:
    prompt = f"""
You are a B2B business analyst. Based on the information below about a company, 
produce a structured JSON analysis to power a personalized outreach report.

## Lead Info
- Company: {lead['company']}
- Website: {lead.get('website', 'not provided')}
- Industry: {lead.get('industry', 'not provided')}
- Contact name: {lead['name']}
- Contact role: {lead.get('role', 'not provided')}
- Pain points mentioned: {lead.get('pain_points', 'not provided')}

## Scraped Website Data
- Page title: {scraped.get('title', '')}
- Meta description: {scraped.get('description', '')}
- OG description: {scraped.get('og_description', '')}
- Keywords: {scraped.get('keywords', '')}
- Raw text (first 3000 chars): {scraped.get('raw_text', '')[:2000]}

## Instructions
Return ONLY a valid JSON object with these exact keys. Infer from context; if truly unknown say "Not publicly available".

{{
  "company_summary": "2-3 sentence professional description of what the company does",
  "industry": "primary industry/sector",
  "target_customers": "who they serve (B2B/B2C, verticals, company sizes)",
  "key_value_proposition": "their core value prop in one sentence",
  "estimated_size": "startup / SMB / mid-market / enterprise (infer from signals)",
  "likely_tech_stack": ["list", "of", "likely", "technologies", "or", "tools"],
  "business_model": "SaaS / services / e-commerce / marketplace / etc.",
  "key_challenges": [
    "Challenge 1 likely faced by this type of company",
    "Challenge 2",
    "Challenge 3"
  ],
  "ai_automation_opportunities": [
    {{
      "area": "Process area",
      "opportunity": "Specific AI/automation opportunity",
      "impact": "Expected business impact"
    }},
    {{
      "area": "Process area 2",
      "opportunity": "Opportunity 2",
      "impact": "Impact 2"
    }},
    {{
      "area": "Process area 3",
      "opportunity": "Opportunity 3",
      "impact": "Impact 3"
    }}
  ],
  "competitive_context": "1-2 sentences about competitive landscape in their space",
  "personalized_hook": "A 2-3 sentence personalized opening for an outreach email, referencing their specific business",
  "recommended_next_steps": [
    "Specific next step 1 SimplifIQ could help with",
    "Specific next step 2",
    "Specific next step 3"
  ],
  "data_confidence": "high / medium / low (based on how much real data was available)"
}}

Return only the JSON. No markdown, no explanation.
"""

    client = _claude_client()
    if not client:
        logger.info("ANTHROPIC_API_KEY not set — using scrape-based enrichment")
        return _scrape_based_enrich(lead, scraped)

    try:
        resp = client.messages.create(
            model="claude-opus-4-5",
            max_tokens=1500,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = resp.content[0].text.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        data = json.loads(raw)
        data["_enrichment_source"] = "ai"
        return data
    except Exception as e:
        logger.error(f"AI enrichment failed: {e}")
        fallback = _scrape_based_enrich(lead, scraped)
        fallback["_enrichment_source"] = "scrape_fallback"
        return fallback


def enrich_company(lead: dict) -> dict:
    """Main enrichment entry point."""
    url = _normalize_url(lead.get("website", ""))
    logger.info(f"Scraping {url or '(no website provided)'}")

    scraped = _scrape_website(url)
    logo_url = _get_logo_url(lead["company"], url)
    ai_data = _ai_enrich(lead, scraped)
    source = ai_data.pop("_enrichment_source", "unknown")

    return {
        "logo_url": logo_url,
        "website_url": url,
        "scraped": scraped,
        "enrichment_source": source,
        **ai_data,
    }
