# 작업 현황 (인수인계)

Claude 사용량이 떨어지거나 다른 AI(ChatGPT Codex 등)가 이어받을 때 이 파일부터 읽는다. 작업을 끝낼 때마다 "현재 상태"와 "다음 할 일"을 갱신한다.

## 프로젝트 한 줄 요약
매 거래일 장 마감 후 Claude·GPT·Gemini가 코스피를 예측하고 서로 반박한 과정을 위변조 없이 기록하고, 실제 결과로 채점해 웹사이트(https://yoonho922.github.io/kospi-ledger/)에 공개한다. 2027년 상반기까지 무료 운영.

## 저장소
| 저장소 | 공개 | 내용 |
|---|---|---|
| yoonho922/kospi-report | 비공개 | 매일 AI 회의 프로그램(collect.py, pipeline.py, llm.py, prompts/, GitHub Actions). API 키는 Secrets |
| yoonho922/kospi-ledger | 공개 | 기록(data/reports, 수정 금지), 기록 양식·검사(schema/, tools/ledger.py), 채점(tools/score.py), 웹사이트(site/) |

## 역할 분담
- 매일 AI 회의 프로그램(kospi-report 전체), 기록 양식·검사 규칙(kospi-ledger의 schema/, tools/ledger.py, tests/) → **Claude Code**(사용자 컴퓨터)
- 웹사이트(site/), 채점(tools/score.py, tools/prices.py), 배포(.github/workflows/site.yml), 기획·설명 → **Claude 채팅 세션**
- 대신 맡는 AI도 같은 경계를 지킨다. 상대 영역을 바꿔야 하면 사용자에게 무엇을 왜 바꾸는지 먼저 알린다.

## 절대 규칙
- `data/reports/`의 기록은 생성 후 수정·삭제 금지(validate.yml이 감시)
- 월 비용 0원 유지. 유료 API·서비스는 사용자에게 먼저 묻기
- 화면·텔레그램 문구에 매수·매도 권유 금지, 면책 문구 유지
- 사용자는 코딩을 모른다. 설명은 쉬운 말로, 사용자가 할 일은 순서대로 따로 정리
- main에 직접 push하지 말고 브랜치 + PR로 올린다

## 하루 흐름
16:00 KST(월~금) kospi-report Actions → 데이터 수집 → 독립 예측 → 반박 → 수정 → 최종(Claude) → 검사·해시 → kospi-ledger에 기록 커밋 → 텔레그램 발송 → kospi-ledger site.yml이 채점 후 사이트 배포. 실패한 날도 status=failed 기록 1건을 남긴다.

## 현재 상태 (2026-12-13)
- 완료: kospi-ledger 기록 양식·검사, 웹사이트·채점·자동 배포(사이트 공개됨, 기록 0건)
- 진행 중: kospi-report PR #3(새 AI 회의 프로그램) 병합 대기. 병합 전에는 예전 프로그램이 돌아 사이트에 기록이 안 올라감
- 완료(PR #3에 포함): 기록 커밋 때 `tools/prices.py`로 종가 누적, 최종 단계에서 틀린 예측 원인 분류(`postmortem_of_prev`)
- 요청해 둠(Claude Code): Claude 사용량 한도로 단계가 실패하면 GPT로 대신 실행하는 대체 경로

## 다음 할 일
1. PR #3에 위 요청이 들어갔는지 확인 → 병합 → Actions 수동 실행(force)으로 시험 1회
2. 첫 기록이 사이트에 제대로 보이는지 확인(postmortem_of_prev, prices.json 반영 여부)
3. 마케팅: 인스타그램 릴스(AI들이 서로 반박하는 장면) 기획

## 서로 연결된 부분 (바꿀 때 주의)
- kospi-report의 pipeline.py가 `tools/score.py`의 `score_report(report, prices)`를 import해서 오답을 판정한다. 이 함수의 이름·인자·반환 형식(scores 목록의 model/round/item/status/hit)을 바꾸면 양쪽을 같이 고친다.
- `postmortem_of_prev` 필드는 tools/ledger.py가 검사하고 tools/score.py가 반복 횟수를 계산하며 site/가 오답노트로 보여준다.

## 검증 방법
- `python tests/test_ledger.py` (기록 검사기)
- `python tools/score.py .` (채점, data/outcomes·data/stats.json 생성)
- `python -m http.server 8000` 후 http://localhost:8000/site/ (사이트 확인)
