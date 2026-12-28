"""SentimentIQ visual research terminal. Reads existing files; no API calls."""
import html
import json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sentimentiq.config import DATA, OUT

st.set_page_config(page_title="SentimentIQ | Market intelligence", page_icon="📊", layout="wide")
st.markdown("""
<style>
.stApp {background:#0b1220;color:#e2e8f0;}
[data-testid="stHeader"] {background:#0b1220dd;}
[data-testid="stSidebar"] {background:#101b2d;border-right:1px solid #22314a;}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label,[data-testid="stSidebar"] h2 {color:#dce9f9;}
.block-container {padding-top:2rem;padding-bottom:3rem;max-width:1600px;}
h1,h2,h3 {color:#f1f5f9 !important;letter-spacing:-.025em;}
p, label, [data-testid="stCaptionContainer"] {color:#adbed3;}
.siq-head {display:flex;justify-content:space-between;align-items:flex-end;gap:16px;margin:8px 0 22px;border-bottom:1px solid #24334a;padding-bottom:18px;}
.siq-title {font-size:34px;font-weight:800;color:#f8fafc;letter-spacing:-1.6px;line-height:1.1;}
.siq-title span {color:#42d9c2;}
.siq-sub {font-size:13px;color:#a5b5cb;margin-top:9px;}
.siq-date {color:#9aafc8;font-size:12px;line-height:1.5;text-align:right;}
.siq-card {border:1px solid #26374f;background:linear-gradient(140deg,#152336,#111c2c);border-radius:13px;padding:16px 18px 17px;min-height:108px;box-shadow:0 4px 12px #0002;}
.siq-label {font-size:12px;color:#9eb0c8;font-weight:600;}
.siq-value {font-size:30px;font-weight:750;color:#f8fafc;letter-spacing:-1px;margin:6px 0 2px;font-variant-numeric:tabular-nums;white-space:nowrap;font-size:clamp(17px,2.1vw,30px);}
.siq-note {font-size:11px;color:#8fa5be;}
.siq-card .accent {color:#42d9c2;}
[data-testid="stDataFrame"] {border:1px solid #26374f;border-radius:10px;}
[data-testid="stTabs"] button {color:#aabbd1;padding:10px 4px;font-size:14px;font-weight:600;}
[data-testid="stTabs"] button[aria-selected="true"] {color:#42d9c2;}
[data-testid="stExpander"] {border:1px solid #26374f;border-radius:12px;}
.stButton button,.stDownloadButton button {border:1px solid #34506d;border-radius:8px;background:#16273b;color:#dce9f9;}
@media(max-width:800px){.siq-head{display:block}.siq-date{text-align:left;margin-top:10px}.siq-value{font-size:24px}}
</style>
""", unsafe_allow_html=True)

def read(path):
    try:
        return pd.read_csv(path)
    except (FileNotFoundError,pd.errors.EmptyDataError):
        return pd.DataFrame()

def enc(x):
    return html.escape(str(x))

def card(label,value,note="",accent=False):
    st.markdown(f'<div class="siq-card"><div class="siq-label">{enc(label)}</div><div class="siq-value {"accent" if accent else ""}">{enc(value)}</div><div class="siq-note">{enc(note)}</div></div>',unsafe_allow_html=True)

def show_chart(fig,height=330):
    fig.update_layout(template="plotly_dark", paper_bgcolor="#111c2c",plot_bgcolor="#111c2c",
        font=dict(family="Arial",size=12,color="#bdcce0"), title_font=dict(size=16,color="#e8f0fc"),
        margin=dict(l=23,r=18,t=55,b=65), height=height, colorway=["#42d9c2","#7298f5","#fbbf24","#f87171","#a78bfa"],
        legend=dict(orientation="h",yanchor="top",y=-0.18,xanchor="left",x=0),
        hoverlabel=dict(bgcolor="#22314a",font_color="#f1f5f9"), xaxis=dict(gridcolor="#20314a",zerolinecolor="#344961"),
        yaxis=dict(gridcolor="#20314a",zerolinecolor="#344961"))
    st.plotly_chart(fig,use_container_width=True,config={"displaylogo":False,"responsive":True})

def display_number(x,d=2):
    return "—" if pd.isna(x) else f"{x:,.{d}f}"

