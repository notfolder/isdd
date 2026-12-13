"""rq_integrity_checker.py の単体テスト"""

import re
import sys
import unittest

from helpers import SCRIPTS, TempDirMixin, run_script, write

GOOD = """
### 1-2. 依頼に無く自分で決めた項目（必須）

無し

## 2. 業務

| RQ-BZ-ID | 業務名 |
|---|---|
| `RQ-BZ-HELLO-CHECK` | 動作確認 |

| RQ-BK-ID | 業務課題 | 対象業務 |
|---|---|---|
| `RQ-BK-SHARED-CHECK-SCRIPT` | 共通の確認手段を用意する | `RQ-BZ-HELLO-CHECK` |

| RQ-ID | 機能名 | 対応業務課題ID |
|---|---|---|
| `RQ-FT-PRINT-HELLO` | 出力 | `RQ-BK-SHARED-CHECK-SCRIPT` |
| `RQ-EF-SOFT-SAVING-CHECK` | 工数削減 | `RQ-BK-SHARED-CHECK-SCRIPT` |

## 7. テスト用利用シナリオ

| RQ-ID | テスト目的 | 前提条件 | テスト手順 | 期待される結果 | 検証する要件ID | 対応業務課題ID（RQ-BK-*） |
|---|---|---|---|---|---|---|
| `RQ-TS-VERIFY-HELLO` | 出力の確認 | 無し | 実行する | Hello が出る | `RQ-FT-PRINT-HELLO` | `RQ-BK-SHARED-CHECK-SCRIPT` |
"""


