import pandas as pd
from .config import DATA

def collect_prices(assets, end, history_days=365):
    import yfinance as yf
    import exchange_calendars as xcals
    frames=[]
    for asset in assets:
        try:
            cal=xcals.get_calendar("XHKG" if asset.exchange=="HKEX" else "XKRX")
            start=(end-pd.Timedelta(days=history_days)).date()
            df=yf.Ticker(asset.ticker).history(start=str(start),end=str(end.date()+pd.Timedelta(days=1)),auto_adjust=False,actions=False,timeout=20)
            if df.empty: raise ValueError("No returned OHLCV")
            records=[]
            for day,row in df.iterrows():
                session=pd.Timestamp(day.date())
                if not cal.is_session(session): continue
                close=cal.session_close(session)
                if close>end: continue
                records.append({"ticker":asset.ticker,"exchange":asset.exchange,"session":str(session.date()),"close_utc":close,
                  "open":row["Open"],"high":row["High"],"low":row["Low"],"close":row["Close"],"volume":row["Volume"],
                  "next_session":str(cal.next_session(session).date())})
            if not records: raise ValueError("No completed exchange sessions")
            frames.append(pd.DataFrame(records)); print(f"{asset.ticker} prices: {len(records)} bars",flush=True)
        except Exception as exc:
            print(f"{asset.ticker} prices FAILED: {exc}",flush=True)
    columns=["ticker","exchange","session","close_utc","open","high","low","close","volume","next_session"]
    prices=pd.concat(frames,ignore_index=True) if frames else pd.DataFrame(columns=columns)
    prices.to_csv(DATA/"prices.csv",index=False)
    return prices
