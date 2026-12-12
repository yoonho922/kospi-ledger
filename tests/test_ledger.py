"""검증기 테스트. 외부 테스트 도구 없이 실행:  python tests/test_ledger.py

1) 예시(2026-12-11, 빈칸 있는 원본)는 '누락된 항목만' 정확히 오류로 나와야 한다(expected_example_errors.json과 완전히 일치).
2) 빈칸을 다 채운 valid-report.json은 오류 0건.
3) valid-report.json에서 항목을 하나씩 지우거나 망가뜨리면 그 항목 하나만 오류로 나와야 한다(오탐·누락 없음).
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import ledger  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load(name):
    with open(os.path.join(HERE, "fixtures", name), encoding="utf-8") as f:
        return json.load(f)


def errs(r, rehash=True):
    r = copy.deepcopy(r)
    if rehash:  # 해시 외 항목을 테스트할 때는 해시를 다시 계산해 해시 불일치가 섞이지 않게 한다
        r["hash"]["value"] = ledger.compute_hash(r)
    return ledger.validate_report(r)


FAILS = []


def check(name, got, expected):
    got_s, exp_s = set(map(tuple, got)), set(map(tuple, expected))
    if got_s == exp_s:
        print(f"  ✓ {name}")
        return
    FAILS.append(name)
    print(f"  ✗ {name}")
    for x in sorted(exp_s - got_s):
        print(f"      잡지 못함: {x}")
    for x in sorted(got_s - exp_s):
        print(f"      잘못 잡음: {x}")


def rnd(r, kind, model):
    return next(x for x in r["rounds"] if x["round"] == kind and x["model"] == model)


def ri(r, kind, model):
    i = next(i for i, x in enumerate(r["rounds"]) if x["round"] == kind and x["model"] == model)
    return f"rounds[{i}]({kind}/{model})"


def main():
    print("1) 예시 보고서: 누락 항목만 정확히")
    example = load("2026-12-11-KOSPI.example.json")
    with open(os.path.join(HERE, "expected_example_errors.json"), encoding="utf-8") as f:
        expected = json.load(f)
    check("2026-12-11 예시", ledger.validate_report(example), expected)

    print("2) 모든 항목이 채워진 보고서: 오류 0건")
    V = load("valid-report.json")
    check("valid-report", ledger.validate_report(V), [])

    print("3) 한 항목씩 망가뜨리기")
    cases = []

    def case(name, fn, expected, rehash=True):
        r = copy.deepcopy(V)
        fn(r)
        cases.append((name, errs(r, rehash), expected))

    case("final p_up 삭제", lambda r: r["final"]["forecast"]["next_day"].pop("p_up"),
         [("final.forecast.next_day.p_up", "필수 항목 누락")])
    case("final p_up null", lambda r: r["final"]["forecast"]["next_day"].__setitem__("p_up", None),
         [("final.forecast.next_day.p_up", "값이 비어 있음(null)")])
    case("p_up 1 초과", lambda r: r["final"]["forecast"]["next_day"].__setitem__("p_up", 42),
         [("final.forecast.next_day.p_up", "범위 밖 값 42 (maximum 1)")])
    case("events 삭제", lambda r: r["final"]["forecast"]["next_day"].pop("events"),
         [("final.forecast.next_day.events", "필수 항목 누락"),
          ("final.forecast.next_day.events", "confirm_level(gap_today_bot)에 대한 '>=' 사건 누락"),
          ("final.forecast.next_day.events", "warning_level(gap_old_top)에 대한 '<=' 사건 누락")])
    case("event가 없는 level 참조", lambda r: r["final"]["forecast"]["next_day"]["events"].append(
        {"id": "x", "op": ">=", "level": "nope", "p": 0.1}),
         [("final.forecast.next_day.events[2].level", "levels에 없는 id 'nope'")])
    case("시나리오 확률 합 ≠ 1", lambda r: r["final"]["forecast"]["horizons"][0]["scenarios"][0].__setitem__("p", 0.5),
         [("final.forecast.horizons[0].scenarios", "확률 합 1.2000 ≠ 1")])
    case("시나리오 구간 빈틈", lambda r: r["final"]["forecast"]["horizons"][0]["scenarios"][1].__setitem__("low", 4911.28),
         [("final.forecast.horizons[0].scenarios", "구간 5C~5B 경계 불일치(겹치거나 빈틈): 4922.94 / 4911.28")])
    case("최상단 high가 null 아님", lambda r: r["final"]["forecast"]["horizons"][0]["scenarios"][0].__setitem__("high", 5765.81),
         [("final.forecast.horizons[0].scenarios", "최상단 구간의 high가 null이 아님(전체 가격을 덮어야 함)")])
    case("60일 기간 삭제", lambda r: r["final"]["forecast"]["horizons"].pop(2),
         [("final.forecast.horizons", "60일 기간 누락")])
    case("main이 없는 시나리오", lambda r: r["final"]["forecast"]["horizons"][0].__setitem__("main", "5Z"),
         [("final.forecast.horizons[0].main", "scenarios에 없는 id '5Z'")])
    case("levels에 없는 무효화 가격", lambda r: r["final"]["forecast"]["horizons"][0]["invalidation"].__setitem__("below", 4900.0),
         [("final.forecast.horizons[0]", "가격 4900.0가 levels에 정의되지 않음")])
    case("levels 가격 중복", lambda r: r["levels"].append({"id": "dup", "price": 5101.32, "kind": "other"}),
         [("levels[12].price", "같은 가격 5101.32이 두 번 정의됨")])
    case("근거 category 허용값 밖", lambda r: r["final"]["evidence"][0].__setitem__("category", "news"),
         [("final.evidence[0].category", "허용되지 않은 값 'news' (허용: trend, flow, breadth, supply_zone, derivatives, volume, overseas, momentum, other)")])
    case("근거 strength 삭제", lambda r: r["final"]["evidence"][0].pop("strength"),
         [("final.evidence[0].strength", "필수 항목 누락")])
    case("종목 p_outperform_5d 삭제", lambda r: r["stocks"][1].pop("p_outperform_5d"),
         [("stocks[1].p_outperform_5d", "필수 항목 누락")])
    case("proposed_by 삭제", lambda r: r["debate"]["accepted"][0].pop("proposed_by"),
         [("debate.accepted[0].proposed_by", "필수 항목 누락")])
    case("data_as_of 시각 없음", lambda r: r["data_as_of"].__setitem__("us_indices", "2026-12-11 장중"),
         [("data_as_of.us_indices", "형식 불일치 '2026-12-11 장중'")])
    case("watch 삭제", lambda r: r["final"].pop("watch"), [("final.watch", "필수 항목 누락")])
    case("gpt revision 라운드 삭제", lambda r: r["rounds"].remove(rnd(r, "revision", "gpt")),
         [("rounds", "revision/gpt 라운드 누락(실패했다면 status=failed와 note로 기록)")])

    def drop_initial_gpt_p_up(r):
        rnd(r, "initial", "gpt")["forecast"]["next_day"]["p_up"] = None
    case("gpt initial p_up null", drop_initial_gpt_p_up,
         [(f"{ri(V, 'initial', 'gpt')}.forecast.next_day.p_up", "값이 비어 있음(null)")])

    def initial_no_stocks(r):
        rnd(r, "initial", "gemini").pop("stocks")
    case("gemini initial 종목 삭제", initial_no_stocks, [(f"{ri(V, 'initial', 'gemini')}.stocks", "필수 항목 누락")])

    def failed_no_note(r):
        rnd(r, "revision", "gemini").pop("note")
    case("failed 라운드 사유 없음", failed_no_note, [(f"{ri(V, 'revision', 'gemini')}.note", "failed 라운드는 사유(note)가 필요")])

    def self_rebuttal(r):
        rnd(r, "rebuttal", "claude")["rebuttals"][0]["target_model"] = "claude"
    case("자기 자신 반박", self_rebuttal,
         [(f"{ri(V, 'rebuttal', 'claude')}.rebuttals[0].target_model", "자기 자신을 반박 대상으로 지정")])

    def report_id_mismatch(r):
        r["report_id"] = "2026-12-12-KOSPI"
    case("report_id·market_date 불일치", report_id_mismatch,
         [("report_id", "market_date-target(2026-12-11-KOSPI)와 다름")])

    def tamper(r):
        r["final"]["summary"] = r["final"]["summary"] + " (사후 수정)"
    r = copy.deepcopy(V)
    tamper(r)
    cases.append(("사후 수정 → 해시 불일치", ledger.validate_report(r),
                  [("hash.value", f"해시 불일치(계산값 {ledger.compute_hash(r)})")]))

    for name, got, exp in cases:
        check(name, got, exp)

    print("4) 파이프라인 단계별 검증")
    base = [lv for lv in V["levels"]]
    tick = [s["ticker"] for s in V["stocks"]]
    ini = {k: rnd(V, "initial", "claude")[k] for k in ("forecast", "evidence", "stocks")}
    check("initial 정상", ledger.validate_stage("initial", ini, "claude", base, tick), [])
    bad = copy.deepcopy(ini)
    bad["stocks"] = bad["stocks"][:2]
    check("initial 종목 누락", ledger.validate_stage("initial", bad, "claude", base, tick), [("stocks", "종목 누락 240810")])
    rb = {"rebuttals": [{"target_model": "claude", "stance": "challenge", "text": "x"}]}
    check("rebuttal 대상 제한", ledger.validate_stage("rebuttal", rb, "gpt", base, tick, ("gemini",)),
          [("rebuttals[0].target_model", "반박 대상은 gemini 중 하나")])
    fin = {k: V["final"][k] for k in ("summary", "forecast", "evidence", "counter_signals", "watch")}
    fin.update(debate=V["debate"], stocks=V["stocks"])
    check("final 정상", ledger.validate_stage("final", fin, "claude", base, tick), [])

    print()
    if FAILS:
        print(f"실패 {len(FAILS)}건: {', '.join(FAILS)}")
        return 1
    print("모든 테스트 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
