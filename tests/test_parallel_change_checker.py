"""parallel_change_checker.py のテスト。

規則の出どころ: isdd-build の build-review.md の手順 5「先に既定のブランチへ入ったほかの変更と突き合わせる」と手順 10、
isdd-spec の SKILL.md「開始の判定」の 1（既定のブランチにまだ入っていないほかの変更を確かめる）。
見本は、2026-12-13 の並行作業の試し（21 組）の種類ごとに 1 つずつ作る。
先の変更（A）が既定のブランチ main に入り、後の変更（B）がブランチ work で main を取り込んだ状態を作って検査する。
"""

import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Callable, Optional

from helpers import SCRIPTS, TempDirMixin, run_script, write

REQ, DES, TRACE, SRC = "docs/requirements.md", "docs/detail_design.md", "docs/trace_map.md", "src/todo.py"

BASE_REQ = """\
# 要件定義書

## 1. 目的・前提

- 用語集

| 用語 | 業務上の意味 |
|---|---|
| 完了 | 完了にしたタスクは未完了に戻せない |

## 3. 機能要件

| RQ-ID | カテゴリ | 機能名 | 対応業務課題ID |
|---|---|---|---|
| `RQ-FT-ADD-TASK` | 業務機能 | タスクの登録 | `RQ-BK-TRACK` |
| `RQ-FT-LIST-TASKS` | 業務機能 | タスクの一覧（登録した順に出す） | `RQ-BK-TRACK` |

### 4-5. 画面

| RQ-ID | 画面名 | 項目 |
|---|---|---|
| `RQ-UI-TASK-SCREEN` | タスクの画面 | 題名、登録ボタン |

#### RQ-UI-TASK-SCREEN タスクの画面

```text
+----------------+
| 題名 [ 登録 ]  |
+----------------+
```

## 5. 非機能要件

| RQ-ID | 内容 |
|---|---|
| `RQ-NF-STARTUP-TIME` | 起動は 0.5 秒以内 |

## 8. 業務課題と要件の対応表

| RQ-BK-ID | 要件ID |
|---|---|
| `RQ-BK-TRACK` | `RQ-FT-ADD-TASK`, `RQ-FT-LIST-TASKS` |
"""

BASE_DES = """\
# 詳細設計書

## 5. 関数

| DS-ID | 名前 | 責務 |
|---|---|---|
| `DS-FN-ADD-TASK` | add_task | タスクを登録する |
| `DS-FN-LIST-TASKS` | list_tasks | タスクを登録順に返す |

## 11. 要件と設計の対応表

| DS-ID | 要件ID |
|---|---|
| `DS-FN-ADD-TASK` | `RQ-FT-ADD-TASK` |
| `DS-FN-LIST-TASKS` | `RQ-FT-LIST-TASKS` |
"""

BASE_TRACE = """\
# 対応表

| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-FN-ADD-TASK` | `src/todo.py::add_task` | 関数 |
| `DS-FN-LIST-TASKS` | `src/todo.py::list_tasks` | 関数 |
"""

BASE_SRC = """\
TASKS = []


def add_task(title):
    TASKS.append(title)


def list_tasks():
    return list(TASKS)


def main():
    return 0
"""

LIST_ROW = "| `RQ-FT-LIST-TASKS` | 業務機能 | タスクの一覧（登録した順に出す） | `RQ-BK-TRACK` |"
NEW_LIST_ROW = "| `RQ-FT-LIST-TASKS` | 業務機能 | タスクの一覧（新しく登録した順に出す） | `RQ-BK-TRACK` |"
DELETE_ROW = "| `RQ-FT-DELETE-TASK` | 業務機能 | タスクの削除 | `RQ-BK-TRACK` |"
DELETE_TRACE = "| `DS-FN-DELETE-TASK` | `src/todo.py::delete_task` | 関数 |"
DELETE_DEF = "def delete_task(number):\n    del TASKS[number]\n"


