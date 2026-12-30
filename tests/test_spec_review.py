"""spec_review.py の単体テスト（spec-review.md）"""

import json
import re
import unittest

from helpers import TempDirMixin, run_script, write

DIR = '.history/20250115-add-share'
RQ = '''# 要件定義書
## 3. 機能
- 札の色は赤・白・黄の 3 色から選べる
- 言葉は 2 つまで選べる
- 保存は `save.tmp` へ書いてから置き換えるので、途中で止まっても元の内容が残る
- 名札の文字を変えられる

## 8. 用語集
- 色は赤・白・黄の 3 色のこと
'''
DS = '''# 詳細設計書
## 4. アーキテクチャ設計
### 4-2. 内部設計
- 札の色は赤・白・黄の 3 色。既定は赤

## 5. クラス設計
| 名前 | 説明 |
|---|---|
| ColorCheck | 札の色 3 色（赤・白・黄）を確かめる検査 |
| ColorTest | 期待する結果: 赤・白・黄が出る |

## 6. 保存
- 保存はまとめて行う
'''
A = '| R3 | 札の色は赤・白・黄の 3 色から選べる | 4 | 札の色を選べる | D4 |\n'
B = '| R4 | 言葉は 2 つまで選べる | 2 | | |\n'
C = '| R5 | 保存は `save.tmp` へ書いてから置き換えるので、途中で止まっても元の内容が残る | 1 | 保存の途中で止まっても元の内容が残る | 足す: 6. 保存: 保存は `save.tmp` へ書いてから置き換える |\n'
F = '| D9 | 札の色 3 色（赤・白・黄）を確かめる | 札の色の全部を確かめる | V1 |\n| D10 | このまま | テストの期待する値 |\n'


