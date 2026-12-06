"""data/ 폴더의 파일만으로 조건을 계산해 public/ 에 정적 사이트를 만든다 (인터넷 안 씀).

public/index.html          결과 화면
public/data/results.json   계산한 데이터 (200개 종목, 조건별 통과 여부)
public/data/results.csv    같은 데이터의 CSV
Vercel 은 public/ 을 그대로 서비스한다 (Python 실행 없음)."""
import html
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

log = json.loads((DATA / "fetch_log.json").read_text(encoding="utf-8"))
RS_DATE = log["rs"]["date"]
RS_URL = log["rs"]["url"]
LIST_FETCHED = log["listing"]["fetched"]
BUILT = __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M")
u = pd.read_csv(DATA / "universe_top200.csv", dtype={"code": str})

SRC_RS = f'<a href="{RS_URL}" target="_blank">달리나음 RS</a>'
SRC_FDR = '<a href="https://github.com/FinanceData/FinanceDataReader" target="_blank">FinanceDataReader</a>'

rows = []
for r in u.itertuples():
    f = DATA / "prices" / f"{r.code}.csv"
    if not f.exists():
        continue
    p = pd.read_csv(f, parse_dates=["Date"]).set_index("Date").sort_index()
    p = p[p.index <= RS_DATE]
    if len(p) < 20:
        continue
    last_date = p.index[-1].date().isoformat()
    close = float(p["Close"].iloc[-1])
    win = p.tail(252)  # 52주 ≈ 252거래일
    hi = float(win["High"].max())
    hi_date = win["High"].idxmax().date().isoformat()
    sma20 = float(p["Close"].tail(20).mean())
    off_hi = (close / hi - 1) * 100  # 음수: 최고가 대비 하락률
    above = (close / sma20 - 1) * 100
    c1, c2, c3 = off_hi >= -10, close > sma20, r.rs >= 80
    # 부족한 정도(0이면 통과): 각 조건 기준값 대비 비율로 맞춰서 더함
    gap = max(0, -10 - off_hi) / 10 + max(0, -above) / 5 + max(0, 80 - r.rs) / 20
    rows.append(dict(code=r.code, name=r.name, rank=r.mcap_rank, mcap=r.mcap, stocks=r.Stocks,
                     rs=r.rs, rs_close=r.rs_close, close=close, last_date=last_date,
                     hi=hi, hi_date=hi_date, off_hi=off_hi, sma20=sma20, above=above,
                     c1=c1, c2=c2, c3=c3, npass=c1 + c2 + c3, gap=gap))

df = pd.DataFrame(rows)
hits = df[df.c1 & df.c2 & df.c3].sort_values("rank")
near = df[~(df.c1 & df.c2 & df.c3)].sort_values(["npass", "gap"], ascending=[False, True]).head(3)
mismatch = df[(df.close - df.rs_close).abs() > 0.5]


def won(x):
    return f"{x:,.0f}원"


def jo(x):
    return f"{x / 1e12:,.1f}조원" if x >= 1e12 else f"{x / 1e8:,.0f}억원"


def mark(ok):
    return '<span class="ok">✓</span>' if ok else '<span class="no">✗</span>'


def card(r, missed=False):
    e = html.escape
    d = r.last_date
    return f"""
<article class="card{' missed' if missed else ''}">
 <header><div><h3>{e(r['name'])}</h3><span class="code">{r.code}</span></div>
  <div class="rank">시총 {r['rank']}위<small>{jo(r.mcap)} · {RS_DATE} · 주식 수 {SRC_FDR} 목록({LIST_FETCHED} 받음) × 종가 {SRC_RS}</small></div></header>
 <div class="price">{won(r.close)}<small>종가 · {d} · {SRC_FDR}</small></div>
 <ul>
  <li>{mark(r.c1)}<b>52주 최고가 10% 안</b>
   <span class="v">최고가 대비 {r.off_hi:+.1f}% <small>(52주 최고가 {won(r.hi)}, {r.hi_date} · 기준 {d} · {SRC_FDR})</small></span></li>
  <li>{mark(r.c2)}<b>20일 평균 위</b>
   <span class="v">20일 평균 {won(r.sma20)} 대비 {r.above:+.1f}% <small>(기준 {d} · {SRC_FDR})</small></span></li>
  <li>{mark(r.c3)}<b>RS 80점 이상</b>
   <span class="v">RS {r.rs}점 <small>(기준 {RS_DATE} · {SRC_RS})</small></span></li>
 </ul>
</article>"""


if len(hits):
    body = f'<h2>조건에 맞는 종목 {len(hits)}개</h2><div class="grid">' + "".join(card(r) for _, r in hits.iterrows()) + "</div>"
else:
    body = ('<h2>조건에 맞는 종목이 없습니다</h2><h2 class="sub">아깝게 빠진 종목</h2>'
            '<p class="note">통과한 조건 수가 많은 순, 같으면 기준까지 모자란 정도가 작은 순</p>'
            '<div class="grid">' + "".join(card(r, True) for _, r in near.iterrows()) + "</div>")

warn = ""
if len(mismatch):
    warn = f'<p class="warn">⚠ RS 표 종가와 FinanceDataReader 종가가 다른 종목 {len(mismatch)}개: ' + \
        ", ".join(f"{html.escape(n)}" for n in mismatch.name.head(10)) + "</p>"

