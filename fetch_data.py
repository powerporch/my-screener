"""데이터 받기 + 파일 캐시.

- RS 점수: 달리나음 RS 사이트의 가장 최근 '코스피 상대강도' 글에 공개된 표만 읽음 (페이지 2개 요청)
- 상장회사 목록: FinanceDataReader StockListing('KOSPI') -> 주식 수(Stocks)
- 주가: FinanceDataReader DataReader(종목코드)

이미 data/ 폴더에 파일이 있으면 그 파일을 먼저 쓰고, 없을 때만 받는다.
강제로 다시 받으려면:  python fetch_data.py --refresh
"""
import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
PRICES = DATA / "prices"
RS_BASE = "https://dalinaum.github.io"
RS_INDEX = RS_BASE + "/rs/"
UA = {"User-Agent": "Mozilla/5.0 (personal screener)"}
TOP_N = 200
REFRESH = "--refresh" in sys.argv


def http_get(url):
    with urlopen(Request(url, headers=UA), timeout=30) as r:
        return r.read().decode("utf-8")


def num(s):
    s = str(s).replace(",", "").strip()
    return float(s) if s else None


# ---------- 1. RS 점수 ----------
def latest_rs_post():
    html = http_get(RS_INDEX)
    m = re.search(r'href="(/rs/rs/(\d{4})/(\d{2})/(\d{2})/kospi-rs\.html)"', html)
    if not m:
        raise RuntimeError("RS 사이트에서 코스피 상대강도 글을 찾지 못함")
    return RS_BASE + m.group(1), f"{m.group(2)}-{m.group(3)}-{m.group(4)}"


def load_rs():
    cached = sorted(DATA.glob("rs_kospi_*.csv"))
    if cached and not REFRESH:
        f = cached[-1]
        meta = json.loads((f.with_suffix(".json")).read_text(encoding="utf-8"))
        print(f"[RS] 캐시 사용: {f.name}")
        return pd.read_csv(f, dtype={"code": str}), meta
    url, d = latest_rs_post()
    f = DATA / f"rs_kospi_{d}.csv"
    if f.exists() and not REFRESH:
        meta = json.loads((f.with_suffix(".json")).read_text(encoding="utf-8"))
        return pd.read_csv(f, dtype={"code": str}), meta
    raw = DATA / f"rs_kospi_{d}.html"
    if raw.exists() and not REFRESH:
        html = raw.read_text(encoding="utf-8")
    else:
        print(f"[RS] 받는 중: {url}")
        html = http_get(url)
        raw.write_text(html, encoding="utf-8")
    from io import StringIO
    tables = pd.read_html(StringIO(html), converters={"종목코드": str})
    t = next(t for t in tables if "상대강도" in t.columns and "종목코드" in t.columns)
    df = pd.DataFrame({
        "code": t["종목코드"].astype(str).str.zfill(6),
        "name": t["이름"],
        "rs_close": t["종가"].map(num),
        "ret_1y": t["1년 수익률"],
        "rs": t["상대강도"].astype(str).str.extract(r"^(\d+)")[0].astype(int),
    })
    df.to_csv(f, index=False, encoding="utf-8-sig")
    meta = {"date": d, "url": url, "fetched": date.today().isoformat(), "rows": len(df)}
    f.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return df, meta


# ---------- 2. 상장회사 목록 (주식 수) ----------
def load_listing():
    f = DATA / "listing_kospi.csv"
    mf = DATA / "listing_kospi.json"
    if f.exists() and not REFRESH:
        print("[목록] 캐시 사용")
        return pd.read_csv(f, dtype={"Code": str}), json.loads(mf.read_text(encoding="utf-8"))
    import FinanceDataReader as fdr
    print("[목록] FinanceDataReader StockListing('KOSPI') 받는 중")
    df = fdr.StockListing("KOSPI")
    df["Code"] = df["Code"].astype(str)
    df.to_csv(f, index=False, encoding="utf-8-sig")
    meta = {"fetched": date.today().isoformat(), "rows": len(df), "columns": list(df.columns)}
    mf.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return df, meta


# ---------- 3. 주가 ----------
def load_prices(codes, need_date):
    import FinanceDataReader as fdr
    PRICES.mkdir(parents=True, exist_ok=True)
    start = (date.fromisoformat(need_date) - timedelta(days=420)).isoformat()
    failed = []
    for i, c in enumerate(codes, 1):
        f = PRICES / f"{c}.csv"
        if f.exists() and not REFRESH:
            last = pd.read_csv(f, usecols=["Date"])["Date"].iloc[-1][:10]
            if last >= need_date:
                continue
        try:
            df = fdr.DataReader(c, start, need_date)
            if df.empty:
                raise ValueError("빈 데이터")
            df.index.name = "Date"
            df.to_csv(f, encoding="utf-8-sig")
            print(f"[주가] {i}/{len(codes)} {c} 저장 ({df.index[-1].date()})")
            time.sleep(0.15)
        except Exception as e:  # noqa
            failed.append((c, str(e)[:80]))
            print(f"[주가] {c} 실패: {e}")
    return failed


def main():
    DATA.mkdir(exist_ok=True)
    rs, rs_meta = load_rs()
    listing, lst_meta = load_listing()
    lst = listing[["Code", "Name", "Stocks"]].rename(columns={"Code": "code"})
    lst["code"] = lst["code"].str.zfill(6)
    u = rs.merge(lst, on="code", how="inner")
    u = u[u["Stocks"].fillna(0) > 0].copy()
    u["mcap"] = u["Stocks"] * u["rs_close"]
    u = u.sort_values("mcap", ascending=False).head(TOP_N).reset_index(drop=True)
    u["mcap_rank"] = u.index + 1
    u.to_csv(DATA / "universe_top200.csv", index=False, encoding="utf-8-sig")
    print(f"[대상] RS표 {len(rs)}개 ∩ 상장목록 {len(listing)}개 -> 시총 상위 {len(u)}개")
    failed = load_prices(list(u["code"]), rs_meta["date"])
    (DATA / "fetch_log.json").write_text(json.dumps(
        {"rs": rs_meta, "listing": lst_meta, "price_failed": failed}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print("완료. 실패:", failed)


if __name__ == "__main__":
    main()
