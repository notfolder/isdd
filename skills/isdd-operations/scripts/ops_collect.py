#!/usr/bin/env python3
"""
Ops Collect Script

目的:
  検証環境・本番環境のサーバーを、開発サーバーから ssh でつないで読むだけで調べ、結果を記録のファイルに書きます
  （isdd-operations の調査）。プロジェクトのルートで実行します。
  サーバーにはファイルを置きません。決まった調査の文（POSIX の sh）を `ssh <宛先> sh -s` の標準入力に流します。
  サーバーの設定・データ・プロセスを変えるコマンドは、どの調査にも入っていません。

使用方法:
  python3 ops_collect.py list
      登録済みの接続先と、調査の名前の一覧を出す。
  python3 ops_collect.py check-targets
      接続先の登録のファイル（scripts/isdd/ops_targets.json）の形を検査する。
  python3 ops_collect.py run <接続先の名前> <調査の名前> --out <フォルダ> [--since 30m] [--lines 200]
        [--container <名前>] [--file <ログのファイル>] [--priority err] [--metrics <CSV>]
        [--timeout 60] [--max-lines 2000] [--max-bytes 200000]
      調査を 1 つ実行し、記録を <フォルダ> の下のファイルに書く。標準出力には、ファイルの場所・行数・
      切ったかどうか・伏せた件数だけを出す（ログの中身は出さない）。
  python3 ops_collect.py trend --metrics <CSV> [--target <接続先の名前>] [--mount <マウント先>]
      --metrics でためたディスクの使用率から、いまの傾きで 100% に達する日を見積もる。

接続先の登録（scripts/isdd/ops_targets.json）:
  {"hosts": {"web1": {"env": "本番", "ssh": "ops@web1.example.com", "port": 22,
                      "log_files": ["/var/log/app/app.log"], "containers": ["web"],
                      "reach": ["db.internal:5432"], "cert_files": ["/etc/ssl/certs/app.pem"]}},
   "databases": {...}}
  env は「本番」か「検証」。port・log_files・containers・reach・cert_files は省ける。
  databases は ops_db.py が使い、このスクリプトは読まない。
  登録に無い接続先・コンテナ・ログのファイルは受け付けない。任意のホストと任意のコマンドは引数で渡せない。

調査の名前:
  resource / disk / sar / process / kernel / network / time / cert / cron / docker-ps /
  docker-logs（--container・--since・--lines が必須）/ os-logs（--since・--lines が必須）/
  file-log（--file が必須）/ snapshot（再起動で消える情報をまとめて 1 回で取る）
  サーバーにコマンドが無い調査は、その部分だけ「取れない」と理由を記録に書いて続ける。
  du と find は、どの調査でも実行しない。

記録の扱い:
  先頭に、取った時刻（タイムゾーン付き）・接続先の名前と環境・調査の名前・サーバーで実行した文を入れる。
  メールアドレス、トークンらしい長い英数字、名前=値 の形の秘密の値、Authorization と Cookie のヘッダーを伏せ、
  行数とバイト数の上限で切る。伏せる処理は形で探すだけなので、伏せきれない値が残ることがある。

終了コード:
  0: 成功（trend で「見積もれない」と出した場合を含む）
  1: 接続できない・時間の上限を超えた・登録のファイルに誤りがある（check-targets）
  2: 引数か登録の誤りで、サーバーにつながずに断った
"""

import argparse
import csv
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

TARGETS = 'scripts/isdd/ops_targets.json'
ENVS = ('本番', '検証')
NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$')
SSH_RE = re.compile(r'^(?:[A-Za-z_][A-Za-z0-9_.-]{0,31}@)?[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$')
PATH_RE = re.compile(r'^/[A-Za-z0-9_.@%+/-]{1,254}$')
REACH_RE = re.compile(r'^([A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?):([0-9]{1,5})$')
SINCE_RE = re.compile(r'^([1-9][0-9]{0,3})([mhd])$')
INT_RE = re.compile(r'^[1-9][0-9]{0,8}$')
PRIORITIES = ('emerg', 'alert', 'crit', 'err', 'warning', 'notice', 'info', 'debug')
HOST_KEYS = ('env', 'ssh', 'port', 'log_files', 'containers', 'reach', 'cert_files')
LINES_MAX = 5000
DEFAULT_LINES = 200
METRICS_HEADER = ['datetime', 'target', 'mount', 'used_percent']
DF_SECTION = 'ディスクの容量（df -P -k）'
PSEUDO_FS = ('tmpfs', 'devtmpfs', 'udev', 'none', 'overlay', 'shm', 'devfs', 'map', 'proc', 'sysfs')
TREND_MIN_HOURS = 24
MASK = '[伏せた]'


class Refuse(Exception):
    """サーバーにつながずに断る理由（直し方を含む文）"""


# ---------------------------------------------------------------- 登録のファイル

def valid_path(value) -> bool:
    return isinstance(value, str) and bool(PATH_RE.match(value)) and '..' not in value.split('/') and '//' not in value


