"""要件を変えない設計だけの変更（spec-review.md の 4）と、同じ ID の置き換え（id-definitions.md「変更管理ルール」）を、各チェッカーが読めること"""

import shutil
import subprocess
import unittest

from helpers import REPO, TempDirMixin, run_script, write

DIR = '.history/20260601-change-message'
FN, RQ = 'DS-FN-GET-HELLO-MESSAGE-FT-GET-HELLO-MESSAGE', 'RQ-FT-GET-HELLO-MESSAGE'


class ValueChangeTest(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / 'project'
        shutil.copytree(REPO / 'evals/isdd-build/fixtures/change-flow', self.root)
        shutil.rmtree(self.root / '.history')
        write(self.root, 'docs/active_change', DIR + '/\n')
        write(self.root, DIR + '/change_detail_design.md', f'''
            # 変更詳細設計書

            ## 5. クラス設計

            | DS-ID | メソッド | 責務 | 区分 |
            |---|---|---|---|
            | `{FN}` | HelloWorldPrinter.get_hello_message | "Hello, World!" を返す | [削除] 文言を変えるため |
            | `{FN}` | HelloWorldPrinter.get_hello_message | "こんにちは" を返す | [追加] |

            ## 11. 要件と設計の対応表

            | DS-ID | 対応要件ID | 区分 |
            |---|---|---|
            | `{FN}` | `{RQ}` | 変更なし（既存） |
            ''')

    def passes(self, name, *args):
        code, out = run_script(name, list(args), cwd=self.root)
        self.assertEqual(code, 0, out)
        return out

    def check(self, first):
        self.passes('rq_ds_link_checker.py', f'{DIR}/{first}', f'{DIR}/change_detail_design.md', '--base', 'docs/requirements.md')
        out = self.passes('trace_map_checker.py', 'docs/detail_design.md', 'docs/trace_map.md', 'src', '--active-change',
                          'docs/active_change', '--granularity', 'function', '--strict')
        self.assertIn('削除する設計 ID 0 件', out)
        subprocess.run('git init -q -b main . && git add -A docs/requirements.md docs/detail_design.md docs/trace_map.md src && '
                       'git -c user.name=t -c user.email=t@example.com commit -qm a && git checkout -qb work', shell=True, cwd=self.root, check=True)
        self.passes('parallel_change_checker.py', 'check', '--target', 'main')

    def test_checkers_run_without_change_requirements(self):
        write(self.root, DIR + '/value_change.md', f'''
            # 設計だけの変更の記録

            | 番号 | 変わるもの | 今 | 変えたあと | できることと約束が変わらない理由 | 関わる既存の要件ID |
            |---|---|---|---|---|---|
            | 1 | あいさつの文言 | Hello | こんにちは | 1 行を表示することは同じ | `{RQ}` |
            ''')
        self.check('value_change.md')
        out = run_script('acceptance_checker.py', ['docs/requirements.md', 'docs/detail_design.md', 'docs/trace_map.md', '--junit',
                                                   'e2e/results/*.xml', '--active-change', 'docs/active_change'], cwd=self.root)[1]
        self.assertIn('進行中の変更: ' + DIR, out)
        self.assertNotIn('Traceback', out)

    def test_same_id_is_replaced(self):
        write(self.root, DIR + '/change_requirements.md', f'''
            # 変更要件定義書

            | 要件ID | 要件 | 対応業務課題ID | 区分 |
            |---|---|---|---|
            | `{RQ}` | 英語のあいさつを返す | `RQ-BK-X` | [削除] |
            | `{RQ}` | 日本語のあいさつを返す | `RQ-BK-X` | [追加] |
            ''')
        text = (self.root / 'docs/requirements.md').read_text(encoding='utf-8')
        (self.root / 'docs/requirements.md').write_text(text + '\n| `RQ-BK-X` | 課題 |\n', encoding='utf-8')
        self.check('change_requirements.md')


if __name__ == '__main__':
    unittest.main()