def pretty_date(x):
    try: return pd.Timestamp(x).strftime("%d %b %Y")
    except (ValueError,TypeError): return "Unknown"

rank=read(OUT/"rankings.csv")
scored=read(OUT/"scored_posts.csv")
prices=read(DATA/"prices.csv")
coverage=read(DATA/"ingestion_log.csv")
backtest=read(OUT/"backtest.csv")
metrics=read(OUT/"metrics.csv")
manifest=DATA/"manifest.json"
m=json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
window=pretty_date(m.get("report_window_start",m.get("window_start")))+" – "+pretty_date(m.get("window_end"))
st.markdown(f'<div class="siq-head"><div><div class="siq-title">Sentiment<span>IQ</span></div><div class="siq-sub">Asian equities · Sentiment &amp; next-session price research</div></div><div class="siq-date">REPORT WINDOW (UTC)<br><strong>{enc(window)}</strong></div></div>', unsafe_allow_html=True)

if rank.empty:
    st.info("No saved output. Run `python run.py` and refresh.")
    st.stop()

with st.sidebar:
    st.markdown("## Market coverage")
    exchange=st.radio("Exchange",["All","HKEX","KRX"],horizontal=False,format_func=lambda v:{"All":"All markets","HKEX":"Hong Kong · HKEX","KRX":"South Korea · KRX"}[v])
    order=st.selectbox("Sort rankings by",["mentions","sentiment","predicted_return_pct"],
        format_func=lambda x:{"mentions":"Social mentions","sentiment":"Sentiment score","predicted_return_pct":"Forecast return"}[x])
    st.divider()
    st.caption("Sources")
    st.markdown("**HKEX:** LIHKG + Telegram  \n**KRX:** Naver + Telegram  \n**News:** Exa  \n**Prices:** Yahoo Finance")
    if m.get("training_window_start"):
        st.caption("Training history: "+pretty_date(m["training_window_start"])+" – "+pretty_date(m["training_window_end"]))
    st.divider()
    st.caption("Research prototype. No positions are held or orders placed. Prices are the latest saved completed-session closes, not live quotes.")

r=rank if exchange=="All" else rank[rank.exchange==exchange]
r=r.sort_values(order,ascending=False,na_position="last").copy()
tickers=r.ticker.tolist()
if r.empty:
    st.info("No assets in this market.");st.stop()
both=int((r.source_count==2).sum())
model_count=int((r.model=="sentiment_ridge").sum())
a,b,c,d=st.columns(4)
with a: card("TRACKED ASSETS",len(r),"HKEX / KRX universe")
with b: card("SOCIAL MENTIONS",f"{int(r.mentions.sum()):,}","Deduplicated ten-day sample",True)
with c: card("TWO-SOURCE COVERAGE",f"{both}/{len(r)}","Assets with both social sources")
with d: card("SENTIMENT FORECASTS",f"{model_count}/{len(r)}","Others use baselines")

if both<len(r):
    st.warning("Some assets lack coverage from both social sources. Missing scores are unavailable, not neutral.")
latest=r["session"].dropna()
if not latest.empty:
    st.caption("Price data as of latest saved session: **"+pretty_date(latest.max())+"**. Forecasts refer to the next session after each saved close; no live quote or verified outcome is implied.")

