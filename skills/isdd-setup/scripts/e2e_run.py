#!/usr/bin/env python3
"""E2E を流す入口。要るテストファイルだけを流し、1 ファイル終わるたびに結果を残す

使い方（プロジェクトのルートで）:
  python3 scripts/isdd/e2e_run.py                 不合格・未実行・要再実行のテストファイルだけを流す。途中で止めても、
                                                  終わったファイルの結果は残り、同じコマンドで続きから流れる
  python3 scripts/isdd/e2e_run.py e2e/test_a.py   挙げたテストファイルだけを流す（グロブも書ける。有効な合格があっても流す）
  python3 scripts/isdd/e2e_run.py --all           「毎回」のテストを、有効な合格があっても全部流す（途中で止めたら、同じ指定で続きから）
  python3 scripts/isdd/e2e_run.py --release       設計書 8-2 で「公開前」に分けたテストを流す（本物の宛先への送信や実機の操作を
                                                  含むことがある。ユーザーが流すと言ったときだけ使う）
  --plan を足すと、流さずに、対象・理由・終了見込みだけを出す

設定（scripts/isdd/e2e_run.json。中身は設計書 8-4 に合わせる）:
  command          E2E の実行コマンド。次の印が置き換わる
                     {file}     テストファイルのパス。書くと、1 ファイルに 1 回ずつ実行する
                     {stem}     テストファイルの名前（フォルダと拡張子を除く。クラス名で選ぶ実行器のため）
                     {xml}      結果の XML のパス（JUnit XML か NUnit 3 形式）
                     {files} と {xml_dir}   対象を全部渡して 1 回だけ実行する。1 ファイル終わるたびに {xml_dir} へ XML を書く
                                実行器（同梱の unittest_junit.py）のためのもの
                   {file} も {xml_dir} も無ければ、まとめて 1 回流して最後に記録する（途中で止めると、全部やり直しになる）
  release_command  「公開前」のテストの実行コマンド。空なら command を使う
  release_tests    「公開前」のテストファイルのグロブ（対応表で DS-TS に結んでいないものを分けるとき）
  isolated         外部連携があるとき、認証情報の無い複製で流す設定 {"carry": ["node_modules"], "env": ["E2E_MODE=mock"]}
                   （意味は e2e_isolated.py の --carry と --env）。null なら作業中のフォルダで流す。「公開前」は複製を使わない
  lower_commands   設計書 8-1 の単体テストと結合テストの実行コマンドの一覧。{xml} か、{xml_dir}（XML を何枚も書く実行器）へ結果を書く。
                   コードが変わっていれば、E2E の前に全部を流す。落ちたら E2E は流さない（直すと E2E も流し直しになるため）
  tests            名前の形でテストファイルと分からないもののグロブ

  例: python3 scripts/isdd/unittest_junit.py -s e2e -t . --xml-dir {xml_dir} --files {files}
      python3 -m pytest {file} --junitxml={xml}
      PLAYWRIGHT_JUNIT_OUTPUT_FILE={xml} npx playwright test {file} --reporter=junit
      dotnet test e2e --filter FullyQualifiedName~{stem} --logger "junit;LogFilePath=$PWD/{xml}"
  パスはプロジェクトのルートからの相対。別のフォルダを基準に読む実行器（dotnet test など）には $PWD/ を付ける

終了コード: 0 流したテストが全部合格（流すものが無いときも） / 1 不合格か、結果の無いものがある / 2 設定か指定の誤り、ほかで実行中 /
           130・143 途中で止められた
"""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

sys.dont_write_bytecode = True  # プロジェクトの scripts/isdd/ に __pycache__ を作らない（コミットに混ざるため）
sys.path.insert(0, str(Path(__file__).resolve().parent))
import acceptance_checker  # noqa: E402
import e2e_state  # noqa: E402
import isdd_targets  # noqa: E402

PART_DIR = '.run'          # 流している間の XML の置き場所。終わったものだけを results/ の直下へ移す
LOCK_NAME = 'e2e_run.lock'
NO_XML_LIMIT = 3


