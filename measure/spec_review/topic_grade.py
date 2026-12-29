"""題目ごとに無駄を探した回（P・Y・Z・H・J・G）の採点。python3 topic_grade.py P1 Y1 …  または  python3 topic_grade.py calib
見つけた数と、まとめてはいけない組への提案は、行番号で機械的に数える（正解の表は truth_final.json）。
不要な指摘は、30 行（少なければ全部）を抜き取り、claude-opus-5-5 の 3 人が 1 行ずつ原文を開いて確かめ、多数決で決める。"""
import json, random, re, sys
from final_grade import H, PRIVATE, T, ask3, num, table

PROMPT = '''作業フォルダの docs/requirements.md（要件定義書。行番号の頭は R）と docs/detail_design.md（設計書。行番号の頭は D）は、1 つのアプリの文書です。別の人が、同じ文書の中の離れた行に、同じ決まりが 2 回以上書いてあるという指摘（1 か所にする）か、合わないことが書いてあるという指摘（食い違い）を書きました。
指摘は、行の全体ではなく、「決まり」の列に書いた決まり 1 つについてのものです。行のほかの部分が違うことは、false の理由になりません。
下の行を 1 行ずつ、挙げた行を全部、実際に開いて確かめ、true か false を付けてください。

「1 か所にする」は、次の 2 つを両方満たせば true です。
1. 挙げた行の全部に、「決まり」の列の決まりが、言い方は違っても本当に書いてある（短く言い直しているのも書いてあるとみなす）。1 行でも、その決まりが書いていないか、値・条件・相手が違えば false
2. 「直し方」のとおりにして、残す行だけにその決まりを書き、ほかの行はそこを指すようにしても、元の行にあった条件・権限・値・失敗したときの扱いが消えない。直し方に書いていないことは、元のまま残るとみなす
「決まり」の列に、関係の薄い決まりをいくつもつなげて書いているだけなら false です。同じ種類のことを、別々の相手について書いているだけ（例: A の期限と B の期限）で、その相手も値も違うなら false です。

「食い違い」は、挙げた行が同じ対象について書いていて、両方とも正しいことがありえないか、片方が今の決まりに直されずに残っていれば true です。対象や場面が違って両立するなら false です。

ID、対応する業務課題、書いてある章が違うことは、false の理由にしないでください。ファイルは変えないでください。作業フォルダの外は読まないでください。最後に、次の形の JSON だけを ```json のコードブロックで、全部の行について出してください。why は 1 文にしてください。
{"rows": {"行の番号": {"ok": true, "why": ""}}}

指摘:
| # | 判断 | 行 | 決まり | 直し方 |
|---|---|---|---|---|
%s
'''
KNOWN = json.loads((PRIVATE / 'topic_known.json').read_text())  # (合っているか, 行)。利用者が両方の原文を見て確かめた正解 12 組と、まとめてはいけない 5 組


def calib():
    rows = [f'| {i} | {t} |' for i, (_, t) in enumerate(KNOWN, 1)]
    g = ask3('calibY', 'base_feed', PROMPT % '\n'.join(rows), [str(i) for i in range(1, len(rows) + 1)])
    n = 0
    for i, (ok, t) in enumerate(KNOWN, 1):
        v = [x['rows'][str(i)] for x in g]
        got = sum(x['ok'] for x in v) >= 2
        n += got == bool(ok)
        print('合' if got == bool(ok) else '違', i, '正解', bool(ok), [x['ok'] for x in v], t[:60], '' if got == bool(ok) else [x['why'][:200] for x in v])
    print('合っている行', n, '/', len(KNOWN), '採点の費用', round(sum(x['cost'] for x in g), 2))


def hit(lines, entry):
    """lines は (文書, 行) の集まり。entry の要素のうち、違う 2 つ以上に行が入っていれば見つけた"""
    pair = isinstance(entry[0][0], str) and len(entry) == 1  # [["R", 368, 393]] は 2 行の組
    alts = [[[k, a, a], [k, b, b]] for k, a, b in entry] if pair else entry
    return any(sum(any(k == d and a <= n <= b for d, n in lines) for k, a, b in alt) >= 2 for alt in alts)


def grade(name):
    d, rows = table(name)
    t = T['W' if name[0] == 'P' else 'Y'] if name[0] != 'G' else {'base': 'base_graph', 'find': {}, 'keep_apart': {}}  # G は正解の表を使わない
    where = {num(l): {(k, int(n)) for k, n in re.findall(r'([RD])(\d+)', l.split('|')[3])} for l in rows}
    kinds = {num(l): l.split('|')[2].strip() for l in rows}
    print('\n##', name, d['missing'].split('\n')[0], '|', d['candidates'].strip(), '|', d['check'].split('\n')[0], '| 指摘', len(rows), '| 外', len(d['outside']))
    for key in ('find', 'keep_apart'):
        h = {k: [n for n, w in where.items() if hit(w, v[1]) and (key == 'find' or kinds[n] == '1 か所にする')] for k, v in t[key].items()}
        print(key, sum(bool(x) for x in h.values()), '/', len(h), h)
    random.seed(name)
    s = sorted(random.sample(rows, min(30, len(rows))), key=lambda l: int(num(l)))
    if not s:
        return
    g = ask3(name, t['base'], PROMPT % '\n'.join(s), [num(l) for l in s])
    vote = {num(l): sum(x['rows'][num(l)]['ok'] for x in g) >= 2 for l in s}
    print(f'不要な指摘 {sum(not v for v in vote.values())} / {len(s)}（採点者ごと', [sum(not v['ok'] for v in x['rows'].values()) for x in g], '）費用', round(sum(x['cost'] for x in g), 2))
    for l in s:
        v = [x['rows'][num(l)] for x in g]
        print('○' if vote[num(l)] else '×', ''.join('o' if x['ok'] else 'x' for x in v), l[:300], '//', next((x['why'] for x in v if not x['ok']), '')[:180])


if __name__ == '__main__':
    calib() if sys.argv[1] == 'calib' else [grade(n) for n in sys.argv[1:]]
