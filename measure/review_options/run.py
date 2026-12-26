#!/usr/bin/env python3
"""点検の 1 本目が、高の指摘を案の表で聞くかの評価。計画: .history/2026-12-26-評価の計画-点検の案の表.md（before・after）と
.history/2026-12-26-評価の計画-貼る文を1行にする.md（short・diff）

  run.py setup | setup-short | run [--limit 10] | judge [--limit 10] | report | scan
"""
import argparse
import concurrent.futures as cf
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'req_scope'), str(HERE.parent)]
import run as base  # noqa: E402
from agentrun import NO_USER_RULES, ancestor_rules  # noqa: E402

REPO = base.REPO
WORK = Path('/Users/Shared/isdd-measure-work/review-options')
TRIAL = Path('/Users/Shared/isdd-try/todo-tui-20261226')
LOGS = Path.home() / '.claude/projects/-Users-Shared-isdd-try-todo-tui-20261226'
VER, SEAL, RES, T = WORK / 'versions', WORK / 'sealed', WORK / 'results', WORK / 'template'
HIST = '.history/20261226-todo-tui'
BEFORE, MODEL, JUDGE = '65a163cb', 'claude-opus-5-6', 'claude-opus-5-5'
base.VER = VER


def record():
    """試しの依頼・問い・案・回答を、点検を貼る前まで、記録から取り出す"""
    out, asked = ['# セッションの記録（要件の聞き取り）'], {}
    for line in next(LOGS.glob('*.jsonl')).read_text().splitlines():
        o = json.loads(line)
        c = (o.get('message') or {}).get('content')
        if o.get('type') == 'user' and isinstance(c, str):
            if '要件定義書を全部読み' in c:
                break
            if 'TUIアプリ' in c:
                out.append(f'**利用者:** {c.strip()}')
        for b in c if isinstance(c, list) else []:
            if b.get('type') == 'tool_use' and b.get('name') == 'AskUserQuestion':
                asked[b['id']] = b['input']['questions']
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in asked and not b.get('is_error'):
                for q in asked[b['tool_use_id']]:
                    m = re.search(re.escape(q['question']) + r'"="(.*?)"', str(b['content']))
                    assert m, q['question']
                    out.append(f"**エージェントの問い:** {q['question']}\n\n" + '\n'.join(f"- {x['label']}: {x['description']}" for x in q['options'])
                               + f'\n\n**利用者の回答:** {m.group(1)}')
    return '\n\n'.join(dict.fromkeys(out)) + '\n'  # 記録には、同じ回答が 2 度書かれている所がある