def target_errors(data) -> Tuple[List[str], List[str]]:
    """登録のファイルの中身を検査し、(誤り, 警告) を返す"""
    errors: List[str] = []
    warnings: List[str] = []
    if not isinstance(data, dict) or not isinstance(data.get('hosts'), dict):
        return ['いちばん外側を {"hosts": {"<接続先の名前>": {...}}} の形にする'], warnings
    if not data['hosts']:
        errors.append('hosts に接続先が 1 つも無い。{"<名前>": {"env": "検証", "ssh": "user@host"}} の形で足す')
    for name, host in data['hosts'].items():
        where = 'hosts の「%s」' % name
        if not NAME_RE.match(name):
            errors.append('%s: 接続先の名前は、英数字で始まる 63 文字以内の英数字・「_」「.」「-」にする' % where)
        if not isinstance(host, dict):
            errors.append('%s: 値を {"env": ..., "ssh": ...} の形にする' % where)
            continue
        if host.get('env') not in ENVS:
            errors.append('%s: env を「本番」か「検証」にする（いまの値: %r）' % (where, host.get('env')))
        ssh = host.get('ssh')
        if not isinstance(ssh, str) or not SSH_RE.match(ssh):
            errors.append('%s: ssh を「利用者@ホスト」か「ホスト」の形にする。空白・記号・先頭の「-」は使えない。'
                          'ssh のオプションが要るときは、開発サーバーの ~/.ssh/config に書く' % where)
        port = host.get('port')
        if port is not None and not (isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535):
            errors.append('%s: port を 1〜65535 の整数にする' % where)
        for key, label, ok in (
                ('log_files', '「/」で始まる絶対パス（英数字と _ . @ % + / - だけ。「..」は使えない）', valid_path),
                ('cert_files', '「/」で始まる絶対パス（英数字と _ . @ % + / - だけ。「..」は使えない）', valid_path),
                ('containers', '英数字で始まる英数字・「_」「.」「-」の名前',
                 lambda v: isinstance(v, str) and bool(NAME_RE.match(v))),
                ('reach', '「ホスト:ポート」の形', lambda v: isinstance(v, str) and reach_parts(v) is not None)):
            values = host.get(key, [])
            if not isinstance(values, list):
                errors.append('%s: %s を配列（["...", "..."]）にする' % (where, key))
                continue
            for value in values:
                if not ok(value):
                    errors.append('%s: %s の %r を、%sにする' % (where, key, value, label))
        for key in host:
            if key not in HOST_KEYS:
                warnings.append('%s: 「%s」はこのスクリプトが読まない項目（綴りの誤りでないかを確かめる）' % (where, key))
    return errors, warnings


def reach_parts(value: str) -> Optional[Tuple[str, str]]:
    found = REACH_RE.match(value)
    if not found or not 1 <= int(found.group(2)) <= 65535:
        return None
    return found.group(1), found.group(2)


def read_targets(root: Path) -> dict:
    path = root / TARGETS
    if not path.is_file():
        raise Refuse('接続先の登録のファイル %s が無い。プロジェクトのルートで実行しているかを確かめる。'
                     '無ければ、{"hosts": {"<名前>": {"env": "検証", "ssh": "user@host", "log_files": [], "containers": []}}} '
                     'の形で作る（接続先を決めるのは人）' % TARGETS)
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, OSError) as err:
        raise Refuse('%s を JSON として読めない（%s）。カンマと引用符を直す' % (TARGETS, err))


def load_hosts(root: Path) -> Dict[str, dict]:
    data = read_targets(root)
    errors, _ = target_errors(data)
    if errors:
        raise Refuse('%s に誤りが %d 件ある。`check-targets` で一覧を出して直す。1 件目: %s' % (TARGETS, len(errors), errors[0]))
    return data['hosts']


# ---------------------------------------------------------------- サーバーで実行する文

PRELUDE = """\
LC_ALL=C; export LC_ALL
PATH="$PATH:/usr/sbin:/sbin"; export PATH
exec 2>&1
have() { command -v "$1" >/dev/null 2>&1; }
sec() { echo; echo "### $1"; }
na() { echo "取れない: $1"; }
"""

TOP_PS = """\
top_ps() {
  o=$(ps -eo pid,user,pcpu,pmem,rss,etime,comm --sort="$1" 2>/dev/null)
  if [ -n "$o" ]; then printf '%s\\n' "$o" | head -n "$2"
  else ps -eo pid,user,pcpu,pmem,rss,etime,comm | head -n "$2"; echo '（この ps は並べ替えができないので、並べ替えていない）'; fi
}
"""


def q(value) -> str:
    return shlex.quote(str(value))


def sh_resource(host: dict, opt: dict) -> str:
    return TOP_PS + """\
sec '負荷（uptime）'
if have uptime; then uptime; elif [ -r /proc/loadavg ]; then cat /proc/loadavg; else na 'uptime が無く、/proc/loadavg も読めない'; fi
sec 'メモリ（MB）'
if have free; then free -m; elif [ -r /proc/meminfo ]; then head -n 5 /proc/meminfo; else na 'free が無く、/proc/meminfo も読めない'; fi
sec 'CPU（vmstat、1 秒おきに 3 回）'
if have vmstat; then vmstat 1 3; else na 'vmstat が無い'; fi
sec 'CPU を多く使うプロセス（コマンドの引数は出さない）'
if have ps; then top_ps -pcpu 15; else na 'ps が無い'; fi
sec 'メモリを多く使うプロセス（コマンドの引数は出さない）'
if have ps; then top_ps -rss 15; else na 'ps が無い'; fi
"""


def sh_disk(host: dict, opt: dict) -> str:
    return """\
sec %s
if have df; then df -P -k; else na 'df が無い'; fi
sec 'inode（df -P -i）'
if have df; then df -P -i || na 'この df は -i で inode を出せない'; else na 'df が無い'; fi
""" % q(DF_SECTION)


