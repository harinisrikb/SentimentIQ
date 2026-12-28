# SentimentIQ — HengSeng Sentiment Price Prediction Agent

**CrowdWisdomTrading — AI Agents Developer internship assessment prototype**

A Python workflow for tracking five Hong Kong and five South Korean equities; querying approved public social sources through Apify; collecting Exa financial-news headlines; measuring multilingual sentiment; forecasting the next **completed trading session's closing price**; and producing a Streamlit report.

**Status:** live Apify, Exa and Yahoo Finance ingestion was executed locally for all ten configured assets. The Streamlit dashboard was checked interactively. See [live run results](results/README.md) for exact measured coverage, holdout results, forecast outcome availability and limitations. API tokens and raw social posts are not included. This is a research prototype, not trading advice.

## Quick start (Windows / VS Code)

1. Extract the ZIP and open the **SentimentIQ** folder directly in VS Code. Open Terminal > New Terminal (PowerShell). Use Python 3.11 or 3.12.
2. Run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

If Python 3.12 is not installed, use `py -3.11` or `python -m venv .venv`. No activation or execution-policy changes are needed.

3. Create accounts at https://console.apify.com/ and https://dashboard.exa.ai/. Copy the tokens into the local `.env` file, save and close Notepad. Review actor prices and usage limits first. **Never put credentials in GitHub, screenshots or logs.**

4. Run a small real-data smoke test (one ticker per exchange):

```powershell
.\.venv\Scripts\python.exe run.py --tickers 0700.HK 005930.KS --limit 20 --news-limit 6 --lihkg-details 1
```

5. Run the complete ten-stock pipeline after checking errors and costs:

```powershell
.\.venv\Scripts\python.exe run.py --days 10 --limit 60 --telegram-terms 1
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

Open the localhost URL printed by Streamlit. Defaults use the local-language company name on Telegram for fast first-pass collection; LIHKG searches ticker, cashtag, numeric code and company names; Naver searches exact stock codes. For broader Telegram ticker/cashtag/name/code discovery use `--telegram-terms 5` (many more actor runs, review credits first). Telegram on free accounts may only accept one search keyword and 20 posts per run; each keyword has its own job. If discovery is too sparse, add **relevant, public, authorized** channel URLs as comma-separated values in the two TELEGRAM_*_CHANNELS settings. Check the source audit for each asset; zero results do not establish complete sampling.

**Note:** the smoke run and full run overwrite the local data/output files. Copy the earlier folders elsewhere if needed. Use `python run.py --reuse` to rerun analysis from saved local CSVs without API credits. Check `python run.py --help`.

## Source strategy and reproducibility

| Market | Source #1 | Source #2 | News |
| --- | --- | --- | --- |
| HKEX | LIHKG | Telegram | Exa |
| KRX | Naver Finance discussion boards | Telegram | Exa |

The Apify API starts actors asynchronously, waits for completion, retrieves their datasets, then records actor IDs, run IDs, dataset IDs and sanitized search input in `data/ingestion_log.csv`. It logs per-ticker errors; the process does not claim an unsuccessful source succeeded. POST requests are not automatically retried to avoid duplicate billable runs. Check Apify Console for timed-out runs. Result caps are best-effort and do not guarantee cost; set account-level usage limits.

| Actor / provider | Identifier |
|---|---|
| LIHKG | `claude_code_reviewer/lihkg-scraper-en` |
| Naver | `hgservices/naver-stock-discussion-scraper` |
| Telegram | `ownscraper/telegram-scraper` |
| Exa | `https://api.exa.ai/search` |
| Price data | Yahoo Finance via yfinance; market calendars via exchange-calendars |

Reference pages:
- https://apify.com/claude_code_reviewer/lihkg-scraper-en
- https://apify.com/hgservices/naver-stock-discussion-scraper
- https://apify.com/ownscraper/telegram-scraper
- https://docs.apify.com/api/v2/actors-runs-post
- https://exa.ai/docs/reference/search

LIHKG search yields thread titles. The collector also attempts bounded detail runs (default 3 threads per ticker, up to 5 replies per thread). Full matching threads replace title-only entries; replies require an asset mention. This trades recall for attribution accuracy. Naver automatic price alerts are filtered. Telegram discovers channels using keywords, or searches user-configured public channels. It is not a global search of all Telegram conversations. Exa collects recent relevant headlines; articles with missing/ambiguous publication time are excluded for time safety. The ten-day window is a capped sample, NOT an exhaustive feed.

## Architecture

```
Apify (LIHKG + Telegram / Naver + Telegram)    Exa headlines
                  |                                 |
                  +---------- normalization --------+
                              |
                     UTC + dedupe + sentiment
                              |
Yahoo Finance OHLCV --> exchange calendar / session-close alignment
                              |
                       daily feature panel
                              |
              expanding-window Ridge return regression
                              |
             holdout vs price-only and last-close baselines
                              |
              rankings, forecasts, audit, Streamlit dashboard
```

### Assets

HKEX / HKD: Tencent (0700.HK), Alibaba (9988.HK), Xiaomi (1810.HK), BYD (1211.HK), Meituan (3690.HK).

KRX / KRW: Samsung Electronics (005930.KS), SK Hynix (000660.KS), Hyundai Motor (005380.KS), NAVER (035420.KS), Kakao (035720.KS).

### Data schema

