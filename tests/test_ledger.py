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
    fin.update(debate=V["debate"], stocks=V["stocks"], postmortem_of_prev=[])
    check("final 정상", ledger.validate_stage("final", fin, "claude", base, tick), [])
    b = {k: v for k, v in fin.items() if k != "postmortem_of_prev"}
    check("final postmortem_of_prev 없음", ledger.validate_stage("final", b, "claude", base, tick),
          [("postmortem_of_prev", "필수 항목 누락")])

    print("5) 확률: 모델 출력은 정수 %, 기록은 0~1")
    ini_pct = ledger.prob_to_percent(ini)
    conv, perr = ledger.percent_to_prob("initial", ini_pct)
    check("정수 % 정상 → 오류 없음", perr, [])
    check("정수 % → 0~1 되돌리면 원래 값", [] if conv == ini else [("변환", "원래 값과 다름")], [])
    check("validate_stage(percent=True) 정상", ledger.validate_stage("initial", ini_pct, "claude", base, tick, percent=True), [])
    b = copy.deepcopy(ini_pct)
    s0 = b["forecast"]["horizons"][0]["scenarios"]
    s0[0]["p"] += 1
    check("기간 합 101%", ledger.validate_stage("initial", b, "claude", base, tick, percent=True),
          [("forecast.horizons[0].scenarios", f"확률 합 101% ≠ 100%(정수 %로 정확히 100)")])
    b = copy.deepcopy(ini_pct)
    b["forecast"]["next_day"]["p_up"] = 0.42
    check("0~1 소수로 쓰면 오류", ledger.validate_stage("initial", b, "claude", base, tick, percent=True),
          [("forecast.next_day.p_up", "확률은 0~100 정수 %로 쓴다(실제 0.42)")])
    b = copy.deepcopy(ini_pct)
    b["stocks"][0]["p_outperform_5d"] = 47.5
    check("소수 % 오류", ledger.validate_stage("initial", b, "claude", base, tick, percent=True),
          [("stocks[0].p_outperform_5d", "확률은 0~100 정수 %로 쓴다(실제 47.5)")])

    print("6) 기록 실패일(status=failed)")
    F = ledger.failure_record("2026-12-11-KOSPI", "2026-12-11", "KOSPI", "2026-12-11T16:40:00+09:00",
                              "5_final", "최종 판단 형식 검증 실패(재요청 포함)", [("debate.accepted[0].proposed_by", "허용되지 않은 값")],
                              data_as_of=V["data_as_of"], snapshot=V.get("snapshot"), levels=V["levels"], rounds=V["rounds"])
    check("실패 기록 정상", ledger.validate_report(F), [])
    check("최소 실패 기록(부가 정보 없음)", ledger.validate_report(ledger.failure_record(
        "2026-12-11-KOSPI", "2026-12-11", "KOSPI", "2026-12-11T16:40:00+09:00", "pipeline", "오류")), [])
    b = copy.deepcopy(F)
    b.pop("failure")
    check("실패 기록 failure 없음", errs(b), [("failure", "필수 항목 누락")])
    b = copy.deepcopy(F)
    b["final"] = V["final"]
    check("실패 기록에 final 넣음", errs(b), [("final", "기록 실패일(status=failed)에는 넣지 않음")])
    b = copy.deepcopy(F)
    b["failure"]["reason"] = "다른 사유"
    check("실패 기록 사후 수정 → 해시 불일치", ledger.validate_report(b),
          [("hash.value", f"해시 불일치(계산값 {ledger.compute_hash(b)})")])
    e = ledger.index_entry(F)
    check("index: 실패 표시", [] if (e["status"], e["failure_stage"]) == ("failed", "5_final") else [("index", str(e))], [])
    check("index: 정상 표시", [] if ledger.index_entry(V)["status"] == "ok" else [("index", "status")], [])

    print("7) 전일 오답 원인 분류(postmortem_of_prev)")
    out_enum = ledger.load_schema("outcome")["properties"]["postmortem"]["items"]["properties"]["error_type"]["enum"]
    rep_enum = ledger.REPORT_SCHEMA["$defs"]["postmortem"]["properties"]["error_type"]["enum"]
    check("error_type 12개가 outcome 스키마와 같음", [] if out_enum == rep_enum and len(rep_enum) == 12 else [("enum", "다름")], [])
    PM = [{"target_report": "2026-12-10-KOSPI", "model": "gpt", "item": "next_day", "error_type": "flow_overweight",
           "explanation": "외국인 순매도 지속을 과대해석"},
          {"target_report": "2026-12-04-KOSPI", "model": "final", "item": "horizon:5", "error_type": "level_misread",
           "explanation": "지지선 4,922를 너무 높게 봄"}]
    case_list = []

    def pmcase(name, fn, expected):
        r = copy.deepcopy(V)
        r["postmortem_of_prev"] = copy.deepcopy(PM)
        fn(r)
        case_list.append((name, errs(r), expected))
    pmcase("정상 2건", lambda r: None, [])
    pmcase("빈 배열", lambda r: r.__setitem__("postmortem_of_prev", []), [])
    pmcase("error_type 허용값 밖", lambda r: r["postmortem_of_prev"][0].__setitem__("error_type", "bad_luck"),
           [("postmortem_of_prev[0].error_type", "허용되지 않은 값 'bad_luck' (허용: " + ", ".join(rep_enum) + ")")])
    pmcase("item 허용값 밖", lambda r: r["postmortem_of_prev"][0].__setitem__("item", "event:confirm"),
           [("postmortem_of_prev[0].item", "허용되지 않은 값 'event:confirm' (허용: next_day, horizon:5, horizon:20, horizon:60)")])
    pmcase("오늘 기록을 대상으로", lambda r: r["postmortem_of_prev"][0].__setitem__("target_report", "2026-12-11-KOSPI"),
           [("postmortem_of_prev[0].target_report", "오늘(2026-12-11) 이전 기록이어야 함: 2026-12-11-KOSPI")])
    pmcase("중복", lambda r: r["postmortem_of_prev"].append(dict(r["postmortem_of_prev"][0])),
           [("postmortem_of_prev[2]", "같은 대상·모델·항목 중복 ('2026-12-10-KOSPI', 'gpt', 'next_day')")])
    pmcase("explanation 누락", lambda r: r["postmortem_of_prev"][1].pop("explanation"),
           [("postmortem_of_prev[1].explanation", "필수 항목 누락")])
    for name, got, exp in case_list:
        check(name, got, exp)
    exp_keys = [("2026-12-10-KOSPI", "gpt", "next_day"), ("2026-12-04-KOSPI", "final", "horizon:5"),
                ("2026-12-10-KOSPI", "claude", "next_day")]
    f2 = dict(fin, postmortem_of_prev=PM)
    check("final: 대상 목록 중 분류 누락", ledger.validate_stage("final", f2, "claude", base, tick, market_date="2026-12-11",
                                                    expected_postmortem=exp_keys),
          [("postmortem_of_prev", "분류 누락 ('2026-12-10-KOSPI', 'claude', 'next_day')")])
    check("final: 목록에 없는 항목 분류", ledger.validate_stage("final", f2, "claude", base, tick, market_date="2026-12-11",
                                                     expected_postmortem=exp_keys[:1]),
          [("postmortem_of_prev[1]", "분류 대상 목록에 없는 항목 ('2026-12-04-KOSPI', 'final', 'horizon:5')")])

    print("8) GPT 대행(substituted_by)")
    def sub_ok(r):
        rnd(r, "initial", "claude")["substituted_by"] = "gpt"
        r["final"]["substituted_by"] = "gpt"
    r = copy.deepcopy(V)
    sub_ok(r)
    check("claude 자리·최종을 gpt가 대행", errs(r), [])
    check("index: 대행 표시", [] if (ledger.index_entry(r)["final_substituted_by"] == "gpt"
                                and ledger.index_entry(r)["substituted_rounds"] == ["initial/claude:gpt"]) else [("index", "x")], [])
    r = copy.deepcopy(V)
    rnd(r, "initial", "claude")["substituted_by"] = "claude"
    check("자기 자신이 대행", errs(r), [(f"{ri(V, 'initial', 'claude')}.substituted_by", "대행 모델이 자리 모델과 같음")])
    r = copy.deepcopy(V)
    r["final"]["substituted_by"] = "claude"
    check("최종 author가 대행", errs(r), [("final.substituted_by", "대행 모델이 author와 같음")])
    r = copy.deepcopy(V)
    r["final"]["substituted_by"] = "codex"
    check("대행 모델 허용값 밖", errs(r), [("final.substituted_by", "허용되지 않은 값 'codex' (허용: claude, gpt, gemini)")])

    print()
    if FAILS:
        print(f"실패 {len(FAILS)}건: {', '.join(FAILS)}")
        return 1
    print("모든 테스트 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
