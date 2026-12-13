# 작업 규칙

- 월 비용 0원 유지. 유료 서비스나 API가 필요하면 구현 전에 먼저 물어볼 것
- 개발 환경은 Windows PowerShell. 명령어는 PowerShell 기준으로 제시
- 한 단계씩 구현하고, 단계마다 실행·검증 방법을 제시
- `data/reports/` 파일은 생성 후 절대 수정·삭제하지 않음(.github/workflows/validate.yml이 감시)
- 화면 문구에 매수·매도 권유 표현 금지, 면책 문구 유지
- UI는 SPEC.md "디자인 원칙: 최대한 심플하게"를 따름
- 스키마를 바꾸면 tests/test_ledger.py가 계속 통과해야 함
- 최종 검증이 실패한 날도 `status: "failed"` 기록 1건을 남김(빈 날 금지). 채점·화면은 이를 "기록 실패"로 집계
- 확률은 기록에서 0~1(모델 출력은 정수 %, 기간별 합 100 → %/100으로 저장)
- main에 직접 push하지 말고 브랜치 + PR로 올림

## 역할 분담 (2026-12-14 사용자 지정, 자세한 내용은 HANDOFF.md)
- **Claude Code**: 두 저장소의 모든 코드 반영. AI 회의 프로그램(kospi-report), 기록 양식·검증(`schema/`, `tools/ledger.py`, `tests/`), 웹사이트(`site/`), 채점(`tools/score.py`, `tools/prices.py`), 배포(`.github/workflows/`), 3D 연동, 테스트, 버그 수정
- **채팅 Claude**: 기능·사용 흐름·우선순위, 성과·연봉 정책, 채점 규칙 기획, 계획서 관리. 저장소에 직접 올리지 않고 명세를 Claude Code에 넘긴다
- **GPT**: 3D·이미지 디자인, 채점 수식 검증, 독립 리뷰. 제안만 하고 직접 커밋하지 않는다(불가피하면 `gpt/` 브랜치 + PR)
- **사용자**: 정책·최종 디자인·병합·배포 승인
- 다른 담당의 결정(디자인 시안, 정책)을 바꿔야 하면 무엇을 왜 바꾸는지 사용자에게 먼저 알린다.
- 기록 양식(스키마)을 바꾸면 바뀐 필드 이름과 의미를 사용자에게 꼭 알린다(웹사이트·채점을 맞춰야 함).
- 작업 전에 `HANDOFF.md`를 읽고, 작업을 마치면 "현재 상태"·"다음 할 일"을 갱신한다.

## 검증
- `python tests/test_ledger.py`
- `python tools/ledger.py validate data/reports/<파일>.json`
- 해시: hash 필드를 뺀 JSON을 `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)` → UTF-8 → SHA-256. `python tools/ledger.py hash <파일>`

## 웹사이트·채점 (site/, tools/score.py, tools/prices.py, .github/workflows/site.yml)
- `site/`는 빌드 없는 정적 사이트. `data/index.json`, `data/stats.json`, `data/reports/*.json`, `data/outcomes/*.json`을 읽기만 함
- 채점은 `python tools/score.py .` → `data/outcomes/`, `data/stats.json`을 매번 처음부터 다시 계산(예측 원본은 읽기만)
- 종가 누적: kospi-report 워크플로가 기록 커밋 때 `python ledger/tools/prices.py data.json ledger`를 실행하고 `data/prices.json`을 함께 커밋하면 KOSPI200 가상 수익률·종목 채점까지 계산됨(없으면 기록의 KOSPI 종가만 사용)
- main에 기록이 push되면 site.yml이 채점 → GitHub Pages 배포
- 내 컴퓨터에서 보기: `python -m http.server 8000` 후 http://localhost:8000/site/
