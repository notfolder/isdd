#!/usr/bin/env python3
"""
isdd_setup.py

isdd の対応表チェックをプロジェクトに組み込むセットアップスクリプト（isdd-setup スキルが実行する）。

行うこと:
  1. isdd-setup スキルに同梱したコード用チェッカー（trace_map_checker.py、dependency_checker.py、acceptance_checker.py、implementation_completeness_checker.py）を
     scripts/isdd/ に複製し、スキルの版を scripts/isdd/VERSION に記録する（git 管理対象。再実行で上書き更新）。
     要件・設計のチェッカー（rq_*.py）は各スキルが同梱版を直接実行するので複製しない。旧版の複製があれば削除する
  2. scripts/isdd/check.sh を生成する（対応表チェックと依存チェックの唯一の入口。エージェントのフックも pre-commit もこれを呼ぶ）。
     scripts/isdd/dependencies.json（依存の規則。詳細設計書 第 7 章の書き写し）の雛形を、無いときだけ作る
  3. scripts/isdd/pre-commit を生成し、git がフックを探す場所（通常は .git/hooks/。worktree とサブモジュールでは
     git が答える場所）の pre-commit に組み込む。プロジェクトのルートがリポジトリのサブフォルダなら、最上位からのパスで呼ぶ。
     git のリポジトリでない、isdd 以外のフックが既にある場合は、組み込まずに報告する。core.hooksPath でフックの場所が
     変えられている場合は書き込まず、そこのフックに呼び出しが足してあるかを確かめて報告する
  4. 以前の版が AGENTS.md と CLAUDE.md に追記した規則（マーカーで囲んだ部分）があれば消す。
     isdd は特定のエージェントの指示ファイルに依存しない（2026-12-02）。規則はチェッカーの出力（直し方）で伝える。
     消したあとに以前の版が作った見出しだけが残るファイルは、ファイルごと消す
  3-1. 作業の決まり（isdd-ext-* の workflow）を使うときは、scripts/isdd/commit-msg（issue 番号の無いコミットを拒否するフック）を
     生成し、pre-commit と同じ場所の commit-msg に組み込む。番号の書き方は設定値 commit.ref（isdd_settings.py が決める）か --commit-ref
  5. scripts/isdd/completeness.json（実装完了チェックのプロファイル）を生成する。
     実行形態・認証の有無・外部連携の有無を記録し、implementation_completeness_checker.py が
     docker compose や「初期ユーザー」を要求するかどうかの判断に使う

行わないこと:
  - エージェント固有のフック設定の生成（エージェント自身が自分の環境向けに作る。作れない場合は作らない）
  - AGENTS.md・CLAUDE.md などの指示ファイルへの書き込み

使用方法:
  python3 .agents/skills/isdd-setup/scripts/isdd_setup.py --src src [--src another_dir]
      [--runtime container|cli|server|desktop|library|unspecified] [--auth|--no-auth] [--external|--no-external]
      [--e2e-dir e2e] [--granularity function|class] [--design docs/detail_design.md] [--map docs/trace_map.md]
      [--active-change docs/active_change] [--commit-ref '#{番号}']

  --runtime、--auth、--external は詳細設計書の第 1 章（実行形態）、第 6 章（認証の有無）、第 4 章（外部連携の有無）から読み取って渡す。
  --granularity は対応表の粒度（第 7 章に書いてあればそれ、無ければ function）。--e2e-dir は対応表チェックのテストディレクトリにもなる。

終了コード:
  0: 完了（省略した項目があっても報告済みなら 0）
  1: 必須のスクリプトが見つからないなど、セットアップを続行できない
"""

import argparse
import json
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple

RUNTIMES = ("container", "cli", "server", "desktop", "library", "unspecified")

