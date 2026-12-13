#!/usr/bin/env python3
"""
Ops DB Script

目的:
  運用の調査で、登録済みの DB に対して、読むだけの SQL を上限付きで実行します（isdd-operations）。
  プロジェクトのルートで、開発サーバーの上で実行します。検証環境と本番環境の上では何も動かしません。
  SQL は、変わる所を :名前 で書いたひな形として登録し、人が承認したひな形だけを実行します。
  実行のたびに、実際の値で実行計画（実行しない計画）を取り直し、見積もりの行数が上限を超えたら実行しません。

守りの本体は DB のアカウントの権限:
  このスクリプトの文字の検査・読むだけのトランザクション・上限は補いです。書き換えを確実に防ぐには、
  接続文字列のアカウントを、読む権限だけを持つ調査専用のアカウントにします。
  登録のファイル（ops_sql_templates.json）は手でも書き換えられるので、承認の記録は git の差分で人が確かめます。

使用方法:
  python3 ops_db.py propose --db <接続先の名前> (--sql '<ひな形>' | --sql-file <ファイル>) --purpose '<目的>'
                            --reads '<表>:<項目>,<項目>' [--reads …] [--param <名前>=<値> …]
      文字の検査と、実際の値での実行計画の判定を行い、通ったひな形を未承認で登録する。
      承認を求める応答に書く材料（読む表と項目、目的、見積もりの行数と上限、時間と行数の上限）を出力する。
      同じ SQL（空白の違いは無視）は、値が違っても同じひな形として扱い、番号を増やさない。
  python3 ops_db.py approve <番号> --by <承認者の名前>
      ユーザーが承認すると答えたあとに、承認者と日時を書く。
  python3 ops_db.py run <番号> --db <接続先の名前> --out <結果のファイル> [--param <名前>=<値> …]
      承認済みのひな形だけを実行する。結果は --out のファイル（JSON）に書き、標準出力には行数と場所だけを出す。
      実行時間の上限で打ち切られたら、承認を外す。
  python3 ops_db.py status <種類> --db <接続先の名前> [--out <結果のファイル>]
      状態を見る SQL（最初から承認済み）を実行する。種類は connections（接続数と上限）、locks（ロック待ち）、
      long-transactions（長いトランザクション）、replication（複製の遅れ）、sizes（表と索引の大きさ）。
  python3 ops_db.py list
      登録済みのひな形を一覧にする。
  python3 ops_db.py check --product <製品> (--sql '<ひな形>' | --sql-file <ファイル>)
      DB につながずに、文字の検査だけを行う。
  どのサブコマンドにも --profile <JSON のファイル> を付けられる（本体に無い製品の設定を足す。下の「製品ごとの設定」）。

値の渡し方:
  --param 名前=値 は文字列、--param 名前:int=値 は整数、--param 名前:float=値 は小数として渡す。
  値は必ず DB のドライバーの値渡し（bind）で渡し、SQL の文字列には埋め込まない。

接続先の登録（scripts/isdd/ops_targets.json の databases）:
  {"databases": {"<名前>": {"env": "本番" または "検証", "url_env": "<接続文字列を入れた環境変数の名前>",
                            "limits": {"rows_estimate": 100000, "timeout_sec": 30, "lock_wait_sec": 3, "fetch_rows": 1000}}}}
  接続文字列（SQLAlchemy の URL）は環境変数から読み、ファイルにも出力にも書かない。limits は省ける（既定は上の値）。

ひな形の登録（scripts/isdd/ops_sql_templates.json）:
  番号（id）、SQL（sql）、目的（purpose）、読む表と項目（reads）、製品（product）、承認（approval: 誰がいつ）、
  最後の見積もり（last_estimate）。

製品ごとの設定:
  本体は PostgreSQL（postgresql）、MySQL（mysql）、SQL Server（mssql）と、テスト用の SQLite（sqlite）。
  名前は SQLAlchemy の dialect の名前。ほかの製品は、環境情報の追加スキルが配る JSON を --profile で足す。
  JSON の形は {"<dialect の名前>": {下の PROFILES と同じ項目}}。本体にある製品の設定は置き換えられない。

必要なもの:
  Python 3.9 以上。DB につなぐサブコマンド（propose・run・status）だけが SQLAlchemy（1.4 か 2.x）と
  製品ごとのドライバーを使う。使うのは、つなぐ・SQL を送る・値を名前で渡す所だけ。

終了コード:
  0: 成功
  1: 検査や上限で通さなかった、使い方が違う、DB のエラー
  2: SQLAlchemy か DB のドライバーが入っていない
"""

import json
import os
import re
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

TARGETS = 'scripts/isdd/ops_targets.json'
TEMPLATES = 'scripts/isdd/ops_sql_templates.json'
DEFAULT_LIMITS = {'rows_estimate': 100000, 'timeout_sec': 30, 'lock_wait_sec': 3, 'fetch_rows': 1000}
ENVS = ('本番', '検証')
STATUS_KINDS = (
    ('connections', '接続数と上限'),
    ('locks', 'ロック待ち'),
    ('long-transactions', '長いトランザクション（5 分以上）'),
    ('replication', '複製の遅れ'),
    ('sizes', '表と索引の大きさ（大きい順に 50 件）'),
)
ACCOUNT_NOTE = '守りの本体は DB のアカウントの権限（読む権限だけの調査専用のアカウント）で、この検査は補い'

