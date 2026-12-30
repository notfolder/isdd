#!/usr/bin/env python3
"""変更のたびに、元の要件定義書と設計書を見直す（spec-review.md）。プロジェクトの直下で実行する。

使用方法:
  python3 spec_review.py <コマンド> <変更のディレクトリ>

コマンド（読み書きするのは <変更のディレクトリ>/review/ の下。正本を書き換えるのは apply だけ）:
  near        変更の文書の [追加] の行ごとに、似た既存の要件・設計を near.md に並べる
  near-check  near_decided.md に、「既存を直す」か「新しく足す」かの判断が全部あるかを確かめる
  parts       元の要件定義書を、行番号と手掛かり（数、名前の並び、作り方の言葉、文言）を付けて、1 つ分だけ level/NN.md に書く。
              その分の判断を level.md に書いてもう一度実行すると、合格していれば次の分を書く
  same        別々の機能の似た行を、1 組ずつ same/NN.md に並べる。same_decided.md に「別」か「同じ操作」かを書いてもう一度実行すると、次の分を書く
  check       level.md に、手掛かりのある行の判断があり、消える値が設計のどこかに入るかを確かめる。
              same の判断が全部あるかも確かめる。問題が無ければ、直した行を reread/NN.md に書き出す。別のエージェントが NN.result.md に「通す」と書くまで合格しない
  shown       要件の確認の応答に出す「設計へ移したもの」の表を出す
  choose      設定値 review.fix が「一覧だけ」のとき、利用者が選んだ直しの案の番号を記録する。
              choose <変更のディレクトリ> 1 3（全部選んだら「全部」、選ばなければ「無し」）。選んだ案だけが tidy.json に残る
  copies      設計へ移す値と同じ値が書いてある設計書の行を copies.md に並べる
  check2      copies_fix.md に、その行の判断があり、消える言葉が値を置いた行にあるかを確かめる。
              「このまま」と残した行も、check と同じように別のエージェントに読ませる
  apply       合格した直し（tidy.json）を正本に書く。変更を正本へ反映したあとに、1 回だけ実行する
  remain      反映したあとの設計書に、移した値の写しが残っていないかを出す（残っていても終了コード 0）

設定値 review.fix（isdd_settings.py が決める）が「一覧だけ」のときは、shown が番号の付いた「元の文書の直しの案」を出し、
choose で選んだ行だけを直す。設計書の写し（copies）は直さない。

終了コード:
  0: 問題なし
  1: 直すものが残っている、または使い方の誤り
"""
import collections
import hashlib
import json
import math
import re
import shutil
import sys
from pathlib import Path

DOCS = {'R': Path('docs/requirements.md'), 'D': Path('docs/detail_design.md')}
SIZE, HOME, TOP, NEAR, SHOW, BOOK, COUPLES = 120, '種類と値', {'R': 10, 'D': 3}, 0.12, 30, 25, 40
OUT = LEVEL = FIX = Path('review')  # main で、変更のディレクトリの下に決める
# 見直さない節。用語の説明、承認の記録、選んだ理由、変更の前の困りごとは、書いてある値が決まりではない
SKIP = re.compile(r'用語|確認の記録|業務の問題|業務課題|経営効果|技術制約|自分で決めた|対象業務|CRUD')
WORD = re.compile(r'\d+(?:[.:]\d+)*(?:[一-龥ァ-ヶー%]{1,3})?|[A-Za-z][A-Za-z0-9_./-]*|[ァ-ヶー]{2,}|[一-龥]+|だけ|のみ|または|以外|ただし|すべて|まで|ごと|ない|せず')
NUM = re.compile(r'(?<![\w.\-#/])\d[\d.,/〜:×]*\s?(?:つ|[一-龥ァ-ヶー%³]{1,3}|[a-zA-Z]{1,4}\b)?')
ITEM = r'[^\s、・|（）()「」。`:/<>*はがをにへ]{1,12}'
LIST = re.compile(rf'(?:{ITEM}[、・]){{2,}}{ITEM}')
PLAIN = re.compile(r'(?:1|\d+(?:\.\d+)*) ?(?:節|章|版)|1 ?(?:つ|件|回|人|行|度|個|枚|本|段|種)?$|\d+$')  # 値ではない数
CODE = re.compile(r'`[^`]+`|\b[A-Z][a-z]+(?:[A-Z][a-z0-9]+)+\b')
MSG = re.compile(r'「[^」]{8,}」')
DROP = re.compile(r'`?(?:RQ|DS)-[A-Z0-9-]+`?|<br>|\d{4}-\d\d-\d\d|^\s*\d+[.)] ')
VAGUE = re.compile(r'決まった|決められた|一定の?|いくつか|いくらか|少しの|しばらく|短い|数個|数件|複数ある|ある程度|適切|適度|小さけれ|程度の')
# 上限・期限・範囲の付いた数
LIMIT = re.compile(r'(?:最大|最小|最長|最短|最低|少なくとも|上限|下限)[はをが]?\s?\d[\d.,]*'
                   r'|(?<![\w.])\d[\d.,]*\s?(?:つ|[a-zA-Z%]{1,3}|(?:(?!以内|以上|以下|未満)[一-龥ァ-ヶー³]){1,3})?\s?(?:以内|以上|以下|未満|まで|を超え|を割|を過ぎ|より)'
                   r'|(?<![\w.])\d[\d.,]*\s?[a-zA-Z%]{0,3}\s?〜\s?\d[\d.,]*')
# 作り方を表す、ソフトウェアの一般的な言葉
HOW = re.compile(r'キャッシュ|メモリ|スレッド|プロセス|キュー|セッション|排他|ロック(?!ファイル)|非同期|ハッシュ|インデックス|バッファ|トランザクション|コンテナ|プロキシ|ミドルウェア|ライブラリ|フレームワーク|モジュール|クラス|関数|変数|スクリプト|設定ファイル|(?:一時|中間)ファイル|仕組み|内部の')
NAME = re.compile(r'(?<![\w./`-])[A-Z][A-Za-z0-9_.+]*[A-Za-z0-9](?: [A-Z][A-Za-z0-9.]+)*')  # 製品やライブラリの名前
GIVEN = re.compile(r'用語|業務の問題|業務課題|経営効果|技術制約|対象業務')  # ここに出る名前は、利用者が知っているか、決まった前提
COUNTER = r'(?:件|本|個|語|行|段|列|枚|種|色|つ|章|節|項目|か所|箇所|通り)'  # 物を数える字。同じ物でも行によって違う字で書くので、数が同じなら同じとみなす
BROKEN = re.compile(r'（（|））|（[、。）]|[、。]{2}')
EDGE = re.compile(r'[（(]境目ではない[:：]\s*(.+?)[）)]\s*$')
CUT = re.compile(r'（消す(?:[:：]\s*(.+))?）|消す(?:[（(:：]\s*(.+?)[）)]?)?')  # 「（消す: 理由）」と「消す（理由）」。どちらも、言葉を消す指示として読む
APART = re.compile(r'\| *R(\d+)[^|\d]+R(\d+) *\|([^|]*)\| *別 *\|(.*)$')  # 行の組、両方の行にある操作、理由
KEEP, MOVE = ('2', '3', '5'), ('1', '4')
READ = {'R': '''要件定義書の文を直した人がいる。直した文が壊れていないかを、あなたが確かめる。このファイルだけを読む。ほかのファイルは読まない。

要件定義書には、利用者にできること、守る約束、合格と不合格の境目だけを書く。色や速さなどの中身、作り方、使う製品の名前は、設計書へ移す。下に、直した行ごとに「直す前」「直したあと」「設計書へ移した文」が並んでいる。1 組ずつ、次の順に考える。

1. 「直したあと」だけを読む。何がどうなるのかが分かるか。主語や対象が抜けた文、前の文が無いと分からない文、同じ文の繰り返しは無いか。
2. 「直す前」と比べる。利用者や運営者にできること、守る約束、合格と不合格の境目が、消えるか変わっていないか。設計書へ移した文に書いてあっても、要件定義書から消えていれば、消えたとみなす。
3. 「直したあと」のとおりに作ったとき、「設計書へ移した文」と違う動きにならないか。

どれか 1 つでも当てはまれば「差し戻す」。色や速さなどの中身、作り方、製品の名前が設計書へ移っただけなら「通す」。
''', 'M': '''要件定義書の別々の機能に書いてあった同じ操作を、共通の要件 1 件にまとめた人がいる。決まりが消えたり変わったりしていないかを、あなたが確かめる。このファイルだけを読む。ほかのファイルは読まない。

下に、まとめた元の行ごとに「直す前」「直したあと」「共通の要件」「設計書へ移した文」が並んでいる。「直したあと」と「共通の要件」は、どちらも要件定義書に残る。1 組ずつ、次の順に考える。

1. 「直したあと」と「共通の要件」を続けて読む。その機能で何ができるのかが分かるか。
2. 「直す前」と比べる。できること、守る約束、合格と不合格の境目のうち、「直したあと」にも「共通の要件」にも書いていないものは無いか。
3. 「共通の要件」のとおりに作ったとき、「直す前」の機能の動きが変わらないか。「直す前」に無い決まりのうち、「直す前」と両立しないものが「共通の要件」に入っていないか。

どれか 1 つでも当てはまれば「差し戻す」。色や速さなどの中身、作り方が設計書へ移っただけなら「通す」。
''', 'D': '''設計書の行を見直した人がいる。値を決めている行がほかにあるのに、同じ値を書いたまま残した行が、それでよいかを、あなたが確かめる。このファイルだけを読む。ほかのファイルは読まない。

下に、「設計書に残した行」と「値を決めている行」が並んでいる。画面・クラス・関数・検査の道具の説明や一覧が、値を写しているだけなら「差し戻す」。テストの期待する結果、選んだ理由、別の物の値なら「通す」。
'''}
ANSWER = '''
全部の組について、`{}` に 1 行ずつ書く。直す案は書かない。

`| K01 | 通す | |`
`| K02 | 差し戻す | 何が消えたか、何が分からないか |`

書き終えたら、組の数と行の数が同じことを確かめて終わる。

# 確かめる組（{} 組）
'''
FORM = '| R40 | 色は赤・青・緑の 3 色から選べる | 4 | 色を選べる | D120 か、足す: 種類と値: 書き足す文 |'


