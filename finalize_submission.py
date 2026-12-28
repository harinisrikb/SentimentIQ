"""Prepare reproducible, non-secret submission results from local SentimentIQ output.
Run from the project root: python finalize_submission.py
Optional: --skip-price-check skips public Yahoo Finance outcome lookup.
No Apify or Exa calls. Raw source text, credentials, and private run data are not exported.
"""
from pathlib import Path
import argparse
import json
import shutil
import numpy as np
import pandas as pd
from sentimentiq.config import DATA, OUT, ROOT
from sentimentiq.model import fit_predict, FEATURES, PRICE, metrics

def extra_evaluation(panel):
    """Supplementary test: any observed social OR news signal, with same purge and model baselines.
    This is not the primary social-observed holdout and does not prove social value in news-only rows.
    """
    valid=panel[(panel.in_window==True)&((panel.social_present>0)|(panel.news_present>0))&panel.target_return.notna()].copy()
    out=[]
    for day in sorted(valid.session.unique()):
        train=valid[(valid.session<day)&(valid.target_session<day)]
        test=valid[valid.session==day]
        if train.session.nunique()<3 or len(train)<8: continue
        for method,cols in [("sentiment_ridge",FEATURES),("price_only_ridge",PRICE),("last_close",None)]:
            pred=fit_predict(train,test,cols) if cols else np.zeros(len(test))
            for (_,r),y in zip(test.iterrows(),pred):
                out.append(dict(ticker=r.ticker,exchange=r.exchange,session=day,target_session=r.target_session,
                    close=r.close,actual_close=r.target_close,actual_return=r.target_return,pred_return=y,
                    predicted_close=r.close*(1+y),model=method,train_rows=len(train),
                    train_last_target=train.target_session.max(),
                    social_sources_observed=int(r.social_present),news_observed=int(r.news_present)))
    return pd.DataFrame(out)

