# my-screener

코스피 시가총액 상위 200개 종목 중 아래 조건을 모두 맞춘 종목을 카드로 보여 주는 화면.

1. 52주 최고가에서 10% 안 (종가 ≥ 최근 252거래일 장중 고가 최고값 × 0.9)
2. 20일 평균 가격보다 위 (종가 > 최근 20거래일 종가 평균)
3. [달리나음 RS](https://dalinaum.github.io/rs/) 코스피 점수 80점 이상

## 구조

| 경로 | 내용 |
|---|---|
| `public/index.html` | 결과 화면 (Vercel 이 그대로 서비스) |
| `public/data/results.json`, `results.csv` | 계산한 데이터 |
| `fetch_data.py` | 데이터 받기 → `data/` 에 캐시 (git 에 안 올림) |
| `build.py` | `data/` 로 계산 → `public/` 생성 |

## 갱신

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install finance-datareader lxml
.venv\Scripts\python.exe fetch_data.py --refresh
.venv\Scripts\python.exe build.py
git add public && git commit -m "데이터 갱신" && git push
```

Vercel 은 Python 을 실행하지 않고 `public/` 만 배포한다 (`vercel.json`).