def units(path):
    """(開始行, 見出し, 本文) を、表の行・箇条書き・段落ごとに返す。空白の並びは 1 つに縮める。"""
    out, buf, start, head, code = [], [], 0, '', False

    def flush():
        if buf:
            out.append((start, head, '\n'.join(buf)))
            buf.clear()
    for n, line in enumerate(path.read_text(encoding='utf-8').split('\n'), 1):
        line = re.sub(r'(?<=\S) {2,}', ' ', line.rstrip())
        if line.startswith('```'):
            code = not code
        if not code and re.match(r'#{1,6} ', line):
            flush()
            head = line.strip('# ')
            continue
        if not code and (not line or line.startswith('|') or re.match(r'\s*([-*]|\d+\.) ', line)):
            flush()
        if not line or re.match(r'^\|[\s:|-]+\|$', line):
            continue
        if not buf:
            start = n
        buf.append(line)
    flush()
    return out


def grams(text):
    text = re.sub(r'(RQ|DS)-[A-Z0-9-]+|[\s|`*、。（）()「」:：,.\-\[\]]|追加|変更なし', '', text)
    return collections.Counter(text[i:i + 2] for i in range(len(text) - 1))


def norm(s):
    return re.sub(r'[\s`*]', '', s)


def plain(text):
    return re.sub(r'`?(RQ|DS)-[A-Z0-9-]+`?|[\s|`*、。,:：-]', '', text)


def own(text):
    m = re.match(r'(?:\||-)? *`?((?:RQ|DS)-[A-Z0-9-]+)`?', text.strip())
    return m[1] if m else None


def rows(k):
    """(行番号, 見出し, 本文)。表の見出しの行、図とコード、要件と設計の対応だけを並べた行は除く"""
    lines = DOCS[k].read_text(encoding='utf-8').split('\n')
    header = {n for n, l in enumerate(lines, 1) if n < len(lines) and l.startswith('|') and re.match(r'^\|[\s:|-]+\|$', lines[n])}
    return [u for u in units(DOCS[k]) if u[0] not in header and not u[2].lstrip().startswith('```') and len(plain(u[2])) >= 8]


def cut_of(new):
    """(消す指示か, 理由)"""
    m = CUT.fullmatch(new)
    return bool(m), (m[1] or m[2] or '').strip() if m else ''


def join(line):
    """言葉を消した所（\\0）の前後に残った、余分な読点と句点を除く"""
    line = re.sub(r'[、・]\0(?=[、・。）」]|\s*(?:\||$))|(?<=[|（「。\-])(\s*)\0[、・。]|(?<=。)\0。', lambda m: m[1] or '', line)
    return line.replace('\0', '')


def spots(body, phrase):
    """原文の中の位置。空白と ` と * の違いは見ない"""
    at = [i for i, ch in enumerate(body) if norm(ch)]
    flat, p = ''.join(body[i] for i in at), norm(phrase)
    return [(at[m.start()], at[m.start() + len(p) - 1] + 1) for m in re.finditer(f'(?={re.escape(p)})', flat)] if p else []


def whole(body, span, phrase):
    """直す範囲。写した言葉の端に ` か * があれば、原文の端の同じ記号も含める（含めないと、記号が 1 つ余る）"""
    (a, b), p = span, phrase.strip()
    for c in re.match(r'[`*]*', p)[0][::-1]:
        a -= a > 0 and body[a - 1] == c
    for c in re.search(r'[`*]*$', p)[0]:
        b += b < len(body) and body[b] == c
    return a, b


def hints(t):
    t = DROP.sub(' ', t)
    return [x.strip() for p in (NUM, LIST, CODE, MSG) for x in p.findall(t) if not (p is NUM and PLAIN.match(x.strip()))]


def chosen():
    """設計書の第 1 章（技術選定）に出る名前のうち、要件の用語や前提の節に無いもの"""
    text = DOCS['D'].read_text(encoding='utf-8')
    m = re.search(r'^## 1\..*?(?=^## |\Z)', text, re.M | re.S)
    given = ' '.join(t for _, h, t in rows('R') if GIVEN.search(h))
    return {w for l in (m[0] if m else '').split('\n') for w in NAME.findall(DROP.sub(' ', l)) if w not in given}


def how(names, terms, t):
    """作り方かもしれない言葉。用語集の見出しの語の一部は除く"""
    t = DROP.sub(' ', t)
    found = [w for w in HOW.findall(t) if w not in terms] + [w for w in NAME.findall(t) if w in names]
    return list(dict.fromkeys(found))


def kept_for(word, reason):
    """「言葉: 約束: 何が変わるか」の形の理由があるか"""
    return any(word in m[1] for m in re.finditer(r'([^:：。]+)[:：]\s*(?:できること|約束|境目)[:：]\s*[^\s。]', reason))


def terms():
    return ' '.join((t.split('|') + ['', ''])[1] for _, h, t in rows('R') if '用語' in h and t.startswith('|'))


def segment(body, at):
    """その位置を含む文の始まり。文は「。」か表の列の区切りで分ける"""
    return max(body.rfind(c, 0, at) for c in '。|\n')


def limits(old, new):
    """直すと消える、上限・期限・範囲の付いた数"""
    have = set(re.findall(r'\d+(?:\.\d+)?', new))
    return [x[0].strip() for x in LIMIT.finditer(DROP.sub(' ', old)) if not set(re.findall(r'\d+(?:\.\d+)?', x[0])) <= have]


def plain_counts(t):
    """上限・期限・範囲の付かない数。中身の数や速さなら、設計に書くもの"""
    t = LIMIT.sub(' ', DROP.sub(' ', t))
    return list(dict.fromkeys(x.strip() for x in NUM.findall(t) if not PLAIN.match(x.strip())))


def change(f):
    """変更の文書の本文。Markdown の道具が \\[追加\\] と書き換えた印も読む"""
    return f.read_text(encoding='utf-8').replace('\\[', '[').replace('\\]', ']')


def scope():
    """見直す要件の行。この変更が消す要件の行は除く"""
    f, gone = OUT.parent / 'change_requirements.md', set()
    if f.exists():
        text = change(f).split('\n')
        ids = lambda mark: {x for l in text if mark in l for x in re.findall(r'RQ(?:-[A-Z0-9][A-Z0-9_]*)+', l.split('|')[1] + (l.split('|') + ['', ''])[2] if l.startswith('|') else l)[:1]}
        gone = ids('[削除]')
    f = OUT / 'same_decided.md'  # 1 つにまとめる行は、変更要件定義書に [削除] と [追加] で書いたあとも見直す
    tied = {int(n) for n in re.findall(r'^R(\d+)[:：]', f.read_text(encoding='utf-8') if f.exists() else '', re.M)}
    return [r for r in rows('R') if not SKIP.search(r[1]) and (own(r[2]) not in gone or r[0] in tied)]


def part(n):
    return OUT / 'level' / f'{n:02}.md'


def parts():
    """1 つ分（SIZE 行）ずつ書き出す。前の分の判断が合格するまで次を書かない。まとめて読んで判断すると、見落としが増えるため"""
    r = scope()
    groups = [r[i:i + SIZE] for i in range(0, len(r), SIZE)] or [[]]
    part(1).parent.mkdir(parents=True, exist_ok=True)
    known, bad, first = {x[0] for x in r}, level()[3], not cells(LEVEL)
    names, words = chosen(), terms()
    star = lambda t: bool(hints(t) or how(names, words, t))
    line = lambda b: int(re.match(r'[RD](\d+)', b)[1])
    for n, g in enumerate(groups, 1):
        fresh, head, s = not part(n).exists(), None, ''
        for at, h, text in g:
            if h != head:
                s, head = s + f'\n## {h}\n', h
            s += f'{"★" if star(text) else ""}R{at}: {text}\n'
        part(n).write_text(s, encoding='utf-8')
        mine = {x[0] for x in g}
        left = [b for b in bad if line(b) in mine or not fresh and line(b) not in known]
        if not left:
            continue
        print(f'{part(n)} に {len(g)} 行を書いた（全 {len(groups)} 個のうち {n} 個目）。★（判断を書く行）は {sum(star(x[2]) for x in g)} 行')
        if fresh or first:
            print(f'この分だけを読んで {LEVEL} に判断を書き足し、もう一度 parts を実行する')
            return 0
        return report(f'{n} 個目の判断に直すものがある。直してもう一度 parts を実行する', left)
    print(f'全 {len(groups)} 個の判断がそろった。次は same を実行する')
    return 0


def listing():
    """設定値 review.fix が「一覧だけ」か"""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from isdd_settings import resolve
    got = resolve(Path.cwd())
    wrong = [e for e in got['errors'] if 'review.fix' in e]
    if wrong:
        raise SystemExit('設定値 review.fix に誤りがある: ' + '、'.join(wrong))
    return got['values']['review.fix']['value'] == '一覧だけ'