def lock(path: Path):
    """2 つ同時に流さないための鍵。プロセスが終われば外れる。取れなければ None"""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(str(path), 'a+')
    try:
        if os.name == 'posix':
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        return None
    return handle


class Runner:
    def __init__(self, root: Path, config: dict, scope: e2e_state.Scope, impact: e2e_state.Impact, record: dict, e2e_dir: str,
                 release: bool, full: bool):
        self.root = root
        self.scope = scope
        self.impact = impact
        self.record = record
        self.e2e_dir = e2e_dir
        self.results = root / e2e_dir / 'results'
        self.part = f'{e2e_dir}/results/{PART_DIR}'
        self.release = release
        self.full = full
        self.command = (release and config.get('release_command')) or config.get('command') or ''
        self.isolated = None if release else config.get('isolated')
        self.work = root          # テストを動かすフォルダ
        self.env: Optional[Dict[str, str]] = None
        self.carried: Tuple[str, ...] = ()
        self.copied = False
        self.any_failed = False
        self.run_id = time.time()   # 同じ 1 回の実行で流したファイルを見分ける
        self.seen: Dict[str, Tuple[int, int]] = {}
        self.before: Dict[str, str] = {}
        self.clock = time.time()
        self.done = 0
        self.total = 0
        self.bad: List[str] = []
        self.left = 0.0
        self.lower: List[str] = []                       # 流す単体テスト・結合テストのコマンド
        self.lower_scope: Optional[e2e_state.LowerScope] = None

    # --- 記録 ---

    def prints(self) -> Dict[str, str]:
        """テストが見ているファイルの中身の指紋。複製で流すときは、複製したあとに変わりうるのは、リンクで引き継いだフォルダだけ"""
        now = e2e_state.fingerprint(self.root, self.scope.files(self.root))
        if not self.copied:
            return now
        fixed = {p: h for p, h in self.before.items() if not p.startswith(self.carried)} if self.carried else self.before
        return {**fixed, **{p: h for p, h in now.items() if self.carried and p.startswith(self.carried)}}

    def finish(self, test: str, part_xml: Optional[Path], code: int, shared_xml: str = '') -> bool:
        """1 つのテストファイルの結果を残す。code は、このファイルだけの終了コード（分からなければ 0）"""
        now = time.time()
        after = self.prints()
        during = self.impact.causes(test, e2e_state.changed_paths(self.before, after))
        name, cases = shared_xml, []
        if part_xml is not None and part_xml.is_file():
            cases = acceptance_checker.read_junit([part_xml])
            own, foreign = acceptance_checker.own_cases(test, cases, [test, ''] if shared_xml else [test], self.impact.test_files)
            cases = own + ([] if shared_xml else [c for c in foreign if c.status == 'fail'])
            if not shared_xml:
                name = e2e_state.result_name(test, self.e2e_dir)
                self.results.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(part_xml), str(self.results / name))
                part_xml.unlink()
        failed = sorted({f'{c.classname}.{c.name}'.strip('.') for c in cases if c.status == 'fail'})
        if code and not failed:
            failed = [f'（終了コード {code}）']
        counts = {s: sum(1 for c in cases if c.status == s) for s in ('pass', 'fail', 'skip')}
        old = self.record['files'].get(test)
        fails: Dict[str, int] = {}
        if old and not old.get('during') and old['snapshot'] in self.record['snapshots']:
            changed = e2e_state.changed_paths(self.record['snapshots'][old['snapshot']], self.before)
            if not self.impact.causes(test, changed):   # 同じ中身で流し直した
                fails = dict(old.get('fails') or {})
        for f in failed:
            fails[f] = fails.get(f, 0) + 1
        self.record['files'][test] = {
            'xml': name, 'xml_hash': e2e_state.file_hash(self.results / name) if name else '',
            'snapshot': e2e_state.add_snapshot(self.record, self.before), 'started': self.clock,
            'seconds': round(now - self.clock, 1), 'exit_code': code, 'counts': counts, 'failed': failed, 'fails': fails, 'during': during,
            'isolated': self.copied, 'run': self.run_id,
        }
        if self.full and self.record.get('full') and test not in self.record['full']['done']:
            self.record['full']['done'].append(test)
        e2e_state.save_record(self.results, self.record)
        self.done += 1
        self.left = max(0.0, self.left - self.estimates.get(test, 0))
        ok = not failed and not during and counts['skip'] == 0 and counts['pass'] > 0
        what = '不合格' if failed else '流している間にコードが変わった（流し直す）' if during else 'テストが 1 件も無い' if not cases \
            else 'skip がある（未実行として扱う）' if counts['skip'] else '合格'
        rest = f"、残り {self.total - self.done} ファイル" + (f"、{e2e_state.clock(self.left)} ごろ終わる見込み" if self.left and self.done < self.total else '')
        print(f"[{self.done}/{self.total}] {test}: {what}（{len(cases)} 件、{e2e_state.duration(now - self.clock)}{rest}）", flush=True)
        for f in failed[:10]:
            print(f"    不合格: {f}")
        if during:
            print(f"    変わったファイル: {', '.join(during[:5])}")
        self.any_failed = self.any_failed or bool(failed)
        if not ok:
            self.bad.append(test)
        self.before, self.clock = after, now
        return bool(cases)

    def bring_back(self, code: int) -> None:
        """複製で流しているとき、結果のフォルダのほかのファイル（ログなど）と実行の記録を、元のフォルダへ戻す"""
        if not self.copied:
            return
        import e2e_isolated
        e2e_isolated.collect_results(self.work, self.root, f'{self.e2e_dir}/results', self.seen)
        shutil.rmtree(str(self.root / self.part), ignore_errors=True)
        e2e_isolated.write_run_record(self.root, f'{self.e2e_dir}/results', self.command, code, self.env or {})

    # --- 実行 ---

    def fill(self, tests: List[str], xml: str) -> str:
        quote = shlex.quote if os.name == 'posix' else (lambda s: subprocess.list2cmdline([s]))
        out = self.command
        for mark, value in (('{files}', ' '.join(quote(t) for t in tests)), ('{file}', quote(tests[0])),
                            ('{stem}', quote(Path(tests[0]).name.split('.', 1)[0])), ('{xml_dir}', quote(self.part)), ('{xml}', quote(xml))):
            out = out.replace(mark, value)
        return out

    def child(self, tests: List[str], xml: str, tick=None) -> Tuple[int, Optional[int]]:
        (self.work / self.part).mkdir(parents=True, exist_ok=True)
        return e2e_state.run_child(self.fill(tests, xml), str(self.work), self.env, shell=True, tick=tick)

    def run_lower(self, base: Dict[str, str]) -> int:
        """単体テストと結合テストを全部流す。全部合格なら 0、落ちたら 1、結果が無ければ 2。base は、流す前のファイルの中身の指紋"""
        start = time.time()
        old = self.record.get('lower')
        entry = {'commands': self.lower, 'snapshot': '', 'started': start, 'xml': {}, 'exit_codes': [], 'isolated': self.copied, 'run': self.run_id,
                 'counts': {}, 'failed': [], 'fails': {}, 'during': []}
        cases: List[acceptance_checker.TestCase] = []
        for n, command in enumerate(self.lower, 1):
            folder = f'{self.part}/lower-{n}'
            (self.work / folder).mkdir(parents=True, exist_ok=True)
            quote = shlex.quote if os.name == 'posix' else (lambda s: subprocess.list2cmdline([s]))
            line = command.replace('{xml_dir}', quote(folder)).replace('{xml}', quote(f'{folder}/result.xml'))
            code, stopped = e2e_state.run_child(line, str(self.work), self.env, shell=True)
            if stopped:
                self.bring_back(code)
                return 128 + stopped
            found = sorted((self.work / folder).rglob('*.xml'))
            if not found:
                print(f"\n✗ 単体テスト・結合テストの結果の XML ができていません（終了コード {code}）。{e2e_state.CONFIG.as_posix()} の lower_commands が、"
                      f"{{xml}} か {{xml_dir}} へ JUnit XML を書くかを確かめてください。実行したコマンド: {command}")
                self.bring_back(code)
                return 2
            mine = []
            for i, path in enumerate(found, 1):
                name = f'run-lower-{n}-{i}.xml'
                shutil.copy2(str(path), str(self.results / name))
                entry['xml'][name] = e2e_state.file_hash(self.results / name)
                mine += acceptance_checker.read_junit([self.results / name])
            entry['exit_codes'].append(code)
            if code and not any(c.status == 'fail' for c in mine):
                entry['failed'].append(f'（終了コード {code}）{command}')
            cases += mine
        after = e2e_state.fingerprint(self.root, self.lower_scope.files(self.root))
        entry['during'] = e2e_state.changed_paths(base, after)
        entry['failed'] += sorted({f'{c.classname}.{c.name}'.strip('.') for c in cases if c.status == 'fail'})
        entry['counts'] = {s: sum(1 for c in cases if c.status == s) for s in ('pass', 'fail', 'skip')}
        entry['seconds'] = round(time.time() - start, 1)
        fails = dict(old.get('fails') or {}) if old and not old['during'] and self.record['snapshots'].get(old['snapshot']) == base else {}
        for name in entry['failed']:
            fails[name] = fails.get(name, 0) + 1
        entry['fails'] = fails
        entry['snapshot'] = e2e_state.add_snapshot(self.record, base)
        self.record['lower'] = entry
        e2e_state.save_record(self.results, self.record)
        self.bring_back(1 if entry['failed'] else 0)
        what = '不合格' if entry['failed'] else '流している間にコードが変わった（流し直す）' if entry['during'] \
            else '合格' if entry['counts']['pass'] else 'テストが 1 件も無い'
        print(f"[単体・結合] {what}（{len(cases)} 件、{e2e_state.duration(entry['seconds'])}）", flush=True)
        for name in entry['failed'][:10]:
            print(f"    不合格: {name}")
        if len(entry['failed']) > 10:
            print(f"    ほか {len(entry['failed']) - 10} 件")
        if entry['during']:
            print(f"    変わったファイル: {', '.join(entry['during'][:5])}")
        return 0 if what == '合格' else 1

    def run_each(self, tests: List[str]) -> int:
        waiting: List[Tuple[str, int, float]] = []   # XML の無かったファイル。ほかのファイルで XML ができれば、設定の誤りではない
        wrote = any(f['xml'] for f in self.record['files'].values())   # 前に XML ができていれば、設定の誤りではない
        for test in tests:
            start = self.clock = time.time()
            xml = f'{self.part}/{e2e_state.result_name(test, self.e2e_dir)}'
            code, stopped = self.child([test], xml)
            path = self.work / xml
            if stopped:
                self.bring_back(code)
                return 128 + stopped
            wrote = wrote or path.is_file()
            if not path.is_file():
                waiting.append((test, code, start))
                if code in (126, 127) or (not wrote and len(waiting) >= NO_XML_LIMIT):
                    self.bring_back(code)
                    return self.no_xml(code)
            if wrote:
                for late, late_code, at in waiting:
                    self.clock = at
                    self.finish(late, None, late_code)
                waiting = []
            if path.is_file():
                self.clock = start
                self.finish(test, path, code)
            self.bring_back(code)
        return self.no_xml(waiting[-1][1]) if waiting else 0

    def run_stream(self, tests: List[str]) -> int:
        waiting: List[Tuple[str, int]] = []   # 結果を 1 つも出さずにプロセスを落としたファイル
        wrote = any(f['xml'] for f in self.record['files'].values())   # 前に XML ができていれば、設定の誤りではない
        while tests:
            pending, code, stopped = self.stream_once(tests)
            self.bring_back(code)
            if stopped:
                return 128 + stopped
            wrote = wrote or len(pending) < len(tests)
            if pending and code:        # 途中でプロセスが落ちた。落ちたのは、まだ結果の無い先頭のファイル。残りは新しいプロセスで流す
                waiting.append((pending.pop(0), code))
            if not wrote and (code in (0, 2, 126, 127) or len(waiting) >= NO_XML_LIMIT or not pending):
                return self.no_xml(code)
            if wrote:
                for late, late_code in waiting:
                    self.clock = time.time()
                    self.finish(late, None, late_code)
                waiting = []
            if pending and not code:
                print(f"結果の出ていないテストファイルが {len(pending)} 件ある（実行器が XML を書かずに終わった）: {', '.join(pending[:5])}")
                self.bad.extend(pending)
                return 0
            tests = pending
        return 0

    def stream_once(self, tests: List[str]) -> Tuple[List[str], int, Optional[int]]:
        """1 つのプロセスで流す。(結果の無いファイル, 終了コード, 止められた信号)"""
        pending = list(tests)
        # 読み込んだコードと起動したサーバーは、プロセスが終わるまで古いままなので、どのファイルも、プロセスを始める前の中身と比べる
        base = self.before = self.prints()
        started = time.time()
        failed_before, self.any_failed = self.any_failed, False

        def harvest() -> None:
            nonlocal started
            for test in list(pending):
                path = self.work / self.part / e2e_state.result_name(test, self.e2e_dir)
                if path.is_file():
                    pending.remove(test)
                    ended = path.stat().st_mtime
                    self.before, self.clock = base, started
                    self.finish(test, path, 0)
                    started = ended
                    self.bring_back(0)

        code, stopped = self.child(tests, '', tick=harvest)
        harvest()
        if code and not stopped and not pending and not self.any_failed:
            # 全部の結果に失敗が無いのに、終了コードだけ 0 でない。どのファイルのせいか分からないので、全部を不合格にする
            label = f'（終了コード {code}）'
            print(f"失敗したテストは無いが、終了コードが {code} なので、流した {len(tests)} ファイルを不合格にする（終わりの処理で落ちていないかを確かめる）")
            for test in tests:
                entry = self.record['files'][test]
                entry['exit_code'], entry['failed'] = code, [label]
                entry['fails'] = {**entry['fails'], label: entry['fails'].get(label, 0) + 1}
            self.bad = sorted(set(self.bad) | set(tests))
            e2e_state.save_record(self.results, self.record)
        self.any_failed = self.any_failed or failed_before
        return pending, code, stopped

    def run_batch(self, tests: List[str]) -> int:
        name = f'run-batch-{time.time_ns()}.xml'
        start = time.time()
        code, stopped = self.child(tests, f'{self.part}/{name}')
        path = self.work / self.part / name
        if stopped or not path.is_file():
            self.bring_back(code)
            return 128 + stopped if stopped else self.no_xml(code)
        shutil.copy2(str(path), str(self.results / name))
        cases = acceptance_checker.read_junit([path])
        any_fail = any(c.status == 'fail' for c in cases)
        if '{files}' not in self.command:   # 対象のほかのテストも流れた
            more = [t for t in self.impact.test_files if t not in tests and any(c.matches_file(t) for c in cases)]
            tests, self.total = tests + more, self.total + len(more)
        before = self.before
        for test in tests:
            self.clock, self.before = start, before
            self.finish(test, path, 0 if any_fail else code, shared_xml=name)
        path.unlink()
        self.bring_back(code)
        return 0

    def no_xml(self, code: int) -> int:
        print(f"\n✗ 結果の XML ができていません（終了コード {code}）。{e2e_state.CONFIG.as_posix()} の command が、{{xml}}"
              f"（まとめて流す実行器は {{xml_dir}}）へ JUnit XML を書くかを確かめてください。実行したコマンド: {self.command}")
        return 2

    def run(self, tests: List[str], estimates: Dict[str, float]) -> int:
        self.total, self.estimates, self.left = len(tests), estimates, sum(estimates.values())
        self.results.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(str(self.root / self.part), ignore_errors=True)
        copy_root = None
        lower_base = e2e_state.fingerprint(self.root, self.lower_scope.files(self.root)) if self.lower and self.lower_scope else {}
        try:
            if self.isolated is not None:
                import e2e_isolated
                copy_root = Path(tempfile.mkdtemp(prefix='isdd-e2e-'))
                before = self.prints()
                files, carried, lost = e2e_isolated.make_copy(self.root, copy_root, [str(c).strip('/') for c in self.isolated.get('carry') or []])
                if files is None:
                    print("✗ git のリポジトリではないので、複製するファイルを決められません（git init してから実行する）")
                    return 2
                self.env, missing = e2e_isolated.build_env([str(e) for e in self.isolated.get('env') or []])
                self.work = copy_root
                print(f"認証情報の無い複製で流す: {len(files)} ファイル → {copy_root}（引き継いだフォルダ: {', '.join(carried) or '無し'}）")
                for label, values in (("引き継ぐフォルダが無い", lost), ("渡す環境変数に値が無い", missing)):
                    if values:
                        print(f"⚠ {label}: {', '.join(values)}")
                if self.prints() != before:
                    print("✗ 複製している間にファイルが変わった。もう一度実行してください")
                    return 2
                self.before, self.copied, self.carried = before, True, tuple(c + '/' for c in carried)
                e2e_isolated.collect_results(copy_root, copy_root, f'{self.e2e_dir}/results', self.seen, look_only=True)
            else:
                self.before = self.prints()
            if self.lower:
                status = self.run_lower(lower_base)
                if status:
                    if status == 1 and tests:
                        print("単体テスト・結合テストが合格していないので、E2E は流していない（直すとコードが変わり、E2E も流し直しになるため）")
                    return status
                if not tests:
                    return 0
                if not self.copied:
                    self.before = self.prints()
            self.clock = time.time()
            if '{xml_dir}' in self.command:
                status = self.run_stream(tests)
            elif '{file}' in self.command or '{stem}' in self.command:
                status = self.run_each(tests)
            else:
                status = self.run_batch(tests)
        finally:
            shutil.rmtree(str(self.root / self.part), ignore_errors=True)
            if copy_root:
                shutil.rmtree(str(copy_root), ignore_errors=True)
        used = {f['xml'] for f in self.record['files'].values()} | set((self.record.get('lower') or {}).get('xml') or {})
        for old in self.results.glob('run-*.xml'):     # どの記録からも使われなくなった結果
            if old.name not in used:
                old.unlink()
        return status