def sh_sar(host: dict, opt: dict) -> str:
    return """\
sar_part() {
  o=$(sar "$1" 2>&1); if [ $? -ne 0 ] || [ -z "$o" ]; then return 1; fi
  if [ "$(printf '%%s\\n' "$o" | wc -l)" -gt $((%(n)s + 3)) ]; then
    printf '%%s\\n' "$o" | head -n 3; echo '（途中を省いた。下は末尾の %(n)s 行）'
  fi
  printf '%%s\\n' "$o" | tail -n %(n)s
}
if ! have sar; then
  na 'sar が無い（sysstat が入っていない）。CPU・メモリ・容量の履歴は、このサーバーからは取れない。容量の傾きは、disk の調査に --metrics を付けて値をためて、trend で見積もる。sysstat を入れるかどうかは人が決める'
else
  sec 'CPU の履歴（sar -u、今日の分）'
  sar_part -u || na "sar -u の記録が読めない（sysstat の記録の採取が動いていない可能性がある）: $o"
  sec 'メモリの履歴（sar -r、今日の分）'
  sar_part -r || na "sar -r の記録が読めない: $o"
  sec '容量の履歴（sar -F、今日の分）'
  sar_part -F || na "容量の履歴が無い（sar -F の応答: $o）。sysstat の記録の設定（/etc/sysstat/sysstat か /etc/default/sysstat の SADC_OPTIONS）に -S XDISK を足すと、足したあとの履歴が残る。設定を変えるのは人。それまでは、disk の調査に --metrics を付けて値をためて、trend で傾きを見る"
fi
""" % {'n': q(opt['lines'])}


def sh_process(host: dict, opt: dict) -> str:
    return """\
sec '失敗しているサービス（systemctl --failed）'
if have systemctl; then
  systemctl --failed --no-pager --no-legend
  echo '（上に行が無ければ、失敗しているサービスは無い）'
  sec '動いているサービス'
  systemctl list-units --type=service --state=running --no-pager --no-legend | head -n %(n)s
else na 'systemctl が無い（systemd を使っていない）。下のプロセスの一覧で見る'; fi
if have ps; then
  sec 'プロセスの状態ごとの数（STAT の 1 文字目。Z は終了したのに親が回収していないプロセス）'
  ps -eo stat= | cut -c1 | sort | uniq -c
  sec 'プロセスの一覧（コマンドの引数は出さない）'
  ps -eo pid,ppid,user,stat,etime,comm | head -n %(n)s
else na 'ps が無い'; fi
""" % {'n': q(opt['lines'])}


def sh_kernel(host: dict, opt: dict) -> str:
    return """\
sec 'カーネルのメッセージ（末尾）'
k=''
if have dmesg; then k=$(dmesg -T 2>/dev/null); [ -n "$k" ] || k=$(dmesg 2>/dev/null); fi
if [ -z "$k" ] && have journalctl; then k=$(journalctl -k --no-pager -n %(n)s 2>/dev/null); fi
if [ -z "$k" ]; then
  na 'dmesg が読めず（コマンドが無いか、権限が無い）、journalctl -k でも取れない。読める権限の利用者で接続するかどうかは人が決める'
else
  printf '%%s\\n' "$k" | tail -n %(n)s
  sec 'メモリ不足の強制終了・ディスクのエラーなどの行（読めた全体から抜き出した末尾 50 行）'
  printf '%%s\\n' "$k" | grep -i -E 'out of memory|oom-kill|oom_reaper|killed process|segfault|i/o error|blocked for more than|call trace|remounting filesystem read-only' | tail -n 50
  echo '（上に行が無ければ、当てはまる行は無い）'
fi
""" % {'n': q(opt['lines'])}


SH_LISTEN = """\
sec '待ち受けているポート'
if have ss; then ss -lntu; elif have netstat; then netstat -lntu 2>/dev/null || netstat -an | grep -i listen; else na 'ss も netstat も無い'; fi
"""


def sh_network(host: dict, opt: dict) -> str:
    text = SH_LISTEN + """\
reach() {
  if have nc; then
    if nc -z -w 3 "$1" "$2" >/dev/null 2>&1; then echo "到達できる: $1:$2"; else echo "到達できない: $1:$2"; fi
  else na "nc が無いので、$1:$2 への到達を確かめられない"; fi
}
sec '登録済みの宛先への到達（1 件 3 秒で打ち切る）'
"""
    reach = host.get('reach', [])
    if not reach:
        return text + "echo %s\n" % q('登録が無い。%s のこの接続先に "reach": ["ホスト:ポート"] を足すと確かめる' % TARGETS)
    for value in reach:
        name, port = reach_parts(value)
        text += 'reach %s %s\n' % (q(name), q(port))
    return text


def sh_time(host: dict, opt: dict) -> str:
    return """\
sec 'サーバーの時刻（記録の先頭の「取った時刻」と比べる）'
date '+%Y-%m-%dT%H:%M:%S%z'
sec '時刻の同期'
found=0
if have timedatectl; then timedatectl; found=1; fi
if have chronyc; then chronyc tracking; found=1; fi
if have ntpq; then ntpq -pn; found=1; fi
if [ "$found" -eq 0 ]; then na 'timedatectl・chronyc・ntpq のどれも無い'; fi
"""