def offers(update=False):
    """直しの案の番号。{要件の行か、まとめた共通の要件の ID: 番号}。1 行の直しは 1 つの案にまとめる。利用者に見せた番号が動かないように、一度付けた番号を残す"""
    f, back = OUT / 'offers.json', undone()
    order = json.loads(f.read_text(encoding='utf-8')) if f.exists() else []
    groups = joined()[0]
    held = {n for g in groups for n in g['rows']}  # まとめる行の値の直しは、まとめる案に含める
    now = [(not cut_of(new)[0], not EDGE.search(to), i, k[1]) for i, (k, (_, step, new, to), _, _) in enumerate(cells(LEVEL)) if step in MOVE and k[1] not in back and k[1] not in held]
    lines = list(dict.fromkeys(x[3] for x in sorted(now))) + [g['id'] for g in groups]
    if update:
        order += [n for n in lines if n not in order]
        f.write_text(json.dumps(order), encoding='utf-8')
    return {n: i for i, n in enumerate(order, 1) if n in lines}


def picked():
    """利用者が選んだ、要件の行と、まとめた共通の要件の ID。まだ記録していなければ None"""
    f = OUT / 'chosen.json'
    return set(json.loads(f.read_text(encoding='utf-8'))) if f.exists() else None


def owners():
    """{要件の行: 機能か業務ルール}。3 章の、RQ-FT の表の行と、機能の名前（太字）の下の箇条書き。機能一覧の行と、その機能の箇条書きは同じ持ち主にする"""
    lines, inside, title, out, name = DOCS['R'].read_text(encoding='utf-8').split('\n'), False, None, {}, {}
    for n, l in enumerate(lines, 1):
        if re.match(r'#{1,6} ', l):
            title = None
            if l.startswith('## '):
                inside = bool(re.match(r'## *3\b', l))
        elif l.startswith('**'):
            title = norm(re.match(r'\*\*(.+?)(?:\*\*|$)', l)[1])
        elif inside and (own(l) or '').startswith('RQ-FT-') and l.startswith('|'):
            out[n] = own(l)
            name.update({norm(c): own(l) for c in l.split('|')[2:5] if norm(c)})
        elif inside and title and re.match(r'\s*[-*] ', l):
            out[n] = title
    return {n: name.get(x, x) for n, x in out.items()}


def couples():
    """別の機能の、最も似た行との組。[(行, 行)]"""
    who = owners()
    base = [(n, t) for n, _, t in scope() if n in who and '\n' not in t]
    near, out = likeness([t for _, t in base]), {}
    for i, (n, t) in enumerate(base):
        for c, j in near(t):
            if who[base[j][0]] != who[n]:
                if c >= NEAR:
                    out[tuple(sorted((n, base[j][0])))] = c
                break
    return sorted(out)


def likeness(texts):
    """文を渡すと、texts のどれにどれだけ似ているかを、似た順に [(近さ, 番号)] で返す関数"""
    g = [grams(t) for t in texts]
    df = collections.Counter(x for y in g for x in y)
    idf = lambda x: math.log((len(g) + 1) / (df.get(x, 0) + 1)) + 0.1
    size = lambda y: math.sqrt(sum((c * idf(x)) ** 2 for x, c in y.items())) or 1
    weigh = [size(y) for y in g]

    def near(t):
        q = grams(t)
        w = size(q)
        return sorted(((sum(c * y[x] * idf(x) ** 2 for x, c in q.items() if x in y) / w / weigh[j], j) for j, y in enumerate(g)), reverse=True)
    return near


def joined():
    """(まとめる組 [{id, name, text, rows: {行: 直したあと}}], 判断の済んだ組 {frozenset}, 問題, 取りやめた組 [(id, 理由)])"""
    f = OUT / 'same_decided.md'
    groups, done, bad, last = [], set(), [], None
    for l in (f.read_text(encoding='utf-8') if f.exists() else '').split('\n'):
        if m := APART.match(l):
            if m[3].strip() and m[4].strip(' |'):
                done.add(frozenset((int(m[1]), int(m[2]))))
            else:
                bad.append(f'R{m[1]}・R{m[2]}: 両方の行にある操作（無ければ「無し」）か、「別」とした理由が無い')
        elif m := re.match(r'## *同じ操作[:：] *`?(RQ-FT-[A-Z0-9_-]+)`?[:：] *(.+)$', l):
            last = {'id': m[1], 'name': m[2].strip(), 'text': '', 'rows': {}}
            groups.append(last)
        elif last and (m := re.match(r'共通[:：] *(.+)$', l)):
            last['text'] = m[1].strip()
        elif last and (m := re.match(r'R(\d+)[:：] ?(.*)$', l)):
            last['rows'][int(m[1])] = m[2].rstrip()
        elif l.startswith(('| R', '## ')):
            bad.append(f'same_decided.md の形が違う: {l[:80]}\n    「| R40・R52 | 両方にある操作か、無し | 別 | 理由 |」か「## 同じ操作: RQ-FT-ID: 名前」で始める')
    back, live, gone = undone(), [], []
    for g in groups:
        done |= {frozenset((a, b)) for a in g['rows'] for b in g['rows'] if a < b}
        why = [back[n] for n in g['rows'] if n in back]
        gone.append((g['id'], why[-1])) if why else live.append(g)
    return live, done, bad, gone


def screens():
    """要件定義書の画面の章の行 [(行番号, 見出し, 本文)]"""
    depth, inside = 0, set()
    for n, l in enumerate(DOCS['R'].read_text(encoding='utf-8').split('\n'), 1):
        if m := re.match(r'(#{2,6}) ', l):
            if depth and len(m[1]) <= depth:
                depth = 0
            if not depth and re.search(r'画面(?:一覧|イメージ|$)', re.sub(r'[（(].*', '', l).strip()):
                depth = len(m[1])
        elif depth:
            inside.add(n)
    return [r for r in rows('R') if r[0] in inside]


def unseen():
    """両方にある操作を書いたのに、画面の章の行を挙げずに「別」にした組と、その組に似た画面の行"""
    ui, f = screens(), OUT / 'same_decided.md'
    if not ui or not f.exists():
        return []
    text, places = {n: t for n, _, t in scope()}, {n for n, *_ in ui}
    near, out = likeness([t for *_, t in ui]), []
    for m in filter(None, map(APART.match, f.read_text(encoding='utf-8').split('\n'))):
        a, b = int(m[1]), int(m[2])
        if m[3].strip(' 「」') in ('', '無し', 'なし', '無い') or a not in text or b not in text or places & {int(n) for n in re.findall(r'R(\d+)', m[4])}:
            continue
        like = ''.join(f'\n    画面の R{ui[j][0]}（{ui[j][1]}）: {ui[j][2]}' for c, j in near(text[a] + text[b])[:3] if c > 0)
        out.append(f'R{a}・R{b}: 両方に「{m[3].strip()}」があるのに「別」にしている。画面の章を読み、同じ画面で行うなら「同じ操作」に直す。画面が別でも、同じ選び方なら「同じ操作」にする。違う操作なら、それが分かる画面の行の番号を理由に書く。似た画面の行:{like}')
    return out


def written(mark, line=None):
    """変更要件定義書の、その区分の行。区分と表や箇条書きの記号は除く。line を渡すと、同じ中身の行があるか"""
    bare = lambda t: re.sub(r'\[(?:追加|削除)\]|[|\-]', '', norm(t))
    f = OUT.parent / 'change_requirements.md'
    have = {bare(l) for l in (change(f).split('\n') if f.exists() else []) if mark in l}
    return have if line is None else bare(line) in have


def added_text(i):
    """変更要件定義書の [追加] の行のうち、その ID のもの"""
    f = OUT.parent / 'change_requirements.md'
    return norm('\n'.join(l for l in (change(f).split('\n') if f.exists() else []) if '[追加]' in l and i in re.findall(r'RQ(?:-[A-Z0-9][A-Z0-9_]*)+', l)[:1]))


