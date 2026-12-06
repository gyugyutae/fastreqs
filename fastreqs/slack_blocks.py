"""Slack Block Kit 블록 조립 함수(SlackBot «View» 전용).

카드 제목·작은 글씨·Story 표시·버튼과, 카드 본문(추가·수정·제외 내용,
충돌 선택지와 고르면 생길 결과)을 만든다. 어느 카드를 언제 보일지는
SlackBot이 정하고, 업무 판단은 하지 않는다.

표시 규칙: 추가는 그대로, 제외되는 내용은 취소선(~), 수정은 "~이전~ → 이후",
Who/What/Why·인수조건이 비면 "⚠️ 비어 있음"으로 눈에 띄게 보인다.
"""

import time

from . import documents as doc
from .approval_processor import REJECTED_MESSAGE
from .records import KEEP_NEW, KIND_CONFLICT

SECTION_TEXT_LIMIT = 2800
# Slack 버튼 style: primary는 녹색, danger는 빨간색. 없으면 기본 버튼.
APPROVE_STYLE = 'primary'
REJECT_STYLE = 'danger'
HEADER_TEXT_LIMIT = 150
CODE_FENCE = '```'
MRKDWN_ESCAPES = (('&', '&amp;'), ('<', '&lt;'), ('>', '&gt;'))
DONE_MARK = '✅'
REJECTED_MARK = '❌'
STORY_FIELD_LABELS = (('who', 'Who'), ('what', 'What'), ('why', 'Why'))
MISSING_TEXT = '⚠️ *비어 있음*'
ACCEPTANCE_LABEL = '*인수조건*'
BULLET = '• '
ADDED_MARK = '＋ '
KEPT_MARK = '✅ *남김*'
DROPPED_MARK = '🗑️ *제외*'
SIDE_PREFIX = 'side:'
OUTCOME_PREFIX = 'if:'
PICK_PREFIX = 'pick:'
OUTCOME_MARK = '👉 *고르면*  '
SAME_SEPARATOR = ' · '
DIFF_HEADERS = ('---', '+++', '@@')
HEADING_MARK = '## '
NO_CHANGE_TEXT = '_바뀌는 줄 없음_'
EVIDENCE_LIMIT = 150
STORY_LEADS = {'add': '승인하면 {files}에 추가됩니다.',
               'update': '승인하면 {files}에서 아래처럼 바뀝니다.',
               'delete': '승인하면 {files}에서 빠집니다.'}
TECH_LEADS = {True: '승인하면 {files}에서 빠집니다. (Story와 따로 승인)',
              False: '승인하면 {files}에 반영됩니다. (Story와 따로 승인)'}
FILE_SEPARATOR = ' · '
STORY_FILES = (doc.USER_STORIES, doc.PRD)
KEEP_UNCHANGED = '문서 그대로 · *{target} 추가 안 함*'
KEEP_NEW_OUTCOME = '{files}에 *{target} 추가*'
DROP_OUTCOME = '*{story_id} 제외*'
# Slack 날짜 서식: 보는 사람의 시간대로 "오늘 14:05"처럼 보인다.
DATE_FORMAT = '<!date^{stamp}^{{date_short_pretty}} {{time}}|{fallback}>'


def plain_section(text):
    """plain_text section 블록 하나를 만든다."""
    return {'type': 'section', 'text': {'type': 'plain_text', 'text': text}}


def escape(text):
    """Slack mrkdwn 예약 문자(&, <, >)를 바꾼다."""
    for raw, escaped in MRKDWN_ESCAPES:
        text = text.replace(raw, escaped)
    return text


def header(text):
    """카드 제목(header) 블록을 만든다."""
    return {'type': 'header',
            'text': {'type': 'plain_text', 'text': text[:HEADER_TEXT_LIMIT]}}


def context(text):
    """작은 회색 글씨의 context 블록을 만든다(mrkdwn)."""
    return {'type': 'context', 'elements': [{'type': 'mrkdwn', 'text': text}]}


def text_sections(text, code=False):
    """긴 글을 section 한도로 잘라 mrkdwn 블록 목록으로 만든다.

    Args:
        text: 보일 글. mrkdwn 예약 문자는 바꿔서 그대로 보이게 한다.
        code: True면 각 조각을 코드 블록으로 감싼다(변경 전후 비교용).

    Returns:
        section 블록 목록.
    """
    fence = CODE_FENCE if code else ''
    return [{'type': 'section',
             'text': {'type': 'mrkdwn',
                      'text': fence + escape(text[start:start
                                                   + SECTION_TEXT_LIMIT])
                      + fence}}
            for start in range(0, len(text), SECTION_TEXT_LIMIT)]


def button(action_id, value, label, style=None):
    """버튼 요소 하나를 만든다. style은 APPROVE_STYLE 또는 REJECT_STYLE."""
    button = {'type': 'button', 'action_id': action_id, 'value': value,
              'text': {'type': 'plain_text', 'text': label}}
    if style:
        button['style'] = style
    return button


def actions(buttons):
    """버튼 줄(actions) 블록을 만든다."""
    return {'type': 'actions', 'elements': buttons}


