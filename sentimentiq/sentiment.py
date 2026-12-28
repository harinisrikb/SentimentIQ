"""Small auditable finance-specific multilingual lexicon; no external LLM or API needed."""
import re
import math
POS = ["bullish","buy the dip","strong buy","buy","upside","rally","breakout","beat estimates","profit growth","upgrade","surge","outperform","undervalued","rebound","growth","positive",
       "看好","睇好","利好","買入","买入","加倉","加仓","升市","會升","会升","突破","大升","反彈","反弹","升","上漲","上涨","增長","增长","盈利","低估","牛市",
       "매수","상승","호재","급등","반등","돌파","강세","저평가","실적 개선","성장","흑자","오른다","오를","상한가"]
NEG = ["bearish","sell off","sell-off","sell","downside","crash","miss estimates","downgrade","loss","slump","overvalued","decline","fall","weak","negative","risk","dump",
       "看淡","睇淡","利淡","沽出","賣出","卖出","減倉","减仓","會跌","会跌","暴跌","下跌","跌","熊市","虧損","亏损","高估","利空","套牢","倒閉","倒闭",
       "매도","하락","악재","급락","폭락","약세","고평가","적자","손실","떨어진다","내린다","하한가","위험"]
NEGATION = re.compile(r"(?:\b(?:not|never|no)\s+(?:\w+\s+){0,2}|唔|不|冇|沒|没|無|안\s*|못\s*)$",re.I)
def pattern(term):
    return r"(?<![A-Za-z])"+re.escape(term)+r"(?![A-Za-z])" if term.isascii() else re.escape(term)
TERMS = {**{t:1 for t in POS},**{t:-1 for t in NEG}}
PATTERN=re.compile("|".join(pattern(t) for t in sorted(TERMS,key=len,reverse=True)),re.I)
def score(text):
    text=str(text).casefold()
    hits=[]
    for match in PATTERN.finditer(text):
        val=TERMS[match.group()]
        if NEGATION.search(text[max(0,match.start()-24):match.start()]): val=-val
        hits.append(val)
    return round(sum(hits)/len(hits),4) if hits else 0.0, len(hits)
def direction(value):
    if value is None or math.isnan(value): return "Unknown"
    return "Bullish" if value>0.15 else "Bearish" if value<-.15 else "Neutral"
def add_scores(posts):
    posts=posts.copy()
    values=[score(t) for t in posts["text"]]
    posts["sentiment"]=[v[0] for v in values]
    posts["lexicon_hits"]=[v[1] for v in values]
    return posts
