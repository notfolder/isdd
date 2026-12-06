"""tree_sitter_probe.py（言語のパッケージに定義を拾う問い合わせがあるかを、入れる前に確かめる）のテスト。ネットワークは使わない"""
import io
import tarfile
import unittest
import zipfile

from helpers import TempDirMixin, run_script


def wheel(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, body in files.items():
            z.writestr(name, body)
    return buf.getvalue()


def sdist(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, body in files.items():
            info = tarfile.TarInfo(name)
            data = body.encode()
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class TreeSitterProbeTest(TempDirMixin, unittest.TestCase):
    def probe(self, name, data):
        (self.tmp / name).write_bytes(data)
        return run_script("tree_sitter_probe.py", ["--file", name], cwd=self.tmp)

    # queries/tags.scm か TAGS_QUERY が入っていれば「使える」（終了コード 0）
    def test_package_with_tags_is_usable(self):
        code, out = self.probe("a.whl", wheel({"tree_sitter_zz/__init__.py": "", "tree_sitter_zz/queries/tags.scm": "(x) @definition.function"}))
        self.assertEqual(code, 0, out)
        self.assertIn("使える", out)
        code, out = self.probe("b.whl", wheel({"tree_sitter_zz/__init__.py": "TAGS_QUERY = '(x)'"}))
        self.assertEqual(code, 0, out)
        code, out = self.probe("c.tar.gz", sdist({"zz-1.0/queries/tags.scm": "(x)"}))
        self.assertEqual(code, 0, out)

    # 入っていなければ「使えない」（終了コード 1）。使わないと記録するよう案内する
    def test_package_without_tags_is_not_usable(self):
        code, out = self.probe("a.whl", wheel({"tree_sitter_zz/__init__.py": "", "tree_sitter_zz/queries/highlights.scm": "(x)"}))
        self.assertEqual(code, 1, out)
        self.assertIn("使えない", out)
        self.assertIn("unused", out)

    # 読めないファイル・無いファイルは「確かめられない」（終了コード 2）
    def test_unreadable_file_is_unknown(self):
        code, out = self.probe("a.whl", b"not a zip")
        self.assertEqual(code, 2, out)
        code, out = run_script("tree_sitter_probe.py", ["--file", "none.whl"], cwd=self.tmp)
        self.assertEqual(code, 2, out)


if __name__ == "__main__":
    unittest.main()
