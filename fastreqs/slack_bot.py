"""Slack 경계 객체(설계의 SlackBot, «View»). 화면은 이 클래스 하나뿐이다.

사용자 -> SlackBot 메시지(설계 camelCase -> 코드 snake_case):
    sendChat(channelId, content)     -> send_chat()  (분석·충돌 확인 요청 포함)
    approve(candidateId)             -> approve()    (승인 버튼)
    reject(candidateId)              -> reject()     (거절 버튼)
    select(conflictId, keepId)       -> select()     (충돌 선택 버튼)

컨트롤러 -> SlackBot 메시지:
    proposeChange(candidate)         -> propose_change()
    askQuestion(candidate)           -> ask_question()
    askConflictChoice(candidate)     -> ask_conflict_choice()
    showAdded(candidate)             -> show_added()
    showRemoved(requirementId)       -> show_removed()
    showNotFound(requirementId)      -> show_not_found()
    showNoConflict()                 -> show_no_conflict()
    showError(message)               -> show_error()

Slack 메시지 형식(blocks)은 이 모듈과 블록 조립 함수 모듈(slack_blocks)에만
둔다. 업무 판단은 컨트롤러에 위임한다.
"""

import re
from urllib.parse import urlparse

import httpx
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from . import documents as doc
from . import slack_blocks as kit
from .analysis_service import RequirementAnalysisService
from .approval_processor import is_final_decision
from .chat_collector import MAX_AUDIO_FILE_BYTES
from .controller import ControllerSettings, RequirementController
from .document_repository import RequirementDocumentRepository
from .llm_client import OpenRouterClient
from .records import KEEP_NEW, KIND_CONFLICT, CandidateStatus, Decision
from .store import StateStore, binding_key

MESSAGE_TEXT_LIMIT = 3500
MAX_BLOCKS = 48
DOWNLOAD_TIMEOUT_SECONDS = 30
HTTP_OK = 200
SLACK_HOST_SUFFIX = '.slack.com'
SELECT_ACTIONS = re.compile(r'^select_')
FAILURE_NOTICE = '처리 실패. 문서와 후보 상태를 확인하고 다시 요청해주세요.'
DEFAULT_QUESTION = 'Who/What/Why와 인수조건을 보완해주세요.'
DEFAULT_EVIDENCE = '승인된 Story의 변경 영향'
RESUME_NOTICE = ('FastReqs 수집을 재개했습니다. 중단 중 대화는 자동 수집하지 '
                 '않습니다. Markdown 회의록으로 보충할 수 있습니다.')
KIND_LABELS = {doc.KIND_SPEC: 'Spec', doc.KIND_ADR: 'ADR'}
STORY_TITLES = {'add': '➕ 요구사항 추가', 'update': '✏️ 요구사항 수정',
                'delete': '➖ 요구사항 제외'}
TECH_TITLE = '📄 기술 문서 변경 · {kind} · {target}'
STORY_SCOPE = 'Story/PRD 공동 승인'
TECH_SCOPE = '기술 문서 별도 승인'
DELETE_NOTICE = '_승인하면 이 요구사항이 문서에서 빠집니다._'
EVIDENCE_LIMIT = 150
QUESTION_TITLE = '❓ 정보 보완 요청'
QUESTION_GUIDE = '이 스레드에 누구나 답할 수 있습니다.'
CONFLICT_TITLE = '⚔️ 요구사항 충돌 · 하나만 남깁니다'
CONFLICT_GUIDE = '고른 쪽만 문서에 남고, 나머지는 제외됩니다.'
EXISTING_LABEL = '*기존 요구사항*\n'
NEW_LABEL = '*새 요구사항*\n'
SELECT_VALUE_PARTS = 3


def _added_body(story_id, story, _):
    """추가 후보: 새 Story를 그대로 보인다."""
    return kit.story_text(story_id, story)


def _updated_body(story_id, story, before):
    """수정 후보: 바뀐 항목을 "~이전~ → 이후"로 보인다."""
    return kit.story_change_text(story_id, before, story)


def _deleted_body(story_id, _, before):
    """제외 후보: 문서에서 빠질 Story를 취소선으로 보인다."""
    return kit.strike(kit.story_text(story_id, before)) + '\n' + DELETE_NOTICE


STORY_BODIES = {'add': _added_body, 'update': _updated_body,
                'delete': _deleted_body}


def _shorten(text):
    """근거 인용을 카드에 맞게 줄인다."""
    if len(text) <= EVIDENCE_LIMIT:
        return text
    return text[:EVIDENCE_LIMIT] + '…'


def _document_story(candidate, story_id):
    """후보가 본 문서에서 Story 하나를 읽는다. 없으면 빈 딕셔너리."""
    sections = doc.parse_sections(candidate.docs[doc.USER_STORIES])
    section = sections.get(story_id)
    return doc.parse_story(section) if section else {}

