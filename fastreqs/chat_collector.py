"""대화 수집 부품(RequirementController.collectChat의 구현).

Slack 메시지를 입력 경로(채널 대화 또는 회의록 스레드)에 저장하고, 시작
조건(분석 요청, 종료 키워드, 충돌 확인 요청)을 만나면 컨트롤러에 알린다.
음성 녹음 파일은 분석 서비스로 글로 옮겨 .md 회의록과 같은 경로로 저장한다.
"""

import hashlib

from . import documents as doc
from .records import CandidateStatus
from .store import TRANSCRIPT_KIND, binding_key

MEETING_FILE_SUFFIX = '.md'
MAX_MEETING_FILE_BYTES = 1_000_000
AUDIO_FORMATS = ('mp3', 'm4a', 'wav')
MAX_AUDIO_FILE_BYTES = 25_000_000
TRANSCRIPT_PREVIEW_CHARS = 3000
BYTES_PER_MB = 1_000_000
MEETING_LIMIT = f'최대 {MAX_MEETING_FILE_BYTES // BYTES_PER_MB} MB'
AUDIO_LIMIT = f'최대 {MAX_AUDIO_FILE_BYTES // BYTES_PER_MB} MB'
ANALYZE_KEYWORD = '분석'
CONFLICT_KEYWORD = '충돌'
ALLOWED_SUBTYPES = (None, 'file_share')


def _is_user_message(event):
    """봇·시스템 메시지가 아닌 사용자 메시지인지 돌려준다."""
    return (not event.get('bot_id') and bool(event.get('user'))
            and event.get('subtype') in ALLOWED_SUBTYPES)


def audio_format_of(file_info):
    """첨부 파일이 음성 녹음이면 형식(mp3 등)을, 아니면 None을 돌려준다.

    Args:
        file_info: Slack 파일 정보 딕셔너리.

    Returns:
        AUDIO_FORMATS 중 하나 또는 None.
    """
    suffix = file_info.get('name', '').lower().rpartition('.')[2]
    return suffix if suffix in AUDIO_FORMATS else None


def read_audio_file(file_info, download):
    """음성 파일 하나를 검사하고 바이트를 돌려준다.

    Args:
        file_info: Slack 파일 정보 딕셔너리.
        download: 첨부 파일을 바이트로 내려받는 함수.

    Returns:
        음성 파일 바이트.

    Raises:
        ValueError: 비었거나 25 MB를 넘는 경우.
    """
    if file_info.get('size', 0) > MAX_AUDIO_FILE_BYTES:
        raise ValueError(f'음성 파일은 {AUDIO_LIMIT}입니다.')
    audio = download(file_info)
    if not audio or len(audio) > MAX_AUDIO_FILE_BYTES:
        raise ValueError(f'빈 음성 파일이거나 {AUDIO_LIMIT}를 넘습니다.')
    return audio


def read_meeting_file(files, download):
    """첨부 파일 한 개를 검사하고 내용을 돌려준다.

    Args:
        files: Slack 파일 정보 목록.
        download: 첨부 파일을 바이트로 내려받는 함수.

    Returns:
        회의록 문자열.

    Raises:
        ValueError: 파일 개수, 확장자, 크기, 인코딩 조건을 어긴 경우.
    """
    if len(files) != 1:
        raise ValueError('메시지당 파일 하나만 올려주세요.')
    file_info = files[0]
    name = file_info.get('name', '').lower()
    if (not name.endswith(MEETING_FILE_SUFFIX)
            or file_info.get('size', 0) > MAX_MEETING_FILE_BYTES):
        raise ValueError(f'UTF-8 .md({MEETING_LIMIT}) 또는 음성 파일'
                         f'(.mp3/.m4a/.wav, {AUDIO_LIMIT})만 지원합니다.')
    try:
        content = download(file_info).decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError('UTF-8 Markdown 파일만 지원합니다.') from None
    too_large = len(content.encode('utf-8')) > MAX_MEETING_FILE_BYTES
    if too_large or not content.strip():
        raise ValueError(f'빈 파일이거나 {MEETING_LIMIT}를 넘습니다.')
    return content


