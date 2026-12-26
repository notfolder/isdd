#!/usr/bin/env python3
"""
unittest を実行して JUnit XML を書く（標準ライブラリだけ）。pytest が無い Python プロジェクトの E2E 用。

使用方法:
  python3 scripts/isdd/unittest_junit.py -s e2e -o e2e/results/e2e.xml [-p "test*.py"] [-t <トップレベル>]

  -s: テストを探すディレクトリ（既定 e2e）。-p: ファイル名のパターン（既定 test*.py）。
  -t: インポートの基準ディレクトリ（既定は -s と同じ。pytest と同じ "e2e.test_x" の classname にしたいときは "." を渡す）。
  -o: 出力先の JUnit XML（既定 <テストディレクトリ>/results/e2e.xml）。親ディレクトリは作る。

testcase の classname はモジュール名とクラス名（例: "e2e.test_order.OrderTest"）、name はテストメソッド名。
  python3 scripts/isdd/unittest_junit.py -t . --xml-dir <出力先のディレクトリ> --files e2e/test_a.py e2e/test_b.py
      e2e_run.py が呼ぶ形。1 つのプロセスでファイルを順に流し、1 ファイル終わるたびに、そのファイルの XML を書く。

クラスやモジュールの準備（setUpClass・setUpModule）の失敗と、subTest の失敗も、失敗した testcase として書く。
INT か TERM で止められたら、-o の XML にはそこまでの結果を書く。--files では、流しかけのファイルの XML は書かない。
終了コードは、全件通過なら 0、失敗・エラーがあれば 1（acceptance_checker.py は XML を読むので終了コードに依存しない）。
"""

import argparse
import os
import re
import signal
import sys
import time
import traceback
import unittest
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

sys.dont_write_bytecode = True  # プロジェクトの scripts/isdd/ に __pycache__ を作らない（コミットに混ざるため）
XML_BAD = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')  # XML に書けない文字


class Stopped(BaseException):
    """INT・TERM で止められた。KeyboardInterrupt だと unittest が tearDown を呼ばないので、別の例外にする"""


class Stopper:
    """止める指示を受けたら、いまのテストを打ち切り、後片付けを通してから残りを流さずに終わる"""
    got = False
    result = None

    @classmethod
    def on_signal(cls, _sig, _frame):
        if cls.got:
            raise KeyboardInterrupt   # 2 回目は、後片付けも打ち切る
        cls.got = True
        if cls.result is not None:
            cls.result.shouldStop = True
        raise Stopped


def identity(test):
    """(classname, name)。準備の失敗と、読み込めなかったテストファイルは、そのクラスかモジュールの名前にする"""
    test = getattr(test, "test_case", test)  # subTest
    if hasattr(test, "_testMethodName"):
        name = test._testMethodName
        if type(test).__name__ == "_FailedTest":
            return name, "(import)"
        return f"{type(test).__module__}.{type(test).__name__}", name
    m = re.fullmatch(r"(\w+) \((.+)\)", str(test))   # "setUpClass (e2e.test_x.TestFoo)"
    return (m.group(2), m.group(1)) if m else (type(test).__module__, str(test))


class JUnitResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = []  # (classname, name, status, message, elapsed)
        self._start = {}

    def startTest(self, test):
        self._start[test] = time.time()
        super().startTest(test)

    def _record(self, test, status, message=""):
        elapsed = time.time() - self._start.get(test, time.time())
        classname, name = identity(test)
        self.cases.append((classname, name, status, message, elapsed))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failure", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", self._exc_info_to_string(err, test))

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            status = "failure" if issubclass(err[0], test.failureException) else "error"
            self._record(test, status, f"{subtest}\n" + self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped", reason)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "pass")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "failure", "unexpected success")


def write_xml(path: Path, cases, elapsed: float, timestamp: str) -> None:
    failures = sum(1 for c in cases if c[2] == "failure")
    errors = sum(1 for c in cases if c[2] == "error")
    skipped = sum(1 for c in cases if c[2] == "skipped")
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             f'<testsuites><testsuite name="unittest" tests="{len(cases)}" failures="{failures}" errors="{errors}" '
             f'skipped="{skipped}" time="{elapsed:.3f}" timestamp={quoteattr(timestamp)}>']
    for classname, name, status, message, sec in cases:
        head = f'<testcase classname={quoteattr(classname)} name={quoteattr(name)} time="{sec:.3f}"'
        if status == "pass":
            lines.append(head + "/>")
        else:
            message = XML_BAD.sub('?', message)
            lines.append(head + f"><{status} message={quoteattr(message.splitlines()[0] if message else status)}>{escape(message)}</{status}></testcase>")
    lines.append("</testsuite></testsuites>")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")   # 書きかけの XML を読ませない
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(path))


