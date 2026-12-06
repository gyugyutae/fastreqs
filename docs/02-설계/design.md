# FastReqs 통합 설계 (UC-01·02·03)

이 문서가 FastReqs 설계의 기준이다. 클래스 이름, 오퍼레이션 이름, 시퀀스·상태기계 다이어그램은 여기 내용을 따른다.
이전 설계 파일은 이 문서로 합치고 지웠으며 git 기록에서 꺼낼 수 있다. UC_design.pptx·클래스목록_시퀀스.pptx·클래스 다이어그램 hwp는 545be8c에서 올라온 뒤 바뀌지 않았고 5e4a425에서 지웠다(마지막 판 `5e4a425^`, 2e049c8과 같은 내용). UC-01 시퀀스 가이드·클래스 목록은 처음 판 2e049c8, 마지막 판 `1f99ed8^`(= 3902809)이다. 이전 자료(중간발표·품질 시나리오 pptx, `FastReqs_UI설계(이전).pdf` 포함)와 달라진 점과 이유는 [10절](#10-이전-활동과-차이)에 모았다. 다르면 이 문서를 따른다.
다이어그램 그림 파일(`FastReqs_클래스다이어그램.png`, `FastReqs_시퀀스_UC-0*.png`, `FastReqs_시퀀스_S-1.png`, `FastReqs_시퀀스_S-2.png`, `FastReqs_유스케이스다이어그램.png`, `FastReqs_컨텍스트다이어그램.png`, `FastReqs_상태기계다이어그램.png`)은 아래 Mermaid 원본을 렌더링한 것이다.

## 1. 이름 규칙

| 대상 | 규칙 | 예 |
|---|---|---|
| 설계 클래스 | 영문 PascalCase | `RequirementController` |
| 설계 오퍼레이션 | 영문 camelCase, 동사로 시작 | `collectChat(channelId, content)` |
| 기본값이 있는 인자 | `인자=없음`. 생략하면 기본 동작 | `checkConflicts(existing, candidate=없음)` |
| 코드 클래스 | 설계 클래스 이름 그대로 | `controller.RequirementController` |
| 코드 메서드 | 설계 오퍼레이션을 snake_case로 그대로 옮김 | `collect_chat()` |
| 사용자에게 보이는 문구 | 한국어 | "요구사항 충돌이 없습니다." |
| 시퀀스 객체 헤더 | `objectName:ClassName` | `controller:RequirementController` |
| 액터 | 유스케이스·시퀀스·컨텍스트 다이어그램에서 같은 이름 | `채널 참여자`, `운영자` |

- 액터가 보내는 메시지는 받는 객체의 메서드 이름으로 쓴다: `sendChat`, `approve`, `reject`, `select`.
- 구현 용어(스킬, 명령어 이름 등)를 오퍼레이션 이름에 쓰지 않는다. 이전의 `runConflictSkill()`은 `sendChat("@FastReqs 충돌 확인")`으로 바꿨다.
- 같은 일을 하는 오퍼레이션은 한 클래스에만 둔다. 화면 표시(`showRemoved` 등)는 `SlackBot`에만, 충돌 검사는 `RequirementAnalysisService.checkConflicts`에만, 문서 저장은 `RequirementDocumentRepository.save`에만 있다.

## 2. 용어

| 용어 | 뜻 | 처리 |
|---|---|---|
| 충돌(Conflict) | 두 요구사항을 동시에 만족할 수 없음. 새 후보와 기존 요구사항 사이(UC-01) 또는 기존 요구사항끼리(UC-03) | 선택 질문. 사용자가 고른 하나만 남기고 나머지는 문서에서 제외 |
| 상충 답변 | 보완 질문에 대한 사용자 답변끼리 서로 다름 | 보완 질문(선택형)으로 다시 묻고 승인을 보류 |
| 요구사항 없음 | 수정·삭제 대상 Story가 문서에 없음 | `showNotFound`로 알리고 그 후보는 만들지 않음 |

## 3. 클래스 목록

| 클래스 | 스테레오타입 | 책임 | 오퍼레이션 | 코드 |
|---|---|---|---|---|
| SlackBot | View | Slack 입력을 컨트롤러에 넘기고, 제안·질문·결과를 표시하는 유일한 화면 | sendChat(channelId, content), approve(candidateId), reject(candidateId), select(conflictId, keepId), proposeChange(candidate), askQuestion(candidate), askConflictChoice(candidate), showAdded(candidate), showRemoved(requirementId), showNotFound(requirementId), showNoConflict(), showError(message), notify(text), retry(sourceId) | `slack_bot.py::SlackBot` |
| RequirementController | Controller | 수집 → 분석 → 충돌 검사 → 제안 → 결정 → 저장 순서를 조정 | collectChat(channelId, content), startAnalysis(sourceId, correction=없음), onApproved(candidateId, userId), onRejected(candidateId, userId), onSelected(conflictId, keepId, userId), checkAllConflicts(channelId), retryAnalysis(channelId, sourceId), resumeOpenCandidates(), recoverPendingOperations() | `controller.py::RequirementController` |
| ChatCollector | Controller 부품 | 대화 저장, 회의록 파일 검사(음성 파일은 분석 서비스로 전사), 시작 조건 판별 | collect(event) | `chat_collector.py::ChatCollector` |
| AnalysisRunner | Controller 부품 | 입력 경로별 분석 실행, 후보 생성, 전체 충돌 확인 | start(sourceId, correction=없음), checkAllConflicts(channelId), retry(channelId, sourceId) | `analysis_runner.py::AnalysisRunner` |
| ApprovalProcessor | Controller 부품 | 승인·거절·충돌 선택 검증, 저장, 재시작 복구 | approve(decision), reject(decision), select(decision, keepId), recover() | `approval_processor.py::ApprovalProcessor` |
| RequirementAnalysisService | Model | 새 대화에서 후보 추출, 요구사항 충돌 검사(유일한 위치), 음성 회의록 전사 | extractRequirements(newChat, clarification=없음): List~Candidate~, checkConflicts(existing, candidate=없음): List~Conflict~, transcribeMeeting(audio, audioFormat) | `analysis_service.py::RequirementAnalysisService` |
| LlmClient | Model(인터페이스) | 외부 LLM 호출 창구. 재시도 1회, Retry-After 존중 | complete(systemPrompt, content, schema), transcribe(instruction, audio, audioFormat) | `ports.py::LlmClient`, `llm_client.py::OpenRouterClient`, `llm_client.py::GeminiClient`, `llm_client.py::ClaudeCliClient` |
| RequirementDocumentRepository | Model | 채널에 연결된 문서 읽기, 존재 확인, 승인된 변경 저장(추가·수정·삭제 공통) | findRequirements(channelId), exists(channelId, requirementId), save(channelId, change) | `document_repository.py::RequirementDocumentRepository` |
| RequirementDocument | Model | Markdown 문서 구조. 섹션 파싱, 변경 패치, 전후 비교 | parseSections(text), buildPatch(candidate), renderDiff(patch) | `documents.py` |
| Candidate | Model | 승인을 기다리는 변경 후보(후보ID, 내용, 상태, 버전). 상태 전이는 [9절](#9-상태기계-다이어그램) | - | `records.py::CandidateRecord`, `models.py::Candidate` |
| Requirement | Model | 문서의 요구사항 하나(US ID, 제목, Who/What/Why, 인수조건). US ID는 Story 필드가 아니라 문서 섹션 키 | - | `models.py::Story` |
| Conflict | Model | 동시에 만족할 수 없는 요구사항 묶음과 이유 | - | `models.py::Conflict` |

- ChatCollector·AnalysisRunner·ApprovalProcessor는 구현 수준의 분해다(CLAUDE.md 6절 ② 큰 클래스). 각 부품 연산은 컨트롤러 연산을 그대로 위임받는다(collectChat → collect, startAnalysis → start, onApproved → approve 등). 시퀀스에서는 컨트롤러와 부품을 `controller` 한 라이프라인으로 그린다.
- 다이어그램과 CRC에서 뺀 코드: `store.py::StateStore`(대화·후보·작업 저널을 SQLite에 두는 영속성 구현이라 도메인 책임이 없다), `controller_context.py::ControllerContext`(세 부품이 함께 쓰는 참조와 채널 잠금 묶음). 둘은 [code-architecture](../final/code-architecture.md) 책임 표에 있다.

클래스는 시퀀스에서 이렇게 도출했다.
1. 시스템 내부 라이프라인에서 클래스 후보를 찾는다. 외부 액터인 사용자는 제외한다.
2. 각 객체가 받는 호출 메시지를 그 클래스의 오퍼레이션으로 둔다. 보내는 메시지는 다른 클래스에 대한 의존성이다.
3. 반환 메시지는 결과 데이터다. '저장 성공', '충돌 결과'를 메서드로 만들지 않는다.
4. 작업 사이에 기억해야 하는 정보를 속성 후보로 둔다. 매개변수가 모두 속성이 되지는 않는다.
5. 클래스별 책임을 한 문장으로 쓰고, 메시지와 책임이 맞는지 확인한다.

이전 설계의 클래스·오퍼레이션 이름(한국어 이름 포함)과 지금 이름의 대응은 [10절](#10-이전-활동과-차이)에 있다.

### CRC 카드

협력자는 코드에서 실제로 부르는 대상이다. 클래스 다이어그램(4절)의 연관·의존 화살표와 같다.

| 클래스 | 책임 | 협력자 |
|---|---|---|
| SlackBot | Slack 메시지·버튼을 컨트롤러 연산으로 넘기고, 제안·질문·결과를 보인다. 카드의 변경 전후 미리보기와 충돌 Story 내용은 문서 구조에서 만든다 | RequirementController, RequirementDocument |
| RequirementController | 유스케이스 순서를 조정하고 일을 부품에 넘긴다. 재시작 때 열린 후보를 다시 보인다 | ChatCollector, AnalysisRunner, ApprovalProcessor, SlackBot. 부품을 통해 RequirementAnalysisService, RequirementDocumentRepository |
| ChatCollector | 메시지·회의록을 입력 경로에 저장하고 시작 조건이면 분석·전체 충돌 확인을 시작한다. 음성 파일은 전사를 맡기고 결과를 안내한다 | RequirementAnalysisService(전사), SlackBot(안내), RequirementController(startAnalysis·checkAllConflicts 시작) |
| AnalysisRunner | 입력 경로마다 분석을 하나씩 실행해 후보를 만들고(충돌 검사 요청 포함), 전체 충돌을 확인한다 | RequirementAnalysisService, RequirementDocumentRepository, RequirementDocument(승인 패치 미리 만들기), SlackBot |
| ApprovalProcessor | 승인·거절·충돌 선택을 검증하고 작업 저널을 남겨 저장하고, 재시작 때 끝나지 않은 저장을 판별한다 | RequirementDocumentRepository, RequirementDocument(충돌 해소·기술 문서 패치), SlackBot, AnalysisRunner(문서가 바뀐 Story 후보 다시 만들기) |
| RequirementAnalysisService | LLM으로 후보를 추출·검증하고, 요구사항 충돌을 검사하고(유일한 위치), 음성을 회의록으로 옮긴다 | LlmClient, RequirementDocument(Story 섹션 파싱), Candidate·Conflict(검증해 돌려줌) |
| LlmClient | 외부 LLM에 구조화 JSON 완성과 음성 전사를 요청한다(재시도 1회) | - (외부 OpenRouter 또는 Gemini API) |
| RequirementDocumentRepository | 채널 폴더의 네 문서를 읽고, 존재를 확인하고, 승인된 패치를 저장·롤백한다 | RequirementDocument |
| RequirementDocument | Markdown 섹션 파싱, 부분 패치, 전후 미리보기 | Requirement |
| Candidate | 승인 전 변경 내용과 상태·버전을 기억한다 | Requirement |
| Requirement | 문서의 Story 하나(Who/What/Why·인수조건) | - |
| Conflict | 충돌한 Story ID와 이유 | Requirement |

### 연산 근거

모든 오퍼레이션은 시퀀스 다이어그램(5절) 또는 아래 근거 문서에 나온다. 상태기계(9절)의 전이 이벤트도 이 표의 연산이다.

| 연산 | 나오는 곳 |
|---|---|
| SlackBot.sendChat, approve, reject, select, proposeChange, askConflictChoice, showAdded, showRemoved | UC-01·UC-02·UC-03 |
| SlackBot.askQuestion | S-2 |
| SlackBot.notify | UC-03, S-1 |
| SlackBot.showNotFound | UC-02 4A(수정 대상이 없을 때도 같다) |
| SlackBot.showNoConflict | UC-03 2A |
| SlackBot.showError(message), retry(sourceId) | 분석 실패 안내와 [다시 분석] 버튼. [flow](../final/flow.md) 6절, [spec](../final/spec.md) FR-US-010 |
| RequirementController.collectChat, startAnalysis, onApproved, onRejected, onSelected, checkAllConflicts | UC-01·UC-02·UC-03, S-1·S-2 |
| RequirementController.retryAnalysis(channelId, sourceId) | retry 버튼을 받아 같은 입력 경로의 분석을 다시 시작. flow 6절, spec FR-US-010 |
| RequirementController.resumeOpenCandidates() | 재시작 때 활성 후보(pending·clarifying·conflicted)를 상태에 맞는 화면으로 다시 보인다. 상태는 바꾸지 않는다. flow 1절, spec FR-US-009 |
| RequirementController.recoverPendingOperations() | 재시작 때 끝나지 않은 저장 작업을 실제 파일과 작업 저널로 판별한다. 9절(applying·apply_failed 전이), spec FR-US-009, [data-schema](../final/data-schema.md) "복구 저장" |
| ChatCollector.collect, AnalysisRunner.start·checkAllConflicts·retry, ApprovalProcessor.approve·reject·select·recover | 부품 연산. 위 컨트롤러 연산이 위임한다([리팩토링 보고서 대응표](../04-리팩토링/리팩토링보고서.md#6-설계-모듈과-코드-대응표)) |
| RequirementAnalysisService.extractRequirements, checkConflicts, LlmClient.complete | UC-01·UC-02·UC-03, S-2 |
| RequirementAnalysisService.transcribeMeeting, LlmClient.transcribe | S-1 |
| RequirementDocumentRepository.findRequirements, exists, save | UC-01·UC-02·UC-03, S-2 |
| RequirementDocument.parseSections(text) | Story 섹션을 ID별로 나눈다. exists, checkConflicts의 Story ID 검증, onSelected의 충돌 Story 존재 확인(없으면 stale)이 쓴다. data-schema "문서 계약" |
| RequirementDocument.buildPatch(candidate) | 후보를 만들 때(startAnalysis) 승인하면 저장할 부분 패치를 미리 만든다. Spec/ADR 후보도 같은 함수(`build_patch`)로, 충돌 해소(onSelected)는 같은 연산의 변형인 `build_resolution_patch`로 만든다(대응표). spec FR-US-006·FR-US-011 |
| RequirementDocument.renderDiff(patch) | proposeChange 카드의 변경 전후 미리보기. spec FR-US-005 |

## 4. 클래스 다이어그램

```mermaid
classDiagram
    direction LR
    class SlackBot {
        <<View>>
        +sendChat(channelId, content)
        +approve(candidateId)
        +reject(candidateId)
        +select(conflictId, keepId)
        +proposeChange(candidate)
        +askQuestion(candidate)
        +askConflictChoice(candidate)
        +showAdded(candidate)
        +showRemoved(requirementId)
        +showNotFound(requirementId)
        +showNoConflict()
        +showError(message)
        +notify(text)
        +retry(sourceId)
    }
    class RequirementController {
        <<Controller>>
        +collectChat(channelId, content)
        +startAnalysis(sourceId, correction=없음)
        +onApproved(candidateId, userId)
        +onRejected(candidateId, userId)
        +onSelected(conflictId, keepId, userId)
        +checkAllConflicts(channelId)
        +retryAnalysis(channelId, sourceId)
        +resumeOpenCandidates()
        +recoverPendingOperations()
    }
    class ChatCollector {
        +collect(event)
    }
    class AnalysisRunner {
        +start(sourceId, correction=없음)
        +checkAllConflicts(channelId)
        +retry(channelId, sourceId)
    }
    class ApprovalProcessor {
        +approve(decision)
        +reject(decision)
        +select(decision, keepId)
        +recover()
    }
    class RequirementAnalysisService {
        <<Model>>
        +extractRequirements(newChat, clarification=없음) List~Candidate~
        +checkConflicts(existing, candidate=없음) List~Conflict~
        +transcribeMeeting(audio, audioFormat)
    }
    class LlmClient {
        <<interface>>
        +complete(systemPrompt, content, schema)
        +transcribe(instruction, audio, audioFormat)
    }
    class OpenRouterClient
    class GeminiClient
    class ClaudeCliClient
    class RequirementDocumentRepository {
        <<Model>>
        +findRequirements(channelId)
        +exists(channelId, requirementId)
        +save(channelId, change)
    }
    class RequirementDocument {
        <<Model>>
        +parseSections(text)
        +buildPatch(candidate)
        +renderDiff(patch)
    }
    class Candidate {
        <<Model>>
        candidateId
        content
        status
        version
    }
    class Requirement {
        <<Model>>
        storyId
        title
        who
        what
        why
        acceptance
    }
    class Conflict {
        <<Model>>
        requirementIds
        reason
    }
    note for Candidate "status 전이는 9절 상태기계 다이어그램"

    SlackBot --> RequirementController : 입력 전달
    SlackBot ..> RequirementDocument : 미리보기·충돌 Story 표시
    RequirementController ..> SlackBot : 표시 요청
    RequirementController *-- ChatCollector
    RequirementController *-- AnalysisRunner
    RequirementController *-- ApprovalProcessor
    RequirementController ..> RequirementAnalysisService : 부품을 통해 사용
    RequirementController ..> RequirementDocumentRepository : 부품을 통해 사용
    ChatCollector ..> RequirementController : 분석·전체 확인 시작
    ChatCollector --> RequirementAnalysisService : 음성 전사
    ChatCollector ..> SlackBot : 표시 요청
    AnalysisRunner --> RequirementAnalysisService
    AnalysisRunner --> RequirementDocumentRepository
    AnalysisRunner ..> RequirementDocument : 승인 패치 미리 만들기
    AnalysisRunner ..> SlackBot : 표시 요청
    ApprovalProcessor --> RequirementDocumentRepository
    ApprovalProcessor ..> RequirementDocument : 충돌 해소 패치
    ApprovalProcessor ..> SlackBot : 표시 요청
    ApprovalProcessor ..> AnalysisRunner : Story 후보 다시 만들기
    RequirementAnalysisService --> LlmClient
    RequirementAnalysisService ..> RequirementDocument : 섹션 파싱
    OpenRouterClient ..|> LlmClient
    OpenRouterClient <|-- GeminiClient
    ClaudeCliClient ..|> LlmClient
    ClaudeCliClient ..> GeminiClient : 음성 전사 위임
    RequirementDocumentRepository --> RequirementDocument
    RequirementDocument "1" o-- "0..*" Requirement : 담음
    RequirementAnalysisService ..> Candidate : 추출
    RequirementAnalysisService ..> Conflict : 반환
    Conflict "1" --> "1..2" Requirement : 충돌 묶음
    Candidate ..> Requirement : 승인 시 저장
```

컨트롤러 계층(컨트롤러와 세 부품)은 화면과 분석 서비스를 `ports.py`의 인터페이스(`RequirementView`, `RequirementAnalyzer`)로만 안다. 구체 클래스는 `slack_bot.build_controller()`에서 조립한다(의존관계 역전). 부품 → SlackBot 화살표는 이 인터페이스를 통한 표시 요청이다.

## 5. 시퀀스 다이어그램

작성 규칙(UC 시퀀스와 보조 시퀀스 공통, 다이어그램을 고칠 때도 지킨다):
- 객체 헤더는 `objectName:ClassName`, 시스템 밖 사용자는 actor `채널 참여자`(7절 유스케이스와 같은 이름). 왼쪽부터 사용자 → SlackBot → Controller → Model 순.
- 호출은 실선 `오퍼레이션(인자)`, 반환은 점선 결과 이름(한국어). 반환은 메서드로 만들지 않는다. 호출 메시지는 받는 라이프라인 클래스의 오퍼레이션이어야 한다(액터가 보내는 메시지와 자기 호출 포함, `tests/test_architecture.py`가 검사).
- 분기는 alt. 결정이 들어가는 흐름은 바깥 alt(충돌 있음/없음, 대상 있음/없음) 안에 안쪽 alt(승인/거절, 기존/새 요구사항 선택)를 둔다.
- 활성 막대는 실행 중인 구간만. 사용자 승인을 기다리는 동안에는 시스템 활성 막대를 그리지 않고, 무응답은 "승인 전에는 문서가 바뀌지 않는다" 주석으로 표시한다.
- loop/par는 쓰지 않는다. 반복 수집과 시작 조건은 주석으로 줄인다. 객체 소멸(X)은 없다.
- `controller`는 RequirementController와 그 부품(ChatCollector·AnalysisRunner·ApprovalProcessor)을 한 라이프라인으로 그린다. 부품 안의 호출은 그리지 않는다.
- 기본값이 있는 인자(1절의 `인자=없음`)는 생략할 수 있다. `startAnalysis(sourceId)`는 correction 없음(일반 분석), `extractRequirements(newChat)`는 clarification 없음(보완·정정이 아님), `checkConflicts(existing)`는 candidate 없음(기존 요구사항끼리 전체 검사).
- 분석 서비스가 부르는 LLM 호출(`complete`, `transcribe`)은 `llmClient:LlmClient` 라이프라인으로 그린다.
- 한 그림은 후보 하나의 처리만 그린다. 각 UC의 "생략"에 적은 흐름 중 시연에서 보이는 회의록 업로드(PRD 데모 ①)와 보완 질문(모의 데모 `replay`)은 보조 시퀀스 S-1·S-2로 그리고, 나머지(Spec/ADR 후속 승인, 실패·복구 등)는 flow.md·spec.md와 9절 상태기계에서 다룬다.

### UC-01 요구사항 추가

- 사전 조건: 채널 참여자가 Slack에 로그인해 있다. 운영자가 봇을 채널에 초대(Slack `/invite`)하고 채널과 문서 폴더를 연결해 두었다(시스템 밖 준비, 8절 컨텍스트).
- 기본 흐름(주어는 채널 참여자 또는 시스템):
	1. 채널 참여자가 Slack 채널에서 요구사항을 이야기하고, 종료 키워드(예: "수고하셨습니다")나 `@FastReqs 분석해줘`를 보낸다.
	2. 시스템이 새 대화를 모아 분석을 시작한다.
	3. 시스템이 연결된 요구사항 문서를 조회한다.
	4. 시스템이 대화에서 요구사항 후보(Who/What/Why·인수조건)를 추출한다.
	5. 시스템이 후보가 기존 요구사항과 충돌하는지 검사한다.
	6. 시스템이 반영될 문서, Who/What/Why·인수조건, 근거를 담은 승인 카드를 보인다.
	7. 채널 참여자가 [승인]을 누른다.
	8. 시스템이 user-stories.md와 prd.md에 함께 저장한다.
	9. 시스템이 반영 완료를 알린다.
- 수정(action=update)도 이 흐름이다. 추가와 달리 대상 Story가 있어야 하고, 없으면 UC-02 4A처럼 `showNotFound`로 알린다.
- 문서 조회를 추출보다 먼저 한다. 추출할 때 기존 Story ID와 내용이 있어야 수정·삭제 대상과 중복을 판단할 수 있기 때문이다.
- 충돌 검사는 제안·승인보다 먼저 한다. 중간발표·UI 설계에서는 승인 후 충돌을 검사했지만, 충돌한 후보를 승인 카드로 내보내지 않도록 순서를 바꿨다(10절).
- 5A 충돌 있음: 시스템이 승인 카드 대신 선택 질문을 보이고, 채널 참여자가 하나를 고른다. 채널 참여자가 기존 요구사항을 고르면 시스템은 새 후보를 반영하지 않는다. 새 요구사항을 고르면 시스템은 새 후보를 반영하고 충돌한 기존 요구사항을 제외한다.
- 7A 거절: 채널 참여자가 [거절]을 누르면 시스템은 문서를 바꾸지 않고 끝낸다. 7B 무응답: 채널 참여자가 응답하지 않으면 후보는 승인 대기로 남고 시스템은 문서를 바꾸지 않는다.
- 생략: 보완 질문(Who/What/Why, S-2), 회의록 업로드(음성 파일 전사 포함, S-1), Spec/ADR 후속 승인(flow.md 5절), 저장 실패·재시작 복구(9절 상태기계, flow.md 4절).

```mermaid
sequenceDiagram
    actor user as 채널 참여자
    participant bot as slackBot:SlackBot
    participant ctl as controller:RequirementController
    participant svc as analysisService:RequirementAnalysisService
    participant llm as llmClient:LlmClient
    participant repo as repository:RequirementDocumentRepository

    user->>+bot: sendChat(channelId, content)
    bot->>+ctl: collectChat(channelId, content)
    deactivate bot
    Note over ctl: 시작조건: 분석요청(@FastReqs 분석해줘) 또는 종료 키워드
    ctl->>ctl: startAnalysis(sourceId)
    ctl->>+repo: findRequirements(channelId)
    repo-->>-ctl: 기존 요구사항
    ctl->>+svc: extractRequirements(newChat)
    svc->>+llm: complete(systemPrompt, content, schema)
    llm-->>-svc: 후보 JSON
    svc-->>-ctl: 요구사항 후보
    ctl->>+svc: checkConflicts(existing, candidate)
    svc->>+llm: complete(systemPrompt, content, schema)
    llm-->>-svc: 충돌 JSON
    svc-->>-ctl: 충돌 결과
    alt 충돌 있음
        ctl->>+bot: askConflictChoice(candidate)
        deactivate ctl
        bot-->>-user: 둘 중 살릴 요구사항 선택 요청
        user->>+bot: select(conflictId, keepId)
        bot->>+ctl: onSelected(conflictId, keepId, userId)
        deactivate bot
        alt 기존 요구사항 선택
            ctl-->>bot: 기존 유지 · 문서 변경 없음
        else 새 요구사항 선택
            ctl->>+repo: save(channelId, change)
            repo-->>-ctl: 저장 성공
            ctl->>bot: showAdded(candidate)
            ctl->>bot: showRemoved(requirementId)
        end
        deactivate ctl
    else 충돌 없음
        activate ctl
        ctl->>+bot: proposeChange(candidate)
        deactivate ctl
        bot-->>-user: 요구사항 추가 제안 표시
        Note over user,bot: 승인 전에는 문서가 바뀌지 않는다
        alt 승인
            user->>+bot: approve(candidateId)
            bot->>+ctl: onApproved(candidateId, userId)
            deactivate bot
            ctl->>+repo: save(channelId, change)
            repo-->>-ctl: 저장 성공
            ctl->>+bot: showAdded(candidate)
            deactivate ctl
            bot-->>-user: 추가 완료 안내
        else 거절
            user->>+bot: reject(candidateId)
            bot->>+ctl: onRejected(candidateId, userId)
            deactivate bot
            ctl-->>-bot: 거절 · 문서 변경 없음
        end
    end
```

### UC-02 요구사항 제외

- 시작 조건: 채널 참여자가 Slack에 로그인해 채팅 중이다. 종료 조건: 요구사항 문서에서 해당 요구사항이 제거된다.
- 기본 흐름:
	1. 채널 참여자가 대화에서 기존 요구사항(예: US-002)을 이번 범위에서 빼자고 하고 분석 시작 신호를 보낸다.
	2. 시스템이 연결된 요구사항 문서를 조회한다.
	3. 시스템이 대화에서 제외 후보(action=delete)를 추출한다.
	4. 시스템이 제외할 요구사항이 문서에 있는지 확인한다.
	5. 시스템이 빠질 요구사항과 빠질 문서(user-stories.md · prd.md)를 보인 승인 카드를 보인다.
	6. 채널 참여자가 [승인]을 누른다.
	7. 시스템이 두 문서에서 요구사항을 제외하고 제외 완료를 알린다.
- 제외도 후보의 한 종류(action=delete)다. 입력 경로는 UC-01과 같은 `collectChat`이다.
- 4A 요구사항 없음: 시스템이 `showNotFound`로 알리고 끝낸다. 6A 거절: 채널 참여자가 [거절]을 누르면 시스템은 문서를 바꾸지 않는다.
- 생략: 제외한 Story의 Spec 삭제 후속 승인(flow.md 5절), 회의록 경로(회의록에서도 제외 후보가 나온다, S-1), 저장 실패·재시작 복구(9절).

```mermaid
sequenceDiagram
    actor user as 채널 참여자
    participant bot as slackBot:SlackBot
    participant ctl as controller:RequirementController
    participant svc as analysisService:RequirementAnalysisService
    participant llm as llmClient:LlmClient
    participant repo as repository:RequirementDocumentRepository

    user->>+bot: sendChat(channelId, content)
    bot->>+ctl: collectChat(channelId, content)
    deactivate bot
    Note over ctl: 시작조건: 분석요청 또는 종료 키워드
    ctl->>ctl: startAnalysis(sourceId)
    ctl->>+repo: findRequirements(channelId)
    repo-->>-ctl: 기존 요구사항
    ctl->>+svc: extractRequirements(newChat)
    svc->>+llm: complete(systemPrompt, content, schema)
    llm-->>-svc: 후보 JSON
    svc-->>-ctl: 제외 후보(action=delete)
    ctl->>+repo: exists(channelId, requirementId)
    repo-->>-ctl: 존재 여부
    alt 요구사항 없음
        ctl->>+bot: showNotFound(requirementId)
        deactivate ctl
        bot-->>-user: 요구사항 없음 · 문서 변경 없음
    else 요구사항 있음
        activate ctl
        ctl->>+bot: proposeChange(candidate)
        deactivate ctl
        bot-->>-user: 요구사항을 제외할까요?
        alt 승인
            user->>+bot: approve(candidateId)
            bot->>+ctl: onApproved(candidateId, userId)
            deactivate bot
            ctl->>+repo: save(channelId, change)
            repo-->>-ctl: 저장 성공
            ctl->>+bot: showRemoved(requirementId)
            deactivate ctl
            bot-->>-user: 제외 완료
        else 거절
            user->>+bot: reject(candidateId)
            bot->>+ctl: onRejected(candidateId, userId)
            deactivate bot
            ctl-->>-bot: 거절 · 문서 변경 없음
        end
    end
```

### UC-03 전체 충돌 확인

- 기본 흐름:
	1. 채널 참여자가 채널에 `@FastReqs 충돌 확인`을 보낸다.
	2. 시스템이 문서의 전체 요구사항을 조회하고 서로 충돌하는지 검사한다.
	3. 시스템이 충돌마다 두 요구사항과 고르면 남는 쪽을 보인 선택 질문(kind=conflict 후보)을 보인다.
	4. 채널 참여자가 남길 요구사항을 고른다.
	5. 시스템이 고르지 않은 요구사항을 user-stories.md·prd.md에서 제외하고 알린다.
- 2A 충돌 없음: 시스템이 `showNoConflict`로 "요구사항 충돌이 없습니다."를 알린다. 2B LLM 호출 실패: 시스템이 오류를 알리고 문서는 바꾸지 않는다.
- 생략: 새 충돌 없이 이미 보낸 선택 질문만 남았을 때의 안내(`notify`, `analysis_runner.py`의 `OPEN_CONFLICTS_NOTICE`, flow.md 3-1절), 선택 시 충돌 Story가 이미 없을 때(stale, 9절), 제외한 Story의 Spec 삭제 후속 승인.

```mermaid
sequenceDiagram
    actor user as 채널 참여자
    participant bot as slackBot:SlackBot
    participant ctl as controller:RequirementController
    participant svc as analysisService:RequirementAnalysisService
    participant llm as llmClient:LlmClient
    participant repo as repository:RequirementDocumentRepository

    user->>+bot: sendChat(channelId, "@FastReqs 충돌 확인")
    bot->>+ctl: collectChat(channelId, content)
    deactivate bot
    ctl->>ctl: checkAllConflicts(channelId)
    ctl->>+repo: findRequirements(channelId)
    repo-->>-ctl: 전체 요구사항
    ctl->>+svc: checkConflicts(existing)
    svc->>+llm: complete(systemPrompt, content, schema)
    llm-->>-svc: 충돌 JSON 또는 호출 오류
    svc-->>-ctl: List~Conflict~ 또는 오류
    alt LLM 호출 실패
        ctl->>+bot: notify("충돌 확인 실패")
        deactivate ctl
        bot-->>-user: 오류 안내 · 문서 변경 없음
    else 충돌 없음
        activate ctl
        ctl->>+bot: showNoConflict()
        deactivate ctl
        bot-->>-user: 요구사항 충돌이 없습니다
    else 충돌 있음
        activate ctl
        ctl->>+bot: askConflictChoice(candidate)
        Note right of ctl: candidate는 충돌 하나를 담은 kind=conflict 후보
        deactivate ctl
        bot-->>-user: 어떤 요구사항을 남길까요?
        user->>+bot: select(conflictId, keepId)
        bot->>+ctl: onSelected(conflictId, keepId, userId)
        deactivate bot
        ctl->>+repo: save(channelId, change)
        repo-->>-ctl: 저장 성공
        ctl->>+bot: showRemoved(requirementId)
        deactivate ctl
        bot-->>-user: 제외 완료
    end
```

### 보조 시퀀스 S-1 회의록 업로드

- UC-01·UC-02를 «extend»하는 입력 경로다(7절). 회의록에서도 추가·수정·제외 후보가 모두 나온다.
- 업로드만으로 분석하지 않는다. 회의록을 새 입력 경로(업로드 메시지의 스레드)로 저장하고, 그 스레드의 분석 요청으로 UC-01·UC-02의 `startAnalysis`부터 이어진다.
- 음성 파일(.mp3·.m4a·.wav, 25 MB 이하)은 분석 서비스가 전사해 Markdown 회의록으로 바꾸고 미리보기를 스레드에 올린다. 같은 파일(내용 해시)은 StateStore에 둔 전사 결과를 다시 쓴다. .md는 UTF-8·1 MB 이하 검사만 한다(FR-ADR-007, spec.md FR-US-003).
- 생략: 같은 회의록을 다시 올리면 기존 스레드를 안내하고 새 경로를 만들지 않는다.
- 코드: `chat_collector.py`의 `_save_meeting_file`(저장·실패 안내), `_read_upload`(형식 판별·전사), `_announce_source`(미리보기·저장 안내).

```mermaid
sequenceDiagram
    actor user as 채널 참여자
    participant bot as slackBot:SlackBot
    participant ctl as controller:RequirementController
    participant svc as analysisService:RequirementAnalysisService
    participant llm as llmClient:LlmClient

    user->>+bot: sendChat(channelId, content)
    Note over user,bot: content에 .md 또는 음성 파일 하나 첨부
    bot->>+ctl: collectChat(channelId, content)
    deactivate bot
    alt 음성 파일
        ctl->>+svc: transcribeMeeting(audio, audioFormat)
        svc->>+llm: transcribe(instruction, audio, audioFormat)
        llm-->>-svc: 전사 텍스트 또는 호출 오류
        svc-->>-ctl: Markdown 회의록 또는 오류
    else .md 파일
        Note over ctl: UTF-8 · 1 MB 이하 · 빈 파일 아님 검사
    end
    alt 파일 확인 실패(형식·크기·전사 오류)
        ctl->>+bot: notify("파일 확인 실패")
        deactivate ctl
        bot-->>-user: 실패 안내 · 입력 경로 만들지 않음
    else 새 회의록 저장
        activate ctl
        ctl->>bot: notify(text)
        Note right of bot: 음성이면 전사한 회의록 미리보기
        ctl->>+bot: notify("회의록을 저장했습니다")
        deactivate ctl
        bot-->>-user: 이 스레드에서 분석을 요청해 주세요
        user->>+bot: sendChat(channelId, "@FastReqs 분석해줘")
        bot->>+ctl: collectChat(channelId, content)
        deactivate bot
        ctl->>ctl: startAnalysis(sourceId)
        Note over ctl: 이후는 UC-01·UC-02의 findRequirements부터 같다
        deactivate ctl
    end
```

### 보조 시퀀스 S-2 보완 질문

- UC-01을 «extend»한다(7절). `extractRequirements` 결과에 Who/What/Why가 부족하거나 답변끼리 상충하면 승인 카드 대신 보완 질문을 보인다(clarifying).
- 보완 질문 스레드의 답글은 같은 `collectChat`으로 들어와 `startAnalysis(sourceId, correction)`으로 그 후보 하나만 다시 분석한다(답변은 `extractRequirements`의 clarification으로 넘긴다). 분석이 성공해 새 후보를 저장할 때 이전 후보는 교체(replaced)된다(9절).
- 활성 Story 후보(pending·clarifying·conflicted)의 스레드 답글이면 제안 카드의 자연어 정정도 같은 경로다(FR-US-005). 이미 끝난 후보(rejected·replaced·stale 등)에 단 답글은 correction 없는 새 요청으로 분석하고, Spec/ADR·전체 충돌 후보에 단 답글은 버튼으로 처리하라고 안내만 한다.
- 코드: `chat_collector.py::ChatCollector._handle_candidate_reply`, `analysis_runner.py::AnalysisRunner.create_candidate`(상태 결정), `_save_round`(이전 후보 교체).

```mermaid
sequenceDiagram
    actor user as 채널 참여자
    participant bot as slackBot:SlackBot
    participant ctl as controller:RequirementController
    participant svc as analysisService:RequirementAnalysisService
    participant llm as llmClient:LlmClient
    participant repo as repository:RequirementDocumentRepository

    Note over ctl,svc: UC-01의 extractRequirements 결과: Who·What·Why 부족
    activate ctl
    ctl->>+bot: askQuestion(candidate)
    deactivate ctl
    bot-->>-user: 보완 질문(후보 스레드)
    Note over user,bot: 답하기 전에는 승인 카드가 없고 문서가 바뀌지 않는다
    user->>+bot: sendChat(channelId, content)
    Note right of user: 보완 질문 스레드의 답글
    bot->>+ctl: collectChat(channelId, content)
    deactivate bot
    ctl->>ctl: startAnalysis(sourceId, correction)
    ctl->>+repo: findRequirements(channelId)
    repo-->>-ctl: 기존 요구사항
    ctl->>+svc: extractRequirements(newChat, clarification)
    svc->>+llm: complete(systemPrompt, content, schema)
    llm-->>-svc: 후보 JSON
    svc-->>-ctl: 보완한 후보 하나
    Note over ctl: 새 후보를 저장할 때 이전 후보는 replaced
    alt 아직 부족하거나 답변이 상충
        ctl->>+bot: askQuestion(candidate)
        deactivate ctl
        bot-->>-user: 추가 질문 또는 선택형 보완 질문
    else 충분
        activate ctl
        Note over ctl: UC-01의 checkConflicts부터 같다(충돌 있음: askConflictChoice, 없음: proposeChange)
        deactivate ctl
    end
```

## 6. 설계와 코드의 연결

설계 오퍼레이션과 코드 함수의 전체 대응표는 [리팩토링 보고서](../04-리팩토링/리팩토링보고서.md#6-설계-모듈과-코드-대응표)에 있다. 모듈별 책임은 [code-architecture](../final/code-architecture.md)를 본다.

## 7. 유스케이스 다이어그램

- 주 액터는 채널 참여자 한 종류다. 누구나 질문에 답하고 승인·거절·선택할 수 있다.
- 보조 액터는 LLM(OpenRouter 또는 Gemini API: 후보 추출, 충돌 판정, 음성 전사)과 요구사항 문서(로컬 Markdown 4종)다. Slack은 입력 창구라 시스템 경계(FastReqs Slack 봇)로 그린다.
- 운영자의 최초 설정(FR-US-001)은 유스케이스에서 뺐다. Slack 밖 터미널에서 한 번 하는 준비 작업이고 채널 참여자와 주고받는 흐름이 없다. 운영자는 8절 컨텍스트 다이어그램에만 둔다.
- 공통 단계(후보 추출, 충돌 검사, 문서 저장)는 «include»로 나눈다. 승인·거절은 각 유스케이스 본문에 있다(5절 명세). 수정(action=update)은 UC-01 흐름에 들어 있다.
- «extend»: 보완 질문은 UC-01을, 회의록 업로드(음성 전사 포함)는 UC-01과 UC-02를(회의록에서 제외 후보도 나온다), 충돌 요구사항 선택은 UC-01의 5A 충돌 있음 분기를 확장한다. UC-03에서는 선택이 기본 흐름이라 «include»다.
- Mermaid에는 유스케이스 다이어그램이 없어 flowchart로 그린다. 둥근 상자(`([ ])`)가 유스케이스다.

```mermaid
---
config:
  look: classic
  theme: default
---
flowchart LR
    user(("채널 참여자"))
    subgraph sys["FastReqs (Slack 봇)"]
        direction TB
        clarify(["Who·What·Why<br/>보완 질문"])
        upload(["회의록 업로드<br/>(.md · 음성 전사)"])
        uc1(["UC-01<br/>요구사항 추가"])
        uc2(["UC-02<br/>요구사항 제외"])
        uc3(["UC-03<br/>전체 충돌 확인"])
        extract(["요구사항<br/>후보 추출"])
        check(["충돌 검사"])
        exists(["대상 존재 확인"])
        choose(["충돌 요구사항<br/>선택"])
        save(["문서 저장"])
    end
    llm[["LLM<br/>(OpenRouter · Gemini · Claude)"]]
    docs[("요구사항 문서<br/>(Markdown 4종)")]

    user --- uc1
    user --- uc2
    user --- uc3
    clarify -.->|«extend»| uc1
    upload -.->|«extend»| uc1
    upload -.->|«extend»| uc2
    choose -.->|«extend»| uc1
    uc1 -.->|«include»| extract
    uc1 -.->|«include»| check
    uc1 -.->|«include»| save
    uc2 -.->|«include»| extract
    uc2 -.->|«include»| exists
    uc2 -.->|«include»| save
    uc3 -.->|«include»| check
    uc3 -.->|«include»| choose
    uc3 -.->|«include»| save
    extract --- llm
    check --- llm
    upload --- llm
    exists --- docs
    save --- docs
```

유스케이스와 기능(FR-US, [user-stories](../final/user-stories.md))의 대응:

| FR-US | 기능 | 유스케이스·시퀀스 |
|---|---|---|
| FR-US-001 | 최초 설정 | 제외: 운영자의 터미널 작업(위 이유). 8절 컨텍스트, flow.md 1절 |
| FR-US-002 | 대화 기반 분석 | UC-01·UC-02의 collectChat → startAnalysis |
| FR-US-003 | 회의록 분석 | 회의록 업로드 «extend» UC-01·UC-02, S-1 |
| FR-US-004 | 정보 보완 | 보완 질문 «extend» UC-01, S-2 |
| FR-US-005 | 후보 정정 | S-2와 같은 startAnalysis(sourceId, correction) 경로, 9절 replaced |
| FR-US-006 | Story/PRD 공동 승인 | UC-01·UC-02의 승인/거절 alt |
| FR-US-007 | 기술 문서 영향 | UC-01·UC-02 "생략"(Spec/ADR 후속 승인). 같은 proposeChange → approve 흐름을 Spec/ADR 후보에 반복한다. 9절 `[*] → pending`(onApproved·onSelected) |
| FR-US-008 | 재분석과 이월 | 9절 replaced(startAnalysis), flow.md 6절 |
| FR-US-009 | 상태와 파일 보호 | 9절 applying·apply_failed(save, recoverPendingOperations), 3절 연산 근거(resumeOpenCandidates) |
| FR-US-010 | 분석 오류 | 3절 연산 근거(showError, retry, retryAnalysis), flow.md 6절 |
| FR-US-011 | 요구사항 충돌 선택 | UC-01 5A(충돌 요구사항 선택 «extend»), UC-03 |

## 8. 컨텍스트 다이어그램

- 시스템(FastReqs) 하나와 바깥 대상 다섯을 그린다. 화살표는 오가는 정보다.
- 채널 참여자는 Slack을 거쳐서만 시스템과 주고받는다. 운영자는 터미널에서 최초 설정만 한다. 봇을 채널에 초대하는 일(`/invite`)은 Slack 기능이라 시스템 밖이다.
- 녹음 도구는 없다. 음성 파일은 사용자가 Slack에 올린다(FR-ADR-007).

```mermaid
---
config:
  look: classic
  theme: default
---
flowchart LR
    member(("채널 참여자"))
    operator(("운영자"))
    slack["Slack<br/>(Socket Mode)"]
    sys(("FastReqs<br/>요구사항<br/>관리 시스템"))
    llm[["LLM<br/>(OpenRouter · Gemini · Claude)"]]
    docs[("요구사항 문서<br/>(Markdown 4종)")]

    member -->|"대화 · 회의록 · 음성 파일<br/>답변 · 승인 · 선택"| slack
    slack -->|"제안 · 질문 · 결과"| member
    slack -->|"메시지 · 파일 · 버튼 이벤트"| sys
    sys -->|"안내 메시지 · 버튼"| slack
    operator -->|"토큰 · 채널 · 문서 폴더 연결"| sys
    sys -->|"분석 요청 · 음성"| llm
    llm -->|"후보 · 충돌 판정 · 전사 결과"| sys
    sys -->|"승인된 변경 저장"| docs
    docs -->|"현재 요구사항"| sys
```

## 9. 상태기계 다이어그램

Candidate의 상태(`records.py::CandidateStatus`) 아홉 가지와 전이다.
- 라벨 형식은 `이벤트 [가드] / 동작`이다. 이벤트는 3절 클래스의 오퍼레이션이고, 시퀀스(5절)나 연산 근거 표(3절)에 나온다. 동작은 SlackBot 오퍼레이션이다(`tests/test_architecture.py`가 검사).
- 활성 상태는 pending(승인 대기), clarifying(보완·상충 답변 질문), conflicted(충돌 선택 대기)다. 승인·거절 버튼은 pending에서만, 선택 버튼은 conflicted에서만 받는다(그 밖의 버튼과 오래된 버전은 상태를 바꾸지 않는다). 재시작 때 `resumeOpenCandidates`는 활성 후보를 다시 보이기만 하고 상태를 바꾸지 않는다.
- 저장(applying)이 되돌려지면 충돌 정보가 있는 후보는 conflicted로(안내: 다시 선택), 나머지는 pending으로(안내: 다시 승인) 돌아간다. 저장 실패 롤백과 재시작 복구가 같은 규칙(`approval_processor.py::_rolled_back_status`)을 쓴다.
- 끝 상태는 applied, rejected, replaced, stale이다. apply_failed는 사용자 버튼이 없지만, 운영자가 파일을 확인한 뒤 재시작하면 `recoverPendingOperations`가 다시 판별한다.
- Story 후보: `startAnalysis`로 생긴다. 승인할 때 문서가 바뀌었으면 그 후보는 stale이 되고 최신 문서로 만든 새 후보가 pending으로 생긴다. replaced는 Story 후보만 된다(kind=conflict 후보는 정정·재분석 대상이 아니다).
- Spec/ADR 후보: Story 저장(onApproved·onSelected) 뒤에 pending으로만 생기며 clarifying·conflicted를 거치지 않는다. 승인할 때 문서만 바뀌었으면 새 미리보기로 다시 보이고(버전 증가), 기준 Story가 바뀌었거나 같은 Story의 새 변경이 저장되면 stale이 된다.
- kind=conflict 후보: `checkAllConflicts`로 conflicted 상태로만 생긴다.
- 코드: `analysis_runner.py`의 `create_candidate`(처음 상태), `_save_round`(replaced), `_create_conflict_record`(전체 확인), `approval_processor.py`의 `reject`·`approve`·`_refresh_stale_candidate`·`select`·`_apply`·`_record_save_failure`·`_recover_operation`·`_create_technical_candidates`·`_mark_old_technical_stale`.

```mermaid
stateDiagram-v2
    state rollback <<choice>>
    [*] --> clarifying : startAnalysis [Who·What·Why 부족 또는 상충 답변] / askQuestion
    [*] --> conflicted : startAnalysis [checkConflicts 결과 있음] / askConflictChoice
    [*] --> conflicted : checkAllConflicts [새 기존끼리 충돌] / askConflictChoice
    [*] --> pending : startAnalysis [충분하고 충돌 없음] / proposeChange
    [*] --> pending : onApproved [문서 바뀜, Story 후보 다시 만듦] / proposeChange
    [*] --> pending : onApproved [Story 저장 성공, Spec·ADR 영향] / proposeChange
    [*] --> pending : onSelected [저장 성공, 새 Story의 Spec·ADR 또는 제외한 Story의 Spec] / proposeChange
    clarifying --> replaced : startAnalysis [보완 답변 또는 같은 경로 재분석]
    pending --> replaced : startAnalysis [정정 답변 또는 같은 경로 재분석]
    conflicted --> replaced : startAnalysis [정정 답변 또는 같은 경로 재분석]
    pending --> rejected : onRejected
    pending --> pending : onApproved [Spec·ADR 후보, 문서만 바뀜] / proposeChange
    pending --> stale : onApproved [문서 바뀜 또는 기준 Story 바뀜]
    pending --> stale : onSelected [충돌 해소로 기준 Story 바뀜]
    pending --> applying : onApproved [문서 그대로]
    conflicted --> rejected : onSelected [새 후보 충돌에서 기존 유지]
    conflicted --> stale : onSelected [충돌 Story가 문서에 없음]
    conflicted --> applying : onSelected [새 요구사항 채택 또는 하나 유지]
    applying --> applied : save [성공] / showAdded·showRemoved
    applying --> rollback : save [실패, 되돌림 성공]
    applying --> apply_failed : save [부분 반영, 되돌림 실패]
    applying --> applied : recoverPendingOperations [파일이 저장 후 내용] / notify
    applying --> rollback : recoverPendingOperations [파일이 저장 전 내용] / notify
    applying --> apply_failed : recoverPendingOperations [파일이 둘 다 아님] / notify
    apply_failed --> applied : recoverPendingOperations [파일이 저장 후 내용] / notify
    apply_failed --> rollback : recoverPendingOperations [파일이 저장 전 내용] / notify
    apply_failed --> apply_failed : recoverPendingOperations [파일이 둘 다 아님] / notify
    rollback --> conflicted : [충돌 정보 있음]
    rollback --> pending : [충돌 정보 없음]
    applied --> [*]
    rejected --> [*]
    replaced --> [*]
    stale --> [*]
```

## 10. 이전 활동과 차이

이전 자료는 고치지 않고(CLAUDE.md 1절) 여기에 대응과 바꾼 이유를 적는다. 자료 약칭: 중간발표 = `docs/01-요구분석/FastReqs_중간발표.pptx`, 품질시나리오 = `docs/01-요구분석/품질시나리오보고서.pptx`, UI pdf = `docs/02-설계/FastReqs_UI설계(이전).pdf`, 이전 시퀀스 = UC_design.pptx·클래스목록_시퀀스.pptx(머리말의 git 판), 클래스 hwp = 클래스 다이어그램 hwp. 품질 목표(Q1~Q5)의 채택·폐기는 [PRD "품질 목표"](../final/prd.md#품질-목표중간발표-품질-시나리오-대응)에 있다.

### 액터와 유스케이스

| 이전(자료) | 지금 | 이유 |
|---|---|---|
| 액터 "개발자"(중간발표 UC 다이어그램·명세 ①②③, UI pdf, 이전 시퀀스 UC-02·03), "사용자"(이전 시퀀스 UC-01), "개발자/기획자"(중간발표 컨텍스트 다이어그램, 품질시나리오 Q1 자극원) | 주 액터 `채널 참여자`. 최초 설정은 `운영자`(컨텍스트 다이어그램에만) | 채널에 있는 누구나 답하고 승인·선택한다(PRD 사용자). 직군으로 권한을 나누지 않으므로 한 이름으로 모든 그림을 맞췄다 |
| 유스케이스 "요구사항 삭제"(중간발표 명세 ②) | UC-02 "요구사항 제외" | 문서에서 지우지 않고 활성 범위에서 빼며 이력·ID는 보존한다(FR-US-006). UI pdf와 이전 시퀀스는 이미 "제외"였다 |
| "요구사항 충돌 감지 및 삭제"(중간발표 UC 다이어그램·명세 ③) | UC-03 "전체 충돌 확인" | 감지 뒤 사용자가 고른 것만 남기므로 삭제가 목적이 아니다. 새 후보의 충돌(UC-01 5A)과 구분한다 |
| UC-01 대안 흐름 6A: 승인 후 충돌 확인, 충돌이면 알리고 종료(중간발표 명세 ①, UI pdf 화면 1-4·1-7, 이전 시퀀스 UC-01) | 5A: 제안 전에 충돌 검사, 충돌이면 선택 질문 | 충돌한 후보를 승인 카드로 내보내지 않도록 검사를 제안 앞으로 옮겼다. 알리고 끝내면 사용자가 다시 정리해야 해서 바로 고르게 했다(FR-ADR-006) |
| 기본 흐름 1 "대화방에 봇 추가"(중간발표 명세 ①②), addBot(channelId)(이전 시퀀스 UC-02), UI pdf 화면 1-1 | Slack `/invite @FastReqs`. 시스템 밖, 운영자 사전 준비(UC-01 사전 조건) | 봇 초대는 Slack 기능이라 FastReqs의 오퍼레이션이 아니다 |
| UC-03 사전 조건 "LLM과 연결", LlmClient.isConnected(), showError("LLM 연결 필요")(중간발표 명세 ③, 이전 시퀀스 UC-03) | 사전 확인 없음. complete 호출이 실패하면 notify("충돌 확인 실패") | OpenRouter는 요청마다 HTTP로 부르므로 유지되는 연결이 없다. 실패는 호출 결과로 안다(재시도 1회, FR-US-010) |
| UC-03 "어떤 요구사항을 제거할까요"(선택 = 제거)(중간발표 명세 ③, 이전 시퀀스 UC-03) | "어떤 요구사항을 남길까요"(선택 = 남김) | UC-01의 "기존 유지 / 새 요구사항 채택" 버튼과 의미를 통일했다. 남는 결과가 바로 보인다 |
| `/conflict` 스킬, runConflict()·runConflictSkill()(중간발표, 이전 시퀀스 UC-03) | sendChat("@FastReqs 충돌 확인") | 구현 용어를 오퍼레이션에 쓰지 않는다(1절). 슬래시 명령 등록 없이 분석 요청과 같은 멘션 방식으로 |

### 클래스

| 이전(자료) | 지금 | 이유 |
|---|---|---|
| DeleteController(UC-02)(이전 시퀀스, 클래스 hwp) | RequirementController | 대화 입력 경로를 `collectChat` 하나로. 삭제도 후보의 한 종류(action=delete) |
| DeleteDetector.detectRemoval | RequirementAnalysisService.extractRequirements | 추가·수정·삭제 감지를 한 곳에서 |
| ConflictController(UC-03) | RequirementController.checkAllConflicts | 컨트롤러 하나가 유스케이스 흐름 조정 |
| ConflictDetector.detect | RequirementAnalysisService.checkConflicts | 충돌 검사를 한 곳에서 |
| ConflictView | SlackBot | 화면은 하나. `showRemoved`도 SlackBot에만 |
| RequirementDocument(조회·존재 확인·추가·제거)(이전 시퀀스, 클래스 hwp) | RequirementDocumentRepository(읽기·존재 확인·저장)와 RequirementDocument(Markdown 구조: 파싱·패치·미리보기)로 분리 | 저장 경로를 하나로(작업 저널·롤백 공통) 두고, 문서 형식 처리와 나눴다 |
| RequirementDocument.add / remove | RequirementDocumentRepository.save | 추가·수정·삭제·충돌 해소가 같은 저장 경로 |
| 클래스 hwp에 없던 후보 개념(클래스목록_시퀀스.pptx에는 Candidate(candidateId, content)) | Candidate(candidateId, content, status, version), 상태기계 9절 | 승인 대기·보완·충돌 선택·저장 중을 구분하고, 버튼에 버전을 담아 오래된 결정을 막는다 |
| Requirement(id, content)(이전 시퀀스 공통 모델, 클래스 hwp) | Requirement(storyId, title, who, what, why, acceptance) | User Story의 Who/What/Why와 인수조건을 검사해야 한다(FR-US-004) |
| Conflict.requirements: List~Requirement~ (2..*)(이전 시퀀스 공통 모델) | Conflict.requirementIds (1..2), reason | 후보 검사는 기존 Story 1개와 후보, 전체 검사는 2개(`models.py` MAX_CONFLICT_IDS). ID만 들고 내용은 문서에서 읽는다 |

### 오퍼레이션

| 이전(자료) | 지금 | 이유 |
|---|---|---|
| 한국어 이름(UC_design.pptx UC-01, UI pdf): 대화전송, 대화수집, 분석시작, 요구사항추출, 기존요구사항조회, 충돌검사, 추가제안, 보완질문, 충돌알림, 추가승인, 승인처리, 요구사항추가, 추가완료알림 | sendChat, collectChat, startAnalysis, extractRequirements, findRequirements, checkConflicts, proposeChange, askQuestion, askConflictChoice, approve, onApproved, save, showAdded | 설계는 영문 camelCase, 코드는 같은 이름의 snake_case(1절) |
| proposeAddition(candidate, targetDoc)·proposeRemoval(requirement) | proposeChange(candidate) | 추가·수정·삭제 모두 후보 하나(action)로 제안 |
| approveAddition(candidateId)·approveRemoval(requirement) | approve(candidateId) | 같은 승인 버튼 |
| notifyConflict(candidate, conflict)·showCandidates(conflict) | askConflictChoice(candidate) | 알리기만 하던 것을 선택 질문으로(5A). 충돌 정보는 후보에 담는다 |
| checkConflict(candidate, existing), findConflicts(requirements), detect(docs) | checkConflicts(existing, candidate=없음) | 후보 검사(UC-01)와 전체 검사(UC-03)를 한 연산으로. 후보는 선택 인자 |
| requirements() | findRequirements(channelId) | 채널마다 연결된 문서가 다르다 |
| exists(requirement) | exists(channelId, requirementId) | 같은 이유. ID로 확인 |
| onChatMessage(chat) | collectChat(channelId, content) | 대화 입력 경로 하나 |
| add(candidate)·remove(requirement) | save(channelId, change) | 저장 경로 하나 |
| onApproved(requirement), onSelected(requirement), select(requirement) | onApproved(candidateId, userId), onSelected(conflictId, keepId, userId), select(conflictId, keepId) | 버튼에 후보 ID·버전을 담아 오래된 결정을 막고 처리자를 기록한다 |
| showNotFound() | showNotFound(requirementId) | 어떤 요구사항이 없는지 알린다 |
| startAnalysis(channelId, trigger) | startAnalysis(sourceId, correction=없음) | 채널 대화와 회의록 스레드가 서로 다른 입력 경로(source)라 채널 ID로 구분할 수 없다. 시작 조건은 collectChat이 판별하고, 보완·정정 답변은 correction으로 넘긴다 |

### 화면과 중간발표 범위

| 이전(자료) | 지금 | 이유 |
|---|---|---|
| UI pdf 화면 1-5 "카드에 승인자와 시각을 남긴다" | 채택: 결정한 카드는 버튼을 지우고 결과·처리자·시각을 남긴다(`slack_blocks.py`, spec.md FR-US-006) | 누가 언제 결정했는지 채널에 남아야 최초 결정만 유효하다는 규칙이 보인다 |
| UI pdf 화면 1-6·2-5 회의 요약 | 폐기 | 카드마다 결정 결과·처리자·시각이 남아 요약을 대신한다. 회의 단위 요약은 범위 밖이다 |
| 중간발표 백로그 5 "요구사항 문서 일치 검증"(raw.md·meeting.md와 대조) | 폐기 | 기준 자료는 사용자 Markdown 네 파일이고 대조할 raw.md·meeting.md가 없다. 문서끼리 모순은 UC-03, 수동 편집은 승인 직전 문서 비교(FR-US-009)가 맡는다 |
| 중간발표 제약 C1: 개인 메시지 승인, 사용자별 CLI 연결(WBS 3.2·3.7) | 폐기: 채널 카드에서 누구나 승인, 노트북 한 대의 단일 프로세스(FR-ADR-001) | 팀 결정을 채널에서 함께 보는 편이 승인 흐름에 맞고, 사용자별 CLI 연결은 중간발표 기술 타진에서 가장 큰 개발 작업이었다 |
| 중간발표 기술 타진: 유휴 시간으로 대화 종료 판단 | 폐기: 멘션 분석 요청 또는 종료 키워드 | 시간 기준은 오탐·지연이 있고 메시지마다 타이머가 필요하다. 명시 트리거가 예측 가능하다(FR-ADR-004) |
| 중간발표 기술 타진: LLM은 OpenAI API | OpenRouter 무료 모델 | 비용. 유료 자동 전환 없음(FR-ADR-005) |
| 중간발표 컨텍스트 다이어그램의 "녹음 도구", Whisper API 전사 | Slack에 음성 파일 업로드 → OpenRouter 오디오 입력 모델로 전사(앱은 녹음하지 않음) | 별도 STT 설치 부담과 음성 전용 경로 중복을 피했다(FR-ADR-007) |
