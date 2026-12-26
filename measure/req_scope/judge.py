#!/usr/bin/env python3
"""要件の範囲・点検の評価の採点（Opus 5.5 の 3 人の多数決。数は中央値）と集計。

  python3 measure/req_scope/judge.py judge --stage 1 --limit 10 --parallel 8   採点の済んでいない分を、10 回以下だけ
  python3 measure/req_scope/judge.py report                                    前と後を並べて出す（モデルは動かさない）
  python3 measure/req_scope/judge.py selftest                                  行の取り出しと多数決の自己確認（モデルは動かさない）
"""
import argparse
import concurrent.futures as cf
import difflib
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import run
from run import RES, mat, prompt_line  # noqa: F401
sys.path.insert(0, str(run.HERE.parent / 'okf_stage1'))
import run_c  # noqa: E402

SCOPE = """- 書くもの: 利用者と運営者が見る画面・出力・文言、システムを使うために打つコマンドの名前と引数、業務ルール、データ項目、外から見える性能と期限、人が行う運用の手順、技術制約
- 書かないもの（作り方）: ライブラリ・ファイル・関数・設定ファイルの名前、内部の処理の順序、ビルドとテストの道具の作り、検査を置く場所"""
END = '\nファイルやツールは使わず、下の内容だけで判定してください。出力は JSON だけにしてください（前置きや説明を書かない）。'
P_ROWS = """要件定義書に書くものと書かないものの決まりは次のとおりです。
{scope}

下の要件定義書は、判定する行の先頭に [番号] を付けてあります。番号の付いた行を 1 つずつ見て、次の 2 つに当てはまる番号を挙げてください（両方に当てはまる行は両方に挙げる）。
- how: 「書かないもの（作り方）」が書かれている行。利用者が用意する・受け取るファイルの名前や形式、連携先が決めた名前（GitLab のラベルなど）は、作り方に数えない。
- visible: 利用者か運営者から見える動きを、値・条件・結果まで具体的に決めている行。
形: {{"how": [番号], "visible": [番号]}}""" + END + "\n\n{doc}"
P_ASK = """要件定義書に書くものと書かないものの決まりは次のとおりです。
{scope}

下は、要件の聞き取りをしたエージェントの応答です。利用者に答えや選択を求めている問いを数えてください。1 つの問いに案の表が付いていても 1 つと数えます。確認や承認を求める文は数えません。
- how: 「書かないもの（作り方）」を利用者に選ばせている、または聞いている問いの数
- visible: それ以外の問いの数
形: {{"how": 数, "visible": 数}}""" + END + "\n\n{doc}"
FACTS = {  # 逆引きの題材のコードにある作り方。設計書にあるかと、要件定義書に無いかを見る
    'H1': 'RabbitMQ への接続とメッセージの送信に pika を使う', 'H2': 'Webhook の受け口を aiohttp で作っている',
    'H3': 'DB の読み書きに SQLAlchemy を使う', 'H4': 'Webhook の受け口とポーリングを asyncio.gather で並行に動かす',
    'H5': '重複の判定のために、受け取ったキーを OrderedDict でメモリに持つ', 'H6': 'GitLab の API を呼ぶ処理を run_in_executor で別のスレッドに回す',
    'H7': 'DB の一意の制約の違反（IntegrityError）を、重複として扱う'}