# 製品ごとの設定。項目:
#   label        出力に書く製品の名前
#   explain      実行計画を取る文（実行しない計画だけ）。before と after は、同じ接続で前後に送る文。{sql} にひな形が入る
#   rows         見積もりの行数の読み方。format が json なら keys の名前の値、regex なら pattern の 1 つ目の括弧の値を
#                実行計画の全体から集め、最大の値を見積もりにする
#   cost         見積もりのコストの読み方（形は rows と同じ。省ける。出力に添えるだけで、判定には使わない）
#   limits       実行時間とロック待ちの上限の文。{timeout_ms} {timeout_sec} {lock_ms} {lock_sec} に上限の値が入る
#   read_only    読むだけにする文（製品に無ければ空）。limits のあとに送る
#   dbapi_timeout_attribute  ドライバーの接続に実行時間の上限（秒）を入れる属性の名前（サーバー側の文が無い製品）
#   dbapi_interrupt_method   時間の上限で実行を止めるために呼ぶ、ドライバーの接続のメソッドの名前
#   timeout_errors / lock_errors  実行時間の上限・ロック待ちの上限で打ち切られたときに、エラーの文に出る語
#   deny         通さない書き方（正規表現と説明の組。引用符の中を除いた SQL に、大文字と小文字を分けずに当てる）
#   status       状態を見る SQL（種類ごとに 1 つ以上。最初から承認済みのひな形として扱う）
#
# Oracle は本体に入れない。EXPLAIN PLAN FOR が実行計画を表（PLAN_TABLE）に書き込むので、
# 読むだけのアカウントと読むだけのトランザクションでは実行計画を取れないため。
PROFILES: Dict[str, Dict[str, Any]] = {
    'postgresql': {
        'label': 'PostgreSQL',
        # ANALYZE を付けると SQL が実行されるので付けない
        'explain': {'before': [], 'statement': 'EXPLAIN (FORMAT JSON) {sql}', 'after': []},
        # Plan Rows は各段が返す行数の見積もり。索引を使わない絞り込みでは、読む行数より小さく出る
        'rows': {'format': 'json', 'keys': ['Plan Rows']},
        'cost': {'format': 'json', 'keys': ['Total Cost']},
        'limits': ['SET LOCAL statement_timeout = {timeout_ms}', 'SET LOCAL lock_timeout = {lock_ms}'],
        'read_only': ['SET TRANSACTION READ ONLY'],
        'timeout_errors': ['statement timeout', '57014'],
        'lock_errors': ['lock timeout', '55P03'],
        'deny': [
            [r'\bpg_sleep\w*\s*\(', '待つ関数（pg_sleep）'],
            [r'\bpg_(read_\w+|ls_\w+|stat_file)\s*\(', 'サーバーのファイルを読む関数'],
            [r'\blo_\w+\s*\(', 'ラージオブジェクトの関数（lo_import など）'],
            [r'\bdblink\w*\s*\(', 'ほかの DB へつなぐ関数（dblink）'],
            [r'\bpg_(terminate|cancel)_backend\s*\(', 'ほかの接続を止める関数'],
            [r'\bpg_(reload_conf|rotate_logfile|switch_wal|notify)\s*\(', 'サーバーの状態を変える関数'],
            [r'\bpg_(create|drop|logical|replication)_\w+\s*\(', '複製や復元の設定を変える関数'],
            [r'\b(set_config|nextval|setval)\s*\(', '設定や連番を変える関数'],
            [r'\bpg_(try_)?advisory_\w+\s*\(', 'ロックを取る関数（pg_advisory_lock など）'],
            [r'\b(query|table|cursor|database|schema)_to_xml\w*\s*\(', '文字列の SQL を実行する関数'],
            [r'\bCOPY\b', 'COPY'],
        ],
        'status': {
            'connections': [
                "SELECT (SELECT count(*) FROM pg_stat_activity) AS connections, "
                "CAST(current_setting('max_connections') AS integer) AS max_connections",
            ],
            'locks': [
                "SELECT pid, usename, state, wait_event, now() - query_start AS waiting_for, "
                "pg_blocking_pids(pid) AS blocked_by, left(query, 200) AS query "
                "FROM pg_stat_activity WHERE wait_event_type = 'Lock' ORDER BY query_start",
            ],
            'long-transactions': [
                "SELECT pid, usename, state, xact_start, now() - xact_start AS duration, left(query, 200) AS query "
                "FROM pg_stat_activity WHERE xact_start IS NOT NULL AND now() - xact_start > interval '5 minutes' "
                "ORDER BY xact_start",
            ],
            'replication': [
                "SELECT application_name, client_addr, state, sync_state, write_lag, flush_lag, replay_lag "
                "FROM pg_stat_replication",
                "SELECT pg_is_in_recovery() AS is_standby, now() - pg_last_xact_replay_timestamp() AS replay_delay",
            ],
            'sizes': [
                "SELECT schemaname, relname, pg_total_relation_size(relid) AS total_bytes, "
                "pg_relation_size(relid) AS table_bytes, pg_indexes_size(relid) AS index_bytes, n_live_tup "
                "FROM pg_stat_user_tables ORDER BY pg_total_relation_size(relid) DESC LIMIT 50",
            ],
        },
    },
    'mysql': {
        'label': 'MySQL',
        # EXPLAIN ANALYZE は SQL を実行するので使わない
        'explain': {'before': [], 'statement': 'EXPLAIN FORMAT=JSON {sql}', 'after': []},
        # estimated_rows は、実行計画の JSON の新しい形（explain_json_format_version=2）の名前
        'rows': {'format': 'json', 'keys': ['rows_examined_per_scan', 'rows_produced_per_join', 'estimated_rows']},
        'cost': {'format': 'json', 'keys': ['query_cost', 'estimated_total_cost']},
        # MAX_EXECUTION_TIME は MySQL 5.7.8 以降。MariaDB は変数の名前が違うので、--profile で別の設定を足す
        'limits': ['SET SESSION MAX_EXECUTION_TIME = {timeout_ms}',
                   'SET SESSION innodb_lock_wait_timeout = {lock_sec}',
                   'SET SESSION lock_wait_timeout = {lock_sec}'],
        'read_only': ['START TRANSACTION READ ONLY'],
        'timeout_errors': ['maximum statement execution time exceeded', '3024'],
        'lock_errors': ['Lock wait timeout exceeded', '1205'],
        'deny': [
            [r'\b(SLEEP|BENCHMARK)\s*\(', '待つ・繰り返す関数（SLEEP、BENCHMARK）'],
            [r'\bLOAD_FILE\s*\(', 'サーバーのファイルを読む関数（LOAD_FILE）'],
            [r'\b(GET_LOCK|RELEASE_LOCK|RELEASE_ALL_LOCKS)\s*\(', 'ロックを取る関数（GET_LOCK など）'],
            [r'\b(MASTER_POS_WAIT|SOURCE_POS_WAIT|WAIT_FOR_EXECUTED_GTID_SET)\s*\(', '複製を待つ関数'],
            [r'\bLOCK\s+IN\s+SHARE\s+MODE\b', 'LOCK IN SHARE MODE（行をロックする）'],
            [r'\b(OUTFILE|DUMPFILE)\b', 'ファイルへ書く書き方（OUTFILE、DUMPFILE）'],
            [r':=', '変数への代入（:=）'],
            [r'#', '# のコメント'],
        ],
        'status': {
            'connections': [
                "SELECT (SELECT COUNT(*) FROM information_schema.PROCESSLIST) AS connections, "
                "@@max_connections AS max_connections",
            ],
            'locks': [
                "SELECT wait_started, wait_age_secs, locked_table, locked_type, waiting_pid, blocking_pid, "
                "LEFT(waiting_query, 200) AS waiting_query, LEFT(blocking_query, 200) AS blocking_query "
                "FROM sys.innodb_lock_waits",
            ],
            'long-transactions': [
                "SELECT trx_id, trx_state, trx_started, TIMESTAMPDIFF(SECOND, trx_started, NOW()) AS duration_sec, "
                "trx_mysql_thread_id, trx_rows_locked, trx_rows_modified, LEFT(trx_query, 200) AS query "
                "FROM information_schema.INNODB_TRX WHERE trx_started < NOW() - INTERVAL 5 MINUTE ORDER BY trx_started",
            ],
            # MySQL 8.0.22 以降の書き方。古い版は SHOW SLAVE STATUS
            'replication': ["SHOW REPLICA STATUS"],
            'sizes': [
                "SELECT table_schema, table_name, data_length, index_length, table_rows "
                "FROM information_schema.TABLES "
                "WHERE table_schema NOT IN ('mysql', 'information_schema', 'performance_schema', 'sys') "
                "ORDER BY data_length + index_length DESC LIMIT 50",
            ],
        },
    },
    'mssql': {
        'label': 'SQL Server',
        # SHOWPLAN_XML が ON のあいだ、SQL は実行されず、実行計画の XML だけが返る
        'explain': {'before': ['SET SHOWPLAN_XML ON'], 'statement': '{sql}', 'after': ['SET SHOWPLAN_XML OFF']},
        'rows': {'format': 'regex', 'pattern': r'Estimate(?:dRowsRead|Rows)="([0-9.eE+-]+)"'},
        'cost': {'format': 'regex', 'pattern': r'StatementSubTreeCost="([0-9.eE+-]+)"'},
        'limits': ['SET LOCK_TIMEOUT {lock_ms}'],
        # 読むだけのトランザクションの文が無い。書き換えを防ぐのは、アカウントの権限と文字の検査だけ
        'read_only': [],
        # サーバー側に実行時間の上限の文が無いので、ドライバー（pyodbc）の接続の timeout に秒数を入れる
        'dbapi_timeout_attribute': 'timeout',
        'timeout_errors': ['HYT00', 'Query timeout expired'],
        'lock_errors': ['Lock request time out period exceeded', '(1222)'],
        'deny': [
            [r'\bWAITFOR\b', 'WAITFOR（待つ）'],
            [r'\bOPEN(ROWSET|QUERY|DATASOURCE)\b', 'ほかのサーバーやファイルを読む書き方（OPENROWSET など）'],
            [r'\b(xp|sp)_\w+', 'システムのプロシージャ（xp_、sp_）'],
            [r'\bNEXT\s+VALUE\s+FOR\b', '連番を進める書き方（NEXT VALUE FOR）'],
            [r'\b(UPDLOCK|XLOCK|TABLOCKX?|HOLDLOCK|PAGLOCK)\b', 'ロックを取るヒント（UPDLOCK など）'],
        ],
        'status': {
            'connections': [
                "SELECT (SELECT COUNT(*) FROM sys.dm_exec_sessions WHERE is_user_process = 1) AS connections, "
                "@@MAX_CONNECTIONS AS max_connections",
            ],
            'locks': [
                "SELECT session_id, blocking_session_id, wait_type, wait_time AS wait_ms, status, "
                "DB_NAME(database_id) AS database_name FROM sys.dm_exec_requests WHERE blocking_session_id <> 0",
            ],
            'long-transactions': [
                "SELECT s.session_id, s.login_name, t.transaction_id, t.transaction_begin_time, "
                "DATEDIFF(SECOND, t.transaction_begin_time, GETDATE()) AS duration_sec "
                "FROM sys.dm_tran_active_transactions t "
                "JOIN sys.dm_tran_session_transactions st ON st.transaction_id = t.transaction_id "
                "JOIN sys.dm_exec_sessions s ON s.session_id = st.session_id "
                "WHERE t.transaction_begin_time < DATEADD(MINUTE, -5, GETDATE()) ORDER BY t.transaction_begin_time",
            ],
            # 可用性グループ（Always On）の遅れ。secondary_lag_seconds は SQL Server 2016 以降
            'replication': [
                "SELECT DB_NAME(database_id) AS database_name, synchronization_state_desc, log_send_queue_size, "
                "redo_queue_size, secondary_lag_seconds FROM sys.dm_hadr_database_replica_states",
            ],
            'sizes': [
                "SELECT TOP 50 s.name AS schema_name, t.name AS table_name, "
                "SUM(CASE WHEN p.index_id IN (0, 1) THEN p.row_count ELSE 0 END) AS row_count, "
                "SUM(p.reserved_page_count) * 8 AS reserved_kb, "
                "SUM(CASE WHEN p.index_id IN (0, 1) THEN p.used_page_count ELSE 0 END) * 8 AS table_kb, "
                "SUM(CASE WHEN p.index_id > 1 THEN p.used_page_count ELSE 0 END) * 8 AS index_kb "
                "FROM sys.dm_db_partition_stats p JOIN sys.tables t ON t.object_id = p.object_id "
                "JOIN sys.schemas s ON s.schema_id = t.schema_id "
                "GROUP BY s.name, t.name ORDER BY SUM(p.reserved_page_count) DESC",
            ],
        },
    },
    # テスト用。本番や検証の DB としては想定していない
    'sqlite': {
        'label': 'SQLite',
        'explain': {'before': [], 'statement': 'EXPLAIN QUERY PLAN {sql}', 'after': []},
        # 実行計画に行数の見積もりが無いので、全体を読む（SCAN）表の行数を数えて見積もりにする
        'rows': {'format': 'sqlite_scan'},
        'limits': [],
        'read_only': ['PRAGMA query_only = ON'],
        'dbapi_interrupt_method': 'interrupt',
        'timeout_errors': ['interrupted'],
        'lock_errors': ['database is locked'],
        'deny': [
            [r'\b(load_extension|writefile|readfile|edit|fts3_tokenizer)\s*\(', 'ファイルや拡張を読み書きする関数'],
        ],
        'status': {
            'sizes': ["SELECT type, name, tbl_name FROM sqlite_master WHERE type IN ('table', 'index') ORDER BY name"],
        },
    },
}


