"""無駄探しの指摘（topic_review.py の dup.md）を、1 か所ずつ確かめながら文書に反映する（評価用の試作）。プロジェクトの直下で実行する。
findings  指摘に番号を付け、原文と「指し方」を並べて review/findings.md に書く
check     review/fix.md の直しを 1 か所ずつ確かめ、消える言葉と直し方を出す（直すものが残れば終了コード 1）
apply     check に合格した直しだけを文書に書き、直す前と後を review/applied.md に残す"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from topic_review import DOCS, KINDS, OUT, judged, misquoted, norm, own, rows

WORD = re.compile(r'\d+(?:[.:]\d+)*(?:[一-龥ァ-ヶー%]{1,3})?|[A-Za-z][A-Za-z0-9_./-]*|[ァ-ヶー]{2,}|[一-龥]+|だけ|のみ|または|以外|ただし|すべて|まで|ごと|ない|せず')
FORM = '| F001 | R40 | 直す言葉（原文のまま） | 直したあとの言葉 | R112 | 消える言葉=「残す行か、直したあとの言葉にある、同じ意味の言葉」 |'


def text():
    return {(k, n): (h, t) for k in DOCS for n, h, t in rows(k)}


def key(s):
    m = re.fullmatch(r'\s*([RD])(\d+)\s*', s)
    return (m[1], int(m[2])) if m else None


def name(k):
    return f'{k[0]}{k[1]}'


def found():
    """同じ行の組を別の題目で挙げたものは 1 つに数える"""
    out, seen = [], set()
    for _, v, ls, rule, _ in judged():
        if v in KINDS[:2] and len(ls) >= 2 and (v, tuple(sorted(ls))) not in seen and not misquoted(ls):
            seen.add((v, tuple(sorted(ls))))
            out.append((v, ls, rule))
    return out


def pointers(k, t):
    """残す行を文書の中で指す言い方。その行の ID、見出しの番号、見出しの名前"""
    h, body = t[k]
    m = re.match(r'(\d+(?:[-.]\d+)*)\.? *(.*)', h)
    return [x for x in ([own(body)] + ([m[1], m[2]] if m else [h])) if x]


def findings():
    t, s = text(), '# 直す候補\n'
    f = found()
    for i, (v, ls, rule) in enumerate(f, 1):
        s += f'\n## F{i:03} {v}: {rule}\n'
        for k in sorted(ls):
            s += f'{name(k)}（{t[k][0]}。指し方: {" か ".join(pointers(k, t))}）: {t[k][1]}\n　決まりを書いた言葉: 「{ls[k]}」\n'
    (OUT / 'findings.md').write_text(s, encoding='utf-8')
    print(f'review/findings.md に {len(f)} 件を書いた。直す行は {sum(len(x[1]) - 1 for x in f)} 行（{len(s)} 字）')


def plan():
    """[(指摘の番号, 直す行, 直す言葉, 直したあとの言葉, 残す行, 行き先か根拠)] と、形の違う行"""
    f, out, bad = OUT / 'fix.md', [], []
    for l in (f.read_text(encoding='utf-8') if f.exists() else '').split('\n'):
        if re.match(r'\| *F\d+', l):
            c = [x.strip() for x in l.strip().strip('|').split('|')]
            c += [''] * (6 - len(c))
            if len(c) > 6 or not key(c[1]) or not re.fullmatch(r'F\d+', c[0]):
                bad.append(l)
            else:
                out.append((int(c[0][1:]), key(c[1]), c[2], c[3], key(c[4]), c[5]))
    return out, bad


def spots(body, phrase):
    """原文の中の位置。空白と ` と * の違いは見ない"""
    at = [i for i, ch in enumerate(body) if norm(ch)]
    flat, p = ''.join(body[i] for i in at), norm(phrase)
    return [(at[m.start()], at[m.start() + len(p) - 1] + 1) for m in re.finditer(f'(?={re.escape(p)})', flat)] if p else []


def lost(old, new, kept):
    """直す言葉にあって、直したあとの言葉にも残す行にも無い語"""
    have = norm(new) + '\n' + norm(kept)
    return [w for w in dict.fromkeys(WORD.findall(norm(old))) if w not in have]


def moved(note):
    return {norm(a): norm(b) for a, b in re.findall(r'([^=＝、,「」]+?)\s*[=＝]\s*「(.*?)」', note)}


def proved(note):
    """食い違いの根拠。ファイルと、その中の言葉"""
    for f, w in re.findall(r'([\w./@-]+?)(?::\d+)?「(.*?)」', note):
        p = Path(f)
        if len(norm(w)) >= 4 and p.is_file() and Path.cwd() in p.resolve().parents and norm(w) in norm(p.read_text(encoding='utf-8', errors='replace')):
            return True
    return False


def review():
    """(直しの一覧 [(行, 始め, 終わり, 直したあと, 番号, 残す行)], 問題 [(番号と行, 文)], 数)"""
    t, f, (p, bad) = text(), found(), plan()
    todo = {(i, k) for i, (_, ls, _) in enumerate(f, 1) for k in ls}
    edits, issues, stop, ask, done, keeps = [], [(l[:60], f'形が違う。形: {FORM}') for l in bad], 0, 0, set(), {}
    for i, k, old, new, keep, note in p:
        at = f'F{i:03} の {name(k)}'
        say = lambda m: issues.append((at, m))
        if (i, k) not in todo:
            say('この指摘に無い行。review/findings.md の行だけを直す')
            continue
        if (i, k) in done:
            say('同じ行の直しが 2 つある。1 つにまとめる')
            continue
        done.add((i, k))
        if old in ('やめる', '聞く'):
            stop, ask = stop + (old == 'やめる'), ask + (old == '聞く')
            if not new:
                say('理由か問いを、4 列目に書く')
            continue
        v, ls, _ = f[i - 1]
        if keep not in ls or keep == k:
            say('残す行には、同じ指摘の、直す行とは別の行を書く')
            continue
        if keeps.setdefault(i, keep) != keep:
            say('同じ指摘の中で、残す行が違う。1 行に決める')
        body, kept = t[k][1], t[keep][1]
        s = spots(body, old)
        if len(s) != 1:
            say('直す言葉が原文に無い。原文から一字一句写す' if not s else '直す言葉が行の中に 2 回以上ある。前後の言葉も入れて、1 か所に決まるように写す')
            continue
        if norm(old) not in norm(ls[k]) and norm(ls[k]) not in norm(old):
            say(f'直す言葉が、決まりを書いた言葉「{ls[k]}」の部分ではない')
        if not new:
            say('直したあとの言葉が空。消さずに、残す行を指す言葉に置き換える')
        if re.search(r'(?<![A-Za-z0-9-])[RD]\d+(?![A-Za-z0-9])', new):
            say('R40 のような行番号は文書に書かない（読む人には分からず、行がずれる）。「指し方」の言葉で書く')
        if v == KINDS[0]:
            ptr = pointers(keep, t)
            if not any(re.search(rf'(?<![\d.-]){re.escape(x)}(?!\d|[.-]\d)', new) for x in ptr):
                say(f'残す行を指していない。直したあとの言葉に {" か ".join(ptr)} を入れる')
            to, have = moved(note), norm(new) + '\n' + norm(kept)
            gone = [w for w in lost(old, new, kept) if not (len(to.get(w, '')) >= 2 and to[w] in have)]
            if gone:
                say(f'消える言葉: {"、".join(gone)}\n    直す前: {body}\n    直した後: {body[:s[0][0]]}{new}{body[s[0][1]:]}\n    残す行 {name(keep)}: {kept}')
        elif not proved(note):
            say('どちらが今の動きかの根拠が無い。6 列目に、コードか設定のファイルと、その中の言葉を「src/reserve.py「CANCEL_HOUR = 18」」の形で写す。分からなければ「聞く」にする')
        edits.append((k, *s[0], new, i, keep))
    for i, (_, ls, _) in enumerate(f, 1):
        rest = [k for k in sorted(ls) if (i, k) not in done and k != keeps.get(i)]
        if len(rest) > (0 if i in keeps else 1):  # 直す行が無い指摘は、残りの 1 行を残す行とみなす
            issues.append((f'F{i:03}', f'直しも「やめる」も「聞く」も書いていない行: {" ".join(map(name, rest))}'))
    for a in edits:
        for b in edits:
            if a is not b and a[0] == b[0] and a[1] < b[2] and b[1] < a[2] and a[4] < b[4]:
                issues.append((f'F{a[4]:03} と F{b[4]:03}', f'{name(a[0])} の同じ言葉を 2 回直している。片方を「やめる」にする'))
    new = after(t, edits)
    for i, keep in sorted(keeps.items()):
        if norm(f[i - 1][1][keep]) not in norm(new.get(keep, t[keep][1])):
            issues.append((f'F{i:03}', f'残す行 {name(keep)} の決まりを書いた言葉が、別の指摘の直しで消える。決まりを書く場所が無くなるので、残す行をそろえるか、片方を「やめる」にする'))
    return edits, issues, (len(edits), stop, ask)


def after(t, edits):
    out = {}
    for k, a, b, new, *_ in sorted(edits, key=lambda e: -e[1]):
        body = out.get(k, t[k][1])
        out[k] = body[:a] + new + body[b:]
    return out


def check():
    _, issues, (e, stop, ask) = review()
    print(f'指摘 {len(found())} 件。直す {e} 行、やめる {stop} 行、聞く {ask} 行。確かめ直すもの {len(issues)}')
    for at, m in issues[:25]:
        print(f'- {at}: {m}')
    if len(issues) > 25:
        print(f'ほか {len(issues) - 25}。上を直してから、もう一度 check を実行する')
    if any('消える言葉' in m for _, m in issues):
        print('消える言葉の直し方: 直した後の行と残す行だけを読み、前に書いてあった条件・値・相手・範囲が分かるかを見る。'
              '分からなくなるなら、その言葉を直したあとの言葉に残すか「やめる」にする。'
              '同じ意味の言葉が残す行にあるときだけ、6 列目に、消える言葉=「残す行の言葉」と写す')
    return 1 if issues else 0


def apply():
    if (OUT / 'applied.md').exists():
        print('もう反映してある（review/applied.md）。2 回は反映しない')
        return 1
    edits, issues, (e, stop, ask) = review()
    if issues:
        print(f'確かめ直すものが {len(issues)} ある。check が 0 になってから反映する。文書は変えていない')
        return 1
    t, raw = text(), {k: p.read_text(encoding='utf-8').split('\n') for k, p in DOCS.items()}
    log = '# 反映した直し\n'
    for k, a, b, new, i, keep in sorted(edits, key=lambda x: (x[0], -x[1])):
        old = t[k][1][a:b]
        for n in range(k[1] - 1, k[1] - 1 + t[k][1].count('\n') + 1):  # 段落は、始まりの行から続く行の中を探す
            s = spots(raw[k[0]][n], old)
            if len(s) == 1:
                raw[k[0]][n] = raw[k[0]][n][:s[0][0]] + new + raw[k[0]][n][s[0][1]:]
                break
        else:
            print(f'F{i:03} の {name(k)}: 行をまたぐ言葉なので反映できない。1 行の中の言葉に分ける。文書は変えていない')
            return 1
    done = after(t, edits)
    for k in sorted(done):
        ks = sorted({(i, keep) for q, _, _, _, i, keep in edits if q == k})
        log += f'\n## {name(k)}（{t[k][0]}）{"、".join(f"F{i:03}" for i, _ in ks)}\n直す前: {t[k][1]}\n直した後: {done[k]}\n' + ''.join(f'残した行 {name(q)}（{t[q][0]}）: {done.get(q, t[q][1])}\n' for _, q in ks)
    for k, p in DOCS.items():
        p.write_text('\n'.join(raw[k]), encoding='utf-8')
    (OUT / 'applied.md').write_text(log, encoding='utf-8')
    print(f'{e} か所を直した（{len(done)} 行）。やめた {stop} 行、聞く {ask} 行。直す前と後は review/applied.md')
    for i, k, old, new, *_ in plan()[0]:
        if old == '聞く':
            print(f'- 聞く F{i:03} の {name(k)}: {new}')
    return 0


if __name__ == '__main__':
    sys.exit({'findings': findings, 'check': check, 'apply': apply}[sys.argv[1]]())