def download_file(client, token, file_info):
    """Slack 첨부 파일을 바이트로 내려받는다.

    토큰이 다른 호스트로 새지 않도록 slack.com HTTPS 주소만 허용하고
    리다이렉트를 따라가지 않는다.

    Raises:
        ValueError: 주소, 권한, 크기 조건을 어긴 경우.
    """
    info = client.files_info(file=file_info['id'])['file']
    url = info.get('url_private_download') or info.get('url_private')
    parsed = urlparse(url or '')
    if (parsed.scheme != 'https'
            or not (parsed.hostname or '').endswith(SLACK_HOST_SUFFIX)):
        raise ValueError('Slack 파일 다운로드 주소를 확인할 수 없습니다.')
    headers = {'Authorization': 'Bearer ' + token}
    data = bytearray()
    with httpx.Client(timeout=DOWNLOAD_TIMEOUT_SECONDS,
                      follow_redirects=False) as http:
        with http.stream('GET', url, headers=headers) as response:
            if response.status_code != HTTP_OK:
                raise ValueError('파일 다운로드 실패. '
                                 'files:read 권한을 확인해주세요.')
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > MAX_AUDIO_FILE_BYTES:
                    raise ValueError('파일이 너무 큽니다.')
    return bytes(data)


class SlackBot:
    """Slack 메시지를 보내고 받는 화면 계층.

    Attributes:
        send: chat.postMessage와 같은 형태의 전송 함수.
        controller: 사용자 입력을 넘길 RequirementController.
        workspace_id: 연결된 Slack 워크스페이스 ID.
        download: 첨부 파일을 바이트로 내려받는 함수.
    """

    def __init__(self, send):
        """메시지 전송 함수를 주입받는다(테스트에서는 가짜 함수)."""
        self.send = send
        self.controller = None
        self.workspace_id = None
        self.download = None

    def _post(self, channel_id, text, thread=None, **options):
        """메시지를 보내고 ts를 돌려준다."""
        if thread:
            options['thread_ts'] = thread
        return self.send(channel_id, text, **options)['ts']

    def _post_card(self, channel_id, text, blocks, thread=None, **options):
        """블록으로 꾸민 카드 메시지를 보낸다.

        Args:
            channel_id: Slack 채널 ID.
            text: 알림·검색에 쓰이는 대체 글.
            blocks: 버튼 줄까지 포함한 블록 목록.
            thread: 답글로 달 스레드 ts.
            **options: chat.postMessage 추가 인자.

        Returns:
            게시한 메시지 ts.

        Raises:
            ValueError: 블록 수가 Slack 한도를 넘는 경우.
        """
        if len(blocks) > MAX_BLOCKS:
            raise ValueError('미리보기가 너무 깁니다. 후보 내용을 줄여주세요.')
        return self._post(channel_id, text[:MESSAGE_TEXT_LIMIT], thread,
                          blocks=blocks, **options)

    # ----- 컨트롤러 -> 사용자 -----

    def notify(self, channel_id, text, thread=None):
        """일반 안내 메시지를 보낸다."""
        self._post(channel_id, text, thread)

    def ask_question(self, channel_id, candidate, thread=None):
        """askQuestion: 보완 질문(또는 상충 답변 선택 질문)을 보인다.

        후보의 Who/What/Why를 함께 보여 무엇이 비었는지 바로 보이게 한다.

        Returns:
            게시한 메시지 ts.
        """
        question = candidate.payload.get('question') or DEFAULT_QUESTION
        story = candidate.payload.get('story')
        blocks = [kit.header(QUESTION_TITLE)]
        if story:
            blocks += kit.mrkdwn_sections(kit.story_text(candidate.target,
                                                         story))
        blocks += kit.mrkdwn_sections('*질문*  ' + kit.escape(question))
        blocks.append(kit.context(QUESTION_GUIDE))
        text = f'유저스토리 보완 질문\n{question}\n{QUESTION_GUIDE}'
        return self._post_card(channel_id, text, blocks, thread)

    def ask_conflict_choice(self, channel_id, candidate, thread=None):
        """askConflictChoice: 충돌한 요구사항 중 남길 하나를 고르게 한다.

        두 요구사항을 나란히 두 칸으로 보이고, 어느 쪽으로도 유도하지
        않도록 선택 버튼에는 색을 넣지 않는다.

        Returns:
            게시한 메시지 ts.
        """
        stories = doc.parse_sections(candidate.docs[doc.USER_STORIES])
        side_ids = list(candidate.conflict_ids)
        sides = [EXISTING_LABEL + kit.story_text(
            story_id, _document_story(candidate, story_id))
                 for story_id in side_ids]
        plain = [stories.get(story_id, story_id).strip()
                 for story_id in side_ids]
        value = f'{candidate.id}:{candidate.version}:'
        buttons = [kit.button(f'select_{index}', value + story_id,
                              story_id + ' 유지')
                   for index, story_id in enumerate(side_ids)]
        if candidate.kind != KIND_CONFLICT:
            story = candidate.payload['story']
            sides.append(NEW_LABEL + kit.story_text(candidate.target, story))
            plain.append(doc.render_story(candidate.target, story).strip())
            side_ids.append(KEEP_NEW)
            buttons.append(kit.button('select_new', value + KEEP_NEW,
                                      '새 요구사항 채택'))
        reason = '이유: ' + candidate.conflict['reason']
        blocks = [kit.header(CONFLICT_TITLE), kit.context(kit.escape(reason)),
                  kit.fields_section(sides, side_ids),
                  kit.context(CONFLICT_GUIDE), kit.actions(buttons)]
        text = '\n\n'.join([CONFLICT_TITLE, reason, *plain])
        return self._post_card(channel_id, text, blocks, thread)

    def propose_change(self, channel_id, candidate, thread=None):
        """proposeChange: 무엇이 추가·수정·제외되는지와 승인·거절 버튼을 보인다.

        승인은 녹색(primary), 거절은 빨간색(danger) 버튼으로 보인다.

        Returns:
            게시한 메시지 ts.

        Raises:
            ValueError: 미리보기가 Slack 블록 한도를 넘는 경우.
        """
        value = f'{candidate.id}:{candidate.version}'
        buttons = [kit.button('approve', value, '승인', kit.APPROVE_STYLE),
                   kit.button('reject', value, '거절', kit.REJECT_STYLE)]
        options = {}
        if thread and candidate.status == CandidateStatus.PENDING:
            options['reply_broadcast'] = True
        title, scope, body = self._describe_proposal(candidate)
        evidence = candidate.payload.get('evidence') or DEFAULT_EVIDENCE
        files = ' · '.join(candidate.plan)
        blocks = [kit.header(title), *kit.mrkdwn_sections(body),
                  kit.context(f'{scope} · 반영 문서: {kit.escape(files)}'),
                  kit.context('근거: “' + kit.escape(_shorten(evidence))
                              + '”'),
                  kit.actions(buttons)]
        text = f'{title} · {candidate.target}\n{scope}\n근거: {evidence}'
        return self._post_card(channel_id, text, blocks, thread, **options)

    @staticmethod
    def _describe_proposal(candidate):
        """제안 카드의 제목·승인 범위·본문(mrkdwn)을 만든다.

        Returns:
            (제목, 승인 범위, 본문) 튜플.
        """
        if candidate.kind != doc.KIND_STORY:
            kind = KIND_LABELS.get(candidate.kind, candidate.kind)
            body = kit.changed_lines(doc.render_diff(candidate.docs,
                                                     candidate.plan))
            title = TECH_TITLE.format(kind=kind, target=candidate.target)
            return title, TECH_SCOPE, body
        action = candidate.payload.get('action', 'add')
        before = _document_story(candidate, candidate.target)
        story = candidate.payload.get('story') or {}
        body = STORY_BODIES[action](candidate.target, story, before)
        return STORY_TITLES[action], STORY_SCOPE, body

    def show_added(self, channel_id, candidate, thread=None):
        """showAdded: 추가·수정 반영 완료를 알린다."""
        names = ', '.join(candidate.plan)
        self._post(channel_id, f'{candidate.target} 반영 완료: {names}',
                   thread)

    def show_removed(self, channel_id, requirement_id, thread=None):
        """showRemoved: 요구사항 제외 완료를 알린다."""
        self._post(channel_id, f'{requirement_id} 제외 완료. 이전 내용은 '
                   '작업 기록에 보존했습니다.', thread)

    def show_not_found(self, channel_id, requirement_id, thread=None):
        """showNotFound: 변경 대상 요구사항이 문서에 없음을 알린다."""
        self._post(channel_id, f'{requirement_id} 요구사항을 문서에서 찾지 '
                   '못했습니다. 문서는 변경하지 않았습니다.', thread)

    def show_no_conflict(self, channel_id):
        """showNoConflict: 전체 충돌 확인 결과 충돌이 없음을 알린다."""
        self._post(channel_id, '요구사항 충돌이 없습니다.')

    def show_error(self, channel_id, source_id, detail, thread=None):
        """showError: 분석 실패를 [다시 분석] 버튼과 함께 알린다."""
        text = f'분석 실패: {detail}\n입력과 미결 제안은 보존했습니다.'
        block_text = text + ' 다시 분석할 수 있습니다.'
        blocks = [
            kit.plain_section(block_text[:kit.SECTION_TEXT_LIMIT]),
            kit.actions([kit.button('retry', source_id, '다시 분석')]),
        ]
        self._post(channel_id, text, thread, blocks=blocks)

    # ----- 사용자 -> 컨트롤러 -----

    def register_handlers(self, app, controller, workspace_id, bot_token):
        """Bolt 앱에 이벤트·버튼 핸들러를 등록한다."""
        self.controller = controller
        self.workspace_id = workspace_id

        def download(file_info):
            return download_file(app.client, bot_token, file_info)

        self.download = download
        app.event('message')(self.send_chat)
        app.event('app_mention')(self.send_chat)
        for action_id, handler in (('approve', self.approve),
                                   ('reject', self.reject),
                                   ('retry', self.retry)):
            app.action(action_id)(handler)
        app.action(SELECT_ACTIONS)(self.select)

    def send_chat(self, event):
        """sendChat: 채널 메시지를 컨트롤러의 대화 수집으로 넘긴다."""
        self.controller.collect_chat(self.workspace_id, event, self.download)

    def approve(self, ack, body, client):
        """approve: 승인 버튼을 처리한다."""
        ack()
        self._decide(body, client, self.controller.on_approved)

    def reject(self, ack, body, client):
        """reject: 거절 버튼을 처리한다."""
        ack()
        self._decide(body, client, self.controller.on_rejected)

    def select(self, ack, body, client):
        """select: 충돌 선택 버튼을 처리한다."""
        ack()
        keep = body['actions'][0]['value'].rsplit(':', 1)[1]
        self._decide(body, client,
                     lambda decision: self.controller.on_selected(decision,
                                                                  keep))

    def retry(self, ack, body, client):
        """[다시 분석] 버튼을 처리한다."""
        ack()
        channel_id = body['channel']['id']
        binding_id = binding_key(self.workspace_id, channel_id)
        try:
            self.controller.retry_analysis(binding_id,
                                           body['actions'][0]['value'])
        except Exception:  # noqa: BLE001 - 사용자에게 실패를 알린다.
            client.chat_postEphemeral(channel=channel_id,
                                      user=body['user']['id'],
                                      text=FAILURE_NOTICE)

    def _decide(self, body, client, handle):
        """버튼 값으로 Decision을 만들어 컨트롤러에 넘기고 결과를 보인다."""
        channel_id = body['channel']['id']
        user_id = body['user']['id']
        parts = body['actions'][0]['value'].split(':')
        candidate_id, version = parts[:2]
        keep = parts[2] if len(parts) == SELECT_VALUE_PARTS else None
        decision = Decision(binding_key(self.workspace_id, channel_id),
                            candidate_id, int(version), user_id)
        try:
            result = handle(decision)
            client.chat_postEphemeral(channel=channel_id, user=user_id,
                                      text=result)
            if is_final_decision(result):
                decided = kit.decided_blocks(body['message'], result,
                                             user_id, keep)
                client.chat_update(channel=channel_id,
                                   ts=body['message']['ts'], text=result,
                                   blocks=decided)
        except Exception:  # noqa: BLE001 - 사용자에게 실패를 알린다.
            client.chat_postEphemeral(channel=channel_id, user=user_id,
                                      text=FAILURE_NOTICE)