skipped = len(u) - len(df)
page = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>코스피 상위 200 스크리너</title>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--ink:#1a1d23;--mute:#6b7280;--line:#e5e7eb;--ok:#0f8a4b;--no:#c2410c;--accent:#2563eb}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,"Malgun Gothic","Apple SD Gothic Neo",sans-serif}}
main{{max-width:1100px;margin:auto;padding:28px 20px 60px}}h1{{margin:0 0 4px;font-size:24px}}
.meta{{color:var(--mute);font-size:13px}}a{{color:var(--accent)}}
.interp{{background:#eef2ff;border-left:3px solid var(--accent);padding:8px 12px;margin:16px 0;font-size:13.5px}}
.warn{{background:#fff7ed;border-left:3px solid var(--no);padding:8px 12px;font-size:13px}}
.cond{{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}}.cond span{{background:#fff;border:1px solid var(--line);border-radius:99px;padding:3px 12px;font-size:13px}}
h2{{font-size:18px;margin:26px 0 10px}}h2.sub{{margin-top:6px;color:var(--no)}}.note{{color:var(--mute);font-size:13px;margin:-4px 0 12px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}}.card.missed{{border-style:dashed}}
.card header{{display:flex;justify-content:space-between;gap:12px}}.card header>div:first-child{{flex:none}}.rank{{max-width:62%}}h3{{margin:0;font-size:17px}}.code{{color:var(--mute);font-size:12px}}
.rank{{text-align:right;font-weight:600;font-size:13px}}.rank small,.price small,li small{{display:block;font-weight:400;color:var(--mute);font-size:11.5px}}
.price{{font-size:22px;font-weight:700;margin:10px 0}}ul{{list-style:none;margin:0;padding:0;border-top:1px solid var(--line)}}
li{{display:grid;grid-template-columns:22px 1fr;column-gap:6px;padding:8px 0;border-bottom:1px solid var(--line)}}li>span.v{{grid-column:2;font-size:13.5px}}
.ok{{color:var(--ok);font-weight:700}}.no{{color:var(--no);font-weight:700}}footer{{margin-top:30px;color:var(--mute);font-size:12.5px}}
</style></head><body><main>
<h1>코스피 시가총액 상위 200 · 내 조건 스크리너</h1>
<div class="meta">기준일 {RS_DATE} (금) 종가 · 대상 {len(df)}개 종목{f" (주가 없음 {skipped}개 제외)" if skipped else ""}</div>
<div class="cond"><span>① 52주 최고가에서 10% 안</span><span>② 20일 평균 가격보다 위</span><span>③ RS 80점 이상</span></div>
<p class="interp"><b>해석:</b> ① 종가 ≥ 최근 252거래일 장중 고가의 최고값 × 0.9 · ② 종가 &gt; 최근 20거래일 종가 단순평균(당일 포함) · ③ 달리나음 RS {RS_DATE} 코스피 표의 상대강도 ≥ 80 · 시총 = FinanceDataReader 상장목록 주식 수 × RS 표 종가, 우선주도 별도 종목으로 순위에 포함.</p>
{warn}
{body}
<footer>출처: 주가·52주 최고가·20일 평균 — {SRC_FDR} (KRX 일봉, {RS_DATE}까지) · RS 점수·시총 계산용 종가 — {SRC_RS} ({RS_DATE} 글) · 주식 수 — {SRC_FDR} StockListing('KOSPI') ({LIST_FETCHED} 받음).<br>
계산한 데이터: <a href="data/results.json">results.json</a> · <a href="data/results.csv">results.csv</a> (시총 상위 200개 종목 전체, 조건별 통과 여부) · 만든 시각 {BUILT}.<br>
새로 계산하려면 내 컴퓨터에서 <code>python fetch_data.py --refresh</code> → <code>python build.py</code> 후 commit·push.</footer>
</main></body></html>"""
OUT = ROOT / "public"
(OUT / "data").mkdir(parents=True, exist_ok=True)
(OUT / "index.html").write_text(page, encoding="utf-8")
cols = ["rank", "code", "name", "mcap", "stocks", "rs", "rs_close", "close", "last_date",
        "hi", "hi_date", "off_hi", "sma20", "above", "c1", "c2", "c3", "npass"]
out = df[cols].sort_values("rank").rename(columns={
    "rank": "mcap_rank", "c1": "pass_52w_high_10pct", "c2": "pass_above_sma20", "c3": "pass_rs_80",
    "off_hi": "pct_from_52w_high", "above": "pct_above_sma20", "hi": "high_52w", "hi_date": "high_52w_date"})
out.to_csv(OUT / "data" / "results.csv", index=False, encoding="utf-8-sig", float_format="%.2f")
(OUT / "data" / "results.json").write_text(json.dumps({
    "as_of": RS_DATE, "built": BUILT,
    "criteria": ["close >= 0.9 * max(High, last 252 trading days)",
                 "close > mean(Close, last 20 trading days incl. today)",
                 "dalinaum RS (KOSPI) >= 80"],
    "sources": {"prices": "FinanceDataReader DataReader", "rs": RS_URL,
                "shares": f"FinanceDataReader StockListing('KOSPI'), fetched {LIST_FETCHED}",
                "mcap": "Stocks x RS table close"},
    "passed": hits["code"].tolist(),
    "rows": json.loads(out.to_json(orient="records", double_precision=2)),
}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"public/ 생성: 대상 {len(df)}, 통과 {len(hits)}, 종가 불일치 {len(mismatch)}")
print(hits[["name", "rank", "rs", "off_hi", "above"]].to_string() if len(hits) else near[["name", "npass", "gap"]].to_string())
