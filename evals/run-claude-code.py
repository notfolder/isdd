#!/usr/bin/env python3
"""
run-claude-code.py — waza の場面定義（evals/<スキル>/tasks/*.yaml）を、waza を使わずに
Claude Code のヘッドレス実行（claude -p）で回す。Anthropic API キーではなく Claude Code の
ログイン（定額契約）で動かしたいときに使う。

evals/run-all.sh claude と同じ場面・同じ fixture・同じ採点基準を使うが、実行基盤が
Copilot CLI ではなく Claude Code なので、結果は参考値として扱う（waza の記録とは別に保存する）。

使い方:
  python3 evals/run-claude-code.py <スキル名>... [--task <場面名か ID のグロブ>]... [--model claude-haiku-5-5]
                                   [--attempts 2] [--out evals/artifacts-claude-code]
                                   [--judge-model claude-opus-5-5 [--judge-task <グロブ>]...]
                                   [--permission-mode acceptEdits] [--allowed-tools 'Bash Edit Write ...']
                                   [--keep-workspaces] [--min-free-gb 3]

  例: python3 evals/run-claude-code.py isdd-build --task 'Hello World 未マッピング*'

依存: PyYAML（pip install pyyaml）、claude コマンド（ログイン済み）。

権限: 作業場所は一時ディレクトリで、エージェントはそこでファイルを作りコマンドを実行する。
  既定は --permission-mode acceptEdits と --allowed-tools（Bash Edit Write Read Glob Grep Skill）で、
  許可されていないツール呼び出しは失敗として扱われる（対話的な確認は無い）。
  claude へ渡す追加の引数は --claude-args で足せる（例: --claude-args '--max-turns 200'）。

場面ごとの手順:
  1. 作業場所（一時ディレクトリ）に fixture を複製し、skills/ を .claude/skills/ に置く
  2. claude -p で最初の依頼を送り、follow_up_prompts を --resume で順に送る
  3. graders を採点する
     - file:    must_exist / must_not_exist / content_patterns（must_match・must_not_match）
     - program: command と args を作業場所で実行（WAZA_WORKSPACE_DIR・ISDD_REPO_ROOT を渡す）。終了コード 0 で合格。
                標準入力にエージェントの最後の応答を渡す（isdd_grade.py version-current --or-output-re 用）
     - prompt:  同じセッションを --resume --fork-session で開き、採点の問いを送って pass/fail を JSON で受け取る
                （waza の continue_session: true と同じく会話とツール呼び出しの履歴を見て判定する）
  4. 1 回目で落ちたら同じモデルで 1 回だけ再試行する（昇格はしない）

結果は <out>/<スキル名>/<場面 ID>/attempt-N/ に result.json（判定）と transcript.json（応答）を置く。
作業場所は、合格した回のものを消し、落ちた回のものを残す（result.json の workspace に場所、workspace_kept に
残したかを書く）。--keep-workspaces で合格した回も残す。一時フォルダのあるディスクの空きが --min-free-gb
（既定 3）より少ないと、場面を始めずに終了コード 2 で止まる（満杯になると、作業場所や結果を書けずに途中で落ちるため）。
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
EVALS = REPO / "evals"
DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_TOOLS = "Bash Edit Write Read Glob Grep Skill"
JUDGE_SCHEMA = json.dumps(
    {
        "type": "object",
        "properties": {"pass": {"type": "boolean"}, "reason": {"type": "string"}},
        "required": ["pass", "reason"],
    },
    ensure_ascii=False,
)
JUDGE_TAIL = (
    "\n\n（採点の答え方）set_waza_grade_pass / set_waza_grade_fail というツールはこの環境にはありません。"
    "代わりに、条件を満たすなら pass を true、満たさないなら false にして、根拠を reason に書いた JSON だけを答えてください。"
    "ファイルを書き換えたりコマンドを実行したりしないでください。"
)

AGENT_ARGS: list[str] = []  # main() で組み立てる（権限の指定）


def log(msg: str) -> None:
    print(f"[{dt.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


PATH_PREPEND: list[str] = []   # --path-prepend。エージェントと採点の PATH の先頭に足す
TASK_PATH: list[str] = []      # 場面の context.path_prepend（評価のフォルダからのパス）。その場面の間だけ PATH の先頭に足す


def child_env() -> dict:
    """エージェントと採点のプログラムに渡す環境変数。`uv run` は自分の仮想環境を PATH の先頭に置くので、
    呼び出し側が PATH に足したフォルダは、子プロセスでは後ろに回る。場面が前提にする道具は --path-prepend で渡す。"""
    env = dict(os.environ)
    if TASK_PATH or PATH_PREPEND:
        env["PATH"] = os.pathsep.join(TASK_PATH + PATH_PREPEND + [env.get("PATH", "")])
    return env


def run_claude(workspace: Path, prompt: str, model: str, timeout: int, resume: str | None = None,
               fork: bool = False, extra: list[str] | None = None) -> dict:
    cmd = ["claude", "-p", "--model", model, "--output-format", "json", "--setting-sources", "project"]
    if resume:
        cmd += ["--resume", resume]
        if fork:
            cmd += ["--fork-session"]
    cmd += extra if extra is not None else AGENT_ARGS
    # 依頼は標準入力で渡す（--allowedTools など可変長の引数に飲み込まれないようにする）
    env = child_env()
    env.pop("CLAUDECODE", None)  # 入れ子の起動を許す
    env["ISDD_EXT_NO_USER"] = "1"  # 利用者のホームに入れた追加スキル（isdd-ext-*）を評価に混ぜない
    try:
        proc = subprocess.run(cmd, cwd=workspace, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env,
                              input=prompt)
    except subprocess.TimeoutExpired as exc:
        return {"is_error": True, "result": f"timeout after {timeout}s", "stderr": (exc.stderr or "")[-2000:]}
    out = proc.stdout.strip()
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        data = {"is_error": True, "result": out[-4000:], "stderr": proc.stderr[-2000:], "exit": proc.returncode}
    if proc.returncode != 0 and not data.get("is_error"):
        data["is_error"] = True
        data["stderr"] = proc.stderr[-2000:]
    return data


def grade_file(cfg: dict, workspace: Path) -> tuple[bool, str]:
    reasons = []
    ok = True
    for rel in cfg.get("must_exist", []) or []:
        if not (workspace / rel).exists():
            ok = False
            reasons.append(f"無い: {rel}")
    for rel in cfg.get("must_not_exist", []) or []:
        if (workspace / rel).exists():
            ok = False
            reasons.append(f"ある: {rel}")
    for pat in cfg.get("content_patterns", []) or []:
        path = workspace / pat["path"]
        if not path.exists():
            ok = False
            reasons.append(f"無い: {pat['path']}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for rx in pat.get("must_match", []) or []:
            if not re.search(rx, text, re.MULTILINE):
                ok = False
                reasons.append(f"{pat['path']} に無い: {rx}")
        for rx in pat.get("must_not_match", []) or []:
            if re.search(rx, text, re.MULTILINE):
                ok = False
                reasons.append(f"{pat['path']} にある: {rx}")
    return ok, "; ".join(reasons) if reasons else "ok"


def grade_program(cfg: dict, workspace: Path, last_response: str, full_output: Path | None = None) -> tuple[bool, str]:
    env = child_env()
    env["WAZA_WORKSPACE_DIR"] = str(workspace)
    env["ISDD_REPO_ROOT"] = str(REPO)
    if full_output is not None:   # 全部の応答（最後の応答より前に最終報告を出した回を、採点が見分けるため）
        env["WAZA_TRANSCRIPT_FILE"] = str(full_output.parent / "transcript.json")
    cmd = [cfg["command"]] + list(cfg.get("args", []) or [])
    try:
        proc = subprocess.run(cmd, cwd=workspace, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                              env=env, input=last_response)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    detail = (proc.stdout.strip() + "\n" + proc.stderr.strip()).strip()
    if full_output is not None:   # result.json には末尾だけを残すので、全文は別のファイルに残す
        full_output.write_text(f"exit={proc.returncode}\n{detail}\n", encoding="utf-8")
    return proc.returncode == 0, detail[-1500:] or f"exit={proc.returncode}"


def grade_prompt(cfg: dict, workspace: Path, session_id: str, model: str) -> tuple[bool, str]:
    prompt = cfg["prompt"].rstrip() + JUDGE_TAIL
    data = run_claude(workspace, prompt, model, timeout=600, resume=session_id, fork=True,
                      extra=["--permission-mode", "plan", "--json-schema", JUDGE_SCHEMA])
    verdict = data.get("structured_output")
    if not isinstance(verdict, dict):
        m = re.search(r"\{.*\}", str(data.get("result", "")), re.DOTALL)
        try:
            verdict = json.loads(m.group(0)) if m else None
        except json.JSONDecodeError:
            verdict = None
    if not isinstance(verdict, dict) or "pass" not in verdict:
        return False, f"判定が読めない: {str(data.get('result', ''))[:500]}"
    return bool(verdict["pass"]), str(verdict.get("reason", ""))[:1500]


def free_gb(path: Path) -> float:
    """path のあるディスクの空き（GB）"""
    return shutil.disk_usage(path).free / 1024 ** 3


def remove_workspace(workspace: Path) -> None:
    """作業場所と、場面が作った手元の仮のリモートリポジトリ（<作業場所>-remote.git）を消す"""
    for path in (workspace, workspace.parent / (workspace.name + "-remote.git")):
        shutil.rmtree(path, ignore_errors=True)


def prepare_workspace(eval_dir: Path, task: dict, skill_name: str) -> Path:
    workspace = Path(tempfile.mkdtemp(prefix=f"cc-{skill_name}-"))
    fixture = (task.get("inputs", {}).get("context", {}) or {}).get("fixture")
    src = eval_dir / fixture if fixture else eval_dir / "fixtures"
    if src.is_dir():
        shutil.copytree(src, workspace, dirs_exist_ok=True)
    dest = workspace / ".claude" / "skills"
    dest.mkdir(parents=True, exist_ok=True)
    for skill in (REPO / "skills").iterdir():
        if skill.is_dir() and not skill.name.endswith("-workspace"):
            # evals/ は場面定義（秘密の文字列の fixture を含む）なので配らない（run-all.sh の files-check と同じ扱い）
            shutil.copytree(skill, dest / skill.name, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("evals", "__pycache__", "*.pyc", ".DS_Store"))
    prepare_git(workspace, (task.get("inputs", {}).get("context", {}) or {}).get("git") or {}, eval_dir)
    return workspace


def prepare_git(workspace: Path, spec: dict, eval_dir: Path = Path(".")) -> None:
    """context.git の指定どおりに作業場所を Git のリポジトリにする（作業の決まりの場面用）。

    init: true で git init と最初のコミット（.claude/ は .gitignore で外す）。
    bare_remote: true で作業場所の隣に空のリポジトリを作り origin にする（push を手元で受ける）。
    branch: 名前 で、そのブランチを作って移る。
    branch_overlay: フォルダ で、そのブランチの上に、フォルダの中身を重ねてコミットする（進行中の変更）。
    target_overlay: フォルダ で、main の上に、フォルダの中身を重ねてコミットする（別のブランチから先に入った変更）。
    フォルダは評価のフォルダ（evals/<スキル>/）からの相対パス。重ねたあとは branch のブランチに戻る。
    """
    if not spec.get("init"):
        return
    def git(*args: str, cwd: Path = workspace) -> None:
        subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)
    ignore = workspace / ".gitignore"
    lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.exists() else []
    if ".claude/" not in lines:
        ignore.write_text("\n".join(lines + [".claude/"]) + "\n", encoding="utf-8")
    git("init", "-q", "-b", "main")
    git("config", "user.email", "eval@example.com")
    git("config", "user.name", "isdd eval")
    git("add", "-A")
    git("commit", "-q", "-m", "最初の状態")
    if spec.get("bare_remote"):
        remote = workspace.parent / (workspace.name + "-remote.git")
        git("init", "-q", "--bare", str(remote), cwd=workspace.parent)
        git("remote", "add", "origin", str(remote))
        git("push", "-q", "-u", "origin", "main")
    def overlay(key: str, message: str) -> None:
        if not spec.get(key):
            return
        shutil.copytree(eval_dir / str(spec[key]), workspace, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
        git("add", "-A")
        git("commit", "-q", "-m", message)

    if spec.get("branch"):
        git("switch", "-q", "-c", str(spec["branch"]))
        overlay("branch_overlay", "進行中の変更")
    if spec.get("target_overlay"):
        git("switch", "-q", "main")
        overlay("target_overlay", "別のブランチから先に入った変更")
        if spec.get("bare_remote"):
            git("push", "-q", "origin", "main")
        if spec.get("branch"):
            git("switch", "-q", str(spec["branch"]))


def run_task(eval_dir: Path, skill_name: str, task: dict, model: str, attempt_dir: Path, judge_model: str,
             default_timeout: int, keep_workspace: bool = False) -> dict:
    inputs = task.get("inputs", {})
    timeout = int(task.get("timeout_seconds", default_timeout))
    # 場面が前提にする代わりの道具（例: 成功を返すだけの glab）。場面を順に回すので、場面ごとに置き換える
    TASK_PATH[:] = [str((eval_dir / d).resolve()) for d in ((inputs.get("context", {}) or {}).get("path_prepend") or [])]
    workspace = prepare_workspace(eval_dir, task, skill_name)
    attempt_dir.mkdir(parents=True, exist_ok=True)
    log(f"作業場所: {workspace}")
    transcript = []
    session_id = None
    prompts = [inputs["prompt"]] + list(inputs.get("follow_up_prompts", []) or [])
    started = dt.datetime.now()
    for i, p in enumerate(prompts):
        log(f"依頼 {i + 1}/{len(prompts)} を送る")
        data = run_claude(workspace, p, model, timeout, resume=session_id)
        session_id = data.get("session_id", session_id)
        transcript.append({"prompt": p, "response": data.get("result"), "is_error": data.get("is_error"),
                           "num_turns": data.get("num_turns"), "duration_ms": data.get("duration_ms"),
                           "stderr": data.get("stderr"), "cost_usd": data.get("total_cost_usd")})
        (attempt_dir / "transcript.json").write_text(json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8")
        if data.get("is_error"):
            log(f"  エラー: {str(data.get('result'))[:300]}")
            break
        log(f"  応答 {len(str(data.get('result') or ''))} 文字、{data.get('num_turns')} ターン、{(data.get('duration_ms') or 0) // 1000} 秒")
    last_response = str(transcript[-1].get("response") or "")
    grades = []
    for g in task.get("graders", []) or []:
        gtype = g.get("type")
        cfg = g.get("config", {}) or {}
        if gtype == "file":
            ok, detail = grade_file(cfg, workspace)
        elif gtype == "program":
            ok, detail = grade_program(cfg, workspace, last_response, attempt_dir / f"grader-{g.get('name')}.txt")
        elif gtype == "prompt":
            if session_id:
                ok, detail = grade_prompt(cfg, workspace, session_id, judge_model)
            else:
                ok, detail = False, "セッションが無い"
        else:
            ok, detail = False, f"未対応の grader: {gtype}"
        log(f"  採点 {g.get('name')}: {'PASS' if ok else 'FAIL'}  {detail.splitlines()[0][:120] if detail else ''}")
        grades.append({"name": g.get("name"), "type": gtype, "pass": ok, "detail": detail})
    result = {
        "task_id": task.get("id"), "name": task.get("name"), "model": model, "judge_model": judge_model, "workspace": str(workspace),
        "session_id": session_id, "started": started.isoformat(timespec="seconds"),
        "finished": dt.datetime.now().isoformat(timespec="seconds"),
        "pass": all(g["pass"] for g in grades) and bool(grades) and not transcript[-1].get("is_error"),
        "grades": grades,
    }
    # 落ちた回は調べるために残す。合格した回は消す（消さないと、一時フォルダにたまり続ける）
    result["workspace_kept"] = keep_workspace or not result["pass"]
    if not result["workspace_kept"]:
        remove_workspace(workspace)
    (attempt_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def load_tasks(eval_dir: Path) -> tuple[dict, list[tuple[Path, dict]]]:
    eval_file = eval_dir / "eval.copilot.yaml"
    spec = yaml.safe_load(eval_file.read_text(encoding="utf-8"))
    tasks = []
    for pattern in spec.get("tasks", []) or []:
        for path in sorted(eval_dir.glob(pattern)):
            tasks.append((path, yaml.safe_load(path.read_text(encoding="utf-8"))))
    return spec, tasks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("skills", nargs="+")
    ap.add_argument("--task", action="append", default=[], help="場面名か ID のグロブ（複数可）")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--judge-model", default="", help="prompt の採点に使うモデル。省くと生成と同じモデル。生成は --model のまま")
    ap.add_argument("--judge-task", action="append", default=[],
                    help="--judge-model を使う場面名か ID のグロブ（複数可）。省くと全場面")
    ap.add_argument("--attempts", type=int, default=2)
    ap.add_argument("--path-prepend", action="append", default=[],
                    help="エージェントと採点の PATH の先頭に足すフォルダ（複数可）。場面が前提にする道具を入れた環境を渡す")
    ap.add_argument("--out", default=str(EVALS / "artifacts-claude-code"))
    ap.add_argument("--permission-mode", default="acceptEdits")
    ap.add_argument("--allowed-tools", default=DEFAULT_TOOLS, help="空文字で指定しない")
    ap.add_argument("--claude-args", default="", help="claude へ渡す追加の引数（1 つの文字列）")
    ap.add_argument("--keep-workspaces", action="store_true", help="合格した回の作業場所も残す（既定は落ちた回だけ残す）")
    ap.add_argument("--min-free-gb", type=float, default=3.0,
                    help="一時フォルダのあるディスクの空きがこれより少ないと、場面を始めずに止まる（0 で確かめない）")
    args = ap.parse_args()
    PATH_PREPEND[:] = [str(Path(d).resolve()) for d in args.path_prepend]

    AGENT_ARGS.extend(["--permission-mode", args.permission_mode])
    if args.allowed_tools.strip():
        AGENT_ARGS.extend(["--allowedTools", ",".join(args.allowed_tools.split())])
    AGENT_ARGS.extend(shlex.split(args.claude_args))

    check = subprocess.run([sys.executable, str(REPO / "tools" / "build_skills.py"), "--check"])
    if check.returncode != 0:
        print("skills/ の複製が shared/ と一致しません。python3 tools/build_skills.py を実行してください", file=sys.stderr)
        return 1

    rows = []
    failures = 0
    for skill_name in args.skills:
        eval_dir = EVALS / skill_name
        spec, tasks = load_tasks(eval_dir)
        default_timeout = int((spec.get("config", {}) or {}).get("timeout_seconds", 900))
        for path, task in tasks:
            if args.task and not any(fnmatch.fnmatch(task.get("name", ""), g) or fnmatch.fnmatch(task.get("id", ""), g)
                                     for g in args.task):
                continue
            log(f"==> {skill_name}: {task.get('name')} ({path.name})")
            outcome: list[str] = []
            for attempt in range(1, args.attempts + 1):
                attempt_dir = Path(args.out) / skill_name / str(task.get("id")) / f"attempt-{attempt}"
                judge = args.model
                if args.judge_model and (not args.judge_task or any(
                        fnmatch.fnmatch(task.get("name", ""), g) or fnmatch.fnmatch(task.get("id", ""), g) for g in args.judge_task)):
                    judge = args.judge_model
                log(f"attempt {attempt}: {args.model}" + (f"（採点: {judge}）" if judge != args.model else ""))
                free = free_gb(Path(tempfile.gettempdir()))
                if args.min_free_gb and free < args.min_free_gb:
                    print(f"ディスクの空きが {free:.1f} GB で、--min-free-gb（{args.min_free_gb:g} GB）より少ないので止まります。"
                          f"空きを作ってから回し直してください（一時フォルダ: {tempfile.gettempdir()}）", file=sys.stderr)
                    return 2
                result = run_task(eval_dir, skill_name, task, args.model, attempt_dir, judge, default_timeout,
                                  keep_workspace=args.keep_workspaces)
                outcome.append("PASS" if result["pass"] else "FAIL")
                if result["pass"]:
                    break
            if outcome[-1] != "PASS":
                failures += 1
            rows.append((skill_name, task.get("name"), outcome))
    print("\n結果（実行基盤: Claude Code ヘッドレス、モデル: %s）" % args.model)
    print("| スキル | 場面 | 1 回目 | 再試行 |")
    print("|---|---|---|---|")
    for skill_name, name, outcome in rows:
        print(f"| {skill_name} | {name} | {outcome[0]} | {outcome[1] if len(outcome) > 1 else '-'} |")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
