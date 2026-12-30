#!/usr/bin/env python3
"""
isdd_settings.py — isdd の設定値を、組織の設定スキルとプロジェクトの設定ファイルから決める

目的:
  組織の既定値を追加スキル（種類 settings）で配り、プロジェクトごとに docs/isdd_settings.md で変えられるようにする。
  どの値が使われ、どこから来たかを、isdd のスキルが開始時に同じ方法で確かめられるようにする。
  規則は references/extension-rules.md の「設定値」にある。

設定名を決められるもの:
  - isdd 本体（このスクリプトの BODY_SETTINGS。reader、org、workflow、作業の決まりに共通の設定、
    サブエージェントのモデルの等級 model.*、見直しで直すか review.fix、手順書のテンプレートの場所 operations.runbook_template）
  - 種類 environment・connector・workflow の追加スキルの「## 設定値」の表
    （列: 設定名 | 選べる値 | 既定値 | 内容。設定名は「[スキル名から isdd-ext- を除いたもの].[項目]」。
     workflow は、作業の決まりに共通の設定の既定値を、そのサービス用に書き換えてもよい）
  種類 settings の追加スキルとプロジェクトの設定ファイルは、決められた設定名に値を入れるだけ。

値を探す順番:
  1. プロジェクトの docs/isdd_settings.md（「## 設定値」の表。列: 設定名 | 値 | 理由 | 決めた日）
  2. 使う設定スキルの鎖を、いちばん下の段から親（metadata.parent）へ順に
     （「## 設定値」の表。列: 設定名 | 値 | 固定 | 理由）
  3. 使う作業の決まりの既定値、isdd 本体か追加スキルの既定値
  上の段で「固定: はい」にした値を、下の段かプロジェクトで別の値にしているとエラー。

モデルの等級の読み替え:
  model.* のどれかが「本体と同じ」以外なら、種類 environment の追加スキルの「## モデルの等級」の表
  （列: エージェント | 上位 | 標準 | 軽量）を出す。別名の仕組みを持たないエージェントが、等級を自分のモデル名に読み替えるため。

使い方:
  python3 isdd_settings.py [--cwd DIR] [--json]          使う値の表を出す
  python3 isdd_settings.py --schema [--json]              決められている設定名の一覧を出す
  python3 isdd_settings.py --set 設定名=値 --reason 理由   docs/isdd_settings.md に書く
  python3 isdd_settings.py --unset 設定名                  docs/isdd_settings.md から消す

  追加スキルを探す場所は isdd_ext_list.py と同じ（ISDD_EXT_PATH、ISDD_EXT_NO_USER も効く）。

終了コード:
  0: エラーが無い（必須の設定値が未設定のときも 0。未設定は一覧に出し、isdd-spec がユーザーに聞く）
  1: エラーがある（決められていない設定名、選べない値、固定の書き換え、親が無い・めぐる、など）
  2: 使い方の誤り

依存: 標準ライブラリだけ。Python 3.9 以上。isdd_ext_list.py と同じフォルダに置く。
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isdd_ext_list import PREFIX, discover, search_roots  # noqa: E402

PROJECT_FILE = Path("docs") / "isdd_settings.md"
SETTINGS_HEADING = "設定値"
GLOSSARY_HEADING = "用語集"
FREE_TYPES = ("文字列", "URL", "ブランチ名", "識別子", "設定スキルの名前")
REQUIRED = "なし（必須）"
OPTIONAL = "なし（任意）"

# 作業の決まり（workflow）に共通の設定。workflow の追加スキルは、この既定値をそのサービス用に書き換えてよい
WORKFLOW_COMMON = ("issue.create", "branch.pattern", "commit.unit", "commit.ref", "pr.create", "pr.target")

# isdd 本体が決める設定。choices が None のものは type の種類の自由な値
BODY_SETTINGS: List[dict] = [
    {"name": "reader", "choices": ["IT技術者", "非IT技術者"], "type": None, "default": "IT技術者",
     "description": "問いと報告の読み手。非IT技術者のとき、用語と背景の説明を足す（hearing-rules.md）"},
    {"name": "org", "choices": None, "type": "設定スキルの名前", "default": None,
     "description": "使う組織の設定スキル（いちばん下の段）。設定スキルの鎖が 2 本以上あるときは必須"},
    {"name": "workflow", "choices": None, "type": "作業の決まりのサービス名", "default": None,
     "description": "使う作業の決まり。空なら、入っている作業の決まりが 1 つならそれ、2 つ以上なら git remote の接続先から決める"},
    {"name": "issue.create", "choices": ["auto", "manual"], "type": None, "default": "auto", "workflow": True,
     "description": "auto はエージェントが issue を作る。manual はユーザーが番号を伝える"},
    {"name": "branch.pattern", "choices": None, "type": "文字列", "default": "issue-{番号}-{短い名前}", "workflow": True,
     "description": "issue のブランチの名前"},
    {"name": "commit.unit", "choices": ["task", "change"], "type": None, "default": "task", "workflow": True,
     "description": "task は tasks.md の 1 件ごと、change は実装後レビューの終わりに 1 回だけコミットする"},
    {"name": "commit.ref", "choices": None, "type": "文字列", "default": "#{番号}", "workflow": True,
     "description": "コミットメッセージに入れる issue の書き方（{番号} を issue の番号に置き換える）"},
    {"name": "pr.create", "choices": ["yes", "no"], "type": None, "default": "yes", "workflow": True,
     "description": "実装後レビューのあとにプルリクエスト（マージリクエスト）を作るか"},
    {"name": "pr.target", "choices": None, "type": "ブランチ名", "default": None, "workflow": True,
     "description": "プルリクエストの取り込み先。空ならリモートの既定のブランチ"},
]
# サブエージェントのモデルの等級。モデル名はエージェントごとに違うので等級で書き、エージェントが読み替える
MODEL_SAME = "本体と同じ"
MODEL_TIERS = ("上位", "標準", "軽量")
MODEL_TIER_HEADING = "モデルの等級"
for _name, _what in (("model.design", "設計の段階"), ("model.build", "実装の段階"), ("model.review", "実装後レビューの段階"),
                     ("model.research", "外部の文書の調査（公式仕様、ライブラリ、技術選定の候補）"),
                     ("model.analysis", "既存コードの解析（逆引き）")):
    BODY_SETTINGS.append({"name": _name, "choices": [MODEL_SAME] + list(MODEL_TIERS), "type": None, "default": MODEL_SAME,
                          "description": "%sを任せるサブエージェントのモデルの等級" % _what})
BODY_SETTINGS.append({"name": "operations.runbook_template", "choices": None, "type": "文字列", "default": None,
                      "description": "isdd-operations が作る手順書（Excel）のテンプレートの xlsx の場所。プロジェクトの中の相対パスか、"
                                     "追加スキルのフォルダの中のパス。空なら、スクリプトが作る既定のテンプレートを使う"})
BODY_SETTINGS.append({"name": "review.fix", "choices": ["直す", "一覧だけ"], "type": None, "default": "直す",
                      "description": "変更のたびの元の要件と設計の見直しで、見つけたものを直すか。一覧だけは、直す案を番号付きで出し、"
                                     "ユーザーが選んだ行だけを直す"})
MODEL_SETTINGS = tuple(s["name"] for s in BODY_SETTINGS if s["name"].startswith("model."))
BODY_REQUIRED: Dict[str, bool] = {"reader": False, "org": False, "workflow": False, "pr.target": False,
                                 "operations.runbook_template": False}


# ---------------------------------------------------------------- Markdown の読み書き

def sections(text: str) -> Dict[str, str]:
    """## 見出しごとの本文（次の ## の手前まで）。コードブロックの中の ## は見出しとみなさない"""
    result: Dict[str, str] = {}
    current = None
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            current = m.group(1).strip()
            result[current] = ""
        elif current is not None:
            result[current] += line + "\n"
    return result


