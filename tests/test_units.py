"""리팩토링으로 분리한 단위(함수·클래스)의 단위 테스트."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastreqs import documents as doc
from fastreqs.__main__ import DEMO_MARKER, reset_demo
from fastreqs.analysis_service import RequirementAnalysisService
from fastreqs.approval_processor import REJECTED_MESSAGE
from fastreqs.config import Config
from fastreqs.llm_client import ClaudeCliClient, GeminiClient, OpenRouterClient
from fastreqs.models import Candidate
from fastreqs.records import CandidateRecord, CandidateStatus
from fastreqs.slack_bot import MAX_BLOCKS, SlackBot
from fastreqs.store import StateStore
from scripts.make_demo_audio import SCRIPT_FILE, parse_dialogue

FIXTURE = Path(__file__).resolve().parents[1] / 'demo-fixtures/team-search'
STORY = {'title': '월간 보고서', 'who': '팀 관리자', 'what': '보고서를 받는다',
         'why': '공유 시간을 줄이기 위해',
         'acceptance': ['월별 건수를 표시한다']}


def make_candidate(action='add', target_id=''):
    """테스트용 후보를 만든다."""
    story = None if action == 'delete' else STORY
    return Candidate(action=action, target_id=target_id, story=story,
                     evidence='근거', question='', spec_change='',
                     adr_change=None)


class DocumentsTest(unittest.TestCase):
    """documents 모듈(RequirementDocument)의 순수 함수."""

    def setUp(self):
        self.documents = doc.read_documents(FIXTURE)

    def test_parse_sections_finds_story_ids(self):
        sections = doc.parse_sections(self.documents[doc.USER_STORIES])
        self.assertEqual(['US-001', 'US-002', 'US-003'], list(sections))

    def test_parse_sections_rejects_duplicate_id(self):
        text = '# t\n## US-001 a\n본문\n## US-001 b\n본문\n'
        with self.assertRaises(ValueError):
            doc.parse_sections(text)

    def test_add_story_patch_updates_story_and_prd(self):
        payload = make_candidate().model_dump()
        patch = doc.build_patch(self.documents, payload, 'US-004')
        self.assertEqual({doc.USER_STORIES, doc.PRD}, set(patch))
        self.assertIn('## US-004 월간 보고서', patch[doc.USER_STORIES])
        self.assertIn('| US-004 | 월간 보고서 — 보고서를 받는다 | 보통 |',
                      patch[doc.PRD])

    def test_update_keeps_existing_priority(self):
        prd = self.documents[doc.PRD]
        old_row = [line for line in prd.splitlines()
                   if line.startswith('| US-001 |')][0]
        priority = old_row.split('|')[-2].strip()
        payload = make_candidate('update', 'US-001').model_dump()
        patch = doc.build_patch(self.documents, payload, 'US-001')
        self.assertIn(f'| {priority} |', patch[doc.PRD])

    def test_pipe_in_title_does_not_break_table(self):
        payload = make_candidate().model_dump()
        payload['story']['title'] = 'A|B'
        patch = doc.build_patch(self.documents, payload, 'US-004')
        self.assertIn('| US-004 | A/B — ', patch[doc.PRD])

    def test_delete_patch_removes_story_and_row(self):
        payload = make_candidate('delete', 'US-002').model_dump()
        patch = doc.build_patch(self.documents, payload, 'US-002')
        self.assertNotIn('US-002', patch[doc.USER_STORIES])
        self.assertNotIn('| US-002 |', patch[doc.PRD])

    def test_render_diff_marks_before_and_after(self):
        payload = make_candidate().model_dump()
        patch = doc.build_patch(self.documents, payload, 'US-004')
        diff = doc.render_diff(self.documents, patch)
        self.assertIn('user-stories.md (이전)', diff)
        self.assertIn('+## US-004 월간 보고서', diff)

    def test_validate_requires_title(self):
        broken = {**self.documents, doc.SPEC: '제목 없음\n'}
        with self.assertRaises(ValueError):
            doc.validate_documents(broken)


class CrlfDocumentTest(unittest.TestCase):
    """Windows 편집기가 저장한 CRLF 문서."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        for name in doc.DOCUMENT_NAMES:
            text = (FIXTURE / name).read_text(encoding='utf-8')
            (self.folder / name).write_bytes(
                text.replace('\n', '\r\n').encode('utf-8'))

    def tearDown(self):
        self.temp.cleanup()

    def test_crlf_documents_validate(self):
        documents = doc.read_documents(self.folder)
        self.assertNotIn('\r', documents[doc.PRD])

    def test_write_keeps_crlf(self):
        path = self.folder / doc.PRD
        doc.atomic_write(path, '# 제목\n본문\n')
        self.assertEqual(b'# \xec\xa0\x9c\xeb\xaa\xa9\r\n'
                         b'\xeb\xb3\xb8\xeb\xac\xb8\r\n',
                         path.read_bytes())

    def test_new_file_uses_lf(self):
        path = self.folder / 'new.md'
        doc.atomic_write(path, 'a\nb\n')
        self.assertEqual(b'a\nb\n', path.read_bytes())


