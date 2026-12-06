"""외부 LLM HTTP 호출만 맡는 클라이언트(설계의 LlmClient 구현).

OpenRouterClient가 기본이고, GeminiClient는 Google Gemini API 무료 등급의
OpenAI 호환 주소로 같은 요청을 보낸다(LLM_PROVIDER=gemini). ClaudeCliClient는
실행 컴퓨터에 로그인된 Claude Code CLI(`claude -p`)로 JSON 완성을 요청하고,
음성 전사는 GeminiClient에 맡긴다(LLM_PROVIDER=claude-cli).

프롬프트 내용이나 결과 검증은 모른다. 일시 오류는 한 번만 다시 시도하고
Retry-After를 존중한다.

사용 예:
    client = OpenRouterClient(config)
    raw_json = client.complete(SYSTEM_PROMPT, content, schema)
    text = client.transcribe(TRANSCRIBE_PROMPT, audio_bytes, 'mp3')
"""

import base64
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import httpx

API_URL = 'https://openrouter.ai/api/v1/chat/completions'
GEMINI_API_URL = ('https://generativelanguage.googleapis.com/v1beta/openai/'
                  'chat/completions')
REQUEST_TIMEOUT_SECONDS = 90
MAX_OUTPUT_TOKENS = 3000
MAX_ATTEMPTS = 2
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
DEFAULT_RETRY_DELAY_SECONDS = 2
MIN_RETRY_DELAY_SECONDS = 1
MAX_RETRY_DELAY_SECONDS = 60
HTTP_ERROR_THRESHOLD = 400
CLAUDE_COMMAND = 'claude'
GEMINI_AUDIO_FORMATS = ('mp3', 'wav')
GEMINI_FORMAT_ERROR = ('Gemini 전사는 mp3·wav 파일만 받습니다. '
                       'mp3로 바꿔 다시 올려주세요.')
CLAUDE_TIMEOUT_SECONDS = 180
CLI_FAILED = ('Claude CLI 실행 실패. 봇 컴퓨터에서 claude 로그인·사용 한도를 '
              '확인해주세요. 입력은 유지됩니다.')
NO_CLAUDE = ('Claude Code CLI(claude)를 찾지 못했습니다. '
             '설치·로그인을 확인해주세요.')
FORMAT_ERROR = '모델 결과 형식 검증 실패. 다시 분석해주세요.'
CONNECTION_ERROR = '모델 연결 실패. 입력은 유지됩니다.'
NO_AUDIO_MODEL = ('음성 전사 모델이 없습니다. OPENROUTER_AUDIO_MODEL(또는 '
                  'Gemini 키와 GEMINI_AUDIO_MODEL)을 설정해주세요.')


def _retry_delay(response):
    """응답의 Retry-After 헤더로 대기 시간(초)을 구한다."""
    raw_value = response.headers.get(
        'Retry-After', str(DEFAULT_RETRY_DELAY_SECONDS))
    try:
        return max(MIN_RETRY_DELAY_SECONDS, float(raw_value))
    except ValueError:
        return DEFAULT_RETRY_DELAY_SECONDS


