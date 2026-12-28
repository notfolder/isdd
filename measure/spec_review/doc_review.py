"""要件と設計の全体の見直しに使う（評価用の試作）。プロジェクトの直下で実行する。
make <変更のフォルダ>  変更の文書と元の文書を順に分け、似た行を添えて <変更のフォルダ>/review/NN.md に書く
check <変更のフォルダ> review/judgements.md に、すべての区分の判断があるかを確かめる（無ければ終了コード 1）"""
import collections, math, re, sys
from pathlib import Path

PIECE, FILE, NEAR, TOP = 3000, 20000, 0.3, 3
SHORT = {'change_requirements.md': '変更要件', 'change_detail_design.md': '変更設計', 'requirements.md': '元要件', 'detail_design.md': '元設計'}
KINDS = ('このまま', 'まとめる', '消す', '設計へ移す', '食い違いを直す')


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


def near(texts):
    g = [grams(t) if len(t) >= 25 and '[削除]' not in t else {} for t in texts]
    df = collections.Counter(k for x in g for k in x)
    cap, index, vec, got = max(30, len(g) * 0.05), collections.defaultdict(list), [], collections.defaultdict(set)
    for i, x in enumerate(g):
        v = {k: (1 + math.log(c)) * math.log(len(g) / df[k]) for k, c in x.items() if 1 < df[k] <= cap}
        size = math.sqrt(sum(a * a for a in v.values())) or 1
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
            got[max(i, j)].add((round(c, 2), min(i, j)))  # 組は、あとに読むほうにだけ出す
    return got


def make(change):
    docs = [change / 'change_requirements.md', change / 'change_detail_design.md', Path('docs/requirements.md'), Path('docs/detail_design.md')]
    rows = [(str(d.name if d.parent == change else d), *u) for d in docs for u in units(d)]
    got = near([r[3] for r in rows])
    pieces, size, last = [], 0, None
    for i, (doc, n, head, text) in enumerate(rows):
        if (doc, head) != last or size + len(text) > PIECE:
            pieces.append((doc, head, []))
            size, last = 0, (doc, head)
        pieces[-1][2].append(i)
        size += len(text)
    out = change / 'review'
    out.mkdir(exist_ok=True)
    files, cur = [], ''
    for k, (doc, head, ids) in enumerate(pieces, 1):
        t = f'\n## S{k:03} {doc} {rows[ids[0]][1]} 行から: {head}\n\n'
        for i in ids:
            t += f'{rows[i][1]}: {rows[i][3]}\n'
            for c, j in sorted(got.get(i, ()), reverse=True):
                body = re.sub(r'`(RQ|DS)-[A-Z0-9-]+`|\[追加\]|[|\s]+', ' ', rows[j][3]).strip()
                t += f'  ≒ {SHORT[Path(rows[j][0]).name]} {rows[j][1]}: {body[:50]}\n'
        if cur and len(cur) + len(t) > FILE:
            files.append(cur)
            cur = ''
        cur += t
    files.append(cur)
    for n, t in enumerate(files, 1):
        (out / f'{n:02}.md').write_text(f'# {n}/{len(files)}\n{t}', encoding='utf-8')
    (out / 'count.txt').write_text(str(len(pieces)))
    print(f'{out}/01.md〜{len(files):02}.md に {len(pieces)} 区分を書いた（{sum(map(len, files))} 字）。「≒」は、離れた所にある似た行')


def check(change):
    total, f = int((change / 'review/count.txt').read_text()), change / 'review/judgements.md'
    seen = {}
    for line in (f.read_text(encoding='utf-8') if f.exists() else '').split('\n'):
        m = re.match(r'\|?\s*S(\d+)\s*\|\s*([^|]+?)\s*\|\s*(.*)', line)
        if m:
            seen[int(m[1])] = m[2] in KINDS and len(m[3].strip(' |')) >= 5
    bad = [f'S{i:03}' for i in range(1, total + 1) if not seen.get(i)]
    print(f'判断のある区分 {total - len(bad)} / {total}')
    if bad:
        print('判断が無いか、形が違う区分:', ' '.join(bad[:60]), '…' if len(bad) > 60 else '')
        print(f'直し方: 区分を読み、「| S001 | {" か ".join(KINDS)} | 理由と行番号 |」の行を書く')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit({'make': make, 'check': check}[sys.argv[1]](Path(sys.argv[2])))
