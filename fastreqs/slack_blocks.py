"""Slack Block Kit 블록 조립 함수(SlackBot «View» 전용).

카드 제목·작은 글씨·Story 표시·버튼처럼 메시지 모양만 만든다. 어떤 내용을
보일지는 SlackBot이 정하고, 업무 판단은 하지 않는다.

표시 규칙: 추가는 그대로, 제외되는 내용은 취소선(~), 수정은 "~이전~ → 이후",
Who/What/Why·인수조건이 비면 "⚠️ 비어 있음"으로 눈에 띄게 보인다.
"""

import time

from .approval_processor import REJECTED_MESSAGE

SECTION_TEXT_LIMIT = 2800
# Slack 버튼 style: primary는 녹색, danger는 빨간색. 없으면 기본 버튼.
APPROVE_STYLE = 'primary'
REJECT_STYLE = 'danger'
HEADER_TEXT_LIMIT = 150
CODE_FENCE = '```'
MRKDWN_ESCAPES = (('&', '&amp;'), ('<', '&lt;'), ('>', '&gt;'))
DONE_MARK = '✅'
REJECTED_MARK = '❌'
FIELD_TEXT_LIMIT = 2000
STORY_FIELD_LABELS = (('who', 'Who'), ('what', 'What'), ('why', 'Why'))
MISSING_TEXT = '⚠️ *비어 있음*'
ACCEPTANCE_LABEL = '*인수조건*'
BULLET = '• '
ADDED_MARK = '＋ '
KEPT_MARK = '✅ *남김*'
DROPPED_MARK = '🗑️ *제외*'
SIDES_PREFIX = 'sides:'
SIDES_SEPARATOR = ','
DIFF_HEADERS = ('---', '+++', '@@')
HEADING_MARK = '## '
NO_CHANGE_TEXT = '_바뀌는 줄 없음_'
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


def fields_section(texts, side_ids):
    """나란히 보이는 두 칸(fields) section을 만든다.

    Args:
        texts: 칸마다 보일 mrkdwn 글.
        side_ids: 칸 순서대로의 요구사항 ID. 결정 뒤 남김·제외 표시에 쓴다.

    Returns:
        block_id에 칸 ID를 담은 section 블록.
    """
    return {'type': 'section',
            'block_id': SIDES_PREFIX + SIDES_SEPARATOR.join(side_ids),
            'fields': [{'type': 'mrkdwn', 'text': text[:FIELD_TEXT_LIMIT]}
                       for text in texts]}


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


def _mark_sides(block, keep):
    """충돌 칸에서 고른 쪽은 남김, 나머지는 취소선과 제외로 바꾼다."""
    side_ids = block['block_id'][len(SIDES_PREFIX):].split(SIDES_SEPARATOR)
    fields = []
    for side_id, field in zip(side_ids, block['fields']):
        text = field['text']
        marked = (f'{KEPT_MARK}\n{text}' if side_id == keep
                  else f'{DROPPED_MARK}\n{strike(text)}')
        fields.append({**field, 'text': marked[:FIELD_TEXT_LIMIT]})
    return {**block, 'fields': fields}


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
        if block.get('type') == 'actions':
            continue
        if keep and block.get('block_id', '').startswith(SIDES_PREFIX):
            block = _mark_sides(block, keep)
        kept.append(block)
    mark = REJECTED_MARK if result.startswith(REJECTED_MESSAGE) else DONE_MARK
    now = time.time()
    when = DATE_FORMAT.format(stamp=int(now),
                              fallback=time.strftime('%H:%M',
                                                     time.localtime(now)))
    footer = f'{mark} {escape(result)} · 처리: <@{user_id}> · {when}'
    return [*kept, context(footer)]