def mrkdwn_sections(text):
    """이미 mrkdwn으로 만든 글을 section 한도로 잘라 블록 목록으로 만든다."""
    return [{'type': 'section',
             'text': {'type': 'mrkdwn',
                      'text': text[start:start + SECTION_TEXT_LIMIT]}}
            for start in range(0, len(text), SECTION_TEXT_LIMIT)]


def option_blocks(side_id, text, outcome, button):
    """충돌 선택지 하나(구분선·내용·고르면 결과·버튼)를 만든다.

    Args:
        side_id: 선택지 ID. 결정 뒤 남김·제외 표시에 쓴다.
        text: 선택지 내용 mrkdwn.
        outcome: 고르면 문서가 어떻게 되는지 mrkdwn.
        button: 이 선택지를 고르는 버튼 요소.

    Returns:
        블록 목록.
    """
    return [{'type': 'divider'},
            {'type': 'section', 'block_id': SIDE_PREFIX + side_id,
             'text': {'type': 'mrkdwn', 'text': text[:SECTION_TEXT_LIMIT]}},
            {'type': 'section', 'block_id': OUTCOME_PREFIX + side_id,
             'text': {'type': 'mrkdwn', 'text': OUTCOME_MARK + outcome}},
            {**actions([button]), 'block_id': PICK_PREFIX + side_id}]


def compare_stories(stories):
    """Story들의 Who/What/Why에서 같은 부분과 Story별 다른 부분을 나눈다.

    Args:
        stories: 비교할 Story 딕셔너리 목록.

    Returns:
        (같은 부분 mrkdwn, Story별 다른 부분 mrkdwn 목록) 튜플. 빈 항목은
        같아도 다른 부분 쪽에 비어 있음으로 보인다.
    """
    same = []
    differences = [[] for _ in stories]
    for key, label in STORY_FIELD_LABELS:
        values = [(story.get(key) or '').strip() for story in stories]
        if values[0] and len(set(values)) == 1:
            same.append(f'{label} {escape(values[0])}')
            continue
        for lines, value in zip(differences, values):
            lines.append(f'*{label}*  {_field_value(value)}')
    return (SAME_SEPARATOR.join(same),
            ['\n'.join(lines) for lines in differences])


def strike(text):
    """빈 줄을 뺀 줄마다 취소선을 긋는다(Slack 취소선은 줄을 넘지 않는다)."""
    return '\n'.join(f'~{line}~' if line.strip() else line
                     for line in text.split('\n'))


def _field_value(value):
    """항목 값을 보이고, 비었으면 비어 있음 표시를 돌려준다."""
    value = (value or '').strip()
    return escape(value) if value else MISSING_TEXT


def story_text(story_id, story):
    """Story를 제목·Who/What/Why·인수조건 mrkdwn으로 만든다.

    Args:
        story_id: 'US-004' 같은 ID. 새 후보면 빈 문자열.
        story: title, who, what, why, acceptance 키의 딕셔너리.

    Returns:
        빈 항목에 비어 있음 표시가 붙은 mrkdwn 글.
    """
    title = escape(f"{story_id} {story.get('title') or ''}".strip())
    lines = [f'*{title}*'] if title else []
    lines += [f'*{label}*  {_field_value(story.get(key))}'
              for key, label in STORY_FIELD_LABELS]
    items = [item for item in story.get('acceptance') or [] if item.strip()]
    if not items:
        lines.append(f'{ACCEPTANCE_LABEL}  {MISSING_TEXT}')
        return '\n'.join(lines)
    lines.append(ACCEPTANCE_LABEL)
    lines += [BULLET + escape(item) for item in items]
    return '\n'.join(lines)


def story_change_text(story_id, before, after):
    """수정 후보를 바뀐 항목만 "~이전~ → 이후"로 보인다.

    Args:
        story_id: 수정 대상 ID.
        before: 문서에 있는 지금 Story.
        after: 바뀐 뒤 Story.

    Returns:
        mrkdwn 글. 바뀌지 않은 Who/What/Why는 그대로 보인다.
    """
    title = escape(f"{story_id} {after.get('title') or ''}".strip())
    lines = [f'*{title}*']
    for key, label in STORY_FIELD_LABELS:
        old, new = before.get(key) or '', after.get(key) or ''
        if old.strip() and old != new:
            lines.append(f'*{label}*  ~{escape(old)}~ → {_field_value(new)}')
        else:
            lines.append(f'*{label}*  {_field_value(new)}')
    old_items = set(before.get('acceptance') or [])
    new_items = after.get('acceptance') or []
    lines.append(ACCEPTANCE_LABEL)
    lines += [BULLET + escape(item) + ('' if item in old_items else ' 🆕')
              for item in new_items]
    lines += [f'~{BULLET}{escape(item)}~' for item in old_items
              if item not in new_items]
    return '\n'.join(lines)


def changed_lines(diff):
    """바뀐 줄만 diff에서 골라 추가는 ＋, 제외는 취소선으로 보인다."""
    lines = []
    for line in diff.splitlines():
        if line.startswith(DIFF_HEADERS) or not line[1:].strip():
            continue
        text = escape(line[1:].removeprefix(HEADING_MARK))
        if line.startswith('+'):
            lines.append(ADDED_MARK + text)
        elif line.startswith('-'):
            lines.append(f'~{text}~')
    return '\n'.join(lines) or NO_CHANGE_TEXT