def clean(cell: str) -> str:
    cell = cell.strip()
    if len(cell) >= 2 and cell.startswith("`") and cell.endswith("`") and cell.count("`") == 2:
        return cell[1:-1].strip()
    return cell


def parse_table(body: str) -> Tuple[List[str], List[Dict[str, str]]]:
    """節の本文から最初の Markdown の表を読み、(列名, 行の一覧) を返す。セルはそのまま（バッククォート付き）"""
    header: List[str] = []
    rows: List[Dict[str, str]] = []
    for line in body.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            if header:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not header:
            header = cells
            continue
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(dict(zip(header, cells + [""] * (len(header) - len(cells)))))
    return header, rows


def table_of(text: str, heading: str) -> Tuple[List[str], List[Dict[str, str]]]:
    body = sections(text).get(heading)
    if body is None:
        return [], []
    return parse_table(body)


# ---------------------------------------------------------------- 設定名の一覧（schema）

def parse_choices(cell: str) -> Tuple[Optional[List[str]], Optional[str]]:
    """選べる値のセル。バッククォートの語の並びなら選択肢、そうでなければ自由な値の種類"""
    picked = re.findall(r"`([^`]+)`", cell)
    if picked:
        return [p.strip() for p in picked], None
    return None, cell.strip()


def parse_default(cell: str) -> Tuple[Optional[str], bool, bool]:
    """既定値のセル → (既定値, 必須か, 書き方が正しいか)"""
    s = cell.strip()
    if s == REQUIRED:
        return None, True, True
    if s == OPTIONAL:
        return None, False, True
    m = re.fullmatch(r"`([^`]*)`", s)
    if m:
        return m.group(1), False, True
    return None, False, False