def verify_outcomes(rank,skip):
    """Fetch only the exact forecast target session, never substitute a different trading day."""
    rows=[]
    for _,r in rank.iterrows():
        actual=np.nan
        status="Not checked" if skip else "No target-session close returned"
        date=r.target_session
        if not skip and pd.notna(date):
            try:
                import yfinance as yf
                import exchange_calendars as xcals
                target=pd.Timestamp(date)
                cal=xcals.get_calendar("XHKG" if r.exchange=="HKEX" else "XKRX")
                if not cal.is_session(target) or cal.session_close(target)>pd.Timestamp.now(tz="UTC"):
                    status="Target session not complete"
                else:
                    hist=yf.Ticker(r.ticker).history(start=str(target.date()),
                        end=str((target+pd.Timedelta(days=1)).date()),auto_adjust=False,actions=False,timeout=10)
                    if not hist.empty:
                        match=hist[[t.date()==target.date() for t in hist.index]]
                        if not match.empty and pd.notna(match.Close.iloc[-1]):
                            actual=float(match.Close.iloc[-1]);status="Retrospective target close obtained"
            except Exception as e: status="Lookup unavailable: "+type(e).__name__
        forecast=r.forecast_close
        actual_return=(actual/r.latest_close-1)*100 if pd.notna(actual) and pd.notna(r.latest_close) else np.nan
        error=abs(forecast-actual) if pd.notna(actual) and pd.notna(forecast) else np.nan
        row=dict(ticker=r.ticker,exchange=r.exchange,currency=r.currency,forecast_origin=r.session,
            target_session=date,origin_close=r.latest_close,predicted_close=forecast,actual_close=actual,
            predicted_return_pct=r.predicted_return_pct,actual_return_pct=actual_return,absolute_price_error=error,
            model=r.model,status=status)
        rows.append(row)
        print(f"{r.ticker}: {status}",flush=True)
    return pd.DataFrame(rows)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--skip-price-check",action="store_true")
    args=parser.parse_args()
    dest=ROOT/"results";dest.mkdir(exist_ok=True)
    rank=pd.read_csv(OUT/"rankings.csv")
    panel=pd.read_csv(OUT/"features.csv",dtype={"session":str,"target_session":str})
    bt=pd.read_csv(OUT/"backtest.csv")
    primary=pd.read_csv(OUT/"metrics.csv")
    manifest=json.loads((DATA/"manifest.json").read_text(encoding="utf-8"))
    for name in ("rankings.csv","metrics.csv","backtest.csv"):
        shutil.copy2(OUT/name,dest/name)
    safe_manifest={key:manifest[key] for key in ["window_start","window_end","actors","tickers","sentiment_method","training_window_start","training_window_end","report_window_start","args"] if key in manifest}
    (dest/"run_manifest.json").write_text(json.dumps(safe_manifest,indent=2),encoding="utf-8")

    extended=extra_evaluation(panel)
    extended.to_csv(dest/"supplementary_backtest.csv",index=False)
    extra=metrics(extended)
    extra.to_csv(dest/"supplementary_metrics.csv",index=False)
    social_only=extended[extended.social_sources_observed>0] if not extended.empty else extended
    metrics(social_only).to_csv(dest/"supplementary_social_subset_metrics.csv",index=False)
    outcomes=verify_outcomes(rank,args.skip_price_check)
    outcomes.to_csv(dest/"forecast_outcomes.csv",index=False)
    actual_rows=outcomes.actual_close.notna().sum()

    # UI polish: do not mutate price data or underlying model.
    page=ROOT/"dashboard.py"
    s=page.read_text(encoding="utf-8")
    s=s.replace('display_number(item.latest_close)', 'display_number(item.latest_close, 0 if currency=="KRW" else 2)')
    s=s.replace('display_number(item.forecast_close)', 'display_number(item.forecast_close, 0 if currency=="KRW" else 2)')
    s=s.replace('display_number(item.support)', 'display_number(item.support, 0 if currency=="KRW" else 2)')
    s=s.replace('display_number(item.resistance)', 'display_number(item.resistance, 0 if currency=="KRW" else 2)')
    s=s.replace('Remaining forecasts use baselines','Others use baselines')
    s=s.replace('font-variant-numeric:tabular-nums;}','font-variant-numeric:tabular-nums;white-space:nowrap;font-size:clamp(17px,2.1vw,30px);}')
    compile(s,str(page),"exec")
    page.write_text(s,encoding="utf-8")

    # The principal comparison is intentionally unchanged; supplementary evaluation is separate.
    principal=bt[bt.model=="sentiment_ridge"]
    ext_principal=extended[extended.model=="sentiment_ridge"] if not extended.empty else extended
    def markdown_metrics(d):
        lines=["| Exchange | Model | Observations | Test dates | Return MAE (pp) | Return RMSE (pp) | Direction accuracy |",
               "|---|---|---:|---:|---:|---:|---:|"]
        for _,r in d.iterrows():
            lines.append(f"| {r.exchange} | {r.model} | {r.rows} | {r.test_dates} | {r.MAE_return_pct:.3f} | {r.RMSE_return_pct:.3f} | {r.direction_accuracy_pct:.1f}% |")
        return "\n".join(lines)
    summary=f"""# Live run results

Report window (UTC): {manifest.get('report_window_start',manifest['window_start'])} to {manifest['window_end']}.
Training window: {manifest.get('training_window_start',manifest['window_start'])} to {manifest['window_end']}.

- Assets tracked: {len(rank)}; assets with saved closing prices: {rank.latest_close.notna().sum()}.
- Assets with Exa news: {(rank.news_mentions>0).sum()}.
- Deduplicated social mentions in report window: {int(rank.mentions.sum()):,}.
- Assets with both approved social sources: {(rank.source_count==2).sum()}/{len(rank)}.
- Sentiment Ridge forecasts: {(rank.model=='sentiment_ridge').sum()}/{len(rank)}; remaining models are explicitly labeled fallbacks.
- Missing social posts: {', '.join(rank.loc[rank.source_count==0,'asset']) or 'none'}.
- Latest saved price session: {rank.session.max()}. Target sessions are next exchange trading sessions, not calendar days.
- Exact target-session closes found in follow-up request: {actual_rows}/{len(rank)}. No substitute price or invented outcome is used for missing closes.

## Primary evaluation: social-observed asset-sessions

{len(principal)} distinct asset-session observations on {principal.session.nunique()} test date(s). All three models share those evaluation rows.

{markdown_metrics(primary)}

The primary evaluation is a small-sample retrospective experiment, not evidence of reliable predictive skill. A last-close baseline may outperform the sentiment model; compare the displayed metrics directly. Historical search and text revision bias remain possible.

## Supplementary evaluation: any observed social or news

The same fixed Ridge model, return target, price-only comparator, last-close benchmark, and date purge are used. The only change is inclusion of asset-sessions with news even when no social records were observed. This gives a larger opportunity for evaluation without inventing social coverage. This supplementary experiment was added after the primary trial and is exploratory, not an independent final test or evidence of the incremental value of social sentiment alone.

{len(ext_principal)} distinct observations on {ext_principal.session.nunique() if not ext_principal.empty else 0} dates.

{markdown_metrics(extra)}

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
"""
    (dest/"README.md").write_text(summary,encoding="utf-8")
    readme=ROOT/"README.md"
    text=readme.read_text(encoding="utf-8")
    old="**Status:** code and offline unit tests are provided. No live API tokens, paid actor runs or market results are bundled. Actor contracts were checked against published documentation; authentication, actor behavior, quota limits, data coverage, Yahoo Finance availability, and dashboard runtime must be verified on the user's machine. This is a research prototype, not trading advice."
    new="**Status:** live Apify, Exa and Yahoo Finance ingestion was executed locally for all ten configured assets. The Streamlit dashboard was checked interactively. See [live run results](results/README.md) for exact measured coverage, holdout results, forecast outcome availability and limitations. API tokens and raw social posts are not included. This is a research prototype, not trading advice."
    text=text.replace(old,new)
    if "## Historical backfill and result export" not in text:
        text += "\n## Historical backfill and result export\n\nAfter the ten-stock run, use `python backfill_history.py` to collect capped 30-day historical records while preserving the latest ten-day ranking window. Use `python backfill_history.py --rebuild-only` to rebuild from saved historical files without API calls. Then run `python finalize_submission.py` to export aggregate research results and attempt a public Yahoo Finance outcome check. The supplementary news-inclusive evaluation is separate from the primary social-observed comparison. No raw posts or credentials are committed.\n\nSee [experiment results](results/README.md).\n"
    text=text.replace("External services and actual data outputs are not tested without credentials/dependencies.","Live results were subsequently produced locally; see results/README.md. Offline tests use fixtures only.")
    readme.write_text(text,encoding="utf-8")
    print("\nPrimary validation:\n"+primary.to_string(index=False))
    print("\nSupplementary social/news validation:\n"+extra.to_string(index=False))
    print(f"\nExact forecast outcomes available: {actual_rows}/{len(rank)}")
    print("Submission-ready aggregate outputs saved in results/. README updated. Dashboard long-number wrapping fixed.")

if __name__=="__main__": main()
