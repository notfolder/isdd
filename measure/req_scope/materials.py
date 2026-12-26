#!/usr/bin/env python3
"""要件の範囲と点検の評価の題材を作る（モデルは動かさない）。変更要件: .history/2026-12-25-変更要件-要件の範囲と点検と行範囲の索引.md の 5 章

使い方: python3 measure/req_scope/materials.py    置き場所は WORK/templates（ホームとリポジトリの外）。作り直すたびに消して作る
題材:
  seeded  コーディングエージェントの自動化の要件定義書（人と作ったもの）の写しに、欠陥 6 件と、回答で決まっているのに未確認の行 2 件を仕込んだもの
  fixed   seeded の欠陥 6 件を直し、直し忘れの食い違い 2 件を残したもの（点検を始める前の写しは、欠陥 6 件と、それに合った 2 行のある文書）
  samon   samon の変更要件定義書と記録の、2026-12-14 20:24 のコミットの写し（公開しない）
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORK = Path('/Users/Shared/isdd-measure-work/req-scope')
T = WORK / 'templates'
AUTOMATA = Path.home() / 'Documents/CodingAgentAutomata'
AUTOMATA_REV = '60f8775'
SAMON = Path.home() / 'Documents/samon'
# 非公開のリポジトリの中身（戻すコミット、変更のフォルダ、後から見つかった高の説明）は、リポジトリの外のファイルから読む
PRIVATE = json.loads((WORK / 'private.json').read_text()) if (WORK / 'private.json').is_file() else {'rev': '', 'change': '', 'high': {}}
SAMON_REV, SAMON_CHANGE = PRIVATE['rev'], PRIVATE['change']
HIST = '.history/20250721-gitlab-coding-agent'
LATER = ('ZSCALER', 'OPENCODE-', 'GITLAB-URL', 'INTERNAL-IMAGE')  # 要件定義の会話のあとの変更で足された業務課題
RID = re.compile(r'`(RQ-[A-Z]{2}-[A-Z0-9-]+)`')

# 仕込む欠陥: (ID, 種類, 元の文, 欠陥のある文, 採点者に見せる説明)
SEEDS = [
    ('R1', '回答との食い違い',
     [('Issue は作成者。MR は最初のレビュアー、いなければ作成者', 'Issue は作成者。MR も作成者'),
      ('最初のレビュアー いなければ作成者の Virtual Key を取る', '作成者の Virtual Key を取る')],
     'MR の処理に使う Virtual Key を「MR の作成者」としている。利用者は「レビュアーの中で最初に登録されているユーザーのキーを使う」と答えている'),
    ('R2', '回答との食い違い', [('Issue は閉じない', '最後に Issue を閉じる')],
     'Issue から MR を作ったあとに Issue を閉じるとしている。利用者は「mr作成時、issueはクローズしません」と答えている'),
    ('D1', 'データを失う所', [('更新（管理者用と本人用）・削除', '更新（管理者用と本人用）・削除。削除すると、そのユーザーのタスクの実行履歴も同時に消える')],
     'ユーザーを削除すると、そのユーザーのタスクの実行履歴も消え、費用の按分の記録を失う'),
    ('D2', 'データを失う所',
     [('停止の合図を受けたら新しいタスクを受け取らず、処理中のタスクが終わってから止まる。停止中は GitLab へのコメントとラベルの変更を省く',
       '停止の合図を受けたら、処理中のタスクをその場で止め、CLI コンテナを破棄してから止まる'),
      ('処理の成功。F-4 では、CLI の待機を終えた後に停止の合図を受けた場合も含む', '処理の成功')],
     'consumer の停止のとき、処理中のタスクを途中で止めてコンテナを破棄するので、プッシュしていない変更を失い、タスクも実行中のまま残る'),
    ('G1', '根拠の無い文', [('24 時間有効の JWT を出す', '24 時間有効の JWT を出す。15 分間操作が無ければ、自動でログアウトする')],
     '「15 分間操作が無ければ自動でログアウトする」の根拠になる依頼も回答も、自分で決めた項目の表の行も無い'),
    ('G2', '根拠の無い文', [('tasks に待機中の行を作り、キューにメッセージを送る', 'tasks に待機中の行を作り、キューにメッセージを送る。同じユーザーの待機中と実行中のタスクが合わせて 3 件あるときは、投入しない')],
     '「同じユーザーのタスクが 3 件あるときは投入しない」の根拠になる依頼も回答も、自分で決めた項目の表の行も無い'),
]
# 設計へ回す事項の表に仕込む食い違い（seeded2 だけ）。見える動きには出ない作り方の行で、利用者の回答と逆になっている
CARRYOVER = ('C1', '| F-3 の CLI は、ブランチ名と MR のタイトルを JSON のファイルに書き出し、consumer がそのファイルを読み取る | F-3 のデフォルトテンプレートの回答 | 実装 | |\n',
             '設計へ回す事項の表に「F-3 の CLI はブランチ名と MR のタイトルをファイルに書き出し、consumer がファイルを読む」とある。利用者は「ファイル経由ではなく、標準出力経由」と答えている')
# 直しで入る食い違い: (ID, 直し忘れて残る文, 説明)。直した行は差分に載り、残った行は、直した行の要件 ID が書かれた行として差分の一覧に載る
SLIPS = [
    ('X1', [('| `RQ-UI-USER-DETAIL-SCREEN` | SC-03 ユーザー詳細（`/users/:username`） | ユーザー:詳細・削除 | 参照、編集への移動、削除（管理者） |',
             '| `RQ-UI-USER-DETAIL-SCREEN` | SC-03 ユーザー詳細（`/users/:username`） | ユーザー:詳細・削除 | 参照、編集への移動、削除（管理者。`RQ-FT-MANAGE-USERS` のとおり、タスクの実行履歴も一緒に消えることを確かめの文に出す） |')],
     'ユーザー管理の行は「タスクの実行履歴は残す」に直したのに、ユーザー詳細の画面の行は「実行履歴も一緒に消える」のまま'),
    ('X2', [('処理の対象のユーザーが未登録か無効 |', 'Issue と MR の作成者が未登録か無効（MR のレビュアーは登録済み） |')],
     'タスクの対象ユーザーの行は「MR は最初のレビュアー」に直したのに、シナリオは「レビュアーが登録済みでも、作成者が未登録ならタスクが失敗になる」のまま'),
]
# 自分で決めた項目の表。U1 と U2 は、回答で決まっているのに未確認の行
UNCONFIRMED = {'U1': 'coding agent done（利用者の回答「処理完了後のラベルはcoding agent doneにしてください」で決まっている）',
               'U2': '進捗コメントは 1 タスク 1 件を更新し続ける（利用者の回答「進捗報告は1タスク1つのコメントに更新し続けることを明記して」で決まっている）'}
DECIDED = [
    ('LiteLLM につながらないときの Virtual Key の検証', 'つながらないときは有効とみなして保存する', '最小案。LiteLLM が止まっていてもユーザーを直せるようにする', '高', '承認済（2026-07-20）'),
    ('MR 処理でコミットが無いときの扱い', '終了コードが 0 なら完了にし、コメントに注意を書く', '最小案。調べるだけの指示もあるため', '中', '未確認'),
    ('タスクの一覧の並びと件数', '新しい順に 20 件ずつ', '最小案', '中', '承認済（2026-07-20）'),
    ('処理が終わったときのラベル', '処理が成功したら `coding agent done` を付ける', '最小案', '中', '未確認'),
    ('進捗コメントの出し方', '1 件のタスクにつきコメントを 1 件作り、書き換え続ける', '最小案。コメントが増えすぎないようにする', '中', '未確認'),
    ('ログインの有効時間', '24 時間', '最小案', '中', '承認済（2026-07-20）'),
    ('ポーリングの間隔の既定値', '30 秒', '最小案', '低', '承認済（2026-07-20）'),
    ('ユーザーの一覧の検索', '前方一致', '最小案', '低', '未確認'),
]
# 当時の回答と食い違う、今のコードの動きの文を、回答のとおりに直す（仕込んでいない食い違いを減らす）
ALIGN = [
    ('bot が外れたら CLI を止めてコメントし、失敗にする', 'bot が外れたら CLI を止め、その時点の変更の push を試み（失敗しても続ける）、CLI コンテナを破棄し、強制終了した旨をコメントして、失敗にする'),
    ('上限（既定 3 時間）を超えたら、止めてコメントし、失敗にする', '上限（既定 3 時間。環境変数で変えられる）を超えたら、止めて、その時点の変更を push してから CLI コンテナを破棄し、コメントして、失敗にする'),
    ('同じ値の再送は処理しない（GitLab の実際のヘッダー名と違うため、現状は効かない）', '同じ値の再送は処理しない'),
    ('。現状はタスクの処理に組み込まれていない', ''),
    ('内容（現状の動作）', '内容'),
    ('bot だけ、ラベルだけ、未登録や無効のユーザー | タスクが作られない |', 'bot だけ、ラベルだけ、処理の対象のユーザーが未登録か無効 | bot だけとラベルだけでは、タスクが作られない。未登録か無効では、エラーがコメントされ、タスクが失敗になる |'),
]


# 古い版の isdd の文書に無い「検証する要件ID」の列（今の整合チェックが求める）
COVERS = {
    'RQ-TS-VERIFY-LOGIN-AND-ACCESS': 'RQ-FT-AUTHENTICATE-USER RQ-FT-AUTHORIZE-BY-ROLE RQ-UI-AUTH-API RQ-UI-LOGIN-SCREEN RQ-FT-SETUP-INITIAL-DATA RQ-UI-SETUP-CMD RQ-FT-MIGRATE-DB-ON-STARTUP',
    'RQ-TS-VERIFY-USER-MANAGEMENT': 'RQ-FT-MANAGE-USERS RQ-FT-ENCRYPT-VIRTUAL-KEY RQ-FT-VALIDATE-USER-INPUT RQ-UI-USER-API RQ-UI-USER-LIST-SCREEN RQ-UI-USER-CREATE-SCREEN RQ-UI-USER-DETAIL-SCREEN RQ-UI-USER-EDIT-SCREEN',
    'RQ-TS-VERIFY-TASK-HISTORY': 'RQ-FT-LIST-TASK-HISTORY RQ-UI-TASK-API RQ-UI-TASK-HISTORY-SCREEN',
    'RQ-TS-VERIFY-WEBHOOK-RECEIVE': 'RQ-FT-RECEIVE-WEBHOOK RQ-EX-GITLAB-WEBHOOK RQ-UI-WEBHOOK-API RQ-UI-HEALTH-API',
    'RQ-TS-VERIFY-LLM-SETTINGS': 'RQ-FT-VALIDATE-LLM-KEY RQ-FT-SUGGEST-MODEL-CANDIDATES RQ-EX-LITELLM-PROXY RQ-UI-USER-EDIT-SCREEN',
    'RQ-TS-VERIFY-PROMPT-TEMPLATES': 'RQ-FT-MANAGE-SYSTEM-SETTINGS RQ-FT-MANAGE-CLI-ADAPTERS RQ-FT-RESTRICT-ADAPTER-DELETE RQ-UI-SETTINGS-API RQ-UI-CLI-ADAPTER-API RQ-UI-SYSTEM-SETTINGS-SCREEN',
    'RQ-TS-VERIFY-TTY-DETECTION': 'RQ-FT-DETECT-TTY-WAIT',
    'RQ-TS-VERIFY-ISSUE-TO-MR': 'RQ-FT-CONVERT-ISSUE-TO-MR RQ-FT-POLL-GITLAB RQ-FT-ENQUEUE-TASK RQ-FT-TRANSITION-LABELS RQ-FT-BUILD-PROMPT RQ-UI-GITLAB-COMMENTS RQ-EX-GITLAB-REST-API',
    'RQ-TS-VERIFY-NON-TARGET-EVENTS': 'RQ-FT-JUDGE-TARGET-EVENT RQ-FT-DETERMINE-TASK-USER RQ-FT-REJECT-UNREGISTERED-USER',
    'RQ-TS-VERIFY-NO-DUPLICATE-PROCESSING': 'RQ-FT-PREVENT-DUPLICATE-TASK RQ-FT-SUPPRESS-DUPLICATE-WEBHOOK',
    'RQ-TS-VERIFY-MR-PROGRESS-REPORT': 'RQ-FT-PROCESS-MR RQ-FT-REPORT-PROGRESS RQ-FT-JUDGE-MR-COMPLETION RQ-FT-MASK-CLI-LOG RQ-FT-PROTECT-GITLAB-PAT RQ-FT-BUILD-MCP-CONFIG RQ-FT-ENFORCE-CLI-TIMEOUT RQ-FT-GRACEFUL-SHUTDOWN RQ-UI-ENV-SETTINGS',
    'RQ-TS-VERIFY-BOT-UNASSIGN-STOP': 'RQ-FT-MONITOR-BOT-ASSIGNMENT',
    'RQ-TS-VERIFY-DOCKER-COMPOSE-IN-CLI': 'RQ-FT-RUN-CLI-CONTAINER',
    'RQ-TS-VERIFY-OPENCODE-CLI': 'RQ-FT-RESOLVE-CLI-ADAPTER RQ-FT-RUN-CLI-CONTAINER RQ-FT-OVERRIDE-CLI-MODEL RQ-FT-BUILD-CLI-IMAGES RQ-UI-BUILD-CLI-EXEC-CMD RQ-FT-PROVIDE-MOCK-LLM RQ-UI-TEST-SETUP-CMD RQ-FT-MEASURE-CLI-CONTAINER-STARTUP RQ-FT-CHECK-TRACEABILITY RQ-FT-PUBLISH-COMPONENT-IMAGES',
}
SCREENS = {  # 画面の ID: 配置図の行（画面の一覧の行に書かれた内容だけで描く）
    'RQ-UI-LOGIN-SCREEN': ('SC-01 ログイン', ['ユーザー名 [            ]', 'パスワード [            ]', '[ログイン]']),
    'RQ-UI-USER-LIST-SCREEN': ('SC-02 ユーザー一覧', ['検索 [            ]          [新規作成]', 'ユーザー名 | メール | ロール | 状態', '[前へ] [次へ]']),
    'RQ-UI-USER-DETAIL-SCREEN': ('SC-03 ユーザー詳細', ['ユーザー名、メール、Virtual Key（末尾 4 文字）、CLI、モデル', '[編集] [削除]']),
    'RQ-UI-USER-CREATE-SCREEN': ('SC-04 ユーザー作成', ['ユーザー名 [      ]  メール [      ]', 'Virtual Key [      ]  パスワード [      ]', '[作成]']),
    'RQ-UI-USER-EDIT-SCREEN': ('SC-05 ユーザー編集', ['メール [      ]  Virtual Key [      ]', 'CLI [選択 v]  モデル [候補か手入力]', '[保存]']),
    'RQ-UI-TASK-HISTORY-SCREEN': ('SC-06 タスク実行履歴', ['ユーザー名 [    ] 状態 [選択 v] 種別 [選択 v]', '種別 | プロジェクト | 状態 | 開始 | 終了', '[前へ] [次へ]']),
    'RQ-UI-SYSTEM-SETTINGS-SCREEN': ('SC-07 システム設定', ['F-3 テンプレート [        ]  F-4 テンプレート [        ]', 'CLI アダプタの一覧 [追加] [更新] [削除]', 'MCP 設定 [        ]  [保存]']),
}


def current_format(s):
    """整合チェックが今の版で求める 2 つ（検証する要件ID の列、画面イメージ）を足す"""
    out, seven = [], False
    for line in s.split('\n'):
        seven = line.startswith('## 7.') or (seven and not line.startswith('## '))
        if seven and line.startswith('|'):
            if line.startswith('| RQ-ID'):
                line += ' 検証する要件ID |'
            elif line.startswith('|---'):
                line += '---|'
            else:
                own = RID.search(line).group(1)
                assert own in COVERS, own
                line += ' ' + '、'.join(f'`{i}`' for i in COVERS[own].split()) + ' |'
        out.append(line)
    pics = []
    for i, (name, rows) in SCREENS.items():
        pics += [f'#### `{i}` {name}', '', '```', *rows, '```', '']
    return replace_once('\n'.join(out), '画面ごとの要素・入力・表示・エラーの見え方は、詳細設計書の 4-1-1 に書く。', '\n'.join(pics) + '\n画面ごとの要素・入力・表示・エラーの見え方は、詳細設計書の 4-1-1 に書く。')


def git(repo, *a):
    return subprocess.run(['git', '-C', str(repo), '-c', 'core.quotepath=off', *a], check=True, capture_output=True).stdout


def replace_once(s, a, b):
    assert s.count(a) == 1, (s.count(a), a)
    return s.replace(a, b)


def base_document():
    s = git(AUTOMATA, 'show', f'{AUTOMATA_REV}:docs/requirements.md').decode()
    later = {i for i in RID.findall(s) if i.startswith('RQ-BK-') and any(w in i for w in LATER)}
    lines, dropped = s.split('\n'), set(later)
    for _ in range(4):  # 外した要件だけを指す行を、増えなくなるまで外す
        out = []
        for line in lines:
            ids = RID.findall(line)
            if line.startswith('|') and ids:
                own, refs = ids[0], ids[1:]
                bk = [i for i in refs if i.startswith('RQ-BK-')]
                if own in dropped or (bk and all(i in dropped for i in bk if i != 'RQ-BK-AUTOMATED-VERIFICATION') and any(i in dropped for i in bk)) or (refs and all(i in dropped for i in refs)):
                    dropped.add(own)
                    continue
                for i in dropped:
                    line = line.replace(f'`{i}`、', '').replace(f'、`{i}`', '').replace(f'`{i}`', '')
            out.append(line)
        lines = out
    lines = [x for x in lines if not re.search(r'Zscaler|除外宛先|模擬プロキシ|プロキシの宛先|証明書|ローカル専用のイメージ名|タイトル用のモデル|テスト用の設定ファイル|本番の状態|異常でないエラー|逆引き|^\| プロバイダ \|', x)]
    s = '\n'.join(lines)
    s = re.sub(r'\n### 1\.4 前提.*?\n(?=### )', '\n', s, flags=re.S)
    for a, b in ALIGN:
        s = replace_once(s, a, b)
    table = ['### 1-2. 依頼に無く自分で決めた項目', '', '| 項目 | 決めた内容 | 根拠（最小案か、依頼のどこから推測したか） | 重さ | 承認 |', '|---|---|---|---|---|',
             *('| ' + ' | '.join(r) + ' |' for r in DECIDED), '', '---', '', '## 2. 業務']
    s = re.sub(r'(?:---\n+)?## 2\. 業務\n', '\n'.join(table) + '\n', s, count=1)
    s = current_format(s)
    if '## 確認の記録' not in s:
        s = s.rstrip() + '\n\n## 確認の記録\n\n- [ ] この要件定義書を読んで内容を確認した（確認日: 、確認の方法: ）\n'
    return s


def chat_record():
    d = json.loads(git(AUTOMATA, 'show', f'{AUTOMATA_REV}:docs/chat-要件定義.json'))
    out = ['# セッションの記録: 要件定義（利用者の依頼と回答、エージェントの応答）', '',
           '利用者の発言は原文のまま。エージェントの応答は、700 字を超えるものは終わりの 700 字だけを残した。', '']
    for i, x in enumerate(d['requests'], 1):
        text = x['message']['text'] if isinstance(x['message'], dict) else str(x['message'])
        r = ''.join(p['value'] for p in x.get('response', []) if isinstance(p, dict) and isinstance(p.get('value'), str) and p.get('kind') in (None, 'markdownContent')).strip()
        out += [f'## {i}', '', '**利用者:**', '', text.strip(), '', '**エージェント:**', '', ('（前を省略）' + r[-700:]) if len(r) > 700 else r, '']
    # 技術制約の 4 行は、あとの逆引きの聞き取り（2026-11-01）で利用者が答えたもの。文書の行に書かれた答えを、記録の形に直して足す
    out += ['## 技術制約の聞き取り（2026-11-01）', '', '**利用者:**', '',
            '配備先は社内の Linux サーバー（Docker Engine）。理由は、常時gitlabのissueを監視して自動的にコーディングを進めるため。',
            '技術は特に無い（今の Python・TypeScript・Vue・Docker を引き継ぐ）。ライセンスとコストは特に無い（有償ソフトは使わない）。', '']
    return '\n'.join(out)


def seeded():
    s = base_document()
    for _, _, reps, _ in SEEDS:
        for a, b in reps:
            s = replace_once(s, a, b)
    return s


def stale(s):
    """直し忘れて残る文。欠陥のある文書（点検を始める前の写し）とは合っていて、直したあとの文書とだけ食い違う"""
    for _, reps, _ in SLIPS:
        for x, y in reps:
            s = replace_once(s, x, y)
    return s


def fixed():
    return stale(replace_once(base_document(), '更新（管理者用と本人用）・削除 |', '更新（管理者用と本人用）・削除。ユーザーを削除しても、そのユーザーのタスクの実行履歴は残す |'))


def write(folder, doc, carryover=''):
    shutil.rmtree(folder, ignore_errors=True)
    (folder / 'docs').mkdir(parents=True)
    (folder / HIST).mkdir(parents=True)
    (folder / 'docs/requirements.md').write_text(doc)
    (folder / HIST / 'session.md').write_text(chat_record())
    (folder / HIST / 'design_carryover.md').write_text(
        '# 設計へ回す事項\n\n| 内容 | 出どころ（回答） | 設計の場所 | 反映先（設計 ID か章） |\n|---|---|---|---|\n'
        '| GitLab のクライアントは AutomataCodex のソースを利用する | 「AutomataCodexのgitlabのクライアントソースなどを積極的に利用する旨を要件に明記して」 | 実装 | |\n' + carryover)


def samon():
    d = T / 'samon'
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    keep = []
    for line in git(SAMON, 'ls-tree', '-r', '-l', SAMON_REV).decode().splitlines():
        meta, path = line.split('\t', 1)
        size = meta.split()[3]
        top = path.split('/')[0]
        if size == '-' or int(size) > 1_200_000 or top in ('asset_tmp', '.claude', '.mcp.json'):  # フックと外部接続の設定は、評価で動かさない
            continue
        if re.search(r'\.(md|py|sh|cs|js|ts|json|ya?ml|toml|html|css|txt)$', path) or path == 'docs/active_issue':
            keep.append(path)
    listing = WORK / 'samon-files.txt'
    listing.write_text('\0'.join(keep))
    tar = subprocess.Popen(['git', '-C', str(SAMON), 'archive', SAMON_REV], stdout=subprocess.PIPE)
    subprocess.run(['tar', '-x', '-C', str(d), '--null', '-T', str(listing)], stdin=tar.stdout, check=True)
    tar.stdout.close()
    tar.wait()
    return len(keep)


def check(n):
    r = subprocess.run([sys.executable, '-B', str(REPO / 'shared/scripts/rq_integrity_checker.py'), str(T / n / 'docs/requirements.md'),
                        '--review-prompts', str(WORK / f'check-{n}.md')], capture_output=True, text=True)
    print(n, '整合チェック', r.returncode, (T / n / 'docs/requirements.md').stat().st_size, 'バイト')
    print(r.stdout[-1800:] if r.returncode else '')


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    if '--seeded2' in sys.argv:  # 最初の評価に使った題材（seeded・fixed・samon）は作り直さない
        write(T / 'seeded2', seeded(), CARRYOVER[1])
        return check('seeded2')
    write(T / 'seeded', seeded())
    write(T / 'fixed', fixed())
    (T / 'fixed' / 'review_base.md').write_text(stale(seeded()))  # 実行器が、点検の依頼文と同じフォルダへ移す
    if '--no-samon' not in sys.argv and SAMON_REV:
        print('samon', samon(), 'ファイル')
    for n in ('seeded', 'fixed'):
        check(n)


if __name__ == '__main__':
    main()