class ChatCollector:
    """Slack 메시지를 저장하고 시작 조건을 판별한다.

    Attributes:
        context: 공유 협력 객체(ControllerContext).
        start_analysis: 분석을 시작하는 함수(source_id, correction).
        check_all_conflicts: 전체 충돌 확인을 시작하는 함수(binding_id).
    """

    def __init__(self, context, start_analysis, check_all_conflicts):
        """협력 객체와 시작 함수를 주입받는다."""
        self.context = context
        self.start_analysis = start_analysis
        self.check_all_conflicts = check_all_conflicts

    @property
    def store(self):
        """상태 저장소."""
        return self.context.store

    def _mentions_bot_with(self, text, keyword):
        """봇 멘션과 키워드가 함께 있는 명시 요청인지 돌려준다."""
        return f'<@{self.context.settings.bot_id}>' in text and keyword in text

    def _first_command(self, binding_id, ts):
        """같은 명령 메시지를 처음 받았는지 기록하고 돌려준다.

        Slack은 봇 멘션 하나를 message와 app_mention 두 이벤트로 보내므로
        메시지 ts로 한 번만 처리한다.
        """
        command_id = binding_id + ':' + ts
        with self.store.transaction():
            if self.store.find_all('command', id=command_id):
                return False
            self.store.put('command', {'id': command_id})
        return True

    def collect(self, workspace_id, event, download=None):
        """Slack 메시지 하나를 처리한다.

        Args:
            workspace_id: Slack 워크스페이스 ID.
            event: Slack message 이벤트 딕셔너리.
            download: 첨부 파일을 바이트로 내려받는 함수.
        """
        channel_id = event.get('channel')
        binding_id = binding_key(workspace_id, str(channel_id))
        if not self.store.find_all('binding', id=binding_id):
            return
        if not _is_user_message(event) or not event.get('ts'):
            return
        if event.get('files'):
            self._save_meeting_file(binding_id, channel_id, event, download)
            return
        text = event.get('text', '')
        if (not event.get('thread_ts')
                and self._mentions_bot_with(text, CONFLICT_KEYWORD)):
            if self._first_command(binding_id, event['ts']):
                self.check_all_conflicts(binding_id)
            return
        related, thread, file_source = self._find_thread_context(
            binding_id, event.get('thread_ts'), text)
        if related:
            self._handle_candidate_reply(related, event, thread)
            return
        self._record_message(binding_id, file_source, event)

    def _read_upload(self, files, download):
        """첨부 파일을 회의록 문자열로 읽는다. 음성은 글로 옮긴다.

        네트워크 호출(전사)이 있으므로 트랜잭션 밖에서 부른다.

        Returns:
            (회의록 문자열, 음성 파일 해시 또는 None).
        """
        audio_format = audio_format_of(files[0]) if len(files) == 1 else None
        if audio_format is None:
            return read_meeting_file(files, download), None
        audio = read_audio_file(files[0], download)
        digest = hashlib.sha256(audio).hexdigest()
        # 같은 음성 파일은 전사 결과를 다시 쓴다(무료 등급 호출 한도 절약).
        cached = self.store.find_all(TRANSCRIPT_KIND, id=digest)
        if cached:
            return cached[0]['text'], digest
        try:
            content = self.context.analyzer.transcribe_meeting(audio,
                                                               audio_format)
        except RuntimeError as error:
            # 전사 오류 문구만 사용자에게 보인다(다른 RuntimeError는 숨김).
            raise ValueError(str(error)) from None
        with self.store.transaction():
            self.store.put(TRANSCRIPT_KIND, {'id': digest, 'text': content})
        return content, digest

    def _save_meeting_file(self, binding_id, channel_id, event, download):
        """업로드된 회의록(.md 또는 음성)을 새 입력 경로로 저장한다."""
        ts = event['ts']
        view = self.context.view
        try:
            content, digest = self._read_upload(event['files'], download)
            with self.store.transaction():
                source, is_new = self.store.get_or_create_source(
                    binding_id, ts, content, digest)
        except Exception as error:  # noqa: BLE001 - 사용자에게 안내한다.
            if isinstance(error, ValueError):
                detail = str(error)
            else:
                detail = '다운로드/권한을 확인해주세요.'
            view.notify(channel_id, '파일 확인 실패: ' + detail, thread=ts)
            return
        if is_new:
            self._announce_source(source, digest)
        else:
            view.notify(channel_id, '같은 회의록이 이미 있습니다. 기존 '
                        '스레드에서 분석해주세요: ' + str(source['thread']),
                        thread=ts)

    def _announce_source(self, source, digest):
        """새 회의록 저장을 알린다. 음성이면 옮긴 회의록도 보여준다."""
        if digest:
            preview = source['content'][:TRANSCRIPT_PREVIEW_CHARS]
            self.context.notify_source(source, preview)
        self.context.notify_source(
            source, '회의록을 저장했습니다. 이 스레드에서 '
            '@FastReqs 분석해줘를 요청해주세요.')

    def _find_thread_context(self, binding_id, thread, text):
        """스레드 답글이 어떤 후보·회의록에 속하는지 찾는다.

        Returns:
            (관련 후보 목록, 실제 스레드 ts, 회의록 입력 경로 또는 None).
        """
        if not thread:
            return [], thread, None
        related = self.store.find_candidates(binding=binding_id,
                                             thread=thread)
        files = self.store.find_all('source', binding=binding_id,
                                    thread=thread)
        file_source = files[0] if files else None
        if (related or not file_source
                or self._mentions_bot_with(text, ANALYZE_KEYWORD)):
            return related, thread, file_source
        waiting = [record for record in
                   self.context.pending_candidates(file_source['id'])
                   if record.status == CandidateStatus.CLARIFYING]
        if len(waiting) == 1:
            return waiting, waiting[0].thread, file_source
        if len(waiting) > 1:
            self.context.notify_source(
                file_source, '보완 후보가 여러 개입니다. 해당 보완 질문 '
                '메시지에 답글로 답해주세요.')
        return related, thread, file_source

    def _handle_candidate_reply(self, related, event, thread):
        """후보 스레드의 답글을 보완·정정 또는 새 변경 요청으로 처리한다."""
        active = [record for record in related if record.is_active]
        record = active[-1] if active else related[-1]
        source = self.store.get('source', record.source)
        text = event.get('text', '')
        is_new = self.store.add_event(source['id'], event['ts'],
                                      event['user'], text, thread=thread)
        if not is_new:
            return
        if record.kind != doc.KIND_STORY:
            self.context.notify_source(
                source, '기술 제안·충돌 선택은 버튼으로 처리하고, 관련 '
                '요구사항 정정은 새 분석으로 요청해주세요.')
            return
        if not record.is_active:
            self._reopen_as_new_request(source['id'], event['ts'],
                                        record.target, text)
            self.start_analysis(source['id'])
            return
        correction = {**record.payload, 'id': record.id, 'answer': text,
                      'previous_status': record.status.value}
        self.start_analysis(source['id'], correction)

    def _reopen_as_new_request(self, source_id, ts, story_id, text):
        """처리가 끝난 후보 스레드의 답글을 일반 대화 요청으로 바꾼다."""
        with self.store.transaction():
            event = self.store.get('event', source_id + ':' + ts)
            event['thread'] = None
            event['text'] = f'관련 Story {story_id}의 새 변경 요청: {text}'
            self.store.put('event', event)

    def _record_message(self, binding_id, file_source, event):
        """일반 대화를 저장하고 분석 요청·종료 키워드면 분석을 시작한다."""
        source = file_source
        if source is None:
            with self.store.transaction():
                source, _ = self.store.get_or_create_source(binding_id)
        text = event.get('text', '')
        if not self.store.add_event(source['id'], event['ts'],
                                    event['user'], text):
            return
        is_ending = (not source['content'] and any(
            word in text for word in self.context.settings.endings))
        if self._mentions_bot_with(text, ANALYZE_KEYWORD) or is_ending:
            self.start_analysis(source['id'])