def run_suite(suite, out: Path, keep_partial: bool) -> bool:
    timestamp = datetime.now().isoformat()
    started = time.time()
    holder = []

    def make_result(*args, **kwargs):
        holder.append(JUnitResult(*args, **kwargs))
        Stopper.result = holder[-1]
        return holder[-1]

    try:
        result = unittest.TextTestRunner(resultclass=make_result, verbosity=1).run(suite)
        if Stopper.got:
            raise Stopped
    except BaseException:
        if keep_partial and holder and holder[0].cases:
            write_xml(out, holder[0].cases, time.time() - started, timestamp)
            print(f"途中で止まったので、そこまでの結果を書いた: {out}（{len(holder[0].cases)} 件）")
        raise
    write_xml(out, result.cases, time.time() - started, timestamp)
    print(f"JUnit XML: {out}（{len(result.cases)} 件）", flush=True)
    return result.wasSuccessful()


def run_files(files, xml_dir: Path, start_dir: str, top: Path) -> bool:
    """テストファイルを 1 つずつ読み込んで流す。共通コードが持つ状態（起動したサーバーなど）は、同じプロセスなので次のファイルでも使える"""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import e2e_state
    sys.path.insert(0, str(top))
    ok = True
    for rel in files:
        module = ".".join(Path(rel).resolve().relative_to(top).with_suffix("").parts)
        out = xml_dir / e2e_state.result_name(rel, start_dir)
        try:
            suite = unittest.defaultTestLoader.loadTestsFromName(module)
        except unittest.SkipTest as e:
            write_xml(out, [(module, "(import)", "skipped", str(e), 0.0)], 0.0, datetime.now().isoformat())
            continue
        except (Exception, SystemExit):   # 読み込みの失敗は、そのファイルの失敗にして、次のファイルへ進む
            traceback.print_exc()
            write_xml(out, [(module, "(import)", "error", traceback.format_exc(), 0.0)], 0.0, datetime.now().isoformat())
            ok = False
            continue
        ok = run_suite(suite, out, keep_partial=False) and ok
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="unittest を実行して JUnit XML を書く")
    parser.add_argument("-s", "--start-dir", default="e2e")
    parser.add_argument("-p", "--pattern", default="test*.py")
    parser.add_argument("-t", "--top-level-dir", default=None)
    parser.add_argument("-o", "--output", default=None)
    parser.add_argument("--files", nargs="+", default=None)
    parser.add_argument("--xml-dir", default=None)
    args = parser.parse_args()
    for sig in (signal.SIGINT, signal.SIGTERM) + ((signal.SIGHUP,) if hasattr(signal, "SIGHUP") else ()):
        if signal.getsignal(sig) != signal.SIG_IGN:
            signal.signal(sig, Stopper.on_signal)
    try:
        if args.files:
            top = Path(args.top_level_dir or args.start_dir).resolve()
            ok = run_files(args.files, Path(args.xml_dir or Path(args.start_dir) / "results"), args.start_dir, top)
        else:
            out = Path(args.output) if args.output else Path(args.start_dir) / "results" / "e2e.xml"
            suite = unittest.defaultTestLoader.discover(args.start_dir, pattern=args.pattern, top_level_dir=args.top_level_dir)
            ok = run_suite(suite, out, keep_partial=True)
    except (Stopped, KeyboardInterrupt):
        print("止められた", file=sys.stderr)
        return 130
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
