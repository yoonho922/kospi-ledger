"""kospi-ledger 보고서 검증·해시·인덱스 도구.

구조 검사는 schema/report.schema.json(JSON Schema 2020-12), 의미 검사는 이 파일이 맡는다.
kospi-report 파이프라인도 이 파일을 그대로 import 해서 쓴다(규칙을 한 곳에서만 관리).
- 확률: 모델은 0~100 정수 %(기간별 합 정확히 100)로 쓰고, 기록에는 %/100(0~1)로 저장한다(percent_to_prob).
- 기록 실패일: status="failed" + failure{stage, reason, errors}로 한 건 남긴다(failure_record). 빈 날을 만들지 않는다.

사용(PowerShell):
  python tools/ledger.py validate data/reports/2026-12-11-KOSPI.json   # 여러 개 가능, 오류 있으면 종료코드 1
  python tools/ledger.py hash data/reports/2026-12-11-KOSPI.json       # 해시 계산·비교
  python tools/ledger.py index .                                       # data/index.json 다시 만들기
"""
import datetime as dt
import glob
import hashlib
import json
import math
import os
import re
import sys

from jsonschema import Draft202012Validator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = ("claude", "gpt", "gemini")
ROUND_KINDS = ("initial", "rebuttal", "revision")
HORIZONS = (5, 20, 60)
P_SUM_TOL = 0.001


def load_schema(name="report"):
    with open(os.path.join(ROOT, "schema", f"{name}.schema.json"), encoding="utf-8") as f:
        return json.load(f)


REPORT_SCHEMA = load_schema("report")