class RqIntegrityCheckerTest(TempDirMixin, unittest.TestCase):
    def test_valid_document_passes(self):
        path = write(self.tmp, "req.md", GOOD)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)
        self.assertIn("全てのチェックに合格しました", out)

    def test_document_link_is_printed(self):
        # 応答で文書を読んでもらうときに写す行。プロジェクトからのパスを見出しに、絶対パスを行き先にする
        project = self.tmp / "my project"
        write(project, "docs/requirements.md", GOOD)
        code, out = run_script("rq_integrity_checker.py", ["docs/requirements.md"], cwd=project)
        self.assertEqual(code, 0, out)
        target = str(project.resolve() / "docs" / "requirements.md").replace(" ", "%20")
        self.assertIn(f"文書のリンク: [docs/requirements.md]({target})", out)

    def test_missing_decided_items_section_fails(self):
        without = GOOD.replace("### 1-2. 依頼に無く自分で決めた項目（必須）\n\n無し\n", "")
        path = write(self.tmp, "req.md", without)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("決めた項目", out)

    def test_decided_items_table_in_confirmed_document_fails(self):
        table = "| 項目 | 決めた内容 | 根拠 |\n|---|---|---|\n| 入力 | 受け付けない | 最小案 |\n"
        checked = "\n## 確認の記録\n\n- [x] この要件定義書を読み、内容を確認した（確認日: 2026-12-09、確認の方法: ユーザーが文書を開いてチェックを入れた）\n"
        unchecked = checked.replace("[x]", "[ ]")
        with_table = GOOD.replace("\n無し\n", "\n" + table, 1)
        moved = GOOD.replace("\n無し\n", "\n確認済み（記録: `.history/20261209-hello/decided_items.md`）\n", 1)
        for text, expected in (
            (with_table + checked, 1),    # 確認が済んだのに表が残っている
            (with_table + unchecked, 0),  # 確認の前は表を置く
            (with_table, 0),              # 確認の記録の節が無い（以前の版の文書）
            (moved + checked, 0),         # 表を移して、記録の場所だけを書いた
            (GOOD + checked, 0),          # 決め事が無い
        ):
            path = write(self.tmp, "req.md", text)
            code, out = run_script("rq_integrity_checker.py", [str(path)])
            self.assertEqual(code, expected, out)
            if expected:
                self.assertIn("decided_items.md", out)

    def test_decided_items_table_in_confirmed_change_document_passes(self):
        text = (
            "### 1-2. 依頼に無く自分で決めた項目\n\n"
            "| 項目 | 決めた内容 | 根拠 |\n|---|---|---|\n| 時刻の形式 | 秒まで出す | 最小案 |\n\n"
            "## 3. 業務課題\n\n"
            "| 区分 | RQ-BK-ID | 業務課題 |\n|---|---|---|\n| [追加] | `RQ-BK-SHOW-TIME` | 時刻を出す |\n\n"
            "| 区分 | RQ-ID | 機能名 | 対応業務課題ID |\n|---|---|---|---|\n| [追加] | `RQ-NF-TIME-FORMAT` | 時刻の形式 | `RQ-BK-SHOW-TIME` |\n\n"
            "## 確認の記録\n\n- [x] この要件定義書を読み、内容を確認した（確認日: 2026-12-09、確認の方法: ユーザーが文書を開いてチェックを入れた）\n"
        )
        path = write(self.tmp, "change_requirements.md", text)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)

    def test_unapproved_decided_item_in_confirmed_document_fails(self):
        # 承認の列がある表: チェック済みなのに「承認済」で始まらない行があれば問題にする
        head = (
            "### 1-2. 依頼に無く自分で決めた項目\n\n"
            "| 項目 | 決めた内容 | 根拠 | 承認 |\n|---|---|---|---|\n"
            "| 時刻の形式 | 秒まで出す | 最小案 | 承認済（2026-12-13） |\n"
            "| 空の入力 | 直さない（エラーにしない） | 点検の指摘。利用者が直さないと答えた | {second} |\n\n"
        )
        body = (
            "## 3. 業務課題\n\n"
            "| 区分 | RQ-BK-ID | 業務課題 |\n|---|---|---|\n| [追加] | `RQ-BK-SHOW-TIME` | 時刻を出す |\n\n"
            "| 区分 | RQ-ID | 機能名 | 対応業務課題ID |\n|---|---|---|---|\n| [追加] | `RQ-NF-TIME-FORMAT` | 時刻の形式 | `RQ-BK-SHOW-TIME` |\n\n"
        )
        checked = "## 確認の記録\n\n- [x] この要件定義書を読み、内容を確認した（確認日: 2026-12-13、確認の方法: 点検を繰り返して確認した）\n"
        unchecked = "## 確認の記録\n\n- [ ] この要件定義書を読み、内容を確認した（確認日: 、確認の方法: ）\n"

        path = write(self.tmp, "change_requirements.md", head.format(second="未確認") + body + checked)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("自分で決めた項目: 2 行（未確認 1 行）", out)
        self.assertIn("承認済みでない行が残っています", out)
        self.assertIn("空の入力", out)

        path = write(self.tmp, "change_requirements.md", head.format(second="承認済（2026-12-13）") + body + checked)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)
        self.assertIn("自分で決めた項目: 2 行（未確認 0 行）", out)

        # 未チェックのあいだは、未確認の行があっても問題にしない（点検の途中）
        path = write(self.tmp, "change_requirements.md", head.format(second="未確認") + body + unchecked)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)
        self.assertIn("自分で決めた項目: 2 行（未確認 1 行）", out)

    def test_review_prompts_are_written_to_a_file_while_unchecked(self):
        unchecked = "\n## 確認の記録\n\n- [ ] この要件定義書を読み、内容を確認した（確認日: 、確認の方法: ）\n"
        checked = "\n## 確認の記録\n\n- [x] この要件定義書を読み、内容を確認した（確認日: 2026-12-13）\n"
        label = "点検の案内（次の 1 行を"
        prompts = self.tmp / "review_prompts.md"

        # 新しく書いた要件定義書: 4 本（点検、抜けの確認、シナリオの確認、承認）。正本と比べる文と、変えていない要件の文は書かない
        path = write(self.tmp, "req.md", GOOD + unchecked)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)
        # 応答に写すのはリンクの 1 行だけで、プロンプトの文は出力に出さない
        line = out[out.index(label):].splitlines()[1]
        self.assertIn("新しいセッションで [", line)
        self.assertIn(f"review_prompts.md]({prompts.resolve()})", line.replace(str(prompts), str(prompts.resolve())))
        self.assertIn("のプロンプトを 1 から順に貼ってください。", line)
        self.assertNotIn("次の 3 つを順に、別々に調べてください", out)
        block = prompts.read_text(encoding="utf-8")
        numbered = [text for text in block.splitlines() if re.match(r"\d+\. ", text)]
        self.assertEqual([text[:2] for text in numbered], ["1.", "2.", "3.", "4."])
        self.assertIn("新しいセッションで、1 から順に貼ってください。", block)
        self.assertIn("1. 要件定義書と設計へ回す事項を全部読み、次の 3 つを順に、別々に調べてください。", block)
        self.assertIn("要約を使わず、記録そのものを読んでください。", block)
        self.assertIn("(b) isdd の要件定義書の書き方の決まりに沿っていない所。", block)
        # 1: 意味を変えない直しだけを聞かずに直し、高は全部・中は題・低は件数を報告する
        self.assertIn("意味を変えない直し（書き方の決まり、用語のゆれ、表への載せ忘れ）だけを、聞かずに直してください。", block)
        self.assertIn("「高」は表で全部（場所、問題、直す案）、「中」は題だけを 1 行ずつ、「低」は件数だけを出してください。", block)
        self.assertIn("意味が変わる直しは、私が答えるまでしないでください。", block)
        # 2: 書かれていない抜けは、できないことの一覧と、業務フローの場面と問いで確かめる
        self.assertIn("私ができないことの一覧。", numbered[1])
        self.assertIn("順番は実際の仕事と合っているか。", numbered[1])
        self.assertIn("どのシナリオも確かめていない段", numbered[2])
        self.assertNotIn("シナリオ", numbered[1])
        # 1: 根拠の無い文を表に足すのは、重さが高か中のものだけ
        self.assertIn("重さが「高」か「中」に当たるものだけを", numbered[0])
        self.assertIn("表に足さずに件数だけを報告してください。", numbered[0])
        # シナリオは、1 本ずつ場面にして並べ、合格とする結果・要らないもの・無い場面を聞く
        self.assertIn("シナリオを 1 本ずつ、1〜2 文の場面（誰が、何をすると、何が起きれば合格か）にして番号を付け、", numbered[2])
        self.assertIn("合格とする結果は、私の期待と合っているか。実際には起きない場面や、細かすぎて要らないシナリオがあるか。", numbered[2])
        self.assertNotIn("変えないことにしたもの", numbered[1])
        # 4: 承認。高は 1 行ずつ、中は 1 文、低は件数。自分の言葉で答えた回答だけを並べる
        self.assertIn("「中」の行は 1 行 1 文で、「低」の行は件数と項目の名前だけにしてください。", numbered[3])
        self.assertIn("私が案を選ばずに自分の言葉で答えた回答", numbered[3])
        # やり直すのは、高の指摘を直したときと、2 で要件を足したときだけ
        self.assertIn("1 で重さが「高」の指摘を直したときは、新しいセッションで 1 をもう一度貼ってください。", block)
        self.assertIn("2 か 3 で要件を足す直しを頼んだときは、新しいセッションで 1 をもう一度貼ってから、4 へ進んでください。", block)
        self.assertNotIn("変更要件定義書", block)
        self.assertNotIn("1-2", block)
        # 依頼文ごとに、報告で見ることと答え方の手引きが付く（貼る文とは別の行）
        sys.path.insert(0, str(SCRIPTS))
        try:
            from rq_integrity_checker import review_guides, review_prompts
        finally:
            sys.path.pop(0)
        for flow in ("new", "change", "reverse"):
            self.assertEqual(len(review_guides(flow)), len([text for text in review_prompts(flow) if re.match(r"\d+\. ", text)]), flow)
        self.assertEqual(block.count("   - 報告で見ること: "), 4)
        self.assertEqual(block.count("   - 答え方: "), 4)

        # 既存のコードから書き起こした要件定義書: 今のコードと比べる
        code, out = run_script("rq_integrity_checker.py", [str(path), "--reverse"])
        block = prompts.read_text(encoding="utf-8")
        self.assertIn("1. 要件定義書を全部読み、", block)
        self.assertIn("(a) 今のコード、今までのセッションの記録にある私の依頼と回答と食い違う文と、根拠になるコードも回答も見つからない文。", block)
        self.assertIn("のとおりのシステム（今のコード）で、私ができないことの一覧。", block)

        # 変更要件定義書: 正本と今のコードとも比べ、変えないことにした既存の要件を挙げる
        change = (
            "### 1-2. 依頼に無く自分で決めた項目\n\n無し\n\n## 3. 業務課題\n\n"
            "| 区分 | RQ-BK-ID | 業務課題 |\n|---|---|---|\n| [追加] | `RQ-BK-SHOW-TIME` | 時刻を出す |\n\n"
            "| 区分 | RQ-ID | 機能名 | 対応業務課題ID |\n|---|---|---|---|\n| [追加] | `RQ-NF-TIME-FORMAT` | 時刻の形式 | `RQ-BK-SHOW-TIME` |\n"
        )
        path = write(self.tmp, "change_requirements.md", change + unchecked)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)
        block = prompts.read_text(encoding="utf-8")
        self.assertIn("(b) 正本、今のコード、isdd の要件定義書の書き方の決まりと食い違う所。", block)
        self.assertIn("(3) この変更が書き換える要件・データ・画面を前提にしている既存の要件のうち、変えないことにしたものを挙げ、", block)
        self.assertEqual(len([text for text in block.splitlines() if re.match(r"\d+\. ", text)]), 4)

        # チェック済みの文書と、設計へ進む前の確かめ（--require-confirmed）では書かない
        prompts.unlink()
        for text, args in ((GOOD + checked, []), (GOOD + unchecked, ["--require-confirmed"])):
            path = write(self.tmp, "req.md", text)
            code, out = run_script("rq_integrity_checker.py", [str(path)] + args)
            self.assertNotIn(label, out)
            self.assertFalse(prompts.exists())

    def test_review_prompts_file_location(self):
        unchecked = "\n## 確認の記録\n\n- [ ] この要件定義書を読み、内容を確認した（確認日: 、確認の方法: ）\n"
        # 正本（docs の直下）: プロジェクトの .history の直下。--review-prompts で履歴のフォルダを指せる
        path = write(self.tmp, "docs/requirements.md", GOOD + unchecked)
        code, out = run_script("rq_integrity_checker.py", ["docs/requirements.md"], cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.tmp / ".history" / "review_prompts.md").exists(), out)
        self.assertIn("[.history/review_prompts.md](", out)
        code, out = run_script("rq_integrity_checker.py",
                               ["docs/requirements.md", "--review-prompts", ".history/20261213-hello/review_prompts.md"], cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.tmp / ".history" / "20261213-hello" / "review_prompts.md").exists(), out)
        self.assertIn("[.history/20261213-hello/review_prompts.md](", out)

    def _decided(self, header: str, rows: str, record: str = "- [ ]") -> str:
        return (
            "### 1-2. 依頼に無く自分で決めた項目\n\n" + header + rows + "\n"
            "## 3. 業務課題\n\n"
            "| 区分 | RQ-BK-ID | 業務課題 |\n|---|---|---|\n| [追加] | `RQ-BK-SHOW-TIME` | 時刻を出す |\n\n"
            "| 区分 | RQ-ID | 機能名 | 対応業務課題ID |\n|---|---|---|---|\n| [追加] | `RQ-NF-TIME-FORMAT` | 時刻の形式 | `RQ-BK-SHOW-TIME` |\n\n"
            f"## 確認の記録\n\n{record} この要件定義書を読み、内容を確認した（確認日: 、確認の方法: ）\n"
        )

    def _shown(self, out: str) -> str:
        begin = "応答に出す自分で決めた項目（ここから"
        end = "\n応答に出す自分で決めた項目はここまで"
        return out[out.index(begin):out.index(end)]

    def test_shown_decided_items_follow_weight(self):
        header = "| 項目 | 決めた内容 | 根拠 | 重さ | 承認 |\n|---|---|---|---|---|\n"
        rows = "".join(f"| 項目{n} | 内容{n} | 最小案 | {w} | 未確認 |\n"
                       for n, w in enumerate(["高", "高", "中", "中", "中", "中", "低", "低"], 1))
        # 高が 5 行に満たない: 高の全部と、表の上から 5 行になるまで
        path = write(self.tmp, "change_requirements.md", self._decided(header, rows))
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)
        block = self._shown(out)
        self.assertIn("| 番号 | 項目 | 決めた内容 | 根拠 | 重さ | 承認 |", block)
        for n in (1, 2, 3, 4, 5):
            self.assertIn(f"| {n} | 項目{n} | 内容{n} | 最小案 |", block)
        self.assertNotIn("項目6", block)
        self.assertIn("重さはエージェントの見立てです。残り 3 件は文書の表にあります。", block)

        # 高が 6 行: 高は全部出す
        rows6 = "".join(f"| 項目{n} | 内容{n} | 最小案 | {w} | 未確認 |\n"
                        for n, w in enumerate(["高"] * 6 + ["中", "低"], 1))
        path = write(self.tmp, "change_requirements.md", self._decided(header, rows6))
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        block = self._shown(out)
        self.assertIn("| 6 | 項目6 |", block)
        self.assertNotIn("項目7", block)
        self.assertIn("残り 2 件は文書の表にあります。", block)

        # 承認済みの行は出さず、番号は文書の表での行の順番のまま
        rows_mixed = ("| 項目1 | 内容1 | 最小案 | 高 | 承認済（2026-12-13） |\n"
                      "| 項目2 | 内容2 | 最小案 | 中 | 未確認 |\n"
                      "| 項目3 | 直さない（内容3） | 利用者の理由 | 低 | 承認済（2026-12-13） |\n")
        path = write(self.tmp, "change_requirements.md", self._decided(header, rows_mixed))
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        block = self._shown(out)
        self.assertIn("| 2 | 項目2 |", block)
        self.assertNotIn("項目1", block)
        self.assertNotIn("項目3", block)
        self.assertIn("承認済みでない 1 件を全部出しています。承認済みの 2 件は出していません。", block)

        # 表が無い（「無し」）: 「無し」と出す
        path = write(self.tmp, "change_requirements.md", self._decided("無し\n", ""))
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertIn("\n無し\n", self._shown(out) + "\n")

        # チェック済みの文書では出さない
        approved = rows_mixed.replace("未確認", "承認済（2026-12-13）")
        path = write(self.tmp, "change_requirements.md", self._decided(header, approved, "- [x]"))
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)
        self.assertNotIn("応答に出す自分で決めた項目", out)

    def test_decided_items_weight_values_and_order(self):
        header = "| 項目 | 決めた内容 | 根拠 | 重さ | 承認 |\n|---|---|---|---|---|\n"
        # 値が 高・中・低 のどれでもない
        path = write(self.tmp, "change_requirements.md",
                     self._decided(header, "| 時刻の形式 | 秒まで出す | 最小案 | 重要 | 未確認 |\n"))
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("重さの値が 高・中・低 のどれでもありません", out)
        self.assertIn("時刻の形式", out)
        # 高・中・低 の順に並んでいない
        path = write(self.tmp, "change_requirements.md",
                     self._decided(header, "| 時刻の形式 | 秒まで出す | 最小案 | 低 | 未確認 |\n| 古い記録 | 消す | 最小案 | 高 | 未確認 |\n"))
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("重さの順に並んでいません", out)
        self.assertIn("古い記録", out)

    def test_decided_items_without_weight_column_are_all_shown(self):
        # 重さの列が無い表（以前の版で作った文書）: 問題にせず、承認済みでない行を全部出し、列を足す案内を出す
        for header, tail in (("| 項目 | 決めた内容 | 根拠 |\n|---|---|---|\n", ""),
                             ("| 項目 | 決めた内容 | 根拠 | 承認 |\n|---|---|---|---|\n", " 未確認 |")):
            rows = "".join(f"| 項目{n} | 内容{n} | 最小案 |{tail}\n" for n in range(1, 8))
            path = write(self.tmp, "change_requirements.md", self._decided(header, rows))
            code, out = run_script("rq_integrity_checker.py", [str(path)])
            self.assertEqual(code, 0, out)
            self.assertIn("「重さ」の列がありません", out)
            block = self._shown(out)
            self.assertIn("| 7 | 項目7 |", block)
            self.assertIn("承認済みでない 7 件を全部出しています。", block)
            self.assertNotIn("重さはエージェントの見立て", block)

    def test_confirmation_record_state_is_reported(self):
        for text, state in (
            (GOOD, "節なし"),
            (GOOD + "\n## 確認の記録\n\n- [ ] この要件定義書を読み、内容を確認した（確認日: 、確認の方法: ）\n", "未チェック"),
            (GOOD + "\n## 確認の記録\n\n- [x] この要件定義書を読み、内容を確認した（確認日: 2026-11-29）\n", "チェック済み"),
        ):
            path = write(self.tmp, "req.md", text)
            code, out = run_script("rq_integrity_checker.py", [str(path)])
            self.assertEqual(code, 0, out)
            self.assertIn("確認の記録: " + state, out)

    def test_require_confirmed_fails_only_when_unchecked(self):
        unchecked = GOOD + "\n## 確認の記録\n\n- [ ] この要件定義書を読み、内容を確認した\n"
        path = write(self.tmp, "req.md", unchecked)
        code, out = run_script("rq_integrity_checker.py", [str(path), "--require-confirmed"])
        self.assertEqual(code, 1, out)
        self.assertIn("確認の記録が未チェック", out)
        path = write(self.tmp, "req.md", unchecked.replace("- [ ]", "- [x]"))
        code, out = run_script("rq_integrity_checker.py", [str(path), "--require-confirmed"])
        self.assertEqual(code, 0, out)

    def test_require_confirmed_passes_document_without_section(self):
        path = write(self.tmp, "req.md", GOOD)
        code, out = run_script("rq_integrity_checker.py", [str(path), "--require-confirmed"])
        self.assertEqual(code, 0, out)
        self.assertIn("確認の記録: 節なし", out)

    def test_checkbox_outside_confirmation_section_is_not_counted(self):
        text = GOOD + "\n- [ ] 別の節のチェック欄\n\n## 確認の記録\n\n- [x] この要件定義書を読み、内容を確認した\n"
        path = write(self.tmp, "req.md", text)
        code, out = run_script("rq_integrity_checker.py", [str(path), "--require-confirmed"])
        self.assertEqual(code, 0, out)
        self.assertIn("確認の記録: チェック済み", out)

    def test_requirement_without_bk_fails(self):
        path = write(self.tmp, "req.md", GOOD + "\n| `RQ-NF-RESPONSE-1S` | 応答 1 秒 | |\n")
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("RQ-NF-RESPONSE-1S", out)

    def test_orphan_bk_fails(self):
        path = write(self.tmp, "req.md", GOOD + "\n| `RQ-BK-UNUSED-THEME` | 使われない課題 | `RQ-BZ-HELLO-CHECK` |\n")
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("RQ-BK-UNUSED-THEME", out)

    def test_invalid_category_fails(self):
        path = write(self.tmp, "req.md", GOOD + "\n| `RQ-XX-UNKNOWN` | 不明 | `RQ-BK-SHARED-CHECK-SCRIPT` |\n")
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("RQ-XX-UNKNOWN", out)

    def test_missing_bz_fails_for_full_document(self):
        text = GOOD.replace("`RQ-BZ-HELLO-CHECK`", "業務")
        path = write(self.tmp, "req.md", text)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("RQ-BZ", out)

    def test_change_document_does_not_require_bz(self):
        text = """
        ### 1-2. 依頼に無く自分で決めた項目（必須）
        
        無し
        
        | RQ-ID | 区分 | 内容 | 対応業務課題ID |
        |---|---|---|---|
        | `RQ-BK-ADD-TIMESTAMP` | [追加] | 時刻を付ける | |
        | `RQ-FT-PRINT-TIMESTAMP` | [追加] | 時刻付き出力 | `RQ-BK-ADD-TIMESTAMP` |

        ## 7. テスト用利用シナリオ

        | RQ-ID | 区分 | テスト目的 | 検証する要件ID | 対応業務課題ID |
        |---|---|---|---|---|
        | `RQ-TS-VERIFY-TIMESTAMP` | [追加] | 時刻の確認 | `RQ-FT-PRINT-TIMESTAMP` | `RQ-BK-ADD-TIMESTAMP` |
        """
        path = write(self.tmp, "change.md", text)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)

    def test_header_labels_are_not_ids(self):
        path = write(self.tmp, "req.md", GOOD)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertNotIn("RQ-BK-ID", out.split("結果")[-1])

    def test_missing_file_reports_reason(self):
        code, out = run_script("rq_integrity_checker.py", [str(self.tmp / "none.md")])
        self.assertEqual(code, 1)
        self.assertIn("見つかりません", out)

    # requirements-chapters.md 第 7 章: RQ-FT・RQ-UI・RQ-EX は 1 本以上の RQ-TS の「検証する要件ID」に現れる
    def test_feature_without_scenario_fails(self):
        text = GOOD.replace("| `RQ-EF-SOFT-SAVING-CHECK` | 工数削減 | `RQ-BK-SHARED-CHECK-SCRIPT` |",
                            "| `RQ-EF-SOFT-SAVING-CHECK` | 工数削減 | `RQ-BK-SHARED-CHECK-SCRIPT` |\n| `RQ-UI-HELLO-SCREEN` | 画面 | `RQ-BK-SHARED-CHECK-SCRIPT` |")
        path = write(self.tmp, "req.md", text)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("受け入れテスト欠落", out)
        self.assertIn("RQ-UI-HELLO-SCREEN", out)
        self.assertNotIn("RQ-FT-PRINT-HELLO\n", out)

    # 第 7 章の表に列が無い文書は、欠落と一緒に列の不足を案内する
    def test_missing_verify_column_is_reported(self):
        text = GOOD.split("## 7.")[0]
        path = write(self.tmp, "req.md", text)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("「検証する要件ID」列が見つかりません", out)

    # RQ-NF・RQ-DT・RQ-OP には受け入れテストを求めない
    def test_non_feature_categories_do_not_need_scenario(self):
        text = GOOD.replace("| `RQ-EF-SOFT-SAVING-CHECK` | 工数削減 | `RQ-BK-SHARED-CHECK-SCRIPT` |",
                            "| `RQ-EF-SOFT-SAVING-CHECK` | 工数削減 | `RQ-BK-SHARED-CHECK-SCRIPT` |\n"
                            "| `RQ-NF-RESPONSE-1S` | 応答 | `RQ-BK-SHARED-CHECK-SCRIPT` |\n"
                            "| `RQ-DT-NO-STORAGE` | 保持しない | `RQ-BK-SHARED-CHECK-SCRIPT` |\n"
                            "| `RQ-OP-NO-LOG` | ログ不要 | `RQ-BK-SHARED-CHECK-SCRIPT` |")
        path = write(self.tmp, "req.md", text)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)

    # 「検証する要件ID」列の ID は RQ-BK との対応に数えない。正本でこの列にだけ現れる ID は未定義の参照
    def test_verify_column_does_not_count_as_bk_mapping(self):
        text = GOOD.replace("| `RQ-TS-VERIFY-HELLO` | 出力の確認 | 無し | 実行する | Hello が出る | `RQ-FT-PRINT-HELLO` | `RQ-BK-SHARED-CHECK-SCRIPT` |",
                            "| `RQ-TS-VERIFY-HELLO` | 出力の確認 | 無し | 実行する | Hello が出る | `RQ-FT-PRINT-HELLO`, `RQ-FT-ONLY-IN-SCENARIO` | `RQ-BK-SHARED-CHECK-SCRIPT` |")
        path = write(self.tmp, "req.md", text)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("未定義参照", out)
        self.assertIn("RQ-FT-ONLY-IN-SCENARIO", out)
        self.assertNotIn("BKマッピング欠落", out)

    # 変更要件定義書: [追加] の RQ-FT にだけ RQ-TS を求める。既存の要件への参照には求めない。[削除] のシナリオは数えない
    def test_change_document_requires_scenario_for_added_features_only(self):
        base = """
        ### 1-2. 依頼に無く自分で決めた項目（必須）
        
        無し
        
        | RQ-ID | 区分 | 内容 | 対応業務課題ID |
        |---|---|---|---|
        | `RQ-BK-ADD-TIMESTAMP` | [追加] | 時刻を付ける | |
        | `RQ-FT-PRINT-TIMESTAMP` | [追加] | 時刻付き出力 | `RQ-BK-ADD-TIMESTAMP` |

        ## 7. テスト用利用シナリオ

        | RQ-ID | 区分 | テスト目的 | 検証する要件ID | 対応業務課題ID |
        |---|---|---|---|---|
        """
        # 7 章が無い → [追加] の要件が欠落
        path = write(self.tmp, "creq.md", base)
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        self.assertIn("RQ-FT-PRINT-TIMESTAMP", out)
        # [削除] の行だけでは数えない
        path = write(self.tmp, "creq.md", base + "| `RQ-TS-VERIFY-OUTPUT` | [削除] | 出力の確認 | `RQ-FT-PRINT-TIMESTAMP` | `RQ-BK-ADD-TIMESTAMP` |\n")
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 1, out)
        # [削除]・[追加] の 2 行で列を差し替えれば合格。既存要件 RQ-FT-PRINT-HELLO への参照には RQ-TS を求めない
        path = write(self.tmp, "creq.md", base
                     + "| `RQ-TS-VERIFY-OUTPUT` | [削除] | 出力の確認 | `RQ-FT-PRINT-HELLO` | `RQ-BK-ADD-TIMESTAMP` |\n"
                     + "| `RQ-TS-VERIFY-OUTPUT` | [追加] | 出力の確認 | `RQ-FT-PRINT-HELLO`, `RQ-FT-PRINT-TIMESTAMP` | `RQ-BK-ADD-TIMESTAMP` |\n")
        code, out = run_script("rq_integrity_checker.py", [str(path)])
        self.assertEqual(code, 0, out)


