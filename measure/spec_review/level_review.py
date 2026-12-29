"""要件に書くか設計に書くかを、行ごとに 5 段の基準で決め、設計へ移す値を 1 か所にまとめる（評価用の試作）。プロジェクトの直下で実行する。
parts    要件定義書を、行番号と手掛かり（数、名前の並び、作り方の名前、文言）を付けて review/level/NN.md に分けて書く
check    review/level.md に、手掛かりのある行の判断があり、消える値が設計のどこかに入るかを確かめる（直すものが残れば終了コード 1）
copies   設計へ移す値と同じ値が書いてある設計書の行を review/copies.md に並べる
check2   review/copies_fix.md に、その行の判断があり、消える言葉が値を置いた行にあるかを確かめる
apply    合格した直しだけを 2 つの文書に書き、直す前と後を review/level_applied.md に残す"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from topic_fix import WORD, after, spots
from topic_review import DOCS, OUT, norm, rows

LEVEL, FIX, SIZE = OUT / 'level.md', OUT / 'copies_fix.md', 120
NUM = re.compile(r'(?<![\w.\-#/])\d[\d.,/〜:×]*\s?(?:つ|[一-龥ァ-ヶー%³]{1,3}|[a-zA-Z]{1,4}\b)?')
ITEM = r'[^\s、・|（）()「」。`:/<>*はがをにへ]{1,12}'
LIST = re.compile(rf'(?:{ITEM}[、・]){{2,}}{ITEM}')
PLAIN = re.compile(r'(?:1|\d+(?:\.\d+)*) ?(?:節|章|版)|1 ?(?:つ|件|回|人|行|度|個|枚|本|段|種)?$|\d+$')  # 値ではない数
CODE = re.compile(r'`[^`]+`|\b[A-Z][a-z]+(?:[A-Z][a-z0-9]+)+\b')
MSG = re.compile(r'「[^」]{8,}」')
DROP = re.compile(r'`?(?:RQ|DS)-[A-Z0-9-]+`?|<br>|\d{4}-\d\d-\d\d|^\s*\d+[.)] ')
VAGUE = re.compile(r'決まった|決められた|一定の?|いくつか|いくらか|少しの|しばらく|短い|数個|数件|複数ある|ある程度|適切|適度|小さけれ|程度の')
KEEP, MOVE = ('2', '3', '5'), ('1', '4')
FORM = '| R40 | 色は赤・青・緑の 3 色から選べる | 4 | 色を選べる | D120 か、足す: 節の名前: 書き足す文 |'


def hints(t):
    t = DROP.sub(' ', t)
    return [x.strip() for p in (NUM, LIST, CODE, MSG) for x in p.findall(t) if not (p is NUM and PLAIN.match(x.strip()))]


def scope():
    """見直す要件の行。review/range に「586 760」のように書いてあれば、その範囲だけ"""
    f = OUT / 'range'
    a, b = map(int, f.read_text().split()) if f.exists() else (0, 10 ** 9)
    return [r for r in rows('R') if a <= r[0] <= b]


def parts():
    d, n, r = OUT / 'level', 0, scope()
    d.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(r), SIZE):
        n, head, s = n + 1, None, ''
        for line, h, text in r[i:i + SIZE]:
            if h != head:
                s, head = s + f'\n## {h}\n', h
            s += f'{"★" if hints(text) else ""}R{line}: {text}\n'
        (d / f'{n:02}.md').write_text(s, encoding='utf-8')
    print(f'review/level/01.md〜{n:02}.md に {len(r)} 行を書いた。★（判断を書く行）は {sum(bool(hints(x[2])) for x in r)} 行')


def cells(path):
    out = []
    for l in (path.read_text(encoding='utf-8') if path.exists() else '').split('\n'):
        m = re.match(r'\| *([RD])(\d+) *\|', l)
        if m:
            c = [x.strip() for x in l.strip().strip('|').split('|')]
            out.append(((m[1], int(m[2])), c[1:] + [''] * (5 - len(c)), len(c) > 5, l))
    return out


def values(s):
    return list(dict.fromkeys(w for w in WORD.findall(norm(s))))


def already(old, fresh, flat):
    """移そうとした値と、同じ対象の語がもう書いてある設計書の行（テストのシナリオは除く）"""
    gone = [w for w in values(old) if w not in norm(fresh)]
    subject = {x for x in re.findall(r'[一-龥]{2,}|[ァ-ヶー]{3,}|[一-龥](?=[はがを])', norm(NUM.sub(' ', old)))}
    hit = [(sum(x in f for x in subject), n) for n, f in flat if gone and all(w in f for w in gone) and any(x in f for x in subject)]
    return [n for _, n in sorted(hit, key=lambda x: (-x[0], x[1]))[:3]]


def level():
    """(直しの一覧, 設計に足す文 [(節, 文)], 移した値 [(行, 言葉, 置き場所)], 問題)"""
    text = {(k, n): t for k in DOCS for n, _, t in rows(k)}
    heads = {h for n, h, _ in rows('D')}
    edits, add, moved, bad, seen = [], [], [], [], {}
    flat = [(n, norm(t)) for n, _, t in rows('D') if 'DS-TS-' not in t]
    for k, (old, step, new, to), wide, raw in cells(LEVEL):
        at = f'{k[0]}{k[1]}'
        say = lambda m: bad.append(f'{at}: {m}')
        if k[0] != 'R' or k not in text or wide:
            say(f'形が違うか、無い行。形: {FORM}')
            continue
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
        cut = re.fullmatch(r'（消す(?:[:：]\s*(.+))?）', new)
        if cut and not cut[1]:
            say('（消す: 理由）の形で、この言葉が消えても、利用者にも運営者にも何も変わって見えない理由を書く。見える動きがあるなら、内部の名前だけを言い換えて残す')
        fresh = '' if cut else new
        vague = [x for x in VAGUE.findall(fresh) if x not in old]
        if vague:
            say(f'ぼかした言い方「{"、".join(vague)}」になっている。上限・範囲・文字数・間隔・条件の境目なら、段 2 にして値を残す。中身の数や程度なら、できることだけを書く')
        if step == '4' and not fresh:
            say('段 4 は、できることを要件に残す。（消す）にできるのは段 1 だけ')
        m, a = re.fullmatch(r'D(\d+)', to), re.fullmatch(r'足す(?:（別物[:：].+?）)?[:：]\s*(.+?)[:：]\s*(.+)', to)
        home = text.get(('D', int(m[1])), '') if m else a[2] if a else ''
        if not home:
            say('最後の列に、値がすでに書いてある設計書の行（D120）か、「足す: 節の名前: 書き足す文」を書く')
            continue
        if a and a[1] not in heads:
            say(f'設計書に「{a[1]}」という見出しが無い。見出しの文字をそのまま写す')
        same = already(old, fresh, flat) if a and '（別物' not in to else []
        if same:
            say('同じ値が、設計書にもう書いてある。書き足さずに、値を決めている行を置き場所にする（D120 の形）。どれも別の物の値なら「足す（別物: 理由）: 見出し: 文」と書く\n' + '\n'.join(f"    D{n}: {text[('D', n)][:260]}" for n in same))
        gone = lost(old, fresh, home)
        if gone:
            say(f'消える言葉: {"、".join(gone)}\n    直す前: {old}\n    直した後: {new}\n    設計: {home[:300]}')
        edits.append((k, *s[0], fresh))
        if a and (a[1], a[2]) not in add:
            add.append((a[1], a[2]))
        if step == '4':
            moved.append((at, old, to))
    for n, _, t in scope():
        left = [h for h in hints(t) if not any(a <= i and j <= b for i, j in spots(t, h) for a, b in seen.get(('R', n), []))]
        if left:
            bad.append(f'R{n}: 判断の無い手掛かり: {"、".join(dict.fromkeys(left))}')
    for i, x in enumerate(edits):
        if any(x[0] == y[0] and x[1] < y[2] and y[1] < x[2] for y in edits[:i]):
            bad.append(f'R{x[0][1]}: 同じ言葉を 2 回直している')
    return edits, add, moved, bad


def lost(old, new, home):
    """直すと消える言葉。値を置いた所に、数と同じだけ名前が並んでいれば、その数は消えたことにしない"""
    n = {x.count(c) + 1 for c in '・、' for x in re.findall(rf'[^\s、・|（）()「」。:]+(?:{c}[^\s、・|（）()「」。:]+)+', home)}
    ok = lambda w: w in norm(new) or w in norm(home) or re.match(r'\d+(?!\d*[.:/])', w) and int(re.match(r'\d+', w)[0]) in n and not re.search(r'cm|秒|分|%|倍', w)
    return [w for w in values(old) if not ok(w)]


def report(head, bad):
    print(f'{head}。確かめ直すもの {len(bad)}')
    print('\n'.join(f'- {b}' for b in bad[:30]) + (f'\nほか {len(bad) - 30}' if len(bad) > 30 else ''))
    if any('消える言葉' in b for b in bad):
        print('消える言葉の直し方: 値なら、設計の行か書き足す文に入れる。約束や条件なら、段 2 に直して要件に残す')
    return 1 if bad else 0


def check():
    edits, add, moved, bad = level()
    return report(f'判断 {len(cells(LEVEL))}。設計へ移す {len(edits)}（段 4 は {len(moved)}）、設計に書き足す文 {len(add)}', bad)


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


def found():
    """{設計の行: 移した値の番号}。同じ名前が 2 つ以上並んでいるか、同じ数（単位は問わない）と同じ対象の語が 2 組ある行（移した値に数か対象が 1 つしか無ければ 1 組）を、写しの候補とする"""
    _, _, moved, _ = level()
    out, homes = {}, {int(t[1:]) for _, _, t in moved if re.fullmatch(r'D\d+', t)}
    lines = [(n, norm(t), listed(t), counts(t)) for n, _, t in rows('D') if n not in homes]
    for i, (_, old, _) in enumerate(moved, 1):
        w, c = listed(old), counts(old)
        subject = {x for x in re.findall(r'[一-龥]{2,}|[ァ-ヶー]{3,}|[一-龥](?=[はがを])', norm(NUM.sub(' ', old)))} - w
        for n, flat, lw, lc in lines:
            same = sum(x in flat for x in subject)
            if len(w & lw) >= 2 or same and len(c & lc) + same >= min(len(c), 2) + min(len(subject), 2) and c & lc:
                out.setdefault(n, []).append(i)
    return out, moved


def copies():
    c, moved = found()
    text = {n: (h, t) for n, h, t in rows('D')}
    s = '# 設計へ移した値\n' + ''.join(f'V{i} {r}「{o}」 置き場所: {t}\n' for i, (r, o, t) in enumerate(moved, 1)) + '\n# 同じ値が書いてある設計書の行\n'
    s += ''.join(f'D{n}（{text[n][0]}）{" ".join(f"V{i}" for i in v)}: {text[n][1]}\n' for n, v in sorted(c.items()))
    (OUT / 'copies.md').write_text(s, encoding='utf-8')
    print(f'移した値 {len(moved)}。同じ値が書いてある設計書の行 {len(c)}。review/copies.md に書いた')


def fixes():
    c, moved = found()
    text = {('D', n): t for n, _, t in rows('D')}
    edits, bad, done = [], [], set()
    for k, (old, new, to, _), wide, raw in cells(FIX):
        at = f'D{k[1]}'
        if k[0] != 'D' or k[1] not in c or wide:
            bad.append(f'{at}: review/copies.md に無い行か、形が違う。形: | D120 | 色は赤・青・緑の 3 色 | 色は色の表のとおり | V1 | か | D130 | このまま | 理由 |')
            continue
        done.add(k[1])
        if old == 'このまま':
            if not new:
                bad.append(f'{at}: このままにする理由を書く')
            continue
        s, m = spots(text[k], old), re.fullmatch(r'V(\d+)', to)
        if len(s) != 1 or not new or not m or not 0 < int(m[1]) <= len(moved):
            bad.append(f'{at}: 直す言葉を原文から 1 か所に決まるように写し、直したあとの言葉と、値の番号（V1）を書く')
            continue
        t = moved[int(m[1]) - 1][2]
        home = text.get(('D', int(t[1:])), '') if re.fullmatch(r'D\d+', t) else t
        gone = lost(old, new, home)
        if gone:
            bad.append(f'{at}: 消える言葉: {"、".join(gone)}\n    直す前: {old}\n    直した後: {new}\n    値を置いた所: {home[:300]}')
        edits.append((k, *s[0], new))
    bad += [f'D{n}: 判断が無い' for n in sorted(set(c) - done)]
    return edits, bad


def check2():
    edits, bad = fixes()
    return report(f'設計の写しの行 {len(found()[0])}。直す {len(edits)}', bad)


def apply():
    log = OUT / 'level_applied.md'
    if log.exists():
        print('もう反映してある。2 回は反映しない')
        return 1
    e1, add, _, b1 = level()
    e2, b2 = fixes()
    if b1 or b2:
        print(f'確かめ直すものが {len(b1) + len(b2)} ある。文書は変えていない')
        return 1
    text = {(k, n): t for k in DOCS for n, _, t in rows(k)}
    raw = {k: p.read_text(encoding='utf-8').split('\n') for k, p in DOCS.items()}
    for k, a, b, new in sorted(e1 + e2, key=lambda x: (x[0], -x[1])):
        for n in range(k[1] - 1, k[1] + text[k].count('\n')):
            s = spots(raw[k[0]][n], text[k][a:b])
            if len(s) == 1:
                raw[k[0]][n] = raw[k[0]][n][:s[0][0]] + new + raw[k[0]][n][s[0][1]:]
                break
        else:
            print(f'{k[0]}{k[1]}: 行をまたぐ言葉なので反映できない。1 行の中の言葉に分ける。文書は変えていない')
            return 1
    done = after({k: ('', t) for k, t in text.items()}, e1 + e2)
    for h, t in reversed(add):  # 節の終わり（次の見出しの前）に、値を書き足す
        i = next(i for i, l in enumerate(raw['D']) if re.match(r'#+ ', l) and l.strip('# ') == h)
        j = next((j for j in range(i + 1, len(raw['D'])) if re.match(r'#+ ', raw['D'][j])), len(raw['D']))
        while j > i + 1 and not raw['D'][j - 1].strip():
            j -= 1
        raw['D'][j:j] = ([''] if j > i + 1 and not raw['D'][j - 1].startswith('- ') or j == i + 1 else []) + [f'- {t}']
    log.write_text('# 反映した直し\n' + ''.join(f'\n{k[0]}{k[1]}\n直す前: {text[k]}\n直した後: {done[k]}\n' for k in sorted(done)) + '\n# 設計に書き足した文\n' + ''.join(f'- {h}: {t}\n' for h, t in add), encoding='utf-8')
    changed = {k[1] for k, *_ in e1}
    raw['R'] = [l for n, l in enumerate(raw['R'], 1) if not (n in changed and re.fullmatch(r'\s*-?\s*', l))]  # 文が全部無くなった行
    for k, p in DOCS.items():
        p.write_text('\n'.join(raw[k]), encoding='utf-8')
    print(f'要件 {len(e1)} か所、設計の写し {len(e2)} か所を直し、設計に {len(add)} 文を足した。直す前と後は review/level_applied.md')
    return 0


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    sys.exit({'parts': parts, 'check': check, 'copies': copies, 'check2': check2, 'apply': apply}[sys.argv[1]]())
