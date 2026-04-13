# Quick Start Guide

This guide walks you through running Backlink Hunter end-to-end for a new client.

## 1. Install

```bash
git clone https://github.com/<your-user>/backlink-hunter
cd backlink-hunter

# Create venv (using uv or standard venv)
uv venv .venv && source .venv/bin/activate
# or: python3 -m venv .venv && source .venv/bin/activate

uv pip install -r requirements.txt
python -m playwright install chromium
```

## 2. Set up your browser with Ahrefs

Backlink Hunter connects to a browser YOU have already logged into Ahrefs. It does NOT bypass any auth.

### Option A: standard Chrome

```bash
# Mac
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --remote-debugging-port=9222 \
  --user-data-dir=/tmp/ahrefs-profile \
  --no-first-run \
  --no-default-browser-check \
  "https://app.ahrefs.com"
```

Log into Ahrefs in that browser. Leave it running.

### Option B: dedicated SEO browser

Some SEO tools launch their own Chromium with fingerprinting + shared accounts. If you use one, relaunch it adding `--remote-debugging-port=9222`.

### Verify

```bash
curl http://127.0.0.1:9222/json/version
```

Should return JSON with `Browser: Chrome/...`

## 3. Configure your client

```bash
cp config/client.example.yaml config/my-client.yaml
```

Edit `config/my-client.yaml`:

- `client.target` — your client's domain
- `competitors` — list of competitor domains with cap (max rows to scrape)
- `packages` — what CSV packages to generate and at what price points

## 4. (Optional) Set up Linkuo

If you want price lookup:

```bash
export LINKUO_EMAIL="your@email.com"
export LINKUO_PASSWORD="your-password"
```

Or put them in a `.env` file (already in .gitignore).

## 5. Run the pipeline

```bash
python -m src.run --config config/my-client.yaml
```

This runs all phases:
1. Scrape referring domains for each competitor
2. Analyze link gaps + categorize
3. Query Linkuo for prices
4. Generate packages

### Running specific phases

```bash
# Skip scraping (use existing data)
python -m src.run --config config/my-client.yaml --skip-scraping

# Only run analysis (no Linkuo, no packages)
python -m src.run --config config/my-client.yaml --only-analysis

# Skip Linkuo (just analysis + free packages)
python -m src.run --config config/my-client.yaml --skip-linkuo
```

## 6. Output

```
output/<client>/
├── refdomains/
│   ├── competitor1_com.json
│   └── ...
├── analysis/
│   ├── link_gaps_TIMESTAMP.csv
│   └── link_gaps_TIMESTAMP.json
└── packages/
    ├── PACKAGE_INICIAL_TIMESTAMP.csv
    ├── PACKAGE_TEMATICO_TIMESTAMP.csv
    └── PACKAGE_PREMIUM_TIMESTAMP.csv
```

## Troubleshooting

### Browser crashes mid-scrape

The scraper saves checkpoints every 5 pages. Just re-run the same command — it will resume from where it left off.

### Cloudflare CAPTCHA

Your browser's fingerprint is getting detected. Make sure:
- You're using a real browser (not headless)
- The browser is already logged into Ahrefs
- You're not running anything else that triggers detection

### Linkuo returns no results for a domain

Linkuo only has mid-tier publishers. Mega-platforms (google.com, apple.com) and very niche sites won't appear. The analyzer already filters these.

### "mode is not defined" or similar

You're probably running an outdated version. Pull the latest code and try again.
