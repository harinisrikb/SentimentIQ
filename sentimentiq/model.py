"""Session-close prediction of next-session return; expanding, purged daily holdouts."""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from .sentiment import direction

PRICE=["ret1","ret5","volatility5","range_pct","volume_ratio","ma_gap"]
SOCIAL=["local_sentiment","telegram_sentiment","news_sentiment","local_log_count","telegram_log_count","news_log_count","local_present","telegram_present","news_present"]
FEATURES=PRICE+SOCIAL

def feature_panel(prices,posts,assets,start):
    rows=[]
    posts=posts.copy()
    posts["published_utc"]=pd.to_datetime(posts["published_utc"],utc=True,format="mixed",errors="coerce")
    for a in assets:
        p=prices[prices.ticker==a.ticker].copy()
        if p.empty: continue
        p["close_utc"]=pd.to_datetime(p["close_utc"],utc=True,format="mixed")
        p=p.sort_values("close_utc").drop_duplicates("session")
        for c in ["open","high","low","close","volume"]: p[c]=pd.to_numeric(p[c],errors="coerce")
        p=p[p.close.gt(0)].copy()
        p["ret1"]=p.close.pct_change(fill_method=None)
        p["ret5"]=p.close.pct_change(5,fill_method=None)
        p["volatility5"]=p.ret1.rolling(5).std()
        p["range_pct"]=(p.high-p.low)/p.close
        p["volume_ratio"]=p.volume/p.volume.rolling(5).mean().replace(0,np.nan)-1
        p["ma_gap"]=p.close/p.close.rolling(5).mean()-1
        p["support"]=p.low.rolling(20,min_periods=5).min()
        p["resistance"]=p.high.rolling(20,min_periods=5).max()
        p["target_close"]=p.close.shift(-1)
        p["target_session"]=p.session.shift(-1)
        p["target_time"]=p.close_utc.shift(-1)
        # Do not treat a skipped/missing bar as next session.
        mismatch=p.target_session!=p.next_session
        p.loc[mismatch,["target_close","target_time"]]=[np.nan,pd.NaT]
        p["target_return"]=p.target_close/p.close-1
        p["previous_close"]=p.close_utc.shift(1)
        ap=posts[posts.ticker==a.ticker]
        for _,r in p.iterrows():
            d=r.to_dict()
            lo=r.previous_close
            available=pd.notna(lo) and lo>=start
            subset=ap[(ap.published_utc>lo)&(ap.published_utc<=r.close_utc)] if available else ap.iloc[:0]
            for key,source in [("local",a.sources[0]),("telegram","Telegram"),("news","Exa")]:
                s=subset[subset.source==source]
                d[key+"_sentiment"]=s.sentiment.mean() if len(s) else np.nan
                d[key+"_log_count"]=np.log1p(len(s)) if available else np.nan
                d[key+"_present"]=int(len(s)>0)
            d["in_window"]=bool(available)
            d["social_present"]=d["local_present"]+d["telegram_present"]
            rows.append(d)
    return pd.DataFrame(rows).replace([np.inf,-np.inf],np.nan)

def estimator(cols):
    return make_pipeline(SimpleImputer(strategy="constant",fill_value=0,keep_empty_features=True),
                         StandardScaler(),Ridge(alpha=10.0))

def fit_predict(train,test,cols):
    model=estimator(cols).fit(train[cols],train.target_return)
    return model.predict(test[cols])

def walk_forward(panel,min_train_dates=3,min_rows=8):
    """Test simultaneously by global session DATE; train only fully matured labels on earlier dates.
    This intentionally purges labels on the test session, a conservative one-session gap.
    """
    if panel.empty: return pd.DataFrame()
    sample=panel[(panel.in_window)&(panel.social_present>0)&panel.target_return.notna()].copy()
    output=[]
    for day in sorted(sample.session.unique()):
        train=sample[(sample.session<day)&(sample.target_session<day)]
        test=sample[sample.session==day]
        if train.session.nunique()<min_train_dates or len(train)<min_rows: continue
        for method,cols in [("sentiment_ridge",FEATURES),("price_only_ridge",PRICE),("last_close",None)]:
            predictions=fit_predict(train,test,cols) if cols else np.zeros(len(test))
            for (_,r),pred in zip(test.iterrows(),predictions):
                output.append(dict(ticker=r.ticker,exchange=r.exchange,session=day,target_session=r.target_session,
                   close=r.close,actual_close=r.target_close,actual_return=r.target_return,pred_return=pred,
                   predicted_close=r.close*(1+pred),model=method,train_rows=len(train),train_last_target=train.target_session.max()))
    return pd.DataFrame(output)

def metrics(oos):
    if oos.empty: return pd.DataFrame(columns=["exchange","model","rows","test_dates","MAE_return_pct","RMSE_return_pct","direction_accuracy_pct"])
    out=[]
    for (ex,m),p in oos.groupby(["exchange","model"]):
        err=p.pred_return-p.actual_return
        out.append(dict(exchange=ex,model=m,rows=len(p),test_dates=p.session.nunique(),
          MAE_return_pct=100*err.abs().mean(),RMSE_return_pct=100*np.sqrt((err**2).mean()),
          direction_accuracy_pct=100*(np.sign(p.pred_return)==np.sign(p.actual_return)).mean()))
    return pd.DataFrame(out)

def forecast(panel,posts,assets,min_rows=8):
    out=[]
    for a in assets:
        ap=posts[posts.ticker==a.ticker]
        social=ap[ap.source.isin(a.sources)]
        news=ap[ap.source=="Exa"]
        coverage={source:int((social.source==source).sum()) for source in a.sources}
        row=dict(ticker=a.ticker,asset=a.name,exchange=a.exchange,currency=a.currency,
          mentions=len(social),local_mentions=coverage[a.sources[0]],telegram_mentions=coverage["Telegram"],
          source_count=sum(v>0 for v in coverage.values()),news_mentions=len(news),
          sentiment=social.sentiment.mean(),news_sentiment=news.sentiment.mean(),
          sentiment_direction=direction(social.sentiment.mean()),
          position="Not monitored; no portfolio supplied",latest_close=np.nan,forecast_close=np.nan,
          predicted_return_pct=np.nan,support=np.nan,resistance=np.nan,session="",target_session="",model="Unavailable")
        p=panel[panel.ticker==a.ticker] if not panel.empty else panel
        if not p.empty:
            last=p.sort_values("close_utc").iloc[[-1]]
            r=last.iloc[0]
            row.update(latest_close=r.close,session=r.session,target_session=r.next_session,support=r.support,resistance=r.resistance)
            # Use only labels whose close preceded the prediction cutoff across both exchanges.
            mature=panel[(panel.target_time<=r.close_utc)&(panel.session<r.session)&panel.target_return.notna()]
            train=mature[(mature.in_window)&(mature.social_present>0)]
            if len(train)>=min_rows and train.session.nunique()>=3 and r.social_present>0 and row["source_count"]==2:
                pred=fit_predict(train,last,FEATURES)[0]; method="sentiment_ridge"
            elif len(mature)>=30:
                pred=fit_predict(mature,last,PRICE)[0]; method="price_only_ridge (fallback)"
            else:
                pred=0.; method="last_close (fallback)"
            row.update(forecast_close=r.close*(1+pred),predicted_return_pct=100*pred,model=method,
                       prediction_direction="Up" if pred>0 else "Down" if pred<0 else "Flat")
        out.append(row)
    return pd.DataFrame(out).sort_values(["exchange","mentions","sentiment"],ascending=[True,False,False])
