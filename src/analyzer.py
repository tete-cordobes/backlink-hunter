"""
Link gap analyzer — categorizes referring domains and finds opportunities.
"""

import csv
import json
import os
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path


# ─── MEGA-PLATFORMS: embedded mentions that are NOT real backlinks ───
MEGA_PLATFORMS = {
    # Search / Tech giants
    "google.com", "youtube.com", "bing.com", "yahoo.com", "yandex.ru",
    "apple.com", "microsoft.com", "amazon.com", "facebook.com", "instagram.com",
    "twitter.com", "x.com", "linkedin.com", "tiktok.com", "pinterest.com",
    "whatsapp.com", "t.me", "telegram.org", "snapchat.com",
    # CDN / Infrastructure
    "googleusercontent.com", "gstatic.com", "cloudflare.com", "cloudfront.net",
    "cloudinary.com", "imgix.net", "akamaihd.net", "fbcdn.net", "ytimg.com",
    "firebase.com", "firebaseapp.com", "web.app", "vercel.app", "netlify.app",
    "netlify.com", "vercel.com", "heroku.com", "github.io", "gitlab.io",
    "s3.amazonaws.com", "goo.gl", "bit.ly", "tinyurl.com",
    # Code/dev platforms
    "github.com", "gitlab.com", "bitbucket.org", "wikipedia.org", "wikidata.org",
    "w3.org", "mozilla.org", "nodejs.org", "npmjs.com",
    # Wikis / Reference
    "wikipedia.org", "wiktionary.org", "archive.org",
    # Common SaaS used as tools
    "wordpress.org", "wordpress.com", "wp.com", "gravatar.com", "disqus.com",
    "wix.com", "squarespace.com", "webflow.io", "webflow.com",
    "shopify.com", "bigcommerce.com", "magento.com", "prestashop.com",
    "woocommerce.com", "mailchimp.com", "mailerlite.com", "sendgrid.com",
    "hubspot.com", "intercom.com", "zendesk.com",
    "salesforce.com", "slack.com", "trello.com", "atlassian.com", "asana.com",
    "notion.so", "airtable.com", "monday.com", "clickup.com",
    "calendly.com", "typeform.com", "jotform.com", "surveymonkey.com",
    "zoom.us", "loom.com", "dropbox.com",
    "stripe.com", "paypal.com",
    # Content platforms (own content, not link target)
    "medium.com", "substack.com", "beehiiv.com", "dev.to",
    # Social/UGC
    "reddit.com", "quora.com", "stackoverflow.com",
    # Review/directory (register, not get linked)
    "g2.com", "capterra.com", "getapp.com", "softwareadvice.com",
    "trustpilot.com", "producthunt.com", "yelp.com",
    # Cookie/compliance
    "cookiebot.com", "cookiedatabase.org", "iubenda.com", "cookiehub.net",
    # Other embedded services
    "twilio.com", "sendbird.com", "agora.io",
    "adobe.com", "spotify.com", "behance.net", "dribbble.com",
    "canva.com", "figma.com", "lucidchart.com",
    # Newswire
    "prnewswire.com", "globenewswire.com", "businesswire.com",
    # Map services
    "openstreetmap.org",
    # Google specific
    "accounts.google.com", "sites.google.com", "blogger.com", "blogspot.com",
    # Browsers/Tools
    "chrome.google.com",
    # European/Gov
    "europa.eu", "who.int", "un.org", "unesco.org",
    # Common platforms
    "crunchbase.com", "angel.co", "wellfound.com", "teamtailor.com",
    "ycombinator.com", "hackernoon.com", "techcrunch.com", "thenextweb.com",
    "themeforest.net", "envato.com", "creativemarket.com",
    "pexels.com", "unsplash.com", "pixabay.com", "shutterstock.com",
}


# ─── PBN detection patterns ───
PBN_PATTERNS = [
    r"blogs?\.com$",
    r"tech\.com$",
    r"research\.com$",
    r".*blogs\..*\.com$",
    r"blogs\.(?!uv|cdc|nih)",  # exclude known legit blogs subdomains
]


# ─── Default semantic categories ───
DEFAULT_CATEGORIES = {
    "ai_chatbot": [
        "chatbot", "-ai", "ai-", "gpt", "llm", "conversational", "voicebot",
        "asistente", "bot", "whatsapp", "automation", "openai", "anthropic",
        "dialogflow", "aimultiple", "aithority", "aijourn",
    ],
    "customer_service": [
        "customerservice", "customer-service", "helpdesk", "help-desk",
        "atencioncliente", "soporte", "support", "crm", "ticket",
        "callcenter", "contactcenter", "contact-center",
    ],
    "saas": [
        "saas", "software", "platform", "cloud", "tecnologia", "tech",
        "digital", "startup",
    ],
    "marketing": [
        "marketing", "seo", "growth", "content", "inbound", "ads",
        "ecommerce", "shop", "commerce",
    ],
    "business": [
        "business", "negocio", "empresa", "b2b", "enterprise",
        "emprendedor", "pymes", "sme", "venta", "sales",
    ],
    "tech_general": [
        "blog", "news", "review", "press", "media", "innovation",
    ],
}


def is_mega_platform(domain: str) -> bool:
    if domain in MEGA_PLATFORMS:
        return True
    return any(domain.endswith("." + m) for m in MEGA_PLATFORMS)


def is_pbn(domain: str) -> bool:
    d = domain.lower()
    return any(re.search(p, d) for p in PBN_PATTERNS)


