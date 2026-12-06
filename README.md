# FastReqs MVP

Windows 노트북에서 실행하는 승인 기반 Slack 요구사항 관리 데모.
대화/.md 회의록 → Who/What/Why 보완 → 충돌 검사 → 후보별 Story/PRD 공동 승인 → Spec/ADR 별도 승인.
충돌하는 요구사항은 선택 질문으로 하나만 남긴다. `@FastReqs 충돌 확인`으로 문서 전체 충돌도 확인한다.

## Windows 시작

1. Python 3.10 이상을 설치한 노트북에 이 프로젝트/배포 zip을 풀고 `setup.cmd` 실행. 패키지 설치에는 인터넷 필요.
2. Slack 앱을 `slack-manifest.json`으로 생성. Socket Mode 활성화, App-Level Token의 `connections:write` 권한으로 **xapp** 토큰 생성.
3. 워크스페이스에 설치하고 OAuth의 **xoxb** Bot Token 확보. 대상 채널에서 `/invite @FastReqs`.
4. `demo.cmd` 실행: 새 `demo-documents` 폴더에 네 초기 Markdown 문서 복사. 이미 내용 있는 폴더는 덮어쓰지 않음.
5. `configure.cmd` 실행: 없는 Slack 키와 LLM 키(OpenRouter, 또는 `LLM_PROVIDER=gemini`이면 Gemini. `claude-cli`이면 키 없이 그 컴퓨터의 로그인된 `claude` CLI를 쓴다. claude-cli는 macOS에서만 확인했고 Windows는 미검증)를 숨김 입력하고, 채널 링크/ID와 **노트북의 demo-documents 절대 경로** 입력. 설정은 `.env`, 연결/작업은 `data/mvp.db` 저장.
6. `start.cmd` 실행. 실행 중인 노트북과 인터넷 연결이 필요. Ctrl+C 종료.

같은 봇은 한 컴퓨터에서만 실행한다. 데스크톱 프로세스 종료 후 노트북에서 실행한다. `.env`/`data`는 공유하지 않는다. 이전 초안의 fastreqs.db는 사용하지 않고 새 mvp.db를 사용한다.

## 실제 데모

시연 전 준비:
- 노트북 실행, 최초 설정, 봇 초대, 채널 문서 폴더 연결과 인증을 미리 점검한다. 초기 네 문서는 매번 같은 상태로 되돌린다(US-001 검색, US-002 다크 모드, US-003 CSV, 월간 보고서 없음).
- Slack 화면과 `user-stories.md`/`prd.md` 미리보기를 나란히 띄운다. 두 사람 대화가 보이도록 Slack 사용자(또는 계정) 두 개를 준비한다.
- 리허설은 하되 발표 채널에 승인 대기 후보가 남지 않게 한다. 토큰은 화면·문서에 보이지 않게 한다.
- 음성 입력: `.env`에 `OPENROUTER_AUDIO_MODEL`(오디오 입력 모델, 예: `google/gemini-3.1-flash-lite`)을 넣는다. 비어 있으면 음성 파일을 거절한다. 녹음 파일은 맥에서 `python -m scripts.make_demo_audio`로 대본(`demo-fixtures/meeting-inputs/03-dashboard-meeting.md`)에서 다시 만들 수 있다.
- 미리 반영한 결과를 실시간 처리라고 소개하지 않는다. 실제 연결이 실패하면 실패를 밝힌다.

