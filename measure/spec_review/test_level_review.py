"""level_review.py の確かめ（モデルは動かさない）。python3 test_level_review.py"""
import shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
H = Path(__file__).resolve().parent
RQ = '''# 要件
## 3. 機能
- 花の色は赤・白・黄の 3 色から選べる
- 言葉は 2 つまで選べる
- 保存は `save.tmp` へ書いてから置き換えるので、途中で止まっても元の内容が残る
- 名札の文字を変えられる
'''
DS = '''# 設計
## 4-2. 花の色
- 花の色は赤・白・黄の 3 色。既定は赤

## 5. クラス
| 名前 | 説明 |
|---|---|
| ColorCheck | 花の色 3 色（赤・白・黄）を確かめる検査 |
| ColorTest | 期待する結果: 赤・白・黄が出る |

## 6. 保存
- 保存はまとめて行う
'''
A = '| R3 | 花の色は赤・白・黄の 3 色から選べる | 4 | 花の色を選べる | D3 |\n'
B = '| R4 | 言葉は 2 つまで選べる | 2 | | |\n'
C = '| R5 | 保存は `save.tmp` へ書いてから置き換えるので、途中で止まっても元の内容が残る | 1 | 保存の途中で止まっても元の内容が残る | 足す: 6. 保存: 保存は `save.tmp` へ書いてから置き換える |\n'
F = '| D8 | 花の色 3 色（赤・白・黄）を確かめる | 花の色の全部を確かめる | V1 |\n| D9 | このまま | テストの期待する値 |\n'