CHECKER_FILES = (
    "source_scanner.py",
    "trace_map_checker.py",
    "dependency_checker.py",
    "acceptance_checker.py",
    "unittest_junit.py",
    "implementation_completeness_checker.py",
)
# 外部連携があるときだけ複製する。mock モードの E2E を認証情報の無い複製で回す
ISOLATED_RUNNER = "e2e_isolated.py"
# E2E の結果（JUnit XML）の置き場所。git 管理外にする
RESULTS_IGNORE_LINE = "{e2e_dir}/results/"
GRANULARITIES = ("function", "class")
DEPENDENCIES_TEMPLATE = {
    "_comment": "詳細設計書 第 7 章「依存の規則」の書き写し。isdd-setup が雛形を作り、以後は手で保つ（再実行でも上書きしない）。"
                "from: 規則を当てるディレクトリ / deny: 依存してはいけない先（プロジェクト内のパス、または外部モジュール名）/ "
                "allow: 依存してよいプロジェクト内のディレクトリ（書くと from 自身と allow 以外は違反）/ reason: 理由",
    "rules": [],
}
# 以前の版が scripts/isdd/ に複製していたファイル。今は各スキルの同梱版を使うので削除する
OBSOLETE_FILES = (
    "rq_ds_link_checker.py",
    "rq_integrity_checker.py",
)
VERSION_RE = re.compile(r'^\s*version:\s*"?([^"\s]+)"?\s*$', re.MULTILINE)
MARK_BEGIN = "<!-- isdd-setup:begin -->"
MARK_END = "<!-- isdd-setup:end -->"
HOOK_MARK = "# isdd-setup pre-commit"
COMMIT_MSG_MARK = "# isdd-setup commit-msg"


INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")


def remove_block(path: Path, keep_file: bool) -> Optional[str]:
    """以前の版が追記したマーカー付きの規則を消す。戻り値は実施内容の説明（何もしなければ None）"""
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    if MARK_BEGIN not in text or MARK_END not in text:
        return None
    start = text.index(MARK_BEGIN)
    end = text.index(MARK_END) + len(MARK_END)
    rest = (text[:start].rstrip("\n") + "\n\n" + text[end:].lstrip("\n")).strip("\n")
    # 以前の版は、ファイルが無いとき「# AGENTS」「# CLAUDE」の見出しだけを付けて作った
    if not keep_file and rest.strip() in ("", f"# {path.stem}"):
        path.unlink()
        return f"削除: {path}（以前の版が作った規則だけのファイル。isdd は指示ファイルを使わない）"
    path.write_text(rest + "\n", encoding="utf-8")
    return f"削除: {path} の isdd の規則（以前の版が追記した部分だけ。isdd は指示ファイルを使わない）"


def skill_version(script_dir: Path) -> str:
    """このスクリプトを同梱するスキルの SKILL.md から metadata.version を読む"""
    skill_md = script_dir.parent / "SKILL.md"
    if skill_md.exists():
        match = VERSION_RE.search(skill_md.read_text(encoding="utf-8"))
        if match:
            return match.group(1)
    return "unknown"


def make_executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def workflow_commit_ref(root: Path, scripts_src: Path):
    """作業の決まりを使うなら (commit.ref の値, 出どころ)、使わないなら (None, "")"""
    if not (scripts_src / "isdd_settings.py").exists():
        return None, ""
    sys.path.insert(0, str(scripts_src))
    try:
        import isdd_settings  # noqa: E402
        result = isdd_settings.resolve(root)
    except Exception as exc:  # 設定の誤りでセットアップ全体を止めない。報告に残す
        print(f"注意: 設定値を読めなかった（{exc}）。commit-msg フックは作らない", file=sys.stderr)
        return None, ""
    if result.get("errors"):
        print("注意: 設定値にエラーがあるので commit-msg フックは作らない（isdd-spec か isdd-settings で直して再実行する）: "
              + " / ".join(result["errors"]), file=sys.stderr)
        return None, ""
    if not result.get("workflow"):
        if any(m["name"] == "workflow" for m in result.get("missing", [])):
            print("注意: 作業の決まりが 2 つ以上あり、使うもの（設定値 workflow）が決まっていないので commit-msg フックは作らない",
                  file=sys.stderr)
        return None, ""
    ref = result["values"].get("commit.ref")
    if not ref:
        return None, ""
    return ref["value"], "設定値 commit.ref（%s）" % ref["origin"]


def commit_ref_regex(commit_ref: str) -> str:
    """'refs #{番号}' → 'refs #[0-9]+'（grep -E 用）"""
    parts = commit_ref.split("{番号}")
    return "[0-9]+".join(re.sub(r"([][\\.^$*+?(){}|/])", r"\\\1", part) for part in parts)