BUG_REPORT = """
# 不具合の記録

| 現象 | 再現の手順 | 満たされていない既存の要件 | 対応業務課題ID（RQ-BK-*） | 原因のある場所 |
|---|---|---|---|---|
| 出力の末尾に改行が 2 つ出る | 引数なしで実行する | `RQ-FT-PRINT-HELLO` | `RQ-BK-SHARED-CHECK-SCRIPT` | コード |
"""


class BugReportTest(TempDirMixin, unittest.TestCase):
    """不具合の記録（bug_report.md）。spec-bugfix.md の規則"""

    def check(self, report: str, base: bool = True):
        write(self.tmp, "docs/requirements.md", GOOD)
        write(self.tmp, ".history/20260601-fix-newline/bug_report.md", report)
        args = [".history/20260601-fix-newline/bug_report.md"] + (["--base", "docs/requirements.md"] if base else [])
        return run_script("rq_integrity_checker.py", args, cwd=self.tmp)

    def test_bug_report_citing_existing_requirement_passes(self):
        code, out = self.check(BUG_REPORT)
        self.assertEqual(code, 0, out)
        self.assertIn("不具合の記録", out)

    def test_bug_report_without_base_still_passes(self):
        code, out = self.check(BUG_REPORT, base=False)
        self.assertEqual(code, 0, out)

    def test_bug_report_citing_unknown_requirement_fails(self):
        code, out = self.check(BUG_REPORT.replace("RQ-FT-PRINT-HELLO", "RQ-FT-FIX-NEWLINE"))
        self.assertEqual(code, 1, out)
        self.assertIn("正本に無い要件 ID", out)
        self.assertIn("RQ-FT-FIX-NEWLINE", out)

    def test_bug_report_with_added_row_fails(self):
        extra = "\n| RQ-ID | 機能名 | 対応業務課題ID | 区分 |\n|---|---|---|---|\n| `RQ-FT-PRINT-HELLO` | 出力 | `RQ-BK-SHARED-CHECK-SCRIPT` | [追加] |\n"
        code, out = self.check(BUG_REPORT + extra)
        self.assertEqual(code, 1, out)
        self.assertIn("[追加] の行があります", out)

    def test_bug_report_without_bk_fails(self):
        code, out = self.check(BUG_REPORT.replace("`RQ-BK-SHARED-CHECK-SCRIPT`", "―"))
        self.assertEqual(code, 1, out)