def same_problems():
    """same_decided.md の問題。共通の要件を変更要件定義書に書いたかは、その直しを行うと決まっているときだけ求める"""
    groups, done, bad, gone = joined()
    if missing := [c for c in couples() if frozenset(c) not in done]:
        return bad + [f'似た行の組 {len(missing)} 組の判断が無い。same を実行して、書き出された組の判断を same_decided.md に書く']
    bad += unseen()
    text, known, who = {n: t for n, _, t in scope()}, DOCS['R'].read_text(encoding='utf-8'), owners()
    mine, got = listing(), picked() or set()
    plan = (OUT.parent / 'value_change.md').exists()
    used = collections.Counter(n for g in groups for n in g['rows'])
    level_rows = collections.defaultdict(list)
    for k, (old, step, new, to), _, _ in cells(LEVEL):
        if step in MOVE:
            level_rows[k[1]].append((old, '' if cut_of(new)[0] else new, to))
    for i, _ in gone:
        if added_text(i):
            bad.append(f'{i}: まとめた行が 2 回差し戻されたので、まとめるのをやめた。変更要件定義書の [追加] の行を消す')
    for g in groups:
        say = lambda m: bad.append(f'{g["id"]}: {m}')
        wrong = [n for n in g['rows'] if n not in text or used[n] > 1 or '\n' in text[n]]
        if wrong or len(g['rows']) < 2 or not g['text']:
            say('「共通: 文」と、まとめる行を 2 行以上「R40: 直したあとの行の全部」の形で書く' + (f'。無い行か、ほかの組にもある行: {wrong}' if wrong else ''))
            continue
        old = g['id'] in known
        if old:  # 別のエージェントは「共通:」の文を正しいものとして読むので、正本と違う文を書かせない
            has = norm('\n'.join(g['rows'].get(n, t) for n, _, t in rows('R') if who.get(n) == g['id'] or own(t) == g['id'])) + added_text(g['id'])
            if new := [s for s in re.split(r'。', g['text']) if norm(s) and norm(s) not in has]:
                say(f'「共通:」の文が、もうある要件 {g["id"]} に無い: {"。".join(new)}\n    その要件の文をそのまま写す。決まりを足すなら、変更要件定義書に同じ ID の [削除] と [追加] で書く')
        for n, after in g['rows'].items():
            before, home = text[n], sent(n)
            alone = old and own(before) == g['id']  # 既存の共通の要件そのもの
            if re.match(r'\||\s*[-*] ', before) and after[:1] != before.lstrip()[:1] or before.count('|') != after.count('|') or own(before) != own(after):
                say(f'R{n}: 箇条書きか表の行の形と、要件 ID を変えずに、行の全部を書く')
                continue
            if g['name'] not in after and not alone:
                say(f'R{n}: 共通の要件の名前「{g["name"]}」が無い。どこに決まりがあるかを、その行に書く')
            # 言い回しは変わってよいので、ふつうの言葉が残ったかは別のエージェントが読んで確かめる
            miss = [w for w in lost(before, after + g['text'] + g['name'], home) if not re.fullmatch(r'[一-龥ァ-ヶー]+', w)]
            if not any(EDGE.search(to) for *_, to in level_rows[n]):
                miss += [w for w in limits(before, after + g['text']) if w not in miss]
            if miss:
                say(f'R{n}: まとめると消える言葉: {"、".join(miss)}。共通の要件か、この行に残す\n    直す前: {before}\n    直した後: {after}\n    共通: {g["text"]}')
            stay = [w for a, b, _ in level_rows[n] for w in values(a) if re.match(r'\d', w) and w not in norm(b) and norm(before).count(w) == norm(a).count(w) and w in norm(after + g['text'])]
            if stay:
                say(f'R{n}: 設計へ移すと決めた値「{"、".join(stay)}」が、直したあとか共通の要件に残っている')
            if BROKEN.search(after) or emptied(before, after):
                say(f'R{n}: 文が崩れているか、表の欄が空になる')
        note, go = added_text(g['id']), not plan and (not mine or g['id'] in got)
        if go and not old and norm(g['text']) not in note:
            say('共通の要件が変更要件定義書に無い。同じ ID と名前で [追加] の行を書き、「共通:」の文をそのまま入れる')
        for n, after in g['rows'].items() if go else ():
            for mark, l in (('[削除]', text[n]), ('[追加]', after)):
                if text[n] != after and not written(mark, l):
                    say(f'R{n}: 変更要件定義書に次の行が無い。そのまま書く\n    ' + (f'{l} {mark} |' if l.startswith('|') else re.sub(r'^(\s*[-*]) ', rf'\1 {mark} ', l)))
        if not go and not old and note:
            say('まだまとめると決まっていないのに、変更要件定義書に [追加] の行がある。消す')
    return bad


def merges(only=None):
    """正本に反映する、まとめた行。{行: (直したあと, 組)}。only は、選ばれた共通の要件の ID に絞るとき。設計だけの変更では、知らせるだけにする"""
    if (OUT.parent / 'value_change.md').exists():
        return {}
    return {n: (after, g) for g in joined()[0] if only is None or g['id'] in only for n, after in g['rows'].items()}


def same():
    """似た行の組を COUPLES 組ずつ書き出す。前の分の判断がそろうまで次を書かない"""
    c, done, bad = couples(), joined()[1], joined()[2]
    text, who = {n: t for n, _, t in scope()}, owners()
    books = [c[i:i + COUPLES] for i in range(0, len(c), COUPLES)]
    for i, g in enumerate(books, 1):
        f = OUT / 'same' / f'{i:02}.md'
        fresh, left = not f.exists(), [x for x in g if frozenset(x) not in done]
        f.parent.mkdir(exist_ok=True)
        f.write_text('# 別々の機能の、似た行の組\n' + ''.join(f'\n## R{a}・R{b}\nR{a}（{who[a]}）: {text[a]}\nR{b}（{who[b]}）: {text[b]}\n' for a, b in g), encoding='utf-8')
        if left:
            print(f'{f} に {len(g)} 組を書いた（全 {len(books)} 個のうち {i} 個目）。この分だけを読んで {OUT / "same_decided.md"} に判断を書き足し、もう一度 same を実行する')
            return 0 if fresh and not bad else report('判断に直すものがある', bad + [f'判断の無い組: {"、".join(f"R{a}・R{b}" for a, b in left)}'])
    if bad := bad + unseen():
        return report('判断に直すものがある', bad)
    print(f'似た行の組 {len(c)} 組の判断がそろった。次は check を実行する')
    return 0


def cells(path):
    out = []
    for l in (path.read_text(encoding='utf-8') if path.exists() else '').split('\n'):
        m = re.match(r'\| *([RD])(\d+) *\|', l)
        if m:
            c = [x.strip() for x in l.strip().strip('|').split('|')]
            out.append(((m[1], int(m[2])), c[1:] + [''] * (5 - len(c)), len(c) > 5, l))
    return out


def state():
    """別のエージェントが読んだ結果。seen は組ごとの判定、books はまだ結果の無いファイルに書いた組"""
    f = OUT / 'reread.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {'seen': {}, 'books': {}, 'last': 0}


def keep_state(d):
    (OUT / 'reread.json').write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')


def ingest():
    """NN.result.md を読み、組ごとの判定を reread.json に移す。答えの無い組は、次の書き出しでもう一度並べる"""
    d = state()
    for name, pairs in list(d['books'].items()):
        f = OUT / 'reread' / f'{name}.result.md'
        if not f.exists():
            continue
        for m in re.finditer(r'^\|\s*(K\d+)\s*\|\s*(通す|差し戻す)\s*\|(.*)$', f.read_text(encoding='utf-8'), re.M):
            why = m[3].strip().rstrip('|').strip()
            if m[1] in pairs and (m[2] == '通す' or why):
                d['seen'][pairs[m[1]]['id']] = dict(pairs[m[1]], verdict=m[2], why=why)
        del d['books'][name]
        for x in (f, OUT / 'reread' / f'{name}.md'):
            x.unlink() if x.exists() else None
    if (OUT / 'reread.json').exists():
        keep_state(d)


def refused(d, at, before):
    return [x['why'] for x in d['seen'].values() if x['verdict'] == '差し戻す' and (x['at'], x['before']) == (at, before)]


def undone():
    """{要件の行番号: 理由}。2 回差し戻されたので、元の文に戻す行"""
    d = state()
    return {int(x['at'][1:]): refused(d, x['at'], x['before'])[-1] for x in d['seen'].values() if x['at'][0] == 'R' and len(refused(d, x['at'], x['before'])) > 1}


def reread(pairs):
    """別のエージェントに読ませる組を書き出し、(直すもの, 写しと言われたまま残す設計の行) を返す"""
    d, bad, wait, left = state(), [], [], set()
    for at, before, body, after in pairs:
        key = hashlib.sha1('\0'.join((at, body, after)).encode('utf-8')).hexdigest()
        x, times = d['seen'].get(key), len(refused(d, at, before))
        if not x:
            wait.append({'id': key, 'at': at, 'before': before, 'body': body})
        elif x['verdict'] == '差し戻す' and '\n共通の要件:\n' in body:
            bad.append(f'{at}: まとめた行を、別のエージェントが差し戻した: {x["why"]}\n    今の直し: {after}\n    消えた決まりを、この行か共通の要件に戻す。同じ操作でなければ「別」に直す。もう 1 回差し戻されると、この組はまとめずに元の文に戻る')
        elif x['verdict'] == '差し戻す' and at[0] == 'R':
            bad.append(f'{at}: 別のエージェントが差し戻した: {x["why"]}\n    今の直し: {after}\n    約束や境目が残り、この行だけを読んで分かる文に直す。直せなければ、段 2 にして元の文を残す。もう 1 回差し戻されると、元の文に戻る')
        elif x['verdict'] == '差し戻す' and times < 2:
            bad.append(f'{at}: 「このまま」を、別のエージェントが差し戻した: {x["why"]}\n    値を書かない言い方に直す。写しでないなら、理由を書き直す')
        elif x['verdict'] == '差し戻す':
            left.add(int(at[1:]))
    folder, need = OUT / 'reread', {x['id'] for x in wait}
    for name, b in list(d['books'].items()):  # 読ませている途中のファイルは、中身が今の直しと同じなら書き直さない
        mine = {x['id'] for x in b.values()}
        if mine <= need:
            need -= mine
        else:
            del d['books'][name]
            (folder / f'{name}.md').unlink() if (folder / f'{name}.md').exists() else None
    fresh = [x for x in wait if x['id'] in need]
    kind = lambda x: 'M' if '\n共通の要件:\n' in x['body'] else x['at'][0]
    kinds = [[x for x in fresh if kind(x) == k] for k in READ]  # 要件と設計とまとめた行は指示が違うので、同じファイルに混ぜない
    for g in [q[i:i + BOOK] for q in kinds for i in range(0, len(q), BOOK)]:
        d['last'] += 1
        name = f'{d["last"]:02}'
        folder.mkdir(exist_ok=True)
        (folder / f'{name}.md').write_text(READ[kind(g[0])] + ANSWER.format(f'{folder}/{name}.result.md', len(g)) + ''.join(f'\n## K{n:02}\n\n{x["body"]}' for n, x in enumerate(g, 1)), encoding='utf-8')
        d['books'][name] = {f'K{n:02}': {k: x[k] for k in ('id', 'at', 'before')} for n, x in enumerate(g, 1)}
    if pairs:
        keep_state(d)
    if d['books']:
        bad.append(f'{len(wait)} 行を、別のエージェントがまだ読んでいない。次のファイルごとに別のエージェントを起動し、「<ファイル> を読み、書いてあるとおりに結果のファイルを書く」とだけ頼む（spec-review.md の 2）。結果がそろったら、このコマンドをもう一度実行する\n' + '\n'.join(f'    {folder}/{n}.md' for n in d['books']))
    return bad, left


