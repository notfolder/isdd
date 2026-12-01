#!/usr/bin/env python3
"""サブエージェントに任せる流れ（agent）と、同じセッションで続ける流れ（noagent）の時間の比べ。条件は README.md。

使用方法: python3 measure/delegation/run.py --arm agent|noagent --date YYYYMMDD [--model M] [--responder-model M] [--max-rounds 20]
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
from agentrun import NO_USER_RULES, ancestor_rules, ask_responder_ex, seconds_until_reset  # noqa: E402

SKILLS = ["isdd-spec", "isdd-build", "isdd-setup", "isdd-reverse-engineering", "isdd-extension", "isdd-settings"]
BASE_TOOLS = ["Bash", "Read", "Write", "Edit", "MultiEdit", "Glob", "Grep", "LS", "Skill", "TodoWrite"]
REQUEST = "isdd-spec を実行して。やることを登録して、一覧で見て、終わったら完了にできる CLI を作りたい（自分 1 人で使う）"
FINAL_MARK = "から始めてください"


def run_dev(workdir: Path, prompt: str, model: str, session: str, arm: str, timeout_min: int = 90) -> dict:
    tools = BASE_TOOLS + (["Agent"] if arm == "agent" else [])
    cmd = ["claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose", "--setting-sources", "project",
           "--settings", NO_USER_RULES, "--permission-mode", "acceptEdits", "--allowedTools", ",".join(tools)]
    if arm == "noagent":
        cmd += ["--disallowedTools", "Agent"]
    if session:
        cmd += ["--resume", session]
    env = dict(os.environ)
    env.pop("CLAUDECODE", None)
    env["ISDD_EXT_NO_USER"] = "1"
    started = time.time()
    proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=timeout_min * 60, env=env, input=prompt)
    data = {"tool_names": {}, "skills_visible": None, "tools_visible": None}
    for line in proc.stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        t = ev.get("type")
        if t == "system" and ev.get("subtype") == "init":
            data["session_id"] = ev.get("session_id")
            data["skills_visible"] = sorted(ev.get("slash_commands") or [])
            data["tools_visible"] = sorted(ev.get("tools") or [])
        elif t == "assistant":
            for c in ev.get("message", {}).get("content", []):
                if c.get("type") == "tool_use":
                    data["tool_names"][c["name"]] = data["tool_names"].get(c["name"], 0) + 1
        elif t == "result":
            for k in ("usage", "total_cost_usd", "num_turns", "result", "duration_ms", "is_error"):
                data[k] = ev.get(k)
            data["session_id"] = ev.get("session_id", data.get("session_id"))
    data["wall_sec"] = round(time.time() - started, 1)
    if "result" not in data:
        data["error"] = (proc.stdout + proc.stderr)[-2000:]
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=["agent", "noagent"], required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--responder-model", default="claude-haiku-5-5")
    ap.add_argument("--max-rounds", type=int, default=20)
    args = ap.parse_args()

    workdir = Path(f"/Users/Shared/isdd-try/deleg-{args.arm}-{args.date}")
    rules = ancestor_rules(workdir)
    if rules:
        print(f"作業フォルダの親に規則ファイルがあるので止める: {rules}", file=sys.stderr)
        return 2
    if workdir.exists():
        print(f"作業フォルダが既にある（上書きしない）: {workdir}", file=sys.stderr)
        return 2
    (workdir / ".claude" / "skills").mkdir(parents=True)
    for s in SKILLS:
        shutil.copytree(REPO / "skills" / s, workdir / ".claude" / "skills" / s, ignore=shutil.ignore_patterns("evals"))
    subprocess.run(["git", "init", "-q"], cwd=workdir, check=True)
    out = HERE / "results" / f"{args.arm}-{args.date}"
    out.mkdir(parents=True, exist_ok=True)
    ledger = (HERE / "ledger.md").read_text(encoding="utf-8")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()

    turns, session, prompt = [], "", REQUEST
    for i in range(1, args.max_rounds + 1):
        t0 = time.time()
        d = run_dev(workdir, prompt, args.model, session, args.arm)
        text = str(d.get("result") or "")
        if "hit your" in text and "limit" in text:
            wait = seconds_until_reset(text)
            print(f"[{time.strftime('%H:%M:%S')}] 利用上限。{wait // 60} 分待ってやり直す", flush=True)
            time.sleep(wait)
            continue
        session = d.get("session_id") or session
        turn = {"round": i, "started": time.strftime("%H:%M:%S", time.localtime(t0)), "prompt": prompt, "response": text,
                "wall_sec": d["wall_sec"], "duration_ms": d.get("duration_ms"), "num_turns": d.get("num_turns"),
                "usage": d.get("usage"), "tool_names": d["tool_names"], "error": d.get("error")}
        if i == 1:
            turn["skills_visible"], turn["tools_visible"] = d.get("skills_visible"), d.get("tools_visible")
        turns.append(turn)
        (out / "turns.json").write_text(json.dumps(turns, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[{time.strftime('%H:%M:%S')}] {args.arm} 往復 {i}: {d['wall_sec']} 秒、ツール {sum(d['tool_names'].values())} 回 {d['tool_names']}", flush=True)
        if d.get("error") or FINAL_MARK in text:
            break
        r = ask_responder_ex(ledger, text, args.responder_model, workdir)
        if not r["text"]:
            print("依頼者役の返事が取れなかったので止める", flush=True)
            break
        prompt = r["text"]
        print(f"    依頼者役: {prompt[:100]}", flush=True)

    summary = {"arm": args.arm, "model": args.model, "repo_commit": commit, "session_id": session, "workdir": str(workdir),
               "rounds": len(turns), "finished": bool(turns) and FINAL_MARK in turns[-1]["response"],
               "dev_wall_sec_total": round(sum(t["wall_sec"] for t in turns), 1)}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
