# Live run results

Report window (UTC): 2026-12-18 16:47:50.950088+00:00 to 2026-12-28 16:47:50.950088+00:00.
Training window: 2026-11-28 16:47:50.950088+00:00 to 2026-12-28 16:47:50.950088+00:00.

- Assets tracked: 10; assets with saved closing prices: 10.
- Assets with Exa news: 10.
- Deduplicated social mentions in report window: 1,773.
- Assets with both approved social sources: 7/10.
- Sentiment Ridge forecasts: 5/10; remaining models are explicitly labeled fallbacks.
- Missing social posts: Alibaba, Meituan.
- Latest saved price session: 2026-12-24. Target sessions are next exchange trading sessions, not calendar days.
- Exact target-session closes found in follow-up request: 10/10. No substitute price or invented outcome is used for missing closes.

## Primary evaluation: social-observed asset-sessions

3 distinct asset-session observations on 1 test date(s). All three models share those evaluation rows.

| Exchange | Model | Observations | Test dates | Return MAE (pp) | Return RMSE (pp) | Direction accuracy |
|---|---|---:|---:|---:|---:|---:|
| HKEX | last_close | 2 | 1 | 1.302 | 1.530 | 0.0% |
| HKEX | price_only_ridge | 2 | 1 | 3.275 | 3.285 | 50.0% |
| HKEX | sentiment_ridge | 2 | 1 | 2.922 | 2.958 | 50.0% |
| KRX | last_close | 1 | 1 | 3.160 | 3.160 | 0.0% |
| KRX | price_only_ridge | 1 | 1 | 8.114 | 8.114 | 0.0% |
| KRX | sentiment_ridge | 1 | 1 | 6.967 | 6.967 | 0.0% |

The primary evaluation is a small-sample retrospective experiment, not evidence of reliable predictive skill. A last-close baseline may outperform the sentiment model; compare the displayed metrics directly. Historical search and text revision bias remain possible.

## Supplementary evaluation: any observed social or news

The same fixed Ridge model, return target, price-only comparator, last-close benchmark, and date purge are used. The only change is inclusion of asset-sessions with news even when no social records were observed. This gives a larger opportunity for evaluation without inventing social coverage. This supplementary experiment was added after the primary trial and is exploratory, not an independent final test or evidence of the incremental value of social sentiment alone.

64 distinct observations on 13 dates.

| Exchange | Model | Observations | Test dates | Return MAE (pp) | Return RMSE (pp) | Direction accuracy |
|---|---|---:|---:|---:|---:|---:|
| HKEX | last_close | 26 | 11 | 1.557 | 2.067 | 0.0% |
| HKEX | price_only_ridge | 26 | 11 | 1.634 | 2.316 | 46.2% |
| HKEX | sentiment_ridge | 26 | 11 | 1.678 | 2.410 | 57.7% |
| KRX | last_close | 38 | 13 | 2.615 | 3.858 | 0.0% |
| KRX | price_only_ridge | 38 | 13 | 3.066 | 4.287 | 42.1% |
| KRX | sentiment_ridge | 38 | 13 | 3.198 | 4.417 | 42.1% |

See `supplementary_social_subset_metrics.csv` for the subset with observed social data; news-only rows are not represented as social evidence.

## Forecast outcome check

`forecast_outcomes.csv` compares the saved forecasts to exact target-session closes if Yahoo Finance returned them. The forecasts were constructed retrospectively from the saved previous-close data, not necessarily issued before the target session. Unknown actuals remain empty. No live trading claims are made.

## Files

- `rankings.csv`: ten-day market rankings, current saved closes, forecasts, coverage and support/resistance.
- `metrics.csv`, `backtest.csv`: primary chronological evaluation.
- `supplementary_metrics.csv`, `supplementary_backtest.csv`: exploratory broader social/news evaluation.
- `supplementary_social_subset_metrics.csv`: supplementary test subset with observed social data.
- `forecast_outcomes.csv`: exact-session outcome check.
- `run_manifest.json`: API actor IDs, time windows and sanitized run parameters.

No raw posts, account credentials or personal author identifiers are included. These aggregate outputs reflect the local run, not simulated fixtures. To reproduce the live collection use `run.py` followed by `backfill_history.py`; use `finalize_submission.py` to export this evidence. Exact results may differ due to provider updates and scraping limits.

The Apify free-tier usage limit was reached during historical collection. Subsequent actor runs were blocked; the previously collected genuine records were retained.