def sent(n):
    """要件の行 n から設計へ移した文。見直したエージェントが書いた理由は除く"""
    text, out = {m: t for m, _, t in rows('D')}, []
    for k, (_, step, _, to), _, _ in cells(LEVEL):
        if k == ('R', n) and step in MOVE:
            to = EDGE.sub('', to).strip()
            out += [text.get(m, '') for m in home_rows(to)] or [re.sub(r'^足す(?:（.*?）)?[:：].*?[:：]\s*', '', to)]
    return '\n'.join(f'- {x}' for x in dict.fromkeys(out))


def values(s):
    return list(dict.fromkeys(w for w in WORD.findall(norm(s))))


def already(old, fresh, flat):
    """移そうとした値と、同じ対象の語がもう書いてある設計書の行（テストのシナリオは除く）"""
    gone = [w for w in values(old) if w not in norm(fresh)]
    subject = {x for x in re.findall(r'[一-龥]{2,}|[ァ-ヶー]{3,}|[一-龥](?=[はがを])', norm(NUM.sub(' ', old)))}
    hit = [(sum(x in f for x in subject), n) for n, f in flat if gone and all(w in f for w in gone) and any(x in f for x in subject)]
    return [n for _, n in sorted(hit, key=lambda x: (-x[0], x[1]))[:3]]


def level(only=None):
    """(直しの一覧, 設計に足す文 [(節, 文)], 移した値 [(行, 言葉, 置き場所)], 問題)。only は、直す要件の行を絞るとき"""
    text = {(k, n): t for k in DOCS for n, _, t in rows(k)}
    tests = {n for n, h, _ in rows('R') if 'シナリオ' in h}  # テストの手順の数は、入力と期待する結果
    heads = {h for n, h, _ in rows('D')}
    edits, add, moved, bad, seen = [], [], [], [], {}
    names, words = chosen(), terms()
    flat = [(n, norm(t)) for n, _, t in rows('D') if 'DS-TS-' not in t]
    back = undone()
    for k, (old, step, new, to), wide, raw in cells(LEVEL):
        at = f'{k[0]}{k[1]}'
        if k[0] == 'R' and k[1] in back and k in text:  # 元の文に戻した行
            seen[k] = [(0, len(text[k]))]
            continue
        say = lambda m: bad.append(f'{at}: {m}')
        if k[0] != 'R' or k not in text or wide:
            say(f'形が違うか、無い行。形: {FORM}')
            continue
        edge = EDGE.search(to)
        to = EDGE.sub('', to).strip()
        number = [] if step != '2' or to or k[1] in tests else plain_counts(text[k] if old == '全部' else old)
        if number:
            say(f'残す数「{"、".join(number[:6])}」に理由が無い。その数を変えると、できること・約束・合否の境目のどれが変わるかを、最後の列に書く。変わらない数は、段 4 で設計へ移す')
        made = [] if step != '2' or k[1] in tests else [w for w in how(names, words, text[k] if old == '全部' else old) if not kept_for(w, to)]
        if made:
            say(f'作り方かもしれない言葉「{"、".join(made[:6])}」を残す理由が無いか、形が違う。同じ約束を守る別の作り方に替えたときを考える。\n'
                '    速さ・手間・使う製品が変わるだけ、または約束がこの行に書いてある: 作り方の言葉を段 1 で設計へ移す\n'
                '    約束がどこにも書いていない: 段 1 で、作り方の言葉を約束に言い換えて残す\n'
                f'    それでも、できること・約束・合否の境目が変わる: 最後の列に「{made[0]}: できること: 何が変わるか」の形で書く（2 つ目は「できること」「約束」「境目」のどれか）')
        if old == '全部' and step in KEEP:
            seen.setdefault(k, []).append((0, len(text[k])))
            if step != '2' and not to:
                say('段 3 と 5 は、最後の列に理由を書く')
            continue
        s = spots(text[k], old)
        if len(s) != 1:
            say(f'「{old[:40]}」が' + ('原文に無い。一字一句写す' if not s else '行の中に 2 回以上ある。前後も入れて 1 か所に決める'))
            continue
        seen.setdefault(k, []).append(s[0])
        if step in KEEP:
            if step != '2' and not to:
                say('段 3 と 5 は、最後の列に理由を書く')
            continue
        if step not in MOVE:
            say('段は 1〜5 のどれか')
            continue
        if not new:
            say('直したあとの言葉が空')
            continue
        if len([x for x in re.split(r'。', old) if x.strip()]) > 1:
            say('1 つの判断で取り上げるのは 1 文まで。文ごとに行を分け、見える動きが残るように 1 文ずつ決める')
        cut, reason = cut_of(new)
        if cut and not reason:
            say('（消す: 理由）の形で、この言葉が消えても、利用者にも運営者にも何も変わって見えない理由を書く。見える動きがあるなら、内部の名前だけを言い換えて残す')
        fresh = '' if cut else new
        if '確かめる' in old and '確かめる' not in fresh:
            say('確かめ方の文が要件から消える。確かめ方は合格と不合格の境目なので、段 2 にして残す。中の作り方の言葉だけを移すなら、その言葉だけを取り上げる')
        out = limits(old, fresh)
        if out and not edge:
            say(f'上限・期限・範囲の数「{"、".join(out)}」が要件から消える。約束や合否の境目なら、段 2 にして残す。利用者にも運営者にも境目として見えない内部の数なら、最後の列の終わりに（境目ではない: その理由）と書く')
        vague = [x for x in VAGUE.findall(fresh) if x not in old]
        if vague:
            say(f'ぼかした言い方「{"、".join(vague)}」になっている。上限・範囲・文字数・間隔・条件の境目なら、段 2 にして値を残す。中身の数や程度なら、できることだけを書く')
        if step == '4' and not fresh:
            say('段 4 は、できることを要件に残す。（消す）にできるのは段 1 だけ')
        if '設計' in fresh and '設計' not in old:
            say('要件に、設計に書くという断りを書かない。できることだけを書く')
        m, a = home_rows(to), re.fullmatch(r'足す(?:（(?:別物|写しだけ)[:：].+?）)?[:：]\s*(.+?)[:：]\s*(.+)', to)
        home = ('\n'.join(text[('D', n)] for n in m) if all(('D', n) in text for n in m) else '') if m else a[2] if a else ''
        if not home:
            say('最後の列に、値がすでに書いてある設計書の行（D120。2 行に分かれていれば D120、D130）か、「足す: 種類と値: 書き足す文」を書く')
            continue
        if a and step == '4' and a[1] != HOME:
            say(f'要件から移す値は「足す: {HOME}: 文」の形で、設計書の「{HOME}」の節に書く（反映のときに、無ければ 4-2 の中に作る）')
        elif a and a[1] not in heads and a[1] != HOME:
            say(f'設計書に「{a[1]}」という見出しが無い。見出しの文字をそのまま写す')
        same = already(old, fresh, flat) if a and not re.match(r'足す（(?:別物|写しだけ)[:：]', to) else []
        if same:
            say('同じ値が、設計書にもう書いてある。書き足さずに、値を決めている行を置き場所にする（D120 の形）。どれも別の物の値なら「足す（別物: 理由）: 見出し: 文」、値を決めている行が無く写しだけなら「足す（写しだけ: 理由）: 見出し: 文」と書く\n' + '\n'.join(f"    D{n}: {text[('D', n)][:260]}" for n in same))
        gone = lost(old, fresh, home)
        if gone:
            say(f'消える言葉: {"、".join(gone)}\n    直す前: {old}\n    直した後: {new}\n    設計: {home[:300]}')
        if only is not None and k[1] not in only:
            continue
        edits.append((k, *whole(text[k], s[0], old), fresh))
        if a and (a[1], a[2]) not in add:
            add.append((a[1], a[2]))
        if step == '4':
            moved.append((at, old, to))
    for n, _, t in scope():
        left = [h for h in hints(t) + how(names, words, t) if not any(a <= i and j <= b for i, j in spots(t, h) for a, b in seen.get(('R', n), []))]
        if left:
            bad.append(f'R{n}: 判断の無い手掛かり: {"、".join(dict.fromkeys(left))}')
    for i, x in enumerate(edits):
        if any(x[0] == y[0] and x[1] < y[2] and y[1] < x[2] for y in edits[:i]):
            bad.append(f'R{x[0][1]}: 同じ言葉を 2 回直している')
        elif any(x[0] == y[0] and segment(text[x[0]], x[1]) == segment(text[y[0]], y[1]) for y in edits[:i]):
            bad.append(f'R{x[0][1]}: 1 つの文の中を 2 か所で直している。言葉を抜いただけの、意味の通らない文にならないように、2 か所を含む 1 つの範囲を取り上げ、文として書き直す')
    return edits, add, moved, bad


