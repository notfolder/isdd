"""ops_report.py（運用の報告のひな形と、形の確かめ）のテスト。規則は skills/isdd-operations/SKILL.md の「記録と最終報告」"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'shared' / 'scripts' / 'ops_report.py'


def run(*args):
    done = subprocess.run([sys.executable, str(SCRIPT)] + list(args), capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def filled(text, runbook=False):
    out = []
    for line in text.splitlines():
        if line.startswith('（ここに書く'):
            out.append('作っていない' if (line.startswith('（ここに書く: 作った手順書') and not runbook) else
                       '[runbook-staging-1.xlsx](/tmp/x/runbook-staging-1.xlsx)' if line.startswith('（ここに書く: 作った手順書') else '中身')
        elif line.startswith('|---') and len(out) and out[-1].startswith('| '):
            out.append(line)
            out.append('|' + ' a |' * (line.count('|') - 1))
        elif line.startswith('- ') and not runbook:
            continue
        else:
            out.append(line)
    return '\n'.join(out) + '\n'


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / '.history' / '20261213-ops-x'
        code, self.init_out = run('init', '--dir', str(self.dir))
        self.assertEqual(code, 0)
        self.report = self.dir / 'report.md'
        self.template = self.report.read_text(encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_init_writes_the_template_and_does_not_overwrite(self):
        for name in ['## 運用の報告', '### 依頼ときっかけ', '### 分かったこと', '### 仮説', '### 要件とコードの場所',
                     '### 次にすること', '### 手順書', '### 未確認のこと', '### 記録']:
            self.assertIn(name, self.template)
        self.report.write_text('書いた中身', encoding='utf-8')
        code, out = run('init', '--dir', str(self.dir))
        self.assertEqual(code, 0)
        self.assertIn('書き換えていない', out)
        self.assertEqual(self.report.read_text(encoding='utf-8'), '書いた中身')

    def test_finish_stops_while_the_template_lines_remain(self):
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn('（ここに書く', out)

    def test_finish_prints_the_report_between_the_marks(self):
        text = filled(self.template)
        self.report.write_text(text, encoding='utf-8')
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 0, out)
        body = out.split('----- ここから -----\n')[1].split('\n----- ここまで -----')[0]
        self.assertEqual(body, text.strip())

    def test_changed_added_or_missing_heading_stops(self):
        text = filled(self.template)
        for bad in [text.replace('### 分かったこと', '### 分かったこと（優先度順）'),
                    text.replace('### 仮説', '### まとめ\nx\n\n### 仮説'),
                    text.replace('### 記録\n中身\n', '')]:
            self.report.write_text(bad, encoding='utf-8')
            code, out = run('finish', '--dir', str(self.dir))
            self.assertEqual(code, 1)
            self.assertIn('見出し', out)

    def test_heading_inside_a_code_block_is_not_a_heading(self):
        text = filled(self.template).replace('### 未確認のこと\n中身', '### 未確認のこと\n```\n# コメント\n```')
        self.report.write_text(text, encoding='utf-8')
        self.assertEqual(run('finish', '--dir', str(self.dir))[0], 0)

    def test_table_without_rows_stops_unless_it_says_none(self):
        text = filled(self.template).replace('| a | a | a | a | a |\n\n### 要件', '\n### 要件')
        self.report.write_text(text, encoding='utf-8')
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn('「仮説」の表に行が無い', out)
        self.report.write_text(text.replace('### 仮説\n中身', '### 仮説\n無し'), encoding='utf-8')
        self.assertEqual(run('finish', '--dir', str(self.dir))[0], 0)

    def test_found_facts_need_the_basis(self):
        good = filled(self.template)
        lines = good.splitlines()
        row = next(i for i, line in enumerate(lines) if line == '| a | a | a | a |')
        for cell, code_wanted in (('', 1), ('—', 1), ('基準が無い', 0), ('80%（`RQ-NF-DISK`）', 0)):
            lines[row] = '| 1 | ディスクの使用率 71%% | %s | disk.txt 3 行 |' % cell
            self.report.write_text('\n'.join(lines), encoding='utf-8')
            code, out = run('finish', '--dir', str(self.dir))
            self.assertEqual(code, code_wanted, out)
            self.assertEqual('1 番の「基準」が空' in out, code_wanted == 1, out)
        self.report.write_text(good.replace('基準（要件 ID か設計書の節）', '備考'), encoding='utf-8')
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn('「基準（要件 ID か設計書の節）」の列が無い', out)

    def test_row_for_isdd_spec_needs_the_request_text(self):
        text = filled(self.template).replace('| a | a | a | a |\n\n### 手順書', '| 1 | 実装の不具合 | isdd-spec | 直す |\n\n### 手順書')
        self.report.write_text(text, encoding='utf-8')
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn('依頼文', out)
        self.report.write_text(text.replace('| isdd-spec | 直す |\n', '| isdd-spec | 直す |\n\n```\n依頼文\n```\n'), encoding='utf-8')
        self.assertEqual(run('finish', '--dir', str(self.dir))[0], 0)

    def test_runbook_json_without_the_sheet_stops(self):
        self.report.write_text(filled(self.template), encoding='utf-8')
        (self.dir / 'runbook.json').write_text('{}', encoding='utf-8')
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn('runbook-staging-1.xlsx', out)

    def test_sheet_needs_the_link_and_the_three_lines(self):
        (self.dir / 'runbook-staging-1.xlsx').write_bytes(b'x')
        self.report.write_text(filled(self.template), encoding='utf-8')
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn('リンクが無い', out)
        self.report.write_text(filled(self.template, runbook=True), encoding='utf-8')
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 0, out)

    def test_no_sheet_needs_the_words_not_made(self):
        self.report.write_text(filled(self.template).replace('作っていない', '手順書は別に送る'), encoding='utf-8')
        code, out = run('finish', '--dir', str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn('作っていない', out)

    def test_missing_report_or_option(self):
        self.report.unlink()
        self.assertEqual(run('finish', '--dir', str(self.dir))[0], 1)
        self.assertEqual(run('finish')[0], 2)
        self.assertEqual(run()[0], 2)


if __name__ == '__main__':
    unittest.main()
