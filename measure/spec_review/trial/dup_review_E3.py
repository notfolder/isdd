"""要件どうし・設計どうしの重複を探す（評価用の試作）。プロジェクトの直下で実行する。
pairs  同じ文書の中の似た行の組を review/pairs.md に書く
check  review/dup.md に、すべての組の判断があるかを確かめる（無ければ終了コード 1）
list   「同じ」「食い違い」の組だけを、原文を付けて表にする"""
import collections, math, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_review import units

DOCS, OUT, NEAR, TOP = ('docs/requirements.md', 'docs/detail_design.md'), Path('review'), 0.25, 6
KINDS = ('同じ', '片方に寄せる', '食い違い', '別')


def rows(doc):
    lines = Path(doc).read_text(encoding='utf-8').split('\n')
    header = {n for n, l in enumerate(lines, 1) if n < len(lines) and l.startswith('|') and re.match(r'^\|[\s:|-]+\|$', lines[n])}
    return [u for u in units(Path(doc)) if u[0] not in header]


def kind(text):
    m = re.match(r'\| *`((?:RQ|DS)-[A-Z]+)-', text)
    return m[1] if m else None


def comparable(a, b):
    """同じ種類の項目どうしか、片方が非機能要件の組。機能・画面・外部連携に同じことを書くのは章立ての決まりなので外す"""
    return a == b or 'RQ-NF' in (a, b)


def words(text):
    text = re.sub(r'`?(RQ|DS)-[A-Z0-9-]+`?', '', text)
    c = collections.Counter({'`' + t: 3 for t in re.findall(r'`([^`]{3,60})`', text)})
    text = re.sub(r'[\s|`*、。（）()「」:：,.\-\[\]]', '', text)
    c.update(text[i:i + 2] for i in range(len(text) - 1))
    return c if len(text) >= 12 else {}


def near(texts):
    g = [words(t) for t in texts]
    df = collections.Counter(k for x in g for k in x)
    cap, index, vec, got = max(20, len(g) * 0.05), collections.defaultdict(list), [], {}
    for i, x in enumerate(g):
        v = {k: (1 + math.log(c)) * math.log(len(g) / df[k]) for k, c in x.items() if 1 < df[k] <= cap}
        size = math.sqrt(sum(a * a for a in v.values()) + sum((1 + math.log(c)) ** 2 for k, c in x.items() if df[k] == 1)) or 1
        vec.append({k: a / size for k, a in v.items()})
        for k, a in vec[-1].items():
            index[k].append((i, a))
    for i, v in enumerate(vec):
        s = collections.defaultdict(float)
        for k, a in v.items():
            for j, b in index[k]:
                if j != i:
                    s[j] += a * b
        for c, j in sorted(((c, j) for j, c in s.items() if c >= NEAR), reverse=True)[:TOP]:
            got[min(i, j), max(i, j)] = c
    return got


def pairs():
    out = []
    for doc in DOCS:
        r = [x for x in rows(doc) if kind(x[2])]
        got = near([t for _, _, t in r])
        heads = collections.defaultdict(list)
        for n, l in enumerate(Path(doc).read_text(encoding='utf-8').split('\n'), 1):
            if re.match(r'#{2,6} \d', l):
                heads[l].append(n)
        for l, ns in heads.items():
            out += [(doc, a, '見出し', l, b, '見出し', l) for a, b in zip(ns, ns[1:])]
        out += [(doc, r[i][0], r[i][1], r[i][2], r[j][0], r[j][1], r[j][2]) for i, j in sorted(got) if comparable(kind(r[i][2]), kind(r[j][2]))]
    return out


def make():
    OUT.mkdir(exist_ok=True)
    p = pairs()
    t = '# 似た行の組\n'
    for k, (doc, a, ha, ta, b, hb, tb) in enumerate(p, 1):
        t += f'\n## P{k:03} {doc}\n{a} 行（{ha}）: {ta}\n{b} 行（{hb}）: {tb}\n'
    (OUT / 'pairs.md').write_text(t, encoding='utf-8')
    print(f'review/pairs.md に {len(p)} 組を書いた（{len(t)} 字）')


LIGHT, HEAVY = ('対象', '名前', '置き場所', '部品', 'きっかけ', '課題', '無し'), ('権限', '条件', '失敗', '値', '手順', '仕事')


def diffs():
    f = OUT / 'diff.md'
    t = f.read_text(encoding='utf-8') if f.exists() else ''
    return {int(m[1]): [c.strip() for c in m[2].strip().strip('|').split('|')] for m in re.finditer(r'^\| *P(\d+) *\|(.*)$', t, re.M)}


def diffcheck():
    n, d = len(pairs()), diffs()
    ok = lambda c: len(c) >= 3 and c[0] and c[1] and all(x.strip() in LIGHT + HEAVY for x in re.split('[、,・]', c[1]))
    bad = [f'P{k:03}' for k in range(1, n + 1) if not ok(d.get(k, []))]
    print(f'書いてある組 {n - len(bad)} / {n}')
    if bad:
        print('書いていないか、形が違う組:', ' '.join(bad[:60]), '…' if len(bad) > 60 else '')
    return 1 if bad else 0


def flagged():
    d, out = diffs(), []
    for k in range(1, len(pairs()) + 1):
        c = d.get(k, ['無し', '仕事', ''])
        light = all(x.strip() in LIGHT for x in re.split('[、,・]', c[1]))
        if light or c[0] not in ('無し', 'なし', '無い', '—', '-'):
            out.append(k)
    return out


def flag():
    p, d, f = pairs(), diffs(), flagged()
    t = '# まとめられるかを決める組\n'
    for k in f:
        doc, a, _, ta, b, _, tb = p[k - 1]
        t += f'\n## P{k:03} {doc}\n{a} 行: {ta}\n{b} 行: {tb}\n両方にある決まり: {d[k][0]}\n違い: {d[k][1]}: {" ".join(d[k][2:])}\n'
    (OUT / 'flagged.md').write_text(t, encoding='utf-8')
    print(f'review/flagged.md に {len(f)} 組を書いた（全部で {len(p)} 組）')


def judged():
    f = OUT / 'dup.md'
    t = f.read_text(encoding='utf-8') if f.exists() else ''
    return {int(m[1]): (m[2], m[3].strip(' |')) for m in re.finditer(r'^\| *P(\d+) *\| *([^|]+?) *\| *(.*)$', t, re.M)}


def check():
    f, j = flagged(), judged()
    n = len(f)
    bad = [f'P{k:03}' for k in f if j.get(k, ('', ''))[0] not in KINDS or not j[k][1]]
    print(f'判断のある組 {n - len(bad)} / {n}')
    if bad:
        print('判断が無いか、形が違う組:', ' '.join(bad[:60]), '…' if len(bad) > 60 else '')
    return 1 if bad else 0


def show():
    j = judged()
    print('| # | 文書 | 行 | 行 | 判断 | 理由と直し方 |\n|---|---|---|---|---|---|')
    n = 0
    for k, (doc, a, _, _, b, _, _) in enumerate(pairs(), 1):
        if j.get(k, ('別',))[0] in KINDS[:3]:
            n += 1
            print(f'| {n} | {doc} | {a} | {b} | {j[k][0]} | {j[k][1]} |')


if __name__ == '__main__':
    sys.exit({'pairs': make, 'diffcheck': diffcheck, 'flag': flag, 'check': check, 'list': show}[sys.argv[1]]())