class OpenRouterClient:
    """OpenRouter 채팅 API로 구조화 JSON을 요청한다.

    Attributes:
        config: model과 api_key를 가진 설정 객체.
        api_url: 요청을 보낼 채팅 API 주소.
        provider_name: 오류 안내에 쓰는 제공자 이름.
    """

    api_url = API_URL
    provider_name = 'OpenRouter'

    def __init__(self, config):
        """설정을 보관한다."""
        self.config = config

    def _build_payload(self, system_prompt, user_content, schema):
        """요청 본문을 만든다."""
        return {
            'model': self.config.model,
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_content},
            ],
            'max_tokens': MAX_OUTPUT_TOKENS,
            'response_format': {
                'type': 'json_schema',
                'json_schema': {'name': 'requirements', 'strict': True,
                                'schema': schema},
            },
            **self._provider_options(),
        }

    @staticmethod
    def _provider_options():
        """OpenRouter에만 있는 요청 옵션(추론 노력, 파라미터 강제)."""
        return {'reasoning': {'effort': 'low'},
                'provider': {'require_parameters': True}}

    def _post(self, payload):
        """요청을 한 번 보내고 응답을 돌려준다."""
        headers = {'Authorization': 'Bearer ' + self.config.api_key}
        with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            return client.post(self.api_url, headers=headers, json=payload)

    def complete(self, system_prompt, user_content, schema):
        """모델을 호출해 응답 메시지의 JSON 문자열을 돌려준다.

        Args:
            system_prompt: 시스템 지시문.
            user_content: 분석 자료(JSON 문자열).
            schema: 응답이 따라야 할 JSON 스키마.

        Returns:
            모델이 만든 JSON 문자열.

        Raises:
            RuntimeError: 연결 실패, HTTP 오류, 응답 형식 오류인 경우.
        """
        payload = self._build_payload(system_prompt, user_content, schema)
        return self._request(payload)

    def transcribe(self, instruction, audio, audio_format):
        """오디오 입력 모델로 음성을 글로 옮긴다.

        Args:
            instruction: 전사 지시문.
            audio: 음성 파일 바이트.
            audio_format: 파일 형식(mp3, m4a, wav).

        Returns:
            모델이 만든 텍스트.

        Raises:
            RuntimeError: 전사 모델 미설정, 연결 실패, HTTP·형식 오류인 경우.
        """
        if not self.config.audio_model:
            raise RuntimeError(NO_AUDIO_MODEL)
        encoded = base64.b64encode(audio).decode('ascii')
        payload = {
            'model': self.config.audio_model,
            'messages': [{'role': 'user', 'content': [
                {'type': 'text', 'text': instruction},
                {'type': 'input_audio',
                 'input_audio': {'data': encoded, 'format': audio_format}},
            ]}],
        }
        return self._request(payload)

    def _request(self, payload):
        """요청을 보내고 일시 오류는 한 번 다시 시도해 내용을 돌려준다."""
        for attempt in range(MAX_ATTEMPTS):
            is_last = attempt == MAX_ATTEMPTS - 1
            try:
                response = self._post(payload)
            except httpx.TransportError:
                if not is_last:
                    continue
                raise RuntimeError(CONNECTION_ERROR) from None
            if response.status_code in RETRYABLE_STATUS and not is_last:
                delay = _retry_delay(response)
                if delay > MAX_RETRY_DELAY_SECONDS:
                    raise RuntimeError(
                        f'호출 제한: {int(delay)}초 후 다시 분석해주세요.')
                time.sleep(delay)
                continue
            if response.status_code >= HTTP_ERROR_THRESHOLD:
                raise RuntimeError(
                    f'{self.provider_name} HTTP {response.status_code}: '
                    '키/무료 모델/호출 제한을 확인해주세요.')
            try:
                return response.json()['choices'][0]['message']['content']
            except (ValueError, KeyError, IndexError, TypeError):
                raise RuntimeError(FORMAT_ERROR) from None
        raise RuntimeError(CONNECTION_ERROR)


class GeminiClient(OpenRouterClient):
    """Google Gemini API(OpenAI 호환 주소)로 같은 요청을 보낸다.

    Gemini는 OpenRouter 전용 옵션(reasoning, provider)을 거절하므로
    추론 노력만 reasoning_effort로 보낸다. 나머지 동작은 같다.
    """

    api_url = GEMINI_API_URL
    provider_name = 'Gemini'

    def transcribe(self, instruction, audio, audio_format):
        """Gemini가 받는 형식(mp3·wav)인지 확인하고 전사한다.

        Raises:
            RuntimeError: 형식이 mp3·wav가 아니거나 호출이 실패한 경우.
        """
        if audio_format not in GEMINI_AUDIO_FORMATS:
            raise RuntimeError(GEMINI_FORMAT_ERROR)
        return super().transcribe(instruction, audio, audio_format)

    @staticmethod
    def _provider_options():
        """Gemini가 받는 요청 옵션."""
        return {'reasoning_effort': 'low'}


