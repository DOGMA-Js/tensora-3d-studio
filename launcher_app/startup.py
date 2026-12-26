"""Windows startup feedback. Never include a launch URL, cookie or exception text."""
import os
import time


class LaunchError(SystemExit):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(MESSAGES[reason])


MESSAGES = {
    'busy': '이전 실행기에서 생성, 저장 또는 리깅 작업을 처리하고 있습니다.\n작업이 끝나면 바로가기를 다시 실행해 주세요.',
    'changed': '실행 중인 스튜디오가 변경되었습니다. 다른 창을 보호하기 위해 재시작을 중단했습니다.\n잠시 후 같은 바로가기를 다시 실행해 주세요.',
    'other': '이 폴더의 실행기가 다른 포트나 다른 버전으로 실행 중입니다.\n기존 창에서 작업을 저장한 뒤 설정에서 실행기 종료를 눌러 주세요.',
    'session': '현재 Windows 계정으로 기존 실행기를 확인할 수 없습니다.\n처음 실행한 계정에서 스튜디오를 종료한 뒤 다시 실행해 주세요.',
    'stop': '이전 실행기의 종료를 확인하지 못했습니다.\n작업을 강제로 종료하지 않았습니다. 잠시 후 다시 실행해 주세요.',
    'port': '다른 프로그램이 이 스튜디오의 포트를 사용 중입니다.\n다른 스튜디오가 열려 있다면 작업을 저장하고 설정에서 실행기를 종료해 주세요.',
    'timeout': '실행기 준비 시간이 2분을 넘었습니다. 작업 기록을 확인하는 중일 수 있습니다.\n잠시 후 바로가기를 다시 실행해 주세요.',
    'browser': '실행기는 준비됐지만 창을 열 수 없습니다.\n어사이드 또는 WebGL 2를 지원하는 브라우저가 실행되는지 확인해 주세요.',
    'server': '스튜디오 서버가 시작되지 않았습니다.\n설치 폴더와 저장 공간을 확인해 주세요. 자세한 기록은 logs\\server.log에 있습니다.',
    'files': '스튜디오의 필수 파일을 읽거나 기록할 수 없습니다.\n전체 압축을 풀었는지, 이 폴더에 쓰기 권한이 있는지 확인해 주세요.',
}


def _dialog(message, flags):
    if os.name != 'nt':
        return 0
    try:
        import ctypes
        box = ctypes.WinDLL('user32').MessageBoxW
        box.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
        box.restype = ctypes.c_int
        return box(None, message, 'TENSORA 3D Studio', flags | 0x10000 | 0x40000)
    except (AttributeError, OSError):
        return 0


def confirm_restart(port):
    # Yes/No with No as the default. Closing the prompt must never stop a job.
    text = (f'스튜디오 파일이 바뀌었지만 이전 실행기가 남아 있습니다. (포트 {port})\n\n'
            '이전 실행기를 종료하고 새 버전으로 열까요?\n'
            '기존 창에서 저장하지 않은 편집은 사라질 수 있습니다.\n\n'
            '저장할 작업이 있으면 먼저 “아니요”를 선택해 주세요.\n'
            '서버에서 진행 중인 작업은 강제로 중단하지 않습니다.')
    result = _dialog(text, 0x04 | 0x30 | 0x100)
    if result == 0:
        raise LaunchError('other')
    return result == 6


def report(base, port, reason, plain_local):
    text = MESSAGES[reason]
    path = base/'logs'/'launcher-error.log'
    written = False
    try:
        if plain_local(path.parent, directory=True):
            exists = os.path.lexists(path)
            if not exists or plain_local(path):
                with path.open('a' if exists else 'x', encoding='utf-8') as stream:
                    stream.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")}  port={port}  {reason}  '
                                 + text.replace('\n', ' ') + '\n')
                written = True
    except OSError:
        pass
    note = f'\n\n오류 기록  {path}' if written else ''
    message = f'{text}\n\n포트 {port}  ·  오류 코드 {reason}{note}'
    if _dialog(message, 0x10):
        return 74
    # Let the batch runner provide the fallback if native UI is unavailable.
    print(message, flush=True)
    return 1