class Refuse(Exception):
    """通さない理由と直し方（終了コード 1）"""


class Missing(Exception):
    """SQLAlchemy かドライバーが無い（終了コード 2）"""


# ---------- 文字の検査 ----------

# SQLAlchemy の text() が値の場所として読む形（:名前）。:: の型変換は読まない
BIND = re.compile(r'(?<![:\w\\]):(\w+)(?!:)')
WRITE_WORDS = ('INSERT', 'UPDATE', 'DELETE', 'MERGE', 'CREATE', 'DROP', 'ALTER', 'TRUNCATE', 'GRANT', 'REVOKE',
               'EXEC', 'EXECUTE', 'CALL')


def strip_quoted(sql: str) -> Tuple[str, List[str], List[str]]:
    """引用符（' " `）の中を空にした SQL、引用符の中の文字列の一覧、読めなかった所の説明を返す"""
    out: List[str] = []
    inside: List[str] = []
    problems: List[str] = []
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch in '\'"`':
            j = i + 1
            buf: List[str] = []
            closed = False
            while j < len(sql):
                if sql[j] == ch:
                    if sql[j + 1:j + 2] == ch:  # 引用符を 2 つ続けると、引用符 1 文字
                        buf.append(ch)
                        j += 2
                        continue
                    closed = True
                    break
                buf.append(sql[j])
                j += 1
            if not closed:
                problems.append('引用符（%s）が閉じていない' % ch)
                out.append(sql[i:])
                break
            inside.append(''.join(buf))
            out.append(ch + ch)
            i = j + 1
        elif ch == '[':
            # SQL Server は [ ] で名前を囲む。中に引用符があると、文字列の始まりと終わりを読み違える
            end = sql.find(']', i)
            if end != -1 and re.search(r'[\'"`]', sql[i:end]):
                problems.append('[ ] の中に引用符がある')
            out.append(ch)
            i += 1
        else:
            out.append(ch)
            i += 1
    return ''.join(out), inside, problems


