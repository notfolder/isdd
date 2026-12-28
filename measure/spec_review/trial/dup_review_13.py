"""要件どうし・設計どうしの重複を探す（評価用の試作）。プロジェクトの直下で実行する。
pairs  同じ文書の中の似た行の組を review/pairs.md に書く
check  review/dup.md に、すべての組の判断があるかを確かめる（無ければ終了コード 1）
list   「同じ」「食い違い」の組だけを、原文を付けて表にする"""
import collections, math, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_review import units

DOCS, OUT, NEAR, TOP = ('docs/requirements.md', 'docs/detail_design.md'), Path('review'), 0.25, 6
KINDS = ('同じ', '食い違い', '別')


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


def body(text):
    """似ているかを決まりの文だけで比べるために、要件の表の最後の列（困ること・業務課題）と、選択の理由の引用を外す"""
    cells = re.sub(r'ユーザーの選択（理由.*?）(?= *\|)', '', text).strip().strip('|').split('|')
    return '|'.join(cells[:-1] if re.match(r' *`RQ-', cells[0]) and len(cells) >= 5 else cells)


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
        got = near([body(t) for _, _, t in r])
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


def judged():
    f = OUT / 'dup.md'
    t = f.read_text(encoding='utf-8') if f.exists() else ''
    return {int(m[1]): (m[2], m[3].strip(' |')) for m in re.finditer(r'^\| *P(\d+) *\| *([^|]+?) *\| *(.*)$', t, re.M)}


def check():
    n, j = len(pairs()), judged()
    bad = [f'P{k:03}' for k in range(1, n + 1) if j.get(k, ('', ''))[0] not in KINDS or not j[k][1]]
    print(f'判断のある組 {n - len(bad)} / {n}')
    if bad:
        print('判断が無いか、形が違う組:', ' '.join(bad[:60]), '…' if len(bad) > 60 else '')
    return 1 if bad else 0


def show():
    j = judged()
    print('| # | 文書 | 行 | 行 | 判断 | 理由と直し方 |\n|---|---|---|---|---|---|')
    n = 0
    for k, (doc, a, _, _, b, _, _) in enumerate(pairs(), 1):
        if j.get(k, ('別',))[0] in ('同じ', '食い違い'):
            n += 1
            print(f'| {n} | {doc} | {a} | {b} | {j[k][0]} | {j[k][1]} |')


if __name__ == '__main__':
    sys.exit({'pairs': make, 'check': check, 'list': show}[sys.argv[1]]())