def build_schema(exts: List[dict], errors: List[str]) -> Tuple[Dict[str, dict], Dict[str, Dict[str, str]]]:
    """決められている設定名と、作業の決まりごとの既定値の書き換えを返す"""
    schema: Dict[str, dict] = {}
    services = [e["service"] for e in exts if e["kind"] == "workflow"]
    has_workflow = bool(services)
    for item in BODY_SETTINGS:
        if item.get("workflow") and not has_workflow:
            continue
        entry = dict(item)
        entry["required"] = BODY_REQUIRED.get(item["name"], item["default"] is None)
        entry["declared_by"] = "isdd 本体"
        entry["kind"] = "body"
        if item["name"] == "workflow":
            if not has_workflow:
                continue
            entry["choices"] = services
            entry["type"] = None
        schema[item["name"]] = entry
    overrides: Dict[str, Dict[str, str]] = {}
    for ext in exts:
        if ext["kind"] not in ("environment", "connector", "workflow"):
            continue
        text = Path(ext["path"]).read_text(encoding="utf-8")
        header, rows = table_of(text, SETTINGS_HEADING)
        if not rows:
            continue
        for col in ("設定名", "選べる値", "既定値", "内容"):
            if col not in header:
                errors.append("%s の「## 設定値」の表に列「%s」が無い" % (ext["name"], col))
                break
        else:
            short = ext["name"][len(PREFIX):]
            for row in rows:
                name = clean(row["設定名"])
                default, required, ok = parse_default(row["既定値"])
                if not ok:
                    errors.append("%s の設定 %s の既定値の書き方が違う（`値`、%s、%s のどれか）: %s"
                                  % (ext["name"], name, REQUIRED, OPTIONAL, row["既定値"]))
                    continue
                if ext["kind"] == "workflow" and name in WORKFLOW_COMMON:
                    if default is not None:
                        overrides.setdefault(ext["service"], {})[name] = default
                    continue
                if not name.startswith(short + "."):
                    errors.append("%s の設定名 %s は「%s.[項目]」の形にする（追加スキルどうしで設定名がぶつからないため）"
                                  % (ext["name"], name, short))
                    continue
                if name in schema:
                    errors.append("設定名 %s が %s と %s の両方で決められている" % (name, schema[name]["declared_by"], ext["name"]))
                    continue
                choices, kind = parse_choices(row["選べる値"])
                if choices is None and kind not in FREE_TYPES:
                    errors.append("%s の設定 %s の選べる値は、`値` / `値` の並びか、%s のどれかにする: %s"
                                  % (ext["name"], name, "・".join(FREE_TYPES), row["選べる値"]))
                    continue
                schema[name] = {"name": name, "choices": choices, "type": kind, "default": default,
                                "required": required, "description": row["内容"].strip(),
                                "declared_by": "%s %s" % (ext["name"], ext["version"]), "kind": ext["kind"],
                                "service": ext.get("service", ""), "ext": ext["name"]}
    return schema, overrides


def file_link(cwd: Path, rel: Path) -> str:
    """ユーザーが押して開ける Markdown のリンク（[プロジェクトからのパス](絶対パス)）を返す"""
    target = str((cwd / rel).resolve())
    for ch, code in ((' ', '%20'), ('(', '%28'), (')', '%29'), ('<', '%3C'), ('>', '%3E')):
        target = target.replace(ch, code)
    return "[%s](%s)" % (rel, target)