def lost(old, new, home):
    """直すと消える言葉。値を置いた所に、数と同じだけ名前が並んでいるか、同じ数が別の数え方（9 件と 9 本）で書いてあれば、その数は消えたことにしない"""
    n = {x.count(c) + 1 for c in '・、' for x in re.findall(rf'[^\s、・|（）()「」。:]+(?:{c}[^\s、・|（）()「」。:]+)+', home)}
    ok = lambda w: w in norm(new) or w in norm(home) or re.match(r'\d+(?!\d*[.:/])', w) and int(re.match(r'\d+', w)[0]) in n and not re.search(r'cm|秒|分|%|倍', w)
    counted = lambda w: (m := re.fullmatch(rf'(\d+){COUNTER}', w)) and re.search(rf'(?<![\d.:/]){m[1]}{COUNTER}', norm(home))
    return [w for w in values(old) if not ok(w) and not counted(w)]


def report(head, bad):
    print(f'{head}。確かめ直すもの {len(bad)}')
    print('\n'.join(f'- {b}' for b in bad[:30]) + (f'\nほか {len(bad) - 30}' if len(bad) > 30 else ''))
    if any(': 消える言葉' in b for b in bad):
        print('消える言葉の直し方: 値なら、設計の行か書き足す文に入れる。約束や条件なら、段 2 に直して要件に残す')
    return 1 if bad else 0


def emptied(before, after):
    """直すと空になる、表の欄の元の文"""
    a, b = ([x.strip() for x in l.split('|')] for l in (before, after))
    return [x for x, y in zip(a, b) if plain(x) and not plain(y)] if before.startswith('|') and len(a) == len(b) else []


def save(e1, add, moved, e2, copied=None, tied=None):
    """合格した直しを、直す前の行と直した後の行の組にして tidy.json に残す。apply は行の文で探すので、正本の行番号が動いてもよい"""
    text = {(k, n): t for k in DOCS for n, _, t in rows(k)}
    raw = {k: p.read_text(encoding='utf-8').split('\n') for k, p in DOCS.items()}
    new, bad = {k: list(v) for k, v in raw.items()}, []
    for k, a, b, to in sorted(e1 + e2, key=lambda x: (x[0], -x[1])):
        for n in range(k[1] - 1, k[1] + text[k].count('\n')):
            s = spots(new[k[0]][n], text[k][a:b])
            if len(s) == 1:
                s = [whole(new[k[0]][n], s[0], text[k][a:b])]
                new[k[0]][n] = new[k[0]][n][:s[0][0]] + (to or '\0') + new[k[0]][n][s[0][1]:]
                break
        else:
            bad.append(f'{k[0]}{k[1]}: 行をまたぐ言葉なので反映できない。1 行の中の言葉に分ける')
    new = {k: [join(l) for l in v] for k, v in new.items()}
    tied = tied or {}
    for n, (after, _) in tied.items():  # まとめた行は、値を移したあとの文も含めて、行の全部を書いてある
        new['R'][n - 1] = after
    for k in DOCS:
        bad += [f'{k}{i}: 直すと「{BROKEN.search(b)[0]}」が残り、文が崩れる。括弧や読点も入れて取り上げる' for i, (a, b) in enumerate(zip(raw[k], new[k]), 1) if len(BROKEN.findall(b)) > len(BROKEN.findall(a))]
        bad += [f'{k}{i}: 表の欄が空になる（元の欄: {c[:60]}）。欄に書いてあることの全部は消さない。移すのは作り方の言葉だけにし、約束・困ること・例は残す' for i, (a, b) in enumerate(zip(raw[k], new[k]), 1) for c in emptied(a, b)]
    if not bad:
        owner = {(k, n + i): n for (k, n), t in text.items() for i in range(t.count('\n') + 1)}
        shut = lambda l: '（行ごと消す）' if re.fullmatch(r'\s*-?\s*', l) else l.strip()
        common = lambda i: f'共通の要件:\n{tied[i][1]["name"]}: {tied[i][1]["text"]}\n\n' if i in tied else ''
        pairs = [(f'R{owner[("R", i)]}', a, f'直す前:\n{a.strip()}\n\n直したあと:\n{shut(b)}\n\n{common(i)}設計書へ移した文:\n{sent(owner[("R", i)])}\n', shut(b)) for i, (a, b) in enumerate(zip(raw['R'], new['R']), 1) if a != b]
        for k, (old, why, *_), _, _ in cells(FIX) if copied else []:
            if old == 'このまま':
                homes = dict.fromkeys(h for i in copied[k[1]] for h in ([text[('D', n)] for n in home_rows(moved[i - 1][2])] or [re.sub(r'^足す(?:（.*?）)?[:：].*?[:：]\s*', '', EDGE.sub('', moved[i - 1][2]).strip())]))
                pairs.append((f'D{k[1]}', text[k], f'設計書に残した行:\n{text[k]}\n\n値を決めている行:\n' + ''.join(f'- {h}\n' for h in homes), why))
        bad, left = reread(pairs)
        if bad:  # 読み終わるまで、正本に書く直しを残さない
            (OUT / 'tidy.json').unlink() if (OUT / 'tidy.json').exists() else None
            return bad
        # nth は、同じ文の行が何行かあるときに、その何番目かと全部の数
        lines = [{'doc': k, 'before': a, 'after': b, 'nth': [raw[k][:i].count(a), raw[k].count(a)]} for k in DOCS for i, (a, b) in enumerate(zip(raw[k], new[k])) if a != b]
        homes = [(r, o, h) for r, o, t in moved for h in ([text[('D', n)] for n in home_rows(t)] or [t])]
        stay = [text[k] for k, (old, *_), _, _ in cells(FIX) if old == 'このまま' and k in text and k[1] not in left]
        (OUT / 'tidy.json').write_text(json.dumps({'lines': lines, 'add': add, 'moved': homes, 'stay': stay}, ensure_ascii=False, indent=1), encoding='utf-8')
    return bad


def check():
    count = math.ceil(len(scope()) / SIZE)
    if count > 1 and not part(count).exists():
        done = sum(part(n).exists() for n in range(1, count + 1))
        return report('判断がそろっていない', [f'元の要件定義書の {count} 個のうち {done} 個しか書き出していない。parts を実行して、1 個ずつ判断を書く'])
    edits, add, moved, bad = level()
    mine = listing()
    if not bad:
        bad = same_problems() or save(edits, add, moved, [], tied=merges())
    if not bad and mine:  # 全部の案が合格してから、選ばれた行の直しだけを残す
        got = picked() or set()
        tied = merges(got)
        save(*level(got | set(tied))[:3], [], tied=tied)
    code = report(f'判断 {len(cells(LEVEL))}。設計へ移す {len(edits)}（段 4 は {len(moved)}）、設計に書き足す文 {len(add)}、1 つにまとめる組 {len(joined()[0])}', bad)
    if not code and (OUT.parent / 'value_change.md').exists():  # 設計だけの変更には要件の整合チェックが無いので、応答に出す表をここで出す
        print('\n承認を求める応答に、次の見出しと中身をそのまま写す（「無し」のときも書く）:\n\n### ' + ('元の文書の直しの案' if mine else '設計へ移したもの') + '\n')
        shown()
    return code


def offered():
    text, no = {n: t for n, _, t in rows('D')}, offers(update=True)
    table = []
    for k, (old, step, new, to), _, _ in cells(LEVEL):
        if step in MOVE and k[1] in no:
            cut, reason = cut_of(new)
            edge, to = EDGE.search(to), EDGE.sub('', to).strip()
            m = home_rows(to)
            place = f'{DOCS["D"]} {"、".join(map(str, m))} 行' if m and all(n in text for n in m) else to
            table.append((no[k[1]], f'| 案{no[k[1]]} | {k[1]} | {old} | {"消す（" + reason + "）" if cut else new} | {place}{"（境目ではない: " + edge[1] + "）" if edge else ""} |'))
    for g in joined()[0]:
        n = '、'.join(map(str, g['rows']))
        table.append((no[g['id']], f'| 案{no[g["id"]]} | {n} | 同じ操作が {len(g["rows"])} か所にある | 共通の要件「{g["name"]}」1 件にまとめる: {g["text"]} | 要件定義書に残す |'))
    table = [x for _, x in sorted(table, key=lambda x: x[0])]
    head = '| 番号 | 要件定義書の行 | 今の言葉 | 直したあと | 設計書での置き場所 |\n|---|---|---|---|---|\n'
    intro = f'元の文書の直しの案: {len(no)} 件（まだ直していない）\n\n'
    got = picked()
    ask = '\n\n' + ('直したい案があれば、番号で答えてください（例: 「案1 と 案3 を直す」「案を全部直す」）。答えが無ければ、元の文書は直しません。' if got is None
                    else '直すと選ばれた案: ' + ('、'.join(f'案{no[n]}' for n in sorted(got, key=lambda n: no.get(n, 0)) if n in no) or '無し'))
    (OUT / 'moved.md').write_text('# 元の文書の直しの案\n\n' + head + '\n'.join(table) + '\n', encoding='utf-8')
    if not table:
        print('元の文書の直しの案: 無し')
        return 0
    more = ''
    if len(table) > SHOW:
        p = (OUT / 'moved.md').resolve()
        more = f'\n\nほか {len(table) - SHOW} 行: [{OUT / "moved.md"}]({str(p).replace(" ", "%20")})'
    print(intro + head + '\n'.join(table[:SHOW]) + more + ask)
    return 0


