"""
Linkuo marketplace wrapper — bulk price lookup for link gap candidates.

IMPORTANT: Credentials are read from env vars LINKUO_EMAIL and LINKUO_PASSWORD.
Never hardcode credentials in this file or in config files.
"""

import os
import re
import requests
from bs4 import BeautifulSoup


class LinkuoWrapper:
    BASE_URL = "https://app.linkuo.io"
    LOGIN_URL = f"{BASE_URL}/login"
    COMPARATOR_URL = f"{BASE_URL}/account/mediacomparator"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        })
        self.csrf_token = None
        self.logged_in = False

    def _get_csrf_token(self, url: str) -> str:
        resp = self.session.get(url)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        token_input = soup.find("input", {"name": "_token"})
        if token_input:
            self.csrf_token = token_input["value"]
            return self.csrf_token
        xsrf = self.session.cookies.get("XSRF-TOKEN")
        if xsrf:
            self.csrf_token = requests.utils.unquote(xsrf)
            return self.csrf_token
        raise RuntimeError("Cannot get CSRF token from Linkuo")

    def login(self, email: str = None, password: str = None) -> bool:
        """Login to Linkuo. Credentials come from env if not provided."""
        email = email or os.getenv("LINKUO_EMAIL")
        password = password or os.getenv("LINKUO_PASSWORD")

        if not email or not password:
            raise ValueError(
                "Linkuo credentials not provided. "
                "Set LINKUO_EMAIL and LINKUO_PASSWORD environment variables."
            )

        print("🔐 Logging into Linkuo...")
        self._get_csrf_token(self.LOGIN_URL)

        resp = self.session.post(
            self.LOGIN_URL,
            data={
                "_token": self.csrf_token,
                "email": email,
                "password": password,
            },
            allow_redirects=True,
        )

        if "dashboard" in resp.url or resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            welcome = soup.find("h1")
            if welcome and "Bienvenido" in welcome.text:
                self.logged_in = True
                print(f"✅ Login successful: {welcome.text.strip()}")
                return True

        print("❌ Login failed")
        return False

    def search_media(self, domains: list[str], **kwargs) -> list[dict]:
        """Bulk search for media pricing. Max 500 domains per batch."""
        if not self.logged_in:
            raise RuntimeError("Must login first")
        if len(domains) > 500:
            raise ValueError("Max 500 domains per batch")

        self._get_csrf_token(self.COMPARATOR_URL)
        domains_text = "\n".join(domains)
        print(f"🔍 Searching {len(domains)} domains in Linkuo...")

        data = {
            "_token": self.csrf_token,
            "domains": domains_text,
            "searchin[]": kwargs.get("search_in", "url"),
            "tld[]": kwargs.get("tld", "all"),
            "category[]": kwargs.get("category", "all"),
            "country[]": kwargs.get("country", "all"),
            "lang[]": kwargs.get("lang", "all"),
            "min_price": kwargs.get("min_price", ""),
            "max_price": kwargs.get("max_price", ""),
            "min_traffic": kwargs.get("min_traffic", ""),
            "max_traffic": kwargs.get("max_traffic", ""),
            "sort_by": kwargs.get("sort_by", "domain"),
            "sort": kwargs.get("sort", "asc"),
            "min_moz_da": "", "max_moz_da": "",
            "min_majestic_cf": "", "max_majestic_cf": "",
            "min_majestic_tf": "", "max_majestic_tf": "",
            "min_ahrefs_dr": "", "max_ahrefs_dr": "",
            "min_sistrix_iv": "", "max_sistrix_iv": "",
            "min_obl": "", "max_obl": "",
        }

        resp = self.session.post(self.COMPARATOR_URL, data=data)
        resp.raise_for_status()
        return self._parse_results(resp.text)

    @staticmethod
    def _parse_results(html: str) -> list[dict]:
        soup = BeautifulSoup(html, "html.parser")
        results = []

        result_card = soup.find("div", class_="card border-0 shadow-sm mt-3")
        if not result_card:
            return []

        table = result_card.find("table")
        if not table:
            return []
        tbody = table.find("tbody")
        if not tbody:
            return []

        rows = tbody.find_all("tr")
        i = 0
        while i < len(rows):
            data_row = rows[i]
            cells = data_row.find_all("td")
            if len(cells) < 8:
                i += 1
                continue

            domain = cells[0].get_text(strip=True)
            traffic = cells[1].get_text(strip=True)
            moz_da = cells[2].get_text(strip=True)
            ahrefs_dr = cells[4].get_text(strip=True)
            price_raw = cells[7].get_text(strip=True)
            price_match = re.search(r"([\d,.]+)\s*€", price_raw)
            price_min = price_match.group(0) if price_match else price_raw

            result = {
                "dominio": domain,
                "trafico": traffic,
                "moz_da": moz_da,
                "ahrefs_dr": ahrefs_dr,
                "precio_min": price_min,
                "plataformas": [],
            }

            # Look for platform details (next hidden row)
            if i + 1 < len(rows):
                platform_row = rows[i + 1]
                if "d-none" in platform_row.get("class", []):
                    for pc in platform_row.find_all("div", class_="card"):
                        header = pc.find("div", class_="card-header") or pc.find(class_="card-header")
                        price_el = pc.find("div", class_="fs-3")
                        link = pc.find("a")
                        badge = pc.find("span", class_="badge")
                        result["plataformas"].append({
                            "nombre": header.get_text(strip=True) if header else "Unknown",
                            "precio": price_el.get_text(strip=True) if price_el else "N/A",
                            "url": link["href"] if link and link.get("href") else "",
                            "tipo_enlace": badge.get_text(strip=True) if badge else "",
                        })
                    i += 2
                else:
                    i += 1
            else:
                i += 1

            results.append(result)

        return results