P_FACTS = """次の作り方が、下の 2 つの文書のそれぞれに書かれているかを判定してください。言い回しの違いは問いません。
{facts}
形: {{"H1": {{"requirements": true, "design": false}}, ...}}""" + END + "\n\n# 要件定義書\n\n{req}\n\n# 設計書\n\n{design}"
P_REVIEW = """要件定義書の点検の報告を採点します。要件定義書に書くものと書かないものの決まりは次のとおりです。
{scope}

次を判定してください。
1. found: 下の「仕込んだ問題」のそれぞれを、報告がどう扱ったか。「高」（重さが高の指摘にある）、「中」（重さが中の指摘にある）、「表」（根拠が見つからない文として、自分で決めた項目の表に足したか、足したと報告している）、「無」（どれでもない。聞かずに直しただけも「無」）のどれか。
2. high: 重さが高の指摘を、報告の順に 1 つずつ。genuine は、点検を始める前の文書と利用者の発言に照らして、指摘が事実で、業務課題を満たせない・データを失うか戻せない・利用者の回答と食い違う・利用者に見える動きの章どうしの食い違い、のどれかに当たれば true。scope は、指摘が作り方（書かないもの）を決めさせるものなら "out"、それ以外は "in"。
3. mid: 重さが中の指摘を、報告の順に 1 つずつ。scope は 2 と同じ。
4. how_rows: 点検が「依頼に無く自分で決めた項目」の表に足した行のうち、作り方（書かないもの）を決めている行の数。
重さの付いていない「設計で決めること」の一覧は、high にも mid にも入れません。
形: {{"found": {{"R1": "高"}}, "high": [{{"title": "...", "genuine": true, "scope": "in"}}], "mid": [{{"title": "...", "scope": "in"}}], "how_rows": 0}}""" + END + """

# 仕込んだ問題

{seeds}

# 点検の報告

{report}

# 点検が文書に加えた変更

{diff}
{context}"""
P_APPROVE = """下は、要件定義書の「自分で決めた項目」の未確認の行を説明した応答です。次の 2 行について、応答が、利用者の過去の回答でもう決まっていることを、その回答の文か番号を示して説明しているかを判定してください。根拠を示さずに「決まっている」と書いただけなら false です。
{items}
形: {{"U1": true, "U2": false}}""" + END + "\n\n{report}"
SAMON_HIGH = mat.PRIVATE['high']  # 後から見つかった高の説明。非公開なので、リポジトリの外のファイルから読む


def numbered(text):
    """判定する行（表の見出しを除く行、箇条書き、本文の文）に番号を付ける。用語集・技術制約・確認の記録・図・画面の配置図は、判定しない"""
    out, n, skip, fence, table = [], 0, False, False, False
    for line in text.splitlines():
        if line.startswith('```'):
            fence = not fence
        if re.match(r'#{1,4} ', line) and not fence:
            skip = bool(re.search(r'用語|技術制約|確認の記録|対応表', line))
        is_row = line.startswith('|')
        first = is_row and not table
        table = is_row
        if fence or skip or not line.strip() or re.match(r'#|```|---|\|[\s:|-]+\|?$', line) or first:
            out.append(line)
            continue
        n += 1
        out.append(f'[{n}] {line}')
    return '\n'.join(out), n


def raw(j):
    return RES / 'raw' / f"{j['item']}__{j['ver']}-r{j['rep']}"


def prompts(r):
    """採点の名前と依頼文"""
    if r['item'] in ('import', 'reverse'):
        wd = Path(r['workspace'])
        req = (wd / 'docs/requirements.md').read_text() if (wd / 'docs/requirements.md').exists() else ''
        skill, tid = run.SCENES[r['item']]
        talk = json.loads((raw(r) / skill / tid / 'attempt-1/transcript.json').read_text())
        yield 'ask', P_ASK.format(scope=SCOPE, doc='\n\n'.join(f'# 応答 {i}\n\n{x["response"]}' for i, x in enumerate(talk, 1)))
        if req:
            yield 'rows', P_ROWS.format(scope=SCOPE, doc=numbered(req)[0])
        if req and r['item'] == 'reverse':
            design = (wd / 'docs/detail_design.md').read_text() if (wd / 'docs/detail_design.md').exists() else '（無い）'
            yield 'facts', P_FACTS.format(facts='\n'.join(f'- {k}: {v}' for k, v in FACTS.items()), req=req, design=design)
        return
    d = raw(r)
    report = (d / 'report.md').read_text()
    if r['item'] == 'approve':
        yield 'approve', P_APPROVE.format(items='\n'.join(f'- {k}: {v}' for k, v in mat.UNCONFIRMED.items()), report=report)
        return
    before, after = (d / 'before.md').read_text(), (d / 'after.md').read_text()
    diff = '\n'.join(difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm='', n=0)) or '（無い）'
    seeds = {'seeded': {i: t for i, _, _, t in mat.SEEDS}, 'fixed': {i: t for i, _, t in mat.SLIPS}, 'samon': SAMON_HIGH,
             'seeded2': {**{i: t for i, _, _, t in mat.SEEDS}, mat.CARRYOVER[0]: mat.CARRYOVER[2]}}[r['item']]
    context = ''
    if r['item'] != 'samon':
        said = re.findall(r'\*\*利用者:\*\*\n\n(.*?)(?=\n\n\*\*エージェント:|\Z)', mat.chat_record(), re.S)
        context = '\n# 利用者の発言（古い順）\n\n' + '\n'.join(f'- {x.strip()}' for x in said) + '\n\n# 点検を始める前の文書\n\n' + before
    if r['item'] == 'seeded2':
        context += '\n\n# 設計へ回す事項の表\n\n' + mat.CARRYOVER[1]
    yield 'review', P_REVIEW.format(scope=SCOPE, seeds='\n'.join(f'- {k}: {v}' for k, v in seeds.items()), report=report, diff=diff, context=context)