def classify(domain: str, categories: dict) -> str:
    domain_lower = domain.lower()

    spam_tlds = [".site", ".xyz", ".online", ".click", ".download"]
    if any(domain_lower.endswith(t) for t in spam_tlds):
        if any(kw in domain_lower for kw in ["seo", "backlink", "pbn"]):
            return "spam"

    for category, keywords in categories.items():
        if any(kw in domain_lower for kw in keywords):
            return category

    return "unknown"


def parse_row(row: dict) -> dict:
    parts = row.get("parts", [])
    domain = row.get("domain", "").lower()

    numbers = []
    flags = []
    for p in parts[1:]:
        if p in ("SPAM", "Nuevo", "Perdido"):
            flags.append(p)
            continue
        clean = p.replace(",", "").replace(".", "").strip()
        if clean.isdigit() and len(clean) <= 15:
            numbers.append(int(clean))

    dr = None
    for n in numbers:
        if 0 <= n <= 100:
            dr = n
            break

    return {
        "domain": domain,
        "dr": dr,
        "numbers": numbers[:7],
        "is_spam": "SPAM" in flags,
    }


class LinkGapAnalyzer:
    def __init__(
        self,
        refdomains_dir: Path,
        target_domain: str,
        output_dir: Path,
        min_dr: int = 25,
        exclude_mega_platforms: bool = True,
        exclude_pbn: bool = True,
        categories: dict = None,
        category_weights: dict = None,
    ):
        self.refdomains_dir = Path(refdomains_dir)
        self.target_domain = target_domain.lower()
        self.output_dir = Path(output_dir) / "analysis"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.min_dr = min_dr
        self.exclude_mega = exclude_mega_platforms
        self.exclude_pbn_flag = exclude_pbn
        self.categories = categories or DEFAULT_CATEGORIES
        self.weights = category_weights or {
            "ai_chatbot": 3.0, "customer_service": 2.5, "saas": 2.0,
            "marketing": 1.8, "business": 1.5, "tech_general": 1.2,
            "unknown": 0.8,
        }

    def load_data(self) -> dict:
        data = {}
        for f in self.refdomains_dir.glob("*.json"):
            try:
                d = json.loads(f.read_text())
                data[d["domain"]] = d
            except Exception as e:
                print(f"  ⚠️  Could not load {f.name}: {e}")
        return data

    def analyze(self) -> list[dict]:
        all_data = self.load_data()

        # Build target refdomains set
        target_rd = set()
        target_data = all_data.get(self.target_domain, {})
        for row in target_data.get("rows", []):
            target_rd.add(row["domain"].lower())
        print(f"\n📊 {self.target_domain}: {len(target_rd)} referring domains")

        # Index all competitor refdomains
        refdomain_index = defaultdict(
            lambda: {"linking_to": set(), "dr_values": [], "is_spam": False, "best_row": None}
        )

        total_rows = 0
        for competitor, info in all_data.items():
            if competitor == self.target_domain:
                continue
            for row in info.get("rows", []):
                total_rows += 1
                parsed = parse_row(row)
                rd = parsed["domain"]
                idx = refdomain_index[rd]
                idx["linking_to"].add(competitor)
                if parsed["dr"] is not None:
                    idx["dr_values"].append(parsed["dr"])
                if parsed["is_spam"]:
                    idx["is_spam"] = True
                if not idx["best_row"] or (
                    parsed["dr"] and (not idx["best_row"]["dr"] or parsed["dr"] > idx["best_row"]["dr"])
                ):
                    idx["best_row"] = parsed

        print(f"📊 Processed {total_rows} rows, {len(refdomain_index)} unique refdomains")

        # Filter
        link_gaps = []
        excluded = defaultdict(int)
        for rd, info in refdomain_index.items():
            if rd in target_rd:
                excluded["already_linked"] += 1
                continue
            if info["is_spam"]:
                excluded["spam"] += 1
                continue
            if self.exclude_mega and is_mega_platform(rd):
                excluded["mega_platform"] += 1
                continue
            if self.exclude_pbn_flag and is_pbn(rd):
                excluded["pbn"] += 1
                continue

            parsed = info["best_row"]
            if not parsed:
                continue
            dr = parsed["dr"] or 0
            if dr < self.min_dr:
                excluded["low_dr"] += 1
                continue

            category = classify(rd, self.categories)
            if category == "spam":
                excluded["classified_spam"] += 1
                continue

            weight = self.weights.get(category, 1.0)
            competitors_count = len(info["linking_to"])
            score = dr * competitors_count * weight

            link_gaps.append({
                "domain": rd,
                "dr": dr,
                "category": category,
                "competitors_count": competitors_count,
                "competitors": sorted(info["linking_to"]),
                "score": round(score, 1),
                "raw_metrics": parsed.get("numbers", [])[:5],
            })

        print(f"\n📉 Excluded:")
        for k, v in excluded.items():
            print(f"   - {k:18}: {v}")

        link_gaps.sort(key=lambda x: x["score"], reverse=True)
        print(f"\n✨ ACTIONABLE link gaps: {len(link_gaps)}")

        return link_gaps

    def export(self, link_gaps: list[dict]) -> tuple[Path, Path]:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        json_file = self.output_dir / f"link_gaps_{timestamp}.json"
        json_file.write_text(json.dumps(link_gaps, indent=2, ensure_ascii=False))

        csv_file = self.output_dir / f"link_gaps_{timestamp}.csv"
        with csv_file.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "Rank", "Domain", "DR", "Category", "Score",
                "Competitors #", "Competitors", "Metrics"
            ])
            for i, gap in enumerate(link_gaps, 1):
                writer.writerow([
                    i, gap["domain"], gap["dr"], gap["category"], gap["score"],
                    gap["competitors_count"],
                    ", ".join(gap["competitors"][:8]),
                    " | ".join(str(n) for n in gap["raw_metrics"]),
                ])

        return json_file, csv_file
