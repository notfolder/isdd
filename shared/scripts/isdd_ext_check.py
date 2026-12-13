#!/usr/bin/env python3
"""
isdd_ext_check.py — isdd の追加スキル（isdd-ext-*）1 つが、書き方の決まりを満たすかを確かめる

目的:
  isdd-extension スキルが作った（または人が書いた）追加スキルを、配る前に機械的に確かめる。
  決まりは references/extension-authoring.md の「追加スキルの書き方」にある。

使い方:
  python3 isdd_ext_check.py <追加スキルのフォルダ> [--env <.env のパス>]... [--public]

確かめること（エラー。1 件でもあれば終了コード 1）:
  - フォルダ名が isdd-ext- で始まり、小文字の英数字とハイフンだけで、64 文字以内
  - SKILL.md があり、frontmatter の name がフォルダ名と同じ
  - description があり、1024 バイト以内
  - metadata.isdd-ext が environment・connector・workflow・settings のどれか。
    connector なら metadata.system、workflow なら metadata.service がある。settings の metadata.parent は自分を指さない
  - metadata.version がある
  - 種類ごとの見出し（## …）がすべてある
  - connector では、「出典と確認日」以外の各節に「確認: 」で始まる行がある
    （接続テストで確かめたことと、確かめていないことを節ごとに分けて書く決まりのため）
  - connector の SKILL.md に、要件 ID（RQ-…）と「整合確認」の語が無い
    （作ったプロジェクトの要件や、整合確認でどう直したかの経緯は、ほかのプロジェクトに通じないため）
  - 「## 設定値」の表の形（environment・connector・workflow は 設定名 | 選べる値 | 既定値 | 内容 で、設定名は
    「[スキル名から isdd-ext- を除いたもの].[項目]」。settings は 設定名 | 値 | 固定 | 理由）と、「## 用語集」の列
  - 「## モデルの等級」（省いてよい）は environment にだけ置き、表の列は エージェント | 上位 | 標準 | 軽量
  - 「## 運用の情報の取り方」「## 運用の DB の設定」（省いてよい）は environment にだけ、
    「## 運用の調査のときにすること」（省いてよい）は workflow にだけ置く
  - 「## 運用の DB の設定」は、` で囲んだ .json のファイル（追加スキルのフォルダからの相対パス）を 1 つ以上示し、
    そのファイルがフォルダの中にあって、{"<製品の名前>": {…}} の形の JSON として読める
  - --env で渡した .env の値（8 文字以上のもの）が、フォルダ内のどのファイルにも書かれていない

警告（終了コードは変えない。--public を付けるとエラーにする）:
  - 組織に固有の値らしい記述（IP アドレス、https:// で始まり出典の節の外にある URL、
    /Users/ や C:\\ で始まるパス）。公開するリポジトリに置く追加スキルには書かない決まりのため。
    例示用のドメイン（example.com・example.org・example.net と、その下のホスト）の URL は数えない

依存: 標準ライブラリだけ。Python 3.9 以上。isdd_ext_list.py と同じフォルダに置く。
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isdd_ext_list import KINDS, PREFIX, read_frontmatter  # noqa: E402
from isdd_settings import (GLOSSARY_HEADING, MODEL_TIER_HEADING, MODEL_TIERS, SETTINGS_HEADING,  # noqa: E402
                           build_schema, parse_table)

HEADINGS: Dict[str, List[str]] = {
    "environment": ["適用条件", "技術制約", "接続テストと調査のときにすること", "設計に反映すること",
                    "実装とテストのときにすること", "出典と確認日"],
    "connector": ["連携先", "接続と認証", "オペレーション", "制限", "データ構造", "ライブラリの候補",
                  "モック方式の推奨", "既知の癖", "出典と確認日"],
    "workflow": ["適用条件", "設定値", "作業を始めるときにすること", "途中から再開するときにすること",
                 "確認を受けたときにすること", "実装のときにすること", "実装後レビューのあとにすること",
                 "してはいけないこと", "出典と確認日"],
    "settings": ["対象の組織", "設定値", "用語集", "変更の記録"],
}
EXAMPLE_URL_RE = re.compile(r"https?://(?:[a-z0-9-]+\.)*example\.(?:com|org|net)(?:[/:][^\s)>\"'`]*)?$", re.I)
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
IP_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
URL_RE = re.compile(r"https?://[^\s)>\"'`]+")
PATH_RE = re.compile(r"(/Users/|/home/|[A-Za-z]:\\\\)[^\s`\"']+")
SOURCE_HEADING = "出典と確認日"
CONFIRM_RE = re.compile(r"^\s*(?:[-*]\s*)?確認\s*[:：]", re.M)
# 連携先の知識に、作ったプロジェクトの要件 ID や整合確認の経緯を写さない（extension-authoring.md、isdd-extension の「入れないもの」）
PROJECT_TRACE_RE = re.compile(r"RQ-[A-Z]+-|整合確認")
# isdd-operations が読む、省いてよい節と、置ける種類（extension-rules.md の「使い方」の 2 つの表）
OPS_INFO_HEADING = "運用の情報の取り方"
OPS_DB_HEADING = "運用の DB の設定"
OPS_WORKFLOW_HEADING = "運用の調査のときにすること"
OPS_HEADINGS: Dict[str, str] = {OPS_INFO_HEADING: "environment", OPS_DB_HEADING: "environment",
                                OPS_WORKFLOW_HEADING: "workflow"}
JSON_PATH_RE = re.compile(r"`([^`\s]+\.json)`")


from isdd_settings import sections  # noqa: E402


def check_tables(kind: str, name: str, skill_md: Path, meta: Dict[str, str], text: str) -> List[str]:
    """設定値と用語集の表の形を確かめる"""
    errors: List[str] = []
    body = sections(text)
    if kind in ("environment", "connector", "workflow") and SETTINGS_HEADING in body:
        header, rows = parse_table(body[SETTINGS_HEADING])
        if rows or header:
            ext = {"name": name, "kind": kind, "path": str(skill_md), "version": meta.get("version", ""),
                   "service": meta.get("service", "")}
            build_schema([ext], errors)
    if MODEL_TIER_HEADING in body:
        header, rows = parse_table(body[MODEL_TIER_HEADING])
        if kind != "environment":
            errors.append("「## %s」は environment の追加スキルにだけ書く" % MODEL_TIER_HEADING)
        elif not rows or any(c not in header for c in ("エージェント",) + MODEL_TIERS):
            errors.append("「## %s」の表は エージェント | %s の列にし、エージェントごとに 1 行書く"
                          % (MODEL_TIER_HEADING, " | ".join(MODEL_TIERS)))
    if kind == "settings":
        if meta.get("parent") == name:
            errors.append("metadata.parent が自分を指している")
        header, rows = parse_table(body.get(SETTINGS_HEADING, ""))
        if rows:
            for col in ("設定名", "値", "固定", "理由"):
                if col not in header:
                    errors.append("「## 設定値」の表に列「%s」が無い" % col)
            for row in rows:
                if row.get("固定", "").strip() not in ("はい", "いいえ"):
                    errors.append("設定 %s の固定は「はい」か「いいえ」にする: %s" % (row.get("設定名", ""), row.get("固定", "")))
        header, rows = parse_table(body.get(GLOSSARY_HEADING, ""))
        if rows and ("用語" not in header or "説明" not in header):
            errors.append("「## 用語集」の表は 用語 | 説明 の列にする")
    return errors


def check_ops_sections(kind: str, skill_dir: Path, text: str) -> List[str]:
    """isdd-operations が読む省いてよい節の、置ける種類と、DB の設定の JSON を確かめる"""
    errors: List[str] = []
    body = sections(text)
    for heading, allowed in OPS_HEADINGS.items():
        if heading in body and kind != allowed:
            errors.append("「## %s」は %s の追加スキルにだけ書く" % (heading, allowed))
    if kind == "environment" and OPS_DB_HEADING in body:
        names = JSON_PATH_RE.findall(body[OPS_DB_HEADING])
        if not names:
            errors.append("「## %s」に、ops_db.py の --profile に渡す JSON のファイルを ` で囲んで書く"
                          "（追加スキルのフォルダからの相対パス。例: `references/ops_db_profile.json`）" % OPS_DB_HEADING)
        root = skill_dir.resolve()
        for name in names:
            path = (skill_dir / name).resolve()
            if root not in path.parents or not path.is_file():
                errors.append("「## %s」の %s が、追加スキルのフォルダの中に無い" % (OPS_DB_HEADING, name))
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
            if not isinstance(data, dict) or not data or not all(isinstance(v, dict) for v in data.values()):
                errors.append("「## %s」の %s を、{\"<製品の名前>\": {…}} の形の JSON にする" % (OPS_DB_HEADING, name))
    return errors


def description_bytes(text: str) -> int:
    """frontmatter の description の長さ（バイト）。折りたたみ（>）と複数行に対応する。無ければ -1"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return -1
    collected: List[str] = []
    capturing = False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if not capturing:
            if line.startswith("description:"):
                first = line[len("description:"):].strip()
                if first not in (">", "|", ">-", "|-", ""):
                    collected.append(first.strip("\"'"))
                capturing = True
            continue
        if line and line[0] not in (" ", "\t"):
            break
        collected.append(line.strip())
    if not capturing:
        return -1
    return len(" ".join(part for part in collected if part).encode("utf-8"))