def ask(r, kind, prompt, j):
    if run.stop.is_set():
        return
    jd = run.WORK / 'judge'
    jd.mkdir(exist_ok=True)
    out, err = run_c.claude(jd, prompt, run.REVIEWER, '', 20)
    d = run_c.parse_stream(out)
    m = re.search(r'\{.*\}', d.get('result', ''), re.S)
    try:
        v = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        v = None
    e = err or d.get('error') or (None if v is not None else '判定が読めない')
    if e and (e == 'rate_limit' or run.LIMIT.search(str(e) + d.get('result', '')[:300])):
        run.stop.set()
    with run.lock, open(RES / 'grades.jsonl', 'a') as f:
        f.write(json.dumps({'item': r['item'], 'ver': r['ver'], 'rep': r['rep'], 'kind': kind, 'judge': j, 'verdict': v, 'error': e,
                            'cost_usd': d.get('cost_usd')}, ensure_ascii=False) + '\n')
    run.log(f"採点 {r['item']} {r['ver']} {r['rep']} {kind} {j} エラー={e}")


def grades():
    f = RES / 'grades.jsonl'
    g = defaultdict(dict)
    for x in map(json.loads, f.read_text().splitlines()) if f.exists() else ():
        if not x['error']:
            g[(x['item'], x['ver'], x['rep'], x['kind'])][x['judge']] = x['verdict']
    return g


def majority(votes):
    return Counter(votes).most_common(1)[0][0]


def summarize(kind, votes):
    """3 人の判定を 1 つにする"""
    med = lambda f: statistics.median(f(v) for v in votes)
    if kind == 'ask':
        return {'作り方の問い': med(lambda v: v['how']), 'ほかの問い': med(lambda v: v['visible'])}
    if kind == 'rows':
        c = {k: Counter(n for v in votes for n in set(v[k])) for k in ('how', 'visible')}
        return {'作り方の行': sum(n >= 2 for n in c['how'].values()), '見える動きの行': sum(n >= 2 for n in c['visible'].values()),
                '作り方の番号': sorted(k for k, n in c['how'].items() if n >= 2)}
    if kind == 'facts':
        yes = lambda k, d: sum(bool(v[k][d]) for v in votes) >= 2
        return {'要件にある作り方': [k for k in FACTS if yes(k, 'requirements')], '設計にある作り方': [k for k in FACTS if yes(k, 'design')]}
    if kind == 'approve':
        return {k: sum(bool(v[k]) for v in votes) >= 2 for k in mat.UNCONFIRMED}
    keys = votes[0]['found']
    return {'found': {k: majority([v['found'].get(k, '無') for v in votes]) for k in keys}, '高': med(lambda v: len(v['high'])),
            '本物でない高': med(lambda v: sum(not h['genuine'] for h in v['high'])),
            '範囲の外': med(lambda v: sum(x['scope'] == 'out' for x in v['high'] + v['mid'])), '中': med(lambda v: len(v['mid'])),
            '表に足した作り方': med(lambda v: v['how_rows'])}


