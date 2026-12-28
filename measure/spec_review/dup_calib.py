"""採点者の確かめ: 正解の 6 組と、まとめてはいけない 5 組を、同じ採点の指示で 3 人に見せる。python3 dup_calib.py <名前>"""
import json, re, sys
from concurrent.futures import ThreadPoolExecutor
src = open('dup_grade.py').read().split("name = sys.argv[1]")[0]
exec(src.replace('__file__', repr(__import__('os').path.abspath('dup_grade.py'))))
C = [('R', 459, 460, '同じ', '残す: 460 行。まとめたあとの文: 460 行の文に「opencode で Claude のモデルを使えるようにする変更も、更新したイメージで起動し直すだけで効く」を足す（DB の書き換えと初期セットアップの再実行が要らないこと、移すデータが無いことは 460 行にある）'),
     ('D', 728, 729, '同じ', '残す: 729 行。まとめたあとの文: GET {LiteLLM}/models を Virtual Key で呼び、data[].id を返す。失敗はすべて空の一覧。キーの検証にも同じ結果を使う'),
     ('D', 652, 659, '同じ', '残す: 652 行。まとめたあとの文: VirtualKeyService（shared/ に 1 つ置く）。Virtual Key の暗号化と復号。backend と consumer の両方が使う'),
     ('D', 442, 443, '同じ', '残す: 442 行。まとめたあとの文: PUT /api/users/{username}。管理者か本人。項目はすべて任意'),
     ('R', 162, 163, '同じ', '残す: 162 行。まとめたあとの文: 既存の効果（同じ文）が、社内の Zscaler 環境の開発者と、opencode で Claude のモデルを使う開発者にも及ぶ。算定しない（どちらも使う人数が決まっていないため）'),
     ('D', 1122, 1123, '同じ', '残す: 1122 行。まとめたあとの文: opencode のテストユーザーで Issue→MR 変換と MR 処理が完了することを確かめる'),
     ('R', 230, 454, '同じ', '残す: 230 行。まとめたあとの文: 454 行から「Virtual Key は AES-256-GCM で暗号化し、使う直前だけ復号する」を消し、230 行だけに書く。454 行のほかの決まりはそのまま残す'),
     ('D', 1191, 1192, '同じ', '残す: 1191 行。まとめたあとの文: 模擬プロキシを使う E2E は ./scripts/test_setup.sh --zscaler-mock --run-tests で流す'),
     ('D', 1227, 1123, '食い違い', '1227 行は確認を「anthropic/ で始まるモデル」で行うと書くが、1123 行の E2E はプロバイダ名を付けないモデル名で行う。1227 行が古い'),
     ('D', 331, 342, '同じ', '残す: 331 行。まとめたあとの文: created_at・updated_at。TIMESTAMPTZ、NOT NULL、既定 NOW()')]
rows = [[str(i), 'docs/requirements.md' if c[0] == 'R' else 'docs/detail_design.md', *map(str, c[1:])] for i, c in enumerate(C, 1)]
text = '\n'.join('| ' + ' | '.join(r) + ' |' for r in rows)
with ThreadPoolExecutor(3) as ex:
    g = list(ex.map(one, [(sys.argv[1], n, text, [r[0] for r in rows]) for n in (1, 2, 3)]))
for r in rows:
    v = [x['rows'][r[0]] for x in g]
    print('正しいはず' if int(r[0]) % 2 else '誤りのはず', ''.join('o' if x['ok'] else 'x' for x in v), r[1][5:8], r[2], r[3], '//', v[0]['why'][:200])