def main() -> int:
    parser = argparse.ArgumentParser(description="要る E2E だけを流し、1 ファイル終わるたびに結果を残す",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument('only', nargs='*', help="流すテストファイル（グロブも可）")
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--release', action='store_true')
    parser.add_argument('--plan', action='store_true')
    parser.add_argument('--design', default='docs/detail_design.md')
    parser.add_argument('--map', default='docs/trace_map.md')
    parser.add_argument('--active-change', default='docs/active_change')
    args = parser.parse_args()
    if args.only and (args.all or args.release):
        print("エラー: テストファイルの指定と、--all・--release は一緒に使えません")
        return 2

    root = Path.cwd().resolve()
    config, error = e2e_state.load_config(root)
    if error or not str(config.get('command') or '').strip():
        print(f"エラー: {error or e2e_state.CONFIG.as_posix() + ' の command が空です'}。詳細設計書 8-4 の実行コマンドを書いてください"
              "（書き方は `python3 scripts/isdd/e2e_run.py --help`）")
        return 2
    targets = isdd_targets.load(root)
    e2e_dir = e2e_state.norm(targets['e2e_dir'])
    results = root / e2e_dir / 'results'
    scope = e2e_state.Scope(targets['src'], [e2e_dir], targets['files'])
    design, tmap = acceptance_checker.Design(), acceptance_checker.TraceMap()
    design.read(Path(args.design))
    tmap.read(Path(args.map))
    acceptance_checker.overlay_change(Path(args.active_change), None, design)
    impact = e2e_state.Impact(root, scope, e2e_state.fingerprint(root, scope.files(root)), acceptance_checker.mapped_files(tmap), config)
    held = None
    if not args.plan:   # 記録は、ほかの実行が終わってから読む
        held = lock(results / LOCK_NAME)
        if held is None:
            print(f"エラー: ほかの e2e_run.py が実行中です（{results / LOCK_NAME}）。終わるのを待つか、止めてから流してください")
            return 2
    record = e2e_state.load_record(results)
    mixed = acceptance_checker.mixed_files(design, tmap)
    if mixed:
        print(f"エラー: {acceptance_checker.MIXED_HELP}: {', '.join(mixed)}")
        return 2
    release_files = acceptance_checker.release_files(design, tmap, impact)
    group = [t for t in impact.test_files if (t in release_files) == args.release]
    for e in impact.errors:
        print(f"エラー: {e}")
    if not impact.test_files:
        print(f"エラー: {e2e_dir}/ にテストファイルがありません（名前の形で分からないものは、設定の tests に書く）")
        return 2

    states = {t: acceptance_checker.file_state(t, record, impact, results) for t in impact.test_files}
    if config.get('isolated') is not None:
        for t in impact.test_files:
            if t not in release_files and states[t][0] == '合格' and not record['files'][t].get('isolated'):
                states[t] = ('複製で流していない', [])
    # 単体テストと結合テスト。コードが変わったか、合格の結果が無ければ、全部を流す
    lower_commands = [c for c in config.get('lower_commands') or [] if c.strip()]
    lower_files = acceptance_checker.lower_files(design, tmap)
    lower_scope = e2e_state.LowerScope(targets['src'], [e2e_dir], lower_files, targets['files'])
    lower_why, lower_causes = '', []
    if lower_files and not lower_commands:
        print(f"エラー: 設計書 8-2 に単体テスト・結合テストで確かめるシナリオがあるのに、{e2e_state.CONFIG.as_posix()} の lower_commands が空です。"
              "詳細設計書 8-1 の実行コマンドを書いてください（書き方は `python3 scripts/isdd/e2e_run.py --help`）")
        return 2
    if lower_commands and not args.only and not args.release:
        state, lower_causes = acceptance_checker.lower_state(record, e2e_state.fingerprint(root, lower_scope.files(root)), results, lower_commands)
        entry = record.get('lower') or {}
        if state != '合格':
            lower_why = state
        elif config.get('isolated') is not None and not entry.get('isolated'):
            lower_why = '複製で流していない'
        elif args.all and not (record.get('full') and not record['full'].get('finished') and entry['started'] >= record['full']['started']):
            lower_why = '--all'
    if args.only:
        tests = [t for t in impact.test_files if any(e2e_state.glob_match(t, e2e_state.norm(p)) for p in args.only)]
        lost = [p for p in args.only if not any(e2e_state.glob_match(t, e2e_state.norm(p)) for t in impact.test_files)]
        if lost:
            print(f"エラー: 当たるテストファイルがありません: {', '.join(lost)}")
            return 2
        blocked = [t for t in tests if t in release_files]
        if blocked:
            print(f"エラー: 「公開前」のテストは --release で流してください（ユーザーが流すと言ったときだけ）: {', '.join(blocked)}")
            return 2
        why = {t: '指定' for t in tests}
    elif args.all:
        full = record.get('full')
        done: Set[str] = set()
        if full and not full.get('finished'):
            done = {t for t in full['done'] if t in group and t in record['files'] and not states[t][1]}
        going = bool(done)
        tests = [t for t in group if t not in done]
        why = {t: '--all の続き' if going else '--all' for t in tests}
    else:
        tests = [t for t in group if states[t][0] != '合格']
        why = {t: states[t][0] for t in tests}

    # --- 対象と見込み ---
    known = [f['seconds'] for f in record['files'].values() if f.get('seconds')]
    average = sum(known) / len(known) if known else 0
    estimates = {t: (record['files'].get(t) or {}).get('seconds') or average for t in tests}
    label = '公開前' if args.release else '毎回'
    if lower_why:
        print(f"単体テスト・結合テスト: 全部を流す（{lower_why}{'、原因: ' + ', '.join(lower_causes[:5]) + (' ほか' if len(lower_causes) > 5 else '') if lower_causes else ''}）")
    elif lower_commands and not args.only and not args.release:
        print("単体テスト・結合テスト: 流さない（今の中身に対する合格の結果がある）")
    print(f"E2E（{label}）: 対象 {len(tests)} ファイル / 全 {len(group)} ファイル")
    for reason in sorted(set(why.values())):
        print(f"  {reason}: {sum(1 for r in why.values() if r == reason)} ファイル")
    causes: Dict[str, int] = {}
    for t in tests:
        for p in states[t][1]:
            causes[p] = causes.get(p, 0) + 1
    if causes and not args.only and not args.all:
        print("  要再実行の原因のファイル:")
        for p, n in sorted(causes.items(), key=lambda x: (-x[1], x[0]))[:10]:
            print(f"    {p}（{n} ファイル）")
        if len(causes) > 10:
            print(f"    ほか {len(causes) - 10} 件")
    for note in dict.fromkeys(impact.notes):
        print(f"  注意: {note}")
    for t in tests:
        print(f"  - {t}（{why[t]}{'、前回 ' + e2e_state.duration(estimates[t]) if t in record['files'] else ''}）")
    if not args.release and release_files:
        print(f"  「公開前」のテスト {len(release_files)} ファイルは流さない（ユーザーが流すと言ったときに --release で流す）")
    if not tests and not lower_why:
        if args.all and held and full and not full.get('finished') and group:
            full['finished'] = True      # 全部の結果がそろっている
            e2e_state.save_record(results, record)
        print("流すテストはありません（どれも、今の中身に対する合格の結果がある）" if group else "この組のテストはありません")
        return 0
    if not tests:
        print("  E2E に流すものは無い")
    elif known:
        unknown = sum(1 for t in tests if t not in record['files'])
        print(f"  見込み: {e2e_state.duration(sum(estimates.values()))}、いま始めると {e2e_state.clock(sum(estimates.values()))} ごろ終わる"
              + (f"（前回の記録が無い {unknown} ファイルは平均で置いた）" if unknown else ''))
    else:
        print("  見込み: 前回の記録が無いので出せない")
    if args.plan:
        return 0

    try:
        if args.all:
            started = record['full']['started'] if going or full and not full.get('finished') else time.time()
            record['full'] = {'started': started, 'done': sorted(done), 'finished': False}
        runner = Runner(root, config, scope, impact, record, e2e_dir, args.release, args.all)
        if lower_why:
            runner.lower, runner.lower_scope = lower_commands, lower_scope
        print('-' * 50, flush=True)
        status = runner.run(tests, estimates)
        if args.all and not status and set(group) <= set(record['full']['done']):
            record['full']['finished'] = True
            e2e_state.save_record(results, record)
    finally:
        held.close()
    print('-' * 50)
    if status >= 128:
        print(f"途中で止められた。{runner.done} ファイルの結果は残っている。同じコマンドで続きから流れる")
        return status
    if status:
        return status
    if runner.bad:
        print(f"✗ {len(runner.bad)} ファイルが合格していない: {', '.join(runner.bad[:10])}{' ほか' if len(runner.bad) > 10 else ''}"
              "\n  直してから `python3 scripts/isdd/e2e_run.py` を実行すると、要るファイルだけが流れる")
        return 1
    print(f"✓ 流した {'単体テスト・結合テストと、E2E の ' if lower_why and runner.done else ''}"
          f"{str(runner.done) + ' ファイル' if runner.done else '単体テスト・結合テスト'}は全部合格")
    return 0


if __name__ == '__main__':
    sys.exit(main())
