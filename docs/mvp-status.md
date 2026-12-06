# MVP 구현 상태

구현 상태는 이 문서 한 곳에만 적는다. 다른 문서는 이 문서를 링크한다.

기준일: 2026-12-06 (그날까지 main에 병합된 코드 기준)

## 구현됨
- 설정·실행: 터미널 숨김 자격 입력, 채널/폴더 연결, Bolt Socket Mode, 단일 프로세스 보호, 재시작 복구.
- 입력: 일반 채널과 Markdown 회의록 스레드 분리, 분석 요청·종료 키워드, 후속 요청 병합. 음성 녹음 파일(.mp3/.m4a/.wav, 25 MB)은 `OPENROUTER_AUDIO_MODEL`로 전사해 회의록 스레드로 저장.
- 후보: Who/What/Why 보완 질문, 상충 답변 선택 질문, 후보 정정(새 버전), 이월, 대상 없음 안내.
- 요구사항 충돌(UC-01·UC-03): 새 후보와 기존 요구사항 충돌 시 선택 질문, `@FastReqs 충돌 확인`으로 전체 확인, 고른 하나만 남기고 나머지 제외.
- 반영: Story/PRD 공동 승인, Spec/ADR 별도 승인, 수동 편집 감지 후 재승인, 작업 저널·롤백·재시작 판별.
- 모델: OpenRouter 무료 모델 JSON 출력, 일시 오류 재시도 1회, Retry-After 존중. `LLM_PROVIDER=gemini`로 Gemini API 무료 등급 사용(GeminiClient). 같은 음성 파일은 전사 결과를 다시 써서 Gemini 호출 한도를 쓰지 않는다. 시연 반복용 `reset-demo`(데모 표시 파일이 있는 폴더만, 백업 후 문서 초기본 복원, 연결·전사 캐시 유지, 봇 실행 중이면 거절). `LLM_PROVIDER=claude-cli`로 로그인된 Claude Code CLI 사용(ClaudeCliClient, 2026-12-06 sonnet으로 ①~④ 전체 시나리오 실제 호출 확인: 추출 3~5초, ③ 충돌 감지, ④ 충돌 없음). 2026-12-06 Gemini gemini-3.5-flash로 음성 전사(사람 목소리 포함 원문과 같음), 대시보드 추가·다크 모드 삭제·③ 충돌 감지를 실제 호출로 확인. 같은 날 OpenRouter 기본 무료 모델은 무료 제공이 끝나 404.
- 화면: 제안 카드에 제목·승인 범위·근거·코드 블록 전후 비교, 승인 녹색(primary)·거절 빨간색(danger) 버튼(충돌 선택 버튼은 기본색). 결정 후 카드는 버튼을 지우고 결과·처리자·시각을 남긴다.
- 데모 자료: 음성 녹음 대본과 맥 `say`로 만든 .m4a(`demo-fixtures/meeting-inputs/03-*`), 실시간 채팅 대본(`04-live-chat-script.md`).

## 저장 방식
SQLite `records(kind, id, data)` 테이블 하나에 논리 객체를 JSON으로 저장한다. 상세는 [data-schema](final/data-schema.md).

## 검증한 것
- 자동 검사: CI(GitHub Actions `.github/workflows/ci.yml`)가 main 푸시·PR마다(수동 실행 가능) Ubuntu Python 3.10·3.13, Windows Python 3.13에서 세 가지를 돌린다. 최신 결과와 테스트 수는 저장소 Actions 탭에서 본다(숫자는 바뀔 때마다 어긋나므로 이 문서에 적지 않는다).
  - 기능 테스트: `tests/test_mvp.py`(전체 흐름·충돌 선택), `tests/test_analyzer.py`(모델 호출·재시도·충돌 검사), `tests/test_units.py`(문서 함수·CRLF 문서·저장소·설정·SlackBot·후보 레코드).
  - 규칙 테스트: `tests/test_architecture.py`(CLAUDE.md 규칙 중 기계적으로 판정되는 것).
  - 코딩 표준 `ruff check`와 오프라인 모의 데모 `python -m fastreqs replay`(보완 → 공동 승인 → 제외 → Spec 별도 승인 → 충돌 선택 → 전체 충돌 확인).
- 실제 Slack 연결 데모: 2026-11-04 녹화([03-데모](03-데모/FastReqs_데모_2026-11-04.mp4)). 충돌 기능 추가 전 버전이다.

## 검증하지 않은 것
- 충돌 기능의 실제 Slack·무료 모델 동작(자동 테스트와 모의 데모만 통과).
- 음성 전사의 실제 OpenRouter 호출(잔액 $0.50 미만이라 402로 거절됨). 오디오 입력 모델 선택과 비용은 운영자 설정.
- 새 데모 시나리오를 실제 Slack에서 처음부터 끝까지 돌린 결과(분석 서비스 단위의 실제 호출만 확인).
- 카드 모양(버튼 색·날짜 표시)의 실제 Slack 화면. 블록 구성은 자동 테스트만 통과.
- 무료 모델의 품질·가용성·지연. Windows 네이티브 실행은 CI(windows-latest) 자동 검사만 있고 실제 노트북 실행은 확인하지 않았다.
- 모의 데모는 실제 연결 검증을 대체하지 않는다.
