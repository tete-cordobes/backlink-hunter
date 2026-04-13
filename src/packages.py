"""
Package generator — creates ready-to-buy CSV packages from enriched link gap data.
"""

import csv
import json
import re
from datetime import datetime
from pathlib import Path


def parse_price(s) -> float | None:
    if not s:
        return None
    s = str(s).replace(",", "").replace("€", "").strip()
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    if not m:
        return None
    try:
        v = float(m.group(1))
        if v > 100000:  # discard parsing errors
            return None
        return v
    except Exception:
        return None


def enrich_linkuo_results(linkuo_results: list[dict], gap_meta: dict) -> list[dict]:
    """Enrich Linkuo results with gap analysis metadata (DR, competitors, category)."""
    enriched = []
    for r in linkuo_results:
        linkuo_dom = r["dominio"].lower()

        # Find matching gap
        gap = gap_meta.get(linkuo_dom)
        if not gap:
            # Try root domain match
            parts = linkuo_dom.split(".")
            root = ".".join(parts[-2:]) if len(parts) >= 2 else linkuo_dom
            gap = gap_meta.get(root)

        if not gap:
            for gd, g in gap_meta.items():
                if gd in linkuo_dom or linkuo_dom.endswith(gd):
                    gap = g
                    break

        if not gap:
            continue

        # Parse platforms with valid prices
        platforms = []
        for p in r.get("plataformas", []):
            price = parse_price(p["precio"])
            if price and price > 0:
                platforms.append({
                    "nombre": p["nombre"],
                    "precio": price,
                    "url": p.get("url", ""),
                })

        if not platforms:
            continue

        platforms.sort(key=lambda x: x["precio"])
        cheapest = platforms[0]

        dr = gap.get("dr", 0)
        competitors_count = gap.get("competitors_count", 0)
        category = gap.get("category", "unknown")
        score = (dr * dr * max(competitors_count, 1)) / cheapest["precio"]

        enriched.append({
            "domain": r["dominio"],
            "dr": dr,
            "category": category,
            "competitors_count": competitors_count,
            "competitors": gap.get("competitors", []),
            "trafico": r.get("trafico", ""),
            "precio_min": cheapest["precio"],
            "plataforma_barata": cheapest["nombre"],
            "plataforma_url": cheapest["url"],
            "num_plataformas": len(platforms),
            "todas_plataformas": platforms,
            "score": round(score, 2),
        })

    enriched.sort(key=lambda x: x["score"], reverse=True)
    return enriched


def export_package(rows: list[dict], filename: Path, description: str = "") -> float:
    """Export a package CSV with detailed platform purchase links."""
    total = 0
    with filename.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "#", "Domain", "DR", "Min Price (€)", "Cheapest Platform",
            "🔗 Purchase URL",
            "Alt #2 Name", "Alt #2 Price", "Alt #2 URL",
            "Alt #3 Name", "Alt #3 Price", "Alt #3 URL",
            "All platforms (detail)",
            "Category", "#Competitors", "Competitors", "Traffic",
        ])
        for i, e in enumerate(rows, 1):
            plats = sorted(e.get("todas_plataformas", []), key=lambda x: x["precio"])
            p1 = plats[0] if len(plats) >= 1 else {"nombre": "", "precio": 0, "url": ""}
            p2 = plats[1] if len(plats) >= 2 else {"nombre": "", "precio": "", "url": ""}
            p3 = plats[2] if len(plats) >= 3 else {"nombre": "", "precio": "", "url": ""}

            all_plats = " | ".join(
                f"{p['nombre']}: {p['precio']:.0f}€ → {p['url']}" for p in plats
            )

            if isinstance(p1["precio"], (int, float)):
                total += p1["precio"]

            w.writerow([
                i, e["domain"], e["dr"],
                f"{p1['precio']:.0f}" if p1["precio"] else "",
                p1["nombre"],
                p1["url"],
                p2["nombre"],
                f"{p2['precio']:.0f}" if isinstance(p2["precio"], (int, float)) else "",
                p2.get("url", ""),
                p3["nombre"],
                f"{p3['precio']:.0f}" if isinstance(p3["precio"], (int, float)) else "",
                p3.get("url", ""),
                all_plats,
                e["category"],
                e["competitors_count"],
                ", ".join(e["competitors"]),
                e.get("trafico", ""),
            ])
    return total


class PackageGenerator:
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir) / "packages"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate(self, enriched: list[dict], package_configs: list[dict]) -> dict:
        """Generate all configured packages."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        summary = {}

        for cfg in package_configs:
            name = cfg["name"]
            max_price = cfg.get("max_price")
            top_n = cfg.get("top_n", 10)
            only_cats = cfg.get("only_categories")
            sort_by = cfg.get("sort_by", "score")

            # Filter
            rows = enriched[:]
            if max_price:
                rows = [r for r in rows if r["precio_min"] <= max_price]
            if only_cats:
                rows = [r for r in rows if r["category"] in only_cats]

            # Sort
            if sort_by == "dr":
                rows.sort(key=lambda x: (-x["dr"], x["precio_min"]))
            else:
                rows.sort(key=lambda x: x["score"], reverse=True)

            rows = rows[:top_n]
            filename = self.output_dir / f"PACKAGE_{name.upper()}_{timestamp}.csv"
            total = export_package(rows, filename)
            summary[name] = {
                "count": len(rows),
                "total_cost": total,
                "file": str(filename),
            }
            print(f"💾 {name}: {len(rows)} domains, {total:.0f}€ → {filename}")

        return summary