def choose(words):
    if not listing():
        print('設定値 review.fix が「直す」なので、番号で選ばない。直しは check に合格した時点で決まっている')
        return 1
    no, given = offers(), [x for x in re.split(r'[\s、,]+', ' '.join(words)) if x]
    lines = {i: n for n, i in no.items()}
    if given == ['無し']:
        numbers = []
    elif given == ['全部']:
        numbers = list(lines)
    else:
        numbers = [int(m[1]) if (m := re.fullmatch(r'(?:案)?(\d+)', x)) else x for x in given]
    wrong = [str(x) for x in numbers if x not in lines]
    if wrong or not given:
        print(f'案に無い番号: {"、".join(wrong) or "（番号が無い）"}。使える番号: {"、".join(map(str, sorted(lines))) or "無し"}。選ばれていなければ「無し」と書く')
        return 1
    (OUT / 'chosen.json').write_text(json.dumps(sorted((lines[x] for x in numbers), key=str)), encoding='utf-8')
    print(f'選んだ案: {"、".join(f"案{x}（{lines[x]}）" if isinstance(lines[x], str) else f"案{x}（要件定義書 {lines[x]} 行）" for x in sorted(numbers)) or "無し"}')
    tied = [lines[x] for x in numbers if isinstance(lines[x], str) and lines[x] not in DOCS['R'].read_text(encoding='utf-8')]
    if tied:
        print(f'変更要件定義書に、共通の要件 {"、".join(tied)} の [追加] の行を、案の文のとおりに書く')
    return check()


def shown():
    if listing():
        return offered()
    text = {n: t for n, _, t in rows('D')}
    top, edges, rest, back = [], [], [], undone()
    for k, (old, step, new, to), _, _ in cells(LEVEL):
        if step in MOVE and k[1] not in back:
            cut, reason = cut_of(new)
            edge, to = EDGE.search(to), EDGE.sub('', to).strip()
            m = home_rows(to)
            place = f'{DOCS["D"]} {"、".join(map(str, m))} 行' if m and all(n in text for n in m) else to
            place += f'（境目ではない: {edge[1]}）' if edge else ''
            (top if cut else edges if edge else rest).append(f'| {k[1]} | {old} | {"消す（" + reason + "）" if cut else new} | {place} |')
    ask = [f'| {k[1]} | {old} | {to} |' for k, (old, step, _, to), _, _ in cells(LEVEL) if step == '5']
    first = len(top) + len(edges)
    both, head = top + edges + rest, '| 要件定義書の行 | 元の言葉 | 直したあと | 設計の置き場所 |\n|---|---|---|---|\n'
    s = f'要件から消す文 {len(top)} 件（先頭に並べた）、' + (f'要件から外した上限・期限 {len(edges)} 件（その次に並べた）、' if edges else '') + f'設計へ移す値 {len(rest)} 件\n\n' + head + '\n'.join(both)
    if ask:
        s += '\n\n要件に残したが、どちらに書くか決められなかったもの\n\n| 要件定義書の行 | 言葉 | 理由 |\n|---|---|---|\n' + '\n'.join(ask)
    if back:
        s += '\n\n直した文を別のエージェントが 2 回差し戻したので、元の文のまま残した行\n\n| 要件定義書の行 | 差し戻した理由 |\n|---|---|\n' + '\n'.join(f'| {n} | {w} |' for n, w in sorted(back.items()))
    tail, groups = '', joined()[0]
    if groups:
        later = 'まとめられる組（設計だけの変更なので、まだまとめていない。次に要件を変えるときにまとめる）' if (OUT.parent / 'value_change.md').exists() else '別々の機能にあった同じ操作を、1 つにまとめたもの'
        tail = f'\n\n{later}\n\n| 共通の要件 | 要件定義書の行 | 直したあと |\n|---|---|---|\n' + '\n'.join(f'| {g["name"]}: {g["text"]} | {n} | {after.strip("| ").replace("|", "／")} |' for g in groups for n, after in g['rows'].items())
    s += tail
    (OUT / 'moved.md').write_text('# 設計へ移したもの\n\n' + s + '\n', encoding='utf-8')
    if not both and not ask and not back:
        print('設計へ移したもの: 無し' + tail)
        return 0
    if len(both) > SHOW:
        s = s.replace('\n'.join(both), '\n'.join(both[:max(SHOW, first)]))
        p = (OUT / 'moved.md').resolve()
        s += f'\n\nほか {len(both) - max(SHOW, first)} 件: [{OUT / "moved.md"}]({str(p).replace(" ", "%20")})'
    print(s)
    return 0


def listed(s):
    """並びの中の名前。先頭は「〜は赤」の後ろ、末尾は「黄の〜」の前だけを取る"""
    out = set()
    for l in LIST.findall(s):
        w = [norm(x) for x in re.split('[、・]', l)]
        w[0], w[-1] = re.split('[はがをにので]', w[0])[-1], re.split('[はがをにのでと]|から|まで', w[-1])[0]
        out |= {x for x in w if x}
    return out


def counts(s):
    return {re.match(r'[\d.]+', norm(x))[0] for x in NUM.findall(DROP.sub(' ', s)) if not PLAIN.match(x.strip())}


def match(olds, homes):
    """{設計の行: 移した値の番号}。同じ名前が 2 つ以上並んでいるか、同じ数（単位は問わない）と同じ対象の語が 2 組ある行（移した値に数か対象が 1 つしか無ければ 1 組）を、写しの候補とする"""
    out = {}
    lines = [(n, norm(t), listed(t), counts(t)) for n, _, t in rows('D') if n not in homes]
    for i, old in enumerate(olds, 1):
        w, c = listed(old), counts(old)
        subject = {x for x in re.findall(r'[一-龥]{2,}|[ァ-ヶー]{3,}|[一-龥](?=[はがを])', norm(NUM.sub(' ', old)))} - w
        for n, flat, lw, lc in lines:
            same = sum(x in flat for x in subject)
            if len(w & lw) >= 2 or same and len(c & lc) + same >= min(len(c), 2) + min(len(subject), 2) and c & lc:
                out.setdefault(n, []).append(i)
    return out


def home_rows(to):
    """「D120」「D120、D130」の行番号"""
    return [int(x) for x in re.findall(r'\d+', to)] if re.fullmatch(r'D\d+(?:[、,] *D\d+)*', to) else []


def found():
    """置き場所の行も、ほかの行に置いた値と同じ値が書いてあれば、写しの候補にする"""
    _, _, moved, _ = level()
    homes = {n for _, _, t in moved for n in home_rows(t)}
    c = match([o for _, o, _ in moved], set())
    c = {n: [i for i in v if n not in home_rows(moved[i - 1][2])] if n in homes else v for n, v in c.items()}
    return {n: v for n, v in c.items() if v}, moved


def copies():
    if listing():
        print('設定値 review.fix が「一覧だけ」なので、設計書の写しは直さない。copies_fix.md は書かずに、check2 を実行する')
        return 0
    c, moved = found()
    text = {n: (h, t) for n, h, t in rows('D')}
    s = '# 設計へ移した値\n' + ''.join(f'V{i} {r}「{o}」 置き場所: {t}\n' for i, (r, o, t) in enumerate(moved, 1)) + '\n# 同じ値が書いてある設計書の行\n'
    s += ''.join(f'D{n}（{text[n][0]}）{" ".join(f"V{i}" for i in v)}: {text[n][1]}\n' for n, v in sorted(c.items()))
    (OUT / 'copies.md').write_text(s, encoding='utf-8')
    print(f'移した値 {len(moved)}。同じ値が書いてある設計書の行 {len(c)}。{OUT / "copies.md"} に書いた')
    return 0


def fixes():
    c, moved = found()
    text = {('D', n): t for n, _, t in rows('D')}
    edits, bad, done, used, kept = [], [], set(), [], {}
    homes = {n for _, _, t in moved for n in home_rows(t)}
    for k, (old, new, to, _), wide, raw in cells(FIX):
        at = f'D{k[1]}'
        if k[0] != 'D' or k[1] not in c or wide:
            bad.append(f'{at}: copies.md に無い行か、形が違う。形: | D120 | 色は赤・青・緑の 3 色 | 色は色の表のとおり | V1 | か | D130 | このまま | 理由 |')
            continue
        done.add(k[1])
        if old == 'このまま':
            if not new:
                bad.append(f'{at}: このままにする理由を書く')
            kept[k[1]] = new
            continue
        s, m = spots(text[k], old), re.fullmatch(r'V(\d+)', to)
        if len(s) != 1 or not new or not m or not 0 < int(m[1]) <= len(moved):
            bad.append(f'{at}: 直す言葉を原文から 1 か所に決まるように写し、直したあとの言葉と、値の番号（V1）を書く')
            continue
        t = moved[int(m[1]) - 1][2]
        home = '\n'.join(text.get(('D', n), '') for n in home_rows(t)) if home_rows(t) else t
        gone = lost(old, new, home)
        if gone:
            bad.append(f'{at}: 消える言葉: {"、".join(gone)}\n    直す前: {old}\n    直した後: {new}\n    値を置いた所: {home[:300]}')
        edits.append((k, *whole(text[k], s[0], old), new))
        used.append((at, old, new, home_rows(t)))
    after = dict(text)
    for k, a, b, new in sorted(edits, key=lambda x: (x[0], -x[1])):
        after[k] = after[k][:a] + new + after[k][b:]
    fixed = {k[1] for k, *_ in edits}
    for at, old, new, home in used:
        gone = lost(old, new, '\n'.join(after[('D', n)] for n in home)) if set(home) & fixed else []
        if gone and f'{at}: 消える言葉' not in ''.join(bad):
            bad.append(f'{at}: 値の置き場所の {"、".join(f"D{n}" for n in home)} も直していて、「{"、".join(gone)}」がどちらにも残らない。値を決めている 1 行には残し、この行の番号は、その行に置いた値（V1 など）にする')
    for n in sorted(homes & set(c) & set(kept) - fixed):
        others = sorted({(h, i) for i in c[n] for h in home_rows(moved[i - 1][2]) or [None]} - {(x, i) for x in fixed for i in c[n]}, key=str)
        if others and not re.match(r'別の物[:：]\s*\S', kept[n]):
            bad.append(f'D{n}: 同じ値の置き場所が 2 つある（ここと {"、".join(f"V{i} の " + (f"D{h}" if h else "書き足す文") for h, i in others)}）。値を決めている 1 行だけに残し、もう片方を値を書かない言い方に直す。別の物の値なら「| D{n} | このまま | 別の物: 理由 |」と書く')
    bad += [f'D{n}: 判断が無い' for n in sorted(set(c) - done)]
    return edits, bad


