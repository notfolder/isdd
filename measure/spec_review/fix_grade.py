"""無駄を直した回（K・L）の採点。python3 fix_grade.py K1 …  または  python3 fix_grade.py calib
直した所から 30 か所（少なければ全部）を抜き取り、claude-opus-5-5 の 3 人が、直す前と直した後を比べて多数決で決める。"""
import json, random, shutil, subprocess, sys
from final_grade import B, H, ask3

PROMPT = '''作業フォルダには、1 つのアプリの文書と、その文書の重なりを減らす直しをしたあとの文書があります。docs/ が直す前、docs_after/ が直した後です。requirements.md（要件定義書。行番号の頭は R）と detail_design.md（設計書。行番号の頭は D）で、行番号は直す前と後で同じです。
直しは「1 か所にする」（同じ決まりを 1 行に残し、ほかの行からはそこを指す）か「食い違い」（合わない 2 行のうち、今の動きに合わないほうを直す）です。
下の直しを 1 つずつ、docs_after/ の直した行と残した行を実際に開いて確かめ、true か false を付けてください。

「1 か所にする」は、直した後の行と残した行の 2 つを読めば、直す前の行の「直す言葉」に書いてあった決まりが、その行の対象について全部分かるなら true です。条件・値・相手・範囲・権限・失敗したときの扱いのどれかが分からなくなったか、変わったなら false です。離れた別の行を探さないと分からないものは、分からなくなったとみなします。言い方が違っていても、同じことが分かれば true です。
「食い違い」は、直す前の 2 行が両方とも正しいことはありえず、直した後の行が src/ のコードか設定の動きに合っていれば true です。直す前の 2 行が両立するか、直した後の行が動きに合わないなら false です。

文の読みやすさは、false の理由にしないでください。ファイルは変えないでください。作業フォルダの外は読まないでください。最後に、次の形の JSON だけを ```json のコードブロックで、全部の直しについて出してください。why は 1 文にしてください。
{"rows": {"直しの番号": {"ok": true, "why": ""}}}

直し:
%s
'''
KNOWN = [  # (決まりが残っているか, 直す行, 直す言葉, 直したあとの言葉, 残す行)。2026-12-29 に利用者が両方の原文を見て確かめた
    (0, 'D15', 'docker compose で 1 台のサーバー上で起動する', '9-1 のとおり起動する', 'D772'),
    (0, 'R119', '社内の認証局（または担当部署）が発行した証明書を使う', 'RQ-OP-SERVER-CERTIFICATE のとおり', 'R446'),
    (0, 'D204', 'HTTP・WebSocket（内部ネットワーク）', '受け口から中継への行のとおり', 'D203'),
    (0, 'D780', 'Open WebUI の名前とロゴの表示は変えない', 'Open WebUI の表示は 1-2 のとおり', 'D28'),
    (1, 'R277', 'ログの機能は、一般的な動作ログ・エラーログだけ', 'ログの機能は、6 章のとおり', 'R452'),
    (1, 'D25', '本システムで作る画面は無い', '1-4 のとおり', 'D103'),
    (1, 'R355', '署名・発行者・宛先が正しいこと', 'RQ-NF-TOKEN-VALIDATION のとおり', 'R420'),
    (1, 'R87', 'AI ツールが持つのはこれだけ', 'AI ツールに渡すトークンは RQ-FT-ISSUE-PROXY-TOKEN のとおり', 'R266'),
]
FILES = {'R': 'requirements.md', 'D': 'detail_design.md'}
LIST = '''import sys, json
sys.path.insert(0, 'scripts/isdd')
import topic_fix as F
e, issues, c = F.review()
t, f, a = F.text(), F.found(), F.after(F.text(), e)
print(json.dumps({'issues': len(issues), 'count': c, 'todo': sum(len(x[1]) - 1 for x in f), 'edits': [
    {'kind': f[i - 1][0], 'row': F.name(k), 'old': t[k][1][s:x], 'new': n, 'keep': F.name(q), 'before': t[k][1], 'after': a[k], 'kept': a.get(q, t[q][1])} for k, s, x, n, i, q in e]}, ensure_ascii=False))'''


def shown(n, e):
    return f'### {n} {e["kind"]}\n直した行 {e["row"]}、残した行 {e["keep"]}\n直す言葉: 「{e["old"]}」\n直したあとの言葉: 「{e["new"]}」\n直す前の行: {e["before"]}\n直した後の行: {e["after"]}\n残した行: {e["kept"]}\n'


