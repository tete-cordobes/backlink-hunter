"""
Ahrefs referring domains scraper via CDP.

Connects to an already-running Chromium browser that you have logged into Ahrefs.
Paginates through Site Explorer > Referring Domains for each competitor.
"""

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from playwright.sync_api import sync_playwright


class AhrefsScraper:
    def __init__(
        self,
        cdp_url: str = "http://127.0.0.1:9222",
        output_dir: str = "./output",
        limit_per_page: int = 50,
        max_retries: int = 3,
        pause_between_pages: int = 3,
        pause_between_domains: int = 5,
        checkpoint_every: int = 5,
    ):
        self.cdp_url = cdp_url
        self.output_dir = Path(output_dir) / "refdomains"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.limit = limit_per_page
        self.max_retries = max_retries
        self.pause_pages = pause_between_pages
        self.pause_domains = pause_between_domains
        self.checkpoint_every = checkpoint_every

    def _domain_file(self, domain: str) -> Path:
        return self.output_dir / f"{domain.replace('.', '_').replace('/', '_')}.json"

    def _load_existing(self, domain: str) -> Optional[dict]:
        f = self._domain_file(domain)
        if f.exists():
            try:
                return json.loads(f.read_text())
            except Exception:
                return None
        return None

    def _save_checkpoint(self, domain: str, group: str, total: int, rows: list):
        """Save progress. Only overwrites if new data is better (more rows)."""
        f = self._domain_file(domain)
        if f.exists():
            try:
                existing = json.loads(f.read_text())
                if len(existing.get("rows", [])) > len(rows):
                    return
            except Exception:
                pass

        data = {
            "domain": domain,
            "group": group,
            "total": total,
            "rows": rows,
            "captured_at": datetime.now().isoformat(),
        }
        f.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    def _build_url(self, domain: str, offset: int) -> str:
        return (
            f"https://app.ahrefs.com/site-explorer/refdomains?"
            f"mode=subdomains&target={domain}%2F"
            f"&sort=Dr&sortDirection=desc"
            f"&limit={self.limit}&offset={offset}"
        )

    @staticmethod
    def _extract_from_page(page) -> dict:
        """Extract referring domains from the currently loaded page."""
        return page.evaluate(
            """() => {
            const domainAnchors = [];
            document.querySelectorAll('a[href]').forEach(a => {
                const text = a.innerText.trim();
                if (text && text.length < 80 && /^[a-z0-9][a-z0-9._-]*\\.[a-z]{2,}$/i.test(text)) {
                    domainAnchors.push(text);
                }
            });
            const uniqueDomains = [...new Set(domainAnchors)];

            const body = document.body.innerText;
            const tableStart = body.indexOf('Primera vez');
            const tableText = tableStart > 0 ? body.substring(tableStart) : body;

            const results = [];
            uniqueDomains.forEach(dom => {
                const idx = tableText.indexOf(dom);
                if (idx < 0) return;
                const chunk = tableText.substring(idx, idx + 400);
                const parts = chunk.split(/[\\t\\n]+/).map(s => s.trim()).filter(s => s);
                results.push({ domain: dom, parts: parts.slice(0, 15) });
            });

            const totalMatch = body.match(/(\\d[\\d,.]*) dominios/i);
            return {
                rows: results,
                total: totalMatch ? parseInt(totalMatch[1].replace(/[.,]/g, '')) : 0,
                has_error: /no encontramos/i.test(body),
                has_table: /Primera vez/i.test(body),
            };
        }"""
        )

    def _reconnect(self, p, current_ref: list):
        """Reconnect to CDP if the current page died."""
        try:
            _ = current_ref[0].url
            return current_ref[0]
        except Exception:
            pass

        for attempt in range(5):
            try:
                browser = p.chromium.connect_over_cdp(self.cdp_url)
                ctx = browser.contexts[0]
                pages = ctx.pages
                current_ref[0] = pages[0] if pages else ctx.new_page()
                return current_ref[0]
            except Exception as e:
                print(f"    Reconnect attempt {attempt+1}: {e}")
                time.sleep(3)
        raise RuntimeError("Cannot reconnect to Chromium")

    def scrape_domain(self, p, current_ref: list, domain: str, group: str, max_rows: int) -> dict:
        """Scrape all referring domains for a single target (with resume)."""
        existing = self._load_existing(domain)
        all_rows = existing.get("rows", []) if existing else []
        existing_names = {r.get("domain") for r in all_rows}
        total: Optional[int] = existing.get("total", 0) if existing else None
        offset = len(all_rows)

        if offset > 0:
            print(f"  🔄 Resuming from offset {offset}")

        page_num = 0
        consecutive_fails = 0
        max_pages = (max_rows // self.limit) + 5

        while page_num < max_pages:
            page_num += 1

            if len(all_rows) >= max_rows:
                print(f"  🎯 Reached cap of {max_rows}")
                break

            url = self._build_url(domain, offset)

            success = False
            data = None
            for retry in range(self.max_retries):
                try:
                    page = self._reconnect(p, current_ref)
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    time.sleep(7 + retry * 2)
                    data = self._extract_from_page(page)

                    if data.get("has_error") or not data.get("has_table"):
                        print(f"    ⚠️  Empty/error, retry {retry+1}")
                        time.sleep(4)
                        continue

                    success = True
                    break
                except Exception as e:
                    print(f"    ❌ Retry {retry+1}: {str(e)[:100]}")
                    time.sleep(3)

            if not success:
                consecutive_fails += 1
                if consecutive_fails >= 3:
                    print(f"  ❌ 3 consecutive fails — stopping")
                    break
                offset += self.limit
                continue
            consecutive_fails = 0

            if total is None or total == 0:
                total = data.get("total", 0)
                print(f"  📊 Total: {total}")

            new_rows = data.get("rows", [])
            fresh = [r for r in new_rows if r.get("domain") not in existing_names]
            for r in fresh:
                existing_names.add(r.get("domain"))
            all_rows.extend(fresh)

            print(f"    Page {page_num} (off {offset}): +{len(fresh)} → {len(all_rows)}/{total}")

            if page_num % self.checkpoint_every == 0:
                self._save_checkpoint(domain, group, total or 0, all_rows)
                print(f"    💾 Checkpoint")

            offset += self.limit

            if total and offset >= total:
                print(f"  ✅ All {total} captured")
                break

            if len(fresh) == 0:
                print(f"  ⚠️  No new rows — stopping")
                break

            time.sleep(self.pause_pages)

        self._save_checkpoint(domain, group, total or 0, all_rows)
        return {"total": total or 0, "rows": all_rows}

    def scrape_all(self, competitors: list[dict]):
        """Run scraping for all competitors. Each competitor is {domain, group, cap}."""
        print("=" * 65)
        print("  🔗 Backlink Hunter — Ahrefs scraper (CDP)")
        print("=" * 65)

        with sync_playwright() as p:
            print(f"🔌 Connecting via CDP: {self.cdp_url}")
            browser = p.chromium.connect_over_cdp(self.cdp_url)
            ctx = browser.contexts[0]
            current_ref = [ctx.pages[0] if ctx.pages else ctx.new_page()]

            for i, c in enumerate(competitors, 1):
                domain = c["domain"]
                group = c.get("group", "")
                cap = int(c.get("cap", 1500))

                print(f"\n{'='*55}")
                print(f"[{i}/{len(competitors)}] {domain} ({group}) — cap {cap}")
                print(f"{'='*55}")

                try:
                    result = self.scrape_domain(p, current_ref, domain, group, cap)
                    print(f"  ✅ DONE: {len(result['rows'])}/{result['total']}")
                except Exception as e:
                    print(f"  ❌ FATAL: {e}")

                if i < len(competitors):
                    time.sleep(self.pause_domains)

        return self.output_dir
