"""Real API connectors. Never invent rows. All ingestion errors become coverage records."""
import json, re, time, hashlib, os
from urllib.request import Request, urlopen
from urllib.parse import urlencode, quote
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor, as_completed
import pandas as pd
from .config import DATA, actor_id

COLS = ["ticker","source","id","published_utc","collected_utc","text","url",
        "likes","reposts","views","author_followers","channel_subscribers","reactions","record_kind"]

def json_request(url, headers, payload=None, timeout=50):
    req = Request(url, data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode(),
                  headers={"Content-Type":"application/json",**headers})
    for attempt in range(3 if payload is None else 1):
        try:
            with urlopen(req, timeout=timeout) as res:
                return json.load(res)
        except HTTPError as e:
            if payload is None and e.code in (429,500,502,503,504) and attempt < 2:
                time.sleep(2**attempt); continue
            raise RuntimeError(f"HTTP {e.code} from {req.host}") from None

def apify(source, payload, cap):
    token = os.getenv("APIFY_TOKEN")
    if not token: raise RuntimeError("APIFY_TOKEN missing")
    aid = actor_id(source).replace("/", "~")
    root = "https://api.apify.com/v2"
    headers = {"Authorization":"Bearer "+token}
    params = urlencode({"timeout":240,"maxItems":cap})
    run = json_request(f"{root}/acts/{quote(aid,safe='~')}/runs?{params}",headers,payload)["data"]
    rid = run["id"]
    deadline = time.monotonic()+300
    while run["status"] not in {"SUCCEEDED","FAILED","ABORTED","TIMED-OUT"}:
        if time.monotonic()>deadline: raise RuntimeError(f"Actor polling timed out, run {rid}; inspect console")
        time.sleep(3)
        run = json_request(f"{root}/actor-runs/{rid}",headers)["data"]
    if run["status"]!="SUCCEEDED": raise RuntimeError(f"Actor {run['status']}, run {rid}")
    dataset = run["defaultDatasetId"]
    rows = json_request(f"{root}/datasets/{dataset}/items?clean=true&limit={cap}",headers)
    return rows, {"actor":actor_id(source),"run_id":rid,"dataset_id":dataset,"raw_rows":len(rows)}

def exa(asset, start, end, count):
    token = os.getenv("EXA_API_KEY")
    if not token: raise RuntimeError("EXA_API_KEY missing")
    response = json_request("https://api.exa.ai/search",{"x-api-key":token},{
        "query": f"{asset.name} {asset.aliases[0]} {asset.ticker} stock market earnings business financial news",
        "type":"auto","category":"news","numResults":count,
        "startPublishedDate":start.isoformat(),"endPublishedDate":end.isoformat()})
    rows = response.get("results",[])
    return rows, {"provider":"Exa","raw_rows":len(rows)}

def utc(value, zone="UTC"):
    if value is None or value=="": return pd.NaT
    try:
        if isinstance(value,(float,int)):
            return pd.to_datetime(value,unit="ms" if abs(value)>1e11 else "s",utc=True)
        t=pd.Timestamp(value)
        return (t.tz_localize(zone) if t.tzinfo is None else t).tz_convert("UTC")
    except (ValueError,TypeError,OverflowError): return pd.NaT

def pick(row,*keys):
    return next((row[k] for k in keys if k in row and row[k] is not None and row[k]!=""),None)

def numeric(x):
    try: return float(x) if float(x)>=0 else None
    except (ValueError,TypeError): return None

def relevant(text,asset):
    text=text.casefold()
    for alias in (*asset.aliases,asset.name):
        if alias.isascii():
            if re.search(r"(?<!\w)"+re.escape(alias.casefold())+r"(?!\w)",text): return True
        elif alias.casefold() in text: return True
    return bool(re.search(r"(?<!\d)"+re.escape(asset.code)+r"(?!\d)",text))

def normalize(rows,source,asset,start,end):
    result=[]
    for r in rows:
        if not isinstance(r,dict) or r.get("type") in {"notice","error","status","channel"}: continue
        if source=="Naver":
            if r.get("type")!="post" or r.get("postType")=="itemNewsPrice": continue
            if str(r.get("stockCode","")) != asset.code: continue
        if source=="LIHKG":
            body = r.get("own_text") if r.get("own_text") is not None else r.get("content")
            text=" ".join(str(x) for x in [r.get("title"),body] if x)
            ts=utc(pick(r,"created_at","createdAt"),"Asia/Hong_Kong")
            kind="reply" if r.get("reply_id") else ("thread body" if body else "thread title")
        elif source=="Naver":
            text=" ".join(str(x) for x in [r.get("title"),r.get("text")] if x)
            ts=utc(r.get("writtenAt"),"Asia/Seoul"); kind="board post"
        elif source=="Telegram":
            text=str(r.get("text") or "")
            ts=utc(r.get("date")); kind="channel message"
        else:
            # Title-only for time alignment: article body can change after initial publication.
            text=str(r.get("title") or "")
            raw=r.get("publishedDate")
            ts=utc(raw) if raw and "T" in str(raw) else pd.NaT
            # Date-only or midnight timestamps may be inferred by provider. Exclude conservatively.
            if pd.notna(ts) and ts.hour==ts.minute==ts.second==0: ts=pd.NaT
            kind="news headline"
        if not text.strip() or pd.isna(ts) or not (start<=ts<=end): continue
        if source!="Naver" and not relevant(text,asset): continue
        url=pick(r,"url","thread_url","sourceUrl")
        rid=pick(r,"reply_id","postId","thread_id","id") or url or hashlib.sha256(text.encode()).hexdigest()
        if source=="Telegram": rid=f"{r.get('channel','')}:{rid}"
        if source=="Exa": rid=url or rid
        reactions=r.get("reactions")
        reactions=sum(numeric(x.get("count")) or 0 for x in reactions if isinstance(x,dict)) if isinstance(reactions,list) else None
        channel=r.get("channelInfo") or {}
        result.append(dict(ticker=asset.ticker,source=source,id=str(rid),published_utc=ts,
           collected_utc=utc(pick(r,"scrapedAt","scraped_at")) if pick(r,"scrapedAt","scraped_at") else end,
           text=text,url=url,likes=numeric(pick(r,"likes","like_count","likeCount")),
           reposts=numeric(pick(r,"reposts","forwards","shareCount")),views=numeric(pick(r,"views","viewCount")),
           author_followers=numeric(pick(r,"authorFollowers","followersCount","authorFollowerCount")),
           channel_subscribers=numeric(channel.get("subscribers")) if isinstance(channel,dict) else None,
           reactions=reactions,record_kind=kind))
    return result

