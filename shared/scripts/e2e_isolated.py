#!/usr/bin/env python3
"""
E2E Isolated Runner（mock モードの E2E を、認証情報の無い複製で回す）

目的:
  mock モードの E2E が、実物の外部システムに届いていないことを確かめる。作業中のフォルダには
  .env などの認証情報があり、モックの切り替えを誤ったテストは実物を呼んでも通ってしまう。
  認証情報の無い複製で回せば、実物を呼ぶテストは失敗する。

やること:
  1. git が管理するファイルと、無視されていない未コミットのファイルだけを、一時フォルダへ複製する
     （.gitignore で外している .env・認証情報のファイル・ビルドの出力は複製されない）。
  2. --carry で名前を挙げたフォルダ（依存パッケージなど。設計書 8-4 に書く）を、複製からリンクで参照する。
  3. 環境変数を絞って（下の「渡す環境変数」）、複製の中でコマンドを実行する。
  4. 結果のファイル（既定は e2e/results/ の *.xml）を、元のフォルダへ戻し、実行の記録（isolated_run.json）を同じ場所に書く。
  5. 一時フォルダを消す（--keep で残す）。

使用方法:
  python3 scripts/isdd/e2e_isolated.py [--carry <フォルダ>]... [--env <名前>[=<値>]]... \\
      [--results <フォルダ>] [--keep] -- <E2E の実行コマンド...>

  例: python3 scripts/isdd/e2e_isolated.py --carry .venv-test --env E2E_MODE=mock -- \\
          .venv-test/bin/python -m pytest e2e --junitxml=e2e/results/e2e.xml

渡す環境変数:
  PATH、HOME、LANG、LC_*、TMPDIR、TERM、SHELL、USER、LOGNAME と、--env で名前を挙げたものだけ。
  --env NAME は今の値を引き継ぎ、--env NAME=値 はその値を入れる。ほかの環境変数（export してある
  API の鍵など）は渡さない。

防げないもの:
  ホームフォルダとキーチェーンにある認証情報（~/.aws、~/.netrc、gh のログインなど）は残る。
  --carry したフォルダの中の認証情報も残る。

終了コード:
  実行したコマンドの終了コード。git のリポジトリでない・コマンドが無いなど、実行できないときは 2。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 複製で実行した記録。受け入れ判定（acceptance_checker.py）が、外部連携のあるプロジェクトでこの記録を確かめる
RUN_RECORD = 'isolated_run.json'
PASS_ENV = ('PATH', 'HOME', 'LANG', 'TMPDIR', 'TERM', 'SHELL', 'USER', 'LOGNAME')
PASS_ENV_PREFIXES = ('LC_',)


def tracked_and_unignored_files(root: Path) -> Optional[List[str]]:
    """git が管理するファイルと、無視されていない未コミットのファイル（作業中のフォルダに実在するもの）"""
    try:
        proc = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'], cwd=str(root), capture_output=True)
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    names = [n for n in proc.stdout.decode('utf-8', errors='surrogateescape').split('\0') if n]
    return [n for n in names if (root / n).exists() or (root / n).is_symlink()]


def copy_tree(root: Path, dest: Path, files: List[str]) -> int:
    count = 0
    for name in files:
        src = root / name
        dst = dest / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink():
            os.symlink(os.readlink(str(src)), str(dst))
        elif src.is_dir():
            continue   # サブモジュールなど。中身は一覧に出ない
        else:
            shutil.copy2(str(src), str(dst))
        count += 1
    return count


def build_env(extra: List[str]) -> Tuple[Dict[str, str], List[str]]:
    env = {k: v for k, v in os.environ.items() if k in PASS_ENV or k.startswith(PASS_ENV_PREFIXES)}
    missing: List[str] = []
    for item in extra:
        if '=' in item:
            name, value = item.split('=', 1)
            env[name] = value
        elif item in os.environ:
            env[item] = os.environ[item]
        else:
            missing.append(item)
    return env, missing


def collect_results(copy_root: Path, root: Path, results_dir: str) -> List[str]:
    """複製の中にできた結果のファイルを、元のフォルダの同じ場所へ戻す"""
    src_dir = copy_root / results_dir
    moved: List[str] = []
    if not src_dir.is_dir():
        return moved
    for src in sorted(src_dir.rglob('*')):
        if not src.is_file():
            continue
        rel = src.relative_to(copy_root)
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dst))
        moved.append(rel.as_posix())
    return moved


def main() -> int:
    argv = sys.argv[1:]
    if '--' not in argv:
        print(__doc__)
        return 2
    split = argv.index('--')
    opts, command = argv[:split], argv[split + 1:]
    carry: List[str] = []
    extra_env: List[str] = []
    results_dir = 'e2e/results'
    keep = False
    i = 0
    while i < len(opts):
        opt = opts[i]
        if opt in ('--carry', '--env', '--results') and i + 1 < len(opts):
            value = opts[i + 1]
            if opt == '--carry':
                carry.append(value.strip('/'))
            elif opt == '--env':
                extra_env.append(value)
            else:
                results_dir = value.strip('/')
            i += 2
        elif opt == '--keep':
            keep = True
            i += 1
        else:
            print(f"✗ 分からない引数: {opt}")
            return 2
    if not command:
        print("✗ 「--」のあとに E2E の実行コマンドを書いてください")
        return 2

    root = Path.cwd().resolve()
    print("E2E Isolated Runner（認証情報の無い複製で実行）\n" + "=" * 50)
    files = tracked_and_unignored_files(root)
    if files is None:
        print("✗ git のリポジトリではないので、複製するファイルを決められません（git init してから実行する）")
        return 2
    carried = [c for c in carry if (root / c).exists()]
    skipped_carry = [c for c in carry if c not in carried]
    # 引き継ぐフォルダの中のファイルは複製しない（リンクで参照する）
    files = [f for f in files if not any(f == c or f.startswith(c + '/') for c in carried)]

    copy_root = Path(tempfile.mkdtemp(prefix='isdd-e2e-'))
    try:
        count = copy_tree(root, copy_root, files)
        for c in carried:
            link = copy_root / c
            link.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(str(root / c), str(link))
        env, missing_env = build_env(extra_env)
        print(f"複製: {count} ファイル → {copy_root}")
        print(f"引き継いだフォルダ: {', '.join(carried) if carried else '無し'}")
        if skipped_carry:
            print(f"⚠ 引き継ぐフォルダが無い: {', '.join(skipped_carry)}")
        if missing_env:
            print(f"⚠ 渡す環境変数に値が無い: {', '.join(missing_env)}")
        print(f"渡した環境変数: {', '.join(sorted(env))}")
        print(f"実行: {' '.join(command)}\n" + "-" * 50, flush=True)
        try:
            proc = subprocess.run(command, cwd=str(copy_root), env=env)
        except OSError as e:
            print(f"✗ コマンドを実行できません: {e}")
            return 2
        moved = collect_results(copy_root, root, results_dir)
        record = root / results_dir / RUN_RECORD
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({'at': time.time(), 'command': command, 'exit_code': proc.returncode,
                                      'env': sorted(env)}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print("-" * 50)
        if moved:
            print(f"結果を戻した: {', '.join(moved)}")
        else:
            print(f"⚠ 結果のファイルが {results_dir}/ にできていない（実行コマンドの出力先を確かめる）")
        if proc.returncode == 0:
            print("✓ 認証情報の無い複製で、コマンドは成功しました")
        else:
            print(f"✗ コマンドが終了コード {proc.returncode} で終わりました。作業中のフォルダでは通るのにここで失敗するテストは、"
                  ".env などの認証情報か、git に入っていないファイルに頼っています（mock モードが実物を呼んでいないかを確かめる）")
        return proc.returncode
    finally:
        if keep:
            print(f"複製を残した: {copy_root}")
        else:
            shutil.rmtree(str(copy_root), ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