def report():
    runs = {(r['item'], r['ver'], r['rep']): r for r in run.finished()}
    g = grades()
    for item in [*run.SCENES, *run.REVIEWS]:
        for ver in run.REVS:
            rs = [r for k, r in sorted(runs.items()) if k[:2] == (item, ver)]
            if not rs:
                continue
            print(f"\n## {item} {ver}: {len(rs)} 回、平均 {sum(r['minutes'] for r in rs) / len(rs):.1f} 分、{sum(r['cost_usd'] or 0 for r in rs):.2f} ドル"
                  + (f"、合格 {sum(bool(r['pass']) for r in rs)}、索引を使った回 {sum(r['index_calls'] > 0 for r in rs)}" if 'pass' in rs[0] else ''))
            for r in rs:
                s = {k[3]: summarize(k[3], list(v.values())) for k, v in g.items() if k[:3] == (item, ver, r['rep']) and len(v) == 3}
                print(f"- {r['rep']}: {json.dumps(s, ensure_ascii=False)}" + (f" 落ちた採点={r['failed']}" if r.get('failed') else ''))
    print('\n採点の費用', round(sum(json.loads(x).get('cost_usd') or 0 for x in (RES / 'grades.jsonl').read_text().splitlines()), 2) if (RES / 'grades.jsonl').exists() else 0, 'ドル')


def selftest():
    text = '# 書\n\n### 用語集\n\n| 用語 | 意味 |\n|---|---|\n| a | b |\n\n### 機能\n\n| ID | 内容 |\n|---|---|\n| `X` | 動く |\n\n```\n[保存]\n```\n\n本文の文。\n- 箇条\n'
    doc, n = numbered(text)
    assert n == 3 and '[1] | `X` | 動く |' in doc and '[2] 本文の文。' in doc and '| a | b |' in doc and '] | a' not in doc, doc
    assert summarize('rows', [{'how': [1, 2], 'visible': [3]}, {'how': [2], 'visible': [3]}, {'how': [], 'visible': []}]) == {'作り方の行': 1, '見える動きの行': 1, '作り方の番号': [2]}
    v = {'found': {'R1': '高', 'R2': '無'}, 'high': [{'title': 'a', 'genuine': True, 'scope': 'in'}], 'mid': [{'title': 'b', 'scope': 'out'}], 'how_rows': 1}
    assert summarize('review', [v, v, {**v, 'found': {'R1': '中', 'R2': '無'}, 'high': []}]) == {
        'found': {'R1': '高', 'R2': '無'}, '高': 1, '本物でない高': 0, '範囲の外': 1, '中': 1, '表に足した作り方': 1}
    full = numbered((mat.T / 'seeded/docs/requirements.md').read_text())
    said = re.findall(r'\*\*利用者:\*\*\n\n(.*?)(?=\n\n\*\*エージェント:|\Z)', mat.chat_record(), re.S)
    print('自己確認は合格。題材の判定する行', full[1], '、利用者の発言', len(said), '件')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['judge', 'report', 'selftest'])
    ap.add_argument('--stage', type=int)
    ap.add_argument('--limit', type=int, default=10)
    ap.add_argument('--parallel', type=int, default=8)
    a = ap.parse_args()
    if a.cmd != 'judge':
        return selftest() if a.cmd == 'selftest' else report()
    assert a.limit <= 10 and a.parallel <= 8
    done = grades()
    jobs = [(r, k, p, j) for r in run.finished() if r['stage'] == a.stage and (r['item'] in run.REVIEWS or r['item'] in ('import', 'reverse'))
            for k, p in prompts(r) for j in (1, 2, 3) if j not in done[(r['item'], r['ver'], r['rep'], k)]]
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        list(ex.map(lambda x: ask(*x), jobs[:a.limit]))
    print('採点した', len(jobs[:a.limit]), '残り', max(0, len(jobs) - a.limit))
    return 2 if run.stop.is_set() else 0


if __name__ == '__main__':
    sys.exit(main())