def build_controller(store, config, bot_id, send):
    """구체 클래스를 조립해 컨트롤러와 SlackBot을 만든다(조립 루트)."""
    bot = SlackBot(send)
    analyzer = RequirementAnalysisService(OpenRouterClient(config))
    repository = RequirementDocumentRepository(store)
    settings = ControllerSettings(endings=config.endings, bot_id=bot_id)
    controller = RequirementController(store, analyzer, repository, bot,
                                       settings)
    return controller, bot


def run(config):
    """Slack Socket Mode로 FastReqs를 실행한다.

    Raises:
        ValueError: 설정이나 채널 연결이 없는 경우.
    """
    config.validate()
    app = App(token=config.bot_token)
    identity = app.client.auth_test()
    workspace_id, bot_id = identity['team_id'], identity['user_id']
    store = StateStore(config.data_dir)
    bindings = store.find_all('binding', workspace=workspace_id)
    if not bindings:
        raise ValueError('먼저 python -m fastreqs configure 를 실행하세요.')

    def send(channel, text, **options):
        return app.client.chat_postMessage(channel=channel, text=text,
                                           **options)

    controller, bot = build_controller(store, config, bot_id, send)
    controller.recover_pending_operations()
    bot.register_handlers(app, controller, workspace_id, config.bot_token)
    for binding in bindings:
        bot.notify(binding['channel'], RESUME_NOTICE)
    controller.resume_open_candidates()
    print('Slack 연결 완료. Ctrl+C로 종료합니다.', flush=True)
    SocketModeHandler(app, config.app_token).start()