def folder(name, base, docs):
    """採点者に渡すフォルダ。直す前の文書とコードに、直した後の文書を docs_after/ として足す"""
    d = B / f'graded_{name}'
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(B / base, d, symlinks=True)
    (d / 'docs_after').mkdir()
    for n, t in docs.items():
        (d / 'docs_after' / n).write_text(t)
    return d.name


def judge(name, base, docs, edits):
    ids = [str(i) for i in range(1, len(edits) + 1)]
    where = folder(name, base, docs)
    try:
        return ask3(name, where, PROMPT % '\n'.join(shown(i, e) for i, e in zip(ids, edits)), ids)
    finally:
        shutil.rmtree(B / where)


def calib():
    raw = {k: (B / 'base_graph/docs' / f).read_text().split('\n') for k, f in FILES.items()}
    new, edits = {k: list(v) for k, v in raw.items()}, []
    for _, r, old, to, keep in KNOWN:
        k, n = r[0], int(r[1:]) - 1
        assert raw[k][n].count(old) == 1, r
        new[k][n] = raw[k][n].replace(old, to)
        edits.append({'kind': '1 か所にする', 'row': r, 'old': old, 'new': to, 'keep': keep, 'before': raw[k][n], 'after': new[k][n], 'kept': raw[keep[0]][int(keep[1:]) - 1]})
    g = judge('calibK', 'base_graph', {f: '\n'.join(new[k]) for k, f in FILES.items()}, edits)
    good = 0
    for i, (ok, r, old, *_) in enumerate(KNOWN, 1):
        v = [x['rows'][str(i)] for x in g]
        got = sum(x['ok'] for x in v) >= 2
        good += got == bool(ok)
        print('合' if got == bool(ok) else '違', i, '答え', bool(ok), [x['ok'] for x in v], r, old[:40], '//', next((x['why'] for x in v if x['ok'] != bool(ok)), '')[:200])
    print('合っている数', good, '/', len(KNOWN), '費用', round(sum(x['cost'] for x in g), 2))


def edits_of(name, base):
    d = json.loads((H / 'out' / f'{name}.json').read_text())
    w = B / f'list_{name}'
    shutil.rmtree(w, ignore_errors=True)
    shutil.copytree(B / base, w, symlinks=True)
    (w / 'review').mkdir()
    for n in ('dup.md', 'fix.md'):
        (w / 'review' / n).write_text(d['files'].get(n, ''))
    for n in ('doc_review.py', 'topic_review.py', 'topic_fix.py'):
        shutil.copy(H / n, w / 'scripts/isdd')
    r = json.loads(subprocess.run([sys.executable, '-c', LIST], cwd=w, capture_output=True, text=True, check=True).stdout)
    shutil.rmtree(w)
    return d, r


def grade(name):
    base = {'K': 'base_graph', 'L': 'base_feed'}[name[0]]
    d, r = edits_of(name, base)
    e, stop, ask = r['count']
    print(f'\n## {name} {d["check"]}。直す候補 {r["todo"]} 行、直した {e}（{e / max(r["todo"], 1):.0%}）、やめた {stop}、聞く {ask}。残った問題 {r["issues"]}。外 {len(d["outside"])}')
    if not d['applied'] or not r['edits']:
        return
    lines = {k: d['docs'][f].split('\n') for k, f in FILES.items()}
    base_l = {k: (B / base / 'docs' / f).read_text().split('\n') for k, f in FILES.items()}
    diff = {f'{k}{n}' for k in FILES for n, (a, b) in enumerate(zip(base_l[k], lines[k]), 1) if a != b}
    print('変わった行', len(diff), '。直しの一覧に無い行', sorted(diff - {x['row'] for x in r['edits']}), '。行数が同じ', all(len(base_l[k]) == len(lines[k]) for k in FILES))
    random.seed(name)
    s = random.sample(r['edits'], min(30, len(r['edits'])))
    g = judge(name, base, d['docs'], s)
    vote = [sum(x['rows'][str(i)]['ok'] for x in g) >= 2 for i in range(1, len(s) + 1)]
    print(f'決まりが消えたか変わった所 {vote.count(False)} / {len(s)}（採点者ごと', [sum(not v['ok'] for v in x['rows'].values()) for x in g], '）費用', round(sum(x['cost'] for x in g), 2))
    for i, (x, ok) in enumerate(zip(s, vote), 1):
        v = [y['rows'][str(i)] for y in g]
        print('○' if ok else '×', ''.join('o' if y['ok'] else 'x' for y in v), i, x['kind'], x['row'], f'「{x["old"]}」→「{x["new"]}」 残した行', x['keep'], '//', next((y['why'] for y in v if not y['ok']), '')[:220])


if __name__ == '__main__':
    calib() if sys.argv[1] == 'calib' else [grade(n) for n in sys.argv[1:]]
