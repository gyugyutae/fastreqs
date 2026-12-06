# FastReqs 통합 설계 (UC-01·02·03)

이 문서가 FastReqs 설계의 기준이다. 클래스 이름, 오퍼레이션 이름, 시퀀스 다이어그램은 여기 내용을 따른다.
이전 설계 파일(UC_design.pptx, 클래스목록_시퀀스.pptx, 클래스 다이어그램 hwp, UC-01 시퀀스 가이드·클래스 목록)은 이 문서로 합치고 지웠다. 처음 판은 git 커밋 2e049c8, 마지막 판은 3902809에 남아 있다. `FastReqs_UI설계(이전).pdf`는 화면 흐름만 참고하고, 이 문서와 다르면 이 문서를 따른다.
다이어그램 그림 파일(`FastReqs_클래스다이어그램.png`, `FastReqs_시퀀스_UC-0*.png`, `FastReqs_유스케이스다이어그램.png`, `FastReqs_컨텍스트다이어그램.png`)은 아래 Mermaid 원본을 렌더링한 것이다.

## 1. 이름 규칙

| 대상 | 규칙 | 예 |
|---|---|---|
| 설계 클래스 | 영문 PascalCase | `RequirementController` |
| 설계 오퍼레이션 | 영문 camelCase, 동사로 시작 | `collectChat(channelId, content)` |
| 코드 클래스 | 설계 클래스 이름 그대로 | `controller.RequirementController` |
| 코드 메서드 | 설계 오퍼레이션을 snake_case로 그대로 옮김 | `collect_chat()` |
| 사용자에게 보이는 문구 | 한국어 | "요구사항 충돌이 없습니다." |
| 시퀀스 객체 헤더 | `objectName:ClassName` | `controller:RequirementController` |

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
| RequirementController | Controller | 수집 → 분석 → 충돌 검사 → 제안 → 결정 → 저장 순서를 조정 | collectChat(channelId, content), startAnalysis(sourceId, correction), onApproved(candidateId, userId), onRejected(candidateId, userId), onSelected(conflictId, keepId, userId), checkAllConflicts(channelId), retryAnalysis(channelId, sourceId), resumeOpenCandidates(), recoverPendingOperations() | `controller.py::RequirementController` |
| ChatCollector | Controller 부품 | 대화 저장, 회의록 파일 검사(음성 파일은 분석 서비스로 전사), 시작 조건 판별 | collect(event) | `chat_collector.py::ChatCollector` |
| AnalysisRunner | Controller 부품 | 입력 경로별 분석 실행, 후보 생성, 전체 충돌 확인 | start(sourceId), checkAllConflicts(channelId), retry(channelId, sourceId) | `analysis_runner.py::AnalysisRunner` |
| ApprovalProcessor | Controller 부품 | 승인·거절·충돌 선택 검증, 저장, 재시작 복구 | approve(decision), reject(decision), select(decision, keepId), recover() | `approval_processor.py::ApprovalProcessor` |
| RequirementAnalysisService | Model | 새 대화에서 후보 추출, 요구사항 충돌 검사(유일한 위치), 음성 회의록 전사 | extractRequirements(newChat): List~Candidate~, checkConflicts(existing, candidate): List~Conflict~, transcribeMeeting(audio, audioFormat) | `analysis_service.py::RequirementAnalysisService` |
| LlmClient | Model(인터페이스) | 외부 LLM 호출 창구. 재시도 1회, Retry-After 존중 | complete(systemPrompt, content, schema), transcribe(instruction, audio, audioFormat) | `ports.py::LlmClient`, `llm_client.py::OpenRouterClient` |
| RequirementDocumentRepository | Model | 채널에 연결된 문서 읽기, 존재 확인, 승인된 변경 저장(추가·수정·삭제 공통) | findRequirements(channelId), exists(channelId, requirementId), save(channelId, change) | `document_repository.py::RequirementDocumentRepository` |
| RequirementDocument | Model | Markdown 문서 구조. 섹션 파싱, 변경 패치, 전후 비교 | parseSections(text), buildPatch(candidate), renderDiff(patch) | `documents.py` |
| Candidate | Model | 승인을 기다리는 변경 후보(후보ID, 내용, 상태, 버전) | - | `records.py::CandidateRecord`, `models.py::Candidate` |
| Requirement | Model | 문서의 요구사항 하나(US ID, 제목, Who/What/Why, 인수조건). US ID는 Story 필드가 아니라 문서 섹션 키 | - | `models.py::Story` |
| Conflict | Model | 동시에 만족할 수 없는 요구사항 묶음과 이유 | - | `models.py::Conflict` |

