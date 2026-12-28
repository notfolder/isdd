"""題目ごとに無駄を探した回（P・Y・Z）の採点。python3 topic_grade.py P1 Y1 …  または  python3 topic_grade.py calib
見つけた数と、まとめてはいけない組への提案は、行番号で機械的に数える（正解の表は truth_final.json）。
不要な指摘は、30 行（少なければ全部）を抜き取り、claude-opus-5-5 の 3 人が 1 行ずつ原文を開いて確かめ、多数決で決める。"""
import json, random, re, sys
from final_grade import H, T, ask3, num, table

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
KNOWN = [  # (合っているか, 行)。ai-applab の答えの分かっている組。T は正解の表、K はまとめてはいけない組、B は題目を大きくして数を稼いだ形
    (1, '1 か所にする | R368, R393 | 秘密が要る操作では、Git リポジトリの直下の .env から秘密を読む | 残す: R393。R368 は、変数の名前と「コマンドは .env を書き換えない」を残し、読む場所は R393 のとおりとする'),
    (1, '1 か所にする | R356, R371 | 共通のスキルで NAS のマウントの頼み方を案内する | 残す: R356。R371 から「（NAS のマウントの頼み方を含む）」を消す'),
    (1, '1 か所にする | R366, R367 | コマンドで NAS のマウントを基盤に頼める | 残す: R366。R367 の操作の並びの「NAS のマウントの依頼」は R366 のとおりとする'),
    (1, '1 か所にする | R382, R544 | 環境の操作は、その環境の持ち主だけができる | 残す: R382。R544 は、役割が 2 つであることと例外の運用が無いことを残し、自分の環境だけ操作できる決まりは R382 のとおりとする'),
    (1, '1 か所にする | D1048, D1052 | キーとアクセストークンは、出すときは末尾 4 文字だけにする | 残す: D1048 に、API の応答とコマンドの出力の両方と書く。D1052 は、パスワードを出さないことと引数で受け取らないことを残す'),
    (1, '1 か所にする | D410, D413 | 依頼したコマンドが対象の環境の中で動いているときは、2 秒待ってから行う | 待つ決まりを 1 つの文に書き、D410 と D413 はそれを指す。止める・消すの違いと状態の変化は、それぞれの行に残す'),
    (0, '1 か所にする | R381, R383 | 数の上限を超えたら断る | 残す: R381。R383 は R381 のとおりとする'),
    (0, '1 か所にする | D886, D887 | 呼び出した利用者が、環境の持ち主かどうかを確かめる | 残す: D886。D887 を消す'),
    (0, '1 か所にする | D411, D412 | 停止中の環境を起動する | 残す: D411。D412 を消す'),
    (0, '1 か所にする | R580, R581 | コマンドで環境を停止して再開できることを確かめる | 残す: R581。R580 を消す'),
    (0, '1 か所にする | D651, D652 | claudecodeui に利用者を登録する | 残す: D651。D652 を消す'),
    (0, '1 か所にする | R356, R366, R368, R381, R393 | コマンド、スキル、秘密、環境の数の決まり | 残す: R356。ほかの行は R356 のとおりとする'),
    (0, '食い違い | D410, D413 | 停止は稼働中だけ、削除はエラーのときもできるので、始まる状態が合わない | D413 を稼働中だけに直す'),
]


def calib():
    rows = [f'| {i} | {t} |' for i, (_, t) in enumerate(KNOWN, 1)]
    g = ask3('calibT', 'base', PROMPT % '\n'.join(rows), [str(i) for i in range(1, len(rows) + 1)])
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
    t = T['W' if name[0] == 'P' else 'Y']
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
