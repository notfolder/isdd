"""topic_fix.py の確かめ（モデルは動かさない）。python3 test_topic_fix.py"""
import os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
H = Path(__file__).resolve().parent
RQ = '''# 要件
## 1. 機能
| ID | 決まり |
|---|---|
| `RQ-FT-CANCEL` | 予約は前日の 18 時まで取り消せる。取り消すと通知を送る |
| `RQ-FT-LIST` | 予約の一覧を出す。取り消しの期限は、前日の 18 時まで |

## 2. 運用
- 1 台のサーバーで動かし、docker compose で起動する
- 起動は docker compose で行う
'''
DS = '''# 設計
## 3-1. 受け口
- 全部の受け口: 台数は設定で増やす
- 探す受け口: 台数は設定で増やす

## 3-2. 期限
取り消しの期限は当日の 9 時とし、
過ぎたら受け付けない
- 取り消しの期限は前日の 18 時
'''
DUP = '''| G001 | 1 か所にする | R5「前日の 18 時まで取り消せる」, R6「取り消しの期限は、前日の 18 時まで」 | 期限 | x |
| G002 | 1 か所にする | R9「1 台のサーバーで動かし、docker compose で起動する」, R10「起動は docker compose で行う」 | 起動 | x |
| G003 | 食い違い | D7「取り消しの期限は当日の 9 時」, D9「取り消しの期限は前日の 18 時」 | 期限 | x |
'''
OK1 = '| F001 | R6 | 取り消しの期限は、前日の 18 時まで | 取り消しの期限は RQ-FT-CANCEL のとおり | R5 | |\n'
OK2 = '| F002 | R10 | 起動は docker compose で行う | 起動は 2 のとおり | R9 | 行=「動かし」 |\n'
OK3 = '| F003 | D7 | 取り消しの期限は当日の 9 時 | 取り消しの期限は前日の 18 時 | D9 | src/r.py「CANCEL_HOUR = 18」 |\n'


