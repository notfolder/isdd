"""元の文書の直し漏れを探す手順に使う（評価用の試作）。プロジェクトの直下で実行する。
candidates <変更のフォルダ>  review/changes.md の決まりごとに、関係しそうな元の文書の行を review/candidates.md に並べる
check <変更のフォルダ>       review/stale.md に、すべての行の判断があるかを確かめる
list <変更のフォルダ>        「古くなる」とした行の一覧を出す"""
import collections, math, re, sys
from pathlib import Path
from doc_review import grams, units

TOP, DOCS = 15, (Path('docs/requirements.md'), Path('docs/detail_design.md'))
key = lambda t: re.sub(r'[\s|`]|\[(追加|削除)\]', '', t)


def changes(change):
    f = change / 'review/changes.md'
    text = f.read_text(encoding='utf-8') if f.exists() else ''
    return [(m[1], m[2], m[3]) for m in re.finditer(r'^\| *(C\d+) *\| *(.+?) *\| *(.+?) *\|? *$', text, re.M)]


def candidates(change):
    deleted, ids = set(), set()
    for name in ('change_requirements.md', 'change_detail_design.md'):
        for _, _, t in units(change / name):
            if '[削除]' in t:
                deleted.add(key(t))
                if re.match(r'\| *\[削除\] *\|? *`(RQ|DS)-', t):
                    ids.add(re.search(r'(?:RQ|DS)-[A-Z0-9-]+', t)[0])
    rows = [(str(d), n, h, t) for d in DOCS for n, h, t in units(d)
            if len(t) >= 15 and key(t) not in deleted and not ((m := re.match(r'\| *`((?:RQ|DS)-[A-Z0-9-]+)`', t)) and m[1] in ids)]
    g = [grams(r[2] + r[3]) for r in rows]
    df = collections.Counter(k for x in g for k in x)
    idf = {k: math.log(len(g) / c) for k, c in df.items()}
    size = [math.sqrt(sum(idf[k] ** 2 for k in x)) or 1 for x in g]
    hit, cs = collections.defaultdict(list), changes(change)
    for cid, text, _ in cs:
        q = grams(text)
        score = sorted(((sum(idf[k] ** 2 for k in q if k in x) / s, i) for i, (x, s) in enumerate(zip(g, size))), reverse=True)
        for c, i in score[:TOP]:
            if c > 0:
                hit[i].append(cid)
    names = {c: t for c, t, _ in cs}
    out, last = [], None
    for k, i in enumerate(sorted(hit), 1):
        d, n, h, t = rows[i]
        if (d, h) != last:
            out.append(f'\n## {d}: {h}\n')
            last = (d, h)
        out.append(f'R{k:03} {n} 行: {t}\n  比べる決まり: ' + ' / '.join(f'{c} {names[c]}' for c in hit[i]))
    (change / 'review/candidates.md').write_text('\n'.join(out) + '\n', encoding='utf-8')
    print(f'決まり {len(cs)} 件に、元の文書の {len(hit)} 行を並べた（{sum(map(len, out))} 字）')
    return 0 if cs else 1


def table(change):
    cand = {m[1]: (m[2], m[3]) for m in re.finditer(r'^(R\d+) (\d+) 行: (.*)$', (change / 'review/candidates.md').read_text(encoding='utf-8'), re.M)}
    doc, where = '', {}
    for line in (change / 'review/candidates.md').read_text(encoding='utf-8').split('\n'):
        if line.startswith('## '):
            doc = line[3:].split(':')[0]
        elif m := re.match(r'(R\d+) ', line):
            where[m[1]] = doc
    f = change / 'review/stale.md'
    got = {m[1]: (m[2], m[3]) for m in re.finditer(r'^\| *(R\d+) *\| *(古くなる|合っている) *\| *(.+?) *\|? *$', f.read_text(encoding='utf-8') if f.exists() else '', re.M)}
    return cand, where, got


def check(change):
    cand, _, got = table(change)
    bad = [r for r in cand if r not in got]
    print(f'判断のある行 {len(cand) - len(bad)} / {len(cand)}')
    if bad:
        print('判断が無いか、形が違う行:', ' '.join(bad[:80]))
        print('直し方: 「| R001 | 古くなる か 合っている | 理由。古くなるなら、直したあとの文 |」を書く')
    return 1 if bad else 0


def show(change):
    cand, where, got = table(change)
    src = {c: s for c, _, s in changes(change)}
    print('| 番号 | 見つけた無駄 | 根拠（変更の文書の行と、元の文書かコードの行） | 直し方 | 動きが変わるか |\n|---|---|---|---|---|')
    k = 0
    for r, (v, why) in sorted(got.items()):
        if v == '古くなる' and r in cand:
            k += 1
            base = ' '.join(f'{c}: {src[c]}' for c in dict.fromkeys(re.findall(r'C\d+', why)) if c in src)
            print(f'| {k} | 変更のあとに古くなる元の行: {cand[r][1].strip("| ").replace("|", "/")[:160]} | {where[r]} {cand[r][0]} 行。{base.replace("|", "/")} | {why.replace("|", "/")} | いいえ（文書だけ） |')
    return 0


if __name__ == '__main__':
    sys.exit({'candidates': candidates, 'check': check, 'list': show}[sys.argv[1]](Path(sys.argv[2])))