class SpecReviewTest(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.put(RQ, DS)
        (self.tmp / DIR / 'review').mkdir(parents=True)

    def put(self, rq=None, ds=None):
        for name, text in (('requirements.md', rq), ('detail_design.md', ds)):
            if text is not None:
                (self.tmp / 'docs').mkdir(exist_ok=True)
                (self.tmp / 'docs' / name).write_text(text, encoding='utf-8')

    def doc(self, name):
        return (self.tmp / 'docs' / name).read_text(encoding='utf-8')

    def go(self, command, level=None, fix=None):
        for name, text in (('level.md', level), ('copies_fix.md', fix)):
            if text is not None:
                (self.tmp / DIR / 'review' / name).write_text(text, encoding='utf-8')
        return run_script('spec_review.py', [command, DIR], cwd=self.tmp)

    def ok(self, command, level=None, fix=None):
        code, out = self.go(command, level, fix)
        self.assertEqual(code, 0, out)
        return out

    def bad(self, level, word):
        code, out = self.go('check', level)
        self.assertEqual(code, 1, out)
        self.assertIn(word, out)
        self.ok('apply')
        self.assertEqual((self.doc('requirements.md'), self.doc('detail_design.md')), (RQ, DS))

    def test_integrity_check_waits_for_the_review(self):
        """確認待ちの変更要件定義書は、元の要件の見直しが終わるまで整合チェックに合格しない"""
        change = ('# 変更要件定義書\n\n### 1-2. 依頼に無く自分で決めた項目\n\n無し\n\n## 2. 業務\n\n'
                  '| `RQ-BK-SHARE` [追加] | 共有する |\n| `RQ-NF-SHARE` [追加] | 1 分で送る | `RQ-BK-SHARE` |\n\n')
        record = '## 確認の記録\n\n- [ ] 内容を確認した（確認日: 、確認の方法: ）\n'
        rel = DIR + '/change_requirements.md'

        def check(text):
            write(self.tmp, rel, text)
            return run_script('rq_integrity_checker.py', [rel], cwd=self.tmp)

        code, out = check(change + record)
        self.assertEqual(code, 1, out)
        self.assertIn('見直しが終わっていない', out)
        self.assertIn(f'spec_review.py parts {DIR}', out)
        self.assertNotIn('応答に出すお願い', out)
        near = self.tmp / DIR / 'review/near_decided.md'
        near.write_text('| RQ-NF-SHARE | 新しく足す | 似た行は無い |\n', encoding='utf-8')
        self.stale()
        (self.tmp / DIR / 'review/level.md').write_text(A + B, encoding='utf-8')
        code, out = check(change + record)  # C の行の判断が無い
        self.assertEqual(code, 1, out)
        self.assertIn('見直しに直すものがある', out)
        (self.tmp / DIR / 'review/level.md').write_text(A + B + C, encoding='utf-8')
        code, out = check(change + record)
        self.assertEqual(code, 0, out)
        self.assertIn('応答に出す設計へ移したもの', out)
        self.assertIn('| 3 | 札の色は赤・白・黄の 3 色から選べる | 札の色を選べる |', out)
        near.unlink()  # 足す行の判断が無い
        self.assertEqual(check(change + record)[0], 1)
        # 確認が済んだ文書は確かめない
        for text in (change + record.replace('[ ]', '[x]'),):
            code, out = check(text)
            self.assertEqual(code, 0, out)
        self.assertEqual((self.doc('requirements.md'), self.doc('detail_design.md')), (RQ, DS))

    def test_integrity_check_finds_a_missing_confirmation_record(self):
        """今の版の書き方の変更要件定義書に「確認の記録」が無ければ、見直しを飛ばさずに不合格にする"""
        rel = DIR + '/change_requirements.md'
        head = '# 変更要件定義書\n\n### 1-2. 依頼に無く自分で決めた項目\n\n'
        body = '\n## 2. 業務\n\n| `RQ-BK-SHARE` [追加] | 共有する |\n| `RQ-NF-SHARE` [追加] | 1 分で送る | `RQ-BK-SHARE` |\n'
        table = '| 項目 | 決めた内容 | 根拠 |{} 承認 |\n|---|---|---|{}---|\n| 時間 | 1 分 | 最小案 |{} 未確認 |\n'
        # 以前の版で作った文書には、設計の見直しで review/ ができたあとも、節を求めない（確定済みの文書を書き換えさせないため）
        cases = ((True, 0, '無し\n'), (False, 0, '無し\n'), (True, 0, table.format('', '', '')),
                 (False, 0, table.format('', '', '')), (False, 1, table.format(' 重さ |', '---|', ' 低 |')),
                 (True, 1, table.format(' 重さ |', '---|', ' 低 |')))
        for folder, want, decided in cases:
            review = self.tmp / DIR / 'review'
            review.mkdir(exist_ok=True) if folder else (review.exists() and review.rmdir())
            write(self.tmp, rel, head + decided + body)
            code, out = run_script('rq_integrity_checker.py', [rel], cwd=self.tmp)
            self.assertEqual(code, want, out)
            self.assertEqual('「確認の記録」の節が無い' in out, want == 1, out)

    def test_value_change_shows_what_moved(self):
        """設計だけの変更では、見直しに合格したときに、応答に写す「設計へ移したもの」を出す"""
        self.assertNotIn('### 設計へ移したもの', self.ok('check', A + B + C))
        write(self.tmp, DIR + '/value_change.md', '# 設計だけの変更の記録\n')
        out = self.ok('check', A + B + C)
        self.assertIn('### 設計へ移したもの', out)
        self.assertIn('札の色を選べる', out)
        self.assertNotIn('### 設計へ移したもの', self.go('check', A)[1])

    def test_parts_come_one_at_a_time(self):
        """前の分の判断が合格するまで次の分を書き出さない。全部を書き出すまで check は合格しない"""
        rq = '# 要件定義書\n## 3. 機能\n' + ''.join(f'- 機能その {i} は {i + 2} 件まで送れる\n' for i in range(250))
        self.put(rq)
        level = lambda a, b: ''.join(f'| R{n} | 全部 | 2 | | |\n' for n in range(a, b))
        made = lambda: sorted(p.name for p in (self.tmp / DIR / 'review/level').glob('*.md'))
        self.assertIn('全 3 個のうち 1 個目', self.ok('parts'))
        self.assertEqual(made(), ['01.md'])
        code, out = self.go('parts', level(3, 100))
        self.assertEqual((code, made()), (1, ['01.md']), out)
        self.assertIn('R100: 判断の無い手掛かり', out)
        self.assertNotIn('R200', out)
        self.assertIn('2 個目', self.ok('parts', level(3, 123)))
        self.assertEqual(made(), ['01.md', '02.md'])
        code, out = self.go('check', level(3, 253))
        self.assertEqual(code, 1, out)
        self.assertIn('3 個のうち 2 個しか書き出していない', out)
        self.assertIn('判断がそろった', self.ok('parts'))
        self.assertEqual(made(), ['01.md', '02.md', '03.md'])
        self.ok('check')

    def test_apply_finds_the_right_one_of_identical_lines(self):
        """同じ文の行が何行かあっても、判断した行だけを直す。行の数が変わっていれば、直さずに報告する"""
        same = '- 札の色は赤・白・黄の 3 色から選べる'
        rq = f'# 要件定義書\n## 3. 機能\n{same}\n- 名札の文字を変えられる\n{same}\n- 名札は動かせる\n{same}\n'
        judge = lambda *n: ''.join(A.replace('R3', f'R{i}') for i in n) + ''.join(f'| R{i} | 全部 | 2 | | 3 色: 塗れる数の約束 |\n' for i in (3, 5, 7) if i not in n)
        for picked in ((5,), (3, 7), (3, 5, 7)):
            self.put(rq, DS)
            (self.tmp / DIR / 'review/applied.md').unlink(missing_ok=True)
            self.ok('check', judge(*picked))
            self.ok('apply')
            got = self.doc('requirements.md').split('\n')
            self.assertEqual([i for i in (3, 5, 7) if got[i - 1] == '- 札の色を選べる'], list(picked))
            self.assertEqual(sum(l == same for l in got), 3 - len(picked))
        self.put(rq, DS)
        (self.tmp / DIR / 'review/applied.md').unlink()
        self.ok('check', judge(5))
        self.put(rq + same + '\n')
        code, out = self.go('apply')
        self.assertEqual(code, 1, out)
        self.assertIn('反映できなかった直し 1 件', out)

    def test_parts_marks_lines_and_skips_glossary(self):
        self.assertIn('★（判断を書く行）は 3 行', self.ok('parts'))
        self.assertIn('判断の無い手掛かり', self.go('parts', A)[1])
        self.assertIn('判断がそろった', self.go('parts', A + B + C)[1])
        self.go('parts', '')
        text = (self.tmp / DIR / 'review/level/01.md').read_text(encoding='utf-8')
        self.assertIn('★R3', text)
        self.assertIn('\nR6', text)
        self.assertNotIn('のこと', text)

    def test_requirement_deleted_by_this_change_is_skipped(self):
        self.put(rq=RQ + '\n## 3-2. 表\n| ID | 要件 |\n|---|---|\n| `RQ-FT-OLD` | 一度に 7 件まで送れる |\n')
        self.assertEqual(self.go('check', A + B + C)[0], 1)
        write(self.tmp, DIR + '/change_requirements.md', '| 区分 | ID | 要件 |\n|---|---|---|\n| [削除] | `RQ-FT-OLD` | 使わない |\n')
        self.stale()
        self.ok('check', A + B + C)

    def test_all(self):
        self.ok('check', A + B + C)
        self.assertEqual(self.doc('requirements.md'), RQ)
        self.assertIn('設計書の行 2', self.ok('copies'))
        self.ok('check2', fix=F)
        self.ok('apply')
        self.assertEqual(self.doc('requirements.md'), RQ.replace('札の色は赤・白・黄の 3 色から選べる', '札の色を選べる')
                         .replace('保存は `save.tmp` へ書いてから置き換えるので、途中', '保存の途中'))
        self.assertEqual(self.doc('detail_design.md'), DS.replace('札の色 3 色（赤・白・黄）を', '札の色の全部を').rstrip('\n')
                         + '\n- 保存は `save.tmp` へ書いてから置き換える\n')
        self.assertIn('値の写し: 0 行', self.ok('remain'))
        self.assertEqual(self.go('apply')[0], 1)

    def test_apply_after_the_change_moved_or_rewrote_lines(self):
        self.ok('check', A + B + C)
        self.put(rq='前書き\n\n' + RQ)
        self.ok('apply')
        self.assertIn('- 札の色を選べる\n', self.doc('requirements.md'))

    def test_apply_reports_a_line_rewritten_by_the_change(self):
        self.ok('check', A + B + C)
        self.put(rq=RQ.replace('から選べる', 'から 1 つ選べる'))
        code, out = self.go('apply')
        self.assertEqual(code, 1)
        self.assertIn('反映できなかった直し 1 件', out)
        self.assertIn('3 色から 1 つ選べる', self.doc('requirements.md'))
        self.assertIn('保存の途中で止まっても', self.doc('requirements.md'))

    def test_values_section_is_made_in_4_2(self):
        self.put(ds=DS.replace('- 札の色は赤・白・黄の 3 色。既定は赤\n', '- 札を並べる\n'))
        moved = A.replace('D4', '足す（写しだけ: 検査の説明）: 種類と値: 札の色は赤・白・黄の 3 色')
        self.ok('check', moved + B + C)
        self.ok('apply')
        self.assertIn('- 札を並べる\n\n#### 種類と値\n\n- 札の色は赤・白・黄の 3 色\n\n## 5.', self.doc('detail_design.md'))

    def test_moved_value_goes_to_the_values_section(self):
        self.bad(A.replace('D4', '足す: 6. 保存: 札の色は赤・白・黄の 3 色') + B + C, '4-2 の中に作る')

    def test_value_is_not_removed_when_it_cannot_be_placed(self):
        self.put(ds='# 詳細設計書\n## 1. 概要\n- 保存はまとめて行う\n')
        self.ok('check', A.replace('D4', '足す: 種類と値: 札の色は赤・白・黄の 3 色') + B + C.replace('6. 保存', '1. 概要'))
        self.assertEqual(self.go('apply')[0], 1)
        self.assertEqual(self.doc('requirements.md'), RQ)

    def test_remaining_copy_is_reported(self):
        self.ok('check', A + B + C)
        self.ok('apply')
        self.assertIn('値の写し: 2 行', self.ok('remain'))

    def test_shown_puts_deleted_sentences_first(self):
        self.go('check', A + B + '| R5 | 途中 | 1 | （消す: 画面に出ない） | D4 |\n| R6 | 名札の文字 | 5 | | 分からない |\n')
        out = self.ok('shown')
        self.assertIn('要件から消す文 1 件', out)
        self.assertLess(out.index('消す（画面に出ない）'), out.index('札の色を選べる'))
        self.assertIn('決められなかったもの', out)
        self.assertIn('設計へ移したもの: 無し', self.go('shown', '')[1])

    def test_value_not_in_design(self):
        self.bad(A.replace('D4', 'D13') + B + C, '消える言葉')

    def test_kept_count_needs_a_reason(self):
        """上限・期限・範囲の付かない数を段 2 で残すなら理由を書く。上限の数と、テストのシナリオの数には要らない"""
        keep = A.replace('| 4 | 札の色を選べる | D4 |', '| 2 | | |')
        self.bad(keep + B + C, 'R3: 残す数「3 色」に理由が無い')
        self.ok('check', keep.replace('| 2 | | |', '| 2 | | 3 色: 遊びの決まりが 3 色で成り立つ |') + B + C)
        self.put(rq=RQ.replace('## 8.', '## 7. テスト用利用シナリオ\n- 札を 4 枚置いて 2 枚を消す\n\n## 8.'))
        self.ok('check', A + B + C + '| R9 | 全部 | 2 | | |\n')

    def test_limits_stay_in_requirements(self):
        """上限・期限・範囲の数は、境目ではない理由を書かなければ要件から外せない。外したものは応答の表の先頭に出す"""
        cases = (('5 秒以内に開けなければ知らせる', '開けなければ知らせる'), ('間隔を広げ、最大 30 分待つ', '間隔を広げて待つ'),
                 ('文字は 11pt 以上にする', '文字は読める大きさにする'), ('高さは 0〜200cm で選べる', '高さを選べる'))
        for old, new in cases:
            self.put(RQ.replace('名札の文字を変えられる', old), DS)
            (self.tmp / DIR / 'review/applied.md').unlink(missing_ok=True)
            row = f'| R6 | {old} | 4 | {new} | 足す: 種類と値: {old} |\n'
            code, out = self.go('check', A + B + C + row)
            self.assertEqual(code, 1, old)
            self.assertIn('が要件から消える', out)
            self.ok('check', A + B + C + row.replace(' |\n', '（境目ではない: 内部の数） |\n'))
            out = self.ok('shown')
            self.assertIn('要件から外した上限・期限 1 件', out)
            self.assertLess(out.index('境目ではない'), out.index('札の色を選べる'))
        self.ok('apply')
        self.assertNotIn('境目ではない', self.doc('detail_design.md'))

    def test_same_value_placed_in_two_rows(self):
        """同じ値の置き場所が 2 行に分かれたら、片方だけに値を残させる。両方から消すことはできない"""
        rq = RQ.replace('名札の文字を変えられる', '並べる画面で、札の色は赤・白・黄の 3 色が出る')
        ds = DS.replace('- 保存はまとめて行う', '- 並べる画面: 札の色は赤・白・黄の 3 色が出る')
        level = A + B + C.replace('6. 保存:', '5. クラス設計:') + '| R6 | 札の色は赤・白・黄の 3 色が出る | 4 | 札の色が出る | D13 |\n'
        self.put(rq, ds)
        self.ok('check', level)
        self.ok('copies')
        rest = F.replace('V1', 'V2')
        keep = '| D4 | このまま | 値を決めている行 |\n'
        code, out = self.go('check2', fix=rest + keep + '| D13 | このまま | 値を決めている行 |\n')
        self.assertEqual(code, 1, out)
        self.assertIn('D13: 同じ値の置き場所が 2 つある', out)
        fix13, fix4 = '| D13 | 赤・白・黄の 3 色が出る | 選べる色が出る | V1 |\n', '| D4 | 赤・白・黄の 3 色 | 選べる色 | V2 |\n'
        code, out = self.go('check2', fix=rest + fix4 + fix13)
        self.assertEqual(code, 1, out)
        self.assertIn('どちらにも残らない', out)
        self.ok('check2', fix=rest + '| D4 | このまま | 別の物: 札 |\n| D13 | このまま | 別の物: 画面 |\n')
        self.ok('check2', fix=F + keep + fix13)

    def test_no_judgement(self):
        self.bad(A + C, 'R4: 判断の無い手掛かり: 2 つ')

    def test_vague_words(self):
        self.bad(A + '| R4 | 2 つまで選べる | 4 | いくつか選べる | 足す: 種類と値: 言葉は 2 つまで |\n' + C, 'ぼかした言い方「いくつか」')

    def test_one_sentence_and_reason_to_delete(self):
        self.put(rq=RQ.replace('名札の文字を変えられる', '札の `key_a` を読む。札の `key_b` を書く'))
        go = lambda x: self.go('check', A + B + C + x)[1]
        self.assertIn('1 文まで', go('| R6 | 札の `key_a` を読む。札の `key_b` を書く | 1 | （消す: 内部の名前だけ） | 足す: 6. 保存: `key_a` を読み `key_b` を書く |'))
        self.assertIn('（消す: 理由）の形で', go('| R6 | 札の `key_a` を読む。 | 1 | （消す） | 足す: 6. 保存: 札の `key_a` を読む |'))
        self.ok('check', A + B + C + ''.join(f'| R6 | {x} | 1 | （消す: 画面に出ない） | 足す: 6. 保存: {x} |\n' for x in ('札の `key_a` を読む。', '札の `key_b` を書く')))
        self.ok('apply')
        self.assertNotIn('key_', self.doc('requirements.md'))
        self.assertNotIn('\n- \n', self.doc('requirements.md'))

    def test_value_already_in_design(self):
        moved = A.replace('D4', '足す: 種類と値: 札の色は赤・白・黄の 3 色')
        self.bad(moved + B + C, '    D4: - 札の色は赤・白・黄の 3 色')
        self.ok('check', moved.replace('足す:', '足す（別物: 別の画面の札）:') + B + C)

    def test_count_is_kept_by_a_list_of_the_same_length(self):
        design = DS.replace('の 3 色。既定', '。既定')
        self.put(ds=design)
        self.ok('check', A + B + C)
        self.put(ds=design.replace('赤・白・黄。既定', '赤・白・黄・青。既定'))
        self.assertIn('消える言葉: 3色', self.go('check', A + B + C)[1])

    def test_no_destination_or_reason(self):
        self.bad(A.replace('D4', '') + B + C, '最後の列に')
        self.bad(A + '| R4 | 言葉は 2 つまで選べる | 3 | | |\n' + C, '理由を書く')

    def test_level4_cannot_be_deleted(self):
        self.bad(A.replace('札の色を選べる', '（消す）') + B + C, '（消す）にできるのは段 1 だけ')

    def test_unknown_heading(self):
        self.bad(A + B + C.replace('6. 保存', '7. 保存'), '見出しが無い')

    def test_copy_without_judgement_or_losing_words(self):
        self.ok('check', A + B + C)
        self.assertIn('D9: 判断が無い', self.go('check2', fix='| D10 | このまま | テストの期待する値 |\n')[1])
        code, out = self.go('check2', fix='| D9 | 札の色 3 色（赤・白・黄）を確かめる検査 | 札の色の全部 | V1 |\n| D10 | このまま | x |\n')
        self.assertEqual(code, 1)
        self.assertIn('消える言葉: 確、検査', out)

    def test_near(self):
        self.put(rq=RQ + '\n## 3-2. 表\n| ID | 要件 |\n|---|---|\n| `RQ-FT-SEND-MAIL` | 予約の確定を利用者へメールで知らせる |\n')
        write(self.tmp, DIR + '/change_requirements.md', '''
            | 区分 | ID | 要件 |
            |---|---|---|
            | [追加] | `RQ-FT-NOTICE` | 予約の取消を利用者へメールで知らせる |
            | [削除] | `RQ-FT-SWAP` | 前の文 |
            | [追加] | `RQ-FT-SWAP` | 後の文 |
            ''')
        self.assertIn('足す行 1 件', self.ok('near'))
        text = (self.tmp / DIR / 'review/near.md').read_text(encoding='utf-8')
        self.assertIn('RQ-FT-SEND-MAIL', text)
        self.assertNotIn('RQ-FT-SWAP', text)
        self.assertIn('RQ-FT-NOTICE: 判断が無い', self.go('near-check')[1])
        write(self.tmp, DIR + '/review/near_decided.md', '| `RQ-FT-NOTICE` | 新しく足す | 確定の知らせとは別の時点 |\n')
        self.ok('near-check')
        write(self.tmp, DIR + '/review/near_decided.md', '| `RQ-FT-NOTICE` | 既存を直す | RQ-FT-SEND-MAIL に取消を足す |\n')
        self.assertIn('[削除] と [追加] で書き直し', self.go('near-check')[1])

    def stale(self, command='stale', rules='無し\n', judged=None):
        """決まりを書いて候補を並べ、judged に無い行はすべて「合っている」にする。並んだ行の番号を返す"""
        write(self.tmp, DIR + '/review/changes.md', rules)
        self.ok(command)
        name, kind = {'stale': ('requirements', 'R'), 'stale2': ('detail_design', 'D')}[command]
        text = (self.tmp / DIR / f'review/stale/{name}.md').read_text(encoding='utf-8')
        found = re.findall(rf'^({kind}\d+): ', text, re.M)
        judged = judged or {}
        with (self.tmp / DIR / 'review/stale.md').open('a', encoding='utf-8') as f:
            f.write(''.join(f'| {n} | {judged.get(n, "合っている | 変わらない")} |\n' for n in dict.fromkeys(found + list(judged))))
        return found

    def renamed(self):
        write(self.tmp, DIR + '/change_requirements.md', '# 変更要件定義書\n\n## 3. 機能\n\n- [追加] 名札は文字の代わりに絵を選ぶ\n')

    RULE = '| C01 | 名札の文字は変えられなくなり、絵を選ぶ | change_requirements.md 5 行 |\n'

    def test_stale_lines_are_listed_and_judged(self):
        self.renamed()
        self.assertIn('まだ探していない', self.go('check', A + B + C)[1])
        code, out = self.go('stale')
        self.assertEqual(code, 1, out)
        self.assertIn('changes.md', out)
        found = self.stale(rules=self.RULE, judged={'R6': '古くなる | 名札の文字を変えられる | 名札の絵を選べる | change_requirements.md 5 行'})
        self.assertIn('R6', found)
        self.go('check')  # 1 回目は、直したあとの行を見せて止まる
        self.assertIn('変更に合わせて直す 1', self.ok('check'))
        self.assertIn('| 6 | 名札の文字を変えられる | 名札の絵を選べる |', self.ok('shown'))
        self.ok('apply')
        self.assertIn('- 名札の絵を選べる\n', self.doc('requirements.md'))
        self.assertIn('- 札の色を選べる\n', self.doc('requirements.md'))
        self.assertFalse((self.tmp / DIR / 'review/stale').exists())

    def test_stale_line_without_judgement(self):
        self.renamed()
        self.stale(rules=self.RULE)
        write(self.tmp, DIR + '/review/stale.md', '| R4 | 合っている | 変わらない |\n')
        code, out = self.go('check', A + B + C)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r'判断の無い行 \d+ 行: .*R6')

    def test_stale_skips_lines_replaced_by_the_change(self):
        self.put(rq=RQ + '\n## 3-2. 表\n| ID | 要件 |\n|---|---|\n| `RQ-FT-SEND-MAIL` | 予約の確定を利用者へメールで知らせる |\n')
        rule = '| C01 | 予約の確定を利用者へ画面で知らせる | change_requirements.md 5 行 |\n'
        write(self.tmp, DIR + '/change_requirements.md', '# 変更要件定義書\n')
        self.assertIn('R14', self.stale(rules=rule))
        write(self.tmp, DIR + '/change_requirements.md', '## 3-2. 表\n\n| 区分 | ID | 要件 |\n|---|---|---|\n| [削除] | `RQ-FT-SEND-MAIL` | 予約の確定を利用者へメールで知らせる |\n')
        self.assertNotIn('R14', self.stale(rules=rule))

    def test_stale_design_is_checked_by_check2(self):
        self.ok('check', A + B + C)
        write(self.tmp, DIR + '/change_detail_design.md', '# 変更設計書\n\n## 6. 保存\n\n- [追加] 保存は 1 件ずつ行う\n')
        self.assertIn('まだ探していない', self.go('check2', fix=F)[1])
        self.stale('stale2', '| C01 | 保存は 1 件ずつ行う | change_detail_design.md 5 行 |\n',
                   {'D13': '古くなる | 保存はまとめて行う | （消す: 1 件ずつの行に置き換わる） | C01'})
        self.assertIn('（行ごと消える）', self.go('check2')[1])
        self.assertIn('変更に合わせて直す 1', self.ok('check2'))
        self.ok('apply')
        self.assertNotIn('まとめて', self.doc('detail_design.md'))
        self.assertIn('札の色の全部を', self.doc('detail_design.md'))

    def test_stale_fix_that_only_adds_words_is_rejected(self):
        self.renamed()
        for old, new, want in (('名札の文字を変えられる', '名札の文字を変えられる。絵も選べる', 1), ('変えられる', '変えられず、絵を選ぶ', 0)):
            (self.tmp / DIR / 'review/stale.md').unlink(missing_ok=True)
            self.stale(rules=self.RULE, judged={'R6': f'古くなる | {old} | {new} | C01'})
            self.go('check', A + B + C)
            code, out = self.go('check')
            self.assertEqual(code, want, out)
            self.assertEqual('書き足しているだけ' in out, want == 1, out)

    def test_fixed_lines_are_shown_once(self):
        self.renamed()
        self.stale(rules=self.RULE, judged={'R6': '古くなる | 名札の文字 | 名札の絵 | C01'})
        code, out = self.go('check', A + B + C)
        self.assertEqual(code, 1, out)
        self.assertIn('R6: - 名札の絵を変えられる', out)
        self.assertNotIn('直したあとの行', self.ok('check'))
        f = self.tmp / DIR / 'review/stale.md'
        f.write_text(f.read_text(encoding='utf-8').replace('名札の絵', '名札の図'), encoding='utf-8')
        self.assertIn('R6: - 名札の図を変えられる', self.go('check')[1])
        self.ok('check')

    def test_parts_deleted_together_need_a_reason_each(self):
        self.put(rq=RQ.replace('- 名札の文字を変えられる', '- 名札は、文字を選べること、色を選べること（赤、青）、位置を動かせること'))
        self.renamed()
        judge = A + B + C + '| R6 | 全部 | 2 | | |\n'
        self.stale(rules=self.RULE, judged={'R6': '古くなる | 文字を選べること、色を選べること（赤、青）、位置を動かせること | 文字の代わりに絵を選べること | C01'})
        out = self.go('check', judge)[1]
        self.assertIn('次の 2 個は、直すと消える部分', out)
        self.assertIn('| R6 | 消してよい | 色を選べること（赤、青） | … |', out)
        self.assertNotIn('| R6 | 消してよい | 文字を選べること', out)  # 書き換えた部分
        with (self.tmp / DIR / 'review/stale.md').open('a', encoding='utf-8') as f:
            f.write('| R6 | 消してよい | 色を選べること（赤、青） | 色は選べなくなる |\n| R6 | 消してよい | 位置を動かせること | … |\n')
        code, out = self.go('check')
        self.assertEqual(code, 1, out)
        self.assertIn('次の 1 個は、直すと消える部分', out)
        f = self.tmp / DIR / 'review/stale.md'
        f.write_text(f.read_text(encoding='utf-8').replace('| 文字の代わりに絵を選べること |', '| 文字の代わりに絵を選べること、位置を動かせること |'), encoding='utf-8')
        self.go('check')  # 直した行をもう 1 回見せて止まる
        self.ok('check')
        self.ok('apply')
        self.assertIn('- 名札は、文字の代わりに絵を選べること、位置を動かせること\n', self.doc('requirements.md'))

    def test_every_listed_line_has_near_rules(self):
        self.put(rq=RQ + '\n## 5. 規模\n\n- 名札を並べる画面は 4 画面ある\n')
        self.renamed()
        self.stale(rules=self.RULE + '| C02 | 画面の名札は棚ごとに並べる | change_requirements.md 5 行 |\n| C03 | ' + '名札の並びは利用者が決める。' * 10 + ' | change_requirements.md 5 行 |\n')
        text = (self.tmp / DIR / 'review/stale/requirements.md').read_text(encoding='utf-8')
        line = re.search(r'4 画面ある\n  比べる決まり: (.*)', text)[1]
        self.assertEqual({'C01', 'C02', 'C03'}, set(re.findall(r'C\d\d', line)))
        self.assertIn('…', line)

    def test_words_are_deleted_in_either_form(self):
        line = '- 名札は文字、色、絵、枠、大きさを変えられる。文字は太くできる。'
        self.put(rq=RQ.replace('- 名札の文字を変えられる', line))
        self.renamed()
        for old, form, want in (('色', '（消す: やめる）', '文字、絵、枠、大きさを'), ('色', '消す（やめる）', '文字、絵、枠、大きさを'),
                                ('文字は太くできる。', '消す: やめる', '大きさを変えられる。'), ('文字は太くできる', '消す（やめる）', '大きさを変えられる。')):
            (self.tmp / DIR / 'review/stale.md').unlink(missing_ok=True)
            self.stale(rules=self.RULE, judged={'R6': f'古くなる | {old} | {form} | C01'})
            self.go('check', A + B + C + '| R6 | 全部 | 2 | | |\n')
            self.ok('check')
            (self.tmp / DIR / 'review/applied.md').unlink(missing_ok=True)
            before = self.doc('requirements.md'), self.doc('detail_design.md')
            self.ok('apply')
            got = self.doc('requirements.md').split('\n')[5]
            self.assertIn(want, got)
            self.assertNotRegex(got, '消す|、、|。。')
            self.put(*before)
        self.stale(rules=self.RULE, judged={'R6': '古くなる | 色 | （消す） | C01'})
        self.assertIn('消す理由を書く', self.go('check')[1])
        # 書き分けの見直しでも、指示の文字を要件に書かない
        (self.tmp / DIR / 'change_requirements.md').unlink()
        self.put(RQ, DS)
        self.ok('check', A + B + '| R5 | 保存は `save.tmp` へ書いてから置き換えるので、途中で止まっても元の内容が残る | 1 | 消す（画面に出ない） | 足す: 6. 保存: 保存は `save.tmp` へ書いてから置き換えるので、途中で止まっても元の内容が残る |\n')
        self.assertNotIn('消す（', (self.tmp / DIR / 'review/tidy.json').read_text(encoding='utf-8'))

    def test_code_marks_are_not_left_behind(self):
        self.put(rq=RQ.replace('- 名札の文字を変えられる', '- 名札は `text` と `color` を持つ'))
        self.renamed()
        self.stale(rules=self.RULE, judged={'R6': '古くなる | `text` と | `icon` と | C01'})
        judge = A + B + C + '| R6 | 全部 | 2 | | |\n'
        self.go('check', judge)
        self.ok('check')
        self.ok('apply')
        self.assertIn('- 名札は `icon` と `color` を持つ\n', self.doc('requirements.md'))

    def test_stale_fix_needs_words_reason_and_no_overlap(self):
        self.renamed()
        for row, line, word in (('名札の字 | 名札の絵 | C01', 'R6', '原文に無い'), ('名札の文字 | 名札の絵 | 変わるため', 'R6', '根拠'),
                                ('札の色 | 札の絵 | C01', 'R3', 'level.md でも同じ言葉を直している')):
            (self.tmp / DIR / 'review/stale.md').unlink(missing_ok=True)
            self.stale(rules=self.RULE, judged={line: f'古くなる | {row}'})
            code, out = self.go('check', A + B + C)
            self.assertEqual(code, 1, out)
            self.assertIn(word, out)

    def test_no_canonical_documents(self):
        (self.tmp / 'docs/detail_design.md').unlink()
        self.assertIn('正本が無い', self.go('parts')[1])


if __name__ == '__main__':
    unittest.main()