class StateStoreTest(unittest.TestCase):
    """StateStore의 ID 예약과 이벤트 저장."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        shutil.copytree(FIXTURE, root / 'docs')
        self.store = StateStore(root / 'state')
        self.store.bind('T1', 'C1', root / 'docs')
        self.documents = doc.read_documents(root / 'docs')

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_reserve_id_never_reuses(self):
        with self.store.transaction():
            first = self.store.reserve_id('T1/C1', 'US', self.documents)
            second = self.store.reserve_id('T1/C1', 'US', self.documents)
        self.assertEqual(('US-004', 'US-005'), (first, second))

    def test_add_event_ignores_duplicate_ts(self):
        source = 'T1/C1/channel'
        self.assertTrue(self.store.add_event(source, '1', 'U1', '안녕'))
        self.assertFalse(self.store.add_event(source, '1', 'U1', '안녕'))
        self.assertTrue(self.store.add_event(source, '2', 'U1', '다음'))
        sequences = [event['seq'] for event in
                     self.store.find_all('event', source=source)]
        self.assertEqual([1, 2], sequences)

    def test_find_all_accepts_kind_filter(self):
        with self.store.transaction():
            self.store.put('candidate', {'id': 'x', 'kind': 'spec'})
        self.assertEqual(1, len(self.store.find_all('candidate',
                                                    kind='spec')))


class ResetDemoTest(unittest.TestCase):
    """reset-demo: 문서는 초기본으로, 상태는 연결·전사 캐시만 남긴다."""

    def test_reset_restores_documents_and_keeps_binding(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        shutil.copytree(FIXTURE, root / 'docs')
        (root / 'docs' / doc.USER_STORIES).write_text('# 바뀐 문서\n',
                                                      encoding='utf-8')
        (root / 'docs' / DEMO_MARKER).write_text('demo', encoding='utf-8')
        store = StateStore(root / 'state')
        store.bind('T1', 'C1', root / 'docs')
        with store.transaction():
            store.put('reserved', {'id': 'x', 'value': 'US-004'})
            store.put('transcript', {'id': 'h', 'text': '회의록'})
        store.close()
        reset_demo(None, SimpleNamespace(data_dir=root / 'state'))
        store = StateStore(root / 'state')
        self.addCleanup(store.close)
        self.assertEqual((FIXTURE / doc.USER_STORIES).read_text(
            encoding='utf-8'), (root / 'docs' / doc.USER_STORIES).read_text(
            encoding='utf-8'))
        self.assertEqual([], store.find_all('reserved'))
        self.assertEqual(1, len(store.find_all('binding')))
        self.assertEqual(1, len(store.find_all('transcript')))


class ResetDemoGuardTest(unittest.TestCase):
    """reset-demo는 데모 표시가 없는 폴더(실제 팀 문서)를 건드리지 않는다."""

    def test_unmarked_folder_is_refused(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        shutil.copytree(FIXTURE, root / 'docs')
        real = root / 'docs' / doc.USER_STORIES
        real.write_text('# 팀 실제 문서\n', encoding='utf-8')
        store = StateStore(root / 'state')
        store.bind('T1', 'C1', root / 'docs')
        store.close()
        with self.assertRaisesRegex(ValueError, DEMO_MARKER):
            reset_demo(None, SimpleNamespace(data_dir=root / 'state'))
        self.assertEqual('# 팀 실제 문서\n', real.read_text(encoding='utf-8'))


class ConfigTest(unittest.TestCase):
    """Config.validate의 필수 값 검사."""

    def make_config(self, **overrides):
        values = {'data_dir': Path('.'), 'bot_token': 'b', 'app_token': 'a',
                  'provider': 'openrouter', 'api_key': 'k',
                  'model': 'm:free', 'audio_model': '',
                  'endings': (),
                  'channels': frozenset()}
        values.update(overrides)
        return Config(**values)

    def test_paid_model_rejected(self):
        with self.assertRaises(ValueError):
            self.make_config(model='paid-model').validate()

    def test_gemini_needs_its_own_key(self):
        config = self.make_config(provider='gemini', model='gemini-3.5-flash',
                                  api_key='')
        with self.assertRaisesRegex(ValueError, 'GEMINI_API_KEY'):
            config.validate()

    def test_claude_cli_needs_no_api_key(self):
        self.make_config(provider='claude-cli', model='sonnet',
                         api_key='').validate()

    def test_claude_cli_returns_structured_output(self):
        client = ClaudeCliClient(self.make_config(provider='claude-cli',
                                                  model='sonnet'))
        finished = MagicMock(stdout=json.dumps(
            {'is_error': False, 'structured_output': {'candidates': []}}))
        with patch('fastreqs.llm_client.shutil.which',
                   return_value='/bin/claude'), \
                patch('fastreqs.llm_client.subprocess.run',
                      return_value=finished) as run:
            raw = client.complete('s', 'u', {'type': 'object'})
        self.assertEqual({'candidates': []}, json.loads(raw))
        self.assertEqual('u', run.call_args.kwargs['input'])
        self.assertIn('--json-schema', run.call_args.args[0])
        self.assertIn('--system-prompt-file', run.call_args.args[0])

    def test_gemini_rejects_m4a_with_hint(self):
        client = GeminiClient(self.make_config(provider='gemini',
                                               model='gemini-3.5-flash'))
        with self.assertRaisesRegex(RuntimeError, 'mp3'):
            client.transcribe('i', b'a', 'm4a')

    def test_claude_cli_logged_out_reports_cli_failure(self):
        client = ClaudeCliClient(self.make_config(provider='claude-cli',
                                                  model='sonnet'))
        finished = MagicMock(stdout=json.dumps({'is_error': True}),
                             returncode=1)
        with patch('fastreqs.llm_client.shutil.which',
                   return_value='/bin/claude'), \
                patch('fastreqs.llm_client.subprocess.run',
                      return_value=finished):
            with self.assertRaisesRegex(RuntimeError, '로그인'):
                client.complete('s', 'u', {'type': 'object'})

    def test_claude_cli_launch_error_is_runtime_error(self):
        client = ClaudeCliClient(self.make_config(provider='claude-cli',
                                                  model='sonnet'))
        with patch('fastreqs.llm_client.shutil.which',
                   return_value='/bin/claude'), \
                patch('fastreqs.llm_client.subprocess.run',
                      side_effect=PermissionError):
            with self.assertRaisesRegex(RuntimeError, 'Claude CLI'):
                client.complete('s', 'u', {'type': 'object'})

    def test_claude_cli_without_gemini_key_rejects_audio(self):
        client = ClaudeCliClient(self.make_config(provider='claude-cli',
                                                  model='sonnet', api_key=''))
        with self.assertRaisesRegex(RuntimeError, '음성 전사 모델'):
            client.transcribe('i', b'a', 'mp3')

    def test_unknown_provider_rejected(self):
        with self.assertRaisesRegex(ValueError, 'LLM_PROVIDER'):
            self.make_config(provider='other').validate()

    def test_gemini_payload_drops_openrouter_options(self):
        client = GeminiClient(self.make_config(provider='gemini',
                                               model='gemini-3.5-flash'))
        payload = client._build_payload('s', 'u', {'type': 'object'})
        self.assertNotIn('provider', payload)
        self.assertNotIn('reasoning', payload)
        self.assertEqual('low', payload['reasoning_effort'])
        self.assertIn('generativelanguage', client.api_url)

    def test_missing_token_named(self):
        with self.assertRaisesRegex(ValueError, 'SLACK_APP_TOKEN'):
            self.make_config(app_token='').validate()


class TranscribeTest(unittest.TestCase):
    """OpenRouterClient.transcribe 요청 형식과 모델 미설정 처리."""

    def make_client(self, audio_model):
        config = ConfigTest().make_config(audio_model=audio_model)
        client = OpenRouterClient(config)
        client.payloads = []

        def fake_request(payload):
            client.payloads.append(payload)
            return '옮긴 글'

        client._request = fake_request
        return client

    def test_audio_sent_as_base64_input_audio(self):
        client = self.make_client('audio-model')
        self.assertEqual('옮긴 글', client.transcribe('지시', b'abc', 'mp3'))
        payload = client.payloads[0]
        self.assertEqual('audio-model', payload['model'])
        part = payload['messages'][0]['content'][1]['input_audio']
        self.assertEqual({'data': 'YWJj', 'format': 'mp3'}, part)

    def test_missing_audio_model_rejected(self):
        client = self.make_client('')
        with self.assertRaisesRegex(RuntimeError, 'OPENROUTER_AUDIO_MODEL'):
            client.transcribe('지시', b'abc', 'mp3')
        self.assertEqual([], client.payloads)


class FakeLlm:
    """정해진 JSON을 돌려주는 가짜 LLM."""

    def __init__(self, raw_json):
        self.raw_json = raw_json
        self.calls = []

    def complete(self, system_prompt, user_content, schema):
        self.calls.append((system_prompt, user_content, schema))
        return self.raw_json

    def transcribe(self, instruction, audio, audio_format):
        self.calls.append((instruction, audio, audio_format))
        return self.raw_json


class WhyGroundingTest(unittest.TestCase):
    """원문 근거가 없는 Why를 지우는 규칙."""

    def analyze(self, why, evidence, conversation_text):
        candidate = make_candidate().model_copy(update={
            'why_evidence': evidence})
        candidate.story.why = why
        service = RequirementAnalysisService(FakeLlm(
            '{"candidates": [' + candidate.model_dump_json() + ']}'))
        conversation = [{'text': conversation_text}]
        return service.extract_requirements(conversation, {}).candidates[0]

    def test_quoted_purpose_is_kept(self):
        result = self.analyze('시간을 줄이기 위해', '시간을 줄이기 위해',
                              '보고서는 시간을 줄이기 위해 필요해요')
        self.assertEqual('시간을 줄이기 위해', result.story.why)

    def test_invented_purpose_is_removed(self):
        result = self.analyze('시간을 줄이기 위해', '시간을 줄이기 위해',
                              '보고서가 필요해요')
        self.assertEqual('', result.story.why)
        self.assertIn('Why', result.question)


class SlackBotTest(unittest.TestCase):
    """SlackBot(View)의 메시지 구성."""

    def setUp(self):
        self.sent = []

        def send(channel, text, **options):
            self.sent.append((channel, text, options))
            return {'ts': str(len(self.sent))}

        self.bot = SlackBot(send)
        documents = doc.read_documents(FIXTURE)
        payload = make_candidate().model_dump()
        self.record = CandidateRecord(
            id='c1', binding='T1/C1', source='T1/C1/channel', kind='story',
            target='US-004', status=CandidateStatus.PENDING, payload=payload,
            docs=documents, version=2,
            plan=doc.build_patch(documents, payload, 'US-004'))

    def test_proposal_has_versioned_buttons(self):
        ts = self.bot.propose_change('C1', self.record, thread='9')
        _, text, options = self.sent[0]
        buttons = options['blocks'][-1]['elements']
        self.assertEqual('1', ts)
        values = [button['value'] for button in buttons]
        self.assertEqual(['c1:2', 'c1:2'], values)
        self.assertTrue(options['reply_broadcast'])
        self.assertIn('Story/PRD 공동 승인', text)

    def test_approve_green_reject_red_with_title(self):
        self.bot.propose_change('C1', self.record)
        blocks = self.sent[0][2]['blocks']
        styles = [(button['action_id'], button.get('style'))
                  for button in blocks[-1]['elements']]
        self.assertEqual([('approve', 'primary'), ('reject', 'danger')],
                         styles)
        self.assertEqual('header', blocks[0]['type'])
        self.assertEqual('➕ 요구사항 추가', blocks[0]['text']['text'])
        self.assertEqual('section', blocks[1]['type'])
        self.assertEqual('승인하면 user-stories.md · prd.md에 추가됩니다.',
                         blocks[1]['text']['text'])
        body = blocks[2]['text']['text']
        self.assertIn('*US-004 월간 보고서*', body)
        self.assertIn('*Why*  ', body)
        self.assertNotIn('비어 있음', body)
        self.assertNotIn('@@', str(blocks))

    def test_missing_field_marked_empty(self):
        self.record.payload['story']['why'] = ''
        self.bot.propose_change('C1', self.record)
        body = self.sent[0][2]['blocks'][2]['text']['text']
        self.assertIn('*Why*  ⚠️ *비어 있음*', body)

    def test_delete_card_strikes_existing_story(self):
        self.record.payload = make_candidate('delete', 'US-003').model_dump()
        self.record.target = 'US-003'
        self.bot.propose_change('C1', self.record)
        blocks = self.sent[0][2]['blocks']
        self.assertEqual('➖ 요구사항 제외', blocks[0]['text']['text'])
        self.assertEqual('승인하면 user-stories.md · prd.md에서 빠집니다.',
                         blocks[1]['text']['text'])
        body = blocks[2]['text']['text']
        self.assertIn('~*US-003 CSV 내보내기*~', body)
        self.assertIn('~*Who*  팀 관리자~', body)

    def test_question_card_shows_missing_why(self):
        self.record.payload['story']['why'] = ''
        self.record.payload['question'] = '왜 필요한가요?'
        self.bot.ask_question('C1', self.record)
        texts = str(self.sent[0][2]['blocks'])
        self.assertIn('⚠️ *비어 있음*', texts)
        self.assertIn('왜 필요한가요?', texts)

    def test_mrkdwn_special_characters_escaped(self):
        self.record.payload['evidence'] = '<@U1> & <!channel>'
        self.bot.propose_change('C1', self.record)
        texts = str(self.sent[0][2]['blocks'])
        self.assertIn('&lt;@U1&gt; &amp; &lt;!channel&gt;', texts)
        self.assertNotIn('<!channel>', texts)

    def test_decided_card_keeps_preview_and_shows_actor(self):
        self.bot.propose_change('C1', self.record)
        message = {'ts': '1', 'blocks': self.sent[0][2]['blocks']}
        client = MagicMock()
        self.bot.workspace_id = 'T1'
        body = {'channel': {'id': 'C1'}, 'user': {'id': 'U7'},
                'message': message,
                'actions': [{'value': 'c1:2'}]}
        self.bot._decide(body, client, lambda _: REJECTED_MESSAGE)
        update = client.chat_update.call_args.kwargs
        types = [block['type'] for block in update['blocks']]
        self.assertNotIn('actions', types)
        self.assertEqual('header', types[0])
        footer = update['blocks'][-1]['elements'][0]['text']
        self.assertIn('<@U7>', footer)
        self.assertIn('❌', footer)
        self.assertIn('<!date^', footer)

    def test_too_long_preview_rejected(self):
        self.record.payload['story']['what'] = 'x' * 2800 * MAX_BLOCKS
        with self.assertRaises(ValueError):
            self.bot.propose_change('C1', self.record)
        self.assertEqual([], self.sent)

    def test_failure_notice_has_retry_button(self):
        self.bot.show_error('C1', 'src', '오류', thread='5')
        _, _, options = self.sent[0]
        self.assertEqual('5', options['thread_ts'])
        button = options['blocks'][-1]['elements'][0]
        self.assertEqual(('retry', 'src'), (button['action_id'],
                                            button['value']))

    def make_update(self, title):
        documents = doc.read_documents(FIXTURE)
        payload = make_candidate().model_dump()
        payload['action'] = 'update'
        payload['target_id'] = 'US-003'
        payload['story']['title'] = title
        return CandidateRecord(
            id='c2', binding='T1/C1', source='T1/C1/channel', kind='story',
            target='US-003', status=CandidateStatus.PENDING, payload=payload,
            docs=documents, version=1,
            plan=doc.build_patch(documents, payload, 'US-003'))

    def test_update_card_shows_title_and_prd_change(self):
        self.bot.propose_change('C1', self.make_update('Excel 내보내기'))
        _, _, options = self.sent[0]
        text = json.dumps(options['blocks'], ensure_ascii=False)
        self.assertIn('~CSV 내보내기~ → *Excel 내보내기*', text)
        self.assertIn('*prd.md*', text)

    def test_update_conflict_card_says_update(self):
        record = self.make_update('Excel 내보내기')
        record.status = CandidateStatus.CONFLICTED
        record.conflict = {'requirement_ids': ['US-001'], 'reason': '불가'}
        self.bot.ask_conflict_choice('C1', record)
        _, _, options = self.sent[0]
        text = json.dumps(options['blocks'], ensure_ascii=False)
        self.assertIn('수정안 채택', text)
        self.assertIn('US-003 수정', text)
        self.assertNotIn('추가', text.split('수정안 US-003')[1][:200])

    def test_conflict_choice_offers_both_sides(self):
        self.record.status = CandidateStatus.CONFLICTED
        self.record.conflict = {'requirement_ids': ['US-003'],
                                'reason': '동시에 불가'}
        self.bot.ask_conflict_choice('C1', self.record)
        _, text, options = self.sent[0]
        blocks = {block.get('block_id'): block for block in options['blocks']}
        buttons = [blocks['pick:US-003']['elements'][0],
                   blocks['pick:new']['elements'][0]]
        self.assertEqual(['기존 US-003 유지', '새 요구사항 채택'],
                         [button['text']['text'] for button in buttons])
        self.assertEqual({None}, {button.get('style') for button in buttons})
        self.assertIn('*① 기존 US-003 CSV 내보내기*',
                      blocks['side:US-003']['text']['text'])
        self.assertIn('*② 새 요구사항 US-004 월간 보고서*',
                      blocks['side:new']['text']['text'])
        self.assertIn('*US-004 추가* · *US-003 제외*',
                      blocks['if:new']['text']['text'])
        self.assertIn('문서 그대로', blocks['if:US-003']['text']['text'])
        self.assertIn('## US-003 CSV 내보내기', text)
        self.assertIn('## US-004 월간 보고서', text)

    def test_conflict_decision_marks_kept_and_dropped(self):
        self.record.status = CandidateStatus.CONFLICTED
        self.record.conflict = {'requirement_ids': ['US-003'],
                                'reason': '동시에 불가'}
        self.bot.ask_conflict_choice('C1', self.record)
        message = {'ts': '1', 'blocks': self.sent[0][2]['blocks']}
        client = MagicMock()
        self.bot.workspace_id = 'T1'
        body = {'channel': {'id': 'C1'}, 'user': {'id': 'U7'},
                'message': message,
                'actions': [{'value': 'c1:2:new'}]}
        self.bot._decide(body, client, lambda _: '승인 반영 완료: x')
        blocks = client.chat_update.call_args.kwargs['blocks']
        texts = {block.get('block_id'): block.get('text', {}).get('text')
                 for block in blocks}
        self.assertTrue(texts['side:US-003'].startswith('🗑️ *제외*'))
        self.assertIn('~*① 기존 US-003 CSV 내보내기*~', texts['side:US-003'])
        self.assertTrue(texts['side:new'].startswith('✅ *남김*'))
        self.assertNotIn('~', texts['side:new'])
        self.assertNotIn('if:new', texts)
        self.assertNotIn('actions', {block['type'] for block in blocks})


class CandidateRecordTest(unittest.TestCase):
    """CandidateRecord 저장 형식."""

    def test_round_trip_keeps_status_enum(self):
        record = CandidateRecord(
            id='x', binding='b', source='s', kind='story', target='US-001',
            status=CandidateStatus.CONFLICTED, payload={}, docs={},
            conflict={'requirement_ids': ['US-002'], 'reason': 'r'})
        data = record.to_dict()
        self.assertEqual('conflicted', data['status'])
        restored = CandidateRecord.from_dict({**data, 'unknown': 1})
        self.assertEqual(record, restored)
        self.assertTrue(restored.is_active)
        self.assertEqual(['US-002'], restored.conflict_ids)


class DemoAudioScriptTest(unittest.TestCase):
    """데모 녹음 대본 파싱(음성 생성 자체는 macOS say가 필요해 제외)."""

    def test_dialogue_lines_only(self):
        text = '# 제목\n설명\nA: 첫 줄입니다.\nB: 둘째 줄\nC: 무시\n'
        self.assertEqual([('A', '첫 줄입니다.'), ('B', '둘째 줄')],
                         parse_dialogue(text))

    def test_demo_script_has_both_speakers(self):
        speakers = {speaker for speaker, _ in parse_dialogue(
            SCRIPT_FILE.read_text(encoding='utf-8'))}
        self.assertEqual({'A', 'B'}, speakers)


if __name__ == '__main__':
    unittest.main()