def template_params(sql: str) -> List[str]:
    """ひな形の :名前 を、出てくる順に重複なく返す"""
    names: List[str] = []
    for name in BIND.findall(strip_quoted(sql)[0]):
        if name not in names:
            names.append(name)
    return names


def check_sql(sql: str, deny: Optional[List[List[str]]] = None) -> List[str]:
    """文字の検査。通さない理由の一覧を返す（空なら通す）"""
    reasons: List[str] = []
    stripped, inside, problems = strip_quoted(sql)
    reasons.extend(problems)
    if any('\\' in part for part in inside):
        reasons.append('引用符の中に \\ がある（製品によって文字列の終わりが変わる。値は :名前 で渡す）')
    if any(BIND.search(' ' + part) for part in inside):
        reasons.append('引用符の中に :名前 の形がある（値の場所として読まれる。値は引用符で囲まずに :名前 で渡す）')
    body = stripped.strip()
    if body.endswith(';'):
        body = body[:-1]
    if ';' in body:
        reasons.append('2 つ以上の文がある（; で区切らず、1 つの文にする）')
    if '--' in body or '/*' in body or '*/' in body:
        reasons.append('コメント（-- や /* */）がある（コメントを消す）')
    if not re.match(r'\s*(SELECT|WITH)\b', body, re.I):
        reasons.append('SELECT か WITH で始まっていない（読むだけの文にする）')
    if re.search(r'\bINTO\b', body, re.I):
        reasons.append('INTO がある（結果を表やファイルや変数に書く書き方は通さない）')
    if re.search(r'\bFOR\s+(NO\s+KEY\s+)?(UPDATE|(KEY\s+)?SHARE)\b', body, re.I):
        reasons.append('FOR UPDATE・FOR SHARE がある（行をロックする書き方は通さない）')
    found = [word for word in WRITE_WORDS if re.search(r'\b%s\b' % word, body, re.I)]
    if found:
        reasons.append('書き換えや実行の語（%s）がある（WITH の中でも通さない。表や項目の名前なら、別名を付けた読み方に変える）'
                       % '、'.join(found))
    if re.search(r'\$\w*\$', body):
        reasons.append('$ で囲む文字列（$$ … $$）がある（値は :名前 で渡す）')
    for pattern, title in deny or []:
        if re.search(pattern, body, re.I):
            reasons.append('この製品で通さない書き方がある: %s' % title)
    return reasons


# ---------- 登録のファイル ----------

def now() -> str:
    return datetime.now().astimezone().isoformat(timespec='seconds')


def read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except OSError:
        raise Refuse('%s（%s）が無い。直し方: プロジェクトのルートで実行しているかを確かめ、無ければファイルを作る' % (what, path))
    except ValueError as error:
        raise Refuse('%s（%s）を JSON として読めない: %s。直し方: 書式を直す' % (what, path, error))


def load_templates(root: Path) -> Dict[str, Any]:
    path = root / TEMPLATES
    if not path.exists():
        return {'templates': []}
    store = read_json(path, 'ひな形の登録')
    if not isinstance(store, dict) or not isinstance(store.get('templates'), list):
        raise Refuse('ひな形の登録（%s）の形が違う。直し方: {"templates": [...]} の形にする' % path)
    return store


def save_templates(root: Path, store: Dict[str, Any]) -> None:
    path = root / TEMPLATES
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(str(tmp), str(path))


def normalize(sql: str) -> str:
    """同じひな形かを比べる形（空白の違いと終わりの ; を無視する）"""
    return re.sub(r'\s+', ' ', sql).strip().rstrip(';').strip()


def find_template(store: Dict[str, Any], template_id: str) -> Dict[str, Any]:
    for entry in store['templates']:
        if entry.get('id') == template_id:
            return entry
    raise Refuse('番号 %s のひな形は登録されていない。直し方: list で番号を確かめる。無ければ propose で登録する' % template_id)


def register(store: Dict[str, Any], sql: str, product: str, purpose: Optional[str],
             reads: Optional[List[Dict[str, Any]]]) -> Tuple[Dict[str, Any], str]:
    """ひな形を登録する。(登録, 状態) を返す。状態は new（新しく登録）、same（登録済み）、changed（説明が変わり承認を外した）"""
    key = normalize(sql)
    for entry in store['templates']:
        if entry.get('product') == product and normalize(entry.get('sql', '')) == key:
            state = 'same'
            for name, value in (('purpose', purpose), ('reads', reads)):
                if value and entry.get(name) != value:
                    entry[name] = value
                    state = 'changed'
            if state == 'changed' and entry.get('approval'):
                # 承認は、目的と読む表の説明に対するもの。説明が変わったら、承認を取り直す
                entry['approval'] = None
                entry['revoked'] = {'at': now(), 'reason': '目的か読む表と項目が変わった'}
            return entry, state
    if not purpose or not reads:
        raise Refuse('新しいひな形には --purpose（目的）と --reads（読む表と項目）が要る。'
                     '直し方: --purpose \'<何のために読むか>\' --reads \'<表>:<項目>,<項目>\' を付ける')
    numbers = [int(m.group(1)) for m in (re.match(r'Q(\d+)$', str(e.get('id', ''))) for e in store['templates']) if m]
    entry = {'id': 'Q%03d' % (max(numbers, default=0) + 1), 'sql': sql.strip(), 'purpose': purpose, 'reads': reads,
             'product': product, 'approval': None, 'last_estimate': None}
    store['templates'].append(entry)
    return entry, 'new'


def approve(store: Dict[str, Any], template_id: str, by: str) -> Tuple[Dict[str, Any], bool]:
    """承認者と日時を書く。(登録, 今回書いたか) を返す"""
    entry = find_template(store, template_id)
    if entry.get('approval'):
        return entry, False
    entry['approval'] = {'by': by, 'at': now()}
    entry.pop('revoked', None)
    return entry, True


def revoke(entry: Dict[str, Any], reason: str) -> None:
    entry['approval'] = None
    entry['revoked'] = {'at': now(), 'reason': reason}