클래스는 시퀀스에서 이렇게 도출했다.
1. 시스템 내부 라이프라인에서 클래스 후보를 찾는다. 외부 액터인 사용자는 제외한다.
2. 각 객체가 받는 호출 메시지를 그 클래스의 오퍼레이션으로 둔다. 보내는 메시지는 다른 클래스에 대한 의존성이다.
3. 반환 메시지는 결과 데이터다. '저장 성공', '충돌 결과'를 메서드로 만들지 않는다.
4. 작업 사이에 기억해야 하는 정보를 속성 후보로 둔다. 매개변수가 모두 속성이 되지는 않는다.
5. 클래스별 책임을 한 문장으로 쓰고, 메시지와 책임이 맞는지 확인한다.

이전 한국어 오퍼레이션 이름(UI 설계 pdf 등에 남아 있음)과의 대응: 대화전송→sendChat, 대화수집→collectChat, 분석시작→startAnalysis, 요구사항추출→extractRequirements, 기존요구사항조회→findRequirements, 충돌검사→checkConflicts, 추가제안→proposeChange, 보완질문→askQuestion, 충돌알림→askConflictChoice, 추가승인→approve, 승인처리→onApproved, 요구사항추가→save, 추가완료알림→showAdded.

이전 설계에서 합친 클래스:

| 이전 | 지금 | 이유 |
|---|---|---|
| DeleteController(UC-02) | RequirementController | 대화 입력 경로를 `collectChat` 하나로. 삭제도 후보의 한 종류(action=delete) |
| DeleteDetector.detectRemoval | RequirementAnalysisService.extractRequirements | 추가·수정·삭제 감지를 한 곳에서 |
| ConflictController(UC-03) | RequirementController.checkAllConflicts | 컨트롤러 하나가 유스케이스 흐름 조정 |
| ConflictDetector.detect | RequirementAnalysisService.checkConflicts | 충돌 검사를 한 곳에서 |
| ConflictView | SlackBot | 화면은 하나. `showRemoved`도 SlackBot에만 |
| RequirementDocument.add / remove | RequirementDocumentRepository.save | 저장 경로를 하나로(작업 저널·롤백 공통) |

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
        +startAnalysis(sourceId, correction)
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
        +start(sourceId)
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
        +extractRequirements(newChat) List~Candidate~
        +checkConflicts(existing, candidate) List~Conflict~
        +transcribeMeeting(audio, audioFormat)
    }
    class LlmClient {
        <<interface>>
        +complete(systemPrompt, content, schema)
        +transcribe(instruction, audio, audioFormat)
    }
    class OpenRouterClient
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

    SlackBot --> RequirementController : 입력 전달
    RequirementController ..> SlackBot : 표시 요청
    RequirementController *-- ChatCollector
    RequirementController *-- AnalysisRunner
    RequirementController *-- ApprovalProcessor
    RequirementController ..> RequirementAnalysisService : 부품을 통해 사용
    RequirementController ..> RequirementDocumentRepository : 부품을 통해 사용
    AnalysisRunner --> RequirementAnalysisService
    ChatCollector --> RequirementAnalysisService : 음성 전사
    AnalysisRunner --> RequirementDocumentRepository
    ApprovalProcessor --> RequirementDocumentRepository
    RequirementAnalysisService --> LlmClient
    OpenRouterClient ..|> LlmClient
    RequirementDocumentRepository --> RequirementDocument
    RequirementDocument "1" o-- "0..*" Requirement : 담음
    RequirementAnalysisService ..> Candidate : 추출
    RequirementAnalysisService ..> Conflict : 반환
    Conflict "1" --> "1..2" Requirement : 충돌 묶음
    Candidate ..> Requirement : 승인 시 저장