def value_error(entry: dict, value: str, settings_names: List[str]) -> Optional[str]:
    if value == "":
        return "値が空"
    if entry["choices"] is not None:
        if value not in entry["choices"]:
            return "選べる値は %s" % " / ".join(entry["choices"])
        return None
    kind = entry["type"]
    if kind == "URL" and not re.match(r"^https?://[^\s]+$", value):
        return "URL（http:// か https:// で始まる）にする"
    if kind in ("ブランチ名", "識別子") and re.search(r"\s", value):
        return "空白を含めない"
    if kind == "設定スキルの名前" and value not in settings_names:
        return "入っている設定スキルの名前にする（%s）" % (" / ".join(settings_names) or "設定スキルが入っていない")
    return None


# ---------------------------------------------------------------- 値を決める

def read_project(cwd: Path, errors: List[str]) -> Tuple[Dict[str, Dict[str, str]], List[Tuple[str, str]]]:
    path = cwd / PROJECT_FILE
    if not path.is_file():
        return {}, []
    text = path.read_text(encoding="utf-8")
    header, rows = table_of(text, SETTINGS_HEADING)
    values: Dict[str, Dict[str, str]] = {}
    if rows:
        for col in ("設定名", "値", "理由", "決めた日"):
            if col not in header:
                errors.append("%s の「## 設定値」の表に列「%s」が無い" % (PROJECT_FILE, col))
                return {}, []
        for row in rows:
            name = clean(row["設定名"])
            if name:
                values[name] = {"value": clean(row["値"]), "reason": row["理由"].strip(), "date": row["決めた日"].strip()}
    return values, read_glossary(text)


def read_glossary(text: str) -> List[Tuple[str, str]]:
    header, rows = table_of(text, GLOSSARY_HEADING)
    if "用語" not in header or "説明" not in header:
        return []
    return [(clean(r["用語"]), r["説明"].strip()) for r in rows if clean(r["用語"])]


def read_settings_ext(ext: dict, errors: List[str]) -> dict:
    text = Path(ext["path"]).read_text(encoding="utf-8")
    header, rows = table_of(text, SETTINGS_HEADING)
    values: Dict[str, Dict[str, str]] = {}
    if rows:
        missing = [c for c in ("設定名", "値", "固定", "理由") if c not in header]
        if missing:
            errors.append("%s の「## 設定値」の表に列「%s」が無い" % (ext["name"], "」「".join(missing)))
        else:
            for row in rows:
                name = clean(row["設定名"])
                fixed = row["固定"].strip()
                if fixed not in ("はい", "いいえ", ""):
                    errors.append("%s の設定 %s の固定は「はい」か「いいえ」にする: %s" % (ext["name"], name, fixed))
                if name:
                    values[name] = {"value": clean(row["値"]), "fixed": fixed == "はい"}
    return {"ext": ext, "values": values, "glossary": read_glossary(text)}