market,asset_tab,validation,audit=st.tabs(["Market intelligence","Asset detail","Model evaluation","Data & coverage"])
cc=st.column_config
with market:
    st.subheader("Market rankings")
    left,right=st.columns(2)
    with left:
        f=px.bar(r.sort_values("mentions"),x="mentions",y="ticker",orientation="h",color="exchange",
              color_discrete_map={"HKEX":"#7298f5","KRX":"#42d9c2"},title="Social mentions by asset",
              labels={"ticker":"","mentions":"Distinct posts","exchange":"Exchange"},hover_data=["asset"])
        show_chart(f,365)
    with right:
        v=r[r.sentiment.notna()].sort_values("sentiment")
        if v.empty:
            st.info("No sentiment data for these assets.")
        else:
            f=go.Figure(go.Bar(x=v.sentiment,y=v.ticker,orientation="h",
                marker_color=["#42d9c2" if x>.15 else "#f87171" if x<-.15 else "#8497b0" for x in v.sentiment],
                customdata=v.asset,hovertemplate="%{customdata}<br>Score: %{x:.3f}<extra></extra>"))
            f.update_layout(title="Social sentiment · bearish to bullish",xaxis_range=[-1,1],xaxis_title="Mean score",yaxis_title="")
            f.add_vline(x=0,line_color="#8192aa",line_width=1)
            show_chart(f,365)
    columns=["ticker","asset","exchange","currency","session","latest_close","mentions","source_count","sentiment","sentiment_direction","news_mentions","target_session","forecast_close","predicted_return_pct","model"]
    st.dataframe(r[columns],hide_index=True,use_container_width=True,column_config={
        "ticker":"Ticker","asset":"Company","exchange":"Market","currency":"CCY","session":"Price date","latest_close":cc.NumberColumn("Close",format="%.2f"),
        "mentions":cc.NumberColumn("Mentions",format="%d"),"source_count":cc.NumberColumn("Social sources",format="%d"),
        "sentiment":cc.NumberColumn("Sentiment",format="%+.3f"),"sentiment_direction":"Direction","news_mentions":"News",
        "target_session":"Forecast date","forecast_close":cc.NumberColumn("Forecast",format="%.2f"),
        "predicted_return_pct":cc.NumberColumn("Return %",format="%+.2f%%"),"model":"Model"})
    st.download_button("Download market rankings",r.to_csv(index=False),"rankings.csv","text/csv")

with asset_tab:
    ticker=st.selectbox("Select an asset",tickers,format_func=lambda t:f"{t}  ·  {r.loc[r.ticker==t,'asset'].iloc[0]}")
    item=r[r.ticker==ticker].iloc[0]
    st.subheader(f"{item.asset} · {item.ticker}")
    currency=item.currency
    c1,c2,c3,c4=st.columns(4)
    with c1: card("SAVED CLOSE",display_number(item.latest_close, 0 if currency=="KRW" else 2),f"{currency} · {pretty_date(item.session)}")
    with c2: card("NEXT-SESSION FORECAST",display_number(item.forecast_close, 0 if currency=="KRW" else 2),f"{currency} · {display_number(item.predicted_return_pct)}% return",item.model=="sentiment_ridge")
    with c3: card("SUPPORT",display_number(item.support, 0 if currency=="KRW" else 2),f"{currency} · 20-session trailing low")
    with c4: card("RESISTANCE",display_number(item.resistance, 0 if currency=="KRW" else 2),f"{currency} · 20-session trailing high")
    st.caption(f"Target: {pretty_date(item.target_session)} · {item.model} · {item.position}")
    if not prices.empty:
        p=prices[prices.ticker==ticker].sort_values("session").tail(45)
        if not p.empty:
            f=go.Figure(go.Candlestick(x=p.session,open=p.open,high=p.high,low=p.low,close=p.close,name="OHLC",
                increasing_line_color="#42d9c2",decreasing_line_color="#f87171"))
            if pd.notna(item.forecast_close) and pd.notna(item.target_session):
                f.add_trace(go.Scatter(x=[p.session.iloc[-1],item.target_session],y=[p.close.iloc[-1],item.forecast_close],mode="lines+markers",name="Forecast",line=dict(dash="dash",color="#fbbf24",width=2)))
            for val,label,col in [(item.support,"Support","#42d9c2"),(item.resistance,"Resistance","#f87171")]:
                if pd.notna(val): f.add_hline(y=val,line_dash="dot",line_color=col,annotation_text=label)
            f.update_layout(title="Price history & forecast",xaxis_rangeslider_visible=False,yaxis_title=currency)
            show_chart(f,440)
    if not scored.empty:
        s=scored[scored.ticker==ticker].copy()
        if not s.empty:
            s["day"]=pd.to_datetime(s.published_utc,utc=True,format="mixed").dt.date
            daily=s.groupby(["day","source"],as_index=False).sentiment.mean()
            show_chart(px.line(daily,x="day",y="sentiment",color="source",markers=True,title="Daily sentiment by source",range_y=[-1,1]),300)
            with st.expander("Recent posts and news evidence"):
                st.dataframe(s[["source","published_utc","text","sentiment","lexicon_hits","likes","views","reposts","author_followers","channel_subscribers","url"]].sort_values("published_utc",ascending=False),hide_index=True,use_container_width=True,column_config={"url":cc.LinkColumn("Source link"),"sentiment":cc.NumberColumn("Score",format="%+.3f")})
        else: st.info("No recent social or news evidence for this asset.")

