"""환경설정(.env)을 읽는 모듈.

사용 예:
    config = Config.load()
    config.validate()
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_DATA_DIR = 'data'
DEFAULT_MODEL = 'nvidia/nemotron-3-super-120b-a12b:free'
DEFAULT_END_KEYWORDS = '수고하셨습니다,회의 종료,오늘 회의는 여기까지'
FREE_MODEL_SUFFIX = ':free'
PROVIDER_OPENROUTER = 'openrouter'
PROVIDER_GEMINI = 'gemini'
PROVIDER_CLAUDE_CLI = 'claude-cli'
DEFAULT_GEMINI_MODEL = 'gemini-3.5-flash'
DEFAULT_CLAUDE_MODEL = 'sonnet'
DEFAULT_CLI_AUDIO_MODEL = 'gemini-3.1-flash-lite'
# 제공자별 (키 변수, 모델 변수, 오디오 모델 변수) 이름.
PROVIDER_ENV = {
    PROVIDER_OPENROUTER: ('OPENROUTER_API_KEY', 'OPENROUTER_MODEL',
                          'OPENROUTER_AUDIO_MODEL'),
    PROVIDER_GEMINI: ('GEMINI_API_KEY', 'GEMINI_MODEL', 'GEMINI_AUDIO_MODEL'),
    # 판단은 로그인된 Claude Code CLI, 음성 전사는 Gemini 키(선택).
    PROVIDER_CLAUDE_CLI: ('GEMINI_API_KEY', 'CLAUDE_MODEL',
                          'GEMINI_AUDIO_MODEL'),
}


def _split_csv(raw_value):
    """쉼표로 나눈 값에서 빈 항목을 뺀 목록을 돌려준다."""
    return [item.strip() for item in raw_value.split(',') if item.strip()]


@dataclass
class Config:
    """실행에 필요한 설정 값.

    Attributes:
        data_dir: SQLite 상태와 잠금 파일을 두는 폴더.
        bot_token: Slack Bot 토큰(xoxb).
        app_token: Slack App 토큰(xapp).
        provider: LLM 제공자(openrouter, gemini, claude-cli).
        api_key: 제공자 API 키.
        model: 사용할 무료 모델 이름.
        audio_model: 음성 전사용 오디오 입력 모델. 비면 음성 파일 거절.
        endings: 회의 종료로 보는 키워드.
        channels: 허용 채널 ID 집합.
    """

    data_dir: Path
    bot_token: str
    app_token: str
    provider: str
    api_key: str
    model: str
    audio_model: str
    endings: tuple[str, ...]
    channels: frozenset[str]

    @classmethod
    def load(cls):
        """.env와 환경 변수에서 설정을 읽어 돌려준다."""
        load_dotenv(ROOT / '.env', override=False)
        data_dir = Path(os.getenv('FASTREQS_DATA_DIR', DEFAULT_DATA_DIR))
        if not data_dir.is_absolute():
            data_dir = ROOT / data_dir
        endings = os.getenv('END_KEYWORDS', DEFAULT_END_KEYWORDS)
        provider = os.getenv('LLM_PROVIDER', PROVIDER_OPENROUTER).lower()
        key_name, model_name, audio_name = PROVIDER_ENV.get(
            provider, PROVIDER_ENV[PROVIDER_OPENROUTER])
        if provider == PROVIDER_GEMINI:
            model = os.getenv(model_name, DEFAULT_GEMINI_MODEL)
            audio_default = model
        elif provider == PROVIDER_CLAUDE_CLI:
            model = os.getenv(model_name, DEFAULT_CLAUDE_MODEL)
            audio_default = DEFAULT_CLI_AUDIO_MODEL
        else:
            model = os.getenv(model_name, DEFAULT_MODEL)
            audio_default = ''
        return cls(
            data_dir=data_dir,
            bot_token=os.getenv('SLACK_BOT_TOKEN', ''),
            app_token=os.getenv('SLACK_APP_TOKEN', ''),
            provider=provider,
            api_key=os.getenv(key_name, ''),
            model=model,
            audio_model=os.getenv(audio_name) or audio_default,
            endings=tuple(_split_csv(endings)),
            channels=frozenset(_split_csv(os.getenv('SLACK_CHANNEL_IDS', ''))),
        )

    def validate(self):
        """필수 설정이 모두 있는지 검사한다.

        Raises:
            ValueError: 제공자가 잘못됐거나, OpenRouter인데 무료 모델이
                아니거나, 필수 값이 비어 있는 경우.
        """
        if self.provider not in PROVIDER_ENV:
            raise ValueError('LLM_PROVIDER는 openrouter, gemini, '
                             'claude-cli 중 하나입니다.')
        if (self.provider == PROVIDER_OPENROUTER
                and not self.model.endswith(FREE_MODEL_SUFFIX)):
            raise ValueError('이번 MVP는 :free 모델만 사용합니다.')
        key_name, model_name, _ = PROVIDER_ENV[self.provider]
        required = [
            ('SLACK_BOT_TOKEN', self.bot_token),
            ('SLACK_APP_TOKEN', self.app_token),
            (model_name, self.model),
        ]
        if self.provider != PROVIDER_CLAUDE_CLI:
            required.insert(2, (key_name, self.api_key))
        missing = [name for name, value in required if not value]
        if missing:
            raise ValueError('설정이 필요합니다: ' + ', '.join(missing))