def change_doc(title: str, rows: str) -> str:
    return "# %s\n\n## 3. 機能要件\n\n| RQ-ID | カテゴリ | 機能名 | 対応業務課題ID | 区分 |\n|---|---|---|---|---|\n%s" % (title, rows)


class Repo:
    def __init__(self, root: Path):
        self.root = root
        for rel, text in ((REQ, BASE_REQ), (DES, BASE_DES), (TRACE, BASE_TRACE), (SRC, BASE_SRC)):
            self.put(rel, text)
        self.put("scripts/isdd/targets.json", '{"src": ["src"], "granularity": "function", "e2e_dir": "e2e"}\n')
        shutil.copy(str(SCRIPTS / "source_scanner.py"), str(root / "scripts" / "isdd" / "source_scanner.py"))
        if not (root.parent / ".git").exists():  # あれば、リポジトリのサブフォルダのプロジェクト
            self.git("init", "-q", "-b", "main")
        self.commit("base")

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=str(self.root),
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise AssertionError("git %s: %s%s" % (" ".join(args), done.stdout, done.stderr))
        return done.stdout

    def commit(self, message: str):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def put(self, rel: str, text: str):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    def replace(self, rel: str, old: str, new: str):
        text = self.read(rel)
        assert old in text, (rel, old)
        self.put(rel, text.replace(old, new, 1))

    def after(self, rel: str, anchor: str, line: str):
        self.replace(rel, anchor + "\n", anchor + "\n" + line + "\n")

    def append(self, rel: str, text: str):
        self.put(rel, self.read(rel).rstrip("\n") + "\n" + text)


