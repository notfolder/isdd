"""spec_review.py の単体テスト（spec-review.md）"""

import json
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
        while code and self.read():
            code, out = self.go(command)
        self.assertEqual(code, 0, out)
        return out

    def read(self, answers=None):
        """別のエージェントの代わりに、書き出された組に答える。answers は {組の中の言葉: 理由}（その組だけ差し戻す）。読んだファイルの中身を返す"""
        books = []
        for f in sorted((self.tmp / DIR / 'review/reread').glob('??.md')):
            text = f.read_text(encoding='utf-8')
            line = ''
            for pair in text.split('\n## ')[1:]:
                why = [w for k, w in (answers or {}).items() if k in pair]
                line += f'| {pair[:3]} | {"差し戻す | " + why[0] if why else "通す | "} |\n'
            f.with_name(f.stem + '.result.md').write_text(line, encoding='utf-8')
            books.append(text)
        return books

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
        (self.tmp / DIR / 'review/level.md').write_text(A + B, encoding='utf-8')
        code, out = check(change + record)  # C の行の判断が無い
        self.assertEqual(code, 1, out)
        self.assertIn('見直しに直すものがある', out)
        (self.tmp / DIR / 'review/level.md').write_text(A + B + C, encoding='utf-8')
        code, out = check(change + record)  # 直した行を、別のエージェントがまだ読んでいない
        self.assertEqual(code, 1, out)
        self.assertIn('別のエージェントがまだ読んでいない', out)
        self.read()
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

    def test_kept_mechanism_needs_a_reason(self):
        """作り方の言葉と、技術選定で選んだ製品の名前を段 2 で残すなら、言葉ごとに、できること・約束・境目のどれが変わるかを書く。用語集の語、前提の節の名前、テストのシナリオは除く"""
        ds = DS.replace('## 4. ', '## 1. 選定\n| 保管先 | Redis |\n| 画面 | Next.js |\n\n## 4. ')
        level = A.replace('D4', 'D8') + B + C
        cases = (('結果はキャッシュから返す', 'キャッシュ'), ('途中の状態は Redis に置く', 'Redis'))
        for line, word in cases:
            self.put(RQ.replace('名札の文字を変えられる', line), ds)
            code, out = self.go('check', level)
            self.assertEqual(code, 1, line)
            self.assertIn(f'R6: 判断の無い手掛かり: {word}', out)
            for reason in ('約束なので残す', f'{word}: 変えると遅れる', f'約束: {word}を使う', f'{word}: 約束:'):
                code, out = self.go('check', level + f'| R6 | 全部 | 2 | | {reason} |\n')
                self.assertEqual(code, 1, reason)
                self.assertIn(f'R6: 作り方かもしれない言葉「{word}」を残す理由が無い', out)
            for reason in (f'{word}: できること: 利用者が消せる', f'3 件: 境目。{word}・画面: 約束: 古い結果が見える'):
                self.ok('check', level + f'| R6 | 全部 | 2 | | {reason} |\n')
        for rq in (RQ.replace('名札の文字を変えられる', '画面は Next.js で作る').replace('## 3. 機能', '## 1. 技術制約\n- Next.js を使う\n\n## 3. 機能'),
                   RQ.replace('名札の文字を変えられる', 'プロキシにサインインする') + '| 用語 | 意味 |\n|---|---|\n| 社内プロキシ | 入口 |\n'):
            self.put(rq, ds)
            self.assertNotIn('Next.js', self.go('check', level)[1])
            self.assertNotIn('プロキシ', self.go('check', level)[1])
        self.put(RQ.replace('## 8.', '## 7. テスト用利用シナリオ\n- キャッシュを消して 2 回開く\n\n## 8.'), ds)
        self.ok('check', level + '| R9 | 全部 | 2 | | |\n')

    def test_a_sentence_is_rewritten_as_a_whole(self):
        """1 つの文の 2 か所を別々に直さない。設計に書くという断りや、崩れた括弧を要件に残さない"""
        line = '版を固定する（本体 4.1.4、画面 0.12.5。始めるときに確かめる）'
        self.put(RQ.replace('名札の文字を変えられる', line), DS + '- 本体は 4.1.4\n- 画面は 0.12.5\n')
        two = '| R6 | 本体 4.1.4 | 4 | 本体の版 | D14 |\n| R6 | 画面 0.12.5 | 4 | 画面の版 | D15 |\n'
        one = '| R6 | 本体 4.1.4、画面 0.12.5。 | 1 | （消す: 固定することは変わらない） | D14、D15 |\n'
        for level, word in ((two, 'R6: 1 つの文の中を 2 か所で直している'),
                            (one.replace('（消す: 固定することは変わらない）', '版は設計に書く。'), '断りを書かない'),
                            (one.replace('（消す: 固定することは変わらない）', '（固定する版）。'), '「（（」が残り'),
                            (one.replace('D14、D15', 'D14'), '消える言葉: 画面')):
            code, out = self.go('check', A + B + C + level)
            self.assertEqual(code, 1, level)
            self.assertIn(word, out)
        self.ok('check', A + B + C + one)
        self.assertIn('docs/detail_design.md 14、15 行', self.ok('shown'))
        self.ok('copies')
        self.ok('check2', fix=F)
        self.ok('apply')
        self.assertIn('- 版を固定する（始めるときに確かめる）\n', self.doc('requirements.md'))

    def test_too_much_is_not_deleted(self):
        """表の欄を空にする直しと、確かめ方の文を消す直しは合格しない"""
        table = '| ID | 内容 | 無いと何が困るか |\n|---|---|---|\n| X | 保存は画面から始める。止めて開き直して確かめる | 書いた内容が消える |'
        self.put(RQ.replace('- 名札の文字を変えられる', '\n' + table), DS)
        move = '| R9 | {} | 1 | （消す: 違いが見えない） | 足す: 6. 保存: {} |\n'
        for old, word in (('止めて開き直して確かめる', '確かめ方の文が要件から消える'), ('書いた内容が消える', '表の欄が空になる（元の欄: 書いた内容が消える）')):
            code, out = self.go('check', A + B + C + move.format(old, old))
            self.assertEqual(code, 1, old)
            self.assertIn(f'R9: {word}', out)
        self.ok('check', A + B + C + move.format('保存は画面から始める。', '保存は画面から始める'))

    def test_another_agent_reads_every_rewritten_line(self):
        """直した行は、別のエージェントが読むまで合格せず、正本に書く直しも残らない。見直した側の理由は見せない。答えの無い組はもう一度並べ、文を直したら読み直させる"""
        level = A.replace('D4', '足す（写しだけ: 見せない理由）: 種類と値: 札の色は赤・白・黄の 3 色') + B + C
        code, out = self.go('check', level)
        self.assertEqual(code, 1, out)
        self.assertIn('2 行を、別のエージェントがまだ読んでいない', out)
        self.assertIn('reread/01.md', out)
        self.assertFalse((self.tmp / DIR / 'review/tidy.json').exists())
        book = self.tmp / DIR / 'review/reread/01.md'
        text = book.read_text(encoding='utf-8')
        self.assertIn('直す前:\n- 札の色は赤・白・黄の 3 色から選べる\n\n直したあと:\n- 札の色を選べる\n\n設計書へ移した文:\n- 札の色は赤・白・黄の 3 色\n', text)
        self.assertNotIn('見せない理由', text)
        self.assertNotIn('言葉は 2 つまで', text)
        book.with_name('01.result.md').write_text('| K01 | 通す | |\n| K02 | 差し戻す | |\n', encoding='utf-8')  # 理由の無い差し戻しは、答えとみなさない
        self.assertIn('1 行を、別のエージェントがまだ読んでいない', self.go('check')[1])
        self.ok('check')
        self.assertTrue((self.tmp / DIR / 'review/tidy.json').exists())
        self.assertIn('1 行を、別のエージェントがまだ読んでいない', self.go('check', level.replace('札の色を選べる', '札は色を選べる'))[1])
        self.assertFalse((self.tmp / DIR / 'review/tidy.json').exists())
        (self.tmp / DIR / 'review/reread.json').unlink()
        self.ok('check', B + '| R3 | 全部 | 2 | | 3 色: 選べる範囲 |\n| R5 | 全部 | 2 | | |\n')  # 直した行が無ければ、読ませない

    def test_a_line_refused_twice_is_put_back(self):
        """差し戻された行は理由を出す。2 回差し戻された要件の行は、設計に書き足す文も含めて元に戻し、応答の表に出す"""
        self.go('check', A + B + C)
        self.read({'保存の途中で': '何が残るか分からない'})
        code, out = self.go('check')
        self.assertEqual(code, 1, out)
        self.assertIn('R5: 別のエージェントが差し戻した: 何が残るか分からない', out)
        self.assertEqual(self.go('check')[0], 1)  # 直さずに実行し直しても、回数は増えない
        self.assertIn('まだ読んでいない', self.go('check', A + B + C.replace('保存の途中で止まっても', '途中で止まっても'))[1])
        self.read({'途中で止まっても元の内容が残る\n\n設計': 'まだ分からない'})
        self.ok('check')
        out = self.ok('shown')
        self.assertIn('| 5 | まだ分からない |', out)
        self.assertNotIn('save.tmp', out)
        self.ok('copies')
        self.ok('check2', fix=F)
        self.ok('apply')
        self.assertIn('- 保存は `save.tmp` へ書いてから', self.doc('requirements.md'))
        self.assertNotIn('save.tmp', self.doc('detail_design.md'))

    def list_only(self, value='一覧だけ'):
        write(self.tmp, 'docs/isdd_settings.md', '# 設定\n\n## 設定値\n\n| 設定名 | 値 | 理由 | 決めた日 |\n|---|---|---|---|\n'
              f'| `review.fix` | `{value}` | 小さいモデル | 2026-12-30 |\n')

    def test_list_only_changes_nothing_until_chosen(self):
        """「一覧だけ」では、選んだ番号を記録するまで設計に進めない。選ばなければ、反映しても 2 つの正本は 1 文字も変わらない"""
        self.list_only()
        self.ok('check', A + B + C)
        out = self.ok('shown')
        self.assertIn('| 案1 | 3 | 札の色は赤・白・黄の 3 色から選べる | 札の色を選べる | docs/detail_design.md 4 行 |', out)
        self.assertIn('| 案2 | 5 |', out)
        self.assertNotIn('設計へ移す値', out)
        self.assertIn('写しは直さない', self.ok('copies'))
        code, out = self.go('check2')
        self.assertEqual(code, 1, out)
        self.assertIn('直しの案を選んでいない', out)
        self.ok('apply')
        self.assertEqual((self.doc('requirements.md'), self.doc('detail_design.md')), (RQ, DS))
        (self.tmp / DIR / 'review/applied.md').unlink()
        self.assertEqual(self.choose('無し')[0], 0)
        self.ok('check2')
        self.ok('apply')
        self.assertEqual((self.doc('requirements.md'), self.doc('detail_design.md')), (RQ, DS))

    def choose(self, *numbers):
        return run_script('spec_review.py', ['choose', DIR, *numbers], cwd=self.tmp)

    def test_list_only_changes_the_chosen_lines(self):
        """選んだ番号の行だけを直し、設計への書き足しと残った写しの報告も、その行の分だけにする。番号は、案を直しても動かない"""
        self.list_only()
        self.ok('check', A + B + C)
        self.ok('shown')
        for wrong in (['3'], ['0'], ['札の色'], []):
            code, out = self.choose(*wrong) if wrong else self.choose('、')
            self.assertEqual(code, 1, out)
            self.assertIn('使える番号: 1、2', out)
        self.ok('check', '| R3 | 全部 | 2 | | 3 色: 選べる範囲の境目 |\n' + B + C)  # 案1 を取り下げても、案2 は案2 のまま
        self.assertIn('| 案2 | 5 |', self.ok('shown'))
        self.assertEqual(self.choose('1')[0], 1)
        code, out = self.choose('案2')
        self.assertEqual(code, 0, out)
        self.ok('check', A + B + C)
        self.assertIn('直すと選ばれた案: 案2', self.ok('shown'))
        self.ok('check2')
        self.ok('apply')
        self.assertEqual(self.doc('requirements.md'), RQ.replace('保存は `save.tmp` へ書いてから置き換えるので、途中で止まっても', '保存の途中で止まっても'))
        self.assertIn('save.tmp', self.doc('detail_design.md'))
        self.assertIn('値の写し: 0 行', self.ok('remain'))

    def test_list_only_leaves_copies_of_the_chosen_value(self):
        self.list_only()
        self.ok('check', A + B + C)
        self.ok('shown')
        self.assertEqual(self.choose('全部')[0], 0)
        self.ok('check2')
        self.ok('apply')
        self.assertIn('- 札の色を選べる\n', self.doc('requirements.md'))
        self.assertIn('| ColorCheck | 札の色 3 色（赤・白・黄）を確かめる検査 |', self.doc('detail_design.md'))
        self.assertIn('値の写し: 2 行', self.ok('remain'))

    def test_list_only_does_not_offer_a_line_refused_twice(self):
        self.list_only()
        self.go('check', A + B + C)
        self.read({'保存の途中で': '分からない'})
        self.go('check', A + B + C.replace('保存の途中で', '途中で'))
        self.read({'途中で止まっても元の内容が残る\n\n設計': 'まだ分からない'})
        self.ok('check')
        out = self.ok('shown')
        self.assertIn('案1', out)
        self.assertNotIn('案2', out)

    def test_list_only_heading_and_wrong_value(self):
        self.list_only()
        write(self.tmp, DIR + '/value_change.md', '# 設計だけの変更の記録\n')
        out = self.ok('check', A + B + C)
        self.assertIn('### 元の文書の直しの案', out)
        self.assertNotIn('### 設計へ移したもの', out)
        self.list_only('見るだけ')
        code, out = self.go('check')
        self.assertEqual(code, 1, out)
        self.assertIn('設定値 review.fix に誤りがある', out)
        self.list_only('直す')
        self.assertIn('番号で選ばない', self.choose('1')[1])

    def test_a_copy_left_as_it_is_is_read_too(self):
        """「このまま」と残した設計の行も読ませる。理由を書き直しても差し戻されたら、残った写しとして報告する"""
        self.ok('check', A + B + C)
        self.ok('copies')
        fix = '| D9 | このまま | 別の物: 検査 |\n| D10 | このまま | テストの期待する値 |\n'
        self.go('check2', A + B + C.replace('保存の途中で', '途中で'), fix)  # 要件の行も読み直しになったときは、別のファイルに分ける
        kinds = [('要件定義書の文を直した人' in x, '設計書の行を見直した人' in x, 'ColorCheck' in x) for x in self.read({'ない組': ''})]
        self.assertEqual(kinds, [(True, False, False), (False, True, True)])
        (self.tmp / DIR / 'review/reread.json').unlink()
        self.ok('check', A + B + C)
        self.assertEqual(self.go('check2', fix=fix)[0], 1)
        text = self.read({'ColorCheck': '色を写しているだけ'})[0]
        self.assertIn('値を決めている行:\n- - 札の色は赤・白・黄の 3 色。既定は赤\n', text)
        self.assertNotIn('別の物: 検査', text)
        code, out = self.go('check2')
        self.assertEqual(code, 1, out)
        self.assertIn('D9: 「このまま」を、別のエージェントが差し戻した: 色を写しているだけ', out)
        self.assertNotIn('D10', out)
        self.go('check2', fix=fix.replace('検査', '検査の道具'))
        self.read({'ColorCheck': 'やはり写し'})
        self.ok('check2')
        self.ok('apply')
        self.assertIn('値の写し: 1 行', self.ok('remain'))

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

    def test_same_count_in_another_counter(self):
        """同じ数を別の数え方（3 件と 3 本）で書いた所があれば、消えたことにしない。違う数と、長さや時間の値は消えたとみなす"""
        level = A.replace('D4', '足す（写しだけ: 検査の説明）: 種類と値: {}') + B + C
        self.put(RQ.replace('札の色は赤・白・黄の 3 色', '札は 3 件の中'), DS)
        level = level.replace('札の色は赤・白・黄の 3 色から選べる', '札は 3 件の中から選べる')
        self.ok('check', level.format('札は 3 本で、中から選べる'))
        for home in ('札は 13 本で、中から選べる', '札は 3 秒で、中から選べる'):
            code, out = self.go('check', level.format(home))
            self.assertEqual(code, 1, out)
            self.assertIn('消える言葉: 3件', out)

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

    SAME = RQ.replace('\n## 8.', '''
**札を送る**
- 友だちに送る札に、定型の言葉から 2 つまで選んで付けられる。送るのは一度に 5 枚まで

**札を飾る**
- 自分の棚に飾る札に、定型の言葉から 2 つまで選んで付けられる。飾った札は消せる

**札を捨てる**
- 自分の棚に飾る札を、まとめて捨てられる。捨てた札は戻せない

## 8.''')
    PAIRS = '| R9・R12 | 無し | 別 | 送る操作と飾る操作 |\n| R12・R15 | 無し | 別 | 飾る操作と捨てる操作 |\n'
    TIE = '''| R12・R15 | 無し | 別 | 飾る操作と捨てる操作 |

## 同じ操作: RQ-FT-PICK-WORDS: 言葉の選び方
共通: 定型の言葉から 2 つまで選んで付けられる
R9: - 友だちに送る札に、「言葉の選び方」のとおりに言葉を付けられる。送るのは一度に 5 枚まで
R12: - 自分の棚に飾る札に、「言葉の選び方」のとおりに言葉を付けられる。飾った札は消せる
'''
    ROWS = '''| `RQ-FT-PICK-WORDS` [追加] | 言葉の選び方 | 定型の言葉から 2 つまで選んで付けられる |
- [削除] 友だちに送る札に、定型の言葉から 2 つまで選んで付けられる。送るのは一度に 5 枚まで
- [追加] 友だちに送る札に、「言葉の選び方」のとおりに言葉を付けられる。送るのは一度に 5 枚まで
- [削除] 自分の棚に飾る札に、定型の言葉から 2 つまで選んで付けられる。飾った札は消せる
- [追加] 自分の棚に飾る札に、「言葉の選び方」のとおりに言葉を付けられる。飾った札は消せる
'''

    def same(self, decided, rows=None):
        self.put(rq=self.SAME)
        write(self.tmp, DIR + '/review/same_decided.md', decided)
        if rows is not None:
            write(self.tmp, DIR + '/change_requirements.md', rows)
        return A + B + C + '| R9 | 全部 | 2 | | |\n| R12 | 全部 | 2 | | |\n| R15 | 全部 | 2 | | |\n'

    def test_same_pairs_need_a_decision(self):
        """別々の機能の似た行を組にして出し、全部の組に「別」か「同じ操作」の判断があるまで check に合格しない。「別」には理由が要る"""
        level = self.same('')
        self.assertIn('組の判断が無い', self.go('check', level)[1])
        self.ok('same')
        text = (self.tmp / DIR / 'review/same/01.md').read_text(encoding='utf-8')
        self.assertIn('## R9・R12\nR9（札を送る）: - 友だちに送る札に', text)
        self.assertIn('判断の無い組: ', self.go('same')[1])
        self.same('| R9・R12 | 無し | 別 | |\n| R12・R15 | | 別 | 違う操作 |\n')
        out = self.go('same')[1]
        for pair in ('R9・R12', 'R12・R15'):
            self.assertIn(pair + ': 両方の行にある操作（無ければ「無し」）か、「別」とした理由が無い', out)
        self.same(self.PAIRS)
        self.assertIn('判断がそろった', self.ok('same'))
        self.ok('check', level)

    def test_a_shared_operation_judged_apart_needs_a_screen_row(self):
        """両方にある操作を書いて「別」にした組には、似た画面の行を出し、画面の行の番号を理由に求める。画面の章が無ければ求めない"""
        apart = self.PAIRS.replace('| R9・R12 | 無し |', '| R9・R12 | 言葉を選ぶ |')
        self.same(apart)
        self.ok('same')
        self.assertIn('判断がそろった', self.ok('same'))
        doc = self.SAME.replace('## 8.', '## 4. データ\n### 4-5. 画面一覧\n#### 言葉を選ぶ画面\n- 入力項目: 札に付ける定型の言葉を 2 つまで選ぶ\n\n## 8.')
        at = doc.split('\n').index('- 入力項目: 札に付ける定型の言葉を 2 つまで選ぶ') + 1
        self.put(rq=doc)
        out = self.go('same')[1]
        self.assertIn('R9・R12: 両方に「言葉を選ぶ」があるのに「別」', out)
        self.assertIn(f'画面の R{at}（言葉を選ぶ画面）: - 入力項目', out)
        self.assertNotIn('R12・R15: 両方に', out)
        write(self.tmp, DIR + '/review/same_decided.md', apart.replace('送る操作と飾る操作', f'画面が違う（R{at}）'))
        self.assertIn('判断がそろった', self.ok('same'))

    def test_common_text_of_an_existing_requirement_is_copied(self):
        """もうある要件を共通の要件に使うときは、「共通:」の文がその要件にあることを確かめる"""
        rule = '| `RQ-FT-PICK-WORDS` | 言葉の選び方 | 定型の言葉から 2 つまで選んで付けられる。同じ言葉は 1 回だけ |\n'
        tie = self.TIE + 'R19: ' + rule
        level = self.same(tie, self.ROWS.split('\n', 1)[1]) + '| R19 | 全部 | 2 | | 2 つまで: 境目 |\n'
        self.put(rq=self.SAME.replace('\n## 8.', '\n| ID | 名前 | 決まり |\n|---|---|---|\n' + rule + '\n## 8.'))
        self.assertIn('まだ読んでいない', self.go('check', level)[1])
        write(self.tmp, DIR + '/review/same_decided.md', tie.replace('付けられる\nR9', '付けられる。毎日選び直せる\nR9'))
        self.assertIn('もうある要件 RQ-FT-PICK-WORDS に無い: 毎日選び直せる', self.go('check')[1])

    def test_a_row_of_the_list_and_its_own_explanation_are_not_a_pair(self):
        """機能一覧の行と、その機能の説明は組にしない"""
        self.put(rq=self.SAME.replace('\n**札を送る**', '\n| ID | 機能 | 内容 |\n|---|---|---|\n| `RQ-FT-SEND` | 札を送る | 友だちに送る札に、定型の言葉から 2 つまで選んで付けられる |\n\n**札を送る**'))
        self.go('same')
        self.assertNotIn('## R10・R13\n', (self.tmp / DIR / 'review/same/01.md').read_text(encoding='utf-8'))
        self.assertIn('RQ-FT-SEND', (self.tmp / DIR / 'review/same/01.md').read_text(encoding='utf-8'))

    def test_same_operation_becomes_one_requirement(self):
        """同じ操作は、変更要件定義書に [削除] と [追加] で書き、別のエージェントが読んでから 1 件にまとめる。反映は 1 回だけ"""
        level = self.same(self.TIE)
        out = self.go('check', level)[1]
        self.assertIn('共通の要件が変更要件定義書に無い', out)
        self.assertIn('- [削除] 友だちに送る札に', out)
        self.same(self.TIE, self.ROWS)
        self.assertIn('まだ読んでいない', self.go('check')[1])
        books = self.read()
        self.assertEqual(len(books), 2)  # 値を移した行と、まとめた行は、読み方が違う
        self.assertIn('共通の要件:\n言葉の選び方: 定型の言葉から 2 つまで', books[1])
        self.ok('check')
        out = self.ok('shown')
        self.assertIn('1 つにまとめたもの', out)
        self.assertIn('| 言葉の選び方: 定型の言葉から 2 つまで選んで付けられる | 9 | - 友だちに送る札に、「言葉の選び方」', out)
        self.ok('copies')
        self.ok('check2', fix=F)
        self.put(rq=self.doc('requirements.md').replace('自分の棚に飾る札に、定型の言葉から 2 つまで選んで付けられる', '自分の棚に飾る札に、「言葉の選び方」のとおりに言葉を付けられる'))  # 実装後レビューが先に手で反映した行
        self.assertNotIn('反映できなかった直し', self.ok('apply'))
        self.assertEqual(self.doc('requirements.md').count('「言葉の選び方」のとおりに'), 2)

    def test_merging_keeps_the_rules(self):
        """まとめて消える数、共通の要件の名前が無い行、設計へ移したはずの値が残る行は合格しない"""
        for old, new, word in (('一度に 5 枚まで', '毎日', 'まとめると消える言葉: 5枚'), ('「言葉の選び方」のとおりに言葉を付けられる。送る', '言葉を付けられる。送る', '共通の要件の名前「言葉の選び方」が無い'),
                               ('R9: - ', 'R9: ', '箇条書きか表の行の形'), ('から 2 つまで', 'から', 'まとめると消える言葉: 2、2 つまで')):
            level = self.same(self.TIE.replace(old, new), self.ROWS)
            self.assertIn(word, self.go('check', level)[1])
        level = self.same(self.TIE.replace('。送るのは', '。12 語から選ぶ。送るのは'), self.ROWS)
        self.put(rq=self.SAME.replace('。送るのは', '。12 語から選ぶ。送るのは'))
        self.assertIn('設計へ移すと決めた値「12語」', self.go('check', level.replace('| R9 | 全部 | 2 | | |', '| R9 | 12 語から選ぶ | 4 | 言葉から選ぶ | 足す: 種類と値: 言葉は 12 語 |\n| R9 | 定型の言葉から 2 つまで選んで付けられる | 2 | | |\n| R9 | 送るのは一度に 5 枚まで | 2 | | |'))[1])

    def test_a_merge_refused_twice_is_given_up(self):
        """まとめた行が 2 回差し戻されたら、組の全部の行を元の文のままにし、変更要件定義書の行も消させる"""
        self.go('check', self.same(self.TIE, self.ROWS))
        self.read({'友だちに送る': '順番が消えた'})
        self.assertIn('R9: まとめた行を、別のエージェントが差し戻した', self.go('check')[1])
        self.same(self.TIE.replace('R9: - 友だちに送る札に、', 'R9: - 友だちに送る札には、'), self.ROWS.replace('[追加] 友だちに送る札に、', '[追加] 友だちに送る札には、'))
        self.go('check')
        self.read({'友だちに送る': 'まだ消えている'})
        self.assertIn('まとめるのをやめた', self.go('check')[1])
        self.same(self.TIE, '# 変更要件定義書\n')
        self.ok('check')
        self.ok('apply')
        self.assertIn('- 自分の棚に飾る札に、定型の言葉から 2 つまで', self.doc('requirements.md'))

    def test_list_only_offers_a_merge(self):
        """「一覧だけ」では、まとめる案も番号で選ばせ、選ばれたときだけ変更要件定義書に書かせる"""
        self.list_only()
        level = self.same(self.TIE, '# 変更要件定義書\n')
        self.ok('check', level)
        self.assertIn('| 案3 | 9、12 | 同じ操作が 2 か所にある | 共通の要件「言葉の選び方」1 件にまとめる', self.ok('shown'))
        code, out = self.choose('3')
        self.assertIn('RQ-FT-PICK-WORDS の [追加] の行を', out)
        self.assertEqual(code, 1, out)
        self.same(self.TIE, self.ROWS)
        self.ok('check2')
        self.ok('apply')
        self.assertEqual(self.doc('requirements.md'), self.SAME.replace('定型の言葉から 2 つまで選んで付けられる', '「言葉の選び方」のとおりに言葉を付けられる'))

    def test_value_change_only_tells_what_can_be_merged(self):
        """設計だけの変更では、まとめられる組を知らせるだけで、正本を変えない"""
        write(self.tmp, DIR + '/value_change.md', '# 設計だけの変更の記録\n')
        out = self.ok('check', self.same(self.TIE).replace(A, '| R3 | 全部 | 2 | | 3 色: 境目 |\n').replace(C, '| R5 | 全部 | 2 | | |\n'))
        self.assertIn('まだまとめていない。次に要件を変えるときにまとめる', out)
        self.assertIn('| 言葉の選び方: ', out)
        self.ok('apply')
        self.assertEqual(self.doc('requirements.md'), self.SAME)

    def test_near_reads_escaped_marks_and_only_requirements(self):
        """\\[追加\\] と書かれた行も読み、決め事の表やテストの手順とは比べず、似た要件を 10 件まで出す"""
        many = ''.join(f'| `RQ-FT-MAIL-{i}` | 予約の{w}を利用者へメールで知らせる |\n' for i, w in enumerate('確定 変更 延長 開始 終了 遅刻 満席 移動 休業 順番 返金 請求'.split()))
        rest = ''.join(f'| `RQ-FT-ROOM-{i}` | {w}の色と形を選べる |\n' for i, w in enumerate('机 椅子 棚 床 壁 窓 扉 灯り 絨毯 暖炉 額縁 花瓶 時計 寝台 天井 階段 食器 鏡 本 箱 皿 杯 布 紙 筆 傘 靴 帽子 鞄 上着'.split()))
        self.put(rq=RQ + '\n## 3-2. 表\n| ID | 要件 |\n|---|---|\n' + many + rest + '\n## 7. シナリオ\n| `RQ-TS-MAIL` | 予約の取消を利用者へメールで知らせる |\n')
        write(self.tmp, DIR + '/change_requirements.md', '| \\[追加\\] | `RQ-FT-NOTICE` | 予約の取消を利用者へメールで知らせる |\n')
        self.assertIn('足す行 1 件', self.ok('near'))
        text = (self.tmp / DIR / 'review/near.md').read_text(encoding='utf-8')
        self.assertEqual(text.count('似た行 R'), 10)
        self.assertNotIn('RQ-TS-MAIL', text)
        self.assertIn('RQ-FT-NOTICE: 判断が無い', self.go('near-check')[1])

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

    def test_words_are_deleted_in_either_form(self):
        rq = RQ.replace('- 名札の文字を変えられる', '- 名札は文字、`save.lock` の確かめ、絵、枠を変えられる')
        judge = A + B + C + '| R6 | `save.lock` の確かめ | 1 | {} | 足す: 6. 保存: `save.lock` を確かめる |\n| R6 | 全部 | 2 | | |\n'
        for form in ('（消す: 画面に出ない）', '消す（画面に出ない）', '消す: 画面に出ない'):
            self.put(rq, DS)
            self.ok('check', judge.format(form))
            self.ok('apply')
            self.assertIn('- 名札は文字、絵、枠を変えられる\n', self.doc('requirements.md'))
            self.assertNotIn('消す', self.doc('requirements.md') + self.doc('detail_design.md'))
            (self.tmp / DIR / 'review/applied.md').unlink(missing_ok=True)
        self.put(rq, DS)
        for form in ('（消す）', '消す'):
            self.assertEqual(self.go('check', judge.format(form))[0], 1)

    def test_code_marks_are_not_left_behind(self):
        self.put(RQ.replace('- 名札の文字を変えられる', '- 名札は `save.lock` を見て、文字を変えられる'), DS)
        self.ok('check', A + B + C + '| R6 | `save.lock` を見て | 1 | 使われていなければ | 足す: 6. 保存: `save.lock` を見る |\n')
        self.ok('apply')
        self.assertIn('- 名札は 使われていなければ、文字を変えられる\n', self.doc('requirements.md'))

    def test_no_canonical_documents(self):
        (self.tmp / 'docs/detail_design.md').unlink()
        self.assertIn('正本が無い', self.go('parts')[1])


if __name__ == '__main__':
    unittest.main()