```

컨트롤러는 화면과 분석 서비스를 `ports.py`의 인터페이스(`RequirementView`, `RequirementAnalyzer`)로만 안다. 구체 클래스는 `slack_bot.build_controller()`에서 조립한다(의존관계 역전).

## 5. 시퀀스 다이어그램

작성 규칙(세 시퀀스 공통, 다이어그램을 고칠 때도 지킨다):
- 객체 헤더는 `objectName:ClassName`, 시스템 밖 사용자는 actor. 왼쪽부터 사용자 → SlackBot → Controller → Model 순.
- 호출은 실선 `오퍼레이션(인자)`, 반환은 점선 결과 이름(한국어). 반환은 메서드로 만들지 않는다.
- 분기는 alt. 결정이 들어가는 흐름은 바깥 alt(충돌 있음/없음, 대상 있음/없음) 안에 안쪽 alt(승인/거절, 기존/새 요구사항 선택)를 둔다.
- 활성 막대는 실행 중인 구간만. 사용자 승인을 기다리는 동안에는 시스템 활성 막대를 그리지 않고, 무응답은 "승인 전에는 문서가 바뀌지 않는다" 주석으로 표시한다.
- loop/par는 쓰지 않는다. 반복 수집과 시작 조건은 주석으로 줄인다. 객체 소멸(X)은 없다.
- `controller`는 RequirementController와 그 부품(ChatCollector·AnalysisRunner·ApprovalProcessor)을 한 라이프라인으로 그린다. 부품 안의 호출은 그리지 않는다.
- 기본값이 있는 인자는 생략할 수 있다(`startAnalysis(sourceId)`는 correction 없음).
- 분석 서비스가 부르는 LLM 호출(`complete`)은 `llmClient:LlmClient` 라이프라인으로 그린다.
- 한 그림은 후보 하나의 처리만 그린다. 각 UC의 "생략"에 적은 흐름(보완 질문, 실패·복구 등)은 그리지 않고 flow.md·spec.md에서 다룬다.

### UC-01 요구사항 추가

- 사전 조건: 사용자가 Slack에 로그인하고 봇이 채널에 있다. 채널과 문서 폴더가 연결되어 있다.
- 정상 흐름: 대화 → 분석 시작 → 문서 조회 → 후보 추출 → 충돌 검사 → 제안 → 승인 → 저장 → 완료 안내.
- 문서 조회를 추출보다 먼저 한다. 추출할 때 기존 Story ID와 내용이 있어야 수정·삭제 대상과 중복을 판단할 수 있기 때문이다.
- 충돌 검사는 제안·승인보다 먼저 한다. 중간발표·UI 설계에서는 승인 후 충돌을 검사했지만, 충돌한 후보를 승인 카드로 내보내지 않도록 순서를 바꿨다.
- 5A 충돌 있음: 선택 질문을 보인다. 기존 요구사항을 고르면 새 후보를 반영하지 않고, 새 요구사항을 고르면 새 후보를 반영하고 충돌한 기존 요구사항을 제외한다.
- 7A 거절: 문서를 바꾸지 않고 끝낸다. 7B 무응답: 승인 대기로 남고 문서는 바뀌지 않는다.
- 생략: 보완 질문(Who/What/Why), Spec/ADR 후속 승인, 회의록 업로드(음성 파일 전사 포함, flow.md 2절), 저장 실패·재시작 복구.

```mermaid
sequenceDiagram
    actor user as 사용자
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

- 시작 조건: Slack에 로그인해 채팅 중이다. 종료 조건: 요구사항 문서에서 해당 요구사항이 제거된다.
- 제외도 후보의 한 종류(action=delete)다. 입력 경로는 UC-01과 같은 `collectChat`이다.
- 4A 요구사항 없음: `showNotFound`로 알리고 끝낸다.

```mermaid
sequenceDiagram
    actor dev as 개발자
    participant bot as slackBot:SlackBot
    participant ctl as controller:RequirementController
    participant svc as analysisService:RequirementAnalysisService
    participant llm as llmClient:LlmClient
    participant repo as repository:RequirementDocumentRepository

    dev->>+bot: sendChat(channelId, content)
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
        bot-->>-dev: 요구사항 없음 · 문서 변경 없음
    else 요구사항 있음
        activate ctl
        ctl->>+bot: proposeChange(candidate)
        deactivate ctl
        bot-->>-dev: 요구사항을 제외할까요?
        alt 승인
            dev->>+bot: approve(candidateId)
            bot->>+ctl: onApproved(candidateId, userId)
            deactivate bot
            ctl->>+repo: save(channelId, change)
            repo-->>-ctl: 저장 성공
            ctl->>+bot: showRemoved(requirementId)
            deactivate ctl
            bot-->>-dev: 제외 완료
        else 거절
            dev->>+bot: reject(candidateId)
            bot->>+ctl: onRejected(candidateId, userId)
            deactivate bot
            ctl-->>-bot: 거절 · 문서 변경 없음
        end
    end
```