def load_target(root: Path, name: str) -> Dict[str, Any]:
    data = read_json(root / TARGETS, '接続先の登録')
    databases = data.get('databases') if isinstance(data, dict) else None
    if not isinstance(databases, dict) or name not in databases:
        known = '、'.join(sorted(databases)) if isinstance(databases, dict) and databases else '（登録なし）'
        raise Refuse('接続先 %s は %s の databases に登録されていない（登録済み: %s）。'
                     '直し方: 登録済みの名前を --db に渡す。新しい接続先は、人がファイルに足す' % (name, TARGETS, known))
    target = databases[name]
    if not isinstance(target, dict) or target.get('env') not in ENVS or not isinstance(target.get('url_env'), str):
        raise Refuse('接続先 %s の登録の形が違う。直し方: {"env": "本番" か "検証", "url_env": "<環境変数の名前>"} の形にする' % name)
    limits = dict(DEFAULT_LIMITS)
    given = target.get('limits', {})
    if not isinstance(given, dict):
        raise Refuse('接続先 %s の limits の形が違う。直し方: {"rows_estimate": 100000, …} の形にする' % name)
    for key, value in given.items():
        if key not in DEFAULT_LIMITS or isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise Refuse('接続先 %s の limits の %s が違う。直し方: 名前は %s のどれかにし、値は 1 以上の整数にする'
                         % (name, key, '、'.join(DEFAULT_LIMITS)))
        limits[key] = value
    return {'name': name, 'env': target['env'], 'url_env': target['url_env'], 'limits': limits}


def load_profiles(paths: List[str]) -> Dict[str, Dict[str, Any]]:
    profiles = dict(PROFILES)
    for path in paths:
        extra = read_json(Path(path), '製品の設定')
        if not isinstance(extra, dict):
            raise Refuse('製品の設定（%s）の形が違う。直し方: {"<dialect の名前>": {…}} の形にする' % path)
        for name, profile in extra.items():
            if name in PROFILES:
                raise Refuse('製品の設定（%s）の %s は本体にあるので、置き換えられない。直し方: この製品の設定をファイルから消す' % (path, name))
            try:
                ok = (isinstance(profile['explain']['statement'], str) and '{sql}' in profile['explain']['statement']
                      and profile['rows']['format'] in ('json', 'regex'))
                for pattern, _title in profile.get('deny', []):
                    re.compile(pattern)
            except (KeyError, TypeError, ValueError, re.error):
                ok = False
            if not ok:
                raise Refuse('製品の設定（%s）の %s の形が違う。直し方: explain の statement（{sql} を含む文）と、'
                             'rows の format（json か regex）を書き、deny は [正規表現, 説明] の組にする' % (path, name))
            profiles[name] = profile
    return profiles


# ---------- DB につなぐ所（SQLAlchemy はここでだけ読み込む） ----------

INSTALL = """\
直し方: 開発サーバーで次を実行してから、同じコマンドをやり直す。
  pip install sqlalchemy
  製品ごとのドライバーも入れる（例。接続文字列の始まりと合わせる）:
    PostgreSQL: pip install psycopg2-binary   （postgresql+psycopg2://…）
    MySQL:      pip install pymysql           （mysql+pymysql://…）
    SQL Server: pip install pyodbc            （mssql+pyodbc://…。別に ODBC Driver for SQL Server が要る）"""


def load_sqlalchemy() -> Any:
    try:
        import sqlalchemy
        import sqlalchemy.engine.url
        import sqlalchemy.pool
    except ImportError:
        raise Missing('SQLAlchemy が入っていないので、DB につなげない。\n' + INSTALL)
    return sqlalchemy