if __name__ == "__main__":
    unittest.main()


SCREEN_HEAD = """
### 1-2. 依頼に無く自分で決めた項目（必須）

無し

| RQ-BZ-ID | 業務名 |
|---|---|
| `RQ-BZ-TODO` | やることの管理 |

| RQ-BK-ID | 業務課題 | 対象業務 |
|---|---|---|
| `RQ-BK-TRACK-TODO` | やることを見える形で残す | `RQ-BZ-TODO` |

### 4-5. 画面一覧（GUI の場合のみ）

| RQ-ID | 画面名 | 対応する CRUD 操作 | 主な機能・目的 | 対応業務課題ID（RQ-BK-*） |
|---|---|---|---|---|
| `RQ-UI-TODO-LIST-SCREEN` | 一覧画面 | やること:検索 | 一覧で見る | `RQ-BK-TRACK-TODO` |

"""

SCREEN_TAIL = """
## 7. テスト用利用シナリオ

| RQ-ID | テスト目的 | 検証する要件ID | 対応業務課題ID（RQ-BK-*） |
|---|---|---|---|
| `RQ-TS-LIST` | 一覧の確認 | `RQ-UI-TODO-LIST-SCREEN` | `RQ-BK-TRACK-TODO` |

## 確認の記録

- [ ] この要件定義書を読み、内容を確認した
"""

