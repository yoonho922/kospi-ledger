# 작업 현황 (인수인계)

Claude 사용량이 떨어지거나 다른 AI(ChatGPT Codex 등)가 이어받을 때 이 파일부터 읽는다. 작업을 끝낼 때마다 "현재 상태"와 "다음 할 일"을 갱신한다.

## 프로젝트 한 줄 요약
매 거래일 장 마감 후 GPT·Claude·Gemini가 코스피를 예측한 과정을 위변조 없이 기록하고, 실제 결과로 채점해 웹사이트(https://yoonho922.github.io/kospi-ledger/)에 공개한다. 2027년 상반기까지 무료 운영.
다음 버전에서는 세 모델이 증권사 리서치센터처럼 직무를 나눠 일하는 "AI 회사"로 바꾸고, 3D 사무실·직원 캐릭터·성과 연봉 시스템을 붙인다(아래 "다음 버전 계획").

## 정보가 있는 곳 (어디가 최신인가)
| 곳 | 누가 읽고 쓰나 | 용도 |
|---|---|---|
| 구상 계획서 (사용자의 Claude 문서, 채팅 Claude가 단일본 관리) | 채팅 Claude | 정리된 최종 계획. 다른 AI는 직접 볼 수 없음 |
| ai-bridge 공유 기억 (사용자 노트북) | Claude, GPT | 결정·변경 소식. 변경 시 "코딩 변경 기록" 주제로 한 줄 |
| 이 HANDOFF.md | 모두 | 저장소 안의 요약본. 계획서가 바뀌면 같이 갱신 |

## 저장소
| 저장소 | 공개 | 내용 |
|---|---|---|
| yoonho922/kospi-report | 비공개 | 매일 AI 회의 프로그램(collect.py, pipeline.py, llm.py, prompts/, GitHub Actions). API 키는 Secrets |
| yoonho922/kospi-ledger | 공개 | 기록(data/reports, 수정 금지), 기록 양식·검사(schema/, tools/ledger.py), 채점(tools/score.py), 웹사이트(site/) |

## 역할 분담 (2026-12-14 사용자 지정)
| 담당 | 맡는 일 |
|---|---|
| 채팅 Claude (기획) | 기능·사용 흐름·우선순위, 성과·연봉 정책, 채점 규칙 기획, 계획서 단일본 관리, 사용자 설명 |
| GPT | 3D·이미지 디자인 전담(화면 시안, 캐릭터, 공간, 동작·에셋, 시각 검수), 채점 수식 검증, 독립 코드 리뷰 |
| Claude Code (사용자 컴퓨터) | **두 저장소의 모든 코드 반영**: 데이터 구조(스키마), 구현, 3D 연동, 자동화, 테스트, 버그 수정, 배포 |
| 사용자(윤호) | 정책·최종 디자인·PR 병합·배포 승인 |

진행 순서: 기능 명세(채팅 Claude) → 디자인·검증 기준(GPT) → 구현(Claude Code) → 분야별 검수 → 사용자 승인.

## 코딩 충돌 방지 규칙
- 저장소에 코드를 올리는 것은 Claude Code만 한다.
- GPT는 설계·계산식·검증·리뷰를 "어느 파일의 어디를 어떻게"라는 제안으로만 준다. 꼭 직접 올려야 하면 `gpt/` 브랜치 + PR로 남기고 사용자가 병합한다.
- 작업 전에 원격 최신 상태를 확인하고, 이미 바뀐 내용 위에 덮어쓰지 않는다. main 직접 push·강제 push 금지.
- `data/reports/`와 매일 생성되는 JSON은 자동 프로그램만 쓴다.
- 인증정보(API 키 등)는 저장소에 절대 넣지 않는다.

## 절대 규칙
- `data/reports/`의 기록은 생성 후 수정·삭제 금지(validate.yml이 감시)
- 월 비용 0원 유지. 유료 API·서비스는 사용자에게 먼저 묻기
- 화면·텔레그램 문구에 매수·매도 권유 금지, 면책 문구 유지
- 사용자는 코딩을 모른다. 설명은 쉬운 말로, 사용자가 할 일은 순서대로 따로 정리
- main에 직접 push하지 말고 브랜치 + PR로 올린다

## 하루 흐름 (현재 운영 중인 v1)
16:00 KST(월~금) kospi-report Actions → 데이터 수집 → 독립 예측 → 반박 → 수정 → 최종(Claude, 한도·인증 오류면 GPT 대행) → 검사·해시 → kospi-ledger에 기록 커밋 → 텔레그램 발송 → kospi-ledger site.yml이 채점 후 사이트 배포. 실패한 날도 status=failed 기록 1건을 남긴다.

## 다음 버전 계획 (확정 아님, 구현 전)
기본 구상은 GPT의 리서치센터 안. 모델끼리 토론해 합의하지 않고, 각자 맡은 단계의 결과물을 넘기며 틀린 단계는 그 담당이 다시 고친다.

| 센터 | 직원 (총 10명) | 핵심 질문 |
|---|---|---|
| Gemini 글로벌 리서치센터 (5) | 리서치 센터장, 해외 산업 리서처, 국내 리서처(공시·IR·DART), 데이터 검수원(원자료 이상 점검·수급 데이터 압축), 반증·감사 담당 | 무엇이 일어나고 있나 |
| Claude 투자전략센터 (2) | 대표 전략가(CEO, 최종 통합 리포트), 가설 전략가(2·3차 파급, 성립·폐기 조건) | 그게 무슨 뜻인가 |
| GPT 금융공학·리스크센터 (3) | 퀀트(밸류에이션·역산), 차트·수급 분석가(한투 데이터·기술적 분석·백테스트), 리스크 관리자(시나리오 확률·최대 손실) | 얼마의 가치·위험인가 |

- 데이터 수집·저장·채점 같은 반복 작업은 직원이 아니라 Claude Code가 만든 자동 프로그램이 한다.
- Gemini는 토큰이 가장 많이 드는 일을 맡는다. 구독(Antigravity CLI) 한도에 걸리면 무료 API 모델로 전환, 유료 API는 사용자 허락 시에만.
- 직무별 누적 지표로 성과를 매기고, 꾸준히 더 잘하는 모델에게 담당을 넘긴다(재배치 기준 기간·최소 표본은 채점 규칙과 함께 확정).
- 성과에 따라 가상 연봉·직급·캐릭터 외형이 오른다(배점 미정). 3D 사무실(Three.js, GitHub Pages)에서 직원이 실제 작업 기록에 따라 움직이고, 클릭하면 직책·하는 일·최근 예측·연봉·실수 기록을 보여 주며, 일이 끝나면 퇴근한다.

결정 대기(사용자):
1. 순수 차트 분석 원칙과 공시·해외 자료·밸류에이션 포함의 관계(제안: 차트 전망은 별도로 채점해 비교)
2. v1의 반박(토론) 단계를 직무 분담 + 재작업 구조로 교체할지
3. 개별 종목 적정가치 공개의 규제 위험(법률 확인 전 비공개 검토)
4. 세 센터 순차 처리 시간과 Gemini 구독 한도

## 현재 상태 (2026-12-14)
- 완료: kospi-ledger 기록 양식·검사, 웹사이트·채점·자동 배포(사이트 공개됨, 기록 1건: 2026-12-11-KOSPI)
- 완료: kospi-report PR #3(새 AI 회의 프로그램) 병합됨
- 병합 대기: kospi-report PR #4(feat/ledger-pipeline). 들어 있는 것: 기록 커밋 때 `tools/prices.py`로 종가 누적, 최종 단계 틀린 예측 원인 분류(`postmortem_of_prev`), AGENTS.md, CLAUDE.md 역할 분담, **GPT 대행**(Claude가 사용량 한도·인증 오류면 그 단계를 GPT가 실행)
- 병합 대기: kospi-ledger PR(feat/substitution). 기록 양식에 `substituted_by` 추가(아래 "서로 연결된 부분" 참고)
- 계획: 다음 버전(직무 분담 AI 회사) 구상 계획서 작성 중. 사이트·저장소 변경 없음
- **정지 중**: 사용자 요청으로 2026-12-14 kospi-report의 자동 실행("KOSPI 마감 보고서" 워크플로)을 비활성화함(코드는 그대로). 다시 켜기 전까지 매일 기록·텔레그램 없음. 재개는 사용자가 결정

## 다음 할 일
1. kospi-ledger PR(feat/substitution) 병합 → kospi-report PR #4 병합 → Actions 수동 실행(force)으로 시험 1회
2. (Claude Code) 채점·사이트에 `substituted_by` 반영: 대행 라운드를 원래 모델 성적에서 빼거나 따로 표시, 최종 대행일에 "최종: GPT 대행" 표시
3. 첫 기록이 사이트에 제대로 보이는지 확인(postmortem_of_prev, prices.json 반영 여부)
4. (사용자 + 채팅 Claude) 채점 규칙 확정: 가상 수익률 진입·청산 가격, 무효화 시 손절, 거래비용 반영 여부, 재배치 기준. 다음 버전 기록 시작 전에 고정
5. (사용자) 위 "결정 대기" 4개 결정
6. 출국(2027-01-12) 전: 직무 분담 회의 1차, 기록 파일·자동 채점, 사이트 원장 화면(2D). 3D 사무실은 미국 도착 후
7. 마케팅: 인스타그램 릴스 기획

## 서로 연결된 부분 (바꿀 때 주의)
- kospi-report의 pipeline.py가 `tools/score.py`의 `score_report(report, prices)`를 import해서 오답을 판정한다. 이 함수의 이름·인자·반환 형식(scores 목록의 model/round/item/status/hit)을 바꾸면 양쪽을 같이 고친다.
- `postmortem_of_prev` 필드는 tools/ledger.py가 검사하고 tools/score.py가 반복 횟수를 계산하며 site/가 오답노트로 보여준다.
- `rounds[].substituted_by`: 그 자리(model) 대신 실제로 실행한 모델(예: model "claude", substituted_by "gpt"). 없으면 model이 직접 실행.
  `final.substituted_by`: 최종을 대신 작성한 모델(author는 "claude" 그대로). index.json에는 `final_substituted_by`, `substituted_rounds`.
  지금 tools/score.py는 이 필드를 보지 않아 대행 라운드가 claude 성적으로 집계된다 → 맞춰야 함(다음 할 일 2).

## 검증 방법
- `python tests/test_ledger.py` (기록 검사기)
- `python tools/score.py .` (채점, data/outcomes·data/stats.json 생성)
- `python -m http.server 8000` 후 http://localhost:8000/site/ (사이트 확인)