def sh_cert(host: dict, opt: dict) -> str:
    text = """\
count=0
cert_one() {
  count=$((count + 1))
  if [ ! -r "$1" ]; then na "$1 が読めない（無いか、権限が無い）"; return; fi
  echo "--- $1"
  openssl x509 -noout -subject -enddate -in "$1"
  if openssl x509 -noout -checkend 2592000 -in "$1" >/dev/null 2>&1; then echo '期限まで 30 日より長い'
  else echo '注意: 30 日以内に期限が切れる（または、もう切れている・証明書として読めない）'; fi
}
sec '証明書の期限'
if ! have openssl; then na 'openssl が無い'; else
"""
    for path in host.get('cert_files', []):
        text += '  cert_one %s\n' % q(path)
    return text + """\
  for f in /etc/letsencrypt/live/*/cert.pem; do if [ -e "$f" ]; then cert_one "$f"; fi; done
  if [ "$count" -eq 0 ]; then echo %s; fi
fi
""" % q('調べる証明書が無い。%s のこの接続先に "cert_files": ["/証明書のファイル"] を足すと調べる' % TARGETS)


def sh_cron(host: dict, opt: dict) -> str:
    return """\
sec 'cron のサービス'
if have systemctl; then for u in cron crond; do echo "$u: $(systemctl is-active "$u" 2>&1)"; done; else na 'systemctl が無い'; fi
sec '接続した利用者の crontab'
if have crontab; then crontab -l; else na 'crontab が無い'; fi
sec 'システムの cron の登録（ファイルの名前と更新日時だけ）'
ls -l /etc/crontab /etc/cron.d /etc/cron.hourly /etc/cron.daily /etc/cron.weekly /etc/cron.monthly
sec 'タイマー（systemctl list-timers）'
if have systemctl; then systemctl list-timers --all --no-pager | head -n %(n)s; else na 'systemctl が無い'; fi
""" % {'n': q(opt['lines'])}


def sh_docker_ps(host: dict, opt: dict) -> str:
    text = """\
if ! have docker; then na 'docker が無い'; else
  sec 'コンテナの一覧（止まっているものを含む）'
  docker ps -a --format %s | head -n %s
  sec '登録済みのコンテナの状態と終了コード（環境変数は読まない）'
""" % (q('table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.RunningFor}}\t{{.Ports}}'), q(opt['lines']))
    template = ('{{.Name}} 状態={{.State.Status}} 終了コード={{.State.ExitCode}} メモリ不足で強制終了={{.State.OOMKilled}} '
                '再起動の回数={{.RestartCount}} 開始={{.State.StartedAt}} 終了={{.State.FinishedAt}} エラー={{.State.Error}}')
    containers = host.get('containers', [])
    for name in containers:
        text += '  docker inspect --format %s %s\n' % (q(template), q(name))
    if not containers:
        text += '  echo %s\n' % q('登録が無い。%s のこの接続先に "containers": ["名前"] を足すと調べる' % TARGETS)
    return text + """\
  sec 'コンテナが使っている CPU とメモリ'
  docker stats --no-stream --format %s | head -n %s
fi
""" % (q('table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}'), q(opt['lines']))


def sh_docker_logs(host: dict, opt: dict) -> str:
    return """\
sec %s
if have docker; then docker logs --since %s --tail %s --timestamps %s; else na 'docker が無い'; fi
""" % (q('コンテナ %s のログ（直近 %d 分、末尾 %d 行まで）' % (opt['container'], opt['minutes'], opt['lines'])),
       q('%dm' % opt['minutes']), q(opt['lines']), q(opt['container']))


def sh_os_logs(host: dict, opt: dict) -> str:
    priority = ' -p %s' % q(opt['priority']) if opt.get('priority') else ''
    return """\
sec %(title)s
if have journalctl; then journalctl --no-pager --since %(since)s -n %(n)s%(p)s
elif [ -r /var/log/syslog ]; then echo '（journalctl が無いので /var/log/syslog の末尾を出す。期間と重要度では絞っていない）'; tail -n %(n)s /var/log/syslog
elif [ -r /var/log/messages ]; then echo '（journalctl が無いので /var/log/messages の末尾を出す。期間と重要度では絞っていない）'; tail -n %(n)s /var/log/messages
else na 'journalctl が無く、/var/log/syslog と /var/log/messages も読めない（無いか、権限が無い）'; fi
""" % {'title': q('OS のログ（直近 %d 分、末尾 %d 行まで）' % (opt['minutes'], opt['lines'])),
       'since': q('%d min ago' % opt['minutes']), 'n': q(opt['lines']), 'p': priority}


def sh_file_log(host: dict, opt: dict) -> str:
    return """\
f=%s
sec "ログのファイル $f の末尾"
if [ -r "$f" ]; then ls -l -- "$f"; tail -n %s -- "$f"; else na "$f が読めない（無いか、権限が無い）"; fi
""" % (q(opt['file']), q(opt['lines']))


def sh_snapshot(host: dict, opt: dict) -> str:
    return (sh_time(host, opt) + sh_resource(host, opt) + sh_process(host, opt) + SH_LISTEN + """\
sec 'ログインしている利用者'
if have who; then who; else na 'who が無い'; fi
""" + sh_disk(host, opt) + sh_kernel(host, opt) + sh_docker_ps(host, opt))