with validation:
    st.subheader("Chronological out-of-sample evaluation")
    st.caption("Expanding window with a purged boundary; all compared models use matching evaluation samples. Error units are return percentage points.")
    if backtest.empty or metrics.empty:
        st.warning("Insufficient dated sentiment samples. No model accuracy is claimed.")
    else:
        b=backtest[backtest.ticker.isin(tickers)]
        mt=metrics if exchange=="All" else metrics[metrics.exchange==exchange]
        actual=b[b.model=="sentiment_ridge"]
        if not b.empty and not mt.empty:
            k1,k2,k3=st.columns(3)
            with k1: card("HOLDOUT ASSET-SESSIONS",len(actual),"One observation per ticker/session")
            with k2: card("TEST DATES",actual.session.nunique(),"Distinct forecast origins")
            with k3: card("COMPARED MODELS",b.model.nunique(),"Sentiment / price / last-close")
            st.warning("Small-sample retrospective validation is exploratory. It does not establish reliable predictive skill.")
            f=px.bar(mt,x="exchange",y="MAE_return_pct",color="model",barmode="group",
                color_discrete_map={"sentiment_ridge":"#42d9c2","price_only_ridge":"#7298f5","last_close":"#8497b0"},
                title="Return error by model · lower is better",labels={"MAE_return_pct":"MAE (percentage points)","exchange":"Market","model":"Model"})
            show_chart(f,350)
            st.dataframe(mt,hide_index=True,use_container_width=True,column_config={
                "rows":"Observations","test_dates":"Test dates","MAE_return_pct":cc.NumberColumn("Return MAE",format="%.3f"),
                "RMSE_return_pct":cc.NumberColumn("Return RMSE",format="%.3f"),"direction_accuracy_pct":cc.NumberColumn("Direction accuracy %",format="%.1f%%")})
            if not actual.empty:
                f=px.scatter(actual.assign(actual_pct=actual.actual_return*100,pred_pct=actual.pred_return*100),x="actual_pct",y="pred_pct",color="ticker",
                    hover_data=["session","target_session"],title="Predicted vs realised return",labels={"actual_pct":"Actual return (%)","pred_pct":"Predicted return (%)"})
                lo=min(actual.actual_return.min()*100, actual.pred_return.min()*100)
                hi=max(actual.actual_return.max()*100, actual.pred_return.max()*100)
                if lo!=hi: f.add_shape(type="line",x0=lo,y0=lo,x1=hi,y1=hi,line=dict(color="#8497b0",dash="dash"))
                show_chart(f,330)
            st.download_button("Download holdout predictions",b.to_csv(index=False),"backtest.csv","text/csv")
        else: st.info("No evaluated observations in this market.")

with audit:
    st.subheader("Source coverage")
    matrix=r[["ticker","asset","local_mentions","telegram_mentions","news_mentions","source_count"]]
    st.dataframe(matrix,hide_index=True,use_container_width=True,column_config={"local_mentions":"LIHKG or Naver","telegram_mentions":"Telegram","news_mentions":"Exa news","source_count":"Social sources"})
    if not scored.empty:
        s=scored[scored.ticker.isin(tickers)]
        if not s.empty:
            counts=s.groupby(["ticker","source"]).size().reset_index(name="distinct_records")
            show_chart(px.bar(counts,x="ticker",y="distinct_records",color="source",title="Ten-day records by source",labels={"distinct_records":"Distinct records","ticker":"Ticker"}),350)
    if not coverage.empty:
        with st.expander("API collection logs and reproducibility"):
            st.dataframe(coverage[coverage.ticker.isin(tickers)],hide_index=True,use_container_width=True)
    st.caption("Engagement and follower counts are saved when exposed, but excluded from historical features because collection-time values could leak future information. Public-source sampling is capped; absent records and unknown engagement are not fabricated.")
