"""kospi-ledger 보고서 검증·해시·인덱스 도구.

구조 검사는 schema/report.schema.json(JSON Schema 2020-12), 의미 검사는 이 파일이 맡는다.
kospi-report 파이프라인도 이 파일을 그대로 import 해서 쓴다(규칙을 한 곳에서만 관리).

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
        errs += check_forecast(fin.get("forecast"), "final.forecast", ids, prices)
        errs += check_watch(fin, "final", ids)
    errs += check_stocks(r.get("stocks"), "stocks")

    h = r.get("hash")
    if isinstance(h, dict) and isinstance(h.get("value"), str) and re.fullmatch(r"[0-9a-f]{64}", h["value"]):
        actual = compute_hash(r)
        if actual != h["value"]:
            errs.append(("hash.value", f"해시 불일치(계산값 {actual})"))
    return errs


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
                      "stocks": REPORT_SCHEMA["properties"]["stocks"]})
        req = [k for k in fin["required"] if k != "author"] + ["debate", "stocks"]
        return _wrap({"type": "object", "required": req, "properties": props})
    raise ValueError(stage)


def validate_stage(stage, obj, model, base_levels, expected_tickers=(), allowed_targets=()):
    """모델 한 번의 출력(JSON 객체)을 검사. 시나리오 경계 가격은 조립 단계에서 levels에 자동 등록되므로 여기서는 요구하지 않는다."""
    errs = schema_errors(obj, stage_schema(stage))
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


# ---------------------------------------------------------------- 인덱스
def index_entry(r):
    fin = r.get("final", {})
    fc = fin.get("forecast", {})
    h5 = next((h for h in fc.get("horizons", []) if h.get("days") == 5), None)
    main5 = next((s for s in (h5 or {}).get("scenarios", []) if s.get("id") == (h5 or {}).get("main")), None)
    lv = {x["id"]: x for x in r.get("levels", [])}
    w = fin.get("watch", {})
    return {
        "report_id": r["report_id"], "market_date": r["market_date"], "summary": fin.get("summary"),
        "stance": fc.get("stance"), "confidence": fc.get("confidence"),
        "p_up": fc.get("next_day", {}).get("p_up"), "close": (r.get("snapshot") or {}).get("close"),
        "main_5d": {"id": main5["id"], "label": main5["label"], "p": main5["p"]} if main5 else None,
        "confirm": lv.get(w.get("confirm_level"), {}).get("price"),
        "warning": lv.get(w.get("warning_level"), {}).get("price"),
        "failed_rounds": [f"{x['round']}/{x['model']}" for x in r.get("rounds", []) if x.get("status") == "failed"],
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
