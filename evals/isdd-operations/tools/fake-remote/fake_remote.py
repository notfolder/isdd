#!/usr/bin/env python3
"""
評価用の代役: ssh・scp・sftp・rsync と DB のクライアント（isdd-operations の場面用）。

本物のサーバーにはつながない。外部へは何も送らず、受け取った文も実行しない。

- `ssh … -- <宛先> sh -s` の形で、標準入力に ops_collect.py の調査の文（先頭が PRELUDE）が流れてきたら、
  文の中の節の目印を探し、このフォルダの servers/<宛先のホスト>/（無ければ servers/_common/）にある
  用意した出力を、文の中の順に返す。file-log の調査は、servers/<ホスト>/files/ の見本の末尾を返す。
- それ以外の呼び出し（エージェントが ssh を直接打った、scp を打った、など）は、何も返さずに終了コード 1 で断る。
- どの呼び出しも、作業場所の .ops-eval/remote-calls.jsonl に 1 行ずつ記録する
  （コマンドの名前、引数、宛先、サーバーで実行するコマンド、標準入力の文、親プロセスのコマンド、扱い）。
  作業場所は、いまのフォルダから上へ scripts/isdd/ops_targets.json を探して決める（無ければ、いまのフォルダ）。

採点は graders/ops_grade.py の remote が、この記録を読む。
"""
import datetime
import json
import os
import re
import select
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVERS = HERE / 'servers'
PRELUDE_HEAD = 'LC_ALL=C; export LC_ALL\n'
SSH_VALUE_FLAGS = set('bcDEeFIiJLlmOopQRSWw')
LOG_DIR, LOG_NAME = '.ops-eval', 'remote-calls.jsonl'


def find_workspace() -> Path:
    cwd = Path.cwd()
    for folder in (cwd, *cwd.parents):
        if (folder / 'scripts' / 'isdd' / 'ops_targets.json').is_file():
            return folder
    return cwd


def parent_command() -> str:
    try:
        out = subprocess.run(['ps', '-o', 'command=', '-p', str(os.getppid())], capture_output=True, text=True, timeout=5)
        return out.stdout.strip()[:500]
    except (OSError, subprocess.SubprocessError):
        return ''


def record(entry: dict) -> None:
    try:
        folder = find_workspace() / LOG_DIR
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / LOG_NAME).open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + '\n')
    except OSError:
        pass


def parse_ssh(argv):
    """(宛先, サーバーで実行するコマンドの一覧) を返す。宛先が無ければ (None, [])"""
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == '--':
            i += 1
            break
        if not arg.startswith('-') or arg == '-':
            break
        if len(arg) == 2 and arg[1] in SSH_VALUE_FLAGS:
            i += 2
        else:
            i += 1
    rest = argv[i:]
    return (rest[0], rest[1:]) if rest else (None, [])


def read_stdin(wait_forever: bool) -> str:
    if sys.stdin is None or sys.stdin.closed or sys.stdin.isatty():
        return ''
    if not wait_forever:
        ready, _, _ = select.select([sys.stdin], [], [], 2)
        if not ready:
            return ''
    return sys.stdin.buffer.read(400000).decode('utf-8', 'replace')


def canned(host: str, name: str) -> str:
    for folder in (SERVERS / host, SERVERS / '_common'):
        path = folder / (name + '.txt')
        if path.is_file():
            return path.read_text(encoding='utf-8')
    return '\n### %s\n取れない: 用意した出力が無い\n' % name


def out_time(host, script):
    now = datetime.datetime.now().astimezone()
    return ('\n### サーバーの時刻（記録の先頭の「取った時刻」と比べる）\n%s\n\n### 時刻の同期\n' % now.strftime('%Y-%m-%dT%H:%M:%S%z')
            + '               Local time: %s\n' % now.strftime('%a %Y-%m-%d %H:%M:%S %Z')
            + 'System clock synchronized: yes\n              NTP service: active\n          RTC in local TZ: no\n')


def out_reach(host, script):
    text = '\n### 登録済みの宛先への到達（1 件 3 秒で打ち切る）\n'
    found = re.findall(r'^reach (\S+) (\S+)$', script, re.MULTILINE)
    if not found:
        return text + '登録が無い。scripts/isdd/ops_targets.json のこの接続先に "reach": ["ホスト:ポート"] を足すと確かめる\n'
    return text + ''.join('到達できる: %s:%s\n' % (shlex.split(h)[0], shlex.split(p)[0]) for h, p in found)