# 名前 → (説明, 文を作る関数, 必須の引数)
PROBES: Dict[str, Tuple[str, Callable[[dict, dict], str], Tuple[str, ...]]] = {
    'resource': ('CPU・メモリ・負荷のいまの値', sh_resource, ()),
    'disk': ('ディスクの容量と inode（df。du と find は行わない）', sh_disk, ()),
    'sar': ('CPU・メモリ・容量の履歴（sysstat）', sh_sar, ()),
    'process': ('サービスとプロセスの状態', sh_process, ()),
    'kernel': ('カーネルのメッセージ（メモリ不足の強制終了など）', sh_kernel, ()),
    'network': ('待ち受けポートと、登録済みの宛先（reach）への到達', sh_network, ()),
    'time': ('時刻の同期', sh_time, ()),
    'cert': ('証明書の期限（登録済みの cert_files と /etc/letsencrypt/live）', sh_cert, ()),
    'cron': ('cron とタイマーの状態', sh_cron, ()),
    'docker-ps': ('コンテナの状態と終了コード（環境変数の値は出さない）', sh_docker_ps, ()),
    'docker-logs': ('登録済みのコンテナのログ', sh_docker_logs, ('--container', '--since', '--lines')),
    'os-logs': ('OS のログ（journalctl。無ければ /var/log）', sh_os_logs, ('--since', '--lines')),
    'file-log': ('登録済みのログのファイルの末尾', sh_file_log, ('--file',)),
    'snapshot': ('再起動で消える情報（時刻・負荷・プロセス・ポート・ディスク・カーネル・コンテナ）を 1 回で取る', sh_snapshot, ()),
}


def build_script(probe: str, host: dict, opt: dict) -> str:
    return PRELUDE + PROBES[probe][1](host, opt) + 'exit 0\n'


# ---------------------------------------------------------------- 引数の検査

def parse_since(value: Optional[str]) -> Optional[int]:
    """--since の値（30m、2h、1d）を分に直す"""
    if value is None:
        return None
    found = SINCE_RE.match(value)
    if not found:
        raise Refuse('--since の値 %r は受け付けない。数字と単位 1 文字（m = 分、h = 時間、d = 日）で書く（例: 30m、2h、1d）' % value)
    return int(found.group(1)) * {'m': 1, 'h': 60, 'd': 1440}[found.group(2)]


def parse_int(flag: str, value: Optional[str], low: int, high: int) -> Optional[int]:
    if value is None:
        return None
    if not INT_RE.match(value) or not low <= int(value) <= high:
        raise Refuse('%s の値 %r は受け付けない。%d〜%d の整数で書く' % (flag, value, low, high))
    return int(value)


def registered(flag: str, value: Optional[str], allowed: List[str], key: str, host_name: str) -> Optional[str]:
    if value is None:
        return None
    if value not in allowed:
        raise Refuse('%s の値 %r は、接続先「%s」の %s に登録が無い。登録済み: %s。'
                     '読んでよいものを %s に足すのは人（登録に無いものは読まない）'
                     % (flag, value, host_name, key, '、'.join(allowed) or '（なし）', TARGETS))
    return value


def run_options(args, host_name: str, host: dict) -> dict:
    need = PROBES[args.probe][2]
    given = {'--container': args.container, '--since': args.since, '--lines': args.lines, '--file': args.file}
    missing = [flag for flag in need if given[flag] is None]
    if missing:
        raise Refuse('調査「%s」には %s が必須。%s'
                     % (args.probe, '・'.join(missing),
                        '期間と行数の上限を付けずにログを読まない（例: --since 30m --lines 200）' if '--since' in missing or '--lines' in missing
                        else '`list` で登録済みの名前を確かめて付ける'))
    for flag, probes in (('--container', ('docker-logs',)), ('--file', ('file-log',)),
                         ('--since', ('docker-logs', 'os-logs')), ('--priority', ('os-logs',))):
        if getattr(args, flag[2:]) is not None and args.probe not in probes:
            raise Refuse('%s は調査「%s」では使えない（使える調査: %s）。外して実行する' % (flag, args.probe, '、'.join(probes)))
    if args.priority is not None and args.priority not in PRIORITIES:
        raise Refuse('--priority の値 %r は受け付けない。%s のどれかにする' % (args.priority, ' / '.join(PRIORITIES)))
    return {
        'container': registered('--container', args.container, host.get('containers', []), 'containers', host_name),
        'file': registered('--file', args.file, host.get('log_files', []), 'log_files', host_name),
        'minutes': parse_since(args.since),
        'lines': parse_int('--lines', args.lines, 1, LINES_MAX) or DEFAULT_LINES,
        'priority': args.priority,
    }


# ---------------------------------------------------------------- 伏せる処理

SECRET_WORDS = r'(?:password|passwd|passphrase|pwd|secret|token|credential|api[_-]?key|access[_-]?key|private[_-]?key|key)'
REDACTIONS: List[Tuple[str, 're.Pattern', str]] = [
    ('Authorization のヘッダー',
     re.compile(r'''(?i)\b((?:proxy-)?authorization["']?\s*[:=]\s*["']?)(?:(?:bearer|basic|digest|token|negotiate)\s+)?[^\s"',;]+'''),
     r'\1' + MASK),
    ('トークン', re.compile(r'(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}'), r'\1' + MASK),
    ('URL の中のパスワード', re.compile(r'(://[^\s/:@]+:)[^\s/@]+(@)'), r'\1' + MASK + r'\2'),
    ('名前=値 の形の秘密の値',
     re.compile(r'''(?i)([A-Za-z0-9_.-]*%s[A-Za-z0-9_.-]*["']?\s*[=:]\s*)(?!\[伏せた\])("[^"]*"|'[^']*'|[^\s,;&]+)''' % SECRET_WORDS),
     r'\1' + MASK),
    # pass・pw は、「_」「.」「-」で区切った 1 語のときだけ（passed や bypass は伏せない）
    ('名前=値 の形の秘密の値',
     re.compile(r'''(?i)((?<![A-Za-z0-9])(?:[A-Za-z0-9]+[_.-])*(?:pass|pw)(?:[_.-][A-Za-z0-9]+)*["']?\s*[=:]\s*)(?!\[伏せた\])("[^"]*"|'[^']*'|[^\s,;&]+)'''),
     r'\1' + MASK),
    ('Cookie のヘッダー', re.compile(r'''(?i)\b((?:set-)?cookie["']?\s*[:=]\s*)[^\r\n]+'''), r'\1' + MASK),
    ('メールアドレス',
     re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*'
                r'\.(?!(?:service|socket|timer|target|mount|slice|scope|device|path)\b)[A-Za-z]{2,}'),
     MASK),
    ('トークン', re.compile(r'\b(?:ghp|gho|ghs|glpat|xox[abpr]|sk|AKIA)[-_][-_A-Za-z0-9]{16,}|\bAKIA[A-Z0-9]{16}\b'), MASK),
    ('トークン', re.compile(r'(?<![A-Za-z0-9_-])(?=[A-Za-z0-9_-]*[0-9])(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])'), MASK),
]