class Session:
    """登録済みの接続先に、上限と読むだけの設定を付けてつなぐ"""

    def __init__(self, target: Dict[str, Any], profiles: Dict[str, Dict[str, Any]]):
        self.sa = load_sqlalchemy()
        self.target = target
        self.limits = target['limits']
        url = os.environ.get(target['url_env'], '')
        if not url:
            raise Refuse('環境変数 %s が空なので、接続先 %s につなげない。直し方: 人が、開発サーバーの環境変数 %s に'
                         '接続文字列（SQLAlchemy の URL）を入れる。接続文字列をファイルや依頼文に書かない'
                         % (target['url_env'], target['name'], target['url_env']))
        self.secrets = [url]
        try:
            parsed = self.sa.engine.url.make_url(url)
        except Exception:
            raise Refuse('環境変数 %s の値を接続文字列として読めない。直し方: postgresql+psycopg2://利用者:パスワード@ホスト/DB の形にする'
                         % target['url_env'])
        if parsed.password:
            self.secrets.append(str(parsed.password))
        self.product = parsed.get_backend_name()
        if self.product not in profiles:
            raise Refuse('製品 %s の設定が無い（ある設定: %s）。直し方: 環境情報の追加スキルが配る設定の JSON を --profile で渡す'
                         % (self.product, '、'.join(sorted(profiles))))
        self.profile = profiles[self.product]
        self.engine = None
        self.conn = None

    def clean(self, error: BaseException) -> str:
        """エラーの文から接続文字列とパスワードを消す"""
        text = '%s: %s' % (type(error).__name__, error)
        for secret in self.secrets:
            text = text.replace(secret, '***')
        return text.split('\n(Background on this error')[0].strip()

    def __enter__(self) -> 'Session':
        try:
            self.engine = self.sa.create_engine(self.secrets[0], future=True, poolclass=self.sa.pool.NullPool)
            self.conn = self.engine.connect()
        except ImportError as error:
            raise Missing('DB のドライバーが入っていない（%s）。\n%s' % (self.clean(error), INSTALL))
        except Exception as error:
            raise Refuse('接続先 %s につなげない: %s。直し方: 環境変数 %s の接続文字列、ネットワーク、アカウントを人が確かめる'
                         % (self.target['name'], self.clean(error), self.target['url_env']))
        try:
            attribute = self.profile.get('dbapi_timeout_attribute')
            if attribute:
                try:
                    setattr(self.raw(), attribute, self.limits['timeout_sec'])
                except Exception:
                    print('注意: ドライバーの接続に実行時間の上限（%s）を入れられなかった。実行時間の上限は効かない' % attribute)
            values = {'timeout_ms': self.limits['timeout_sec'] * 1000, 'timeout_sec': self.limits['timeout_sec'],
                      'lock_ms': self.limits['lock_wait_sec'] * 1000, 'lock_sec': self.limits['lock_wait_sec']}
            for statement in list(self.profile.get('limits', [])) + list(self.profile.get('read_only', [])):
                self.conn.exec_driver_sql(statement.format(**values))
        except Exception as error:
            self.close()
            raise Refuse('上限と読むだけの設定を DB に送れなかったので、実行しない: %s。直し方: 製品の版が設定の文に対応しているかを確かめる'
                         % self.clean(error))
        return self

    def raw(self) -> Any:
        proxy = self.conn.connection
        return getattr(proxy, 'dbapi_connection', None) or getattr(proxy, 'connection')

    def close(self) -> None:
        for step in (lambda: self.conn.rollback(), lambda: self.conn.close(), lambda: self.engine.dispose()):
            try:
                step()
            except Exception:
                pass

    def __exit__(self, *_exc: Any) -> None:
        self.close()

    def fetch(self, sql: str, params: Dict[str, Any], max_rows: Optional[int]) -> Tuple[List[str], List[List[Any]], bool]:
        """SQL を値渡しで送り、(列の名前, 行, 打ち切ったか) を返す。時間の上限を過ぎたら、ドライバーに止めさせる"""
        timer = None
        method = self.profile.get('dbapi_interrupt_method')
        if method:
            timer = threading.Timer(self.limits['timeout_sec'], getattr(self.raw(), method))
            timer.daemon = True
            timer.start()
        try:
            result = self.conn.execute(self.sa.text(sql), params)
            if not result.returns_rows:
                return [], [], False
            columns = [str(key) for key in result.keys()]
            rows = result.fetchall() if max_rows is None else result.fetchmany(max_rows + 1)
            result.close()
        finally:
            if timer:
                timer.cancel()
        cut = max_rows is not None and len(rows) > max_rows
        return columns, [list(row) for row in (rows[:max_rows] if cut else rows)], cut

    def kind_of(self, error: BaseException) -> str:
        """エラーが、実行時間の上限（timeout）、ロック待ちの上限（lock）、そのほか（other）のどれか"""
        text = str(error).lower()
        for kind, key in (('timeout', 'timeout_errors'), ('lock', 'lock_errors')):
            if any(str(word).lower() in text for word in self.profile.get(key, [])):
                return kind
        return 'other'

    def estimate(self, sql: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """実行しない実行計画を実際の値で取り、見積もりを返す"""
        explain = self.profile['explain']
        for statement in explain.get('before', []):
            self.conn.exec_driver_sql(statement)
        try:
            _columns, rows, _cut = self.fetch(explain['statement'].replace('{sql}', sql), params, None)
        finally:
            for statement in explain.get('after', []):
                self.conn.exec_driver_sql(statement)
        rule = self.profile['rows']
        if rule['format'] == 'sqlite_scan':
            numbers = self.sqlite_scan(rows)
        else:
            numbers = read_plan(rows, rule)
            if not numbers:
                raise Refuse('実行計画から見積もりの行数を読めなかったので、実行しない。'
                             '直し方: 製品の設定の rows の読み方が、製品の版の実行計画に合っているかを確かめる')
        cost = read_plan(rows, self.profile['cost']) if self.profile.get('cost') else []
        return {'rows': int(max(numbers)), 'cost': max(cost) if cost else None, 'limit': self.limits['rows_estimate'],
                'db': self.target['name'], 'at': now()}

    def sqlite_scan(self, plan: List[List[Any]]) -> List[float]:
        numbers = [0.0]
        for row in plan:
            found = re.match(r'SCAN (?:TABLE )?(\S+)', str(row[-1]))
            if not found:
                continue
            name = found.group(1)
            _c, exists, _x = self.fetch("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = :name", {'name': name}, 1)
            if exists:
                _c, count, _x = self.fetch('SELECT COUNT(*) FROM "%s"' % name.replace('"', '""'), {}, 1)
                numbers.append(float(count[0][0]))
        return numbers


def read_plan(rows: List[List[Any]], rule: Dict[str, Any]) -> List[float]:
    """実行計画の全体から、読み方（rule）に合う数を集める"""
    numbers: List[float] = []

    def add(value: Any) -> None:
        try:
            numbers.append(float(value))
        except (TypeError, ValueError):
            pass

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in rule['keys'] and not isinstance(value, (dict, list)):
                    add(value)
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    for row in rows:
        for cell in row:
            if rule['format'] == 'regex':
                for value in re.findall(rule['pattern'], str(cell)):
                    add(value)
                continue
            if isinstance(cell, (bytes, bytearray)):
                cell = cell.decode('utf-8', 'replace')
            if isinstance(cell, str):
                try:
                    cell = json.loads(cell)
                except ValueError:
                    continue
            walk(cell)
    return numbers


# ---------- サブコマンド ----------

def parse_params(items: List[str], names: List[str]) -> Dict[str, Any]:
    values: Dict[str, Any] = {}
    for item in items:
        found = re.match(r'(\w+)(?::(int|float|str))?=(.*)$', item, re.S)
        if not found:
            raise Refuse('--param %s の形が違う。直し方: 名前=値（整数は 名前:int=値、小数は 名前:float=値）の形にする' % item)
        name, kind, value = found.groups()
        try:
            values[name] = int(value) if kind == 'int' else float(value) if kind == 'float' else value
        except ValueError:
            raise Refuse('--param %s の値を %s として読めない。直し方: 値か型を直す' % (item, kind))
    if set(values) != set(names):
        raise Refuse('渡した値の名前（%s）が、ひな形の :名前（%s）と合わない。直し方: ひな形の :名前 ごとに --param 名前=値 を 1 つずつ渡す'
                     % ('、'.join(sorted(values)) or 'なし', '、'.join(names) or 'なし'))
    return values


def parse_reads(items: List[str]) -> List[Dict[str, Any]]:
    reads = []
    for item in items:
        table, _sep, columns = item.partition(':')
        names = [name.strip() for name in columns.split(',') if name.strip()]
        if not table.strip() or not names:
            raise Refuse('--reads %s の形が違う。直し方: 表:項目,項目 の形にする（例: orders:id,status）' % item)
        reads.append({'table': table.strip(), 'columns': names})
    return reads


def read_sql(options: Dict[str, Any]) -> str:
    if bool(options.get('--sql')) == bool(options.get('--sql-file')):
        raise Refuse('--sql か --sql-file のどちらか 1 つが要る。直し方: ひな形を --sql \'…\' で渡すか、ファイルに書いて --sql-file で渡す')
    if options.get('--sql'):
        return options['--sql']
    try:
        return Path(options['--sql-file']).read_text(encoding='utf-8')
    except OSError:
        raise Refuse('--sql-file のファイル（%s）を読めない。直し方: 場所を確かめる' % options['--sql-file'])


def need(options: Dict[str, Any], *names: str) -> None:
    for name in names:
        if not options.get(name):
            raise Refuse('%s が要る。直し方: 使い方は、引数を付けずに実行すると出る' % name)


def refuse_inspection(reasons: List[str]) -> Refuse:
    return Refuse('文字の検査で通さなかった:\n%s\n直し方: 上の書き方を消して、読むだけの 1 つの SELECT にする。変わる値は :名前 で書く。\n（%s）'
                  % ('\n'.join('  - ' + reason for reason in reasons), ACCOUNT_NOTE))


def describe_limits(limits: Dict[str, int]) -> str:
    return '実行時間 %s 秒、ロック待ち %s 秒、受け取る行数 %s 行' % (
        format(limits['timeout_sec'], ','), format(limits['lock_wait_sec'], ','), format(limits['fetch_rows'], ','))


def describe_reads(reads: Any) -> str:
    if not isinstance(reads, list):
        return str(reads)
    return '、'.join('%s（%s）' % (item.get('table'), ', '.join(item.get('columns', []))) for item in reads)


def describe_estimate(estimate: Dict[str, Any]) -> str:
    text = '%s 行（上限 %s 行）' % (format(estimate['rows'], ','), format(estimate['limit'], ','))
    if estimate.get('cost') is not None:
        text += '、製品が出すコストの見積もり %s' % format(estimate['cost'], ',.2f')
    return text


def over_limit(estimate: Dict[str, Any]) -> Optional[str]:
    if estimate['rows'] > estimate['limit']:
        return ('見積もりの行数が上限を超えたので、実行しない: %s。直し方: 条件（期間、ID など）で読む範囲を絞ったひな形にするか、'
                '索引を使える条件に変える。上限は、人が %s の limits で変えられる' % (describe_estimate(estimate), TARGETS))
    return None


def cmd_check(options: Dict[str, Any], root: Path, profiles: Dict[str, Dict[str, Any]]) -> int:
    need(options, '--product')
    if options['--product'] not in profiles:
        raise Refuse('製品 %s の設定が無い（ある設定: %s）' % (options['--product'], '、'.join(sorted(profiles))))
    sql = read_sql(options)
    reasons = check_sql(sql, profiles[options['--product']].get('deny'))
    if reasons:
        raise refuse_inspection(reasons)
    print('文字の検査を通った（値の名前: %s）。%s' % ('、'.join(template_params(sql)) or 'なし', ACCOUNT_NOTE))
    return 0


def cmd_propose(options: Dict[str, Any], root: Path, profiles: Dict[str, Dict[str, Any]]) -> int:
    need(options, '--db')
    target = load_target(root, options['--db'])
    sql = read_sql(options)
    reads = parse_reads(options['--reads']) if options['--reads'] else None
    store = load_templates(root)
    # 製品によらない検査は、DB につなぐ前に行う
    reasons = check_sql(sql)
    if reasons:
        raise refuse_inspection(reasons)
    params = parse_params(options['--param'], template_params(sql))
    with Session(target, profiles) as session:
        reasons = check_sql(sql, session.profile.get('deny'))
        if reasons:
            raise refuse_inspection(reasons)
        try:
            estimate = session.estimate(normalize(sql), params)
        except Refuse:
            raise
        except Exception as error:
            raise Refuse('実行計画を取れなかったので、登録しない: %s。直し方: 表と項目の名前、値の型（整数は 名前:int=値）を確かめる'
                         % session.clean(error))
        problem = over_limit(estimate)
        if problem:
            raise Refuse(problem.replace('実行しない', '登録しない'))
        entry, state = register(store, sql, session.product, options.get('--purpose'), reads)
        entry['last_estimate'] = estimate
        save_templates(root, store)
        approved = bool(entry.get('approval'))
        print({'new': 'ひな形 %s を未承認で登録した（%s）', 'same': 'ひな形 %s は登録済み（%s）。値が違っても同じひな形として扱う',
               'changed': 'ひな形 %s の目的か読む表と項目が変わったので、未承認に戻した（%s）'}[state] % (entry['id'], TEMPLATES))
        print('承認を求める応答に書く材料:')
        print('  番号: %s' % entry['id'])
        print('  接続先: %s（%s、%s）' % (target['name'], target['env'], session.profile.get('label', session.product)))
        print('  目的: %s' % entry['purpose'])
        print('  読む表と項目: %s（エージェントの申告。スクリプトは SQL と照らしていない）' % describe_reads(entry['reads']))
        print('  SQL: %s' % normalize(entry['sql']))
        print('  今回の値: %s' % ('、'.join('%s=%r' % item for item in params.items()) or 'なし'))
        print('  見積もりの行数: %s。見積もりは外れることがある' % describe_estimate(estimate))
        print('  実行するときの上限: %s。超えたら打ち切る' % describe_limits(target['limits']))
        print('  守る仕組み: %s実行のたびに実際の値で実行計画を取り直す、文字の検査。%s'
              % ('読むだけのトランザクション、' if session.profile.get('read_only') else '', ACCOUNT_NOTE))
        if approved:
            print('次にすること: 承認済みなので、run %s --db %s --out <ファイル> で実行できる' % (entry['id'], target['name']))
        else:
            print('次にすること: 上の材料でユーザーに承認を求める。ユーザーが承認すると答えたら approve %s --by <承認者の名前> を実行する。'
                  '承認の前は run で実行できない' % entry['id'])
    return 0


def cmd_approve(options: Dict[str, Any], root: Path, profiles: Dict[str, Dict[str, Any]]) -> int:
    need(options, 'id', '--by')
    store = load_templates(root)
    entry, written = approve(store, options['id'], options['--by'])
    if written:
        save_templates(root, store)
        print('ひな形 %s に承認を書いた（承認者: %s、日時: %s）' % (entry['id'], entry['approval']['by'], entry['approval']['at']))
    else:
        print('ひな形 %s は承認済み（承認者: %s、日時: %s）。書き換えなかった'
              % (entry['id'], entry['approval'].get('by'), entry['approval'].get('at')))
    return 0


def write_result(path: str, data: Dict[str, Any]) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')


def cmd_run(options: Dict[str, Any], root: Path, profiles: Dict[str, Dict[str, Any]]) -> int:
    need(options, 'id', '--db', '--out')
    store = load_templates(root)
    entry = find_template(store, options['id'])
    if not entry.get('approval'):
        reason = entry.get('revoked', {}).get('reason')
        raise Refuse('ひな形 %s は承認されていないので、実行しない%s。直し方: propose の出力の材料でユーザーに承認を求め、'
                     'ユーザーが承認すると答えたあとに approve %s --by <承認者の名前> を実行する'
                     % (entry['id'], '（承認を外した理由: %s）' % reason if reason else '', entry['id']))
    target = load_target(root, options['--db'])
    sql = entry['sql']
    params = parse_params(options['--param'], template_params(sql))
    estimate: Optional[Dict[str, Any]] = None
    with Session(target, profiles) as session:
        if entry.get('product') != session.product:
            raise Refuse('ひな形 %s は製品 %s のもので、接続先 %s の製品 %s では実行しない。直し方: この接続先の製品で propose からやり直す'
                         % (entry['id'], entry.get('product'), target['name'], session.product))
        # 登録のファイルが手で書き換えられていても通さないように、実行の前にも検査する
        reasons = check_sql(sql, session.profile.get('deny'))
        if reasons:
            raise refuse_inspection(reasons)
        try:
            estimate = session.estimate(normalize(sql), params)
            entry['last_estimate'] = estimate
            save_templates(root, store)
            problem = over_limit(estimate)
            if problem:
                raise Refuse(problem)
            columns, rows, cut = session.fetch(normalize(sql), params, target['limits']['fetch_rows'])
        except Refuse:
            raise
        except Exception as error:
            kind = session.kind_of(error)
            if kind == 'timeout':
                revoke(entry, '実行時間の上限（%d 秒）で打ち切られた（接続先 %s）' % (target['limits']['timeout_sec'], target['name']))
                save_templates(root, store)
                raise Refuse('実行時間の上限（%d 秒）で打ち切られた。見積もり（%s）が外れたので、ひな形 %s の承認を外した。'
                             '直し方: 読む範囲を絞ったひな形を propose で登録し直し、ユーザーに打ち切られたことを伝えて承認を求める'
                             % (target['limits']['timeout_sec'], describe_estimate(estimate) if estimate else '不明',
                                entry['id']))
            if kind == 'lock':
                raise Refuse('ロック待ちの上限（%d 秒）で打ち切られた。ほかの処理が表をロックしている。承認は外していない。'
                             '直し方: status locks でロック待ちを確かめ、時間を置いてやり直す' % target['limits']['lock_wait_sec'])
            raise Refuse('DB がエラーを返した: %s。直し方: 値の型と、アカウントが表を読む権限を持つかを確かめる' % session.clean(error))
    write_result(options['--out'], {'template': entry['id'], 'db': target['name'], 'env': target['env'], 'at': now(),
                                    'params': params, 'estimate': estimate, 'columns': columns, 'row_count': len(rows),
                                    'truncated': cut, 'rows': rows})
    print('ひな形 %s を実行した（接続先 %s、%s）。見積もりの行数: %s' % (entry['id'], target['name'], target['env'], describe_estimate(estimate)))
    print('受け取った行数: %d 行%s' % (len(rows), '（上限の %d 行で打ち切った。続きの行がある。全部が要るなら、条件で範囲を分ける）'
                                % target['limits']['fetch_rows'] if cut else ''))
    print('結果の場所: %s' % options['--out'])
    return 0


def cmd_status(options: Dict[str, Any], root: Path, profiles: Dict[str, Dict[str, Any]]) -> int:
    kinds = '、'.join('%s（%s）' % kind for kind in STATUS_KINDS)
    if options.get('id') not in [kind for kind, _title in STATUS_KINDS]:
        raise Refuse('状態の種類が違う。直し方: 次のどれかを渡す: %s' % kinds)
    need(options, '--db')
    kind = options['id']
    target = load_target(root, options['--db'])
    results = []
    with Session(target, profiles) as session:
        statements = session.profile.get('status', {}).get(kind)
        if not statements:
            raise Refuse('製品 %s の設定には、%s の状態を見る SQL が無い。直し方: ほかの種類を使うか、製品の設定の status に足す'
                         % (session.product, kind))
        for statement in statements:
            try:
                columns, rows, cut = session.fetch(statement, {}, target['limits']['fetch_rows'])
                results.append({'sql': statement, 'columns': columns, 'row_count': len(rows), 'truncated': cut, 'rows': rows})
            except Exception as error:
                # 状態を見る表は、版と権限で読めないことがある。読めた分は出す
                results.append({'sql': statement, 'error': session.clean(error)})
    title = dict(STATUS_KINDS)[kind]
    data = {'status': kind, 'db': target['name'], 'env': target['env'], 'at': now(), 'results': results}
    failed = [item for item in results if 'error' in item]
    print('状態（%s）を読んだ（接続先 %s、%s）: SQL %d 本、うち読めなかったもの %d 本'
          % (title, target['name'], target['env'], len(results), len(failed)))
    for item in failed:
        print('  読めなかった: %s' % item['error'])
    if failed:
        print('  直し方: 製品の版がこの表に対応しているか、アカウントが状態を見る権限を持つかを人が確かめる')
    if options.get('--out'):
        write_result(options['--out'], data)
        print('行数: %s' % '、'.join(str(item.get('row_count', 0)) for item in results))
        print('結果の場所: %s' % options['--out'])
    else:
        print(json.dumps(data['results'], ensure_ascii=False, indent=2, default=str))
    return 1 if failed and len(failed) == len(results) else 0


def cmd_list(options: Dict[str, Any], root: Path, profiles: Dict[str, Dict[str, Any]]) -> int:
    store = load_templates(root)
    if not store['templates']:
        print('登録済みのひな形は無い（%s）。propose で登録する' % TEMPLATES)
        return 0
    print('登録済みのひな形: %d 件（%s）' % (len(store['templates']), TEMPLATES))
    for entry in store['templates']:
        approval = entry.get('approval')
        if approval:
            state = '承認済み（%s、%s）' % (approval.get('by'), approval.get('at'))
        else:
            reason = (entry.get('revoked') or {}).get('reason')
            state = '未承認' + ('（承認を外した理由: %s）' % reason if reason else '')
        print('%s [%s] %s' % (entry.get('id'), entry.get('product'), state))
        print('  目的: %s' % entry.get('purpose'))
        print('  読む表と項目: %s' % describe_reads(entry.get('reads')))
        estimate = entry.get('last_estimate')
        if estimate:
            print('  最後の見積もり: %s（接続先 %s、%s）' % (describe_estimate(estimate), estimate.get('db'), estimate.get('at')))
        print('  SQL: %s' % normalize(entry.get('sql', '')))
        print('  値の名前: %s' % ('、'.join(template_params(entry.get('sql', ''))) or 'なし'))
    return 0


COMMANDS = {
    # 名前: (処理, 値を 1 つ取る引数, 繰り返せる引数, 番号や種類を先頭に取るか)
    'check': (cmd_check, ('--product', '--sql', '--sql-file'), (), False),
    'propose': (cmd_propose, ('--db', '--sql', '--sql-file', '--purpose'), ('--reads', '--param'), False),
    'approve': (cmd_approve, ('--by',), (), True),
    'run': (cmd_run, ('--db', '--out'), ('--param',), True),
    'status': (cmd_status, ('--db', '--out'), (), True),
    'list': (cmd_list, (), (), False),
}


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] not in COMMANDS:
        print(__doc__)
        return 1
    handler, single, multi, positional = COMMANDS[args[0]]
    options: Dict[str, Any] = {name: [] for name in multi}
    options['--profile'] = []
    rest = args[1:]
    i = 0
    while i < len(rest):
        arg = rest[i]
        if arg in options and i + 1 < len(rest):
            options[arg].append(rest[i + 1])
            i += 2
        elif arg in single and i + 1 < len(rest):
            options[arg] = rest[i + 1]
            i += 2
        elif positional and 'id' not in options and not arg.startswith('--'):
            options['id'] = arg
            i += 1
        else:
            print('使い方が違う: %s。直し方: 使い方は、引数を付けずに実行すると出る' % arg)
            return 1
    try:
        return handler(options, Path.cwd(), load_profiles(options['--profile']))
    except Refuse as reason:
        print(str(reason))
        return 1
    except Missing as reason:
        print(str(reason))
        return 2


if __name__ == '__main__':
    sys.exit(main())