def _mark_side(block, keep):
    """충돌 선택지에서 고른 쪽은 남김, 나머지는 취소선과 제외로 바꾼다."""
    side_id = block['block_id'][len(SIDE_PREFIX):]
    text = block['text']['text']
    marked = (f'{KEPT_MARK}  {text}' if side_id == keep
              else f'{DROPPED_MARK}  {strike(text)}')
    return {**block, 'text': {**block['text'],
                              'text': marked[:SECTION_TEXT_LIMIT]}}


def _added_body(story_id, story, _):
    """추가 후보: 새 Story를 그대로 보인다."""
    return story_text(story_id, story)


def _updated_body(story_id, story, before):
    """수정 후보: 바뀐 항목을 "~이전~ → 이후"로 보인다."""
    return story_change_text(story_id, before, story)


def _deleted_body(story_id, _, before):
    """제외 후보: 문서에서 빠질 Story를 취소선으로 보인다."""
    return strike(story_text(story_id, before))


STORY_BODIES = {'add': _added_body, 'update': _updated_body,
                'delete': _deleted_body}


def shorten(text):
    """근거 인용을 카드에 맞게 줄인다."""
    if len(text) <= EVIDENCE_LIMIT:
        return text
    return text[:EVIDENCE_LIMIT] + '…'


def file_names(names):
    """문서 이름 목록을 본문과 같은 보통 글로 만든다.

    Slack mrkdwn은 닫는 *에 한글 조사(에·에서)가 붙으면 굵게 처리하지 않고
    별표를 그대로 보이므로 강조하지 않는다.
    """
    return escape(FILE_SEPARATOR.join(names))


def document_story(candidate, story_id):
    """후보가 본 문서에서 Story 하나를 읽는다. 없으면 빈 딕셔너리."""
    sections = doc.parse_sections(candidate.docs[doc.USER_STORIES])
    section = sections.get(story_id)
    return doc.parse_story(section) if section else {}


def conflict_sides(candidate):
    """충돌 선택지를 (ID, 이름표, Story, 버튼 문구) 목록으로 만든다."""
    is_new = candidate.kind != KIND_CONFLICT
    prefix = '기존 ' if is_new else ''
    sides = [(story_id, prefix + story_id,
              document_story(candidate, story_id),
              f'{prefix}{story_id} 유지')
             for story_id in candidate.conflict_ids]
    if is_new:
        sides.append((KEEP_NEW, '새 요구사항 ' + candidate.target,
                      candidate.payload['story'], '새 요구사항 채택'))
    return sides


def conflict_outcome(candidate, keep):
    """선택지를 고르면 문서가 어떻게 되는지 한 줄로 만든다.

    Args:
        candidate: 충돌 후보.
        keep: 고를 쪽 ID(기존 Story ID 또는 KEEP_NEW).

    Returns:
        "user-stories.md · prd.md에 US-005 추가 · US-004 제외" 같은 mrkdwn.
    """
    files = file_names(STORY_FILES)
    existing = list(candidate.conflict_ids)
    if candidate.kind == KIND_CONFLICT:
        dropped = [story_id for story_id in existing if story_id != keep]
        return f'{files}에서 ' + ' · '.join(
            DROP_OUTCOME.format(story_id=story_id) for story_id in dropped)
    if keep != KEEP_NEW:
        return KEEP_UNCHANGED.format(target=candidate.target)
    parts = [KEEP_NEW_OUTCOME.format(files=files, target=candidate.target)]
    parts += [DROP_OUTCOME.format(story_id=story_id) for story_id in existing]
    return ' · '.join(parts)


def decided_blocks(message, result, user_id, keep=None):
    """결정된 카드를 버튼 없이 다시 그리고 결과·처리자·시각을 붙인다.

    Args:
        message: 버튼을 누른 원래 Slack 메시지(블록 포함).
        result: 컨트롤러가 돌려준 결정 결과 문구.
        user_id: 버튼을 누른 Slack 사용자 ID.
        keep: 충돌 선택에서 남긴 쪽 ID(기존 Story ID 또는 KEEP_NEW).

    Returns:
        chat.update에 보낼 블록 목록.
    """
    kept = []
    for block in message.get('blocks', []):
        block_id = block.get('block_id', '')
        if block.get('type') == 'actions' or block_id.startswith(
                OUTCOME_PREFIX):
            continue
        if keep and block_id.startswith(SIDE_PREFIX):
            block = _mark_side(block, keep)
        kept.append(block)
    mark = REJECTED_MARK if result.startswith(REJECTED_MESSAGE) else DONE_MARK
    now = time.time()
    when = DATE_FORMAT.format(stamp=int(now),
                              fallback=time.strftime('%H:%M',
                                                     time.localtime(now)))
    footer = f'{mark} {escape(result)} · 처리: <@{user_id}> · {when}'
    return [*kept, context(footer)]