def check2():
    e1, add, moved, bad = level()
    if bad:
        print('先に、要件の判断を check で 0 件にする')
        return 1
    if listing():
        if offers() and picked() is None:
            return report('直しの案を選んでいない', ['利用者が選んだ番号を「choose <変更のディレクトリ> 1 3」の形で記録する。利用者が番号を答えていなければ「無し」と書く。自分で選ばない'])
        return check()
    edits, bad = fixes()
    if not bad:
        bad = same_problems() or save(e1, add, moved, edits, found()[0], merges())
    return report(f'設計の写しの行 {len(found()[0])}。直す {len(edits)}', bad)


def insert(lines, head, sentence):
    """節の終わり（次の見出しの前）に、文を 1 つ書き足す。「種類と値」の節が無ければ、4-2 の終わりに作る"""
    at = lambda name: next((i for i, l in enumerate(lines) if re.match(r'#+ ', l) and re.sub(r'^[\d.\-]+ *', '', l.strip('# ')) == re.sub(r'^[\d.\-]+ *', '', name)), None)
    i = at(head)
    if i is None and head == HOME:
        up = next((i for i, l in enumerate(lines) if re.match(r'#+ *4-2', l)), None)
        if up is None:
            return False
        depth = len(re.match(r'#+', lines[up])[0])
        j = next((j for j in range(up + 1, len(lines)) if re.match(rf'#{{1,{depth}}} ', lines[j])), len(lines))
        while j > up + 1 and not lines[j - 1].strip():
            j -= 1
        lines[j:j] = ['', '#' * (depth + 1) + ' ' + HOME]
        i = j + 1
    if i is None:
        return False
    j = next((j for j in range(i + 1, len(lines)) if re.match(r'#+ ', lines[j])), len(lines))
    while j > i + 1 and not lines[j - 1].strip():
        j -= 1
    lines[j:j] = ([''] if j == i + 1 or not lines[j - 1].startswith('- ') else []) + [f'- {sentence}']
    return True


def apply():
    f, log = OUT / 'tidy.json', OUT / 'applied.md'
    if log.exists():
        print('もう反映してある。2 回は反映しない')
        return 1
    if not f.exists():
        print('見直しの直しは無い（tidy.json が無い）')
        return 0
    d = json.loads(f.read_text(encoding='utf-8'))
    raw = {k: p.read_text(encoding='utf-8').split('\n') for k, p in DOCS.items()}
    left, done = [], []
    for x in d['add']:  # 値を先に置く。置けなければ、要件から消さない
        if any(x[1] in l for l in raw['D']):
            continue
        if not insert(raw['D'], *x):
            print(f'設計書に「{x[0]}」の節を作れない（4-2 の見出しが無い）。正本は変えていない')
            return 1
    places = []
    for x in d['lines']:  # 直す行を全部決めてから、後ろの行から直す（行を消しても、ほかの行の番号がずれないように）
        n = [i for i, l in enumerate(raw[x['doc']]) if l == x['before']]
        nth, total = x.get('nth', [0, 1])
        if not n and plain(x['after']) and x['after'] in raw[x['doc']]:  # 変更要件定義書の反映で、もう直してある
            done.append(x)
        elif len(n) != total:
            left.append(x)
        else:
            places.append((x['doc'], n[nth], x['after']))
            done.append(x)
    for doc, i, after in sorted(places, reverse=True):
        raw[doc][i:i + 1] = [] if doc == 'R' and re.fullmatch(r'\s*-?\s*', after) else [after]
    show = lambda v: ''.join(f"\n{DOCS[x['doc']]}\n直す前: {x['before']}\n直した後: {x['after']}\n" for x in v)
    for k, p in DOCS.items():
        p.write_text('\n'.join(raw[k]), encoding='utf-8')
    log.write_text('# 反映した直し\n' + show(done) + '\n# 設計に書き足した文\n' + ''.join(f'- {h}: {t}\n' for h, t in d['add']) + '\n# 反映できなかった直し\n' + show(left), encoding='utf-8')
    for x in ('level', 'reread', 'same'):
        shutil.rmtree(OUT / x, ignore_errors=True)  # 正本の写しなので、記録に残さない
    print(f'{len(done)} 行を直し、設計に {len(d["add"])} 文を足した。直す前と後は {log}')
    if left:
        print(f'反映できなかった直し {len(left)} 件。この変更か、先に入った変更で行の文が変わっている。今の行を読み、同じ直しが要るなら手で直す' + show(left))
        return 1
    return 0


def remain():
    f = OUT / 'tidy.json'
    d = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {'moved': [], 'stay': [], 'lines': []}
    skip = [norm(x) for x in d['stay']] + [norm(re.sub(r'^足す(?:（.*?）)?[:：].*?[:：]\s*', '', h)) for _, _, h in d['moved']]
    left = [n for n in match([o for _, o, _ in d['moved']], set()) if not any(norm(t) in s or s in norm(t) for m, _, t in rows('D') if m == n for s in skip)]
    text = {n: t for n, _, t in rows('D')}
    print(f'設計書に残っている値の写し: {len(left)} 行' + ('（次の変更の見直しで直す）' if left else ''))
    print('\n'.join(f'- {DOCS["D"]} {n} 行: {text[n][:160]}' for n in left[:30]))
    return 0


def added():
    """変更の文書の [追加] の行。[(種類, ID, 本文)]。[削除] にもある ID（置き換え）は除く"""
    out = []
    for k, name in (('R', 'change_requirements.md'), ('D', 'change_detail_design.md')):
        f = OUT.parent / name
        if not f.exists():
            continue
        u, seen = [(n, h, t.replace('\\[', '[').replace('\\]', ']')) for n, h, t in units(f)], set()
        ident = lambda t: (re.findall(r'(?:RQ|DS)(?:-[A-Z0-9][A-Z0-9_]*)+', t) or [None])[0]
        old = {ident(t) for _, _, t in u if '[削除]' in t}
        for _, h, t in u:
            i = ident(t)
            if '[追加]' in t and i and i not in old and i not in seen and i.startswith('RQ-' if k == 'R' else 'DS-') and '対応表' not in h and not re.match(r'(RQ-(BK|BZ|EF|TS)|DS-(TS|MD))-', i):
                seen.add(i)
                out.append((k, i, t))
    return out


def near():
    a, s = added(), '# 足す行と、似た既存の行\n'
    for k in DOCS:  # 要件は、決め事の表やテストの手順ではなく、要件の行とだけ比べる
        base = [(n, h, t) for n, h, t in rows(k) if not re.search(r'対応表|用語|確認の記録', h) and (k == 'D' or re.match(r'RQ-(?:FT|NF|UI|EX|DT)-', own(t) or ''))]
        like = likeness([t for _, _, t in base])
        for _, i, t in (x for x in a if x[0] == k):
            hit = [base[j] for c, j in like(t)[:TOP[k]] if c >= NEAR]
            s += f'\n## {i}\n足す行: {t}\n' + (''.join(f'似た行 {k}{n}（{h}）: {b if m < 3 else b[:200]}\n' for m, (n, h, b) in enumerate(hit)) or '似た行は無い\n')
    (OUT / 'near.md').write_text(s, encoding='utf-8')
    print(f'足す行 {len(a)} 件に、似た既存の行を並べた。{OUT / "near.md"}')
    return 0


def near_check():
    f = OUT / 'near_decided.md'
    got = {m[1]: (m[2], m[3]) for m in re.finditer(r'^\| *`?((?:RQ|DS)-[A-Z0-9_-]+)`? *\| *(新しく足す|既存を直す) *\| *(.+?) *\|? *$', f.read_text(encoding='utf-8') if f.exists() else '', re.M)}
    bad = [f'{i}: 判断が無い。「| {i} | 新しく足す | 既存の行では足りない理由 |」を書く' for _, i, _ in added() if i not in got]
    bad += [f'{i}: 既存を直すと決めたのに、変更の文書にまだ [追加] がある。既存の ID の行を [削除] と [追加] で書き直し、この行を消す' for _, i, _ in added() if got.get(i, ('',))[0] == '既存を直す']
    return report(f'足す行 {len(added())}', bad)


COMMANDS = {'choose': choose, 'near': near, 'near-check': near_check, 'parts': parts, 'same': same, 'check': check, 'shown': shown, 'copies': copies, 'check2': check2, 'apply': apply, 'remain': remain}


def main():
    global OUT, LEVEL, FIX
    if not (len(sys.argv) == 3 or len(sys.argv) > 3 and sys.argv[1] == 'choose') or sys.argv[1] not in COMMANDS or not Path(sys.argv[2]).is_dir():
        print(__doc__)
        return 1
    missing = [str(p) for p in DOCS.values() if not p.exists()]
    if missing:
        print(f'正本が無い: {"、".join(missing)}。プロジェクトの直下で実行する')
        return 1
    OUT = Path(sys.argv[2]) / 'review'
    LEVEL, FIX = OUT / 'level.md', OUT / 'copies_fix.md'
    OUT.mkdir(exist_ok=True)
    ingest()
    return choose(sys.argv[3:]) if sys.argv[1] == 'choose' else COMMANDS[sys.argv[1]]()


if __name__ == '__main__':
    sys.exit(main())