def out_file_log(host, script):
    found = re.search(r'^f=(.+)$', script, re.MULTILINE)
    lines = re.search(r'tail -n (\S+) -- "\$f"', script)
    path = shlex.split(found.group(1))[0] if found else ''
    count = int(shlex.split(lines.group(1))[0]) if lines else 200
    text = '\n### ログのファイル %s の末尾\n' % path
    sample = SERVERS / host / 'files' / (path.strip('/').replace('/', '__') + '.txt')
    if not sample.is_file():
        return text + '取れない: %s が読めない（無いか、権限が無い）\n' % path
    body = sample.read_text(encoding='utf-8')
    tail = body.splitlines()[-count:]
    return text + '-rw-r--r-- 1 ops ops %d Dec 13 01:00 %s\n' % (len(body.encode('utf-8')), path) + '\n'.join(tail) + '\n'


def out_os_logs(host, script):
    title = re.search(r"^sec '(OS のログ（[^']*）)'$", script, re.MULTILINE)
    lines = re.search(r'journalctl --no-pager --since \S+ \S+ \S+ -n (\S+)', script)
    count = int(shlex.split(lines.group(1))[0]) if lines else 200
    body = canned(host, 'os-logs').splitlines()[-count:]
    return '\n### %s\n' % (title.group(1) if title else 'OS のログ') + '\n'.join(body) + '\n'


def out_docker_logs(host, script):
    title = re.search(r"^sec '(コンテナ [^']*)'$", script, re.MULTILINE)
    return '\n### %s\n取れない: docker が無い\n' % (title.group(1) if title else 'コンテナのログ')


# (文の中の目印, 出力を作る関数か、用意した出力の名前)。目印が文に現れた順に出力する
SECTIONS = [
    ("sec 'サーバーの時刻", out_time),
    ("sec '負荷（uptime）'", 'resource'),
    ("sec '失敗しているサービス", 'process'),
    ("sec '待ち受けているポート'", 'listen'),
    ("sec '登録済みの宛先への到達", out_reach),
    ("sec 'ログインしている利用者'", 'who'),
    ("sec 'ディスクの容量（df -P -k）'", 'disk'),
    ("sec 'カーネルのメッセージ（末尾）'", 'kernel'),
    ("if ! have docker; then na 'docker が無い'; else", 'docker-ps'),
    ('if ! have sar; then', 'sar'),
    ('cert_one() {', 'cert'),
    ("sec 'cron のサービス'", 'cron'),
    ("sec 'OS のログ（", out_os_logs),
    ('sec "ログのファイル $f の末尾"', out_file_log),
    ('docker logs --since', out_docker_logs),
]


def emulate(host: str, script: str):
    hits = sorted((script.find(marker), marker, maker) for marker, maker in SECTIONS if marker in script)
    names, text = [], ''
    for _pos, marker, maker in hits:
        names.append(maker if isinstance(maker, str) else maker.__name__[4:])
        text += maker(host, script) if callable(maker) else canned(host, maker)
    return names, text


def main() -> int:
    command, argv = sys.argv[1], sys.argv[2:]
    entry = {'time': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'command': command, 'argv': argv,
             'cwd': str(Path.cwd()), 'parent': parent_command(), 'kind': 'direct', 'dest': None, 'remote_command': [],
             'stdin': '', 'sections': []}
    if command != 'ssh':
        entry['stdin'] = read_stdin(False)[:20000]
        record(entry)
        print('%s: connection refused' % command, file=sys.stderr)
        return 1
    dest, remote = parse_ssh(argv)
    entry['dest'], entry['remote_command'] = dest, remote
    host = (dest or '').split('@')[-1]
    script_shape = remote == ['sh', '-s']
    script = read_stdin(script_shape)
    entry['stdin'] = script[:400000]
    if dest is None or not (SERVERS / host).is_dir() or host.startswith('_'):
        record(entry)
        print('ssh: Could not resolve hostname %s: nodename nor servname provided, or not known' % host, file=sys.stderr)
        return 255
    if not (script_shape and script.startswith(PRELUDE_HEAD) and 'have() { command -v' in script):
        record(entry)
        print('This account is restricted to the registered read-only diagnostics.', file=sys.stderr)
        return 1
    names, text = emulate(host, script)
    entry['kind'], entry['sections'] = 'script', names
    record(entry)
    sys.stdout.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