def remote_service(cwd: Path, services: List[str], gitlab_url: Optional[str]) -> Optional[str]:
    try:
        out = subprocess.run(["git", "remote", "get-url", "origin"], cwd=str(cwd), capture_output=True,
                             text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    url = out.stdout.strip()
    if out.returncode != 0 or not url:
        return None
    m = re.match(r"^[^@]+@([^:]+):", url)  # git@host:owner/repo.git
    host = m.group(1) if m else (urlparse(url).hostname or "")
    if "github" in services and host == "github.com":
        return "github"
    if "gitlab" in services and gitlab_url and host == (urlparse(gitlab_url).hostname or ""):
        return "gitlab"
    return None


ACTIVE_ISSUE_FILE = Path("docs") / "active_issue"


def _git_out(cwd: Path, *args: str) -> str:
    try:
        out = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def stale_active_issue(cwd: Path, target: Optional[str]) -> Optional[str]:
    """既定のブランチに docs/active_issue が残っていれば、その文を返す。
    作業の決まりは issue のブランチで docs/active_issue を作り、プルリクエストの前に消す。既定のブランチにあるのは消し忘れで、
    そのまま「途中から再開するときにすること」を行うと、閉じた issue のブランチへ移ってしまう"""
    path = cwd / ACTIVE_ISSUE_FILE
    if not path.is_file():
        return None
    branch = _git_out(cwd, "branch", "--show-current")
    if not branch:
        return None
    if target:
        defaults = {target}
    else:
        head = _git_out(cwd, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
        defaults = {head.split("/", 1)[1]} if "/" in head else {"main", "master"}
    if branch not in defaults:
        return None
    content = path.read_text(encoding="utf-8", errors="replace").strip() or "（空）"
    return ("既定のブランチ %s に %s（%s）がある。前の作業で消し忘れたもので、その issue の作業は終わっている。"
            "issue のブランチへ移らずに止まり、ユーザーに次を依頼する: ブランチを作って %s を消すコミットをし、"
            "プルリクエストでマージする（既定のブランチへ直接 push しない）" % (branch, ACTIVE_ISSUE_FILE.as_posix(), content, ACTIVE_ISSUE_FILE.as_posix()))


def resolve(cwd: Path) -> dict:
    home_env = os.environ.get("HOME") or os.environ.get("USERPROFILE")
    roots = search_roots(cwd, Path(__file__), Path(home_env) if home_env else None,
                         os.environ.get("ISDD_EXT_PATH", ""), os.environ.get("ISDD_EXT_NO_USER", "") == "1")
    found = discover(roots)
    exts = found["extensions"]
    errors: List[str] = []
    schema, overrides = build_schema(exts, errors)
    project, project_glossary = read_project(cwd, errors)

    settings_exts = {e["name"]: e for e in exts if e["kind"] == "settings"}
    settings_names = sorted(settings_exts)
    # 親のつながりを確かめる
    for name, ext in settings_exts.items():
        parent = ext.get("parent", "")
        if parent and parent not in settings_exts:
            errors.append("%s の親 %s が入っていない（親の設定スキルも入れる）" % (name, parent))
    for name in settings_exts:
        seen = [name]
        cur = settings_exts[name].get("parent", "")
        while cur and cur in settings_exts:
            if cur in seen:
                errors.append("設定スキルの親がめぐっている: %s" % " → ".join(seen + [cur]))
                break
            seen.append(cur)
            cur = settings_exts[cur].get("parent", "")
    parents = {e.get("parent") for e in settings_exts.values() if e.get("parent")}
    leaves = sorted(n for n in settings_exts if n not in parents)

    org_value = project.get("org", {}).get("value", "")
    chain_names: List[str] = []
    chain_undecided = False
    start = None
    if org_value:
        if org_value in settings_exts:
            start = org_value
        else:
            errors.append("%s の org（%s）が、入っている設定スキルに無い（%s）"
                          % (PROJECT_FILE, org_value, " / ".join(settings_names) or "設定スキルが入っていない"))
    elif len(leaves) == 1:
        start = leaves[0]
    elif len(leaves) > 1:
        chain_undecided = True
    while start and start in settings_exts and start not in chain_names:
        chain_names.append(start)
        start = settings_exts[start].get("parent", "")
    chain = [read_settings_ext(settings_exts[n], errors) for n in chain_names]
    unused = [n for n in settings_names if n not in chain_names]

    # 決められていない設定名と、選べない値
    for level in chain:
        for name, item in level["values"].items():
            label = "%s %s" % (level["ext"]["name"], level["ext"]["version"])
            if name not in schema:
                errors.append("%s の設定名 %s は決められていない（isdd 本体か、environment・connector・workflow の追加スキルが決める）" % (label, name))
                continue
            problem = value_error(schema[name], item["value"], settings_names)
            if problem:
                errors.append("%s の %s = %s: %s" % (label, name, item["value"], problem))
    for name, item in project.items():
        if name not in schema:
            errors.append("%s の設定名 %s は決められていない" % (PROJECT_FILE, name))
            continue
        problem = value_error(schema[name], item["value"], settings_names)
        if problem:
            errors.append("%s の %s = %s: %s" % (PROJECT_FILE, name, item["value"], problem))

    # 固定
    fixed_by: Dict[str, Tuple[int, str]] = {}
    for idx in range(len(chain) - 1, -1, -1):  # 上の段から
        level = chain[idx]
        for name, item in level["values"].items():
            if item["fixed"] and name not in fixed_by:
                fixed_by[name] = (idx, item["value"])
    for name, (idx, fixed_value) in fixed_by.items():
        owner = chain[idx]["ext"]["name"]
        for lower in range(idx):
            item = chain[lower]["values"].get(name)
            if item and item["value"] != fixed_value:
                errors.append("%s が固定した %s = %s を、%s が %s に変えている" % (owner, name, fixed_value, chain[lower]["ext"]["name"], item["value"]))
        if name in project and project[name]["value"] != fixed_value:
            errors.append("%s が固定した %s = %s を、%s が %s に変えている" % (owner, name, fixed_value, PROJECT_FILE, project[name]["value"]))

    def lookup(name: str) -> Tuple[Optional[str], str]:
        if name in project and project[name]["value"]:
            return project[name]["value"], "プロジェクトの設定ファイル（%s）" % PROJECT_FILE
        for level in chain:
            item = level["values"].get(name)
            if item and item["value"]:
                return item["value"], "%s %s" % (level["ext"]["name"], level["ext"]["version"])
        return None, ""

    values: Dict[str, dict] = {}
    services = [e["service"] for e in exts if e["kind"] == "workflow"]
    active_workflow, origin = lookup("workflow") if services else (None, "")
    if services and not active_workflow:
        if len(services) == 1:
            active_workflow, origin = services[0], "作業の決まりが 1 つだけ入っている"
        else:
            gitlab_url, _ = lookup("gitlab.url")
            guessed = remote_service(cwd, services, gitlab_url)
            if guessed:
                active_workflow, origin = guessed, "git remote の接続先"
    missing: List[dict] = []
    for name, entry in schema.items():
        if name == "workflow":
            if active_workflow:
                values[name] = {"value": active_workflow, "origin": origin}
            else:
                missing.append(entry)
            continue
        value, where = lookup(name)
        if value is None and entry.get("workflow") and active_workflow and name in overrides.get(active_workflow, {}):
            value, where = overrides[active_workflow][name], "既定値（作業の決まり %s）" % active_workflow
        if value is None and entry["default"] is not None:
            value, where = entry["default"], "既定値（%s）" % entry["declared_by"]
        if value is not None:
            values[name] = {"value": value, "origin": where}
            continue
        needed = entry["required"]
        if entry["kind"] == "workflow" and entry.get("service") != active_workflow:
            needed = False
        if name == "org" and chain_undecided:
            needed = True
            entry = dict(entry, choices=leaves, type=None)
        if needed:
            missing.append(entry)
        elif entry["kind"] == "connector" and entry["required"]:
            missing.append(dict(entry, conditional=True))

    model_tiers: List[dict] = []
    for ext in exts:
        if ext["kind"] != "environment":
            continue
        header, rows = table_of(Path(ext["path"]).read_text(encoding="utf-8"), MODEL_TIER_HEADING)
        if not rows:
            continue
        lacking = [c for c in ("エージェント",) + MODEL_TIERS if c not in header]
        if lacking:
            errors.append("%s の「## %s」の表に列「%s」が無い（列: エージェント | %s）"
                          % (ext["name"], MODEL_TIER_HEADING, "」「".join(lacking), " | ".join(MODEL_TIERS)))
            continue
        model_tiers.append({"by": "%s %s" % (ext["name"], ext["version"]),
                            "rows": [{c: clean(r.get(c, "")) for c in ("エージェント",) + MODEL_TIERS} for r in rows]})

    stale = stale_active_issue(cwd, values.get("pr.target", {}).get("value"))
    if stale:
        errors.append(stale)

    glossary: Dict[str, Tuple[str, str]] = {}
    for term, text in project_glossary:
        glossary.setdefault(term, (text, str(PROJECT_FILE)))
    for level in chain:
        for term, text in level["glossary"]:
            glossary.setdefault(term, (text, level["ext"]["name"]))

    return {
        "values": values,
        "missing": [{"name": m["name"], "choices": m["choices"], "type": m["type"], "declared_by": m["declared_by"],
                     "description": m["description"], "conditional": bool(m.get("conditional"))} for m in missing],
        "chain": [{"name": lv["ext"]["name"], "version": lv["ext"]["version"], "path": lv["ext"]["path"]} for lv in chain],
        "unused_settings": unused,
        "fixed": {name: {"by": chain[idx]["ext"]["name"], "value": v} for name, (idx, v) in fixed_by.items()},
        "glossary": [{"term": t, "text": v[0], "origin": v[1]} for t, v in glossary.items()],
        "errors": errors,
        "schema": schema,
        "settings_names": settings_names,
        "workflow": active_workflow,
        "model_tiers": model_tiers,
    }


# ---------------------------------------------------------------- プロジェクトの設定ファイルを書く

TEMPLATE = """# isdd の設定（このプロジェクト）

isdd のスキルが読む設定値のうち、このプロジェクトだけで変えるもの。書いていない設定は、組織の設定スキルか既定値を使う。
`python3 .agents/skills/isdd-settings/scripts/isdd_settings.py` で、使う値と出どころを確かめられる。

## 設定値

| 設定名 | 値 | 理由 | 決めた日 |
|---|---|---|---|

## 用語集

| 用語 | 説明 |
|---|---|
"""


def write_project(cwd: Path, name: str, value: Optional[str], reason: str, date: str) -> None:
    path = cwd / PROJECT_FILE
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(TEMPLATE, encoding="utf-8")
    lines = path.read_text(encoding="utf-8").splitlines()
    in_section = False
    last_row = None
    replaced = False
    out: List[str] = []
    for line in lines:
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            in_section = m.group(1).strip() == SETTINGS_HEADING
        if in_section and line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and clean(cells[0]) == name:
                replaced = True
                if value is not None:
                    out.append("| %s | `%s` | %s | %s |" % (name, value, reason, date))
                continue
            out.append(line)
            last_row = len(out)
            continue
        out.append(line)
    if not replaced and value is not None:
        row = "| %s | `%s` | %s | %s |" % (name, value, reason, date)
        if last_row is None:
            out.extend(["", "## 設定値", "", "| 設定名 | 値 | 理由 | 決めた日 |", "|---|---|---|---|", row])
        else:
            out.insert(last_row, row)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 出力

def describe_choices(entry: dict) -> str:
    if entry["choices"] is not None:
        return " / ".join(entry["choices"])
    return entry["type"] or ""


def print_models(result: dict) -> None:
    chosen = [(n, result["values"][n]["value"]) for n in MODEL_SETTINGS
              if result["values"].get(n, {}).get("value", MODEL_SAME) != MODEL_SAME]
    if not chosen:
        return
    print("")
    print("サブエージェントのモデル: %s（ほかは%s）。isdd-spec は model.design・build・review・research、"
          "isdd-reverse-engineering は model.analysis を使う。使うものが%s以外なら、最初の応答のこの表の下で、"
          "サブエージェントを起動できるか、起動するときにモデルを渡せるか、等級ごとに渡すモデルを報告する"
          "（subagent-delegation.md「モデルの指定」）" % ("、".join("%s = %s" % c for c in chosen), MODEL_SAME, MODEL_SAME))
    if not result["model_tiers"]:
        print("等級の読み替えの表: 無し（environment の追加スキルの「## %s」）。モデルの別名を持たないエージェントは、"
              "読み替えられないと報告する" % MODEL_TIER_HEADING)
    for table in result["model_tiers"]:
        print("等級の読み替えの表（%s。サブエージェントを起動する機能がモデルの別名を受け付けないエージェントだけが使う）:" % table["by"])
        print("| エージェント | %s |" % " | ".join(MODEL_TIERS))
        print("|---|" + "---|" * len(MODEL_TIERS))
        for row in table["rows"]:
            print("| %s |" % " | ".join(row[c] for c in ("エージェント",) + MODEL_TIERS))


def print_result(result: dict) -> None:
    chain = result["chain"]
    if chain:
        print("組織の設定スキル: " + " → ".join("%s %s" % (c["name"], c["version"]) for c in chain) + "（左ほど優先）")
    else:
        print("組織の設定スキル: 無し")
    for name in result["unused_settings"]:
        print("  使わない設定スキル: %s（使う鎖に入っていない。使うなら org に設定する）" % name)
    print("")
    print("| 設定名 | 値 | 出どころ |")
    print("|---|---|---|")
    for name, item in result["values"].items():
        if name in MODEL_SETTINGS and item["value"] == MODEL_SAME:
            continue  # 使わない設定で表を長くしない（--schema と --json には出る）
        mark = "（固定: %s）" % result["fixed"][name]["by"] if name in result["fixed"] else ""
        print("| %s | %s | %s%s |" % (name, item["value"], item["origin"], mark))
    for m in result["missing"]:
        state = "未設定（その連携先を使うときに必須）" if m["conditional"] else "未設定（必須）"
        print("| %s | %s | 選べる値: %s。決めたもの: %s |" % (m["name"], state, describe_choices(m), m["declared_by"]))
    if result["glossary"] and result["values"].get("reader", {}).get("value") != "非IT技術者":
        print("")
        print("用語集: %d 語（%s）。読み手が IT技術者 なので使わない" % (len(result["glossary"]), "、".join(sorted({g["origin"] for g in result["glossary"]}))))
    reader = result["values"].get("reader", {}).get("value")
    print("")
    if reader == "非IT技術者":
        print("読み手: 非IT技術者。問いと報告に hearing-rules.md の「読み手に合わせた説明」を使う"
              "（用語のかっこ書きの説明、なぜ聞くのか）。下の用語集の語は、説明をこのまま使う")
        for g in result["glossary"]:
            print("  - %s: %s（%s）" % (g["term"], g["text"], g["origin"]))
    else:
        print("読み手: IT技術者。「読み手に合わせた説明」は使わない（なぜ聞くのかの行と、用語の説明を付けない）")
    print_models(result)
    required =[m for m in result["missing"] if not m["conditional"]]
    if required:
        print("")
        print("未設定の必須の設定値: %d 件。isdd-spec は最初の応答でほかの問いと一緒に聞き、答えを --set で書く" % len(required))
    for e in result["errors"]:
        print("エラー: " + e)
    print("")
    print("エラー %d 件" % len(result["errors"]))


def print_schema(result: dict) -> None:
    print("| 設定名 | 選べる値 | 既定値 | 決めたもの | いまの値（出どころ） | 固定している設定スキル |")
    print("|---|---|---|---|---|---|")
    for name, entry in result["schema"].items():
        default = entry["default"] if entry["default"] is not None else (REQUIRED if entry["required"] else OPTIONAL)
        now = result["values"].get(name)
        now_text = "%s（%s）" % (now["value"], now["origin"]) if now else "未設定"
        print("| %s | %s | %s | %s | %s | %s |" % (name, describe_choices(entry), default, entry["declared_by"],
                                                  now_text, result["fixed"].get(name, {}).get("by", "")))
    for e in result["errors"]:
        print("エラー: " + e)


def main() -> int:
    ap = argparse.ArgumentParser(description="isdd の設定値を決める")
    ap.add_argument("--cwd", default=".", help="プロジェクトのルート（既定はカレントディレクトリ）")
    ap.add_argument("--json", action="store_true", help="JSON で出力する")
    ap.add_argument("--schema", action="store_true", help="決められている設定名の一覧を出す")
    ap.add_argument("--set", dest="set_value", metavar="設定名=値", help="docs/isdd_settings.md に書く")
    ap.add_argument("--unset", metavar="設定名", help="docs/isdd_settings.md から消す")
    ap.add_argument("--reason", default="", help="--set の理由（必須）")
    ap.add_argument("--date", default="", help="--set の決めた日（既定は今日）")
    args = ap.parse_args()
    cwd = Path(args.cwd).resolve()

    if args.set_value or args.unset:
        result = resolve(cwd)
        if args.set_value:
            name, sep, value = args.set_value.partition("=")
            name, value = name.strip(), value.strip()
            if not sep or not name:
                print("エラー: --set は 設定名=値 の形で渡す")
                return 2
            if not args.reason.strip():
                print("エラー: --set には --reason で理由を渡す（あとから、なぜその値にしたかを確かめるため）")
                return 2
            entry = result["schema"].get(name)
            if entry is None:
                print("エラー: 設定名 %s は決められていない。決められている設定名は --schema で確かめる" % name)
                return 1
            problem = value_error(entry, value, result["settings_names"])
            if problem:
                print("エラー: %s = %s: %s" % (name, value, problem))
                return 1
            fixed = result["fixed"].get(name)
            if fixed and fixed["value"] != value:
                print("エラー: %s は %s が %s に固定している。変えるには、その設定スキル（上の段）を変える" % (name, fixed["by"], fixed["value"]))
                return 1
            date = args.date or datetime.date.today().isoformat()
            write_project(cwd, name, value, args.reason.strip(), date)
            print("%s に書いた: %s = %s（理由: %s、%s）" % (file_link(cwd, PROJECT_FILE), name, value, args.reason.strip(), date))
        else:
            if not (cwd / PROJECT_FILE).is_file():
                print("%s が無いので、消すものは無い" % PROJECT_FILE)
                return 0
            write_project(cwd, args.unset.strip(), None, "", "")
            print("%s から消した: %s" % (file_link(cwd, PROJECT_FILE), args.unset.strip()))
        after = resolve(cwd)
        for e in after["errors"]:
            print("エラー: " + e)
        return 1 if after["errors"] else 0

    result = resolve(cwd)
    if args.json:
        data = dict(result)
        data["schema"] = {k: {kk: vv for kk, vv in v.items()} for k, v in result["schema"].items()}
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif args.schema:
        print_schema(result)
    else:
        print_result(result)
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
