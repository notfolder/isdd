"""e2e_isolated.py の単体テスト（design-chapters.md 8-4「認証情報の無い複製で回す」の規則から書く）"""

import os
import subprocess
import sys
import unittest

from helpers import SCRIPTS, TempDirMixin, write

RUNNER = str(SCRIPTS / "e2e_isolated.py")

# 複製の中で動く「E2E」。見えるファイルと環境変数を結果のファイルに書き出す
PROBE = """
import os, sys
from pathlib import Path
seen = {
    "env_file": Path(".env").exists(),
    "tracked": Path("src/app.py").exists(),
    "untracked": Path("src/new.py").exists(),
    "ignored_dir": Path("data/cache.txt").exists(),
    "carried": Path("deps/lib.txt").exists(),
    "secret": os.environ.get("SUPPLIER_CLIENT_SECRET", ""),
    "mode": os.environ.get("E2E_MODE", ""),
    "passed": os.environ.get("PASS_ME", ""),
    "cwd_is_copy": "isdd-e2e-" in os.getcwd(),
}
Path("e2e/results").mkdir(parents=True, exist_ok=True)
Path("e2e/results/e2e.xml").write_text("<testsuite>" + repr(seen) + "</testsuite>")
sys.exit(int(os.environ.get("EXIT_WITH", "0")))
"""


class E2eIsolatedTest(TempDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com"] + list(a),
                                        cwd=self.tmp, capture_output=True, text=True, check=True)
        write(self.tmp, ".gitignore", ".env\ndata/\ndeps/\ne2e/results/\n")
        write(self.tmp, "src/app.py", "x = 1\n")
        write(self.tmp, "e2e/probe.py", PROBE)
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        write(self.tmp, ".env", "SUPPLIER_CLIENT_SECRET=real\n")
        write(self.tmp, "data/cache.txt", "x\n")
        write(self.tmp, "deps/lib.txt", "x\n")
        write(self.tmp, "src/new.py", "y = 2\n")          # まだコミットしていない、無視されていないファイル

    def run_runner(self, *opts, env=None):
        full_env = {**os.environ, "SUPPLIER_CLIENT_SECRET": "real", "PASS_ME": "yes", **(env or {})}
        proc = subprocess.run([sys.executable, RUNNER, *opts, "--", sys.executable, "e2e/probe.py"],
                              cwd=self.tmp, capture_output=True, text=True, env=full_env)
        result = self.tmp / "e2e" / "results" / "e2e.xml"
        seen = eval(result.read_text()[len("<testsuite>"):-len("</testsuite>")]) if result.exists() else None
        return proc.returncode, proc.stdout + proc.stderr, seen

    # git に入るファイルと未コミットのファイルは複製し、無視しているファイル（.env など）は複製しない。結果は元へ戻す
    def test_copies_only_unignored_files_and_returns_results(self):
        code, out, seen = self.run_runner()
        self.assertEqual(code, 0, out)
        self.assertEqual((seen["tracked"], seen["untracked"], seen["env_file"], seen["ignored_dir"], seen["carried"]),
                         (True, True, False, False, False), seen)
        self.assertTrue(seen["cwd_is_copy"])
        self.assertIn("結果を戻した: e2e/results/e2e.xml", out)
        import json
        record = json.loads((self.tmp / "e2e" / "results" / "isolated_run.json").read_text())
        self.assertEqual(record["exit_code"], 0)
        self.assertNotIn("SUPPLIER_CLIENT_SECRET", record["env"])

    # 環境変数は、名前を挙げたものだけを渡す
    def test_passes_only_named_environment_variables(self):
        code, out, seen = self.run_runner("--env", "E2E_MODE=mock", "--env", "PASS_ME", "--env", "NOT_SET")
        self.assertEqual(code, 0, out)
        self.assertEqual((seen["secret"], seen["mode"], seen["passed"]), ("", "mock", "yes"), seen)
        self.assertIn("渡す環境変数に値が無い: NOT_SET", out)

    # 引き継ぐフォルダ（依存パッケージなど）は、名前を挙げたものだけ複製から見える
    def test_carried_directory_is_visible(self):
        code, out, seen = self.run_runner("--carry", "deps", "--carry", "missing")
        self.assertEqual(code, 0, out)
        self.assertTrue(seen["carried"])
        self.assertIn("引き継ぐフォルダが無い: missing", out)

    # コマンドの終了コードをそのまま返し、失敗したときも結果を戻す
    def test_returns_command_exit_code(self):
        code, out, seen = self.run_runner("--env", "EXIT_WITH=3")
        self.assertEqual(code, 3, out)
        self.assertIsNotNone(seen)
        self.assertIn("認証情報か、git に入っていないファイルに頼っています", out)

    def test_not_a_git_repository_is_an_error(self):
        import shutil
        shutil.rmtree(self.tmp / ".git")
        code, out, _ = self.run_runner()
        self.assertEqual(code, 2, out)
        self.assertIn("git のリポジトリではない", out)


if __name__ == "__main__":
    unittest.main()
