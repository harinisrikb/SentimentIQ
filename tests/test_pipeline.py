import unittest
import pandas as pd
import numpy as np
from sentimentiq.config import ASSETS
from sentimentiq.ingest import normalize,utc,COLS
from sentimentiq.sentiment import score,add_scores
from sentimentiq.model import feature_panel,walk_forward,forecast,metrics

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.start=pd.Timestamp("2026-01-01T00:00Z")
        self.end=pd.Timestamp("2026-02-10T00:00Z")
    def test_utc_korea(self):
        self.assertEqual(utc("2026-01-05 15:30","Asia/Seoul"),pd.Timestamp("2026-01-05T06:30Z"))
    def test_naver_mapping_and_missing(self):
        r={"type":"post","stockCode":"005930","postId":"1","title":"삼성전자 상승","text":"매수","writtenAt":"2026-01-06T15:00:00+09:00","likes":3}
        rows=normalize([r,{**r,"postType":"itemNewsPrice"},{**r,"stockCode":"000660"}],"Naver",ASSETS[5],self.start,self.end)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["likes"],3)
        self.assertIsNone(rows[0]["author_followers"])
    def test_lihkg_and_telegram(self):
        a=ASSETS[0]
        r={"thread_id":"1","title":"騰訊 買入","created_at":"2026-01-05T05:00:00Z","like_count":5}
        self.assertEqual(len(normalize([r],"LIHKG",a,self.start,self.end)),1)
        t={"channel":"test","id":1,"text":"Tencent bullish","date":"2026-01-05T05:00:00Z","channelInfo":{"subscribers":20}}
        self.assertEqual(normalize([t],"Telegram",a,self.start,self.end)[0]["channel_subscribers"],20)
        self.assertEqual(normalize([{**t,"text":"unrelated"}],"Telegram",a,self.start,self.end),[])
    def test_multilingual(self):
        self.assertGreater(score("Tencent not bearish")[0],0)
        self.assertGreater(score("騰訊 買入")[0],0)
        self.assertLess(score("삼성전자 하락 악재")[0],0)
    def test_alignment_and_purge(self):
        # Synthetic fixtures solely for unit tests; not market results.
        dates=pd.bdate_range("2026-01-02",periods=20)
        bars=[]; posts=[]
        a=ASSETS[0]
        for i,d in enumerate(dates):
            close=d.tz_localize("UTC")+pd.Timedelta(hours=8)
            nxt=d+pd.offsets.BDay()
            bars.append(dict(ticker=a.ticker,exchange=a.exchange,session=str(d.date()),next_session=str(nxt.date()),close_utc=close,open=100+i,high=102+i,low=99+i,close=101+i,volume=1000+i))
            for source in ("LIHKG","Telegram"):
                posts.append(dict(ticker=a.ticker,source=source,published_utc=close-pd.Timedelta(minutes=1),text="Tencent bullish"))
        # New post after first session close must not leak into its features.
        posts.append(dict(ticker=a.ticker,source="LIHKG",published_utc=bars[1]["close_utc"]+pd.Timedelta(minutes=1),text="Tencent bearish"))
        scored=add_scores(pd.DataFrame(posts)); panel=feature_panel(pd.DataFrame(bars),scored,[a],self.start)
        self.assertEqual(panel.iloc[1].local_sentiment,1)
        self.assertEqual(panel.iloc[2].local_sentiment,0)
        oos=walk_forward(panel,min_rows=3)
        self.assertFalse(oos.empty)
        self.assertTrue((oos.train_last_target<oos.session).all())
        self.assertEqual(set(oos.model),{"sentiment_ridge","price_only_ridge","last_close"})
        self.assertFalse(metrics(oos).empty)
        self.assertEqual(forecast(panel,scored,[a],min_rows=3).iloc[0].model,"sentiment_ridge")
    def test_empty(self):
        posts=add_scores(pd.DataFrame(columns=COLS))
        self.assertTrue(walk_forward(pd.DataFrame()).empty)
        self.assertEqual(forecast(pd.DataFrame(),posts,ASSETS).source_count.sum(),0)
    def test_news_date_only(self):
        a=ASSETS[0]
        r={"title":"Tencent bullish","publishedDate":"2026-01-05","url":"https://example.com"}
        self.assertEqual(normalize([r],"Exa",a,self.start,self.end),[])
if __name__=="__main__": unittest.main()