class ParallelChangeCheckerTest(TempDirMixin, unittest.TestCase):
    CHANGE = ".history/20261213-later"

    def build(self, earlier: Callable[[Repo], None], later: Callable[[Repo], None], change_req: str = "",
              change_des: str = "", merge: bool = True, root: Optional[Path] = None) -> Repo:
        """main に先の変更を入れ、work に後の変更（変更の文書とコード）を入れて、work へ main を取り込む"""
        repo = Repo(root or self.tmp)
        repo.git("checkout", "-q", "-b", "work")
        if change_req:
            repo.put(self.CHANGE + "/change_requirements.md", change_req)
        if change_des:
            repo.put(self.CHANGE + "/change_detail_design.md", change_des)
        repo.put("docs/active_change", self.CHANGE + "/\n")
        later(repo)
        repo.commit("later change")
        repo.git("checkout", "-q", "main")
        earlier(repo)
        repo.commit("earlier change, reflected")
        repo.git("checkout", "-q", "work")
        if merge:
            repo.git("merge", "-q", "main", "-m", "take in main")
        return repo

    def check(self, repo: Repo, *args: str):
        return run_script("parallel_change_checker.py", ["check", "--target", "main", *args], cwd=repo.root)

    @staticmethod
    def nothing(repo: Repo):
        pass

    @staticmethod
    def earlier_adds_delete(repo: Repo):
        repo.after(REQ, "| `RQ-FT-ADD-TASK` | 業務機能 | タスクの登録 | `RQ-BK-TRACK` |", DELETE_ROW)
        repo.after(DES, "| `DS-FN-ADD-TASK` | add_task | タスクを登録する |", "| `DS-FN-DELETE-TASK` | delete_task | タスクを消す |")
        repo.after(TRACE, "| `DS-FN-ADD-TASK` | `src/todo.py::add_task` | 関数 |", DELETE_TRACE)
        repo.after(SRC, "    TASKS.append(title)", "\n\n" + DELETE_DEF.rstrip("\n"))

    @staticmethod
    def earlier_rewrites_list(repo: Repo):
        repo.replace(REQ, LIST_ROW, NEW_LIST_ROW)
        repo.replace(DES, "| `DS-FN-LIST-TASKS` | list_tasks | タスクを登録順に返す |",
                     "| `DS-FN-LIST-TASKS` | list_tasks | タスクを新しい順に返す |")

    # ---- 止めないもの

    def test_unrelated_changes_pass_and_changed_lines_are_listed(self):
        version = change_doc("変更要件定義書", "| `RQ-FT-SHOW-VERSION` | 業務機能 | 版の表示 | `RQ-BK-TRACK` | [追加] |\n")
        repo = self.build(self.earlier_adds_delete, lambda r: r.append(SRC, "\n\ndef show_version():\n    return '1.0'\n"), version)
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("止める 0 件 / 警告 0 件", out)
        self.assertIn("要件定義書で変わった行: 1 行", out)
        self.assertIn("足された（3. 機能要件）: " + DELETE_ROW, out)

    def test_replacing_a_row_with_the_same_id_is_not_an_existing_add(self):
        rows = LIST_ROW + " [削除] |\n" + NEW_LIST_ROW + " [追加] |\n"
        repo = self.build(self.earlier_adds_delete, self.nothing, change_doc("変更要件定義書", rows))
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)

    def test_duplicate_rows_that_were_already_in_the_base_are_not_reported(self):
        repo = Repo(self.tmp)
        repo.append(TRACE, "| `DS-FN-ADD-TASK` | `src/todo.py::add_task` | 関数 |\n")
        repo.commit("base with a duplicate row")
        repo.git("checkout", "-q", "-b", "work")
        repo.put(self.CHANGE + "/change_requirements.md",
                 change_doc("変更要件定義書", "| `RQ-FT-SHOW-VERSION` | 業務機能 | 版の表示 | `RQ-BK-TRACK` | [追加] |\n"))
        repo.commit("later")
        repo.git("checkout", "-q", "main")
        self.earlier_adds_delete(repo)
        repo.commit("earlier")
        repo.git("checkout", "-q", "work")
        repo.git("merge", "-q", "main", "-m", "take in main")
        code, out = self.check(repo, "--change-dir", self.CHANGE)
        self.assertEqual(code, 0, out)

    # ---- 止めるもの

    # プロジェクトがリポジトリのサブフォルダでも、最上位と同じものを見つける
    def test_project_in_a_subfolder_gets_the_same_result(self):
        doc = change_doc("変更要件定義書", DELETE_ROW + " [追加] |\n")
        same = lambda r: r.append(SRC, "\n\n" + DELETE_DEF)  # noqa: E731
        outs = []
        for name in ("top", "repo/app"):
            root = self.tmp / name
            root.mkdir(parents=True)
            if name != "top":
                subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(root.parent), check=True)
            repo = self.build(self.earlier_adds_delete, self.nothing, doc, root=root)
            same(repo)
            repo.commit("same function again")
            code, out = self.check(repo)
            self.assertEqual(code, 1, out)
            outs.append([l for l in out.split("\n") if "分岐した点" not in l])
        self.assertIn("delete_task", "\n".join(outs[0]))
        self.assertEqual(outs[0], outs[1])

    def test_added_id_that_the_earlier_change_already_added_stops(self):
        repo = self.build(self.earlier_adds_delete, self.nothing, change_doc("変更要件定義書", DELETE_ROW + " [追加] |\n"))
        code, out = self.check(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("[追加] する ID が、正本に既にある（1 件）", out)
        self.assertIn("RQ-FT-DELETE-TASK（変更要件定義書が [追加]。docs/requirements.md に既にある）", out)
        self.assertIn("直し方: ", out)

    def test_deleted_and_cited_ids_that_the_earlier_change_removed_stop(self):
        def earlier(repo: Repo):
            repo.replace(REQ, LIST_ROW + "\n", "")
            repo.replace(REQ, "`RQ-FT-ADD-TASK`, `RQ-FT-LIST-TASKS`", "`RQ-FT-ADD-TASK`")
            repo.replace(DES, "| `DS-FN-LIST-TASKS` | list_tasks | タスクを登録順に返す |\n", "")
            repo.replace(DES, "| `DS-FN-LIST-TASKS` | `RQ-FT-LIST-TASKS` |\n", "")
        req = change_doc("変更要件定義書", "| `RQ-TS-FIRST-TASK` | シナリオ | 最初のタスクを出す | `RQ-FT-LIST-TASKS` | [追加] |\n")
        des = "# 変更設計書\n\n| DS-ID | 名前 | 責務 | 区分 |\n|---|---|---|---|\n| `DS-FN-LIST-TASKS` | list_tasks | タスクを登録順に返す | [削除] 置き換えるため |\n"
        repo = self.build(earlier, self.nothing, req, des)
        code, out = self.check(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("RQ-FT-LIST-TASKS（変更要件定義書が引用）", out)
        self.assertIn("DS-FN-LIST-TASKS（変更設計書が [削除]）", out)

    def test_id_touched_by_the_earlier_change_stops_when_rewritten_and_warns_when_cited(self):
        rewrite = "| [削除] `RQ-FT-LIST-TASKS`（deprecated） | 業務機能 | タスクの一覧（登録した順に出す） | 題名の順にするため |\n" \
                  "| [追加] `RQ-FT-LIST-TASKS` | 業務機能 | タスクの一覧（題名の順に出す） | `RQ-BK-TRACK` |\n"
        repo = self.build(self.earlier_rewrites_list, self.nothing, change_doc("変更要件定義書", rewrite))
        code, out = self.check(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("先に入った変更が触れた ID を、この変更も [追加]・[削除] する", out)
        self.assertIn("  - RQ-FT-LIST-TASKS", out)
        self.assertIn("消えた（3. 機能要件）: " + LIST_ROW, out)
        self.assertIn("足された（3. 機能要件）: " + NEW_LIST_ROW, out)

    def test_cited_id_touched_by_the_earlier_change_warns(self):
        cite = "| `RQ-TS-FIRST-TASK` | シナリオ | 一覧の最初のタスクを出す | `RQ-FT-LIST-TASKS` | [追加] |\n"
        repo = self.build(self.earlier_rewrites_list, self.nothing, change_doc("変更要件定義書", cite))
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("⚠ 警告: 先に入った変更が触れた ID を、この変更の [追加] の行が引用する（1 件）", out)
        self.assertIn("止める 0 件 / 警告 1 件", out)

    def test_screen_row_or_screen_image_changed_by_the_earlier_change_stops(self):
        rewrite = "| `RQ-UI-TASK-SCREEN` | タスクの画面 | 題名、登録ボタン | [削除] |\n| `RQ-UI-TASK-SCREEN` | タスクの画面 | 題名、期限、登録ボタン | [追加] |\n"
        earlier_changes = {
            "画面一覧の行": lambda r: r.replace(REQ, "| `RQ-UI-TASK-SCREEN` | タスクの画面 | 題名、登録ボタン |",
                                           "| `RQ-UI-TASK-SCREEN` | タスクの画面 | 題名、登録ボタン、移動ボタン |"),
            "画面イメージだけ": lambda r: r.replace(REQ, "| 題名 [ 登録 ]  |", "| 題名 [ 登録 ] [ 移動 ] |"),
        }
        for name, earlier in earlier_changes.items():
            with self.subTest(name):
                repo = self.build(earlier, self.nothing, change_doc("変更要件定義書", rewrite), root=self.tmp / name)
                code, out = self.check(repo)
                self.assertEqual(code, 1, out)
                self.assertIn("  - RQ-UI-TASK-SCREEN", out)

    def test_same_row_and_same_definition_left_twice_by_the_merge_stop(self):
        def later(repo: Repo):
            repo.append(TRACE, DELETE_TRACE + "\n")
            repo.append(SRC, "\n\n" + DELETE_DEF)
        des = "# 変更設計書\n\n| DS-ID | 名前 | 責務 | 区分 |\n|---|---|---|---|\n| `DS-FN-DELETE-TASK` | delete_task | 完了のタスクを消す | [追加] |\n"
        repo = self.build(self.earlier_adds_delete, later, change_doc("変更要件定義書", DELETE_ROW + " [追加] |\n"), des)
        self.assertEqual(repo.read(TRACE).count(DELETE_TRACE), 2)
        code, out = self.check(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("DS-FN-DELETE-TASK（対応表）", out)
        self.assertIn("src/todo.py の delete_task", out)
        self.assertIn("DS-FN-DELETE-TASK（変更設計書が [追加]。docs/detail_design.md に既にある）", out)

    def test_target_not_taken_in_stops_before_and_after_reflection(self):
        repo = self.build(self.earlier_rewrites_list, self.nothing, change_doc("変更要件定義書", DELETE_ROW + " [追加] |\n"), merge=False)
        code, out = self.check(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("既定のブランチを取り込んでいない（1 件）", out)
        repo.git("merge", "-q", "main", "-m", "take in main")
        self.assertEqual(self.check(repo, "--reflected")[0], 0)
        repo.git("checkout", "-q", "main")
        repo.append(REQ, "\n追記\n")
        repo.commit("another change entered main after the check")
        repo.git("checkout", "-q", "work")
        code, out = self.check(repo, "--reflected")
        self.assertEqual(code, 1, out)
        self.assertIn("検査のあいだに進んだ", out)

    def test_fork_point_is_kept_when_the_target_is_taken_in_twice(self):
        rewrite = LIST_ROW + " [削除] |\n" + "| `RQ-FT-LIST-TASKS` | 業務機能 | タスクの一覧（題名の順に出す） | `RQ-BK-TRACK` | [追加] |\n"
        repo = self.build(self.earlier_rewrites_list, self.nothing, change_doc("変更要件定義書", rewrite))
        repo.git("checkout", "-q", "main")
        repo.append(REQ, "\n追記\n")
        repo.commit("third change")
        repo.git("checkout", "-q", "work")
        repo.git("merge", "-q", "main", "-m", "take in main again")
        code, out = self.check(repo)
        self.assertEqual(code, 1, out)
        self.assertIn("  - RQ-FT-LIST-TASKS", out)

    # ---- 警告

    def test_call_to_a_function_of_a_touched_design_element_warns(self):
        cite = "| `RQ-FT-FIRST-TASK` | 業務機能 | 最初のタスクを出す | `RQ-BK-TRACK` | [追加] |\n"
        repo = self.build(self.earlier_rewrites_list, lambda r: r.append(SRC, "\n\ndef first_task():\n    return list_tasks()[0]\n"),
                          change_doc("変更要件定義書", cite))
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("DS-FN-LIST-TASKS の list_tasks: return list_tasks()[0]", out)

    def test_same_nonfunctional_requirement_cited_by_both_changes_warns(self):
        def earlier(repo: Repo):
            repo.put(".history/20261213-earlier/change_requirements.md",
                     change_doc("変更要件定義書", "| `RQ-FT-COUNT-TASKS` | 業務機能 | 件数（`RQ-NF-STARTUP-TIME` の内で 0.3 秒使う） | `RQ-BK-TRACK` | [追加] |\n"))
        mine = "| `RQ-FT-SHOW-VERSION` | 業務機能 | 版の表示（`RQ-NF-STARTUP-TIME` の内で 0.3 秒使う） | `RQ-BK-TRACK` | [追加] |\n"
        repo = self.build(earlier, self.nothing, change_doc("変更要件定義書", mine))
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("同じ非機能要件を、先に入った変更の文書とこの変更の文書の両方が引用する（1 件）", out)
        self.assertIn("  - RQ-NF-STARTUP-TIME", out)

    def test_row_whose_id_list_the_earlier_change_extended_warns_when_rewritten(self):
        def earlier(repo: Repo):
            repo.replace(REQ, "`RQ-FT-ADD-TASK`, `RQ-FT-LIST-TASKS` |", "`RQ-FT-ADD-TASK`, `RQ-FT-LIST-TASKS`, `RQ-FT-COUNT-TASKS` |")
        rows = "| `RQ-BK-TRACK` | `RQ-FT-ADD-TASK`, `RQ-FT-LIST-TASKS` | [削除] |\n" \
               "| `RQ-BK-TRACK` | `RQ-FT-ADD-TASK`, `RQ-FT-LIST-TASKS`, `RQ-FT-SHOW-VERSION` | [追加] |\n" \
               "| `RQ-FT-SHOW-VERSION` | 業務機能 | 版の表示 | `RQ-BK-TRACK` | [追加] |\n"
        repo = self.build(earlier, self.nothing, change_doc("変更要件定義書", rows))
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("  - RQ-BK-TRACK（RQ-FT-COUNT-TASKS）", out)

    # ---- 検査を飛ばすとき

    def test_skips_without_git_without_change_documents_and_on_the_target_branch(self):
        write(self.tmp, "plain/docs/requirements.md", BASE_REQ)
        code, out = run_script("parallel_change_checker.py", ["check"], cwd=self.tmp / "plain")
        self.assertEqual(code, 0, out)
        self.assertIn("検査を飛ばした: ", out)
        repo = Repo(self.tmp / "repo")
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("既定のブランチ（main）の上で作業している", out)
        repo.git("checkout", "-q", "-b", "work")
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("変更の文書が無い", out)

    def test_source_checks_are_skipped_without_the_scanner(self):
        repo = self.build(self.earlier_rewrites_list, lambda r: shutil.rmtree(str(r.root / "scripts")),
                          change_doc("変更要件定義書", "| `RQ-FT-SHOW-VERSION` | 業務機能 | 版の表示 | `RQ-BK-TRACK` | [追加] |\n"))
        code, out = self.check(repo)
        self.assertEqual(code, 0, out)
        self.assertIn("ソースの検査は飛ばした", out)

    # ---- 進行中のほかの変更の一覧

    def test_others_lists_unmerged_branches_and_overlaps(self):
        rewrite = LIST_ROW + " [削除] |\n" + "| `RQ-FT-LIST-TASKS` | 業務機能 | タスクの一覧（題名の順に出す） | `RQ-BK-TRACK` | [追加] |\n"
        repo = self.build(self.earlier_adds_delete, self.nothing, change_doc("変更要件定義書", rewrite))
        repo.git("checkout", "-q", "-b", "other", "main")
        repo.put(".history/20261213-other/change_requirements.md", change_doc(
            "変更要件定義書", LIST_ROW + " [削除] |\n" + NEW_LIST_ROW + " [追加] |\n"
            "| `RQ-TS-NEWEST` | シナリオ | 新しい順（`RQ-NF-STARTUP-TIME`） | `RQ-FT-ADD-TASK` | [追加] |\n"))
        repo.commit("other change, not merged")
        repo.git("checkout", "-q", "work")
        code, out = run_script("parallel_change_checker.py", ["others", "--target", "main"], cwd=repo.root)
        self.assertEqual(code, 0, out)
        self.assertIn("- ブランチ other の変更 .history/20261213-other: [追加]・[削除] する ID 2 個", out)
        self.assertIn("重なり（両方が [追加]・[削除] する）: RQ-FT-LIST-TASKS", out)
        self.assertIn("進行中のほかの変更: 1 件 / この変更との重なり: 1 件", out)
        self.assertNotIn("20261213-later", out.split("この変更: ")[1].split("\n", 1)[1])
        repo.git("checkout", "-q", "main")
        (repo.root / "docs" / "active_change").unlink() if (repo.root / "docs" / "active_change").exists() else None
        code, out = run_script("parallel_change_checker.py", ["others", "--target", "main"], cwd=repo.root)
        self.assertEqual(code, 0, out)
        self.assertIn("この変更: （変更の文書はまだ無い）", out)
        self.assertIn("RQ-FT-LIST-TASKS、RQ-TS-NEWEST", out)
        self.assertIn("ブランチ work の変更 .history/20261213-later", out)

    def test_others_skips_outside_git(self):
        code, out = run_script("parallel_change_checker.py", ["others"], cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertIn("検査を飛ばした: ", out)


if __name__ == "__main__":
    unittest.main()