SCREEN_IMAGE = """#### RQ-UI-TODO-LIST-SCREEN 一覧画面

```text
# やることの一覧
[新しく登録]
| 件名 | 状態 | [完了にする] |
(エラーはここに出る)
```

"""


class ScreenImageTest(TempDirMixin, unittest.TestCase):
    """requirements-chapters.md の 4-5: 画面ごとに RQ-ID の小見出しと、その下に画面イメージのコードブロックを書く"""

    def check(self, text: str):
        path = write(self.tmp, "req.md", text)
        return run_script("rq_integrity_checker.py", [str(path)])

    def test_screen_with_image_passes(self):
        # 画面イメージの中の「# 」で始まる行は、見出しとみなさない
        code, out = self.check(SCREEN_HEAD + SCREEN_IMAGE + SCREEN_TAIL)
        self.assertEqual(code, 0, out)

    def test_screen_without_heading_fails(self):
        # 画面遷移図（mermaid）が 4-5 にあっても、画面の小見出しの下でなければ画面イメージに数えない
        transition = "```mermaid\nflowchart LR\n  A[一覧画面] --> B[登録画面]\n```\n"
        code, out = self.check(SCREEN_HEAD + transition + SCREEN_TAIL)
        self.assertEqual(code, 1, out)
        self.assertIn("画面イメージ欠落", out)
        self.assertIn("小見出しがありません", out)
        self.assertIn("RQ-UI-TODO-LIST-SCREEN", out)

    def test_heading_without_code_block_fails(self):
        code, out = self.check(SCREEN_HEAD + "#### RQ-UI-TODO-LIST-SCREEN 一覧画面\n\n- 件名と状態を並べる\n\n" + SCREEN_TAIL)
        self.assertEqual(code, 1, out)
        self.assertIn("コードブロックがありません", out)

    def test_code_block_after_next_section_is_not_counted(self):
        text = SCREEN_HEAD + "#### RQ-UI-TODO-LIST-SCREEN 一覧画面\n\n説明だけ\n\n## 5. 非機能要件\n\n```text\n別の図\n```\n" + SCREEN_TAIL
        code, out = self.check(text)
        self.assertEqual(code, 1, out)
        self.assertIn("コードブロックがありません", out)

    def test_document_without_confirmation_section_is_not_checked(self):
        # 「確認の記録」の節が無い文書は、この規則より前の版で作った文書なので確かめない
        tail = SCREEN_TAIL.split("## 確認の記録")[0]
        code, out = self.check(SCREEN_HEAD + tail)
        self.assertEqual(code, 0, out)

    def test_change_document_checks_added_screens_only(self):
        head = SCREEN_HEAD.replace(
            "| `RQ-UI-TODO-LIST-SCREEN` | 一覧画面 |",
            "| `RQ-UI-TODO-OLD-SCREEN` | [削除] 旧一覧画面 | やること:検索 | 置き換える | `RQ-BK-TRACK-TODO` |\n"
            "| `RQ-UI-TODO-LIST-SCREEN` | [追加] 一覧画面 |",
        )
        # [追加] の画面に画面イメージが無い → 問題。[削除] の画面は求めない
        code, out = self.check(head + SCREEN_TAIL)
        self.assertEqual(code, 1, out)
        self.assertIn("RQ-UI-TODO-LIST-SCREEN", out)
        self.assertNotIn("RQ-UI-TODO-OLD-SCREEN\n", out.split("画面イメージ欠落")[1])
        code, out = self.check(head + SCREEN_IMAGE + SCREEN_TAIL)
        self.assertEqual(code, 0, out)

    def test_no_screens_is_not_checked(self):
        text = SCREEN_HEAD.split("| RQ-ID | 画面名")[0] + "画面は無い。\n" + SCREEN_TAIL.replace(
            "| `RQ-TS-LIST` | 一覧の確認 | `RQ-UI-TODO-LIST-SCREEN` | `RQ-BK-TRACK-TODO` |",
            "| `RQ-TS-LIST` | 一覧の確認 | | `RQ-BK-TRACK-TODO` |",
        )
        code, out = self.check(text)
        self.assertNotIn("画面イメージ欠落", out)