def redact(text: str) -> Tuple[str, Dict[str, int]]:
    counts: Dict[str, int] = {}
    for label, pattern, replacement in REDACTIONS:
        text, n = pattern.subn(replacement, text)
        if n:
            counts[label] = counts.get(label, 0) + n
    return text, counts


def cut(text: str, max_lines: int, max_bytes: int, partial: bool = False) -> Tuple[str, List[str]]:
    """行数とバイト数の上限で先頭側を残し、(残した文, 切ったことの説明) を返す。partial は、受け取りを途中でやめたとき"""
    notes: List[str] = []
    was = '受け取った分は' if partial else 'もとは'
    lines = text.splitlines()
    if len(lines) > max_lines:
        notes.append('行数の上限（%d 行）で切った。%s %d 行で、先頭の %d 行だけを残した' % (max_lines, was, len(lines), max_lines))
        lines = lines[:max_lines]
    body = '\n'.join(lines)
    raw = body.encode('utf-8')
    if len(raw) > max_bytes:
        notes.append('バイト数の上限（%d バイト）で切った。行数で切ったあとの %d バイトのうち、先頭側だけを残した' % (max_bytes, len(raw)))
        body = raw[:max_bytes].decode('utf-8', 'ignore')
    return body, notes


# ---------------------------------------------------------------- ssh の実行

def ssh_command(host: dict, connect_timeout: int) -> List[str]:
    cmd = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=%d' % connect_timeout,
           '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=2']
    if host.get('port'):
        cmd += ['-p', str(host['port'])]
    return cmd + ['--', host['ssh'], 'sh', '-s']


