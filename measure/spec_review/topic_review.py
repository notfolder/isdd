"""要件どうし・設計どうしの無駄を、題目ごとに決まりを並べて探す（評価用の試作）。プロジェクトの直下で実行する。
parts    2 つの文書を、行番号を付けて review/parts/NN.md に分けて書く
missing  review/topics.md のどの題目にも入っていない行を出す
names    今ある題目の名前と、行の数を出す
groups   同じ文書の 2 行以上に出た題目を、原文を付けて review/groups.md に並べる
check    review/dup.md に、すべての題目の判断があり、写した言葉がその行の原文にあるかを確かめる（無ければ終了コード 1）
list     「1 か所にする」「食い違い」の指摘だけを表にする。写した言葉が原文に無い指摘は出さない"""
import collections, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_review import units

DOCS, OUT, SIZE = {'R': Path('docs/requirements.md'), 'D': Path('docs/detail_design.md')}, Path('review'), 150
KINDS = ('1 か所にする', '食い違い', 'このまま')


def rows(k):
    """(行番号, 見出し, 本文)。表の見出しの行、図とコード、要件と設計の対応だけを並べた行は除く"""
    lines = DOCS[k].read_text(encoding='utf-8').split('\n')
    header = {n for n, l in enumerate(lines, 1) if n < len(lines) and l.startswith('|') and re.match(r'^\|[\s:|-]+\|$', lines[n])}
    return [u for u in units(DOCS[k]) if u[0] not in header and not u[2].lstrip().startswith('```') and len(plain(u[2])) >= 8]


def plain(text):
    return re.sub(r'`?(RQ|DS)-[A-Z0-9-]+`?|[\s|`*、。,:：-]', '', text)


def kind(text):
    m = re.match(r'(?:\||-)? *`((?:RQ|DS)-[A-Z]+)-', text.strip())
    return m[1] if m else None


def own(text):
    m = re.match(r'(?:\||-)? *`((?:RQ|DS)-[A-Z0-9-]+)`', text.strip())
    return m[1] if m else None


def comparable(a, b):
    """章立てが同じことを 2 回書かせる組を外す。ID が同じ行どうしと、種類の違う項目どうし（非機能要件と、ID の無い行は除く）"""
    if own(a) and own(a) == own(b):
        return False
    a, b = kind(a), kind(b)
    return a == b or not a or not b or 'RQ-NF' in (a, b)


def parts():
    d = OUT / 'parts'
    d.mkdir(parents=True, exist_ok=True)
    n = 0
    for k in DOCS:
        buf, head, r = [], None, rows(k)
        for i, (line, h, text) in enumerate(r):
            if h != head:
                buf.append(f'\n## {h}\n')
                head = h
            buf.append(f'{k}{line}: {text}')
            if len([b for b in buf if not b.startswith('\n##')]) >= SIZE or i == len(r) - 1:
                n += 1
                (d / f'{n:02}.md').write_text('\n'.join(buf) + '\n', encoding='utf-8')
                buf, head = [], None
    print(f'review/parts/01.md〜{n:02}.md に {sum(len(rows(k)) for k in DOCS)} 行を書いた（{sum(len(f.read_text()) for f in d.glob("*.md"))} 字）')


def topics():
    """{(文書, 題目): {行番号: 決まり}}"""
    f, got = OUT / 'topics.md', collections.defaultdict(dict)
    known = {k: [u[0] for u in rows(k)] for k in DOCS}
    for m in re.finditer(r'^\| *([^|]+?) *\| *([^|]+?) *\| *([^|]+?) *\|? *$', f.read_text(encoding='utf-8') if f.exists() else '', re.M):
        for k, a, b in re.findall(r'([RD])(\d+)(?:-[RD]?(\d+))?', m[3]):
            for n in range(int(a), int(b or a) + 1) if int(b or a) - int(a) < 40 else (int(a),):
                if n in known[k]:
                    got[k, re.sub(r'\s', '', m[1])][n] = m[2]
    return got


def missing():
    t, bad = topics(), []
    for k in DOCS:
        seen = {n for (d, _), v in t.items() if d == k for n in v}
        bad += [f'{k}{u[0]}' for u in rows(k) if u[0] not in seen]
    print(f'題目 {len(t)} 件。どの題目にも入っていない行 {len(bad)}')
    print(' '.join(bad[:400]))


