# 🔗 Backlink Hunter

Competitive backlink intelligence framework for discovering link-building opportunities by analyzing competitor referring domains and crossing them with marketplace pricing.

Built originally for a specific SEO consulting use case, this framework automates the full pipeline:

1. **Scrape** competitor referring domains from Ahrefs (via an authenticated browser)
2. **Link gap analysis** — find domains that link to competitors but NOT to your target
3. **Semantic classification** by category (AI, SaaS, marketing, etc.)
4. **Quality filtering** — remove mega-platforms, PBNs, spam, low DR
5. **Price lookup** via Linkuo marketplace wrapper (68+ link marketplaces in one query)
6. **Package generation** — ready-to-buy CSV packages at different budget tiers

## ⚠️ Important disclaimer

This tool is meant to **help you understand competitive link profiles** and find opportunities that your team can then pursue manually through proper outreach or legitimate purchase.

- You need **your own Ahrefs access** (this framework does NOT include any credentials)
- You need **your own Linkuo account** for the marketplace pricing part (optional)
- The framework controls a browser YOU are logged into — it does NOT bypass any auth
- Respect rate limits. Respect ToS of every tool.

## 🏗️ Architecture

```
┌─────────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│  Chromium + CDP     │───▶│  Playwright      │───▶│  JSON per       │
│  (logged in Ahrefs) │    │  scraper         │    │  competitor     │
└─────────────────────┘    └──────────────────┘    └─────────────────┘
                                                            │
                                                            ▼
┌─────────────────┐    ┌──────────────────┐    ┌────────────────────┐
│  CSV packages   │◀───│  Linkuo price    │◀───│  Link gap analyzer │
│  (ready to buy) │    │  lookup          │    │  + categorization  │
└─────────────────┘    └──────────────────┘    └────────────────────┘
```

## 📋 Prerequisites

- **Python 3.11+** (uses `uv` or regular venv)
- **Chromium browser** you have Ahrefs access through (any tool that launches a real Chromium: Chrome, Brave, or specialized SEO browsers)
- **Ahrefs subscription or access** (through your own account or an authorized shared tool)
- **Linkuo account** (optional, for price lookup step)

## 🚀 Quick start

```bash
# 1. Clone
git clone https://github.com/<your-user>/backlink-hunter
cd backlink-hunter

# 2. Install
uv venv .venv && source .venv/bin/activate
uv pip install -r requirements.txt
python -m playwright install chromium

# 3. Configure your client
cp config/client.example.yaml config/my-client.yaml
# Edit my-client.yaml with target domain + competitors

# 4. Launch your Chromium with remote debugging enabled
# Example with Chrome:
# /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
#   --remote-debugging-port=9222 \
#   --user-data-dir=/tmp/ahrefs-profile
# Then log into Ahrefs in that browser.

# 5. Run the pipeline
python -m backlink_hunter.run --config config/my-client.yaml
```

## ⚙️ Configuration

`config/client.example.yaml`:

```yaml
client:
  name: "MyClient"
  target: "myclient.com"
  output_dir: "./output/myclient"

competitors:
  - domain: "competitor1.com"
    group: "Español"
    cap: 2000            # max rows to scrape
  - domain: "competitor2.com"
    group: "Internacional"
    cap: 1500

ahrefs:
  cdp_url: "http://127.0.0.1:9222"  # CDP endpoint of YOUR browser

linkuo:
  enabled: true           # set false to skip price lookup
  # Credentials are read from env vars LINKUO_EMAIL and LINKUO_PASSWORD
  # never store them in config files

analysis:
  min_dr: 25
  exclude_mega_platforms: true
  exclude_pbn_patterns: true
  categories:
    ai_chatbot: 3.0       # weight for scoring
    customer_service: 2.5
    saas: 2.0
    marketing: 1.8
    business: 1.5

packages:
  - name: "inicial"
    max_price: 200
    top_n: 10
  - name: "tematico"
    max_price: 500
    top_n: 25
    only_categories: [ai_chatbot, customer_service, saas, marketing, business]
  - name: "premium"
    top_n: 15
    sort_by: "dr"
```

## 🛠️ Modules

| Module | Purpose |
|--------|---------|
| `src/scraper.py` | Connects to your Chromium via CDP, paginates Ahrefs referring domains |
| `src/analyzer.py` | Link gap + semantic categorization + quality filtering |
| `src/linkuo_wrapper.py` | Wraps Linkuo marketplace for bulk price lookups |
| `src/packages.py` | Generates CSV packages per budget tier |
| `src/run.py` | Orchestrator — runs full pipeline from config |

## 🧪 How the CDP trick works

Instead of launching its own browser (which Ahrefs blocks with Cloudflare), this tool connects to **your already-running browser** via Chrome DevTools Protocol. This means:

- ✅ Uses your real session, real cookies, real fingerprint
- ✅ Ahrefs sees a normal browser tab, no detection
- ✅ Works with any Chromium-based browser that supports `--remote-debugging-port`

Launch your browser manually with:
```bash
/path/to/chromium --remote-debugging-port=9222 --user-data-dir=/tmp/some-profile
```

Log into Ahrefs in that browser, then run the scraper.

## 📊 Output

After running, you get:

```
output/myclient/
├── refdomains/
│   ├── competitor1_com.json    # Full refdomains data per competitor
│   └── ...
├── analysis/
│   ├── link_gaps.csv           # All link gap opportunities
│   ├── link_gaps.json
│   └── categories_breakdown.json
├── packages/
│   ├── PAQUETE_INICIAL.csv     # Ready-to-buy, cheap wins
│   ├── PAQUETE_TEMATICO.csv    # Category-relevant
│   └── PAQUETE_PREMIUM.csv     # High authority
└── screenshots/                # Per-page screenshots for verification
```

Each package CSV includes:
- Domain, DR, category
- Best price + marketplace + **direct purchase URL**
- Alternative marketplaces sorted by price
- Which competitors link to this domain

## 🧑‍💻 License

MIT. Use it, fork it, adapt it to your clients. Do not abuse it.

## 🤝 Contributing

PRs welcome. Especially:
- Support for other backlink data sources (Semrush, Majestic)
- Additional link marketplace wrappers (Collaborator, PressBoxLive, etc.)
- Better semantic classification (LLM-based)
- Automated outreach email templates

## 📝 Credits

Originally built by Tete (@tete-cordobes) as a consulting framework for GuruSup and other SEO clients.