def collect(assets,start,end,limit,news_limit,workers,telegram_terms,lihkg_details=3):
    DATA.mkdir(exist_ok=True)
    jobs=[]
    hk=[a for a in assets if a.exchange=="HKEX"]
    kr=[a for a in assets if a.exchange=="KRX"]
    if kr: jobs.append(("Naver",kr,{"stocks":[a.code for a in kr],"dateFrom":start.tz_convert("Asia/Seoul").strftime("%Y-%m-%d"),"maxResults":limit},limit*len(kr)))
    for a in hk:
        jobs.append(("LIHKG",[a],{"mode":"search","keywords":a.search_terms,"order":"desc_create_time","dateFrom":start.tz_convert("Asia/Hong_Kong").strftime("%m/%d/%y"),"maxItems":limit,"onlyNew":False},limit*len(a.search_terms)))
    for a in assets:
        channels=os.getenv("TELEGRAM_HK_CHANNELS" if a.exchange=="HKEX" else "TELEGRAM_KR_CHANNELS","")
        terms=a.search_terms[:telegram_terms]
        # One keyword per paid/free-plan run, so partial free-plan coverage is visible.
        for term in terms:
            jobs.append(("Telegram",[a],{"channels":[x.strip() for x in channels.split(",") if x.strip()],
               "keywords":[term],"since":start.strftime("%Y-%m-%d"),"until":end.strftime("%Y-%m-%d"),
               "maxChannelsPerKeyword":3,"maxPostsScannedPerChannel":300,"maxPostsPerChannel":min(limit,30)},min(limit,30)*3))
        jobs.append(("Exa",[a],{},news_limit))
    def task(job):
        source, aa, payload, cap=job
        batch=[]; report=[]
        try:
            raw, meta=exa(aa[0],start,end,cap) if source=="Exa" else apify(source,payload,cap)
            for a in aa:
                rows=normalize(raw,source,a,start,end)
                if source=="LIHKG" and lihkg_details and rows:
                    ids=list(dict.fromkeys(r["id"] for r in rows))[:lihkg_details]
                    detail_payload={"mode":"thread","threadIds":ids,"maxItems":len(ids),"maxReplies":5,"onlyNew":False}
                    try:
                        details, dm=apify(source,detail_payload,len(ids)*6)
                        extra=normalize(details,source,a,start,end)
                        # A complete matching thread supersedes its listing title; relevant replies are separate.
                        full_ids={r["id"] for r in extra if r["record_kind"]=="thread body"}
                        rows=[r for r in rows if r["id"] not in full_ids]+extra
                        report.append(dict(ticker=a.ticker,source=source,status="detail ok" if extra else "detail no matches",records=len(extra),query=json.dumps(detail_payload),**dm))
                    except Exception as exc:
                        report.append(dict(ticker=a.ticker,source=source,status="detail error; titles retained",records=0,query=json.dumps(detail_payload),error=str(exc)[:300],actor=actor_id(source)))
                batch.extend(rows)
                report.append(dict(ticker=a.ticker,source=source,status="ok" if rows else "no matching recent records",records=len(rows),query=json.dumps(payload,ensure_ascii=False),**meta))
        except Exception as e:
            for a in aa: report.append(dict(ticker=a.ticker,source=source,status="error",records=0,query=json.dumps(payload,ensure_ascii=False),error=str(e)[:300],actor=actor_id(source) if source!="Exa" else ""))
        return batch,report
    all_rows=[]; coverage=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for f in as_completed([pool.submit(task,j) for j in jobs]):
            batch,report=f.result(); all_rows.extend(batch); coverage.extend(report)
            print(" | ".join(f"{r['ticker']} {r['source']}: {r['status']} ({r['records']})" for r in report),flush=True)
    posts=pd.DataFrame(all_rows,columns=COLS).drop_duplicates(["ticker","source","id"])
    posts.to_csv(DATA/"posts.csv",index=False)
    pd.DataFrame(coverage).to_csv(DATA/"ingestion_log.csv",index=False)
    return posts