class T(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        for p in ('docs', 'src', 'scripts/isdd', 'review'):
            (self.d / p).mkdir(parents=True)
        for n in ('doc_review.py', 'topic_review.py', 'topic_fix.py'):
            shutil.copy(H / n, self.d / 'scripts/isdd')
        (self.d / 'docs/requirements.md').write_text(RQ)
        (self.d / 'docs/detail_design.md').write_text(DS)
        (self.d / 'src/r.py').write_text('CANCEL_HOUR = 18\n')
        (self.d / 'review/dup.md').write_text(DUP)

    def tearDown(self):
        shutil.rmtree(self.d)

    def run_(self, c, fix=None):
        if fix is not None:
            (self.d / 'review/fix.md').write_text(fix)
        p = subprocess.run([sys.executable, 'scripts/isdd/topic_fix.py', c], cwd=self.d, capture_output=True, text=True)
        self.assertEqual(p.stderr, '')
        return p.returncode, p.stdout

    def bad(self, fix, word):
        c, o = self.run_('check', fix)
        self.assertEqual(c, 1, o)
        self.assertIn(word, o)
        self.assertEqual(self.run_('apply')[0], 1)
        self.assertEqual((self.d / 'docs/requirements.md').read_text(), RQ)
        self.assertEqual((self.d / 'docs/detail_design.md').read_text(), DS)

    def test_findings(self):
        c, o = self.run_('findings')
        self.assertIn('3 件', o)
        self.assertIn('RQ-FT-CANCEL か 1 か 機能', (self.d / 'review/findings.md').read_text())

    def test_apply_changes_only_the_words(self):
        c, o = self.run_('check', OK1 + OK2 + OK3)
        self.assertEqual(c, 0, o)
        c, o = self.run_('apply')
        self.assertEqual(c, 0, o)
        self.assertEqual((self.d / 'docs/requirements.md').read_text(),
                         RQ.replace('取り消しの期限は、前日の 18 時まで', '取り消しの期限は RQ-FT-CANCEL のとおり').replace('- 起動は docker compose で行う', '- 起動は 2 のとおり'))
        self.assertEqual((self.d / 'docs/detail_design.md').read_text(), DS.replace('期限は当日の 9 時と', '期限は前日の 18 時と'))
        self.assertEqual(self.run_('apply')[0], 1)

    def test_lost_condition(self):
        self.bad(OK1 + '| F002 | R9 | 1 台のサーバーで動かし、docker compose で起動する | 2 のとおり動かす | R10 | |\n' + OK3, '消える言葉: 1台、サーバー')

    def test_kept_condition(self):
        c, o = self.run_('check', OK1 + '| F002 | R9 | 1 台のサーバーで動かし、docker compose で起動する | 1 台のサーバーで動かし、起動は 2 のとおり | R10 | |\n' + OK3)
        self.assertEqual(c, 0, o)

    def test_false_equivalent(self):
        self.bad(OK1 + '| F002 | R9 | 1 台のサーバーで動かし、docker compose で起動する | 2 のとおり動かす | R10 | 1台=「1 台のサーバー」, サーバー=「docker」 |\n' + OK3, '消える言葉: 1台')

    def test_no_pointer_line_number_empty(self):
        self.bad('| F001 | R6 | 取り消しの期限は、前日の 18 時まで | 前日の 18 時まで | R5 | |\n' + OK2 + OK3, '残す行を指していない')
        self.bad('| F001 | R6 | 取り消しの期限は、前日の 18 時まで | R5 のとおり | R5 | |\n' + OK2 + OK3, '行番号は文書に書かない')
        self.bad('| F001 | R6 | 取り消しの期限は、前日の 18 時まで | | R5 | |\n' + OK2 + OK3, '空')

    def test_not_in_text(self):
        self.bad('| F001 | R6 | 期限は前々日まで | RQ-FT-CANCEL のとおり | R5 | |\n' + OK2 + OK3, '原文に無い')

    def test_outside_of_the_words(self):
        self.bad('| F001 | R6 | 予約の一覧を出す | RQ-FT-CANCEL のとおり | R5 | |\n' + OK2 + OK3, '部分ではない')

    def test_missing_row(self):
        self.bad(OK1 + OK2, '書いていない行: D7 D9')

    def test_circular(self):
        self.bad(OK1 + '| F001 | R5 | 前日の 18 時まで取り消せる | RQ-FT-LIST のとおり取り消せる | R6 | |\n' + OK2 + OK3, '残す行が違う')

    def test_kept_words_removed_by_another(self):
        (self.d / 'review/dup.md').write_text(DUP + '| G004 | 1 か所にする | R5「予約は前日の 18 時まで取り消せる」, R6「期限は、前日の 18 時まで」 | 期限 | x |\n| G005 | 1 か所にする | R5「18 時まで取り消せる」, R6「前日の 18 時まで」, R10「起動は docker compose で行う」 | 期限 | x |\n')
        self.bad(OK1 + OK2 + OK3 + '| F004 | R5 | 予約は前日の 18 時まで取り消せる | 予約は RQ-FT-LIST のとおり取り消せる | R6 | |\n', '別の指摘の直しで消える')

    def test_conflict_needs_evidence(self):
        self.bad(OK1 + OK2 + '| F003 | D7 | 取り消しの期限は当日の 9 時 | 取り消しの期限は前日の 18 時 | D9 | |\n', '根拠が無い')
        self.bad(OK1 + OK2 + '| F003 | D7 | 取り消しの期限は当日の 9 時 | 取り消しの期限は前日の 18 時 | D9 | src/r.py「CANCEL_HOUR = 9」 |\n', '根拠が無い')

    def test_stop_and_ask(self):
        c, o = self.run_('check', OK1 + '| F002 | R10 | やめる | 理由 | | |\n| F003 | D7 | 聞く | どちらか | | |\n')
        self.assertEqual(c, 0, o)
        c, o = self.run_('apply')
        self.assertIn('聞く F003 の D7: どちらか', o)
        self.assertEqual((self.d / 'docs/detail_design.md').read_text(), DS)


unittest.main()
