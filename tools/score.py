"""채점: data/reports/*.json의 예측을 실제 종가로 판정해 data/outcomes/*.json과 data/stats.json을 만든다.
- 종가: data/prices.json(tools/prices.py가 누적) + 각 기록의 snapshot.close(KOSPI)로 보충
- 예측 원본(data/reports)은 읽기만 하고, outcomes/stats는 매번 처음부터 다시 계산한다(결정적).
사용: python tools/score.py [저장소 경로, 기본 현재 폴더]
"""
import glob
import json
import math
import datetime as dt
import os
import sys
from collections import defaultdict

PRICE_PATH = "data/prices.json"
COST = 0.0005          # 포지션 1단위 변경 시 비용
LONG_T, SHORT_T = 0.55, 0.45
SERIES = ["claude", "gpt", "gemini", "final"]
ERR_KO = {
    "flow_overweight": "수급 과대해석", "gap_misread": "갭 해석 오류", "trend_extrapolation": "추세 지속 과신",
    "reversal_bias": "반전 과신", "level_misread": "지지·저항 설정 오류", "derivatives_misread": "파생 해석 오류",
    "overseas_misread": "해외 신호 해석 오류", "volume_misread": "거래량 해석 오류", "data_error": "수치 오류",
    "overconfidence": "확률 과신", "underconfidence": "확률 과소", "exogenous_shock": "차트 외 충격",
}