def names():
    for (k, name), v in sorted(topics().items()):
        print(k, name, len(v))


def grouped():
    out = []
    for k in DOCS:
        text = {n: t for n, _, t in rows(k)}
        head = {n: h for n, h, _ in rows(k)}
        for (d, name), v in topics().items():
            ns = [n for n in sorted(v) if d == k and any(m != n and comparable(text[n], text[m]) for m in v)]
            if len(ns) > 1:
                out.append((k, name, [(n, head[n], text[n]) for n in ns]))
    return out


def groups():
    g = grouped()
    t = '# 2 行以上に出た題目\n'
    for i, (k, name, r) in enumerate(g, 1):
        t += f'\n## G{i:03} {name}\n' + ''.join(f'{k}{n}（{h}）: {x}\n' for n, h, x in r)
    (OUT / 'groups.md').write_text(t, encoding='utf-8')
    print(f'review/groups.md に題目 {len(g)} 件を書いた（{len(t)} 字）')


def norm(text):
    return re.sub(r'[\s`*]', '', text)


def judged():
    """(題目の番号, 判断, {行: 写した言葉}, 決まり, 直し方)。写した言葉は「」で囲み、次の行の番号か列の終わりまでを 1 つと読む"""
    f = OUT / 'dup.md'
    r = re.findall(r'^\| *G(\d+) *\| *([^|]+?) *\| *([^|]*?) *\| *([^|]*?) *\| *(.*?) *\|? *$', f.read_text(encoding='utf-8') if f.exists() else '', re.M)
    out = []
    for g, v, ls, rule, how in r:
        q = re.split(r'(?:^|(?<=」)[、,\s]*|(?<=\d)[、,\s]+)([RD]\d+)(?=「|[、,\s]|$)', ls)
        out.append((int(g), v, {(k[0], int(k[1:])): re.sub(r'^「|」[、,\s]*$', '', w.strip()) for k, w in zip(q[1::2], q[2::2])}, rule, how))
    return out


def misquoted(ls):
    """写した言葉が、その行の原文に無い行。4 字より短い言葉も、決まりを写したとはみなさない"""
    text = {(k, n): norm(t) for k in DOCS for n, _, t in rows(k)}
    return [f'{k}{n}' for (k, n), w in ls.items() if len(norm(w)) < 4 or norm(w) not in text.get((k, n), '')]


def check():
    n, j = len(grouped()), judged()
    done = {g for g, v, ls, rule, how in j if v == 'このまま' or v in KINDS and len(ls) >= 2 and rule and how}
    bad = [f'G{i:03}' for i in range(1, n + 1) if i not in done]
    print(f'判断のある題目 {n - len(bad)} / {n}')
    if bad:
        print('判断が無いか、形が違う題目:', ' '.join(bad[:80]))
        print('直し方: 「| G001 | 1 か所にする | R12「写した言葉」, R40「写した言葉」 | 重なっている決まり | 残す行と、ほかの行の直し方 |」か「| G001 | このまま | | | 理由 |」')
    miss = [(g, m) for g, v, ls, _, _ in j if v in KINDS[:2] for m in [misquoted(ls)] if m]
    if miss:
        print('写した言葉が、その行の原文に無い指摘:', '、'.join(f'G{g:03} の {" ".join(m)}' for g, m in miss[:60]))
        print('直し方: 原文を開き、その決まりを書いた言葉を一字一句そのまま写す。その行に決まりが書いていなければ、その行を外す。残りが 1 行なら「このまま」に変える')
    return 1 if bad or miss else 0


def show():
    print('| # | 判断 | 行 | 決まり | 直し方 |\n|---|---|---|---|---|')
    n, seen = 0, set()
    for g, v, ls, rule, how in judged():
        key = (v, tuple(sorted(ls)))
        if v in KINDS[:2] and len(ls) >= 2 and key not in seen and not misquoted(ls):  # 同じ行の組を別の題目で挙げたものは 1 つに数える
            seen.add(key)
            n += 1
            print(f'| {n} | {v} | {", ".join(k + str(x) for k, x in key[1])} | {rule}（{"、".join(k + str(x) + "「" + ls[k, x] + "」" for k, x in key[1])}） | {how.replace("|", "/")} |')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    sys.exit({'parts': parts, 'missing': missing, 'names': names, 'groups': groups, 'check': check, 'list': show}[sys.argv[1]]())
