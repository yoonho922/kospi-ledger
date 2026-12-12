"""매일 수집한 data.json(kospi-report/collect.py 결과)에서 지수·종목 종가를 data/prices.json에 누적한다.
채점(tools/score.py)이 다음 날·5/20/60거래일 결과와 KOSPI200 가상 수익률, 종목 성과를 계산할 때 쓴다.

사용: python tools/prices.py <data.json 경로> [kospi-ledger 경로, 기본 현재 폴더]
"""
import json
import os
import sys

KEY = "최근20일[날짜,시,고,저,종,거래량]"


def merge(data, prices):
    for name in ("KOSPI", "KOSPI200", "KOSDAQ"):
        for row in ((data.get("지수") or {}).get(name) or {}).get(KEY) or []:
            prices.setdefault(name, {})[str(row[0])] = row[4]
    for name, s in (data.get("종목") or {}).items():
        if not isinstance(s, dict):
            continue
        for row in s.get(KEY) or []:
            prices.setdefault(s.get("코드") or name, {})[str(row[0])] = row[4]
    return {k: dict(sorted(v.items())) for k, v in prices.items()}


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    root = argv[1] if len(argv) > 1 else "."
    path = os.path.join(root, "data", "prices.json")
    with open(argv[0], encoding="utf-8") as f:
        data = json.load(f)
    try:
        with open(path, encoding="utf-8") as f:
            prices = json.load(f)
    except FileNotFoundError:
        prices = {}
    prices = merge(data, prices)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(prices, f, ensure_ascii=False, indent=1)
    print("종가 누적:", {k: len(v) for k, v in prices.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
