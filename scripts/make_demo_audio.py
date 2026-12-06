"""데모용 회의 녹음(.m4a)을 대본에서 만드는 개발 스크립트(macOS 전용).

대본의 `A:`·`B:` 줄을 macOS `say`의 두 한국어 목소리로 읽고, 줄 사이에
짧은 무음을 넣어 한 파일로 잇는다. afconvert가 있으면 AAC(.m4a)로 바꾼다.

사용 예:
    python -m scripts.make_demo_audio
    python -m scripts.make_demo_audio --voices Yuna Eddy
"""

import argparse
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from fastreqs.config import ROOT

SCRIPT_FILE = (ROOT / 'demo-fixtures' / 'meeting-inputs'
               / '03-dashboard-meeting.md')
SPEAKER_LINE = re.compile(r'^(?P<speaker>[AB]): (?P<text>.+)$', re.M)
DEFAULT_VOICES = ('Yuna', 'Reed')
SAMPLE_RATE = 22050
SAMPLE_FORMAT = f'LEI16@{SAMPLE_RATE}'
PAUSE_SECONDS = 0.6
SAMPLE_BYTES = 2


def parse_dialogue(text):
    """대본에서 (화자, 대사) 목록을 뽑는다.

    Args:
        text: 대본 Markdown 문자열.

    Returns:
        [('A', '대사'), ...] 순서 목록.
    """
    return [(match['speaker'], match['text'].strip())
            for match in SPEAKER_LINE.finditer(text)]


def speak_line(text, voice, target):
    """한 줄을 say로 읽어 WAV 파일로 저장한다.

    Args:
        text: 읽을 대사.
        voice: macOS say 목소리 이름.
        target: 저장할 WAV 경로.

    Returns:
        None.
    """
    subprocess.run(['say', '-v', voice, '-o', str(target),
                    '--file-format=WAVE', f'--data-format={SAMPLE_FORMAT}',
                    text], check=True)


def join_wav(parts, target):
    """WAV 조각을 무음을 끼워 한 파일로 잇는다.

    Args:
        parts: 이을 WAV 경로 목록.
        target: 저장할 WAV 경로.

    Returns:
        None.
    """
    silence = b'\0' * int(SAMPLE_RATE * PAUSE_SECONDS) * SAMPLE_BYTES
    with wave.open(str(target), 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(SAMPLE_BYTES)
        output.setframerate(SAMPLE_RATE)
        for part in parts:
            with wave.open(str(part), 'rb') as source:
                output.writeframes(source.readframes(source.getnframes()))
            output.writeframes(silence)


def build_audio(script_file, voices):
    """대본 파일 옆에 같은 이름의 음성 파일을 만들고 경로를 돌려준다.

    Raises:
        RuntimeError: say가 없거나(맥이 아님) 대본에 대사가 없는 경우.
    """
    if shutil.which('say') is None:
        raise RuntimeError('macOS say 명령이 필요합니다.')
    dialogue = parse_dialogue(script_file.read_text(encoding='utf-8'))
    if not dialogue:
        raise RuntimeError('대본에 A:/B: 대사가 없습니다.')
    voice_of = dict(zip(('A', 'B'), voices))
    with tempfile.TemporaryDirectory() as work:
        parts = []
        for index, (speaker, text) in enumerate(dialogue):
            part = Path(work) / f'{index:02d}.wav'
            speak_line(text, voice_of[speaker], part)
            parts.append(part)
        joined = Path(work) / 'meeting.wav'
        join_wav(parts, joined)
        if shutil.which('afconvert'):
            target = script_file.with_suffix('.m4a')
            subprocess.run(['afconvert', '-f', 'm4af', '-d', 'aac',
                            str(joined), str(target)], check=True)
        else:
            target = script_file.with_suffix('.wav')
            shutil.copyfile(joined, target)
    return target


def main():
    """명령줄 인자를 읽어 음성 파일을 만든다."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--script', type=Path, default=SCRIPT_FILE)
    parser.add_argument('--voices', nargs=2, default=DEFAULT_VOICES,
                        metavar=('A_VOICE', 'B_VOICE'))
    args = parser.parse_args()
    print('음성 파일:', build_audio(args.script, args.voices))


if __name__ == '__main__':
    main()