ENV_EXT = """
---
name: isdd-ext-sample-mirror
description: 評価用の見本
metadata:
  isdd-ext: environment
  version: "v0.3.0"
---

# isdd-ext-sample-mirror

## 適用条件

すべてに当てはまる。

## 技術制約

- 依存パッケージは、社内のミラー（環境変数 `ISDD_SAMPLE_INDEX_URL` が指す取得元）から取得する。

## 実装とテストのときにすること

`export PIP_INDEX_URL="$ISDD_SAMPLE_INDEX_URL"` を設定する。
"""


class RqIntegrityEnvironmentExtensionTest(TempDirMixin, unittest.TestCase):
    """環境情報の追加スキルの「技術制約」が 1-1 に写されているか（extension-rules.md「使い方: 環境情報」）"""

    def doc(self, tech: str) -> str:
        return "## 1. 前提\n\n### 1-1. 技術制約\n\n" + tech + "\n" + GOOD

    def run_in_project(self, tech: str, with_ext: bool = True):
        if with_ext:
            write(self.tmp, ".agents/skills/isdd-ext-sample-mirror/SKILL.md", ENV_EXT)
        path = write(self.tmp, "docs/requirements.md", self.doc(tech))
        return run_script("rq_integrity_checker.py", [str(path)], cwd=self.tmp)

    def test_missing_extension_is_reported(self):
        code, out = self.run_in_project("| 項目 | 内容 | 出どころ |\n|---|---|---|\n| 言語 | Python | 既存コード |")
        self.assertEqual(code, 1, out)
        self.assertIn("環境情報の追加スキルが 1-1 にありません: isdd-ext-sample-mirror v0.3.0", out)

    def test_copied_names_pass(self):
        code, out = self.run_in_project(
            "| 項目 | 内容 | 出どころ |\n|---|---|---|\n"
            "| 取得元 | 社内ミラー（`ISDD_SAMPLE_INDEX_URL`） | 追加スキル isdd-ext-sample-mirror v0.3.0 |")
        self.assertEqual(code, 0, out)
        self.assertIn("環境情報の追加スキル: 1 件（1-1 に名前があるもの 1 件）", out)

    def test_name_without_backticked_words_is_reported(self):
        code, out = self.run_in_project(
            "| 取得元 | 社内ミラーから取得する（環境変数で指定） | 追加スキル isdd-ext-sample-mirror v0.3.0 |")
        self.assertEqual(code, 1, out)
        self.assertIn("1-1 に追加スキル isdd-ext-sample-mirror の名前が写されていません: `ISDD_SAMPLE_INDEX_URL`", out)
        # 技術制約の節の外にある語（実装とテストの節の export）は求めない
        self.assertNotIn("PIP_INDEX_URL", out.replace("ISDD_SAMPLE_INDEX_URL", ""))

    def test_not_applicable_record_passes(self):
        code, out = self.run_in_project(
            "| 取得元 | 追加スキル isdd-ext-sample-mirror v0.3.0 は適用条件に当たらない（社外の環境で動かすため） | 追加スキル isdd-ext-sample-mirror v0.3.0 |")
        self.assertEqual(code, 0, out)

    def test_name_outside_section_does_not_count(self):
        path_text = "| 言語 | Python | 既存コード |\n\n## 2. その他\n\nisdd-ext-sample-mirror `ISDD_SAMPLE_INDEX_URL`"
        code, out = self.run_in_project(path_text)
        self.assertEqual(code, 1, out)
        self.assertIn("環境情報の追加スキルが 1-1 にありません", out)

    def test_no_extension_no_message(self):
        code, out = self.run_in_project("| 言語 | Python | 既存コード |", with_ext=False)
        self.assertEqual(code, 0, out)
        self.assertNotIn("環境情報の追加スキル", out)

    def test_change_document_is_not_checked(self):
        write(self.tmp, ".agents/skills/isdd-ext-sample-mirror/SKILL.md", ENV_EXT)
        path = write(self.tmp, "change.md", "## 変更\n\n| `RQ-FT-NEW` [追加] | 新機能 | `RQ-BK-SHARED-CHECK-SCRIPT` |\n")
        code, out = run_script("rq_integrity_checker.py", [str(path)], cwd=self.tmp)
        self.assertNotIn("環境情報の追加スキル", out)

    def test_extension_without_constraints_is_not_required(self):
        write(self.tmp, ".agents/skills/isdd-ext-sample-mirror/SKILL.md",
              ENV_EXT.replace("- 依存パッケージは、社内のミラー（環境変数 `ISDD_SAMPLE_INDEX_URL` が指す取得元）から取得する。", "無し"))
        path = write(self.tmp, "docs/requirements.md", self.doc("| 言語 | Python | 既存コード |"))
        code, out = run_script("rq_integrity_checker.py", [str(path)], cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertNotIn("環境情報の追加スキル", out)