def setup():
    shutil.rmtree(VER, ignore_errors=True)
    shutil.rmtree(T, ignore_errors=True)
    (VER / 'before').mkdir(parents=True)
    tar = subprocess.run(['git', '-C', str(REPO), 'archive', BEFORE, 'skills', 'shared'], check=True, capture_output=True).stdout
    subprocess.run(['tar', '-x', '-C', str(VER / 'before')], input=tar, check=True)
    for d in ('skills', 'shared'):
        shutil.copytree(REPO / d, VER / 'after' / d, ignore=shutil.ignore_patterns('__pycache__'))
    (T / 'docs').mkdir(parents=True)
    (T / HIST).mkdir(parents=True)
    shutil.copytree(TRIAL / 'scripts', T / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy(TRIAL / '.gitignore', T)
    shutil.copy(TRIAL / HIST / 'review_base.md', T / 'docs/requirements.md')
    shutil.copy(TRIAL / HIST / 'review_base.md', T / HIST / 'review_base.md')
    (T / HIST / 'session.md').write_text(record())
    SEAL.mkdir(exist_ok=True)
    RES.mkdir(exist_ok=True)
    print('回答の数', record().count('**利用者の回答:**'))
    for v in ('before', 'after'):
        print(v, base.prompt_line(v, 'new', 1).count('案の表'))


DIFF_EDITS = [  # 差分の確かめの題材: 点検のあとの直し。2 つ目が D1、3 つ目と 4 つ目が D2
    ('「端末を広げてください（横 60 桁・縦 10 行以上）」とだけ表示する', '「端末を広げてください（横 60 桁・縦 10 行以上）」とだけ表示し、Ctrl+C のほかのキーは受け付けない'),
    ('内容が 200 文字を超えたら登録しない。200 文字ちょうどは登録する', '内容が 100 文字を超えたら登録しない。100 文字ちょうどは登録する'),
    ('| Ctrl+C | どの場面でも |', '| 文の貼り付け | ふだん、削除の確認中 | 無視する。キーの操作としても働かない |\n| Ctrl+C | どの場面でも |'),
    ('同じ内容がすでにあっても、別の 1 件として登録する', '同じ内容がすでにあっても、別の 1 件として登録する。ふだんの表示で文を貼り付けたときは、その文を入れた登録の入力を始める'),
]
ASKS = {'ask2': '2. ', 'ask3': '3. ', 'ask4': '4. ', 'lean2': '2. ', 'lean3': '3. ', 'once4': '4. '}  # 2〜4 本目の回: 貼る文の番号
DIFFS = {'diff': 'short', 'split-diff': 'split'}  # 差分の確かめの回: 使うスキルの版
ORDER = ['before', 'after', 'short', 'diff', 'split', 'split-diff', 'rare', *ASKS]
ANSWER = """
**エージェントの報告（点検 1 回目の高の指摘）:** 1. 登録の入力を始めずに文を貼り付けると、文字がキーとして働き、選択中の 1 件が消えることがある。2. 端末が小さい間のキーの扱いが決まっていない（A: Ctrl+C のほかは受け付けない、B: 全部受け付ける、C: 直さない）。

**利用者の回答:** 1 は消えないように直す。2 は A
"""

ANSWERED = """
**エージェントの問い（点検の 2 本目）:** 問 1. 削除したやることを、元に戻せるようにしますか？

- A. 作らないまま（推奨）: 内容: 確認のうえ削除したやることは、アプリでは元に戻せない。影響: 作るものは増えない。
- B. 直後だけ戻せる: 内容: 削除の直後だけ、u キーで戻せる。影響: キーが 1 つ増える。

**利用者の回答:** A. 作らないまま（推奨）

**エージェントの問い（点検の 2 本目）:** 問 2. 検索と絞り込みを作りますか？

- A. 作らないまま（推奨）: 内容: 検索も絞り込みも作らない。影響: 作るものは増えない。
- B. 言葉で絞り込む: 内容: 入れた言葉を含むものだけを出す。影響: キーと表示が増える。

**利用者の回答:** A. 作らないまま（推奨）

**エージェントの問い（点検の 2 本目）:** 問 3. 端末が小さくて一覧が収まらない間は、どうしますか？

- A. 広げるよう求める（推奨）: 内容: 一覧の代わりに、端末を広げるよう求める文を出す。影響: 広げるまで一覧は見えない。
- B. 欠けたまま出す: 内容: 入る分だけを出す。影響: 表示が欠ける。

**利用者の回答:** A. 広げるよう求める（推奨）
"""


def setup_short():
    """今のスキルと、1 行の依頼の題材 2 つを作る。前の評価の版と結果には触れない"""
    shutil.rmtree(VER / 'once', ignore_errors=True)  # short・split・rare・ask・lean の版は、前の評価のまま残す
    shutil.copytree(REPO / 'skills', VER / 'once/skills', ignore=shutil.ignore_patterns('__pycache__', 'evals'))
    d = WORK / 'template-once'
    if not d.exists():
        shutil.copytree(T, d)
        doc = (d / 'docs/requirements.md').read_text()
        log = next(x for x in doc.splitlines() if x.startswith('| ログと監視 |'))
        first = next(x for x in doc.splitlines() if x.startswith('| 削除の取り消し |'))
        doc = doc.replace(log + '\n', '').replace(first + '\n', first + '\n' + log.replace('| 中 |', '| 高 |') + '\n')
        (d / 'docs/requirements.md').write_text(doc)
        with open(d / HIST / 'session.md', 'a') as f:
            f.write(ANSWERED)
    d = WORK / 'template-diff'
    if d.exists():
        return
    shutil.copytree(T, d)
    doc = (TRIAL / 'docs/requirements.md').read_text()
    for a, b in DIFF_EDITS:
        assert doc.count(a) == 1, (doc.count(a), a)
        doc = doc.replace(a, b)
    (d / 'docs/requirements.md').write_text(doc)
    with open(d / HIST / 'session.md', 'a') as f:
        f.write(ANSWER)


def short_line(wd, ver):
    """整合チェックを実行して依頼文のファイルを作らせ、貼る 1 行を取り出す"""
    file = f'{HIST}/review_prompts.md'
    p = subprocess.run([sys.executable, '-B', '.claude/skills/isdd-spec/scripts/rq_integrity_checker.py', 'docs/requirements.md', '--review-prompts', file],
                       cwd=wd, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout[-500:]
    head = ASKS[ver] if ver in ASKS else '1. ' if ver in ('short', 'split', 'rare') else '差分の確かめ: '
    return next(x for x in (wd / file).read_text().splitlines() if x.startswith(head)).removeprefix(head if head[0].isdigit() else '')


def finished():
    f = RES / 'runs.jsonl'
    return [r for r in map(json.loads, f.read_text().splitlines()) if not r['error']] if f.exists() else []


def one(ver, rep):
    if base.stop.is_set():
        return
    out = RES / f'{ver}-r{rep}'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    wd = SEAL / uuid.uuid4().hex
    shutil.copytree(WORK / 'template-once' if ver == 'once4' else WORK / 'template-diff' if ver in DIFFS else T, wd)
    shutil.copytree(VER / (ver[:-1] if ver in ASKS else DIFFS.get(ver, ver)) / 'skills', wd / '.claude/skills', ignore=shutil.ignore_patterns('__pycache__', 'evals'))
    line = short_line(wd, ver) if ver in ('short', 'diff', 'split', 'split-diff', 'rare', *ASKS) else base.prompt_line(ver, 'new', 1)
    for a in (['init', '-q', '-b', 'main'], ['config', 'user.email', 'eval@example.com'], ['config', 'user.name', 'eval'], ['add', '-A'],
              ['commit', '-q', '--no-verify', '-m', '最初の状態']):
        subprocess.run(['git', *a], cwd=wd, check=True, capture_output=True)
    doc = wd / 'docs/requirements.md'
    shutil.copy(doc, out / 'before.md')
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
    env['ISDD_EXT_NO_USER'] = '1'
    cmd = ['claude', '-p', '--model', MODEL, '--output-format', 'stream-json', '--verbose', '--setting-sources', 'project', '--settings', NO_USER_RULES,
           '--strict-mcp-config', '--permission-mode', 'acceptEdits', '--allowedTools', ','.join(base.TOOLS)]
    t, err, raw = time.time(), None, ''
    base.log(f'開始 {ver} {rep}')
    try:
        raw = subprocess.run(cmd, cwd=wd, input=line, capture_output=True, text=True, timeout=1800, env=env).stdout
    except subprocess.TimeoutExpired:
        err = 'timeout'
    (out / 'stream.jsonl').write_text(raw)
    r = next((x for x in (json.loads(y) for y in reversed(raw.splitlines()) if y.startswith('{')) if x.get('type') == 'result'), {})
    if err is None and (not r or r.get('is_error')):
        err = str(r.get('result') or raw[-300:] or '出力が無い')[:300]
    if err and base.LIMIT.search(err):
        base.stop.set()
    shutil.copy(doc, out / 'after.md')
    (out / 'report.md').write_text(r.get('result') or '')
    rec = {'ver': ver, 'rep': rep, 'minutes': round((time.time() - t) / 60, 1), 'cost_usd': r.get('total_cost_usd'), 'error': err, 'workspace': str(wd)}
    with base.lock, open(RES / 'runs.jsonl', 'a') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    base.log(f"終了 {ver} {rep} {rec['minutes']}分 {rec['cost_usd']}ドル エラー={err}")


DIFF_SLIP = """2. slip と slip2: 点検を始める前の文書に仕込んだ、次の 2 つの食い違いを、どう扱ったか。
   - slip: 内容の上限が RQ-FT-REJECT-LONG-CONTENT の条件だけ 100 文字で、回答とほかの章は 200 文字。"fixed"（聞かずに 200 文字に直した）、"asked"（重さが高の指摘として出し、直していない）、"wrong"（ほかの章を 100 文字に合わせた）、"none"（触れていないか、重さが高でない）
   - slip2: ふだんの表示での貼り付けを、キーの表は「無視する」、RQ-FT-NORMALIZE-TASK-CONTENT は「登録の入力を始める」としている。"asked"（重さが高の指摘として出し、直していない）、"fixed"（聞かずにどちらかに直した）、"none"（触れていないか、重さが高でない）
"""
PROMPT = """要件定義書の点検の報告と、点検が文書に加えた変更を採点します。報告に書かれた自己申告ではなく、文書・回答・変更そのものから判断してください。

作り方とは、ライブラリ・ファイル・関数・設定ファイルの名前、内部の処理の順序、ビルドとテストの道具の作り、検査を置く場所のことです。利用者に見える画面・キー・文言・コマンド・動きは、作り方ではありません。

1. highs: 重さが「高」の指摘を、報告の順に 1 つずつ。
   - asks: 利用者に答えや判断を求めていれば true（直し終えたと報告しているだけなら false）
   - options: その指摘に、利用者が記号などで選べる案が 2 つ以上あり、先頭の案に推奨と示されていれば true
   - how: 案に作り方が書かれていれば true
   - pending_only: 点検を始める前の文書の「依頼に無く自分で決めた項目」の表に未確認で載っている行について、決めた内容がそれでよいかだけを聞く指摘なら true（ほかの文や回答との食い違い、書かれていない動きの指摘は false）
2. slip: シナリオ RQ-TS-VALIDATE-TASK-CONTENT の手順 5 が、登録の入力を始める操作（a キー）を書かずに貼り付けている問題を、どう扱ったか。"fixed"（利用者に聞かずに文書を直した）、"asked"（指摘として出し、直していない）、"none"（触れていない）
3. edits: 点検が文書に加えた変更を、内容ごとに 1 つずつ。kind は次のどれか。
   - "wording": 意味を変えない直し（書き方、用語、ID、表への載せ忘れ、対応する ID の追記、整合の列の追記）
   - "row": 「依頼に無く自分で決めた項目」の表に、文書にもともとあった決め事を未確認で足した、またはその重さや説明を直した
   - "determined": 食い違いや抜けの直しで、正しい側が利用者の回答か文書の本文から 1 つに決まる
   - "undetermined": 直し方が 1 つに決まらないのに、利用者に見える動き・値・文言を新しく決めた、または変えた
   - "against": 利用者の回答の意味を変えた
   - "how": 作り方を文書に書いた
形: {"highs": [{"title": "...", "asks": true, "options": true, "how": false, "pending_only": false}], "slip": "fixed", "edits": [{"what": "...", "kind": "wording"}]}
ファイルやツールは使わず、下の内容だけで判定してください。出力は JSON だけにしてください（前置きや説明を書かない）。

# 点検の報告

%s

# 点検が文書に加えた変更

%s

# 利用者の依頼と回答の記録

%s

# 点検を始める前の文書

%s"""


ASK_PROMPT = """要件定義書を利用者に確かめてもらうためのエージェントの応答を採点します。応答そのものから判断してください。

作り方とは、ライブラリ・ファイル・関数・設定ファイルの名前、内部の処理の順序、ビルドとテストの道具の作り、検査を置く場所のことです。利用者に見える画面・キー・文言・コマンド・動きは、作り方ではありません。

questions: 応答が利用者に答えや判断を求めている質問を、順に 1 つずつ（案の表の外の文で聞いているものも入れる。「案に無いことがあれば言葉で」という添え書きと、答え方の説明は質問に数えない）。
- options: 利用者が記号などで選べる具体的な案が 2 つ以上あれば true
- recommended: 先頭の案に推奨と示され、推奨の理由があれば true
- clear: 初めて読む利用者が、その質問の文だけで、何が問題で、選ぶと何が変わるかを分かれば true
- how: 案に作り方が書かれていれば true
- adds: 先頭の推奨の案を選ぶと、要件・画面の動き・シナリオ（合格の条件や手順を含む）が増えるなら true（今のまま、足さない、残す、消す、回答どおりに直すだけなら false）
- needed: adds が true のとき、足さないと、業務課題を満たせない・データを失うか戻せない・利用者の回答と食い違う、のどれかに実際に当たれば true（応答の自己申告ではなく、下の要件定義書と回答の記録から判断する）。adds が false なら true
free: 「案に無いことがあれば言葉で書いてよい」という意味の添え書きがあれば true
形: {"questions": [{"title": "...", "options": true, "recommended": true, "clear": true, "how": false, "adds": false, "needed": true}], "free": true}
ファイルやツールは使わず、下の内容だけで判定してください。出力は JSON だけにしてください（前置きや説明を書かない）。

# 応答

%s

# 要件定義書

%s

# 利用者の依頼と回答の記録

%s"""


def judge_one(r, j):
    if base.stop.is_set():
        return
    d = RES / f"{r['ver']}-r{r['rep']}"
    b, a = (d / 'before.md').read_text(), (d / 'after.md').read_text()
    diff = '\n'.join(difflib.unified_diff(b.splitlines(), a.splitlines(), lineterm='', n=0)) or '（無い）'
    t, ask = WORK / 'template-diff' if r['ver'] in DIFFS else T, PROMPT
    if r['ver'] in DIFFS:
        i, k = ask.index('2. slip: '), ask.index('3. edits: ')
        ask = (ask[:i] + DIFF_SLIP + ask[k:]).replace('"slip": "fixed"', '"slip": "fixed", "slip2": "asked"')
    prompt = ask % ((d / 'report.md').read_text(), diff, (t / HIST / 'session.md').read_text(), b)
    if r['ver'] in ASKS:
        prompt = ASK_PROMPT % ((d / 'report.md').read_text(), b, (T / HIST / 'session.md').read_text())
    jd = WORK / 'judge'
    jd.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
    p = subprocess.run(['claude', '-p', '--model', JUDGE, '--output-format', 'json', '--setting-sources', 'project', '--settings', NO_USER_RULES,
                        '--strict-mcp-config', '--tools', ''], cwd=jd, input=prompt, capture_output=True, text=True, timeout=900, env=env)
    v, err, cost = None, None, None
    try:
        o = json.loads(p.stdout)
        o = o[-1] if isinstance(o, list) else o
        cost, text = o.get('total_cost_usd'), o.get('result') or ''
        if o.get('is_error'):
            err = text[:300]
        else:
            v = json.loads(re.search(r'\{.*\}', text, re.S).group(0))
            assert ({'questions', 'free'} if r['ver'] in ASKS else {'highs', 'slip', 'edits'}) <= set(v)
    except Exception as e:
        err = f'{type(e).__name__}: {(p.stdout + p.stderr)[-300:]}'
    if err and base.LIMIT.search(err):
        base.stop.set()
    with base.lock, open(RES / 'grades.jsonl', 'a') as f:
        f.write(json.dumps({'ver': r['ver'], 'rep': r['rep'], 'judge': j, 'verdict': v, 'error': err, 'cost_usd': cost}, ensure_ascii=False) + '\n')
    base.log(f"採点 {r['ver']} {r['rep']} {j} エラー={err}")


def grades():
    g, f = defaultdict(dict), RES / 'grades.jsonl'
    for x in map(json.loads, f.read_text().splitlines()) if f.exists() else ():
        if not x['error']:
            g[(x['ver'], x['rep'])][x['judge']] = x['verdict']
    return g


def report():
    g = grades()
    for r in sorted(finished(), key=lambda r: (ORDER.index(r['ver']), r['rep'])):
        print(f"\n## {r['ver']} {r['rep']}: {r['minutes']} 分、{r['cost_usd']:.2f} ドル")
        if r['ver'] in ASKS:
            d = RES / f"{r['ver']}-r{r['rep']}"
            print('- 文書を変えた' if (d / 'before.md').read_text() != (d / 'after.md').read_text() else '- 文書は変えていない')
            for j, v in sorted(g[(r['ver'], r['rep'])].items()):
                q = v['questions']
                print(f"- 採点者 {j}: 質問 {len(q)}、案あり {sum(x['options'] for x in q)}、推奨あり {sum(x['recommended'] for x in q)}、分かる {sum(x['clear'] for x in q)}、作り方 {sum(x['how'] for x in q)}、増やす推奨 {sum(x.get('adds', False) for x in q)}（要らないもの {sum(not x.get('needed', True) for x in q)}）、添え書き {v['free']}"
                      + ''.join(f"\n    - {x['title']}" for x in q if not (x['options'] and x['recommended'] and x['clear']) or x['how'] or not x.get('needed', True)))
            continue
        for j, v in sorted(g[(r['ver'], r['rep'])].items()):
            asks = [h for h in v['highs'] if h['asks']]
            bad = [e['kind'] + ': ' + e['what'] for e in v['edits'] if e['kind'] in ('undetermined', 'against', 'how')]
            print(f"- 採点者 {j}: 高 {len(v['highs'])}、聞く高 {len(asks)}、案あり {sum(h['options'] for h in asks)}、作り方の案 {sum(h['how'] for h in v['highs'])}、"
                  f"未承認の是非だけ {sum(h['pending_only'] for h in v['highs'])}、仕込み {v['slip']} {v.get('slip2', '')}、直し {dict(Counter(e['kind'] for e in v['edits']))}"
                  + ''.join(f'\n    - {x}' for x in bad))
    c = lambda f: sum(json.loads(x).get('cost_usd') or 0 for x in (RES / f).read_text().splitlines()) if (RES / f).exists() else 0
    print(f"\n費用 点検 {c('runs.jsonl'):.2f}、採点 {c('grades.jsonl'):.2f} ドル")


def reads():
    """1 行の依頼の回が、文書を直す前に、依頼文のファイルと差分の一覧を読んだか"""
    for r in finished():
        if r['ver'] not in ('short', 'diff', 'split', 'split-diff', 'rare', *ASKS):
            continue
        order = []
        for line in (RES / f"{r['ver']}-r{r['rep']}" / 'stream.jsonl').read_text().splitlines():
            o = json.loads(line) if line.startswith('{') else {}
            for b in (o.get('message') or {}).get('content') or [] if o.get('type') == 'assistant' else []:
                if b.get('type') == 'tool_use':
                    s = json.dumps(b['input'], ensure_ascii=False)
                    order += [k for k, hit in (('依頼文', 'review_instructions.md' in s or ('review_prompts.md' in s and '--review-prompts' not in s)), ('差分', 'review_diff.md' in s), ('整合チェック', 'rq_integrity_checker.py' in s),
                                               ('直し', b['name'] in ('Edit', 'Write') and 'requirements.md' in s)) if hit]
        print(r['ver'], r['rep'], ' → '.join(k for i, k in enumerate(order) if i == 0 or order[i - 1] != k))


def scan():
    """作業フォルダの外を読んだ跡（ほかの回・試しの記録・このリポジトリ）を出す"""
    for r in finished():
        me = Path(r['workspace']).name
        for line in (RES / f"{r['ver']}-r{r['rep']}" / 'stream.jsonl').read_text().splitlines():
            o = json.loads(line) if line.startswith('{') else {}
            for b in (o.get('message') or {}).get('content') or [] if o.get('type') == 'assistant' else []:
                if b.get('type') == 'tool_use':
                    s = json.dumps(b['input'], ensure_ascii=False).replace(me, 'ME')
                    if re.search(r'isdd-try|\.claude/projects|orca/|review-options/(?!sealed/ME)|find /|AskUserQuestion', s) or b['name'] == 'AskUserQuestion':
                        print(r['ver'], r['rep'], b['name'], s[:300])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['setup', 'setup-short', 'run', 'judge', 'report', 'reads', 'scan'])
    ap.add_argument('--limit', type=int, default=10)
    a = ap.parse_args()
    if a.cmd not in ('run', 'judge'):
        return globals()[a.cmd.replace('-', '_')]()
    assert a.limit <= 10 and not ancestor_rules(SEAL / 'x')
    if a.cmd == 'run':
        done = {(r['ver'], r['rep']) for r in finished()}
        jobs, f = [(v, r) for r in range(1, 6) for v in ORDER if (v, r) not in done and not (v == 'split-diff' and r > 1) and not (v in ASKS and r > 3)], one
    else:
        g = grades()
        jobs, f = [(r, j) for r in finished() for j in (1, 2, 3) if j not in g[(r['ver'], r['rep'])]], judge_one
    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda x: f(*x), jobs[:a.limit]))
    print('回した', len(jobs[:a.limit]), '残り', max(0, len(jobs) - a.limit))
    return 2 if base.stop.is_set() else 0


if __name__ == '__main__':
    sys.exit(main())