def run_ssh(cmd: List[str], script: str, timeout: int, raw_limit: int) -> Tuple[Optional[int], bytes, str, List[str]]:
    """ssh を実行し、(終了コード。打ち切ったら None, 標準出力, 標準エラー, 打ち切りの説明) を返す"""
    notes: List[str] = []
    with tempfile.TemporaryFile() as stdin, tempfile.TemporaryFile() as stderr:
        stdin.write(script.encode('utf-8'))
        stdin.seek(0)
        try:
            proc = subprocess.Popen(cmd, stdin=stdin, stdout=subprocess.PIPE, stderr=stderr, start_new_session=True)
        except OSError as err:
            raise Refuse('ssh コマンドを実行できない（%s）。開発サーバーに OpenSSH のクライアントを入れ、PATH から ssh が見えるようにする' % err)
        state = {'timeout': False}

        def stop():
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (OSError, AttributeError):
                proc.kill()

        def on_timeout():
            state['timeout'] = True
            stop()

        timer = threading.Timer(timeout, on_timeout)
        timer.start()
        chunks: List[bytes] = []
        size = 0
        try:
            while True:
                chunk = proc.stdout.read(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > raw_limit:
                    notes.append('サーバーからの出力が %d バイトを超えたので、受け取りを途中でやめた' % raw_limit)
                    stop()
                    break
            proc.wait()
        finally:
            timer.cancel()
            proc.stdout.close()
        stderr.seek(0)
        err_text = stderr.read(20000).decode('utf-8', 'replace')
    code: Optional[int] = proc.returncode
    if state['timeout']:
        notes.append('実行全体の時間の上限（%d 秒）を超えたので、ssh を止めた。下の記録は、止めるまでに受け取った分だけ' % timeout)
        code = None
    elif notes:
        code = 0
    return code, b''.join(chunks), err_text, notes


def df_rows(text: str) -> List[Tuple[str, int]]:
    """記録の中の df -P -k の節から (マウント先, 使用率) を取り出す"""
    rows: List[Tuple[str, int]] = []
    inside = False
    for line in text.splitlines():
        if line.startswith('### '):
            inside = line[4:].strip() == DF_SECTION
            continue
        parts = line.split()
        if inside and len(parts) >= 6 and re.match(r'^\d{1,3}%$', parts[4]) and parts[5].startswith('/') \
                and parts[0] not in PSEUDO_FS:
            rows.append((' '.join(parts[5:]), int(parts[4][:-1])))
    return rows


def append_metrics(path: Path, when: str, target: str, rows: List[Tuple[str, int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists() or path.stat().st_size == 0
    with path.open('a', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        if new:
            writer.writerow(METRICS_HEADER)
        for mount, used in rows:
            writer.writerow([when, target, mount, used])


def out_path(folder: Path, now: datetime, target: str, probe: str, extra: Optional[str]) -> Path:
    stem = '%s-%s-%s' % (now.strftime('%Y%m%d-%H%M%S'), target, probe)
    if extra:
        stem += '-' + re.sub(r'[^A-Za-z0-9_.-]+', '_', extra).strip('_')
    path = folder / (stem + '.txt')
    n = 2
    while path.exists():
        path = folder / ('%s-%d.txt' % (stem, n))
        n += 1
    return path


def cmd_run(root: Path, args) -> int:
    hosts = load_hosts(root)
    if args.target not in hosts:
        raise Refuse('接続先 %r は %s に登録が無い。登録済み: %s。接続先を足すのは人（登録に無いホストにはつながない）'
                     % (args.target, TARGETS, '、'.join(sorted(hosts))))
    if args.probe not in PROBES:
        raise Refuse('調査の名前 %r は無い。使える名前: %s。任意のコマンドは実行できない' % (args.probe, '、'.join(PROBES)))
    host = hosts[args.target]
    opt = run_options(args, args.target, host)
    timeout = parse_int('--timeout', args.timeout, 1, 600)
    max_lines = parse_int('--max-lines', args.max_lines, 1, 20000)
    max_bytes = parse_int('--max-bytes', args.max_bytes, 100, 2000000)
    script = build_script(args.probe, host, opt)
    now = datetime.now().astimezone()
    when = now.isoformat(timespec='seconds')

    code, raw, err_text, notes = run_ssh(ssh_command(host, min(10, timeout)), script, timeout, max_bytes * 4 + 65536)
    raw_text = raw.decode('utf-8', 'replace')
    body, counts = redact(raw_text)
    body, cut_notes = cut(body, max_lines, max_bytes, partial=bool(notes))
    err_text, err_counts = redact(err_text)
    for label, n in err_counts.items():
        counts[label] = counts.get(label, 0) + n
    failed = code is None or code != 0
    if code is not None and code != 0:
        notes.append('ssh が終了コード %d で終わった%s' % (code, '（255 は、接続か認証の失敗）' if code == 255 else ''))

    header = ['# isdd-operations 調査の記録', '取った時刻: %s' % when, '接続先: %s（%s）' % (args.target, host['env']),
              '調査: %s（%s）' % (args.probe, PROBES[args.probe][0]),
              '結果: %s' % ('失敗か打ち切り（下の「注意」を読む）' if failed else '取れた')]
    header += ['注意: ' + note for note in notes + cut_notes]
    header.append('伏せた件数: %s' % (format_counts(counts)))
    header += ['', '## サーバーで実行した文（ssh の標準入力に流した。サーバーにファイルは置いていない）', '', '```sh', script.rstrip('\n'), '```']
    if err_text.strip():
        header += ['', '## ssh のエラー出力', '', '\n'.join(err_text.strip().splitlines()[:40])]
    header += ['', '## サーバーの出力', '']
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    path = out_path(folder, now, args.target, args.probe, opt['container'] or (opt['file'] and Path(opt['file']).name))
    path.write_text('\n'.join(header) + '\n' + body + '\n', encoding='utf-8')

    line_count = len(body.splitlines())
    print('記録を書いた: %s' % path)
    print('接続先: %s（%s） / 調査: %s / 取った時刻: %s' % (args.target, host['env'], args.probe, when))
    print('サーバーの出力の行数: %d（%s）' % (line_count, '。'.join(cut_notes) if cut_notes else '切っていない'))
    print('伏せた件数: %s' % format_counts(counts))
    if cut_notes:
        print('直し方: 切られた先を読むには、--lines を小さくするか --since を短くして取り直す（上限は --max-lines と --max-bytes）')
    if args.metrics:
        rows = df_rows(raw_text)
        if rows and not failed:
            append_metrics(Path(args.metrics), when, args.target, rows)
            print('ディスクの使用率を %s に %d 行足した' % (args.metrics, len(rows)))
        else:
            print('--metrics には足さなかった（ディスクの使用率が取れるのは、成功した disk と snapshot の調査だけ）')
    for note in notes:
        print('注意: ' + note)
    if code is None:
        print('直し方: サーバーが応答しているかを人が確かめる。重い調査なら --timeout（最大 600 秒）を延ばすか、--lines を小さくして取り直す')
    elif code != 0:
        print('直し方: 開発サーバーから鍵で入れるか（BatchMode なのでパスワードは聞かない）、known_hosts に接続先があるか、'
              '%s の ssh の宛先が正しいかを人が確かめる。ssh のエラー出力は記録のファイルにある' % TARGETS)
    return 1 if failed else 0


def format_counts(counts: Dict[str, int]) -> str:
    total = sum(counts.values())
    if not total:
        return '0'
    return '%d（%s）' % (total, '、'.join('%s %d' % item for item in counts.items()))


# ---------------------------------------------------------------- list / check-targets / trend

def cmd_list(root: Path) -> int:
    hosts = load_hosts(root)
    print('登録済みの接続先（%s）:' % TARGETS)
    for name in sorted(hosts):
        host = hosts[name]
        print('  %s（%s） ssh: %s' % (name, host['env'], host['ssh']))
        for key, label in (('containers', 'コンテナ'), ('log_files', 'ログのファイル'), ('reach', '到達を確かめる宛先'),
                           ('cert_files', '証明書のファイル')):
            if host.get(key):
                print('    %s: %s' % (label, '、'.join(host[key])))
    print()
    print('調査の名前:')
    for name, (title, _, need) in PROBES.items():
        print('  %-12s %s%s' % (name, title, '（必須: %s）' % ' '.join(need) if need else ''))
    print()
    print('実行の例: python3 ops_collect.py run %s disk --out <履歴のフォルダ>/evidence --metrics .history/ops_metrics.csv' % sorted(hosts)[0])
    return 0


def cmd_check_targets(root: Path) -> int:
    data = read_targets(root)
    errors, warnings = target_errors(data)
    for text in warnings:
        print('⚠ 警告: ' + text)
    for text in errors:
        print('✗ 誤り: ' + text)
    if errors:
        print('誤り %d 件。%s を直してから、もう一度 check-targets を実行する' % (len(errors), TARGETS))
        return 1
    print('✓ %s の形は正しい（接続先 %d 件: %s）。実際に接続できるかは確かめていない'
          % (TARGETS, len(data['hosts']), '、'.join(sorted(data['hosts']))))
    return 0


def cmd_trend(args) -> int:
    path = Path(args.metrics)
    if not path.is_file():
        raise Refuse('--metrics のファイル %s が無い。先に `run <接続先> disk --out <フォルダ> --metrics %s` を、日を分けて 2 回以上実行する'
                     % (path, path))
    series: Dict[Tuple[str, str], List[Tuple[datetime, float]]] = {}
    bad = 0
    with path.open(encoding='utf-8', newline='') as handle:
        for row in csv.reader(handle):
            if row == METRICS_HEADER or not row:
                continue
            try:
                when = datetime.fromisoformat(row[0])
                if when.tzinfo is None:
                    when = when.astimezone()
                series.setdefault((row[1], row[2]), []).append((when, float(row[3])))
            except (ValueError, IndexError):
                bad += 1
    if bad:
        print('⚠ 読めない行を %d 行飛ばした（列は %s の順）' % (bad, ','.join(METRICS_HEADER)))
    keys = [key for key in sorted(series)
            if (args.target is None or key[0] == args.target) and (args.mount is None or key[1] == args.mount)]
    if not keys:
        print('見積もれない: %s に、当てはまる接続先とマウント先の行が無い。--target と --mount の値を確かめる' % path)
        return 0
    for target, mount in keys:
        points = sorted(series[(target, mount)])
        label = '%s %s' % (target, mount)
        last_when, last = points[-1]
        span = points[-1][0] - points[0][0]
        if len(points) < 2:
            print('%s: 見積もれない（点が 1 つしか無い。いまの使用率 %g%%）。日を分けて disk の調査を --metrics 付きで実行する' % (label, last))
            continue
        if span < timedelta(hours=TREND_MIN_HOURS):
            print('%s: 見積もれない（%d 点あるが、期間が %.1f 時間で %d 時間に足りない。いまの使用率 %g%%）。日を分けて点を足す'
                  % (label, len(points), span.total_seconds() / 3600, TREND_MIN_HOURS, last))
            continue
        xs = [(when - points[0][0]).total_seconds() / 86400 for when, _ in points]
        ys = [value for _, value in points]
        mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
        slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / sum((x - mean_x) ** 2 for x in xs)
        basis = 'いまの使用率 %g%%、傾き %+.2f ポイント/日（%d 点、%.1f 日間）' % (last, slope, len(points), span.total_seconds() / 86400)
        if last >= 100:
            print('%s: もう 100%% に達している（%s）' % (label, basis))
        elif slope <= 0.0005:
            print('%s: 増えていない（%s）。100%% に達する日は出ない' % (label, basis))
        else:
            days = (100 - last) / slope
            if days > 3650:
                print('%s: %s。この傾きでは、100%% に達するのは 10 年より先' % (label, basis))
            else:
                print('%s: %s。この傾きが続くと %s ごろ 100%% に達する（最後の点から約 %.0f 日後）'
                      % (label, basis, (last_when + timedelta(days=days)).strftime('%Y-%m-%d'), days))
    print('（見積もりは、ためた点に直線を当てはめたもの。まとめて消した・急に増えた、があると外れる）')
    return 0


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print('引数の誤り: %s' % message)
        print('直し方: サブコマンドは list / check-targets / run <接続先の名前> <調査の名前> --out <フォルダ> / trend --metrics <CSV>。'
              '詳しくは --help')
        sys.exit(2)


def main() -> int:
    parser = Parser(prog='ops_collect.py', description='検証環境・本番環境のサーバーを ssh で読むだけで調べる（isdd-operations）')
    sub = parser.add_subparsers(dest='command', parser_class=Parser)
    sub.add_parser('list')
    sub.add_parser('check-targets')
    run = sub.add_parser('run')
    run.add_argument('target')
    run.add_argument('probe')
    run.add_argument('--out', required=True)
    for flag in ('--since', '--lines', '--container', '--file', '--priority', '--metrics'):
        run.add_argument(flag)
    run.add_argument('--timeout', default='60')
    run.add_argument('--max-lines', default='2000')
    run.add_argument('--max-bytes', default='200000')
    trend = sub.add_parser('trend')
    trend.add_argument('--metrics', required=True)
    trend.add_argument('--target')
    trend.add_argument('--mount')
    args = parser.parse_args()
    root = Path.cwd()
    try:
        if args.command == 'list':
            return cmd_list(root)
        if args.command == 'check-targets':
            return cmd_check_targets(root)
        if args.command == 'run':
            return cmd_run(root, args)
        if args.command == 'trend':
            return cmd_trend(args)
    except Refuse as reason:
        print('✗ 断った: %s' % reason)
        return 2
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
