"""Incremental historical backfill for SentimentIQ. No changes to .env or original run.py.
Run from the extracted project directory: python backfill_history.py
The 10-day reporting window is unchanged; older observations are training-only.
Review API account budgets before running; use --rebuild-only to avoid API calls.
"""
import argparse
import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import pandas as pd
from sentimentiq.config import ASSETS, DATA, OUT, actor_id, load_env
from sentimentiq.ingest import apify, exa, normalize, COLS
from sentimentiq.sentiment import add_scores
from sentimentiq.model import feature_panel, forecast, walk_forward, metrics

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--history-days",type=int,default=30)
    cli.add_argument("--naver-limit",type=int,default=400,help="Per Korean ticker, default 400")
    cli.add_argument("--rebuild-only",action="store_true")
    args=cli.parse_args()
    if not 10<=args.history_days<=90 or not 1<=args.naver_limit<=600:
        cli.error("Choose history-days 10–90, naver-limit 1–600")
    load_env()
    manifest_path=DATA/"manifest.json"
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    end=pd.Timestamp(manifest["window_end"])
    recent_start=end-pd.Timedelta(days=10)
    start=end-pd.Timedelta(days=args.history_days)
    assets=[a for a in ASSETS if a.ticker in manifest["tickers"]]
    if len(assets)!=10:
        raise RuntimeError("First run the complete 10-ticker pipeline.")
    base=DATA/"posts.csv"
    old=pd.read_csv(base,dtype={"id":str,"ticker":str})
    old["published_utc"]=pd.to_datetime(old.published_utc,utc=True,format="mixed")
    logs=pd.read_csv(DATA/"ingestion_log.csv")
    if not args.rebuild_only:
        print("Backing up current 10-day files...",flush=True)
        backup=DATA/"pre_backfill_backup"
        backup.mkdir(exist_ok=True)
        for file in [base,manifest_path,DATA/"ingestion_log.csv"]:
            target=backup/file.name
            if not target.exists(): shutil.copy2(file,target)
        hk=[a for a in assets if a.exchange=="HKEX"]
        kr=[a for a in assets if a.exchange=="KRX"]
        jobs=[]
        # Increase Naver cap selectively; massive boards may still contain only recent posts.
        jobs.append(("Naver",kr,start,end,{"stocks":[a.code for a in kr],
            "dateFrom":start.tz_convert("Asia/Seoul").strftime("%Y-%m-%d"),
            "maxResults":args.naver_limit},args.naver_limit*len(kr)))
        for a in hk:
            # Max 40 rows per ticker: modest, historical social search.
            jobs.append(("LIHKG",[a],start,end,{"mode":"search","keywords":[a.aliases[0],a.name],
                "order":"desc_create_time","dateFrom":start.tz_convert("Asia/Hong_Kong").strftime("%m/%d/%y"),
                "maxItems":20,"onlyNew":False},40))
        # Telegram older-date slices plus a targeted recent retry for absent second sources.
        for a in assets:
            env="TELEGRAM_HK_CHANNELS" if a.exchange=="HKEX" else "TELEGRAM_KR_CHANNELS"
            channels=[x.strip() for x in os.getenv(env,"").split(",") if x.strip()]
            for days_ago in [10,20]:
                hi=end-pd.Timedelta(days=days_ago)
                lo=max(start,hi-pd.Timedelta(days=10))
                if hi<=lo: continue
                jobs.append(("Telegram",[a],lo,hi,{"channels":channels,"keywords":[a.aliases[0]],
                    "since":lo.strftime("%Y-%m-%d"),"until":hi.strftime("%Y-%m-%d"),
                    "maxChannelsPerKeyword":2,"maxPostsScannedPerChannel":800,"maxPostsPerChannel":20},40))
            recent_existing=old[(old.ticker==a.ticker)&(old.source=="Telegram")&
                (old.published_utc>=recent_start)]
            if recent_existing.empty:
                jobs.append(("Telegram",[a],recent_start,end,{"channels":channels,"keywords":[a.ticker],
                    "since":recent_start.strftime("%Y-%m-%d"),"until":end.strftime("%Y-%m-%d"),
                    "maxChannelsPerKeyword":2,"maxPostsScannedPerChannel":600,"maxPostsPerChannel":20},40))
            jobs.append(("Exa",[a],start,recent_start,{},15))
        print(f"Backfill: {len(jobs)} API jobs, capped; monitor account credits.",flush=True)

        def job(item):
            source,aa,lo,hi,payload,cap=item
            records=[]; audit=[]
            try:
                raw,meta=exa(aa[0],lo,hi,cap) if source=="Exa" else apify(source,payload,cap)
                for a in aa:
                    rows=normalize(raw,source,a,lo,hi)
                    records.extend(rows)
                    audit.append(dict(ticker=a.ticker,source=source,status="history ok" if rows else "history no matches",
                        records=len(rows),query=json.dumps(payload,ensure_ascii=False),**meta))
            except Exception as e:
                for a in aa:
                    audit.append(dict(ticker=a.ticker,source=source,status="history error",records=0,
                        query=json.dumps(payload,ensure_ascii=False),error=str(e)[:300],
                        actor=actor_id(source) if source!="Exa" else ""))
            return records,audit
        records=[]; audit=[]
        with ThreadPoolExecutor(max_workers=4) as pool:
            for future in as_completed([pool.submit(job,j) for j in jobs]):
                rows,entries=future.result()
                records.extend(rows); audit.extend(entries)
                print(" | ".join(f"{a['ticker']} {a['source']}: {a['status']} ({a['records']})" for a in entries),flush=True)
        added=pd.DataFrame(records,columns=COLS)
        posts=pd.concat([old,added],ignore_index=True).drop_duplicates(["ticker","source","id"],keep="first")
        posts["published_utc"]=pd.to_datetime(posts.published_utc,utc=True,format="mixed")
        posts.to_csv(DATA/"history_posts.csv",index=False)
        pd.concat([logs,pd.DataFrame(audit)],ignore_index=True).to_csv(DATA/"ingestion_log.csv",index=False)
        print(f"Unique collected posts: {len(posts)} ({len(posts)-len(old)} added).",flush=True)
    else:
        posts=pd.read_csv(DATA/"history_posts.csv",dtype={"id":str,"ticker":str})
        posts["published_utc"]=pd.to_datetime(posts.published_utc,utc=True,format="mixed")

    posts=posts[(posts.published_utc>=start)&(posts.published_utc<=end)]
    scored=add_scores(posts)
    recent=scored[scored.published_utc>=recent_start].copy()
    prices=pd.read_csv(DATA/"prices.csv",dtype={"ticker":str,"session":str,"next_session":str})
    panel=feature_panel(prices,scored,assets,start)
    backtest=walk_forward(panel)
    result=forecast(panel,recent,assets)
    scored.to_csv(OUT/"training_posts.csv",index=False)
    recent.to_csv(OUT/"scored_posts.csv",index=False)
    panel.to_csv(OUT/"features.csv",index=False)
    backtest.to_csv(OUT/"backtest.csv",index=False)
    metrics(backtest).to_csv(OUT/"metrics.csv",index=False)
    result.to_csv(OUT/"rankings.csv",index=False)
    manifest["training_window_start"]=str(start)
    manifest["training_window_end"]=str(end)
    manifest["report_window_start"]=str(recent_start)
    manifest["backfill_note"]="Use backfill_history.py --rebuild-only to regenerate using stored historical snapshots. Report stays 10 days; training can span 30 days."
    manifest_path.write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print("\n10-day market rankings and next-session forecasts:")
    print(result[["ticker","mentions","source_count","session","target_session","model"]].to_string(index=False))
    print("\nHistorical sentiment features by session:")
    print(panel[panel.in_window].groupby("session")[["local_present","telegram_present","news_present"]].sum().to_string())
    print("\nChronological validation:")
    print(metrics(backtest).to_string(index=False) if not backtest.empty else "Insufficient usable dated samples; no accuracy claimed.")
    print(f"Holdout prediction rows: {len(backtest)} (three models per evaluated sample).")
    print("Run: python -m streamlit run dashboard.py")

if __name__=="__main__":
    main()
