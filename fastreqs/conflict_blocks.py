"""충돌 카드의 선택지와 "고르면 생길 결과" 문구(SlackBot «View» 전용).

새 후보가 기존 Story와 충돌할 때와 전체 충돌 확인에서 찾은 충돌일 때
고를 수 있는 쪽과, 각 쪽을 고르면 문서가 어떻게 되는지를 만든다.
"""

from . import documents as doc
from . import slack_blocks as kit
from .records import KEEP_NEW, KIND_CONFLICT

STORY_FILES = (doc.USER_STORIES, doc.PRD)
# 새 후보가 추가(add)인지 수정(update)인지에 따라 충돌 카드 문구를 고른다.
KEEP_UNCHANGED = {'add': '문서 그대로 · *{target} 추가 안 함*',
                  'update': '문서 그대로 · *{target} 수정 안 함*'}
KEEP_NEW_OUTCOME = {'add': '{files}에 *{target} 추가*',
                    'update': '{files}에서 *{target} 수정*'}
NEW_SIDE = {'add': ('새 요구사항 ', '새 요구사항 채택'),
            'update': ('수정안 ', '수정안 채택')}
DROP_OUTCOME = '*{story_id} 제외*'

def conflict_sides(candidate):
    """충돌 선택지를 만든다.

    Args:
        candidate: 충돌 후보(새 후보 충돌 또는 전체 충돌).

    Returns:
        (ID, 이름표, Story, 버튼 문구) 튜플 목록.
    """
    is_new = candidate.kind != KIND_CONFLICT
    prefix = '기존 ' if is_new else ''
    sides = [(story_id, prefix + story_id,
              kit.document_story(candidate, story_id),
              f'{prefix}{story_id} 유지')
             for story_id in candidate.conflict_ids]
    if is_new:
        label, button = NEW_SIDE[_new_action(candidate)]
        sides.append((KEEP_NEW, label + candidate.target,
                      candidate.payload['story'], button))
    return sides


def _new_action(candidate):
    """새 후보가 추가인지 수정인지 돌려준다(충돌 카드 문구 선택용)."""
    return 'update' if candidate.payload.get('action') == 'update' else 'add'


def conflict_outcome(candidate, keep):
    """선택지를 고르면 문서가 어떻게 되는지 한 줄로 만든다.

    Args:
        candidate: 충돌 후보.
        keep: 고를 쪽 ID(기존 Story ID 또는 KEEP_NEW).

    Returns:
        "user-stories.md · prd.md에 US-005 추가 · US-004 제외" 같은 mrkdwn.
    """
    files = kit.file_names(STORY_FILES)
    existing = list(candidate.conflict_ids)
    if candidate.kind == KIND_CONFLICT:
        dropped = [story_id for story_id in existing if story_id != keep]
        return f'{files}에서 ' + ' · '.join(
            DROP_OUTCOME.format(story_id=story_id) for story_id in dropped)
    action = _new_action(candidate)
    if keep != KEEP_NEW:
        return KEEP_UNCHANGED[action].format(target=candidate.target)
    parts = [KEEP_NEW_OUTCOME[action].format(files=files,
                                             target=candidate.target)]
    parts += [DROP_OUTCOME.format(story_id=story_id) for story_id in existing]
    return ' · '.join(parts)