- Posts: ticker, source, stable source ID, publication and collection UTC timestamps, text, URL, available likes/reposts/views, author follower counts and channel subscriber counts, record kind. Unavailable fields remain null, not zero. Channel subscribers are **not** individual follower counts. No private channels, no account login scraping.
- Prices: local market session, UTC close, OHLCV, expected next session. Current price means latest completed daily close (not intraday live quote). No mixing of HKD and KRW.
- No positions are assumed or placed; the position field states no portfolio was supplied.
- Support and resistance are 20-session trailing low and high, not guaranteed future levels.
- Source mentions are distinct collected posts per ticker/source; rankings do not imply population-level popularity.

### Sentiment

An auditable, deterministic market-specific lexicon supports English, traditional/simplified Chinese (including common Cantonese terms), and Korean. Positive and negative phrase hits are averaged to [-1,1] with basic negation. No hits means neutral *lexicon score*, not proof of neutral intent; the dashboard shows hit counts. Absent source score is null, distinct from neutral. The lexicon is lightweight enough for deadline and does not require a GPU or another AI API; sarcasm, context and ambiguous names are limitations. A validated multilingual finance model is a future improvement.

Features include per-source mean score, log record count and observed-presence flags, plus price return, momentum, volatility, high-low spread, volume ratio and moving-average gap. No eventual engagement metrics are used as historical model features, because those values reflect scraping time and may include future reactions.

### Forecast / evaluation

At the exchange session close, features use only posts published after the previous session close and at/before this close, incorporating weekends or holidays in the next session. Calendar schedules handle differing market close times. The earliest partial sentiment interval is excluded. Bars are not assumed to exist on missing holidays. Target = next session close / current close - 1 (return); next predicted price = current close × (1 + predicted return).

Fixed Ridge regression (alpha 10) on pooled assets is intentionally simple for tiny samples. Imputation and scaling are fitted inside each training split. Walk-forward tests use a global session-date split: **only historical samples whose next-session target date is strictly before the test date** enter training. No shuffled train/test split and no tuning on holdout metrics. Test rows require some observed social data. The sentiment Ridge, price-only Ridge and last-close prediction share the exact same holdout rows. MAE/RMSE are return percentage points; direction accuracy uses the sign of actual and predicted returns. Inspect test-date and row counts, not just scores.

Latest inference uses only matured labels as of that asset's close. A sentiment-based forecast requires both social sources represented during the window, some sentiment at the latest close, at least 3 distinct training dates, and 8 training rows. Otherwise the system labels a **price-only** or **last-close** fallback; there is no fake sentiment forecast. If the holdout is too small, no accuracy metric is manufactured.

Important: retrospective text collection assumes publication timestamps reflect availability, but cannot guarantee historical search rankings, full text versions, edits, or point-in-time completeness. News has possible revised headlines; raw price bars may contain corporate action effects; yfinance is a free data source, not an official exchange feed. This is a **chronological retrospective backtest, not a certified point-in-time prospective trial**. The 10-day sample is far too short for reliable financial forecasting; extend collection over weeks/months and persist daily snapshots for rigorous evidence. Results are not guarantees.

## Files

- `run.py`: orchestrates data ingestion, scoring, feature engineering, backtest, forecast and exports.
- `sentimentiq/config.py`: universe, local environment, actor IDs.
- `sentimentiq/ingest.py`: live HTTP clients, normalization, matching, timestamps, coverage.
- `sentimentiq/prices.py`: Yahoo Finance / exchange calendar.
- `sentimentiq/sentiment.py`: multilingual lexical scoring.
- `sentimentiq/model.py`: point-in-time proxy features, model, walk-forward and baselines.
- `dashboard.py`: Streamlit visual report, detailed assets, validation and source audit.
- `tests/test_pipeline.py`: offline unit tests; synthetic inputs are unit-test fixtures ONLY.
- `data/manifest.json`: real run window, actor IDs and CLI settings.
- `data/posts.csv`, `data/prices.csv`, `data/ingestion_log.csv`: normalized live outputs.
- `outputs/rankings.csv`, `features.csv`, `backtest.csv`, `metrics.csv`, `scored_posts.csv`: local generated reports.

Run tests:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

All seven offline tests passed in the development environment. Live results were subsequently produced locally; see results/README.md. Offline tests use fixtures only. Do not present test fixture values as market results.

## Submission checklist

- [ ] Configure tokens locally and run the full universe.
- [ ] Check both social source counts per ticker; document sparse/missing sources and API restrictions.
- [ ] Check price and news coverage; inspect the validation metrics and date count.
- [ ] Capture screenshots of genuine dashboard, including source audit.
- [ ] Run tests, review the code, and understand the model trade-offs.
- [ ] Create a new GitHub repo named `SentimentIQ`. Ensure `.env`, raw posts and local outputs are ignored.
- [ ] If sharing results, share aggregates/screenshots with no credentials or personal data; respect source terms.
- [ ] Send repository link and actor IDs. If the reviewer insists on tokens, ask for a secure transfer method and use newly created restricted/revocable review credentials; never send your primary API keys or commit secrets.

Example:

```powershell
git init
git add .
git status
git commit -m "Build multilingual sentiment price prediction agent"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/SentimentIQ.git
git push -u origin main
```

The repository should accurately state the live run status and any missing data. Do not claim successful end-to-end execution until it has been run.

## Historical backfill and result export

After the ten-stock run, use `python backfill_history.py` to collect capped 30-day historical records while preserving the latest ten-day ranking window. Use `python backfill_history.py --rebuild-only` to rebuild from saved historical files without API calls. Then run `python finalize_submission.py` to export aggregate research results and attempt a public Yahoo Finance outcome check. The supplementary news-inclusive evaluation is separate from the primary social-observed comparison. No raw posts or credentials are committed.

See [experiment results](results/README.md).
