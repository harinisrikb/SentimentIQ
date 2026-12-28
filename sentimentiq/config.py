from dataclasses import dataclass
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "outputs"

def load_env():
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("'").strip('"'))

@dataclass(frozen=True)
class Asset:
    ticker: str
    name: str
    exchange: str
    currency: str
    code: str
    aliases: tuple
    @property
    def search_terms(self):
        return list(dict.fromkeys([self.aliases[0], self.name, self.ticker, "$"+self.code, self.code]))
    @property
    def sources(self):
        return ("LIHKG", "Telegram") if self.exchange == "HKEX" else ("Naver", "Telegram")

ASSETS = [
    Asset("0700.HK","Tencent","HKEX","HKD","0700",("騰訊","腾讯","Tencent")),
    Asset("9988.HK","Alibaba","HKEX","HKD","9988",("阿里巴巴","Alibaba","BABA")),
    Asset("1810.HK","Xiaomi","HKEX","HKD","1810",("小米","Xiaomi")),
    Asset("1211.HK","BYD","HKEX","HKD","1211",("比亞迪","比亚迪","BYD")),
    Asset("3690.HK","Meituan","HKEX","HKD","3690",("美團","美团","Meituan")),
    Asset("005930.KS","Samsung Electronics","KRX","KRW","005930",("삼성전자","Samsung Electronics","삼전")),
    Asset("000660.KS","SK Hynix","KRX","KRW","000660",("SK하이닉스","SK Hynix","하이닉스")),
    Asset("005380.KS","Hyundai Motor","KRX","KRW","005380",("현대차","Hyundai Motor","현대자동차")),
    Asset("035420.KS","NAVER","KRX","KRW","035420",("네이버","NAVER")),
    Asset("035720.KS","Kakao","KRX","KRW","035720",("카카오","Kakao")),
]
ACTORS = {"LIHKG": ("LIHKG_ACTOR","claude_code_reviewer/lihkg-scraper-en"),
          "Naver": ("NAVER_ACTOR","hgservices/naver-stock-discussion-scraper"),
          "Telegram": ("TELEGRAM_ACTOR","ownscraper/telegram-scraper")}
def actor_id(source):
    key, fallback = ACTORS[source]
    return os.getenv(key) or fallback
