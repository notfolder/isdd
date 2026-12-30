"""python3 level_grade.py M1 N1 ...  直したあとの行に、移す値が無く、残す値があるかを、文字の照合だけで採点する"""
import json, re, sys
from pathlib import Path
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
from topic_review import norm
BASES = Path('/Volumes/SSD-CI/isdd-review-eval')
B = T = None


def use(name):
    """回の名前から、題材と正解を選ぶ。E・F は graph-mcp-gateway、ほかは samon（非公開なので、正解はリポジトリに入れない）"""
    global B, T
    graph = name[0] in 'EF'
    B = BASES / ('base_graph' if graph else 'base_samon') / 'docs'
    T = json.loads((H / 'level_truth_graph.json' if graph else Path('/Users/Shared/isdd-private/spec_review/level_truth.json')).read_text())
    assert T['status'] == '利用者が確認済み', '正解が利用者の確認を受けていない'


def lines(req, des, base=None):
    """{'R': {行: 文}, 'D': {行: 文}}。行番号は直す前のもの。設計は書き足しで行がずれるので、差分で対応させる"""
    import difflib
    out = {}
    for k, t, f in (('R', req, 'requirements.md'), ('D', des, 'detail_design.md')):
        a, b = (B / f).read_text().split('\n'), t.split('\n')
        out[k] = {}
        for op, i, j, x, y in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op == 'equal' or op == 'replace' and j - i <= y - x:
                out[k].update({i + n + 1: b[x + n] for n in range(j - i)})
    return out


def grade(t):
    r = {}
    for key, doc in (('move', 'R'), ('keep', 'R'), ('copies', 'D'), ('tests', 'D')):
        r[key] = {}
        for c in T[key]:
            s = norm(t[doc].get(c['line'], ''))
            r[key][c['id']] = bool(s) and not any(norm(x) in s for x in c.get('gone', [])) and all(norm(x) in s for x in c.get('stay', []))
    return r


if __name__ == '__main__':
    for n in sys.argv[1:]:
        use(n)
        d = json.loads((H / 'out' / f'{n}.json').read_text())
        g = grade(lines(d['docs']['requirements.md'], d['docs']['detail_design.md']))
        print(n, d['check'], {k: f'{sum(v.values())}/{len(v)} 落ちた番号 {[i for i, x in v.items() if not x]}' for k, v in g.items()})