def _git(root: Path, *args: str) -> Optional[str]:
    """git の出力（1 行）。git が無い、または失敗したときは None"""
    try:
        proc = subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True)
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def hook_place(root: Path) -> dict:
    """git がフックを探す場所と、そこからプロジェクトのルートを指す道筋。

    dir: フックのディレクトリ（組み込めないときは None で、reason に理由）
    top: フックが動くときのカレントディレクトリ（リポジトリの最上位）
    prefix: 最上位から見たプロジェクトのルート（最上位なら空、サブフォルダなら "app/"）
    custom: core.hooksPath でフックの場所が変えられている（isdd は書き込まない）

    場所は git に聞く（worktree とサブモジュールでは .git がファイルで、フックは別の場所にある）。
    """
    asked = _git(root, "rev-parse", "--git-path", "hooks")
    if asked is None:
        # git が無い、または git がリポジトリと認めないとき。.git ディレクトリがあれば、既定の場所に置く
        if (root / ".git").is_dir():
            return {"dir": root / ".git" / "hooks", "top": root, "prefix": "", "custom": False}
        return {"dir": None, "reason": ".git が無いため {name} は組み込んでいない（git init 後に再実行する）"}
    top = _git(root, "rev-parse", "--show-toplevel")
    return {
        "dir": (root / asked).resolve(),
        "top": Path(top).resolve() if top else root,
        "prefix": _git(root, "rev-parse", "--show-prefix") or "",
        "custom": bool(_git(root, "config", "--get", "core.hooksPath")),
    }


def install_hook(root: Path, name: str, mark: str, args: str = "") -> str:
    """scripts/isdd/<name> を呼ぶファイルを、git がフックを探す場所に置く。戻り値は報告の 1 行。

    フックはリポジトリの最上位で動くので、プロジェクトのルートがサブフォルダなら、最上位からのパスで呼ぶ。
    1 つのリポジトリに isdd のプロジェクトが複数あるときは、それぞれの呼び出しを 1 行ずつ並べる。
    """
    place = hook_place(root)
    if place["dir"] is None:
        return "省略: " + place["reason"].format(name=name)
    script = f"{place['prefix']}scripts/isdd/{name}"
    call = f"bash {script}{args}"
    if place["custom"]:
        # ほかのツールが管理する場所や、全リポジトリ共通の場所なので書き込まない。呼び出しが足してあるかだけを確かめる
        candidates = [place["dir"] / name]
        if place["dir"].name == "_":  # フックの本体を 1 つ上のフォルダに置くツールがある
            candidates.append(place["dir"].parent / name)
        for path in candidates:
            if path.is_file() and script in path.read_text(encoding="utf-8", errors="replace"):
                return f"保持: {path} に `{script}` の呼び出しがある（core.hooksPath の場所なので isdd は書き込まない）"
        return (f"注意: git の設定 core.hooksPath でフックの場所が {place['dir']} に変えられているため、{name} は組み込んでいない"
                f"（.git/hooks/ に置いても git は実行しない）。そこで使っている {name} に `{call}` の呼び出しを手で足すこと"
                "（足したあとに再実行すると、足してあることを確かめる）")
    hook_path = place["dir"] / name
    scripts = []
    if hook_path.exists():
        text = hook_path.read_text(encoding="utf-8", errors="replace")
        if mark not in text:
            return f"省略: {hook_path} は isdd 以外のフックが既にある。手で `{call}` の呼び出しを足すこと"
        # 同じリポジトリのほかのプロジェクトの呼び出しは残す（スクリプトが無くなったものは消す）
        for found in re.findall(r"^(?:exec )?bash (\S*scripts/isdd/%s)(?=\s|$)" % re.escape(name), text, re.MULTILINE):
            if found not in scripts and (place["top"] / found).is_file():
                scripts.append(found)
    if script not in scripts:
        scripts.append(script)
    place["dir"].mkdir(parents=True, exist_ok=True)
    hook_path.write_text(f"#!/usr/bin/env bash\n{mark}\n" + "".join(f"bash {x}{args} || exit $?\n" for x in scripts), encoding="utf-8")
    make_executable(hook_path)
    return f"組み込み: {hook_path}（`{call}` を呼ぶ）"


