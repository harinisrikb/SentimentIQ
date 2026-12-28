"""CLI entry point: python run.py --help."""
import argparse
import json
import pandas as pd
from sentimentiq.config import ASSETS,DATA,OUT,load_env,actor_id
from sentimentiq.ingest import collect,COLS
from sentimentiq.sentiment import add_scores
from sentimentiq.prices import collect_prices
from sentimentiq.model import feature_panel,walk_forward,metrics,forecast

def main():
    load_env()
    p=argparse.ArgumentParser()
    p.add_argument("--days",type=int,default=10,help="Rolling social/news window, calendar days")
    p.add_argument("--limit",type=int,default=60,help="Apify result cap per stock/query")
    p.add_argument("--news-limit",type=int,default=12)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--telegram-terms",type=int,default=1,choices=range(1,6),help="1=local company name (free-plan friendly); 5=all aliases/ticker/cashtag/code")
    p.add_argument("--lihkg-details",type=int,default=3,choices=range(0,11),help="Fetch up to N matching full LIHKG threads per HK ticker (0 = titles only)")
    p.add_argument("--reuse",action="store_true",help="Rebuild from previous real CSV files; no API calls")
    p.add_argument("--tickers",nargs="+",help="Limit to selected tickers, for smoke tests")
    args=p.parse_args()
    if not (1<=args.days<=365 and 1<=args.limit<=1000 and 1<=args.workers<=8 and 1<=args.news_limit<=100): p.error("Invalid caps")
    assets=[a for a in ASSETS if not args.tickers or a.ticker in args.tickers]
    if not assets: p.error("No matching configured tickers")
    DATA.mkdir(exist_ok=True); OUT.mkdir(exist_ok=True)
    end=pd.Timestamp.now(tz="UTC"); start=end-pd.Timedelta(days=args.days)
    manifest={"window_start":str(start),"window_end":str(end),"actors":{s:actor_id(s) for s in ["LIHKG","Naver","Telegram"]},"tickers":[a.ticker for a in assets],"args":vars(args),"sentiment_method":"finance lexicon zh-Hant/zh-Hans/ko/en"}
    if args.reuse:
        old=json.loads((DATA/"manifest.json").read_text())
        start=pd.Timestamp(old["window_start"]); end=pd.Timestamp(old["window_end"])
        posts=pd.read_csv(DATA/"posts.csv",dtype={"id":str})
        prices=pd.read_csv(DATA/"prices.csv",dtype={"ticker":str,"session":str,"next_session":str})
        manifest=old
    else:
        posts=collect(assets,start,end,args.limit,args.news_limit,args.workers,args.telegram_terms,args.lihkg_details)
        prices=collect_prices(assets,end)
        (DATA/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    posts=add_scores(posts)
    posts.to_csv(OUT/"scored_posts.csv",index=False)
    panel=feature_panel(prices,posts,assets,start)
    oos=walk_forward(panel)
    results=forecast(panel,posts,assets)
    panel.to_csv(OUT/"features.csv",index=False)
    oos.to_csv(OUT/"backtest.csv",index=False)
    metrics(oos).to_csv(OUT/"metrics.csv",index=False)
    results.to_csv(OUT/"rankings.csv",index=False)
    print(results[["ticker","mentions","source_count","latest_close","forecast_close","model"]].to_string(index=False))
    print(f"Saved outputs. {sum(results.source_count==2)}/{len(assets)} assets have both social sources. Out-of-sample rows: {len(oos)}.")
    print("Next: python -m streamlit run dashboard.py")
if __name__=="__main__": main()
