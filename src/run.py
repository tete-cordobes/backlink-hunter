"""
Backlink Hunter orchestrator — runs the full pipeline from config.

Usage:
    python -m src.run --config config/my-client.yaml
    python -m src.run --config config/my-client.yaml --skip-scraping
    python -m src.run --config config/my-client.yaml --only-analysis
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import yaml

from src.scraper import AhrefsScraper
from src.analyzer import LinkGapAnalyzer
from src.linkuo_wrapper import LinkuoWrapper
from src.packages import enrich_linkuo_results, PackageGenerator


def load_config(path: str) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def phase_scrape(cfg: dict):
    ahrefs_cfg = cfg.get("ahrefs", {})
    scraper = AhrefsScraper(
        cdp_url=ahrefs_cfg.get("cdp_url", "http://127.0.0.1:9222"),
        output_dir=cfg["client"]["output_dir"],
        limit_per_page=ahrefs_cfg.get("limit_per_page", 50),
        max_retries=ahrefs_cfg.get("max_retries", 3),
        pause_between_pages=ahrefs_cfg.get("pause_between_pages", 3),
        pause_between_domains=ahrefs_cfg.get("pause_between_domains", 5),
        checkpoint_every=ahrefs_cfg.get("checkpoint_every", 5),
    )
    scraper.scrape_all(cfg["competitors"])


def phase_analyze(cfg: dict) -> list[dict]:
    analysis_cfg = cfg.get("analysis", {})
    analyzer = LinkGapAnalyzer(
        refdomains_dir=Path(cfg["client"]["output_dir"]) / "refdomains",
        target_domain=cfg["client"]["target"],
        output_dir=cfg["client"]["output_dir"],
        min_dr=analysis_cfg.get("min_dr", 25),
        exclude_mega_platforms=analysis_cfg.get("exclude_mega_platforms", True),
        exclude_pbn=analysis_cfg.get("exclude_pbn_patterns", True),
        categories=analysis_cfg.get("categories"),
        category_weights=analysis_cfg.get("category_weights"),
    )
    gaps = analyzer.analyze()
    json_file, csv_file = analyzer.export(gaps)
    print(f"\n💾 Link gaps: {csv_file}")
    return gaps


def phase_linkuo(cfg: dict, gaps: list[dict]) -> list[dict]:
    linkuo_cfg = cfg.get("linkuo", {})
    if not linkuo_cfg.get("enabled", False):
        print("⏭️  Linkuo disabled, skipping")
        return []

    # Filter candidates
    candidates = [g for g in gaps if 25 <= g.get("dr", 0) <= 85][: linkuo_cfg.get("top_candidates", 300)]
    candidate_domains = [c["domain"] for c in candidates]

    print(f"\n🔗 Querying Linkuo for {len(candidate_domains)} candidates...")

    wrapper = LinkuoWrapper()
    if not wrapper.login():
        print("❌ Linkuo login failed")
        return []

    batch_size = linkuo_cfg.get("batch_size", 50)
    all_results = []
    for i in range(0, len(candidate_domains), batch_size):
        batch = candidate_domains[i : i + batch_size]
        bn = i // batch_size + 1
        tb = (len(candidate_domains) + batch_size - 1) // batch_size
        print(f"\n━━━ Batch {bn}/{tb} ━━━")
        try:
            results = wrapper.search_media(batch, search_in="url")
            all_results.extend(results)
            if bn < tb:
                time.sleep(5)
        except Exception as e:
            print(f"❌ Batch error: {e}")
            time.sleep(3)

    # Enrich with gap metadata
    gap_meta = {g["domain"].lower(): g for g in gaps}
    enriched = enrich_linkuo_results(all_results, gap_meta)
    print(f"\n✅ {len(enriched)} domains with price data (enriched)")
    return enriched


def phase_packages(cfg: dict, enriched: list[dict]) -> dict:
    if not enriched:
        print("⚠️  No enriched data, skipping package generation")
        return {}

    gen = PackageGenerator(Path(cfg["client"]["output_dir"]))
    return gen.generate(enriched, cfg.get("packages", []))


def main():
    parser = argparse.ArgumentParser(description="Backlink Hunter pipeline")
    parser.add_argument("--config", required=True, help="Path to client config YAML")
    parser.add_argument("--skip-scraping", action="store_true", help="Skip scraping phase")
    parser.add_argument("--only-analysis", action="store_true", help="Only run analysis phase")
    parser.add_argument("--skip-linkuo", action="store_true", help="Skip Linkuo pricing phase")
    args = parser.parse_args()

    cfg = load_config(args.config)
    print(f"🎯 Client: {cfg['client']['name']} ({cfg['client']['target']})")
    print(f"📁 Output: {cfg['client']['output_dir']}")

    Path(cfg["client"]["output_dir"]).mkdir(parents=True, exist_ok=True)

    if args.only_analysis:
        gaps = phase_analyze(cfg)
        return

    if not args.skip_scraping:
        phase_scrape(cfg)

    gaps = phase_analyze(cfg)

    if not args.skip_linkuo:
        enriched = phase_linkuo(cfg, gaps)
        phase_packages(cfg, enriched)

    print("\n✨ Pipeline complete!")


if __name__ == "__main__":
    main()