### UC-03 전체 충돌 확인

- 시작: 채널에서 `@FastReqs 충돌 확인`. 문서의 기존 요구사항끼리 충돌을 찾는다.
- 2A 충돌 없음: `showNoConflict`. LLM 호출 실패: 오류를 알리고 문서는 바꾸지 않는다.
- 충돌마다 선택 질문을 보이고, 사용자가 고른 요구사항만 남기고 나머지를 제외한다.

```mermaid
sequenceDiagram
    actor dev as 개발자
    participant bot as slackBot:SlackBot
    participant ctl as controller:RequirementController
    participant svc as analysisService:RequirementAnalysisService
    participant llm as llmClient:LlmClient
    participant repo as repository:RequirementDocumentRepository

    dev->>+bot: sendChat(channelId, "@FastReqs 충돌 확인")
    bot->>+ctl: collectChat(channelId, content)
    deactivate bot
    ctl->>ctl: checkAllConflicts(channelId)
    ctl->>+repo: findRequirements(channelId)
    repo-->>-ctl: 전체 요구사항
    ctl->>+svc: checkConflicts(existing)
    svc->>+llm: complete(systemPrompt, content, schema)
    llm-->>-svc: 충돌 JSON
    svc-->>-ctl: List~Conflict~
    alt LLM 호출 실패
        ctl->>+bot: notify("충돌 확인 실패")
        deactivate ctl
        bot-->>-dev: 오류 안내 · 문서 변경 없음
    else 충돌 없음
        activate ctl
        ctl->>+bot: showNoConflict()
        deactivate ctl
        bot-->>-dev: 요구사항 충돌이 없습니다
    else 충돌 있음
        activate ctl
        ctl->>+bot: askConflictChoice(conflict)
        deactivate ctl
        bot-->>-dev: 어떤 요구사항을 남길까요?
        dev->>+bot: select(conflictId, keepId)
        bot->>+ctl: onSelected(conflictId, keepId, userId)
        deactivate bot
        ctl->>+repo: save(channelId, change)
        repo-->>-ctl: 저장 성공
        ctl->>+bot: showRemoved(requirementId)
        deactivate ctl
        bot-->>-dev: 제외 완료
    end
```

## 6. 설계와 코드의 연결

설계 오퍼레이션과 코드 함수의 전체 대응표는 [리팩토링 보고서](../04-리팩토링/리팩토링보고서.md#설계-모듈과-코드-대응표)에 있다. 모듈별 책임은 [code-architecture](../final/code-architecture.md)를 본다.

## 7. 유스케이스 다이어그램

- 주 액터는 채널 참여자 한 종류다. 누구나 질문에 답하고 승인·거절·선택할 수 있다.
- 보조 액터는 LLM(OpenRouter: 후보 추출, 충돌 판정, 음성 전사)과 요구사항 문서(로컬 Markdown 4종)다. Slack은 입력 창구라 시스템 경계(FastReqs Slack 봇)로 그린다.
- 공통 단계(후보 추출, 충돌 검사, 문서 저장)는 «include»로 나눈다. 승인·거절은 각 유스케이스 본문에 있다(5절 명세). 보완 질문과 회의록 업로드(음성 전사 포함)는 UC-01을 «extend»한다.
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
    llm[["LLM<br/>(OpenRouter)"]]
    docs[("요구사항 문서<br/>(Markdown 4종)")]

    user --- uc1
    user --- uc2
    user --- uc3
    clarify -.->|«extend»| uc1
    upload -.->|«extend»| uc1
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

## 8. 컨텍스트 다이어그램

- 시스템(FastReqs) 하나와 바깥 대상 다섯을 그린다. 화살표는 오가는 정보다.
- 채널 참여자는 Slack을 거쳐서만 시스템과 주고받는다. 운영자는 터미널에서 최초 설정만 한다.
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
    llm[["LLM<br/>(OpenRouter)"]]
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