# ---------------------------------------------------------------- 해시
def canonical_bytes(report):
    """hash 필드를 뺀 JSON을 키 정렬·공백 제거·한글 그대로(ensure_ascii=False)로 직렬화한 UTF-8 바이트."""
    body = {k: v for k, v in report.items() if k != "hash"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_hash(report):
    return hashlib.sha256(canonical_bytes(report)).hexdigest()


# ---------------------------------------------------------------- 오류 표현
def fmt_path(parts):
    s = ""
    for p in parts:
        s += f"[{p}]" if isinstance(p, int) else (f".{p}" if s else str(p))
    return s or "(최상위)"


def _schema_msg(e):
    v, inst = e.validator, e.instance
    if v == "required":
        m = re.search(r"'(.+?)' is a required property", e.message)
        return ("필수 항목 누락", [m.group(1)] if m else [])
    if v == "type":
        if inst is None:
            return ("값이 비어 있음(null)", [])
        return (f"형식 오류: {e.validator_value} 필요, 실제 {type(inst).__name__}", [])
    if v in ("enum", "const"):
        allowed = e.validator_value if v == "enum" else [e.validator_value]
        return (f"허용되지 않은 값 {inst!r} (허용: {', '.join(map(str, allowed))})", [])
    if v in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
        return (f"범위 밖 값 {inst!r} ({v} {e.validator_value})", [])
    if v == "pattern":
        return (f"형식 불일치 {inst!r}", [])
    if v in ("minItems", "minProperties"):
        return (f"항목이 최소 {e.validator_value}개 필요", [])
    if v == "minLength":
        return ("빈 문자열", [])
    if v == "propertyNames":
        return (f"허용되지 않은 키 {inst!r}" if not isinstance(inst, dict) else "허용되지 않은 키", [])
    return (e.message, [])


def schema_errors(instance, schema):
    out = []
    validator = Draft202012Validator(schema)
    for e in validator.iter_errors(instance):
        if "propertyNames" in e.schema_path:  # 키 이름 자체가 허용값이 아님(e.instance = 그 키)
            out.append((fmt_path(list(e.absolute_path) + [e.instance]),
                        f"허용되지 않은 키 {e.instance!r} (claude·gpt·gemini 중 하나)"))
            continue
        msg, extra = _schema_msg(e)
        out.append((fmt_path(list(e.absolute_path) + extra), msg))
    return out


# ---------------------------------------------------------------- 의미 검사
def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _pkey(x):
    return round(float(x), 4)


def check_forecast(fc, path, level_ids, level_prices, require_prices_in_levels=True):
    """시나리오 구간 분할·확률 합·main·기간 구성·가격 참조를 검사한다."""
    errs = []
    if not isinstance(fc, dict):
        return errs
    nd = fc.get("next_day")
    if isinstance(nd, dict) and isinstance(nd.get("events"), list):
        seen = set()
        for i, ev in enumerate(nd["events"]):
            if not isinstance(ev, dict):
                continue
            p = f"{path}.next_day.events[{i}]"
            if ev.get("id") in seen:
                errs.append((f"{p}.id", f"사건 id 중복 {ev.get('id')!r}"))
            seen.add(ev.get("id"))
            lv = ev.get("level")
            if isinstance(lv, str) and lv not in level_ids:
                errs.append((f"{p}.level", f"levels에 없는 id {lv!r}"))

    hz = fc.get("horizons")
    if not isinstance(hz, list):
        return errs
    days = [h.get("days") for h in hz if isinstance(h, dict)]
    for d in HORIZONS:
        n = days.count(d)
        if n == 0:
            errs.append((f"{path}.horizons", f"{d}일 기간 누락"))
        elif n > 1:
            errs.append((f"{path}.horizons", f"{d}일 기간 중복"))

    for hi, h in enumerate(hz):
        if not isinstance(h, dict) or not isinstance(h.get("scenarios"), list):
            continue
        hp = f"{path}.horizons[{hi}]"
        sc = [s for s in h["scenarios"] if isinstance(s, dict)]
        ids = [s.get("id") for s in sc]
        if len(set(ids)) != len(ids):
            errs.append((f"{hp}.scenarios", "시나리오 id 중복"))
        if isinstance(h.get("main"), str) and h["main"] not in ids:
            errs.append((f"{hp}.main", f"scenarios에 없는 id {h['main']!r}"))

        # 구간 분할: low/high 형식이 모두 맞을 때만 검사(형식 오류는 스키마가 이미 보고)
        bounds_ok = all((s.get("low") is None or _num(s.get("low"))) and (s.get("high") is None or _num(s.get("high")))
                        and "low" in s and "high" in s for s in sc)
        if bounds_ok and len(sc) >= 2:
            order = sorted(range(len(sc)), key=lambda i: -math.inf if sc[i]["low"] is None else sc[i]["low"])
            ss = [sc[i] for i in order]
            if ss[0]["low"] is not None:
                errs.append((f"{hp}.scenarios", "최하단 구간의 low가 null이 아님(전체 가격을 덮어야 함)"))
            if ss[-1]["high"] is not None:
                errs.append((f"{hp}.scenarios", "최상단 구간의 high가 null이 아님(전체 가격을 덮어야 함)"))
            for a, b in zip(ss, ss[1:]):
                if a["high"] is None or b["low"] is None or _pkey(a["high"]) != _pkey(b["low"]):
                    errs.append((f"{hp}.scenarios", f"구간 {a.get('id')}~{b.get('id')} 경계 불일치(겹치거나 빈틈): "
                                                    f"{a['high']} / {b['low']}"))
            for s in ss:
                if s["low"] is not None and s["high"] is not None and s["low"] >= s["high"]:
                    errs.append((f"{hp}.scenarios", f"구간 {s.get('id')}의 low ≥ high"))

        ps = [s.get("p") for s in sc]
        if ps and all(_num(p) for p in ps) and abs(sum(ps) - 1) > P_SUM_TOL:
            errs.append((f"{hp}.scenarios", f"확률 합 {sum(ps):.4f} ≠ 1"))

        if require_prices_in_levels:
            prices = [s.get(k) for s in sc for k in ("low", "high") if _num(s.get(k))]
            inv = h.get("invalidation") if isinstance(h.get("invalidation"), dict) else {}
            prices += [inv.get(k) for k in ("above", "below") if _num(inv.get(k))]
            for x in sorted(set(prices)):
                if _pkey(x) not in level_prices:
                    errs.append((hp, f"가격 {x}가 levels에 정의되지 않음"))
    return errs


def check_stocks(stocks, path, expected_tickers=None):
    errs = []
    if not isinstance(stocks, list):
        return errs
    tick = [s.get("ticker") for s in stocks if isinstance(s, dict)]
    for t in sorted({t for t in tick if tick.count(t) > 1 and t}):
        errs.append((path, f"종목 중복 {t}"))
    for t in expected_tickers or []:
        if t not in tick:
            errs.append((path, f"종목 누락 {t}"))
    return errs


def check_watch(final, path, level_ids):
    errs = []
    w = final.get("watch") if isinstance(final, dict) else None
    fc = final.get("forecast") if isinstance(final, dict) else None
    if not isinstance(w, dict):
        return errs
    evs = []
    if isinstance(fc, dict) and isinstance(fc.get("next_day"), dict) and isinstance(fc["next_day"].get("events"), list):
        evs = [e for e in fc["next_day"]["events"] if isinstance(e, dict)]
    for key, op in (("confirm_level", ">="), ("warning_level", "<=")):
        lv = w.get(key)
        if not isinstance(lv, str):
            continue
        if lv not in level_ids:
            errs.append((f"{path}.watch.{key}", f"levels에 없는 id {lv!r}"))
        if not any(e.get("level") == lv and e.get("op") == op for e in evs):
            errs.append((f"{path}.forecast.next_day.events", f"{key}({lv})에 대한 '{op}' 사건 누락"))
    return errs


def pm_key(pm):
    return (pm.get("target_report"), pm.get("model"), pm.get("item"))


def check_postmortem(pms, path, market_date, expected=None):
    """postmortem_of_prev: 대상은 오늘 이전 기록, (대상·모델·항목) 중복 금지.
    expected가 주어지면(파이프라인) 그 목록을 빠짐없이, 그 밖의 항목 없이 분류했는지도 본다."""
    errs = []
    if not isinstance(pms, list):
        return errs
    seen = set()
    for i, pm in enumerate(pms):
        if not isinstance(pm, dict):
            continue
        k = pm_key(pm)
        t = pm.get("target_report")
        if isinstance(t, str) and isinstance(market_date, str) and t[:10] >= market_date:
            errs.append((f"{path}[{i}].target_report", f"오늘({market_date}) 이전 기록이어야 함: {t}"))
        if k in seen:
            errs.append((f"{path}[{i}]", f"같은 대상·모델·항목 중복 {k}"))
        seen.add(k)
        if expected is not None and k not in set(map(tuple, expected)):
            errs.append((f"{path}[{i}]", f"분류 대상 목록에 없는 항목 {k}"))
    for k in expected or []:
        if tuple(k) not in seen:
            errs.append((path, f"분류 누락 {tuple(k)}"))
    return errs


def level_index(levels):
    ids, prices, errs = set(), set(), []
    for i, lv in enumerate(levels if isinstance(levels, list) else []):
        if not isinstance(lv, dict):
            continue
        if isinstance(lv.get("id"), str):
            if lv["id"] in ids:
                errs.append((f"levels[{i}].id", f"id 중복 {lv['id']!r}"))
            ids.add(lv["id"])
        if _num(lv.get("price")):
            k = _pkey(lv["price"])
            if k in prices:
                errs.append((f"levels[{i}].price", f"같은 가격 {lv['price']}이 두 번 정의됨"))
            prices.add(k)
    return ids, prices, errs


def semantic_errors(r):
    errs = []
    if not isinstance(r, dict):
        return errs
    if all(isinstance(r.get(k), str) for k in ("report_id", "market_date", "target")):
        if r["report_id"] != f"{r['market_date']}-{r['target']}":
            errs.append(("report_id", f"market_date-target({r['market_date']}-{r['target']})와 다름"))
    if r.get("status") == "failed":
        # 기록 실패일: 남아 있는 라운드는 참고용이라 구성 검사는 하지 않고, 위조 방지(해시)만 확인
        for k in ("final", "debate"):
            if k in r:
                errs.append((k, "기록 실패일(status=failed)에는 넣지 않음"))
        return errs + _hash_errors(r)

    ids, prices, lerrs = level_index(r.get("levels"))
    errs += lerrs

    # 라운드 구성: 모델마다 initial·rebuttal·revision 각 1개
    rounds = r.get("rounds") if isinstance(r.get("rounds"), list) else []
    seen = {}
    for i, rd in enumerate(rounds):
        if isinstance(rd, dict) and rd.get("round") in ROUND_KINDS and rd.get("model") in MODELS:
            seen.setdefault((rd["round"], rd["model"]), []).append(i)
    for kind in ROUND_KINDS:
        for m in MODELS:
            n = len(seen.get((kind, m), []))
            if n == 0:
                errs.append(("rounds", f"{kind}/{m} 라운드 누락(실패했다면 status=failed와 note로 기록)"))
            elif n > 1:
                errs.append(("rounds", f"{kind}/{m} 라운드 중복"))

    expected = [s.get("ticker") for s in r.get("stocks", []) if isinstance(s, dict)] if isinstance(r.get("stocks"), list) else []
    ok_initial = {rd.get("model") for rd in rounds if isinstance(rd, dict) and rd.get("round") == "initial"
                  and rd.get("status", "ok") == "ok" and rd.get("forecast")}
    for i, rd in enumerate(rounds):
        if not isinstance(rd, dict):
            continue
        p = f"rounds[{i}]"
        kind, model, status = rd.get("round"), rd.get("model"), rd.get("status", "ok")
        if rd.get("substituted_by") is not None and rd.get("substituted_by") == model:
            errs.append((f"{p}.substituted_by", "대행 모델이 자리 모델과 같음"))
        if status == "failed":
            if not rd.get("note"):
                errs.append((f"{p}.note", "failed 라운드는 사유(note)가 필요"))
            if rd.get("forecast") is not None:
                errs.append((f"{p}.forecast", "failed 라운드에는 forecast를 넣지 않음(null)"))
            continue
        if kind in ("initial", "revision"):
            if rd.get("forecast") is None:
                errs.append((f"{p}.forecast", "예측 없음(실패했다면 status=failed와 note로 기록)"))
                continue
            for k in ("evidence", "stocks"):
                if k not in rd:
                    errs.append((f"{p}.{k}", "필수 항목 누락"))
                elif isinstance(rd[k], list) and not rd[k]:
                    errs.append((f"{p}.{k}", "항목이 최소 1개 필요"))
            errs += check_forecast(rd["forecast"], f"{p}.forecast", ids, prices)
            errs += check_stocks(rd.get("stocks"), f"{p}.stocks", expected if "stocks" in rd else None)
        elif kind == "rebuttal":
            rb = rd.get("rebuttals")
            if not isinstance(rb, list) or not rb:
                errs.append((f"{p}.rebuttals", "반박 없음(최소 1개, 실패했다면 status=failed)"))
                continue
            for j, b in enumerate(rb):
                if not isinstance(b, dict):
                    continue
                t = b.get("target_model")
                if t == model:
                    errs.append((f"{p}.rebuttals[{j}].target_model", "자기 자신을 반박 대상으로 지정"))
                elif t in MODELS and t not in ok_initial:
                    errs.append((f"{p}.rebuttals[{j}].target_model", f"{t}의 유효한 initial이 없음"))

    fin = r.get("final")
    if isinstance(fin, dict):
        if fin.get("substituted_by") is not None and fin.get("substituted_by") == fin.get("author"):
            errs.append(("final.substituted_by", "대행 모델이 author와 같음"))
        errs += check_forecast(fin.get("forecast"), "final.forecast", ids, prices)
        errs += check_watch(fin, "final", ids)
    errs += check_stocks(r.get("stocks"), "stocks")
    errs += check_postmortem(r.get("postmortem_of_prev"), "postmortem_of_prev", r.get("market_date"))
    return errs + _hash_errors(r)


def _hash_errors(r):
    h = r.get("hash")
    if isinstance(h, dict) and isinstance(h.get("value"), str) and re.fullmatch(r"[0-9a-f]{64}", h["value"]):
        actual = compute_hash(r)
        if actual != h["value"]:
            return [("hash.value", f"해시 불일치(계산값 {actual})")]
    return []


def label_round(path, report):
    """rounds[3] 같은 경로 뒤에 (rebuttal/gpt)를 붙여 읽기 쉽게 한다."""
    m = re.match(r"rounds\[(\d+)\]", path)
    if m and isinstance(report.get("rounds"), list):
        i = int(m.group(1))
        if i < len(report["rounds"]) and isinstance(report["rounds"][i], dict):
            rd = report["rounds"][i]
            return path.replace(m.group(0), f"{m.group(0)}({rd.get('round')}/{rd.get('model')})", 1)
    return path


def validate_report(report):
    """[(경로, 메시지), ...]. 빈 리스트면 통과."""
    errs = schema_errors(report, REPORT_SCHEMA) + semantic_errors(report)
    out, seen = [], set()
    for p, m in errs:
        p = label_round(p, report) if isinstance(report, dict) else p
        if (p, m) not in seen:
            seen.add((p, m))
            out.append((p, m))
    return out


# ---------------------------------------------------------------- 파이프라인 단계별 검증
def _wrap(body):
    return {"$schema": REPORT_SCHEMA["$schema"], "$defs": REPORT_SCHEMA["$defs"], **body}


def stage_schema(stage):
    arr = lambda d, mn=1: {"type": "array", "minItems": mn, "items": {"$ref": f"#/$defs/{d}"}}
    if stage in ("initial", "revision"):
        props = {"levels": arr("level", 0), "forecast": {"type": "object", "$ref": "#/$defs/forecast"},
                 "evidence": arr("evidence"), "stocks": arr("stock"), "note": {"type": "string"}}
        if stage == "revision":
            props["responses"] = arr("response", 0)
        return _wrap({"type": "object", "required": ["forecast", "evidence", "stocks"], "properties": props})
    if stage == "rebuttal":
        return _wrap({"type": "object", "required": ["rebuttals"], "properties": {"rebuttals": arr("rebuttal")}})
    if stage == "final":
        fin = REPORT_SCHEMA["properties"]["final"]
        props = dict(fin["properties"])
        props.pop("author", None)
        props.update({"levels": arr("level", 0), "debate": REPORT_SCHEMA["properties"]["debate"],
                      "stocks": REPORT_SCHEMA["properties"]["stocks"],
                      "postmortem_of_prev": REPORT_SCHEMA["properties"]["postmortem_of_prev"]})
        req = [k for k in fin["required"] if k != "author"] + ["debate", "stocks", "postmortem_of_prev"]
        return _wrap({"type": "object", "required": req, "properties": props})
    raise ValueError(stage)


def validate_stage(stage, obj, model, base_levels, expected_tickers=(), allowed_targets=(), percent=False,
                   market_date=None, expected_postmortem=None):
    """모델 한 번의 출력(JSON 객체)을 검사. 시나리오 경계 가격은 조립 단계에서 levels에 자동 등록되므로 여기서는 요구하지 않는다.
    percent=True: 확률을 정수 %(기간별 합 100)로 받는다. 통과하면 percent_to_prob로 0~1로 바꿔 기록한다.
    final: expected_postmortem=[(target_report, model, item), ...]이면 postmortem_of_prev가 정확히 그 목록을 분류했는지 본다."""
    pm = (market_date, expected_postmortem)
    if not percent:
        return _validate_stage(stage, obj, base_levels, expected_tickers, allowed_targets, pm)
    conv, perr = percent_to_prob(stage, obj)
    if conv is not None:
        return _validate_stage(stage, conv, base_levels, expected_tickers, allowed_targets, pm)
    prob_paths = {p for p, *_ in _prob_slots(stage, obj)}
    rest = [(p, m) for p, m in _validate_stage(stage, obj, base_levels, expected_tickers, allowed_targets, pm)
            if p not in prob_paths and "확률 합" not in m]
    return perr + rest


def _validate_stage(stage, obj, base_levels, expected_tickers, allowed_targets, pm=(None, None)):
    errs = schema_errors(obj, stage_schema(stage))
    if stage == "final" and isinstance(obj, dict):
        errs += check_postmortem(obj.get("postmortem_of_prev"), "postmortem_of_prev", pm[0], pm[1])
    if not isinstance(obj, dict):
        return errs
    levels = list(base_levels) + [lv for lv in obj.get("levels", []) if isinstance(lv, dict)] \
        if isinstance(obj.get("levels", []), list) else list(base_levels)
    ids = {lv.get("id") for lv in levels}
    if stage in ("initial", "revision", "final"):
        errs += check_forecast(obj.get("forecast"), "forecast", ids, set(), require_prices_in_levels=False)
        errs += check_stocks(obj.get("stocks"), "stocks", expected_tickers)
    if stage == "final":
        errs += check_watch(obj, "", ids)
    if stage == "rebuttal" and isinstance(obj.get("rebuttals"), list):
        for j, b in enumerate(obj["rebuttals"]):
            if isinstance(b, dict) and b.get("target_model") in MODELS and b["target_model"] not in allowed_targets:
                errs.append((f"rebuttals[{j}].target_model", f"반박 대상은 {', '.join(allowed_targets)} 중 하나"))
    return [(p.lstrip("."), m) for p, m in errs]


def failure_record(report_id, market_date, target, generated_at, stage, reason, errors=(), **extra):
    """최종 검증 실패·파이프라인 오류일에 남기는 '기록 실패(사유)' 1건. extra: data_as_of, snapshot, levels, rounds, usage 등."""
    rec = {"schema_version": "1.0", "report_id": report_id, "market_date": market_date, "generated_at": generated_at,
           "target": target, "status": "failed",
           "failure": {"stage": stage, "reason": str(reason)[:500],
                       "errors": [{"path": str(p), "message": str(m)[:300]} for p, m in list(errors)[:50]]}}
    rec.update({k: v for k, v in extra.items() if v is not None})
    rec["hash"] = {"algo": "sha256", "value": compute_hash(rec)}
    return rec


# ---------------------------------------------------------------- 확률: 모델은 정수 %, 기록은 0~1
def _prob_slots(stage, obj):
    """(경로, 부모 dict, 키, 기간 묶음 key 또는 None) 목록. 기간별 합 검사를 위해 시나리오는 묶음 key를 준다."""
    out = []
    if not isinstance(obj, dict):
        return out
    fc = obj.get("forecast") if stage in ("initial", "revision", "final") else None
    if isinstance(fc, dict):
        nd = fc.get("next_day")
        if isinstance(nd, dict):
            if "p_up" in nd:
                out.append(("forecast.next_day.p_up", nd, "p_up", None))
            for i, ev in enumerate(nd.get("events") or [] if isinstance(nd.get("events"), list) else []):
                if isinstance(ev, dict) and "p" in ev:
                    out.append((f"forecast.next_day.events[{i}].p", ev, "p", None))
        for hi, h in enumerate(fc.get("horizons") if isinstance(fc.get("horizons"), list) else []):
            if not isinstance(h, dict) or not isinstance(h.get("scenarios"), list):
                continue
            for si, s in enumerate(h["scenarios"]):
                if isinstance(s, dict) and "p" in s:
                    out.append((f"forecast.horizons[{hi}].scenarios[{si}].p", s, "p", hi))
    for i, s in enumerate(obj.get("stocks") if isinstance(obj.get("stocks"), list) else []):
        if isinstance(s, dict) and "p_outperform_5d" in s:
            out.append((f"stocks[{i}].p_outperform_5d", s, "p_outperform_5d", None))
    return out


def percent_to_prob(stage, obj):
    """모델 출력의 확률(0~100 정수 %)을 검사하고, 오류가 없으면 0~1(=%/100)로 바꾼 사본을 돌려준다.
    규칙: 모든 확률은 0~100 정수, 기간별 시나리오 확률 합은 정확히 100. 반환 (사본 또는 None, 오류)."""
    import copy
    work = copy.deepcopy(obj)
    errs, sums = [], {}
    for path, parent, key, group in _prob_slots(stage, work):
        v = parent[key]
        if not (isinstance(v, int) and not isinstance(v, bool)) or not 0 <= v <= 100:
            errs.append((path, f"확률은 0~100 정수 %로 쓴다(실제 {v!r})"))
            continue
        if group is not None:
            sums.setdefault(group, []).append(v)
        parent[key] = round(v / 100, 2)
    for hi, vs in sums.items():
        if sum(vs) != 100:
            errs.append((f"forecast.horizons[{hi}].scenarios", f"확률 합 {sum(vs)}% ≠ 100%(정수 %로 정확히 100)"))
    return (None if errs else work), errs


def prob_to_percent(obj):
    """기록(0~1)을 다른 모델에게 보여 줄 때 정수 %로 바꾼 사본. 라운드 dict 또는 그 목록."""
    import copy
    if isinstance(obj, list):
        return [prob_to_percent(x) for x in obj]
    work = copy.deepcopy(obj)
    for _, parent, key, _g in _prob_slots("final", work):
        if _num(parent[key]):
            parent[key] = int(round(parent[key] * 100))
    return work


# ---------------------------------------------------------------- 인덱스
def index_entry(r):
    if r.get("status") == "failed":
        f = r.get("failure", {})
        return {"report_id": r["report_id"], "market_date": r["market_date"], "status": "failed",
                "failure_stage": f.get("stage"), "failure_reason": f.get("reason"),
                "close": (r.get("snapshot") or {}).get("close"), "hash": r.get("hash", {}).get("value")}
    fin = r.get("final", {})
    fc = fin.get("forecast", {})
    h5 = next((h for h in fc.get("horizons", []) if h.get("days") == 5), None)
    main5 = next((s for s in (h5 or {}).get("scenarios", []) if s.get("id") == (h5 or {}).get("main")), None)
    lv = {x["id"]: x for x in r.get("levels", [])}
    w = fin.get("watch", {})
    return {
        "report_id": r["report_id"], "market_date": r["market_date"], "status": "ok", "summary": fin.get("summary"),
        "stance": fc.get("stance"), "confidence": fc.get("confidence"),
        "p_up": fc.get("next_day", {}).get("p_up"), "close": (r.get("snapshot") or {}).get("close"),
        "main_5d": {"id": main5["id"], "label": main5["label"], "p": main5["p"]} if main5 else None,
        "confirm": lv.get(w.get("confirm_level"), {}).get("price"),
        "warning": lv.get(w.get("warning_level"), {}).get("price"),
        "failed_rounds": [f"{x['round']}/{x['model']}" for x in r.get("rounds", []) if x.get("status") == "failed"],
        "substituted_rounds": [f"{x['round']}/{x['model']}:{x['substituted_by']}" for x in r.get("rounds", [])
                               if x.get("substituted_by")],
        "final_substituted_by": fin.get("substituted_by"),
        "hash": r.get("hash", {}).get("value"),
    }


def update_index(ledger_dir):
    paths = sorted(glob.glob(os.path.join(ledger_dir, "data", "reports", "*.json")), reverse=True)
    items = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            items.append(index_entry(json.load(f)))
    out = {"updated_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
           "count": len(items), "reports": items}
    with open(os.path.join(ledger_dir, "data", "index.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


# ---------------------------------------------------------------- CLI
def _main(argv):
    if len(argv) < 2 or argv[0] not in ("validate", "hash", "index"):
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    if cmd == "index":
        out = update_index(args[0])
        print(f"data/index.json 갱신: {out['count']}건")
        return 0
    bad = 0
    for p in args:
        with open(p, encoding="utf-8") as f:
            r = json.load(f)
        if cmd == "hash":
            actual = compute_hash(r)
            stored = (r.get("hash") or {}).get("value")
            print(f"{p}\n  계산값: {actual}\n  기록값: {stored}\n  {'일치' if actual == stored else '불일치'}")
            bad += actual != stored
            continue
        errs = validate_report(r)
        if errs:
            bad += 1
            print(f"✗ {p}: 오류 {len(errs)}건")
            for path, msg in errs:
                print(f"  - {path}: {msg}")
        else:
            print(f"✓ {p}: 통과")
    return 1 if bad else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(_main(sys.argv[1:]))