class T(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        for p in ('docs', 'scripts/isdd', 'review'):
            (self.d / p).mkdir(parents=True)
        for n in ('doc_review.py', 'topic_review.py', 'topic_fix.py', 'level_review.py'):
            shutil.copy(H / n, self.d / 'scripts/isdd')
        (self.d / 'docs/requirements.md').write_text(RQ)
        (self.d / 'docs/detail_design.md').write_text(DS)

    def tearDown(self):
        shutil.rmtree(self.d)

    def go(self, c, level=None, fix=None):
        for n, t in (('level.md', level), ('copies_fix.md', fix)):
            if t is not None:
                (self.d / 'review' / n).write_text(t)
        p = subprocess.run([sys.executable, 'scripts/isdd/level_review.py', c], cwd=self.d, capture_output=True, text=True)
        self.assertEqual(p.stderr, '')
        return p.returncode, p.stdout

    def bad(self, level, word):
        c, o = self.go('check', level)
        self.assertEqual(c, 1, o)
        self.assertIn(word, o)
        self.assertEqual(self.go('apply', fix='')[0], 1)
        self.assertEqual((self.d / 'docs/requirements.md').read_text(), RQ)
        self.assertEqual((self.d / 'docs/detail_design.md').read_text(), DS)

    def test_parts_marks_the_lines_with_hints(self):
        self.assertIn('★（判断を書く行）は 3 行', self.go('parts')[1])
        t = (self.d / 'review/level/01.md').read_text()
        self.assertIn('★R3', t)
        self.assertIn('\nR6', t)

    def test_all(self):
        c, o = self.go('check', A + B + C)
        self.assertEqual(c, 0, o)
        self.assertIn('設計書の行 2', self.go('copies')[1])
        c, o = self.go('check2', fix=F)
        self.assertEqual(c, 0, o)
        c, o = self.go('apply')
        self.assertEqual(c, 0, o)
        self.assertEqual((self.d / 'docs/requirements.md').read_text(), RQ.replace('花の色は赤・白・黄の 3 色から選べる', '花の色を選べる').replace('保存は `save.tmp` へ書いてから置き換えるので、途中', '保存の途中'))
        self.assertEqual((self.d / 'docs/detail_design.md').read_text(), DS.replace('花の色 3 色（赤・白・黄）を', '花の色の全部を').rstrip('\n') + '\n- 保存は `save.tmp` へ書いてから置き換える\n')
        self.assertEqual(self.go('apply')[0], 1)

    def test_value_not_in_design(self):
        self.bad('| R3 | 花の色は赤・白・黄の 3 色から選べる | 4 | 花の色を選べる | D12 |\n' + B + C, '消える言葉')

    def test_no_judgement(self):
        self.bad(A + C, 'R4: 判断の無い手掛かり: 2 つ')

    def test_vague_words(self):
        self.bad(A + '| R4 | 2 つまで選べる | 4 | いくつか選べる | 足す: 6. 保存: 言葉は 2 つまで |\n' + C, 'ぼかした言い方「いくつか」')

    def test_one_sentence_and_reason_to_delete(self):
        rq = RQ.replace('名札の文字を変えられる', '庭の `key_a` を読む。庭の `key_b` を書く')
        (self.d / 'docs/requirements.md').write_text(rq)
        go = lambda x: self.go('check', A + B + C + x)[1]
        self.assertIn('1 文まで', go('| R6 | 庭の `key_a` を読む。庭の `key_b` を書く | 1 | （消す: 内部の名前だけ） | 足す: 6. 保存: `key_a` を読み `key_b` を書く |'))
        self.assertIn('（消す: 理由）の形で', go('| R6 | 庭の `key_a` を読む。 | 1 | （消す） | 足す: 6. 保存: 庭の `key_a` を読む |'))
        t = ''.join(f'| R6 | {x} | 1 | （消す: 画面に出ない） | 足す: 6. 保存: {x} |\n' for x in ('庭の `key_a` を読む。', '庭の `key_b` を書く'))
        self.assertEqual(self.go('check', A + B + C + t)[0], 0)
        self.go('copies')
        self.assertEqual(self.go('apply', fix=F)[0], 0)
        self.assertNotIn('key_', (self.d / 'docs/requirements.md').read_text())
        self.assertFalse((self.d / 'docs/requirements.md').read_text().rstrip().endswith('-'))

    def test_value_already_in_design(self):
        t = A.replace('D3', '足す: 6. 保存: 花の色は赤・白・黄の 3 色')
        self.bad(t + B + C, '    D3: - 花の色は赤・白・黄の 3 色')
        self.assertEqual(self.go('check', t.replace('足す:', '足す（別物: 別の画面の花）:') + B + C)[0], 0)

    def test_count_is_kept_by_a_list_of_the_same_length(self):
        d = DS.replace('の 3 色。既定', '。既定')
        (self.d / 'docs/detail_design.md').write_text(d)
        self.assertEqual(self.go('check', A + B + C)[0], 0)
        (self.d / 'docs/detail_design.md').write_text(d.replace('赤・白・黄。既定', '赤・白・黄・青。既定'))
        self.assertIn('消える言葉: 3色', self.go('check', A + B + C)[1])

    def test_range(self):
        (self.d / 'review/range').write_text('3 3')
        self.assertEqual(self.go('check', A)[0], 0)

    def test_no_destination_or_reason(self):
        self.bad('| R3 | 花の色は赤・白・黄の 3 色から選べる | 4 | 花の色を選べる | |\n' + B + C, '最後の列に')
        self.bad(A + '| R4 | 言葉は 2 つまで選べる | 3 | | |\n' + C, '理由を書く')

    def test_level4_cannot_be_deleted(self):
        self.bad('| R3 | 花の色は赤・白・黄の 3 色から選べる | 4 | （消す） | D3 |\n' + B + C, '（消す）にできるのは段 1 だけ')

    def test_unknown_heading(self):
        self.bad(A + B + C.replace('6. 保存', '7. 保存'), '見出しが無い')

    def test_copy_without_judgement_or_losing_words(self):
        self.go('check', A + B + C)
        c, o = self.go('check2', fix='| D9 | このまま | テストの期待する値 |\n')
        self.assertIn('D8: 判断が無い', o)
        c, o = self.go('check2', fix='| D8 | 花の色 3 色（赤・白・黄）を確かめる検査 | 花の色の全部 | V1 |\n| D9 | このまま | x |\n')
        self.assertEqual(c, 1)
        self.assertIn('消える言葉: 確、検査', o)


unittest.main()
