"""Slack Block Kit 블록 조립 함수(SlackBot «View» 전용).

카드 제목·작은 글씨·코드 블록·버튼처럼 메시지 모양만 만든다. 어떤 내용을
보일지는 SlackBot이 정하고, 업무 판단은 하지 않는다.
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


def decided_blocks(message, result, user_id):
    """결정된 카드를 버튼 없이 다시 그리고 결과·처리자·시각을 붙인다.

    Args:
        message: 버튼을 누른 원래 Slack 메시지(블록 포함).
        result: 컨트롤러가 돌려준 결정 결과 문구.
        user_id: 버튼을 누른 Slack 사용자 ID.

    Returns:
        chat.update에 보낼 블록 목록.
    """
    kept = [block for block in message.get('blocks', [])
            if block.get('type') != 'actions']
    mark = REJECTED_MARK if result.startswith(REJECTED_MESSAGE) else DONE_MARK
    now = time.time()
    when = DATE_FORMAT.format(stamp=int(now),
                              fallback=time.strftime('%H:%M',
                                                     time.localtime(now)))
    footer = f'{mark} {escape(result)} · 처리: <@{user_id}> · {when}'
    return [*kept, context(footer)]