def rd_json(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def wr_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def load_prices(reports):
    prices = rd_json(PRICE_PATH, {})
    k = prices.setdefault("KOSPI", {})
    for r in reports:  # 기록에 남은 종가로 빈 날 보충
        c = (r.get("snapshot") or {}).get("close")
        if isinstance(c, (int, float)):
            k.setdefault(ymd(r["market_date"]), c)
    for name in prices:
        prices[name] = dict(sorted(prices[name].items()))
    return prices


def ymd(iso):
    return iso.replace("-", "")


def iso(d):
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def bucket(scen, price):
    for s in scen:
        lo, hi = s.get("low"), s.get("high")
        if (lo is None or price >= lo) and (hi is None or price < hi):
            return s["id"]
    return None


def series_forecasts(r):
    """채점 대상: 모델별 독립 예측(initial)·수정(revision) + 최종"""
    out = {}
    by = defaultdict(dict)
    for x in r.get("rounds", []):
        if x.get("forecast") and x.get("status", "ok") == "ok":
            by[x["model"]][x["round"]] = x["forecast"]
    for m in ("claude", "gpt", "gemini"):
        for rnd in ("initial", "revision"):
            if rnd in by[m]:
                out[(m, rnd)] = by[m][rnd]
    if r.get("final", {}).get("forecast"):
        out[("final", "final")] = r["final"]["forecast"]
    return out


def substitutions(r):
    """GPT 등이 대신 실행한 자리: {(model, round): 대행 모델}. 최종은 ("final", "final")"""
    sub = {(x["model"], x["round"]): x["substituted_by"] for x in r.get("rounds", []) if x.get("substituted_by")}
    if (r.get("final") or {}).get("substituted_by"):
        sub[("final", "final")] = r["final"]["substituted_by"]
    return sub


def main_series(fcs, sub=None):
    """수익률 곡선용: 모델별 대표 예측 1개(대행한 자리는 그 모델 성적에서 제외)"""
    rep = {}
    for (m, rnd), f in fcs.items():
        if sub and (m, rnd) in sub:
            continue
        if m == "final" or rnd == "initial" or m not in rep:
            rep[m] = f
    return rep


def score_report(r, prices):
    k = prices.get("KOSPI", {})
    dates = list(k)
    d0 = ymd(r["market_date"])
    if d0 not in k:
        return None
    i = dates.index(d0)
    c0 = k[d0]
    fcs = series_forecasts(r)
    sub = substitutions(r)
    scores = []
    nxt = dates[i + 1] if i + 1 < len(dates) else None

    for (m, rnd), f in fcs.items():
        p = (f.get("next_day") or {}).get("p_up")
        item = {"model": m, "round": rnd, "item": "next_day", "p": p}
        if (m, rnd) in sub:
            item["substituted_by"] = sub[(m, rnd)]
        if nxt and p is not None:
            up = k[nxt] > c0
            item.update(status="resolved", resolved_on=iso(nxt), realized=up, close=k[nxt],
                        brier=round((p - up) ** 2, 4), hit=None if p == 0.5 else (p > 0.5) == up)
        else:
            item.update(status="pending")
        scores.append(item)

        lv = {x["id"]: x["price"] for x in r.get("levels", [])}
        for e in (f.get("next_day") or {}).get("events") or []:
            price, pe = lv.get(e.get("level")), e.get("p")
            it = {"model": m, "round": rnd, "item": f"event:{e['id']}", "p": pe, "level": price, "op": e.get("op")}
            if (m, rnd) in sub:
                it["substituted_by"] = sub[(m, rnd)]
            if nxt and price is not None and pe is not None:
                o = k[nxt] >= price if e.get("op") == ">=" else k[nxt] <= price
                it.update(status="resolved", resolved_on=iso(nxt), realized=o, brier=round((pe - o) ** 2, 4),
                          hit=None if pe == 0.5 else (pe > 0.5) == o)
            else:
                it.update(status="pending")
            scores.append(it)

        for hz in f.get("horizons") or []:
            h = hz["days"]
            scen = hz.get("scenarios") or []
            it = {"model": m, "round": rnd, "item": f"horizon:{h}", "main": hz.get("main"), **({"substituted_by": sub[(m, rnd)]} if (m, rnd) in sub else {}),
                  "probs": {s["id"]: s.get("p") for s in scen}}
            end = i + h
            inv = hz.get("invalidation") or {}
            for j in range(i + 1, min(end, len(dates) - 1) + 1):
                cj = k[dates[j]]
                if (inv.get("above") is not None and cj > inv["above"]) or (inv.get("below") is not None and cj < inv["below"]):
                    it["invalidated_on"] = iso(dates[j])
                    break
            if end < len(dates):
                ce = k[dates[end]]
                real = bucket(scen, ce)
                ps = {s["id"]: (s.get("p") or 0) for s in scen}
                it.update(status="resolved", resolved_on=iso(dates[end]), realized=real, close=ce,
                          brier=round(sum((ps[s] - (s == real)) ** 2 for s in ps), 4) if ps else None,
                          log_score=round(-math.log(max(ps.get(real, 0), 1e-3)), 4) if real else None,
                          hit=real == hz.get("main"))
            else:
                it.update(status="pending", remaining=end - (len(dates) - 1), due_index=end)
            scores.append(it)

    for s in r.get("stocks") or []:  # 최종 종목 판단: 5거래일 KOSPI 대비
        sp, code, p = prices.get(s.get("ticker"), {}), s.get("ticker"), s.get("p_outperform_5d")
        it = {"model": "final", "round": "final", "item": f"stock:{code}", "name": s.get("name"), "view": s.get("view"), "p": p}
        if i + 5 < len(dates) and d0 in sp and dates[i + 5] in sp:
            sr = sp[dates[i + 5]] / sp[d0] - 1
            kr = k[dates[i + 5]] / c0 - 1
            o = sr > kr
            it.update(status="resolved", resolved_on=iso(dates[i + 5]), realized=o, stock_ret=round(sr, 4), kospi_ret=round(kr, 4),
                      brier=round((p - o) ** 2, 4) if p is not None else None,
                      hit=None if p in (None, 0.5) else (p > 0.5) == o)
        else:
            it.update(status="pending")
        scores.append(it)
    return {"report_id": r["report_id"], "date": r["market_date"], "close": c0, "scores": scores}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def rate(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(1 for x in xs if x) / len(xs), 4) if xs else None


def main():
    records = [r for r in (rd_json(p, None) for p in sorted(glob.glob("data/reports/*-KOSPI.json"))) if r]
    reports = [r for r in records if r.get("status", "ok") != "failed" and r.get("final")]
    failed = [{"report_id": r["report_id"], "date": r["market_date"], "stage": (r.get("failure") or {}).get("stage"),
               "reason": (r.get("failure") or {}).get("reason")} for r in records if r.get("status") == "failed"]
    prices = load_prices(records)
    k = prices.get("KOSPI", {})
    instrument = "KOSPI200" if len(prices.get("KOSPI200", {})) >= 2 else "KOSPI"
    k200 = prices.get(instrument, {})
    dates = list(k)

    outcomes = {}
    for r in reports:
        o = score_report(r, prices)
        if o:
            outcomes[r["report_id"]] = o

    # 오답 기록: 다음 날 최종 단계 LLM 분류(postmortem_of_prev) + 반복 횟수
    errors, seen = [], defaultdict(list)
    for r in reports:
        for pm in r.get("postmortem_of_prev") or []:
            key = (pm.get("model"), pm.get("error_type"))
            e = dict(pm, classified_in=r["report_id"], repeat_of=list(seen[key]), repeat_count=len(seen[key]))
            e["error_ko"] = ERR_KO.get(pm.get("error_type"), pm.get("error_type"))
            seen[key].append(pm.get("target_report"))
            errors.append(e)
    by_target = defaultdict(list)
    for e in errors:
        by_target[e.get("target_report")].append(e)

    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    for rid, o in outcomes.items():
        o["updated_at"] = now
        o["postmortem"] = by_target.get(rid, [])
        wr_json(f"data/outcomes/{rid}.json", o)

    # 가상 수익률(다음 날 KOSPI200 종가 대비)
    equity = {}
    for name in SERIES + ["hold"]:
        pos_prev, cum, pts = 0, 1.0, []
        for r in reports:
            d0 = ymd(r["market_date"])
            if d0 not in k200 or d0 not in dates:
                continue
            i = dates.index(d0)
            if i + 1 >= len(dates) or dates[i + 1] not in k200:
                continue
            ret = k200[dates[i + 1]] / k200[d0] - 1
            if name == "hold":
                pos = 1
            else:
                f = main_series(series_forecasts(r), substitutions(r)).get(name)
                p = (f or {}).get("next_day", {}).get("p_up")
                if p is None:
                    continue
                pos = 1 if p >= LONG_T else -1 if p <= SHORT_T else 0
            cost = 0 if name == "hold" else COST * abs(pos - pos_prev)
            cum *= 1 + pos * ret - cost
            pos_prev = pos
            pts.append({"date": iso(dates[i + 1]), "pos": pos, "ret": round(pos * ret - cost, 5), "equity": round(cum, 5)})
        equity[name] = pts

    # 모델별 성적
    everything = [s | {"report_id": o["report_id"], "date": o["date"]} for o in outcomes.values() for s in o["scores"]]
    allscores = [s for s in everything if not s.get("substituted_by")]   # 대행한 자리는 원래 모델 성적에서 제외
    subs = [s for s in everything if s.get("substituted_by")]
    models = {}
    for name in SERIES:
        ss = [s for s in allscores if s["model"] == name and s["status"] == "resolved"]
        rep = [s for s in ss if name == "final" or s["round"] == "initial" or
               not any(t["round"] == "initial" and t["report_id"] == s["report_id"] and t["item"] == s["item"]
                       for t in ss)]
        nd = [s for s in rep if s["item"] == "next_day"]
        hz = {h: [s for s in rep if s["item"] == f"horizon:{h}"] for h in (5, 20, 60)}
        models[name] = {
            "n_next_day": len(nd), "hit_next_day": rate([s["hit"] for s in nd]), "brier_next_day": mean([s["brier"] for s in nd]),
            "horizon": {h: {"n": len(v), "hit": rate([s["hit"] for s in v]), "brier": mean([s["brier"] for s in v]),
                            "log": mean([s.get("log_score") for s in v])} for h, v in hz.items()},
            "return": equity[name][-1]["equity"] - 1 if equity.get(name) else None,
            "errors": sum(1 for e in errors if e.get("model") == name),
        }

    # 토론 효과: 같은 날 독립 예측(initial) → 수정(revision) 다음 날 Brier. 최종은 세 모델 독립 평균과 비교
    debate = {}
    def nd(o, m, rnd):
        return next((s for s in o["scores"] if s["model"] == m and s["round"] == rnd and s["item"] == "next_day" and s["status"] == "resolved" and not s.get("substituted_by")), None)
    for m in ("claude", "gpt", "gemini"):
        pairs = [(a["brier"], b["brier"]) for o in outcomes.values() for a, b in [(nd(o, m, "initial"), nd(o, m, "revision"))] if a and b]
        debate[m] = {"n": len(pairs), "before": mean([a for a, _ in pairs]), "after": mean([b for _, b in pairs]), "label": "독립 → 수정"}
    pairs = []
    for o in outcomes.values():
        ini = [nd(o, m, "initial") for m in ("claude", "gpt", "gemini")]
        ini = [x["brier"] for x in ini if x]
        f = nd(o, "final", "final")
        if ini and f:
            pairs.append((sum(ini) / len(ini), f["brier"]))
    debate["final"] = {"n": len(pairs), "before": mean([a for a, _ in pairs]), "after": mean([b for _, b in pairs]), "label": "세 모델 독립 평균 → 최종"}

    # 기준선
    base_coin, base_mom = [], []
    for o in outcomes.values():
        d0 = ymd(o["date"])
        i = dates.index(d0)
        nd = next((s for s in o["scores"] if s["item"] == "next_day" and s["status"] == "resolved"), None)
        if not nd or i == 0:
            continue
        up = nd["realized"]
        base_coin.append(0.25)
        pm = 0.55 if k[d0] > k[dates[i - 1]] else 0.45
        base_mom.append((pm - up) ** 2)
    baselines = {"coin": {"brier_next_day": mean(base_coin), "label": "항상 50%"},
                 "momentum": {"brier_next_day": mean(base_mom), "label": "오늘 방향 유지(55/45%)"}}

    # 캘리브레이션(최종, 다음 날)
    bins = [[0, .2], [.2, .4], [.4, .6], [.6, .8], [.8, 1.01]]
    calib = []
    fin = [s for s in allscores if s["model"] == "final" and s["item"] == "next_day" and s["status"] == "resolved"]
    for lo, hi in bins:
        b = [s for s in fin if lo <= s["p"] < hi]
        calib.append({"bin": f"{int(lo * 100)}~{min(int(hi * 100), 100)}%", "n": len(b),
                      "avg_p": mean([s["p"] for s in b]), "freq": rate([s["realized"] for s in b])})

    # 시나리오: 진행 중 / 판정된 주 시나리오 적중률
    rep_by_id = {r["report_id"]: r for r in reports}
    active, resolved_h = [], defaultdict(list)
    for o in outcomes.values():
        for s in o["scores"]:
            if s["model"] != "final" or not s["item"].startswith("horizon:") or s.get("substituted_by"):
                continue
            h = int(s["item"].split(":")[1])
            if s["status"] == "pending":
                hzs = rep_by_id[o["report_id"]]["final"]["forecast"]["horizons"]
                hz = next(x for x in hzs if x["days"] == h)
                main_s = next((x for x in hz["scenarios"] if x["id"] == hz.get("main")), {})
                active.append({"report_id": o["report_id"], "date": o["date"], "days": h, "remaining": s.get("remaining"),
                               "main": main_s, "scenarios": hz["scenarios"], "invalidation": hz.get("invalidation"),
                               "invalidated_on": s.get("invalidated_on")})
            else:
                resolved_h[h].append(s)
    scen_stats = {h: {"n": len(v), "hit": rate([s["hit"] for s in v]), "invalidated": sum(1 for s in v if s.get("invalidated_on"))}
                  for h, v in resolved_h.items()}

    # 오류 유형 × 모델
    matrix = defaultdict(lambda: defaultdict(int))
    for e in errors:
        matrix[e.get("error_type")][e.get("model")] += 1

    stats = {
        "updated": iso(dates[-1]) if dates else None, "n_reports": len(reports), "failed_days": failed,
        "substituted": {
            "final_days": sorted({s["report_id"] for s in subs if s["model"] == "final"}),
            "rounds": sorted({f"{s['report_id']}:{s['round']}/{s['model']}:{s['substituted_by']}" for s in subs if s["model"] != "final"}),
            "final_hit_next_day": rate([s["hit"] for s in subs if s["model"] == "final" and s["item"] == "next_day" and s["status"] == "resolved"]),
            "final_n_next_day": sum(1 for s in subs if s["model"] == "final" and s["item"] == "next_day" and s["status"] == "resolved"),
        }, "models": models, "equity": equity,
        "debate_effect": debate, "baselines": baselines, "calibration": calib,
        "scenarios": {"active": sorted(active, key=lambda x: (x["remaining"], x["days"])), "resolved": scen_stats},
        "errors": {"list": errors, "matrix": {k_: dict(v) for k_, v in matrix.items()}, "labels": ERR_KO},
        "rules": {"long_threshold": LONG_T, "short_threshold": SHORT_T, "cost": COST, "instrument": instrument},
    }
    wr_json("data/stats.json", stats)
    print(f"채점 완료: 보고서 {len(reports)}건, 판정 {sum(1 for s in allscores if s['status'] == 'resolved')}건, 오답 {len(errors)}건")


if __name__ == "__main__":
    os.chdir(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    main()