시연 순서(기준 문서: US-001 검색, US-002 다크 모드, US-003 CSV):
1. 추가(음성 → 회의록 → 요구사항): `demo-fixtures/meeting-inputs/03-dashboard-meeting.m4a`(Gemini 전사면 mp3로 바꾼 파일)를 Slack에 업로드 → 봇이 전사한 회의록을 스레드에 보인다 → 그 **스레드**에서 `@FastReqs 분석해줘` → US-004 업무 진행률 대시보드 Story/PRD 카드를 [승인](녹색). 노트북의 `demo-documents` 파일 변경 확인.
2. 삭제(실시간 채팅): `04-live-chat-script.md`의 ② 대사를 두 사람이 입력 → `수고하셨습니다`로 분석 → US-002 다크 모드 삭제 카드 승인 → Spec 삭제는 별도 카드로 승인.
3. 충돌(실시간 채팅): 같은 파일 ③ 대사 입력 → 새 요구(화면 없이 Slack 주간 요약)가 US-004와 충돌하면 승인 카드 대신 "기존 US-004 유지 / 새 요구사항 채택" 선택 카드가 뜬다. 하나를 고르면 바로 반영된다.
4. 마무리: 채널에서 `@FastReqs 충돌 확인` → 문서 전체에 충돌이 없음을 확인.
- 승인·거절·선택한 카드는 버튼이 사라지고 결과·처리자·시각이 카드 아래에 남는다.
- 무관한 ADR/제품 배경은 유지된다. 일반 채널 재분석은 파일 미결을 섞지 않는다.
- 기술 변경이 미결/거절이면 기존 문서를 유지하고 봇 제안/`status`에 **갱신 검토 필요** 표시. 승인하지 않은 상태 표시만으로 문서를 수정하지 않는다.
- ③은 모델이 새 요구를 US-004의 수정·삭제로 볼 수도 있으므로 실제 모델로 리허설해 선택 카드가 뜨는지 확인한다.

## 점검/모의 데모

```powershell
.venv\Scripts\python.exe -m fastreqs doctor
.venv\Scripts\python.exe -m fastreqs status
.venv\Scripts\python.exe -m fastreqs replay
```

시연을 같은 대본으로 다시 하려면 봇을 멈추고 `python -m fastreqs reset-demo`를 실행한다. `init-demo`로 만든 폴더(표시 파일 `.fastreqs-demo`가 있는 폴더)만 초기화하고, 덮어쓰기 전 문서는 `data/reset-backups/`에 백업한다. 봇이 실행 중이면 거절한다. 연결된 문서 폴더를 `demo-fixtures/team-search` 초기본(US-001~003)으로 덮어쓰고, 채널 연결과 음성 전사 캐시만 남긴 채 작업 상태(후보·대화·예약 ID)를 비운다. 그래서 다시 US-004부터 시작한다. 맥에서는 `scripts/demo-reset.sh`가 봇 정지 → 초기화 → 봇 재시작을 한 번에 한다.

`doctor`는 키 존재/파일만 검사하며 모델을 호출하지 않는다. `replay.cmd`는 **미리 정한 모델 응답을 쓰는 오프라인 모의 데모**다. Slack/무료 모델 실증이 아니다. 임시 파일만 사용한다.

## 문서와 복구

Markdown 네 파일이 기준이다. 샘플 템플릿의 기본 섹션/US/ADR ID를 유지한다. 후보 승인 전 수동 파일 변경 시 새 미리보기 재승인. Story/PRD 둘 다 저장되어야 성공이다.
저장 저널에 원본/제안/처리자를 보관한다. 부분 실패는 복구 시도, 외부 편집 등으로 복구 불가하면 파일명/복구 필요를 알린다. `status`로 작업 상태를 확인한다. 운영 DB에서 문서 전체 재출력 기능은 제공하지 않는다.

## 현재 검증 범위

구현·검증 상태는 [docs/mvp-status.md](docs/mvp-status.md) 한 곳에 적는다. 무료 모델 자동 유료 전환 없음.
첨부 다운로드는 토큰 유출 방지를 위해 다른 호스트/리다이렉트를 따라가지 않는다. Slack 파일 전달이 리다이렉트를 요구하면 명시적으로 다운로드 실패가 표시되며 리허설에서 확인한다.

설계: [docs/02-설계/design.md](docs/02-설계/design.md)(클래스·시퀀스), [docs/final/prd.md](docs/final/prd.md)(범위). 리팩토링 결과: [docs/04-리팩토링/리팩토링보고서.md](docs/04-리팩토링/리팩토링보고서.md).
개발 테스트: `python -m unittest discover -s tests -v`. 코딩 표준 검사: `ruff check fastreqs scripts tests`.
SDK 연결은 [Slack Bolt 이벤트](https://docs.slack.dev/tools/bolt-python/concepts/event-listening/)·[버튼 ack](https://docs.slack.dev/tools/bolt-python/concepts/actions/), 모델 출력은 [OpenRouter Structured Outputs](https://openrouter.ai/docs/guides/features/structured-outputs)를 따른다.