def install_commit_msg(root: Path, dest: Path, commit_ref: str, origin: str) -> list:
    report = []
    if "{番号}" not in commit_ref:
        return [f"省略: commit.ref（{commit_ref}）に {{番号}} が無いので commit-msg フックを作れない。設定値を直して再実行する"]
    pattern = commit_ref_regex(commit_ref)
    hook = dest / "commit-msg"
    hook.write_text(
        "#!/usr/bin/env bash\n"
        f"{COMMIT_MSG_MARK}\n"
        f"# issue の番号（書き方: {commit_ref}。{origin}）の無いコミットを拒否する。isdd-setup が生成し、再実行で上書きする。\n"
        "# マージと取り消し（Merge / Revert で始まるもの）は通す。git のテンプレートのコメント（「# 」で始まる行）は見ない。\n"
        "set -u\n"
        'msg="$(grep -v -e \'^# \' -e \'^#$\' "$1")"\n'
        'case "$msg" in Merge*|Revert*) exit 0 ;; esac\n'
        f"if printf '%s\\n' \"$msg\" | grep -Eq -- '{pattern}'; then\n"
        "  exit 0\n"
        "fi\n"
        f"echo \"isdd: コミットメッセージに issue の番号（{commit_ref} の形）を入れてください。\" >&2\n"
        "exit 1\n",
        encoding="utf-8",
    )
    make_executable(hook)
    report.append(f"生成: {hook}（issue 番号の書き方 {commit_ref}。{origin}）")
    report.append(install_hook(root, "commit-msg", COMMIT_MSG_MARK, ' "$1"'))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="isdd 対応表チェックのセットアップ")
    parser.add_argument("--src", action="append", required=True, help="ソースディレクトリまたはファイル（複数指定可。大きな既存リポジトリの一部だけを対象にするときはファイルを並べる）")
    parser.add_argument("--requirements", default="docs/requirements.md")
    parser.add_argument("--design", default="docs/detail_design.md")
    parser.add_argument("--map", default="docs/trace_map.md")
    parser.add_argument("--active-change", default="docs/active_change",
                        help="進行中の変更を指すポインタファイル（isdd-spec が変更フローで作り、isdd-build の実装後レビューが消す）")
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--runtime", choices=RUNTIMES, default="unspecified",
                        help="実行形態（詳細設計書の第 1 章から読み取る）。container のときだけ docker compose を要求する")
    parser.add_argument("--auth", dest="auth", action="store_true", default=False,
                        help="認証がある（README に「初期ユーザー」を要求する）")
    parser.add_argument("--no-auth", dest="auth", action="store_false", help="認証が無い")
    parser.add_argument("--external", dest="external", action="store_true", default=False,
                        help="外部連携がある（E2E を mock モードで回す前提）")
    parser.add_argument("--no-external", dest="external", action="store_false", help="外部連携が無い")
    parser.add_argument("--e2e-dir", default="e2e", help="E2E テストの置き場所（対応表チェックのテストディレクトリにもなる）")
    parser.add_argument("--granularity", choices=GRANULARITIES, default="function",
                        help="対応表の粒度。function（既定）は公開関数まで、class はファイルとクラスまで登録を求める")
    parser.add_argument("--commit-ref", default=None,
                        help="コミットメッセージに入れる issue の書き方（例: '#{番号}'）。省くと、作業の決まりがあるとき設定値 commit.ref を使う")
    args = parser.parse_args()

    root = Path(args.project_root).resolve()
    # チェッカーはこのスクリプトと同じディレクトリに同梱されている（スキルの配置先に依存しない）
    scripts_src = Path(__file__).resolve().parent
    if not (scripts_src / "trace_map_checker.py").exists():
        print(f"エラー: チェッカースクリプトが見つかりません: {scripts_src}", file=sys.stderr)
        return 1

    report = []
    dest = root / "scripts" / "isdd"
    dest.mkdir(parents=True, exist_ok=True)

    # 1. チェッカーの複製
    for name in CHECKER_FILES:
        src = scripts_src / name
        if src.exists():
            shutil.copyfile(src, dest / name)
            report.append(f"複製: {dest / name}")
        else:
            report.append(f"省略: {name} は配布元に無い")
    runner = dest / ISOLATED_RUNNER
    if args.external and (scripts_src / ISOLATED_RUNNER).exists():
        shutil.copyfile(scripts_src / ISOLATED_RUNNER, runner)
        report.append(f"複製: {runner}（外部連携があるので、mock モードの E2E を認証情報の無い複製で回す）")
    elif not args.external and runner.exists():
        runner.unlink()
        report.append(f"削除: {runner}（外部連携が無い）")
    for name in OBSOLETE_FILES:
        old = dest / name
        if old.exists():
            old.unlink()
            report.append(f"削除: {old}（旧版の複製。要件・設計のチェッカーは各スキルの同梱版を使う）")
    version = skill_version(scripts_src)
    (dest / "VERSION").write_text(version + "\n", encoding="utf-8")
    report.append(f"記録: {dest / 'VERSION'}（isdd {version}。各スキルはこの版と自分の版を比べ、違えば isdd-setup の再実行を案内する）")

    # 2. check.sh の生成
    src_dirs = " ".join(f'"{s}"' for s in args.src)
    check_sh = dest / "check.sh"
    check_sh.write_text(
        "#!/usr/bin/env bash\n"
        "# isdd のコードチェックの入口（isdd-setup が生成。再実行で上書き）\n"
        "# 使い方: bash scripts/isdd/check.sh [--strict]\n"
        "#   1. 対応表チェック（trace_map_checker.py）。--strict を付けると警告も失敗扱いにする（isdd-build の完了条件用）\n"
        f"#      {args.active_change} があれば、そこに書かれた変更の change_detail_design.md を正本に重ねて判定する\n"
        "#   2. 依存チェック（dependency_checker.py）。scripts/isdd/dependencies.json の規則に反する import をエラーにする\n"
        f"#   3. 受け入れ判定（acceptance_checker.py）。{args.e2e_dir}/results/ の JUnit XML を対応表の DS-TS 行と突き合わせ、\n"
        "#      要件ごとの実装済み判定の表を出す。--strict では不合格・未実行・要再実行を失敗扱いにする\n"
        "set -u\n"
        'cd "$(dirname "$0")/../.."\n'
        f'python3 scripts/isdd/trace_map_checker.py "{args.design}" "{args.map}" {src_dirs} '
        f'--active-change "{args.active_change}" --tests "{args.e2e_dir}" --granularity "{args.granularity}" "$@"\n'
        "trace_status=$?\n"
        "echo\n"
        f'python3 scripts/isdd/dependency_checker.py scripts/isdd/dependencies.json {src_dirs}\n'
        "dep_status=$?\n"
        "echo\n"
        f'python3 scripts/isdd/acceptance_checker.py "{args.requirements}" "{args.design}" "{args.map}" '
        f'--junit "{args.e2e_dir}/results/*.xml" --active-change "{args.active_change}" --tests "{args.e2e_dir}" --granularity "{args.granularity}" '
        + " ".join(f'--src "{s}"' for s in args.src) + ' "$@"\n'
        "acc_status=$?\n"
        "# 失敗した検査の名前と直す場所を、最後にまとめて出す\n"
        f'[ $trace_status -ne 0 ] && echo "isdd: 対応表チェックにエラーがあります。{args.map} を直してください。" >&2\n'
        '[ $dep_status -ne 0 ] && echo "isdd: 依存チェックに違反があります。コードを依存の規則に沿って直してください（scripts/isdd/dependencies.json は書き換えない）。" >&2\n'
        '[ $acc_status -ne 0 ] && echo "isdd: 受け入れ判定に未完了か不合格があります。E2E を回して結果を出してください。" >&2\n'
        "[ $trace_status -ne 0 ] && exit $trace_status\n"
        "[ $dep_status -ne 0 ] && exit $dep_status\n"
        "exit $acc_status\n",
        encoding="utf-8",
    )
    make_executable(check_sh)
    report.append(f"生成: {check_sh}（対応表の粒度 {args.granularity} / テスト {args.e2e_dir} / 受け入れ判定 {args.e2e_dir}/results/*.xml）")

    # 2-1. E2E の結果の置き場所を git 管理外にする（既にあれば足さない）
    gitignore = root / ".gitignore"
    ignore_line = RESULTS_IGNORE_LINE.format(e2e_dir=args.e2e_dir)
    existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    if ignore_line in [l.strip() for l in existing.splitlines()]:
        report.append(f"保持: {gitignore}（{ignore_line} は既にある）")
    else:
        sep = "" if (not existing or existing.endswith("\n")) else "\n"
        gitignore.write_text(existing + sep + f"# isdd: E2E の結果（JUnit XML）。acceptance_checker.py が読む\n{ignore_line}\n", encoding="utf-8")
        report.append(f"追記: {gitignore}（{ignore_line}）")

    # 2-2. 依存の規則の雛形（設計書第 7 章の書き写しは isdd-setup スキルが行う。再実行で上書きしない）
    deps_path = dest / "dependencies.json"
    if deps_path.exists():
        report.append(f"保持: {deps_path}（既にあるので上書きしない。詳細設計書 第 7 章の依存の規則と合っているか確かめる）")
    else:
        deps_path.write_text(json.dumps(DEPENDENCIES_TEMPLATE, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report.append(f"生成: {deps_path}（規則は空。詳細設計書 第 7 章に依存の規則があれば書き写す）")

    # 3. pre-commit の生成と組み込み
    pre_commit = dest / "pre-commit"
    pre_commit.write_text(
        "#!/usr/bin/env bash\n"
        f"{HOOK_MARK}\n"
        "# 対応表のエラーと依存の規則の違反でコミットを止める。未登録（警告）は表示だけ。\n"
        f"# 依存の規則（scripts/isdd/dependencies.json と設計書 第 7 章の表）が、{args.active_change} の登録なしに書き換えられたコミットも止める。\n"
        "set -u\n"
        'cd "$(dirname "$0")/../.."\n'
        f'python3 scripts/isdd/dependency_checker.py --guard scripts/isdd/dependencies.json --design "{args.design}" --active-change "{args.active_change}"\n'
        "guard_status=$?\n"
        "if [ $guard_status -ne 0 ]; then\n"
        '  echo "isdd: 依存の規則が書き換えられているのでコミットしていません。規則を元に戻し、コードを規則に沿って直してください。" >&2\n'
        "  exit $guard_status\n"
        "fi\n"
        "bash scripts/isdd/check.sh\n"
        "status=$?\n"
        "if [ $status -ne 0 ]; then\n"
        '  echo "isdd: 検査で止まったのでコミットしていません。上の「isdd:」の行にある検査を直してからコミットしてください。" >&2\n'
        "  exit $status\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    make_executable(pre_commit)
    report.append(f"生成: {pre_commit}")

    report.append(install_hook(root, "pre-commit", HOOK_MARK))

    # 3-1. 作業の決まりがあるときの commit-msg フック
    commit_ref, ref_origin = args.commit_ref, "--commit-ref"
    if commit_ref is None:
        commit_ref, ref_origin = workflow_commit_ref(root, scripts_src)
    if commit_ref:
        report.extend(install_commit_msg(root, dest, commit_ref, ref_origin))
    else:
        report.append("省略: 作業の決まり（workflow の追加スキル）が無いので commit-msg フックは作らない")

    # 4. 以前の版が指示ファイルに追記した規則を消す（片方がもう片方へのリンクなら、ファイルは消さない）
    linked = any((root / name).is_symlink() for name in INSTRUCTION_FILES)
    for name in INSTRUCTION_FILES:
        done = remove_block(root / name, keep_file=linked)
        if done:
            report.append(done)

    # 5. 実装完了チェックのプロファイル
    profile = {
        "runtime": args.runtime,
        "auth": bool(args.auth),
        "external": bool(args.external),
        "e2e_dir": args.e2e_dir,
    }
    profile_path = dest / "completeness.json"
    profile_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report.append(
        f"生成: {profile_path}（実行形態 {args.runtime} / 認証 {'あり' if args.auth else 'なし'} / "
        f"外部連携 {'あり' if args.external else 'なし'} / E2E {args.e2e_dir}）"
    )
    if args.runtime == "unspecified":
        report.append("注意: --runtime が未指定のため docker compose は要求しない。詳細設計書の第 1 章に実行形態があれば --runtime を付けて再実行する")

    print("isdd-setup 完了")
    print("-" * 50)
    for line in report:
        print(f"- {line}")
    print("-" * 50)
    print("次にすること:")
    print("  1. `bash scripts/isdd/check.sh` を一度実行して、チェッカーが動くことを確かめる")
    print("  2. エージェントの実行環境に「応答終了時に `bash scripts/isdd/check.sh` を実行し、エラーの結果をエージェント自身に渡す」")
    print("     フックを設定できる場合だけ設定する（isdd-setup の SKILL.md の手順 5）。フック機能が無ければ設定せず、その旨を報告する")
    print("  3. `python3 scripts/isdd/implementation_completeness_checker.py .` の冒頭に出る実行形態・認証・外部連携が")
    print("     詳細設計書と合っているか確かめる。違えば --runtime / --auth / --external を付けて再実行する")
    if args.external:
        print("  4. mock モードの E2E は、詳細設計書 8-4 の実行コマンドを `python3 scripts/isdd/e2e_isolated.py [--carry <依存パッケージのフォルダ>] [--env <名前>=<値>] -- <実行コマンド>`")
        print("     の形で回す（.env などの認証情報が無い複製で実行し、mock モードが実物の外部システムを呼んでいないことを確かめる）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