def read_env_values(paths: List[str]) -> List[Tuple[str, str]]:
    values: List[Tuple[str, str]] = []
    for path in paths:
        try:
            lines = Path(path).read_text(encoding="utf-8").splitlines()
        except OSError:
            print("エラー: .env が読めません: %s" % path)
            sys.exit(2)
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            value = value.strip().strip("\"'")
            if len(value) >= 8:  # 短い値（true、1、ポート番号など）は偶然の一致が多いので見ない
                values.append((key.strip(), value))
    return values


def check(skill_dir: Path, env_values: List[Tuple[str, str]], public: bool) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    name = skill_dir.name
    if not name.startswith(PREFIX):
        errors.append("フォルダ名が %s で始まっていない: %s" % (PREFIX, name))
    if not NAME_RE.match(name) or len(name) > 64:
        errors.append("フォルダ名は小文字の英数字とハイフンだけで、64 文字以内にする: %s" % name)
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        errors.append("SKILL.md が無い: %s" % skill_md)
        return errors, warnings
    text = skill_md.read_text(encoding="utf-8")
    meta = read_frontmatter(skill_md)
    if meta is None:
        errors.append("frontmatter が読めない（先頭と終わりの --- を確かめる）")
        return errors, warnings
    if meta.get("name") != name:
        errors.append("frontmatter の name がフォルダ名と違う: %s" % meta.get("name", "無し"))
    size = description_bytes(text)
    if size <= 0:
        errors.append("description が無い")
    elif size > 1024:
        errors.append("description が 1024 バイトを超えている: %d バイト" % size)
    kind = meta.get("isdd-ext", "")
    if kind not in KINDS:
        errors.append("metadata.isdd-ext が %s のどれでもない: %s" % ("・".join(KINDS), kind or "無し"))
    if kind == "connector" and not meta.get("system"):
        errors.append("connector なのに metadata.system（連携先の英語名）が無い")
    if kind == "workflow" and not meta.get("service"):
        errors.append("workflow なのに metadata.service（github・gitlab などのサービス名）が無い")
    if not meta.get("version"):
        errors.append("metadata.version が無い")
    present = {m.group(1).strip() for m in re.finditer(r"^##\s+(.+?)\s*$", text, re.M)}
    for heading in HEADINGS.get(kind, []):
        if heading not in present:
            errors.append("見出しが無い: ## %s" % heading)
    errors.extend(check_tables(kind, name, skill_md, meta, text))
    errors.extend(check_ops_sections(kind, skill_dir, text))
    if kind == "connector":
        for heading, body in sections(text).items():
            if heading in HEADINGS[kind] and heading != SOURCE_HEADING and not CONFIRM_RE.search(body):
                errors.append("節「%s」に「確認: 」の行が無い（「確認: 接続テストで確認（日付）」か「確認: 未確認」を書く）" % heading)
        for number, line in enumerate(text.splitlines(), 1):
            if PROJECT_TRACE_RE.search(line):
                errors.append("SKILL.md:%d 作ったプロジェクトの要件 ID か整合確認の経緯が書かれている。連携先の振る舞いだけを、"
                              "どのプロジェクトにも通じる言い方で書く: %s" % (number, line.strip()[:80]))

    for path in sorted(p for p in skill_dir.rglob("*") if p.is_file()):
        try:
            body = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = path.relative_to(skill_dir)
        for key, value in env_values:
            if value in body:
                errors.append("%s に .env の値が書かれている（変数 %s）。値を消し、環境変数名だけにする" % (rel, key))
        in_source = False
        for number, line in enumerate(body.splitlines(), 1):
            if line.startswith("## "):
                in_source = line[3:].strip() == SOURCE_HEADING
            found = []
            if IP_RE.search(line):
                found.append("IP アドレス")
            if not in_source and any(not EXAMPLE_URL_RE.match(u) for u in URL_RE.findall(line)):
                found.append("URL")
            if PATH_RE.search(line):
                found.append("利用者のフォルダのパス")
            for label in found:
                warnings.append("%s:%d 組織に固有の値らしい記述（%s）" % (rel, number, label))
    if public:
        errors.extend("公開する追加スキルに書けない: " + w for w in warnings)
        warnings = []
    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser(description="isdd の追加スキル 1 つを、書き方の決まりで確かめる")
    ap.add_argument("skill_dir", help="追加スキルのフォルダ（isdd-ext-*）")
    ap.add_argument("--env", action="append", default=[], help="値が混ざっていないかを確かめる .env（複数可）")
    ap.add_argument("--public", action="store_true", help="公開するリポジトリに置く。組織に固有の値らしい記述をエラーにする")
    args = ap.parse_args()

    skill_dir = Path(args.skill_dir).resolve()
    if not skill_dir.is_dir():
        print("エラー: フォルダが無い: %s" % skill_dir)
        return 2
    errors, warnings = check(skill_dir, read_env_values(args.env), args.public)
    for w in warnings:
        print("警告: " + w)
    for e in errors:
        print("エラー: " + e)
    print("%s: エラー %d 件、警告 %d 件" % (skill_dir.name, len(errors), len(warnings)))
    if not errors:
        print("✓ 追加スキルの書き方の決まりを満たしています")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
