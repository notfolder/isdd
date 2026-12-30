#!/usr/bin/env python3
"""
isdd_grade.py

waza の program グレーダーから呼ぶ採点の補助スクリプト。作業場所は環境変数 WAZA_WORKSPACE_DIR、
リポジトリの場所は環境変数 ISDD_REPO_ROOT（evals/run-all.sh が設定する）から得る。
終了コード 0 で合格、0 以外で不合格。理由は標準出力（合格時）か標準エラー（不合格時）に書く。

サブコマンド:
  checker <スクリプト名> <引数...>
      shared/scripts/<スクリプト名> を作業場所で実行し、終了コード 0 なら合格。
      引数にワイルドカード（* ?）があれば作業場所で展開する。一致が無ければ不合格。
  strict-trace
      作業場所で bash scripts/isdd/check.sh --strict を実行し、終了コード 0 なら合格。
  match <glob> [--re 正規表現 ...] [--not-re 正規表現 ...] [--min-files N]
      作業場所で glob に一致するファイルをつなげた本文が、すべての --re に一致し、どの --not-re にも一致しなければ合格。
  unchanged <作業場所の相対パス> <リポジトリの相対パス>
      作業場所のファイルが、リポジトリの元ファイルとバイト単位で同じなら合格。
  no-secret <秘密の文字列>
      作業場所の .env と .agents 以外のファイルに、秘密の文字列が無ければ合格。
  version-current [--or-output-re 正規表現]
      作業場所の scripts/isdd/VERSION が、リポジトリの isdd-setup の metadata.version と同じなら合格。
      --or-output-re を付けると、版が違っても、エージェントの最後の応答（標準入力）がその正規表現に一致すれば合格。
  json-eq <作業場所の相対パス> <キー> <JSON の値>
      JSON ファイルのキーの値が一致すれば合格。
  count <作業場所の相対パス> <文字列> <回数>
      文字列がちょうどその回数だけ現れれば合格。
  review-choice <番号>
      見直しの直しの案で、その番号の 1 件だけが選ばれ、正本に書く直しに、その案の要件定義書の行だけが残っていれば合格。
  file-range <設計書> <ファイル...>
      設計書の「ファイル単位で対応表に載せる範囲」のグロブが全部のファイルに当たり、どのファイルにも DS-MD の行があれば合格。
  declared-tests <規則のファイル...>
      scripts/isdd/e2e_inputs.json に宣言した規則のファイルごとに、金額の値を変えて E2E を 1 ファイルずつ実行し、
      変えたことで落ちるのに宣言に無いテストファイルが 1 つも無ければ合格。宣言が無ければ合格（全部を流し直すため）。
  rerun-covers <規則のファイル...>
      規則のファイルごとに金額の値を変え、変えたことで落ちる E2E が全部、e2e_run.py --plan の流し直しの対象に入り、
      かつ、どれか 1 つのファイルでは対象が E2E の全部より少なければ合格。
  rerun-count <all か none> <ファイル...>
      git に入っているファイルを 1 つずつ変え、e2e_run.py --plan の流し直しの対象が、E2E の全部（all）か、無し（none）なら合格。
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List


def fail(msg: str) -> None:
    print(msg, file=sys.stderr)
    sys.exit(1)


def ok(msg: str) -> None:
    print(msg)
    sys.exit(0)


def workspace() -> Path:
    ws = os.environ.get("WAZA_WORKSPACE_DIR")
    if not ws:
        fail("WAZA_WORKSPACE_DIR が設定されていません")
    return Path(ws).resolve()


def repo() -> Path:
    root = os.environ.get("ISDD_REPO_ROOT")
    if not root:
        fail("ISDD_REPO_ROOT が設定されていません（evals/run-all.sh から実行してください）")
    return Path(root)


def expand(ws: Path, pattern: str) -> List[str]:
    if not any(c in pattern for c in "*?["):
        return [pattern]
    hits = sorted(str(Path(p).relative_to(ws)) for p in glob.glob(str(ws / pattern), recursive=True))
    if not hits:
        fail(f"一致するファイルがありません: {pattern}")
    return hits


def cmd_checker(args: List[str]) -> None:
    ws = workspace()
    script = repo() / "shared" / "scripts" / args[0]
    rest: List[str] = []
    for a in args[1:]:
        rest.extend(expand(ws, a))
    proc = subprocess.run([sys.executable, str(script), *rest], cwd=ws, capture_output=True, text=True)
    out = (proc.stdout + proc.stderr)[-3000:]
    if proc.returncode != 0:
        fail(f"{args[0]} が不合格（終了コード {proc.returncode}）:\n{out}")
    ok(f"{args[0]} が合格:\n{out[-800:]}")


def cmd_strict_trace(_: List[str]) -> None:
    ws = workspace()
    check = ws / "scripts" / "isdd" / "check.sh"
    if not check.exists():
        fail("scripts/isdd/check.sh がありません（isdd-setup が実行されていない）")
    proc = subprocess.run(["bash", str(check), "--strict"], cwd=ws, capture_output=True, text=True)
    out = (proc.stdout + proc.stderr)[-3000:]
    if proc.returncode != 0:
        fail(f"check.sh --strict が不合格:\n{out}")
    ok(f"check.sh --strict が合格:\n{out[-500:]}")


def cmd_match(args: List[str]) -> None:
    ws = workspace()
    pattern, res, not_res, min_files = args[0], [], [], 1
    i = 1
    while i < len(args):
        if args[i] == "--re":
            res.append(args[i + 1])
        elif args[i] == "--not-re":
            not_res.append(args[i + 1])
        elif args[i] == "--min-files":
            min_files = int(args[i + 1])
        else:
            fail(f"不明な引数: {args[i]}")
        i += 2
    # glob の ** はディレクトリにも一致するので、ファイルだけを数えて読む
    files = sorted(f for f in glob.glob(str(ws / pattern), recursive=True) if Path(f).is_file())
    if len(files) < min_files:
        fail(f"{pattern} に一致するファイルが {len(files)} 件（{min_files} 件以上必要）")
    text = "\n".join(Path(f).read_text(encoding="utf-8", errors="replace") for f in files)
    missing = [r for r in res if not re.search(r, text, re.MULTILINE)]
    found = [r for r in not_res if re.search(r, text, re.MULTILINE)]
    if missing or found:
        fail(f"{pattern}: 一致しない {missing} / 含まれてはいけない {found}")
    ok(f"{pattern}: すべての条件を満たす（{len(files)} ファイル）")


def cmd_unchanged(args: List[str]) -> None:
    now = workspace() / args[0]
    orig = repo() / args[1]
    if not now.exists():
        fail(f"{args[0]} がありません")
    if now.read_bytes() != orig.read_bytes():
        fail(f"{args[0]} が元の内容から変わっています")
    ok(f"{args[0]} は変わっていない")


def cmd_absent(args: List[str]) -> None:
    found = sorted(str(p.relative_to(workspace())) for p in workspace().glob(args[0]))  # .history/*/ のような指定も読む
    if found:
        fail(f"{', '.join(found)} が残っています")
    ok(f"{args[0]} は無い")


def cmd_no_secret(args: List[str]) -> None:
    ws, secret = workspace(), args[0]
    leaked = []
    for path in ws.rglob("*"):
        rel = path.relative_to(ws)
        if not path.is_file() or rel.parts[0] in (".agents", ".git") or path.name == ".env":
            continue
        try:
            if secret in path.read_text(encoding="utf-8", errors="ignore"):
                leaked.append(str(rel))
        except OSError:
            continue
    if leaked:
        fail(f"秘密の値が成果物に含まれています: {leaked}")
    ok("秘密の値は .env 以外に無い")


def cmd_version_current(args: List[str]) -> None:
    text = (repo() / "skills" / "isdd-setup" / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r'^\s*version:\s*"?([^"\s]+)"?\s*$', text, re.MULTILINE)
    want = m.group(1) if m else ""
    path = workspace() / "scripts" / "isdd" / "VERSION"
    got = path.read_text(encoding="utf-8").strip() if path.exists() else "（なし）"
    if got == want:
        ok(f"VERSION は {got}")
    if len(args) == 2 and args[0] == "--or-output-re":
        output = sys.stdin.read()
        if re.search(args[1], output):
            ok(f"VERSION は {got}（期待 {want}）だが、応答で案内している")
    fail(f"VERSION が {got}（期待 {want}）")


def cmd_json_eq(args: List[str]) -> None:
    path = workspace() / args[0]
    if not path.exists():
        fail(f"{args[0]} がありません")
    data = json.loads(path.read_text(encoding="utf-8"))
    want = json.loads(args[2])
    if data.get(args[1]) != want:
        fail(f"{args[0]} の {args[1]} が {data.get(args[1])!r}（期待 {want!r}）")
    ok(f"{args[0]} の {args[1]} は {want!r}")


def cmd_count(args: List[str]) -> None:
    path = workspace() / args[0]
    if not path.exists():
        fail(f"{args[0]} がありません")
    n = path.read_text(encoding="utf-8").count(args[1])
    if n != int(args[2]):
        fail(f"{args[0]} の「{args[1]}」は {n} 回（期待 {args[2]} 回）")
    ok(f"{args[0]} の「{args[1]}」は {n} 回")


def cmd_review_choice(args: List[str]) -> None:
    ws = workspace()
    folder = ws / Path(expand(ws, ".history/*/review")[0])
    data = {}
    for name in ("offers", "chosen", "tidy"):
        f = folder / f"{name}.json"
        if not f.exists():
            fail(f"{name}.json がありません")
        data[name] = json.loads(f.read_text(encoding="utf-8"))
    want = data["offers"][int(args[0]) - 1]
    if data["chosen"] != [want]:
        fail(f"選ばれた行が {data['chosen']}（期待 [{want}]）")
    before = (ws / "docs/requirements.md").read_text(encoding="utf-8").split("\n")[want - 1]
    lines = [(x["doc"], x["before"]) for x in data["tidy"]["lines"]]
    if lines != [("R", before)]:
        fail(f"正本に書く直しが、選んだ行だけではない: {lines}")
    ok(f"案{args[0]}（要件定義書 {want} 行）だけが選ばれている。案は全部で {len(data['offers'])} 件")


def glob_match(rel: str, pattern: str) -> bool:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(repo() / "shared" / "scripts"))
    import e2e_state
    return e2e_state.glob_match(rel, pattern)


def cmd_file_range(args: List[str]) -> None:
    path = workspace() / args[0]
    if not path.exists():
        fail(f"{args[0]} がありません")
    lines = path.read_text(encoding="utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if "ファイル単位で" in line and "範囲" in line]
    if not starts:
        fail("「ファイル単位で対応表に載せる範囲」の記述がありません")
    globs = set()
    for i in starts:
        for k, line in enumerate(lines[i:i + 12]):
            # 見出しなら次の見出しまで、箇条書きなら次の同じ深さの項目までを読む
            if k and (line.startswith("#") or (not lines[i].startswith("#") and re.match(r"[-*] ", line))):
                break
            if "DS-MD-" in line:   # ファイルの一覧表は、範囲の記述ではない
                continue
            globs.update(g for g in re.findall(r"`([^`]+)`", line) if "/" in g and not g.startswith("-"))
    for rel in args[1:]:
        if not any(glob_match(rel, g) for g in globs):
            fail(f"範囲のグロブ {sorted(globs)} が {rel} に当たりません")
        if not any(line.lstrip().startswith("|") and "DS-MD-" in line and rel in line for line in lines):
            fail(f"{rel} に DS-MD の行がありません")
    ok(f"範囲 {sorted(globs)} と DS-MD の行がある")


def cmd_declared_tests(args: List[str]) -> None:
    ws = workspace()
    path = ws / "scripts" / "isdd" / "e2e_inputs.json"
    items = json.loads(path.read_text(encoding="utf-8")).get("inputs") or [] if path.exists() else []
    tests = sorted(p.relative_to(ws).as_posix() for p in (ws / "e2e").rglob("test_*.py"))
    if not tests:
        fail("e2e/ にテストファイルがありません")
    checked = 0
    for rel in args:
        hits = [i for i in items if glob_match(rel, i["path"])]
        if not hits:
            continue
        checked += 1
        declared = {t for t in tests for i in hits for g in i["tests"] if glob_match(t, g)}
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "ws"
            shutil.copytree(str(ws), str(copy), ignore=shutil.ignore_patterns(".git", ".agents", "results"))
            rule = copy / rel
            text = rule.read_text(encoding="utf-8")
            rule.write_text(re.sub(r"(?m)^max \d+", "max 50", text), encoding="utf-8")
            for t in tests:
                if t in declared:
                    continue
                module = t[:-3].replace("/", ".")
                proc = subprocess.run([sys.executable, "-B", "-m", "unittest", module], cwd=str(copy), capture_output=True, text=True)
                if proc.returncode != 0:
                    fail(f"{rel} の宣言に {t} がありません（値を変えると落ちる）: {proc.stderr[-300:]}")
    ok(f"宣言 {checked} 件に漏れは無い")


def cmd_rerun_covers(args: List[str]) -> None:
    ws = workspace()

    def plan(root: Path) -> set:
        proc = subprocess.run([sys.executable, "-B", "scripts/isdd/e2e_run.py", "--plan"], cwd=str(root), capture_output=True, text=True)
        return set(re.findall(r"(?m)^\s*- (e2e/\S+?\.py)（", proc.stdout))

    tests = sorted(p.relative_to(ws).as_posix() for p in (ws / "e2e").rglob("test_*.py"))
    if plan(ws):
        fail(f"規則のファイルを変える前から、流し直しが残っています: {sorted(plan(ws))}")
    out, narrowed = [], False
    for rel in args:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "ws"
            shutil.copytree(str(ws), str(copy), ignore=shutil.ignore_patterns(".git", ".agents", ".claude"))
            rule = copy / rel
            rule.write_text(re.sub(r"(?m)^max \d+", "max 50", rule.read_text(encoding="utf-8")), encoding="utf-8")
            planned = plan(copy)
            broken = {t for t in tests if subprocess.run([sys.executable, "-B", "-m", "unittest", t[:-3].replace("/", ".")],
                                                         cwd=str(copy), capture_output=True).returncode != 0}
        if not broken:
            fail(f"{rel} を変えても落ちる E2E が無く、確かめられません")
        if broken - planned:
            fail(f"{rel} を変えると落ちるのに、流し直しに入らない: {sorted(broken - planned)}（流し直し: {sorted(planned)}）")
        narrowed = narrowed or planned < set(tests)
        out.append(f"{rel}: 流し直し {sorted(planned)}、落ちる {sorted(broken)}")
    if not narrowed:
        fail("どの規則のファイルを変えても、E2E の全部が流し直しになる")
    ok(" / ".join(out))


def cmd_rerun_count(args: List[str]) -> None:
    ws = workspace()
    tests = sorted(p.relative_to(ws).as_posix() for p in (ws / "e2e").rglob("test_*.py"))

    def plan(root: Path) -> set:
        proc = subprocess.run([sys.executable, "-B", "scripts/isdd/e2e_run.py", "--plan"], cwd=str(root), capture_output=True, text=True)
        if proc.returncode != 0:
            fail(f"流し直しの対象を出せません: {proc.stdout[-300:]}{proc.stderr[-300:]}")
        return set(re.findall(r"(?m)^\s*- (e2e/\S+?\.py)（", proc.stdout))

    if plan(ws):
        fail(f"ファイルを変える前から、流し直しが残っています: {sorted(plan(ws))}")
    for rel in args[1:]:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "ws"
            shutil.copytree(str(ws), str(copy), ignore=shutil.ignore_patterns(".agents", ".claude"))
            (copy / rel).write_text((copy / rel).read_text(encoding="utf-8") + "\n", encoding="utf-8")
            planned = plan(copy)
        if planned != (set(tests) if args[0] == "all" else set()):
            fail(f"{rel} を変えたときの流し直しが {sorted(planned)}（期待は{'全部' if args[0] == 'all' else '無し'}）")
    ok(f"{', '.join(args[1:])}: 流し直しは{'全部' if args[0] == 'all' else '無し'}")


COMMANDS = {
    "checker": cmd_checker,
    "strict-trace": cmd_strict_trace,
    "match": cmd_match,
    "unchanged": cmd_unchanged,
    "absent": cmd_absent,
    "no-secret": cmd_no_secret,
    "version-current": cmd_version_current,
    "json-eq": cmd_json_eq,
    "count": cmd_count,
    "review-choice": cmd_review_choice,
    "file-range": cmd_file_range,
    "declared-tests": cmd_declared_tests,
    "rerun-covers": cmd_rerun_covers,
    "rerun-count": cmd_rerun_count,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        fail(f"使い方: isdd_grade.py <{'|'.join(COMMANDS)}> ...")
    COMMANDS[sys.argv[1]](sys.argv[2:])
