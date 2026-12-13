#!/usr/bin/env python3
"""
isdd_ext_list.py — isdd の追加スキル（isdd-ext-*）を探して一覧にする

目的:
  isdd のスキルが、環境情報（プロキシや TLS 検査など）・連携先の知識・作業の決まり（バージョン管理と
  issue 管理）・組織の設定値を持つ追加スキルを見落とさずに読めるようにする。規則は references/extension-rules.md にある。

追加スキルとみなす条件（すべて満たすもの）:
  - フォルダ名が isdd-ext- で始まり、直下に SKILL.md がある
  - SKILL.md の frontmatter の name がフォルダ名と同じ
  - frontmatter の metadata の isdd-ext が environment・connector・workflow・settings のどれか
    （connector は metadata.system、workflow は metadata.service が要る。settings は metadata.parent を任意で持つ）

探す場所（上にあるほど優先。同じ名前の追加スキルは、先に見つかったものだけを使う）:
  1. 環境変数 ISDD_EXT_PATH に並べたフォルダ（os.pathsep 区切り）
  2. プロジェクト（カレントディレクトリ）の .agents/skills、.claude/skills、.github/skills。
     Git のリポジトリの中なら、親フォルダをリポジトリのいちばん上まで、近い順に同じように探す
  3. このスクリプトを同梱しているスキルの隣（<スキルの置き場所>/isdd-ext-*）
  4. ホームの .agents/skills、.claude/skills、.copilot/skills
     （環境変数 ISDD_EXT_NO_USER=1 のときは探さない）

更新が届かない入れ方の警告（stale）:
  gh skill install は、入れた SKILL.md の frontmatter の metadata に出どころを書き足す。
  - github-repo と github-path（GitHub から入れた）: gh skill update は、配布元のリポジトリから
    スキルの決まった置き場所（skills/<名前>、skills/<区分>/<名前>、<前置き>/skills/<名前>、
    リポジトリ直下の <名前>）だけを探して照合する。github-path がそのどれでもないと、更新があっても
    「最新」と扱われて届かないので警告する（2026-11-30 に gh 2.97.0 で確かめた）
  - local-path（gh skill install --from-local で手元のフォルダから入れた）: gh skill update では
    更新されない。元のフォルダが無いか、元の SKILL.md の metadata.version と違えば、入れ直しが要るので警告する
  出どころの記録が無いもの（手で置いた、プロジェクトのリポジトリに入っている）は警告しない。

出力:
  既定は人が読む一覧。--json で JSON（{"extensions": [...], "shadowed": [...], "invalid": [...], "stale": [...]}）。
  見つからなくても終了コードは 0（追加スキルは任意のため）。宣言が壊れているものは invalid に出し、
  終了コード 0 のまま警告する（壊れた追加スキルで本体の作業を止めないため）。

依存: 標準ライブラリだけ。Python 3.9 以上。
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PREFIX = "isdd-ext-"
KINDS = ("environment", "connector", "workflow", "settings")
PROJECT_ROOTS = (".agents/skills", ".claude/skills", ".github/skills")
USER_ROOTS = (".agents/skills", ".claude/skills", ".copilot/skills")
META_KEYS = ("isdd-ext", "version", "system", "service", "parent", "github-repo", "github-path", "local-path")


def read_frontmatter(path: Path) -> Optional[Dict[str, str]]:
    """SKILL.md の frontmatter から name と metadata の isdd-ext・version・system・service・parent と、
    gh skill install が書き足す出どころ（github-repo・github-path・local-path）を読む。

    frontmatter が無ければ None。YAML の全機能は読まない（追加スキルの宣言は 1 行 1 項目で書く決まり）。
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or lines[0].strip() != "---":
        return None
    found: Dict[str, str] = {}
    in_metadata = False
    for line in lines[1:]:
        if line.strip() == "---":
            return found
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indented = line[0] in (" ", "\t")
        key, sep, value = line.strip().partition(":")
        if not sep:
            continue
        value = value.strip().strip("\"'")
        if not indented:
            in_metadata = key == "metadata"
            if key == "name":
                found["name"] = value
        elif in_metadata and key in META_KEYS:
            found[key] = value
    return None  # 閉じの --- が無い


def project_dirs(cwd: Path) -> List[Path]:
    """カレントディレクトリから、Git のリポジトリのいちばん上までのフォルダを、近い順に返す。

    リポジトリの中でなければ、カレントディレクトリだけを返す（リポジトリの外の親フォルダは探さない）。
    `.git` はフォルダでもファイル（worktree）でもよい。
    """
    chain = [cwd]
    for d in [cwd, *cwd.parents]:
        if (d / ".git").exists():
            return chain
        chain.append(d.parent)
    return [cwd]


def follows_skill_layout(github_path: str, name: str) -> bool:
    """github-path が、gh skill update が照合するスキルの置き場所のどれかなら True。"""
    parts = [p for p in github_path.strip("/").split("/") if p]
    if not parts or parts[-1] != name:
        return False
    if len(parts) == 1:  # リポジトリ直下の <名前>
        return True
    if parts[-2] == "skills":  # skills/<名前>、<前置き>/skills/<名前>
        return True
    return len(parts) == 3 and parts[0] == "skills"  # skills/<区分>/<名前>