class ClaudeCliClient:
    """로그인된 Claude Code CLI(`claude -p`)로 구조화 JSON을 요청한다.

    도구·MCP·설정 파일을 끄고 시스템 지시문과 JSON 스키마만 넘긴다.
    CLI는 오디오를 받지 않으므로 전사는 GeminiClient에 맡긴다.

    Attributes:
        config: model(Claude 모델 별칭), api_key·audio_model(전사용 Gemini)을
            가진 설정 객체.
    """

    def __init__(self, config):
        """설정을 보관한다."""
        self.config = config

    def _command(self, prompt_file, schema):
        """Claude -p 실행 인자를 만든다.

        여러 줄 지시문은 Windows 명령줄(cmd.exe)에서 깨질 수 있으므로
        파일(--system-prompt-file)로 넘긴다.

        Args:
            prompt_file: 시스템 지시문을 담은 임시 파일 경로.
            schema: 응답 JSON 스키마.

        Returns:
            subprocess.run에 넘길 인자 목록.

        Raises:
            RuntimeError: claude 명령을 찾지 못한 경우.
        """
        executable = shutil.which(CLAUDE_COMMAND)
        if not executable:
            raise RuntimeError(NO_CLAUDE)
        return [executable, '-p', '--model', self.config.model,
                '--output-format', 'json', '--json-schema', json.dumps(schema),
                '--system-prompt-file', str(prompt_file), '--tools', '',
                '--strict-mcp-config', '--setting-sources', '',
                '--no-session-persistence', '--effort', 'low']

    def complete(self, system_prompt, user_content, schema):
        """CLI로 스키마에 맞춘 JSON 문자열을 받는다(실패 시 재시도 1회).

        Args:
            system_prompt: 시스템 지시문.
            user_content: 분석 자료(JSON 문자열). 표준 입력으로 넘긴다.
            schema: 응답이 따라야 할 JSON 스키마.

        Returns:
            모델이 만든 JSON 문자열.

        Raises:
            RuntimeError: CLI가 없거나 실행·로그인에 실패했거나(CLI_FAILED),
                결과 형식이 두 번 모두 틀린 경우(FORMAT_ERROR).
        """
        with tempfile.TemporaryDirectory() as folder:
            prompt_file = Path(folder) / 'system-prompt.txt'
            prompt_file.write_text(system_prompt, encoding='utf-8')
            command = self._command(prompt_file, schema)
            error = FORMAT_ERROR
            for _ in range(MAX_ATTEMPTS):
                result, error = self._run_once(command, user_content)
                if result is not None:
                    return result
        raise RuntimeError(error)

    @staticmethod
    def _run_once(command, user_content):
        """CLI를 한 번 실행해 (JSON 문자열 또는 None, 실패 문구)를 돌려준다."""
        try:
            finished = subprocess.run(
                command, input=user_content, capture_output=True,
                text=True, encoding='utf-8',
                timeout=CLAUDE_TIMEOUT_SECONDS, check=False)
        except subprocess.TimeoutExpired:
            return None, CONNECTION_ERROR
        except OSError:
            return None, CLI_FAILED
        try:
            output = json.loads(finished.stdout)
        except ValueError:
            return None, CLI_FAILED if finished.returncode else FORMAT_ERROR
        if not isinstance(output, dict) or output.get('is_error'):
            return None, CLI_FAILED
        if output.get('structured_output') is None:
            return None, FORMAT_ERROR
        return json.dumps(output['structured_output'],
                          ensure_ascii=False), None

    def transcribe(self, instruction, audio, audio_format):
        """음성 전사를 GeminiClient에 맡긴다.

        Args:
            instruction: 전사 지시문.
            audio: 음성 파일 바이트.
            audio_format: 파일 형식(mp3, wav).

        Returns:
            Gemini가 옮긴 텍스트.

        Raises:
            RuntimeError: Gemini 키·전사 모델이 없거나 호출이 실패한 경우.
        """
        if not self.config.api_key:
            raise RuntimeError(NO_AUDIO_MODEL)
        return GeminiClient(self.config).transcribe(instruction, audio,
                                                    audio_format)