def update_problem(entry: dict, meta: Dict[str, str]) -> Optional[str]:
    """入れ方のせいで更新が届かないときに、その理由と直し方を返す。問題が無ければ None。"""
    if meta.get("github-repo"):
        path = meta.get("github-path", "")
        if follows_skill_layout(path, entry["name"]):
            return None
        return ("%s の %s から入れたが、gh skill update はこの場所のスキルを照合しないので、更新が届かない。"
                "配布元が skills/ に置いているものを gh skill install で入れ直す" % (meta["github-repo"], path or "（場所の記録なし）"))
    local = meta.get("local-path")
    if not local:
        return None
    source = Path(local) / "SKILL.md"
    if not source.is_file():
        return ("手元のフォルダ %s から入れたが、そのフォルダが無い。gh skill update では更新されないので、"
                "配布元から入れ直す" % local)
    source_meta = read_frontmatter(source) or {}
    if source_meta.get("version", "") != entry["version"]:
        return ("手元のフォルダ %s の版（%s）と、入っている版（%s）が違う。gh skill update では更新されないので、"
                "gh skill install --from-local --force で入れ直す" % (local, source_meta.get("version") or "版の記載なし",
                                                                  entry["version"] or "版の記載なし"))
    return None


def search_roots(cwd: Path, script: Path, home: Optional[Path], extra: str, no_user: bool) -> List[Tuple[str, Path]]:
    roots: List[Tuple[str, Path]] = []
    for item in extra.split(os.pathsep):
        if item.strip():
            roots.append(("ISDD_EXT_PATH", Path(item.strip()).expanduser()))
    for d in project_dirs(cwd):
        for rel in PROJECT_ROOTS:
            roots.append(("プロジェクト", d / rel))
    # このスクリプトは <スキルの置き場所>/<スキル>/scripts/ にある
    roots.append(("スキルの隣", script.resolve().parent.parent.parent))
    if home is not None and not no_user:
        for rel in USER_ROOTS:
            roots.append(("ユーザー", home / rel))
    return roots


def discover(roots: List[Tuple[str, Path]]) -> Dict[str, list]:
    extensions: List[dict] = []
    shadowed: List[dict] = []
    invalid: List[dict] = []
    stale: List[dict] = []
    seen_dirs = set()
    by_name: Dict[str, dict] = {}
    for scope, root in roots:
        if not root.is_dir():
            continue
        for skill_dir in sorted(root.glob(PREFIX + "*")):
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.is_file():
                continue
            real = skill_dir.resolve()
            if real in seen_dirs:  # .claude/skills が .agents/skills へのリンクのときなど
                continue
            seen_dirs.add(real)
            meta = read_frontmatter(skill_md)
            entry = {"name": skill_dir.name, "path": str(skill_md), "scope": scope}
            if meta is None:
                invalid.append({**entry, "reason": "frontmatter が読めない"})
                continue
            if meta.get("name") != skill_dir.name:
                invalid.append({**entry, "reason": "name がフォルダ名と違う（%s）" % meta.get("name", "無し")})
                continue
            kind = meta.get("isdd-ext", "")
            if kind not in KINDS:
                invalid.append({**entry, "reason": "metadata.isdd-ext が %s のどれでもない（%s）" % ("・".join(KINDS), kind or "無し")})
                continue
            entry.update({"kind": kind, "version": meta.get("version", ""), "system": meta.get("system", ""),
                          "service": meta.get("service", ""), "parent": meta.get("parent", "")})
            if kind == "connector" and not entry["system"]:
                invalid.append({**entry, "reason": "connector なのに metadata.system（連携先の英語名）が無い"})
                continue
            if kind == "workflow" and not entry["service"]:
                invalid.append({**entry, "reason": "workflow なのに metadata.service（github・gitlab などのサービス名）が無い"})
                continue
            if entry["name"] in by_name:
                shadowed.append({**entry, "used": by_name[entry["name"]]["path"]})
                continue
            by_name[entry["name"]] = entry
            extensions.append(entry)
            problem = update_problem(entry, meta)
            if problem:
                stale.append({"name": entry["name"], "path": entry["path"], "reason": problem})
    return {"extensions": extensions, "shadowed": shadowed, "invalid": invalid, "stale": stale}


def kind_label(e: dict) -> str:
    if e["kind"] == "environment":
        return "環境情報"
    if e["kind"] == "connector":
        return "連携先の知識（%s）" % e["system"]
    if e["kind"] == "workflow":
        return "作業の決まり（%s）" % e["service"]
    return "設定（親: %s）" % e["parent"] if e.get("parent") else "設定（いちばん上の段）"


def main() -> int:
    ap = argparse.ArgumentParser(description="isdd の追加スキル（isdd-ext-*）を探して一覧にする")
    ap.add_argument("--json", action="store_true", help="JSON で出力する")
    ap.add_argument("--cwd", default=".", help="プロジェクトのルート（既定はカレントディレクトリ）")
    args = ap.parse_args()

    home_env = os.environ.get("HOME") or os.environ.get("USERPROFILE")
    home = Path(home_env) if home_env else None
    roots = search_roots(Path(args.cwd).resolve(), Path(__file__), home,
                         os.environ.get("ISDD_EXT_PATH", ""), os.environ.get("ISDD_EXT_NO_USER", "") == "1")
    result = discover(roots)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    exts = result["extensions"]
    if not exts:
        print("追加スキル: 無し（isdd-ext-* は見つかりませんでした）")
    else:
        print("追加スキル: %d 件。下の SKILL.md を読み、extension-rules.md に従って使う（設定値は isdd_settings.py で確かめる）" % len(exts))
        for e in exts:
            label = kind_label(e)
            print("  - %s %s [%s] 場所: %s（%s）" % (e["name"], e["version"] or "版の記載なし", label, e["path"], e["scope"]))
    for s in result["shadowed"]:
        print("  使わない: %s（%s）。同じ名前の %s を優先した" % (s["name"], s["path"], s["used"]))
    for i in result["invalid"]:
        print("  警告: %s（%s）は追加スキルとして読まない。理由: %s" % (i["name"], i["path"], i["reason"]))
    for s in result["stale"]:
        print("  警告: %s（%s）は使うが、入れ方に問題がある。%s" % (s["name"], s["path"], s["reason"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
