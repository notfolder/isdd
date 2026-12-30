#!/usr/bin/env python3
"""
RQ Integrity Checker Script

目的:
  要件定義書 (requirements.md) の内部整合性をチェックします。
  - IDフォーマット検証
  - RQ-BK 双方向マッピング検証
  - 必須カテゴリ存在確認（RQ-BK、RQ-BZ）
  - 受け入れテストの網羅（RQ-FT・RQ-UI・RQ-EX が、第 7 章のいずれかのシナリオ（RQ-TS）の
    「検証する要件ID」列に 1 回以上現れること。この列の ID は RQ-BK との対応に数えない）

変更要件定義書（change_requirements.md）の扱い:
  ファイル名が change_requirements.md の文書と、要件 ID の行に [追加] または [削除] の区分がある文書は変更要件定義書とみなす。
  区分は、行の頭と終わり、表では先頭の 2 つと最後のセルの頭と終わりだけを読む（画面イメージや操作の文にある
  「[削除]」のボタンを区分と読むと、新しい要件定義書の検査を飛ばして合格にするため）。変更要件定義書は
  変更のない章を「変更なし。既存要件定義書を参照」と書くため、RQ-BZ が現れないことがある。
  そのため必須カテゴリ存在確認は RQ-BK だけに緩め、その旨を出力に書く。
  受け入れテストの網羅は、[追加] の行で定義した RQ-FT・RQ-UI・RQ-EX にだけ求める（既存の要件は正本で確かめる）。
  [削除] の行のシナリオは網羅に数えない。

不具合の記録（bug_report.md）の扱い:
  「不具合の記録」の見出しを持つ文書は、不具合修正の記録とみなす（spec-bugfix.md）。要件を足さず、
  満たされていない既存の要件 ID を引用するだけの文書なので、RQ-BZ の存在確認、「1-2. 依頼に無く自分で決めた項目」の節、
  受け入れテストの網羅は求めない。引用した要件に RQ-BK との対応があること（同じ行に書く）は求める。
  --base <正本の要件定義書> を付けると、引用した要件 ID と RQ-BK が正本にあることを確かめる
  （正本に無い ID は、既存の要件が満たされていない不具合ではなく、要件の追加になるため）。
  [追加] の行を書いた不具合の記録はエラーにする（要件を足すなら変更要件定義書に書く）。

文書のリンク:
  出力の先頭に「文書のリンク: [プロジェクトからのパス](絶対パス)」を出す。応答で文書を読んでもらうときに、
  ユーザーが押して開けるよう、エージェントがこの行をそのまま写す。空白と括弧は %20 などに置き換える。

使用方法:
  python3 rq_integrity_checker.py <requirements.md | change_requirements.md | bug_report.md> [--base <requirements.md>] [--require-confirmed] [--reverse] [--review-prompts <ファイル>]

画面イメージ（requirements-chapters.md の 4-5）:
  「4-5」の節の表に画面の行（最初の列が RQ-UI-*。変更要件定義書では [追加] の行だけ）があれば、
  画面ごとに、その RQ-ID を含む小見出しが 4-5 の中にあり、その下（次の見出しまで）にコードブロックが
  あることを確かめる。コードブロックの言語は問わない。「確認の記録」の節が無い文書（以前の版で作った文書）
  と不具合の記録は確かめない。

元の要件の見直し（spec-review.md の 1 と 2）:
  change_requirements.md で「確認の記録」が未チェックのとき、ほかの問題が 0 件になったら、同じフォルダの spec_review.py の
  near-check と check を実行し、合格しなければ問題にして、次に実行するコマンドを出す。確認を求める前に見直しを終わらせるため。
  「確認の記録」がチェック済みか節の無い文書、spec_review.py か正本が無いときは確かめない。
  ただし、節の無い change_requirements.md に、今の版の書き方の印（1-2 の表の「重さ」の列か、review/ のフォルダ）があれば、
  節の書き忘れとして問題にする（以前の版の文書とみなすと、見直しと画面イメージの検査を飛ばすため）。

自分で決めた項目の承認（requirements-chapters.md の 1-2）:
  「1-2. 依頼に無く自分で決めた項目」の表に「承認」の列があれば、行の数と「未確認」の行の数を出力に書く。
  「確認の記録」がチェック済みなのに、承認の列が「承認済」で始まらない行があれば問題にする。
  承認の列が無い表（以前の版で作った文書）は確かめない。

自分で決めた項目の重さ（requirements-chapters.md の 1-2）:
  表に「重さ」の列があれば、値が 高・中・低 のどれかで、高・中・低 の順に並んでいることを確かめる。
  「重さ」の列が無い表（以前の版で作った文書）は確かめず、列を足す案内だけを出す。

確認を求める応答に写す表（isdd-spec の SKILL.md「1 回目: 要件定義書の確認」）:
  問題が 0 件で「確認の記録」が未チェックのとき、1-2 の表のうち応答に出す行を、番号（文書の表での行の順番）を付けて出す。
  出すのは、承認済みでない行のうち、重さが「高」の行の全部。5 行に満たなければ、表の上から 5 行になるまで足す。
  「重さ」の列が無い表は、承認済みでない行を全部出す。残りの行の数も書く。表が無ければ「無し」と出す。

点検のプロンプト（isdd-spec の SKILL.md「1 回目: 要件定義書の確認」）:
  問題が 0 件で「確認の記録」が未チェックのとき、利用者が新しいセッションで文書を点検するためのプロンプトを
  review_prompts.md に書き、確認を求める応答に写す 1 行（ファイルへのリンク）を出す。書く場所は、文書が docs の直下に
  あれば（正本）プロジェクトの .history の直下、ほかは文書と同じフォルダ。--review-prompts <ファイル> で変えられる。変更要件定義書、新しく書いた要件定義書、
  既存のコードから書き起こした要件定義書（--reverse）で文が違う。--require-confirmed のときと、不具合の記録では書かない。
  同じフォルダに、点検を始める前の文書の写し review_base.md（無いときだけ書く）と、写しから変わった所と
  それに関わる行の一覧 review_diff.md も書く。直したあとの「差分の確かめ」が読む範囲を決めるため。

警告（問題の件数に数えず、終了コードを変えない）:
  - 測り方の無い非機能要件: 「測り方」の列がある表の RQ-NF の行で、測り方が空のもの。列が無い表（以前の版で作った文書）は
    確かめない。変更要件定義書では [追加] の行だけ
  - 曖昧な語: 要件の表の行にある、読む人によって意味が変わる語。変更要件定義書では [追加] の行だけ

確認の記録（文書の末尾の「確認の記録」の節のチェック欄）:
  状態（チェック済み / 未チェック / 節なし）を出力に必ず書く。--require-confirmed を付けると、
  節があって未チェックのときに問題にする（設計へ進む前の確認に使う）。節が無い文書は問題にしない。

出力:
  - フォーマット違反一覧: 不正なRQ-* IDフォーマット
  - BKマッピング欠落一覧: 対応するRQ-BK-*がない要件
  - 孤立BK一覧: 対応要件が1件もないRQ-BK-*
  - 受け入れテスト欠落一覧: どのシナリオの「検証する要件ID」にも現れないRQ-FT・RQ-UI・RQ-EX
  - 画面イメージ欠落一覧: 4-5 の表の画面で、RQ-ID の小見出しとその下のコードブロックが無いもの
  - 検証サマリ: 総数、違反数、欠落数
"""

import difflib
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from collections import defaultdict
from typing import Set, Dict, List, Optional, Tuple

# RQ-* IDにマッチする正規表現
RQ_PATTERN = re.compile(r'\bRQ(?:-[A-Z0-9][A-Z0-9_]*)+')

# 不具合修正の記録（bug_report.md）の見出し
BUG_REPORT_HEADING = re.compile(r'^\s*#{1,4}\s+.*不具合の記録')

# ヘッダー列ラベルを除外（例: RQ-ID, RQ-BK-ID）
HEADER_LABEL_PATTERN = re.compile(r'^(?:RQ)(?:-[A-Z0-9]+)+-ID$')

# 有効なカテゴリ
VALID_CATEGORIES = {'BZ', 'BK', 'EF', 'FT', 'UI', 'EX', 'DT', 'NF', 'TS', 'OP'}

# 必須カテゴリ（最低1件必要）
REQUIRED_CATEGORIES = {'BK', 'BZ'}

# BKマッピング不要なコンテキストID
CONTEXT_PREFIXES = ('RQ-BK-', 'RQ-BZ-')

# 受け入れテスト（第 7 章の RQ-TS）での検証を求めるカテゴリ
TESTED_CATEGORIES = {'FT', 'UI', 'EX'}

# 見出し行（# の数を group(1) に取る）
HEADING_PATTERN = re.compile(r'^\s*(#{1,6})\s+')

# 要件定義書の「4-5. 画面一覧」の見出し
SCREEN_SECTION_PATTERN = re.compile(r'^\s*#{2,4}\s+4-5[.．\s]')

# コードブロックの開始・終了の行
FENCE_PATTERN = re.compile(r'^\s*(```|~~~)')
CHANGE_FILE = "change_requirements.md"
CHANGE_MARKS = ('[追加]', '[削除]')

# 第 7 章の表の「検証する要件ID」列の見出し
VERIFY_COLUMN_PATTERN = re.compile(r'検証する要件\s*ID')


def _is_valid_id(id_str: str) -> bool:
    """ヘッダーラベル・短すぎるIDを除外する"""
    if HEADER_LABEL_PATTERN.match(id_str):
        return False
    parts = id_str.split('-')
    # RQ-BK-NAME のように最低3パーツ必要
    return len(parts) >= 3


def _get_category(id_str: str) -> str:
    """RQ-{カテゴリ}-... からカテゴリを取得"""
    parts = id_str.split('-')
    return parts[1] if len(parts) >= 2 else ''


def _is_context_id(id_str: str) -> bool:
    """BKマッピング不要のコンテキストIDか判定"""
    return any(id_str.startswith(p) for p in CONTEXT_PREFIXES)


def shown_path(path: Path) -> str:
    """プロジェクトからのパス（作業フォルダの外なら、そのままのパス）を返す"""
    absolute = os.path.abspath(str(path))
    cwd = os.getcwd()
    return os.path.relpath(absolute, cwd) if absolute.startswith(cwd + os.sep) else str(path)


def file_link(path: Path) -> str:
    """ユーザーが押して開ける Markdown のリンク（[プロジェクトからのパス](絶対パス)）を返す"""
    absolute = os.path.abspath(str(path))
    target = absolute
    for ch, code in ((' ', '%20'), ('(', '%28'), (')', '%29'), ('<', '%3C'), ('>', '%3E')):
        target = target.replace(ch, code)
    return f"[{shown_path(path)}]({target})"


REVIEW_PROMPTS_FILE = "review_prompts.md"  # 利用者が読む: 貼る文と、報告の読み方
REVIEW_INSTRUCTIONS_FILE = "review_instructions.md"  # エージェントが読む: 貼った文が指す指示
REVIEW_BASE_FILE = "review_base.md"
REVIEW_DIFF_FILE = "review_diff.md"
# 要件に書くものと書かないもの（spec-requirements.md の「設計へ回す事項」の表と同じ中身。貼る文なので参照にしない）
SCOPE_IN = "できること・できないこと、上限と範囲、業務ルール、データ項目、性能と期限、システムを使うために打つコマンドの名前と引数、人が行う運用の手順、技術制約、理由を付けて決めた値と、言葉どおりに指定した文言"
SCOPE_VALUES = "選べる物の名前と数、色、動きの速さ、文の言い回し"  # 見えるが、変えてもできることと約束が同じもの
SCOPE_OUT = "ライブラリ・ファイル・関数・設定ファイルの名前、内部の処理の順序、ビルドとテストの道具の作り、検査を置く場所"
# 読む人によって意味が変わる語。実際の文書に当てて、意味のはっきりした使い方が多い語（「など」「必要な」）は入れていない
VAGUE_WORDS = ("適切", "適宜", "なるべく", "できるだけ", "可能な限り", "必要に応じて", "柔軟", "高速", "迅速", "速やか",
               "スムーズ", "使いやす", "分かりやす", "わかりやす", "ある程度", "十分な", "十分に", "すばやく", "素早く")
VAGUE_CATEGORIES = {'FT', 'UI', 'EX', 'DT', 'NF', 'TS', 'OP'}
WARNING_LINES_MAX = 20
REVIEW_LINE_LABEL = "点検の案内（次の 1 行を、完了の報告にそのまま写す）:"
REQUEST_BEGIN = "応答に出すお願い（次の行から「応答に出すお願いはここまで」の手前までを、確認を求める応答の「### お願い」にそのまま写す）:"
REQUEST_END = "応答に出すお願いはここまで"
SHOWN_ITEMS_BEGIN = "応答に出す自分で決めた項目（ここから「応答に出す自分で決めた項目はここまで」の手前までを、確認を求める応答の「### 自分で決めた項目（1-2 の表）」にそのまま写す）:"
SHOWN_ITEMS_END = "応答に出す自分で決めた項目はここまで"
MOVED_ITEMS_BEGIN = "応答に出す設計へ移したもの（次の行から「応答に出す設計へ移したものはここまで」の手前までを、確認を求める応答の「### 設計へ移したもの」にそのまま写す。「無し」のときも見出しごと書く）:"
OFFERED_ITEMS_BEGIN = MOVED_ITEMS_BEGIN.replace("### 設計へ移したもの", "### 元の文書の直しの案")
MOVED_ITEMS_END = "応答に出す設計へ移したものはここまで"
SHOWN_ITEMS_MIN = 5
WEIGHTS = ("高", "中", "低")


def review_prompts_document(flow: str, doc_link: str, instructions_path: str) -> str:
    """review_prompts.md の中身（利用者が貼る短い文と、報告の読み方の手引き）を返す"""
    doc = "変更要件定義書" if flow == "change" else "要件定義書"
    out = [f"# 点検のプロンプト（{doc}）", "",
           f"{doc_link} を、エージェントに点検させるための依頼文です。番号の付いた文を、ファイルの場所を書き換えずに、そのまま貼ってください。"
           "「報告で見ること」と「答え方」は、エージェントの報告を読むときの手引きです（貼りません）。"
           f"細かい指示は {REVIEW_INSTRUCTIONS_FILE} にあり、エージェントが読みます。", ""]
    guides = review_guides(flow)
    for line in review_prompts(flow, instructions_path):
        out.append(line)
        out.append("")
        number = re.match(r"(\d+)\. ", line)
        if number and int(number.group(1)) <= len(guides):
            look, answer = guides[int(number.group(1)) - 1]
            out.extend([f"   - 報告で見ること: {look}", f"   - 答え方: {answer}", ""])
    return "\n".join(out)


def review_instructions_document(flow: str, doc_link: str, command: str) -> str:
    """review_instructions.md の中身（貼った文が指す、エージェントへの指示）を返す。

    利用者の手引きと別のファイルにする。利用者が開くファイルを短くし、手引きの文がエージェントの判断に影響しないようにするため。
    """
    out = ["# 点検の指示（エージェントが読む）", "",
           f"点検する文書: {doc_link}", "",
           "貼られた文が指す節だけを行ってください。ここに書かれた「私」は、依頼文を貼った利用者です。", ""]
    for title, items in review_instructions(flow, command):
        out += [f"## {title}", ""] + [f"- {item}" for item in items] + [""]
    return "\n".join(out)


def review_guides(flow: str) -> List[Tuple[str, str]]:
    """点検の依頼文の番号ごとの、(報告で見ること, 答え方)。review_prompts() の番号の順。貼る文ではなく、利用者の手引き"""
    return [
        ("重さが「高」の指摘。「中」の指摘の題のうち、自分が使うときに困りそうなもの。聞かずに直した所の一覧のうち、食い違いを直した行。用語や書き方の直しと「設計で決めること」は、流し読みで構いません。",
         "「高」の指摘は、番号ごとに、案の記号を選びます。「中」は、気になる番号だけ「3 を詳しく」「3 は直す」と答えます。"
         "答えなかった「中」と「低」は、直さない扱いです（細かい場合の決め事を足すほど文書が長くなり、次の点検で指摘が増えます）。"
         "「高」が無ければ「2 へ進む」で構いません。例: 「1A、2B。中の 4 は直す」"),
        ("(1) できないことの一覧に、無いと困るものがあるか。(2) 業務の流れの語りが、実際の仕事と違う所があるか。",
         "問いごとに、案の記号を選びます。案に無いことで困ることや違うことは、言葉で足します。どの問いも推奨でよければ「全部推奨でよい」と答えます。"
         "例: 「問 1 A、問 2 B。一覧の 7 も困る。あとから書き直せるようにする」"),
        ("シナリオごとの「何が起きれば合格か」が、自分の期待と合っているか。実際には起きない場面や、細かすぎるシナリオが無いか。"
         "確かめていない場面に、確かめたいものがあるか。",
         "問いごとに、案の記号を選びます。案に無いことで違うものや足したいものは、言葉で足します。どの問いも推奨でよければ「全部推奨でよい」と答えます。"
         "例: 「問 1 A、問 2 B。シナリオの 5 は要らない」"),
        ("重さが「高」の行は、決めた内容とほかの案を読みます。「中」と「低」の行は 1 文ずつ読み、違うと思う行を探します。"
         "自分の言葉で書いた依頼文と回答が並んだら、言った意味が、書かれた文で変わっていないかを見ます。",
         "問いごとに、案の記号を選びます。直す行は、番号と直し方を言葉で足します。"
         "例: 「問 1 A、問 2 B。8 は〜に直す。ほかは承認する」"),
    ]


REVIEW_COMMON = "共通の決まり"
REVIEW_TITLES = {"1": "指示 1: エージェントの点検", "diff": "指示: 差分の確かめ", "2": "指示 2: 抜けの確認",
                 "3": "指示 3: シナリオの確認", "4": "指示 4: 承認"}


def review_prompts(flow: str, instructions_path: str) -> List[str]:
    """利用者が新しいセッションで文書を点検するために貼る文と、貼る順番の案内の行を返す。

    flow は "change"（変更要件定義書）、"new"（新しく書いた要件定義書）、"reverse"（既存のコードから書き起こした要件定義書）。
    貼る文は、指示の節（review_instructions()）を指す 1 行だけ。決まりを足しても、利用者が貼る文が長くならないようにするため。
    4 本: 1 はエージェントだけで済む点検、2 は書かれていない抜けを利用者が確かめる、3 はテスト用利用シナリオの確認、4 は利用者の承認。
    """
    doc = "変更要件定義書" if flow == "change" else "要件定義書"

    def paste(key: str, action: str, common: bool = False) -> str:
        names = f"「{REVIEW_TITLES[key]}」" + (f"と「{REVIEW_COMMON}」" if common else "")
        return f"`{instructions_path}` の{names}を読み、書いてあるとおりに{action}"
    return [
        "新しいセッションで、1 から順に貼ってください。",
        "1. " + paste("1", f"{doc}を点検してください。", True),
        "1 で重さが「高」の指摘を直したときは、1 をもう一度貼らずに、新しいセッションで次の「差分の確かめ」を 1 回だけ貼ってください。"
        "そこで出た「高」の指摘は、直すか直さないかを答えれば、もう一度は確かめずに 2 へ進みます。「高」の指摘が無いか、直さないと答えたときは、そのまま 2 へ進んでください。",
        "差分の確かめ: " + paste("diff", f"{doc}の直した所だけを確かめてください。", True),
        "2. " + paste("2", f"{doc}の抜けを私に確かめさせてください。"),
        "3. " + paste("3", "テスト用利用シナリオを私に確かめさせてください。"),
        "2 か 3 で要件を足す直しを頼んだときは、新しいセッションで「差分の確かめ」を 1 回貼ってから、4 へ進んでください。頼まなかったときは、そのまま 4 へ進んでください。",
        "4. " + paste("4", "まだ承認していない行を私に説明してください。"),
        "「依頼に無く自分で決めた項目」の表がすべて承認済みになったら、文書の末尾の「確認の記録」にチェックを入れてください。",
    ]


def review_instructions(flow: str, command: str) -> List[Tuple[str, List[str]]]:
    """貼った文が指す、エージェントへの指示の節の (見出し, 項目) を返す。command は整合チェックの実行のしかた。

    文面はここだけで持ち、規則の文書には写さない（review_instructions.md に書く）。1 と差分の確かめに共通する決まりは 1 つの節にまとめる。
    """
    doc = "変更要件定義書" if flow == "change" else "要件定義書"
    decided = "「依頼に無く自分で決めた項目」の表"
    record = "今までのセッションの記録にある私の依頼と回答"
    if flow == "reverse":
        against = f"(a) 今のシステムの見える動き、{record}と食い違う文と、根拠になるコードも回答も見つからない文。"
        rules = "(b) isdd の要件定義書の書き方の決まりに沿っていない所。"
    elif flow == "change":
        against = f"(a) {record}と食い違う文と、根拠になる回答が見つからない文。"
        rules = "(b) 正本、今のシステムの見える動き、isdd の要件定義書の書き方の決まりと食い違う所。"
    else:
        against = f"(a) {record}と食い違う文と、根拠になる回答が見つからない文。"
        rules = "(b) isdd の要件定義書の書き方の決まりに沿っていない所。"
    first = [f"{doc}を全部読み、次の 3 つを順に、別々に調べてください。{against}{rules}"
             "(c) 利用者に見える動きについての章どうしの食い違いと、このまま作ると業務課題を満たせない所、データを失う所。"]
    if flow != "reverse":  # 設計へ回す事項のファイルは聞き取りで作るので、既存のコードから書き起こすときは無い
        first.append(f"{doc}の作業の記録のフォルダに design_carryover.md（設計へ回す事項の表）があれば読み、私の回答か{doc}と食い違う行は、作り方の行でも指摘に入れてください。")
    first += [
        "私の依頼と回答を確かめるときは、要約を使わず、記録そのものを読んでください。記録が見つからなければ、根拠を確かめられなかったと報告してください。",
        f"{decided}で直さないと決めてあるものは除いてください。",
        f"根拠が見つからない文は、文を変えずに、重さが「高」か「中」に当たるものだけを{decided}に未承認で足し、「低」に当たるもの（文言や形式だけの決め事）は表に足さずに件数だけを報告してください。",
        f"調べ終えたら、「{REVIEW_COMMON}」のとおりに、直して報告してください。",
    ]
    diff = [
        f"{doc}の、前の点検のあとに直した所だけを確かめてください。",
        f"先に整合チェック `{command}` を実行し、このファイルと同じフォルダにできる {REVIEW_DIFF_FILE} を読んでください。",
        "そこに並ぶ変わった所と、それに関わる行だけを読み、食い違い、業務課題を満たせない所、データを失う所を調べてください。",
        f"調べ終えたら、「{REVIEW_COMMON}」のとおりに、直して報告してください。",
    ]
    answered = (f"私が選んだ案か、私が言葉で答えたことだけでできている内容は、{decided}に行があれば承認済みに書き換え、新しく足すなら承認済みで足し、根拠に私の回答を書いてください。"
                "私の回答に無いことを 1 つでも自分で補った行は、未承認のままにしてください。")
    common = [
        f"{doc}に書くのは、{SCOPE_IN}です。作り方（{SCOPE_OUT}）と、変えてもできることと約束が同じ値（{SCOPE_VALUES}）は設計に書くので、決まっていなくても指摘にせず、{doc}のどこにも書き足さないでください。",
        "聞かずに直してよいのは、次の 2 つだけです。(1) 意味を変えない直し（書き方の決まり、用語のゆれ、表への載せ忘れ）。"
        f"(2) 食い違いのうち、どちらが正しいかが、私の回答か{doc}の本文で 1 つに決まり、新しい値・名前・動きを決めずに直せるもの（シナリオの手順が本文の流れと合わない、など）。",
        "どちらが正しいか決まらないもの、直すのに新しい値・名前・動きを決めるもの、私の回答の意味が変わるものは、私が答えるまで直さずに、指摘にしてください。",
        f"直しの中で新しく決めたことは、重さが「高」か「中」なら{decided}に未承認で足し、「低」なら件数だけを報告してください。",
        f"{decided}にある未承認の行は、決めた内容の是非だけなら指摘に入れないでください（承認の依頼文で聞くため）。ほかの文か私の回答と食い違うときは、直すか、指摘に入れてください。",
        "文を直したら、直した文の ID・番号・語を文書の全体で探し、ほかの文と食い違わないかを確かめ、"
        f"整合チェック `{command}` を実行してから報告してください。",
        "報告には、聞かずに直した所の一覧と、残った指摘を書いてください。残った指摘には重さ（高・中・低）を付け、「高」は番号を付けて全部、「中」は題だけを 1 行ずつ、「低」は件数だけを出してください。",
        "「高」は、業務課題を満たせない、データを失う・戻せない、私の回答と食い違う、利用者に見える動きについて章どうしが食い違う、のどれかに当たる指摘です。起こりにくくても「高」にしてください。",
        "「高」は、指摘ごとに場所と問題を書き、直し方を案の表（案・内容・影響）で私に聞いてください。推奨する案を A に置いて「（推奨）」と付け、推奨の理由を 1 文で添え、最後の案は「直さない」にしてください（私は「1A、2B」のように答えます）。"
        "選択肢を示して選んでもらう機能が実行環境にあれば、それで聞いてください。",
        f"案には利用者に見える動きだけを書き、作り方は書かないでください。案に書いた値や名前は、私が選ぶまで{doc}に書かないでください。",
        f"私が直さないと答えた「高」の指摘は、{decided}に「直さない」と理由を書いて、承認済みで足してください。",
        answered,
        "作り方について気づいたことは、重さを付けずに、報告の最後に「設計で決めること」として件数と題だけを出してください。",
    ]
    ask = ("私に答えや判断を求めることは、小さな直しの確認も含めて全部、「問 1」からの番号を付けた質問にし、案の表（案・内容・影響）で聞いてください。案には記号を付け、推奨する案を A に置いて「（推奨）」と付け、推奨の理由を 1 文で添えてください（私は「問 1 A、問 2 B」のように答えます）。"
           "選択肢を示して選んでもらう機能が実行環境にあれば、それで聞いてください。案には利用者に見える動きだけを書き、作り方は書かないでください。")
    lean = ("推奨は、要件・画面の動き・シナリオを増やさない案にしてください。増やす案を推奨してよいのは、足さないと、業務課題を満たせない、データを失う・戻せない、私の回答と食い違う、のどれかに当たるときだけです。"
            "そのときは、推奨の理由に、どれに当たるかを書いてください。")
    other = "質問の最後に、「案に無いことで、困ることや違うことがあれば、言葉で書いてください」と添えてください。"
    wait = f"私が答えるまで、ファイルは変えないでください。私が答えたら、答えた分だけ{doc}を直し、自分で補って決めたことは{decided}に未承認で足してください。" + answered
    if flow == "reverse":
        cannot = ("(1) この要件定義書のとおりのシステム（今のコード）で、私ができないことの一覧。"
                  "聞き取りで該当なし・対象外としたことと、今のコードに無い扱いから取り出し、")
    else:
        cannot = (f"(1) この{doc}のとおりに作ったシステムで、私ができないことの一覧。"
                  "聞き取りで私が選ばなかった案、該当なしにした項目、聞かずに作らないと決めたことから取り出し、")
    second = [
        f"{doc}に書かれていない抜けを私が確かめられるように、次を、それぞれ 1 画面に収まる量で出してください。",
        f"{cannot}「〜はできません」の文で、困りそうな順に番号を付けて並べてください。"
        "そのうち、無いと私が困りそうなもの（最大 5 件）だけを、「作らないまま」と、足すならどう動くかの案で聞いてください。残りは一覧に並べるだけにしてください。",
        "(2) 業務フローの段ごとに、誰が、いつ、何をすると、何が起きるかを 2〜3 文で語ってください。そのあと、次の 5 つについて、実際の仕事と違っていそうな所と抜けを自分で探してください: "
        "順番。関わる人。月末・休みの日・担当がいない日の流れ。間違えたとき・途中でやめたときの扱い。この業務で、ここに出てこない作業。"
        "見つけた所ごとに、「今のまま」と、どう変えるかの案で聞いてください。見つからなかったものは、無いと考えた理由を 1 行で書いてください。",
    ]
    if flow == "change":
        second.append("(3) この変更が書き換える要件・データ・画面を前提にしている既存の要件のうち、変えないことにしたものを挙げ、"
                      "変えなくてよい理由を 1 行ずつ書いてください。変えたほうがよいかもしれないものは、「変えない」と、どう変えるかの案で聞いてください。")
    second += [ask, lean, other, wait]
    scenarios = [
        "7 章のテスト用利用シナリオを私が確かめられるように、シナリオを 1 本ずつ、1〜2 文の場面（誰が、何をすると、何が起きれば合格か）にして番号を付け、"
        "業務フローのどの段を確かめるかを添えて並べてください。",
        "続けて、どのシナリオも確かめていない段と、うまくいかないときの場面のうちシナリオに無いものを挙げてください。",
        "そのあと、次の 3 つに当たる所を自分で探し、見つけた所ごとに案で聞いてください: 合格とする結果が、私の期待と違うかもしれないシナリオ（「今のまま」と、どう変えるか）。"
        "実際には起きない場面や、細かすぎて要らないかもしれないシナリオ（「残す」か「消す」か）。確かめたほうがよいのに無い場面（「足す」か「足さない」か）。",
        ask, lean, other, wait,
    ]
    approval = [
        f"説明の前に、{decided}で承認済みでない行ごとに、決めた内容の全部が、私のこれまでの回答で既に決まっていないかを確かめてください。" + answered +
        "承認済みにした行は、件数と、項目の名前と、私の回答だけを知らせてください。もう一度は聞かないでください。",
        "重さ（高・中・低）が合っていない行は、私に聞かずに直してください。",
        "残った行を、重さで分けて説明してください。一部だけが私の回答で決まっている行は、その回答を引いて示してください。",
        "「高」の行は 1 行ずつ、何を決めたか、決めないと何が困るか、ほかの案と比べてなぜこれにしたかを説明してください。"
        "「中」と「低」の行は、番号を付けて、決めた内容を 1 行 1 文で全部書いてください（項目の名前だけにしない）。",
        "続けて、今までのセッションの記録から、私の依頼文と、私が案を選ばずに自分の言葉で答えた回答（案に修正を付けた回答を含む）を取り出し、"
        f"そこから書いた{doc}の文を、要約せずにそのまま並べてください（無ければ「無し」と書き、10 件を超えるときは 10 件ずつ見せてください）。",
        "説明のあとに、次を聞いてください: 「高」の行は 1 行ずつ、「承認する」と、ほかの決め方の案。「中」と「低」の行は、まとめて 1 問で、「全部承認する」と「番号を挙げて直す」。"
        "並べた私の回答の文は、まとめて 1 問で、「意味は変わっていない」と「番号を挙げて直す」。当たる行や文が無い質問は出さないでください。",
        ask,
        "私が承認すると答えた行だけを承認済みにし、私が違うと答えたものだけを直してください。",
    ]
    return [(REVIEW_TITLES["1"], first), (REVIEW_TITLES["diff"], diff), (REVIEW_COMMON, common),
            (REVIEW_TITLES["2"], second), (REVIEW_TITLES["3"], scenarios), (REVIEW_TITLES["4"], approval)]


def review_diff_document(old: List[str], new: List[str], doc_link: str) -> str:
    """点検を始める前の文書（old）から変わった所と、変わった所の要件 ID が書かれたほかの行の一覧を返す"""
    out = ["# 点検のあとに変わった所", "",
           f"{doc_link} の、点検を始める前（{REVIEW_BASE_FILE}）から変わった所。整合チェックを実行するたびに作り直すので、手で直さない。", ""]
    changed: Set[int] = set()
    ids: Set[str] = set()
    parts: List[str] = []
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        before = [line for line in old[a1:a2] if line.strip()]
        after = [line for line in new[b1:b2] if line.strip()]
        if not before and not after:
            continue
        changed.update(range(b1, b2))
        for line in before + after:
            ids.update(i for i in RQ_PATTERN.findall(line) if _is_valid_id(i))
        where = f"{b1 + 1}〜{b2} 行" if b2 > b1 else f"{b1} 行のあと（消した）"
        parts += [f"### {where}", "", "```diff"] + [f"-{line}" for line in before] + [f"+{line}" for line in after] + ["```", ""]
    if not parts:
        return "\n".join(out + ["変わった所は無い。", ""])
    related = []
    for number, line in enumerate(new, 1):
        if number - 1 in changed:
            continue
        hit = sorted(ids.intersection(RQ_PATTERN.findall(line)))
        # 業務課題と業務は多くの行に出るので、それだけでつながる行は並べない
        hit = [i for i in hit if not _is_context_id(i)]
        if hit:
            related.append(f"- {number} 行: " + "、".join(hit))
    return "\n".join(out + ["## 変わった所", ""] + parts + ["## 変わった所の要件 ID が書かれたほかの行", ""] + (related or ["無し"]) + [""])


def is_change_document(path: Path, lines: List[str]) -> bool:
    """変更要件定義書か（ファイル名か、要件 ID の行にある [追加]・[削除] の区分で見分ける）"""
    if path.name == CHANGE_FILE:
        return True
    in_fence = False
    for line in lines:
        if FENCE_PATTERN.match(line):
            in_fence = not in_fence
            continue
        if in_fence or not RQ_PATTERN.search(line):
            continue
        text = line.strip()
        if text.startswith('|'):
            cells = [cell.strip(' `*') for cell in text.strip('|').split('|')]
            cells = [cell for cell in cells if cell]
            places = cells[:2] + cells[-1:]
        else:
            places = [text.lstrip('#-* ').strip(' `*')]
        if any(place.startswith(CHANGE_MARKS) or place.endswith(CHANGE_MARKS) for place in places):
            return True
    return False


class RQIntegrityChecker:
    """要件定義書の内部整合性チェッカー"""

    def __init__(self, rq_file: Path):
        self.rq_file = rq_file
        self.all_ids: List[str] = []            # ドキュメント中の全RQ-* ID（重複含む）
        self.unique_ids: Set[str] = set()
        self.ids_by_category: Dict[str, Set[str]] = defaultdict(set)
        self.bk_to_reqs: Dict[str, Set[str]] = defaultdict(set)  # BK → 非BK要件
        self.req_to_bks: Dict[str, Set[str]] = defaultdict(set)  # 非BK要件 → BK
        self.issues: List[str] = []
        self.content_lines: List[str] = []
        self.is_change_doc: bool = False  # [追加] / [削除] の区分を含む変更要件定義書か
        self.is_bug_report: bool = False  # 「不具合の記録」の見出しを持つ不具合修正の記録か
        self.base_file = None  # --base: 正本の要件定義書（不具合の記録が引用する ID の確認に使う）
        self.require_confirmed: bool = False  # --require-confirmed: 「確認の記録」が未チェックなら問題にする
        self.reverse: bool = False  # --reverse: 既存のコードから書き起こした要件定義書（点検のプロンプトの文が変わる）
        self.review_prompts_file: Optional[Path] = None  # --review-prompts: 点検のプロンプトを書くファイル
        self.decided_header: List[str] = []  # 1-2 の表の見出しのセル
        self.decided_rows: List[List[str]] = []  # 1-2 の表の行（セルの並び）
        self.confirmation_state: str = "節なし"
        self.moved_items: str = ""  # 見直しで要件から設計へ移したものの表（spec_review.py shown の出力）
        self.ts_verifies: Dict[str, Set[str]] = defaultdict(set)  # RQ-TS → 検証する要件ID
        self.line_verify_ids: Dict[int, Set[str]] = {}  # 行番号 → その行の「検証する要件ID」列の ID
        self.has_verify_column: bool = False
        self.ids_outside_verify: Set[str] = set()  # 「検証する要件ID」列の外に現れる ID

    def _extract_ids_from_text(self, text: str) -> List[str]:
        """テキストからRQ-* IDを抽出（無効ID除外）"""
        return [m for m in RQ_PATTERN.findall(text) if _is_valid_id(m)]

    def parse(self) -> bool:
        """要件定義書を読み込み解析する"""
        try:
            with open(self.rq_file, 'r', encoding='utf-8') as f:
                content = f.read()
        except FileNotFoundError:
            self.issues.append(f"エラー: {self.rq_file} が見つかりません")
            return False
        except Exception as e:
            self.issues.append(f"エラー: ファイル読み込み失敗: {e}")
            return False

        self.content_lines = content.splitlines()
        self.is_bug_report = any(BUG_REPORT_HEADING.match(line) for line in self.content_lines)
        self.is_change_doc = self.is_bug_report or is_change_document(self.rq_file, self.content_lines)
        self.all_ids = self._extract_ids_from_text(content)

        if not self.all_ids:
            self.issues.append("警告: requirements.md から RQ-* ID が検出されませんでした")
            return False

        # カテゴリ別に分類
        for id_str in self.all_ids:
            cat = _get_category(id_str)
            self.ids_by_category[cat].add(id_str)

        self.unique_ids = set(self.all_ids)

        # 第 7 章の表の「検証する要件ID」列を読む（BK 対応の構築より先）
        self._parse_verify_column()

        # 行ごとにBK ↔ 非BK要件の共起を検出してマッピング構築
        self._build_bk_mapping()

        return True

    @staticmethod
    def _split_cells(line: str) -> List[str]:
        """Markdown の表の行をセルに分ける（先頭と末尾の | を除く）"""
        body = line.strip()
        if body.startswith('|'):
            body = body[1:]
        if body.endswith('|'):
            body = body[:-1]
        return [c.strip() for c in body.split('|')]

    def _parse_verify_column(self):
        """
        「検証する要件ID」列を持つ表（第 7 章のテスト用利用シナリオ）を列名で読み分ける。
        各行の RQ-TS（行の最初の ID）→ その列の ID を ts_verifies に、行番号 → その列の ID を
        line_verify_ids に記録する。この列の ID は RQ-BK との対応に数えない。
        [削除] の行のシナリオは網羅に数えない（変更要件定義書）。
        """
        verify_col = None
        for idx, line in enumerate(self.content_lines):
            stripped = line.strip()
            if not stripped.startswith('|'):
                verify_col = None
                continue
            cells = self._split_cells(stripped)
            if verify_col is None:
                for i, cell in enumerate(cells):
                    if VERIFY_COLUMN_PATTERN.search(cell):
                        verify_col = i
                        self.has_verify_column = True
                        break
                continue
            if all(set(c) <= set('-: ') for c in cells):
                continue  # 区切り行
            if verify_col >= len(cells):
                continue
            verify_ids = set(self._extract_ids_from_text(cells[verify_col]))
            self.line_verify_ids[idx] = verify_ids
            if self.is_change_doc and '[削除]' in line:
                continue
            own = self._extract_ids_from_text(cells[0]) if cells else []
            if own and own[0].startswith('RQ-TS-'):
                self.ts_verifies[own[0]] |= verify_ids

    def _build_bk_mapping(self):
        """
        ドキュメントの各行でRQ-BK-*と非BK要件の共起を検出する。

        対応表の典型パターン（例）:
          | RQ-BK-VERIFY-OUTPUT | RQ-FT-PRINT-HELLO, RQ-NF-ERROR-PROPAGATION |
        この行から RQ-BK-VERIFY-OUTPUT → {RQ-FT-PRINT-HELLO, RQ-NF-ERROR-PROPAGATION} を構築。
        """
        for idx, line in enumerate(self.content_lines):
            ids_in_line = self._extract_ids_from_text(line)
            if not ids_in_line:
                continue

            excluded = self.line_verify_ids.get(idx, set())
            self.ids_outside_verify.update(i for i in ids_in_line if i not in excluded)
            bk_ids = {i for i in ids_in_line if i.startswith('RQ-BK-')}
            non_bk_ids = {i for i in ids_in_line if not _is_context_id(i) and i not in excluded}

            if bk_ids and non_bk_ids:
                for bk in bk_ids:
                    for req in non_bk_ids:
                        self.bk_to_reqs[bk].add(req)
                        self.req_to_bks[req].add(bk)

    def check_bug_report(self):
        """不具合の記録: 要件を足していないこと、引用した要件 ID が正本にあること（--base があるとき）"""
        if any('[追加]' in line for line in self.content_lines):
            self.issues.append(
                "✗ 不具合の記録に [追加] の行があります（不具合の記録は既存の要件を引用するだけ。"
                "要件やシナリオを足すなら、通常の変更フローで変更要件定義書に書く。spec-bugfix.md）"
            )
        cited = {i for i in self.unique_ids if not _is_context_id(i)}
        if not cited:
            self.issues.append("✗ 不具合の記録に、満たされていない既存の要件 ID（RQ-FT など）がありません")
        if self.base_file is None:
            return
        try:
            base_ids = set(self._extract_ids_from_text(self.base_file.read_text(encoding='utf-8')))
        except OSError as e:
            self.issues.append(f"エラー: --base の正本が読めません: {e}")
            return
        unknown = self.unique_ids - base_ids
        if unknown:
            self.issues.append(
                f"✗ 正本に無い要件 ID: 不具合の記録が引用する以下の ID は {self.base_file} にありません ({len(unknown)} 件)。"
                "既存の要件が満たされていない不具合ではなく、要件の追加か誤りなので、通常の変更フローで扱う:\n"
                + "".join(f"  - {i}\n" for i in sorted(unknown))
            )

    def check_decided_items_section(self):
        """「1-2. 依頼に無く自分で決めた項目」の節があるか（requirements-chapters.md の規則。無い決め事は「無し」と書く）"""
        if self.is_bug_report:
            return
        pattern = re.compile(r'^\s*#{2,4}\s+.*依頼に無く.*決めた項目')
        if not any(pattern.match(line) for line in self.content_lines):
            self.issues.append(
                "✗ 節の欠落: 「1-2. 依頼に無く自分で決めた項目」の節がありません"
                "（エージェントが決めたことを表で書く。無ければ「無し」と書く。requirements-chapters.md）"
            )

    def check_confirmation_record(self):
        """「確認の記録」の節のチェック欄の状態を調べる（requirements-chapters.md「確認の記録」）。

        ユーザーが文書を読んだことを、末尾のチェック欄（- [ ] / - [x]）で残す。
        状態は出力に必ず書く。--require-confirmed のときだけ、節があって未チェックなら問題にする。
        節が無い文書（以前の版で作った文書、不具合の記録）は、問題にしない。
        """
        self.confirmation_state = "節なし"
        in_section = False
        boxes: List[bool] = []
        for line in self.content_lines:
            if re.match(r'^\s*#{2,4}\s+', line):
                in_section = bool(re.match(r'^\s*#{2,4}\s+.*確認の記録', line))
                continue
            if in_section:
                m = re.match(r'^\s*[-*]\s+\[( |x|X)\]', line)
                if m:
                    boxes.append(m.group(1) != ' ')
        if boxes:
            self.confirmation_state = "チェック済み" if all(boxes) else "未チェック"
        elif any(re.match(r'^\s*#{2,4}\s+.*確認の記録', line) for line in self.content_lines):
            self.confirmation_state = "未チェック"  # 節はあるがチェック欄が無い
        print(f"確認の記録: {self.confirmation_state}")
        if self.require_confirmed and self.confirmation_state == "未チェック":
            self.issues.append(
                "✗ 確認の記録が未チェック: 文書の末尾の「確認の記録」にチェックが入っていません"
                "（ユーザーが文書を開いてチェックを入れるか、エージェントが全文を会話に出して承認を得てから代わりに入れる。requirements-chapters.md）"
            )

    def _parse_decided_items(self):
        """1-2 の表の見出しと行を読む（表が無ければ空のまま）"""
        self.decided_header, self.decided_rows = [], []
        in_section = False
        for line in self.content_lines:
            if re.match(r'^\s*#{1,6}\s+', line):
                in_section = bool(re.match(r'^\s*#{2,4}\s+.*依頼に無く.*決めた項目', line))
                continue
            if not in_section or not line.lstrip().startswith('|'):
                continue
            cells = self._split_cells(line)
            if not self.decided_header:
                self.decided_header = cells
            elif not all(re.fullmatch(r':?-{3,}:?', c) for c in cells if c):
                self.decided_rows.append(cells)

    def _decided_column(self, name: str) -> Optional[int]:
        for i, cell in enumerate(self.decided_header):
            if cell.startswith(name):
                return i
        return None

    @staticmethod
    def _cell(row: List[str], col: Optional[int]) -> str:
        return row[col] if col is not None and col < len(row) else ''

    def check_decided_items_approval(self):
        """1-2 の表の「承認」の列を調べる（requirements-chapters.md の 1-2）。

        承認の列があれば、行の数と未確認の行の数を出力に書く。「確認の記録」がチェック済みなのに
        「承認済」で始まらない行があれば問題にする。承認の列が無い表（以前の版で作った文書）は確かめない。
        """
        if self.is_bug_report:
            return
        self._parse_decided_items()
        approval_col = self._decided_column('承認')
        if approval_col is None:
            return
        pending = [row[0] if row else '' for row in self.decided_rows
                   if not self._cell(row, approval_col).startswith('承認済')]
        print(f"自分で決めた項目: {len(self.decided_rows)} 行（未確認 {len(pending)} 行）")
        if pending and self.confirmation_state == "チェック済み":
            self.issues.append(
                "✗ 確認済みの文書に、承認済みでない行が残っています: 「1-2. 依頼に無く自分で決めた項目」の表の "
                + "、".join(pending)
                + "。「確認の記録」のチェックはこの表の全部の行の承認を含むので、承認の列を「承認済（確認日）」に書き換える"
                "（「確認の記録」のチェックは外さない。requirements-chapters.md）"
            )

    def check_decided_items_weight(self):
        """1-2 の表の「重さ」の列を調べる（requirements-chapters.md の 1-2）。

        列があれば、値が 高・中・低 のどれかで、高・中・低 の順に並んでいることを確かめる。
        列が無い表（以前の版で作った文書）は問題にせず、未チェックのあいだだけ列を足す案内を出す。
        """
        if self.is_bug_report or not self.decided_rows:
            return
        weight_col = self._decided_column('重さ')
        if weight_col is None:
            if self.confirmation_state == "未チェック":
                print("案内: 「1-2. 依頼に無く自分で決めた項目」の表に「重さ」の列がありません。"
                      "以前の版で作った文書でなければ、根拠の列の次に「重さ」の列（高・中・低）を足し、高・中・低 の順に行を並べる"
                      "（requirements-chapters.md の 1-2。列が無いあいだは、確認を求める応答に承認済みでない行を全部出す）")
            return
        bad = [row[0] if row else '' for row in self.decided_rows if self._cell(row, weight_col) not in WEIGHTS]
        if bad:
            self.issues.append(
                "✗ 重さの値が 高・中・低 のどれでもありません: 「1-2. 依頼に無く自分で決めた項目」の表の "
                + "、".join(bad) + "。重さの列に 高・中・低 のどれか 1 つを書く（基準は requirements-chapters.md の 1-2）"
            )
            return
        order = [WEIGHTS.index(self._cell(row, weight_col)) for row in self.decided_rows]
        if order != sorted(order):
            first = next(i for i in range(1, len(order)) if order[i] < order[i - 1])
            self.issues.append(
                "✗ 1-2 の表が重さの順に並んでいません: 「" + (self.decided_rows[first][0] if self.decided_rows[first] else '')
                + "」（" + WEIGHTS[order[first]] + "）が、より軽い行の下にあります。"
                "行を 高・中・低 の順に並べ直す（確認を求める応答には表の上の行から出すため。行の中身は変えない）"
            )

    def print_shown_decided_items(self):
        """問題が 0 件で「確認の記録」が未チェックのとき、確認を求める応答に出す 1-2 の表の行を出す"""
        if self.is_bug_report or self.require_confirmed or self.confirmation_state != "未チェック":
            return
        print()
        print(SHOWN_ITEMS_BEGIN)
        approval_col = self._decided_column('承認')
        weight_col = self._decided_column('重さ')
        numbered = list(enumerate(self.decided_rows, 1))
        open_rows = [(n, row) for n, row in numbered
                     if approval_col is None or not self._cell(row, approval_col).startswith('承認済')]
        approved = len(numbered) - len(open_rows)
        if not numbered:
            print("無し")
        elif not open_rows:
            print(f"承認済みでない行はありません（{approved} 件すべて承認済み。文書の表にあります）。")
        else:
            if weight_col is None:
                shown = open_rows
            else:
                shown = [(n, row) for n, row in open_rows if self._cell(row, weight_col) == "高"]
                picked = {n for n, _ in shown}
                for n, row in open_rows:
                    if len(picked) >= SHOWN_ITEMS_MIN:
                        break
                    picked.add(n)
                shown = [(n, row) for n, row in open_rows if n in picked]
            width = len(self.decided_header)
            print("| 番号 | " + " | ".join(self.decided_header) + " |")
            print("|" + "---|" * (width + 1))
            for n, row in shown:
                cells = (row + [''] * width)[:width]
                print(f"| {n} | " + " | ".join(cells) + " |")
            print()
            rest = len(open_rows) - len(shown)
            note = "重さはエージェントの見立てです。" if weight_col is not None else ""
            if rest:
                note += f"残り {rest} 件は文書の表にあります。"
            else:
                note += f"承認済みでない {len(open_rows)} 件を全部出しています。"
            if approved:
                note += f"承認済みの {approved} 件は出していません。"
            print(note)
        print(SHOWN_ITEMS_END)

    def _review_prompts_path(self) -> Path:
        if self.review_prompts_file is not None:
            return self.review_prompts_file
        parent = Path(os.path.abspath(str(self.rq_file))).parent
        if parent.name == 'docs':  # 正本（docs/requirements.md）: プロジェクトの .history の直下
            return parent.parent / '.history' / REVIEW_PROMPTS_FILE
        return parent / REVIEW_PROMPTS_FILE  # 変更要件定義書など: 文書と同じフォルダ

    def _check_command(self, prompts: Path) -> str:
        """点検の指示に書く、整合チェックのコマンド（review_diff.md が点検の依頼文と同じフォルダにできる引数を付ける）"""
        words = ["python3", shown_path(Path(__file__)), shown_path(self.rq_file)] + (["--reverse"] if self.reverse else [])
        return " ".join(shlex.quote(word) for word in words + ["--review-prompts", shown_path(prompts)])

    def print_review_prompts(self):
        """問題が 0 件で「確認の記録」が未チェックのとき、点検のプロンプトをファイルに書き、応答に写す行を出す"""
        if self.is_bug_report or self.require_confirmed or self.confirmation_state != "未チェック":
            return
        flow = "change" if self.is_change_doc else ("reverse" if self.reverse else "new")
        target = self._review_prompts_path()
        instructions = target.parent / REVIEW_INSTRUCTIONS_FILE
        print()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(review_prompts_document(flow, file_link(self.rq_file), shown_path(instructions)), encoding='utf-8')
            instructions.write_text(
                review_instructions_document(flow, file_link(self.rq_file), self._check_command(target)), encoding='utf-8')
        except OSError as error:
            print(f"点検のプロンプトを書けませんでした: {target}（{error}）。--review-prompts <書ける場所のファイル> を付けて実行し直す")
            return
        self.write_review_diff(target.parent)
        review_line = f"文書を AI に点検させてから確認するときは、新しいセッションで {file_link(target)} のプロンプトを 1 から順に貼ってください。"
        if self.reverse:  # 逆引きは、確認を求める応答でなく完了の報告に写す
            print(REVIEW_LINE_LABEL)
            print(review_line)
            return
        print(REQUEST_BEGIN)
        print(f"{file_link(self.rq_file)} を開いて読み、末尾の「確認の記録」にチェックを入れてから、確認したとお答えください。"
              "開くのが難しければ「全文を出して」とお答えください。")
        if self.screens:
            print("画面イメージ（4-5）も見てください: " + "、".join(self.screens))
        if self.decided_rows:
            print("表で直したい行は、番号と直し方で答えてください（例: 「3 は空行をエラーにする」）。")
        print(review_line)
        print(REQUEST_END)

    def write_review_diff(self, folder: Path):
        """点検を始める前の文書の写しと、写しから変わった所の一覧を書く（差分の確かめが読む）"""
        base_file = folder / REVIEW_BASE_FILE
        try:
            if not base_file.exists():
                base_file.write_text("\n".join(self.content_lines) + "\n", encoding='utf-8')
            old = base_file.read_text(encoding='utf-8').splitlines()
            (folder / REVIEW_DIFF_FILE).write_text(
                review_diff_document(old, self.content_lines, file_link(self.rq_file)), encoding='utf-8')
        except OSError as error:
            print(f"点検の差分の一覧を書けませんでした: {folder}（{error}）")

    def _requirement_rows(self):
        """(行番号, 表の見出しのセル, 行のセル, 行の要件 ID) を返す。変更要件定義書では [追加] の行だけ"""
        header: List[str] = []
        fenced = False
        for number, line in enumerate(self.content_lines, 1):
            if FENCE_PATTERN.match(line):
                fenced = not fenced
            if fenced or not line.strip().startswith('|'):
                header = []
                continue
            cells = self._split_cells(line)
            if not header:
                header = cells
                continue
            if self.is_change_doc and ('[追加]' not in line or '[削除]' in line):
                continue
            own = self._extract_ids_from_text(' '.join(cells[:2]))  # 変更要件定義書では、先頭の列が区分のことがある
            if own:
                yield number, header, cells, own[0]

    def print_warnings(self):
        """測り方の無い非機能要件と、曖昧な語を警告する（問題の件数に数えない）"""
        if self.is_bug_report:
            return
        no_measure: List[str] = []
        vague: List[str] = []
        for number, header, cells, own in self._requirement_rows():
            category = _get_category(own)
            measure = next((i for i, name in enumerate(header) if name.startswith('測り方')), None)
            if category == 'NF' and measure is not None and self._cell(cells, measure).strip(' -—―ー') == '':
                no_measure.append(f"  - {number} 行 {own}")
            if category in VAGUE_CATEGORIES:
                text = ' '.join(cell for i, cell in enumerate(cells)
                                if i >= len(header) or not re.search('困る|業務課題|カテゴリ|種別', header[i]))
                text = text.replace('高速化', '')  # 作業の名前で、速さの条件ではない
                found = [word for word in VAGUE_WORDS if word in text]
                if found:
                    vague.append(f"  - {number} 行 {own}: " + "、".join(f"「{word}」" for word in found))
        for title, lines, fix in (
                ("測り方の無い非機能要件", no_measure,
                 "測り方の列に、何をどう測り、いくつなら合格かを書く。分からなければ「不明（理由）」と書く"),
                ("曖昧な語", vague,
                 "依頼と回答から値や条件が分かるものは、その値や条件に書き直す。分からないものは、値を作らずに残す")):
            if not lines:
                continue
            print(f"\n警告: {title} {len(lines)} 件（問題の件数には数えない。{fix}）:")
            print("\n".join(lines[:WARNING_LINES_MAX]))
            if len(lines) > WARNING_LINES_MAX:
                print(f"  - ほか {len(lines) - WARNING_LINES_MAX} 件")

    def check_decided_items_moved(self):
        """確認の済んだ正本に、1-2 の表が残っていないか（requirements-chapters.md の 1-2 の規則）。

        表を正本に置くのは、ユーザーが確認するまで。チェック済みになったら、表を履歴のフォルダの
        decided_items.md へ移し、節には記録の場所だけを書く。変更要件定義書の表は移さないので確かめない。
        """
        if self.is_change_doc or self.confirmation_state != "チェック済み":
            return
        in_section = False
        for line in self.content_lines:
            if re.match(r'^\s*#{1,6}\s+', line):
                in_section = bool(re.match(r'^\s*#{2,4}\s+.*依頼に無く.*決めた項目', line))
                continue
            if in_section and line.lstrip().startswith('|'):
                self.issues.append(
                    "✗ 確認済みの正本に 1-2 の表が残っています: 「1-2. 依頼に無く自分で決めた項目」の表を "
                    "`.history/[YYYYMMDD]-[タスク名]/decided_items.md` へ移し、節には"
                    "「確認済み（記録: そのファイルのパス）」とだけ書く"
                    "（決めた内容は本文の各章にあるので、本文は変えない。「確認の記録」のチェックは外さない。requirements-chapters.md）"
                )
                return

    def check_environment_extensions(self):
        """環境情報の追加スキルの「技術制約」が「1-1. 技術制約」に写されているか（extension-rules.md「使い方: 環境情報」）。

        探す場所は isdd_ext_list.py と同じ（カレントディレクトリをプロジェクトのルートとする）。
        追加スキルの名前が 1-1 に無ければ問題にする。名前があれば、追加スキルの「技術制約」の節で
        ` で囲んだ語（環境変数名・設定名・コマンド名）が 1-1 にあるかを確かめる。1-1 に
        「適用条件に当たらない」と書いた追加スキルは、語を確かめない。「技術制約」が無いか「無し」の追加スキル、
        変更要件定義書、不具合の記録は確かめない。
        """
        if self.is_change_doc:
            return
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        try:
            import isdd_ext_list
        except ImportError:
            print("環境情報の追加スキル: isdd_ext_list.py が同じフォルダに無いので確かめない")
            return
        home_env = os.environ.get("HOME") or os.environ.get("USERPROFILE")
        roots = isdd_ext_list.search_roots(Path.cwd().resolve(), Path(isdd_ext_list.__file__),
                                           Path(home_env) if home_env else None,
                                           os.environ.get("ISDD_EXT_PATH", ""),
                                           os.environ.get("ISDD_EXT_NO_USER", "") == "1")
        envs = []
        for e in isdd_ext_list.discover(roots)["extensions"]:
            if e["kind"] != "environment":
                continue
            body = Path(e["path"]).read_text(encoding="utf-8")
            m = re.search(r'^##\s+技術制約\s*$(.*?)(?=^##\s|\Z)', body, re.M | re.S)
            constraint = m.group(1).strip() if m else ""
            if constraint and constraint != "無し":  # 写すものが無い追加スキル（モデルの等級だけなど）は求めない
                envs.append((e, constraint))
        if not envs:
            return
        section, in_section, level = [], False, 0
        for line in self.content_lines:
            m = re.match(r'^\s*(#{2,6})\s+(.*)', line)
            if m:
                if in_section and len(m.group(1)) <= level:
                    break
                if not in_section and re.match(r'1-1\.?\s*技術制約', m.group(2).strip()):
                    in_section, level = True, len(m.group(1))
                    continue
            if in_section:
                section.append(line)
        text = "\n".join(section)
        recorded = 0
        for e, constraint in envs:
            label = "%s %s" % (e["name"], e["version"] or "")
            if e["name"] not in text:
                self.issues.append(
                    f"✗ 環境情報の追加スキルが 1-1 にありません: {label.strip()} の「技術制約」を「1-1. 技術制約」に、"
                    f"出どころ「追加スキル {label.strip()}」を同じ行に付けて書く。` で囲んだ名前は言い換えずに写す。"
                    "適用条件に当たらないと確かめたなら、1-1 にその追加スキルの名前と「適用条件に当たらない（理由）」を書く"
                    "（extension-rules.md「使い方: 環境情報」）"
                )
                continue
            recorded += 1
            near = [l for l in section if e["name"] in l]
            if any("適用条件に当たらない" in l for l in near):
                continue
            names = sorted(set(re.findall(r'`([^`\n]+)`', constraint)))
            missing = [n for n in names if n not in text]
            if missing:
                self.issues.append(
                    f"✗ 1-1 に追加スキル {e['name']} の名前が写されていません: "
                    + "、".join(f"`{n}`" for n in missing)
                    + "（設計と実装は要件定義書だけを読むので、言い換えずにそのまま写す。extension-rules.md「使い方: 環境情報」）"
                )
        print(f"環境情報の追加スキル: {len(envs)} 件（1-1 に名前があるもの {recorded} 件）")

    def check_screen_images(self):
        """4-5 の表の画面ごとに、RQ-ID の小見出しとその下のコードブロック（画面イメージ）があるか確かめる。

        requirements-chapters.md の 4-5 の規則。変更要件定義書では [追加] の画面だけ。
        「確認の記録」の節が無い文書（この規則より前の版で作った文書）と不具合の記録は確かめない。
        """
        self.screens: List[str] = []  # 「RQ-ID 画面名」。確認を求める応答のお願いに出す
        if self.is_bug_report or self.confirmation_state == "節なし":
            return
        start = None
        level = 0
        for idx, line in enumerate(self.content_lines):
            if SCREEN_SECTION_PATTERN.match(line):
                start = idx
                level = len(HEADING_PATTERN.match(line).group(1))
                break
        if start is None:
            return
        # 4-5 の終わり: 同じか浅い階層の次の見出し（コードブロックの中の # は見出しにしない）
        section: List[Tuple[int, str, bool]] = []  # (行番号, 行, コードブロックの中か)
        in_fence = False
        for idx in range(start + 1, len(self.content_lines)):
            line = self.content_lines[idx]
            if FENCE_PATTERN.match(line):
                section.append((idx, line, True))
                in_fence = not in_fence
                continue
            if not in_fence:
                m = HEADING_PATTERN.match(line)
                if m and len(m.group(1)) <= level:
                    break
            section.append((idx, line, in_fence))

        screens: List[str] = []
        for _, line, fenced in section:
            stripped = line.strip()
            if fenced or not stripped.startswith('|'):
                continue
            if self.is_change_doc and ('[追加]' not in line or '[削除]' in line):
                continue
            cells = self._split_cells(stripped)
            own = self._extract_ids_from_text(' '.join(cells[:2]))  # 先頭の列が区分のことがある
            if own and own[0].startswith('RQ-UI-') and own[0] not in screens:
                screens.append(own[0])
        if not screens:
            return

        no_heading, no_image = [], []
        for screen in screens:
            pos = None
            for i, (_, line, fenced) in enumerate(section):
                if not fenced and HEADING_PATTERN.match(line) and screen in self._extract_ids_from_text(line):
                    pos = i
                    break
            if pos is None:
                no_heading.append(screen)
                continue
            name = re.sub(r'\[(追加|削除)\]|`|^\s*#+', '', section[pos][1]).replace(screen, '')
            self.screens.append(f"{screen} {name.strip(' :：-—―')}".strip())
            has_fence = False
            for _, line, fenced in section[pos + 1:]:
                if not fenced and HEADING_PATTERN.match(line):
                    break
                if FENCE_PATTERN.match(line):
                    has_fence = True
                    break
            if not has_fence:
                no_image.append(screen)

        if no_heading:
            self.issues.append(
                f"✗ 画面イメージ欠落: 以下の画面は、4-5 に RQ-ID を含む小見出しがありません ({len(no_heading)} 件)。"
                "画面ごとに `#### [画面の RQ-ID] [画面名]` を立て、その下に画面イメージ（コードブロックの中に文字で描いた配置図）を書く。requirements-chapters.md の 4-5:\n"
                + "".join(f"  - {i}\n" for i in no_heading)
            )
        if no_image:
            self.issues.append(
                f"✗ 画面イメージ欠落: 以下の画面の小見出しの下に、画面イメージのコードブロックがありません ({len(no_image)} 件)。requirements-chapters.md の 4-5:\n"
                + "".join(f"  - {i}\n" for i in no_image)
            )

    def check_format(self):
        """IDフォーマットと有効カテゴリを検証する"""
        invalid = []
        for id_str in self.unique_ids:
            cat = _get_category(id_str)
            if cat not in VALID_CATEGORIES:
                invalid.append(id_str)

        if invalid:
            self.issues.append(
                f"✗ フォーマット違反: 不正なカテゴリのRQ-* IDが {len(invalid)} 件:\n"
                + "".join(f"  - {i}\n" for i in sorted(invalid))
            )

    def check_required_categories(self):
        """必須カテゴリ（RQ-BK, RQ-BZ）が存在するか確認する。変更要件定義書では RQ-BK だけを必須にする"""
        required = {'BK'} if self.is_change_doc else REQUIRED_CATEGORIES
        for cat in required:
            if not self.ids_by_category.get(cat):
                self.issues.append(
                    f"✗ 必須カテゴリ欠落: RQ-{cat}-* が1件も見つかりません"
                )

    def _verify_only_ids(self) -> Set[str]:
        """「検証する要件ID」列にだけ現れる ID（定義ではなく参照）"""
        in_verify = set()
        for ids in self.line_verify_ids.values():
            in_verify |= ids
        return in_verify - self.ids_outside_verify

    def check_undefined_verify_refs(self):
        """正本で「検証する要件ID」にだけ現れる要件は未定義の参照。変更要件定義書では既存要件の参照なので問題にしない"""
        if self.is_change_doc:
            return
        undefined = self._verify_only_ids()
        if undefined:
            self.issues.append(
                f"✗ 未定義参照: 以下の要件 ID は「検証する要件ID」にだけ現れ、定義する行がありません ({len(undefined)} 件):\n"
                + "".join(f"  - {i}\n" for i in sorted(undefined))
            )

    def check_bk_mapping(self):
        """RQ-BK 双方向マッピングを検証する（「検証する要件ID」列にだけ現れる参照は対象外）"""
        verify_only = self._verify_only_ids()
        all_non_bk = {
            i for i in self.unique_ids if not _is_context_id(i) and i not in verify_only
        }
        all_bk = self.ids_by_category.get('BK', set())

        # 非BK要件にBK参照がないもの
        unmapped_reqs = all_non_bk - set(self.req_to_bks.keys())
        if unmapped_reqs:
            self.issues.append(
                f"✗ BKマッピング欠落: 以下の要件に対応するRQ-BK-*がありません ({len(unmapped_reqs)} 件):\n"
                + "".join(f"  - {i}\n" for i in sorted(unmapped_reqs))
            )

        # BKに対応する非BK要件がないもの（孤立BK）
        isolated_bks = all_bk - set(self.bk_to_reqs.keys())
        if isolated_bks:
            self.issues.append(
                f"✗ 孤立BK: 以下のRQ-BK-*に対応要件がありません ({len(isolated_bks)} 件):\n"
                + "".join(f"  - {i}\n" for i in sorted(isolated_bks))
            )


    def _tested_targets(self) -> Set[str]:
        """受け入れテストでの検証を求める要件。変更要件定義書では [追加] の行で定義した要件だけ"""
        if not self.is_change_doc:
            return {i for i in self.unique_ids if _get_category(i) in TESTED_CATEGORIES}
        targets = set()
        for line in self.content_lines:
            if '[追加]' not in line or '[削除]' in line:
                continue
            stripped = line.strip()
            if not stripped.startswith('|'):
                continue
            cells = self._split_cells(stripped)
            own = self._extract_ids_from_text(cells[0]) if cells else []
            if own and _get_category(own[0]) in TESTED_CATEGORIES:
                targets.add(own[0])
        return targets

    def check_scenario_coverage(self):
        """RQ-FT・RQ-UI・RQ-EX が、いずれかの RQ-TS の「検証する要件ID」に現れるか確認する"""
        targets = self._tested_targets()
        if not targets:
            return
        covered = set()
        for ids in self.ts_verifies.values():
            covered |= ids
        missing = targets - covered
        if not missing:
            return
        hint = ("第 7 章の表に「検証する要件ID」列が見つかりません。各シナリオ（RQ-TS）の行に、確かめる要件 ID を書く列を足してください\n"
                if not self.has_verify_column else "")
        self.issues.append(
            f"✗ 受け入れテスト欠落: 以下の要件は、どのテスト用利用シナリオ（RQ-TS）の「検証する要件ID」にも現れません ({len(missing)} 件):\n"
            + hint
            + "".join(f"  - {i}\n" for i in sorted(missing))
        )

    def check_spec_review(self):
        """確認を求める前の変更要件定義書で、元の要件定義書の全体の見直しが終わっているかを確かめる（spec-review.md の 1 と 2）"""
        script = Path(os.path.abspath(__file__)).parent / 'spec_review.py'
        folder = Path(os.path.abspath(str(self.rq_file))).parent
        if (self.rq_file.name == CHANGE_FILE and self.confirmation_state == "節なし"
                and "重さ" in self.decided_header):
            self.issues.append("✗ 「確認の記録」の節が無い: 文書の末尾に、未チェックの節を書く（requirements-chapters.md の「確認の記録」）")
            return
        root = folder.parent.parent  # <プロジェクト>/.history/<変更>/change_requirements.md
        docs = [root / 'docs' / name for name in ('requirements.md', 'detail_design.md')]
        if (self.rq_file.name != CHANGE_FILE or self.confirmation_state != "未チェック"
                or not script.exists() or not all(p.exists() for p in docs)):
            return
        change = os.path.relpath(str(folder), str(root))
        command = lambda name: " ".join(shlex.quote(w) for w in ("python3", shown_path(script), name, change))
        if not (folder / 'review' / 'level.md').exists():
            self.issues.append(
                "✗ 元の要件定義書の見直しが終わっていない: 見直しは変更要件定義書の作成に含まれる。進めてよいかをユーザーに尋ねず、この応答の中で続けて行う（spec-review.md の 1 と 2）\n"
                f"   1) {command('near')} を実行し、足す行ごとの判断を {change}/review/near_decided.md に書く\n"
                f"   2) {command('parts')} を実行し、書き出された 1 つ分の判断を {change}/review/level.md に書く。「全…個の判断がそろった」と出るまで繰り返す\n"
                f"   3) {command('same')} を実行し、書き出された組の判断を {change}/review/same_decided.md に書く。「…組の判断がそろった」と出るまで繰り返す\n"
                "   4) このチェックを実行し直す")
            return
        run = lambda name: subprocess.run([sys.executable, str(script), name, change], cwd=str(root),
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8',
                                          env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        for name in ('near-check', 'check'):
            done = run(name)
            if done.returncode:
                self.issues.append(f"✗ 元の要件定義書の見直しに直すものがある（{command(name)}）\n{done.stdout.strip()}")
        if not self.issues:
            self.moved_items = run('shown').stdout.strip()

    def print_moved_items(self):
        """見直しに合格したとき、確認を求める応答に出す「設計へ移したもの」を出す"""
        if self.moved_items:
            begin = OFFERED_ITEMS_BEGIN if self.moved_items.startswith("元の文書の直しの案") else MOVED_ITEMS_BEGIN
            print(f"\n{begin}\n{self.moved_items}\n{MOVED_ITEMS_END}")

    def run(self) -> bool:
        """全チェックを実行する"""
        print("RQ Integrity Checker\n" + "=" * 50)
        print(f"文書のリンク: {file_link(self.rq_file)}")

        if not self.parse():
            return False

        total = len(self.unique_ids)
        by_cat = {cat: len(ids) for cat, ids in self.ids_by_category.items()}
        if self.is_bug_report:
            print("文書種別: 不具合の記録（「不具合の記録」の見出しを検出）。既存の要件を引用するだけなので、RQ-BZ・1-2 の節・受け入れテストの網羅は求めない")
        elif self.is_change_doc:
            print("文書種別: 変更要件定義書（ファイル名か [追加] / [削除] の区分で判定）。RQ-BZ の存在確認は省く")
        print(f"検出: RQ-* ID 総数: {total}")
        for cat in sorted(VALID_CATEGORIES):
            count = by_cat.get(cat, 0)
            if count:
                print(f"  - RQ-{cat}-*: {count}件")
        print()

        self.check_format()
        if self.is_bug_report:
            self.check_bug_report()
        self.check_decided_items_section()
        self.check_confirmation_record()
        self.check_decided_items_approval()
        self.check_decided_items_weight()
        self.check_decided_items_moved()
        self.check_environment_extensions()
        self.check_screen_images()
        self.check_required_categories()
        self.check_bk_mapping()
        self.check_undefined_verify_refs()
        self.check_scenario_coverage()
        if not self.issues:
            self.check_spec_review()

        return True

    def report(self) -> int:
        """チェック結果をレポートし、問題件数を返す"""
        print("結果レポート")
        print("-" * 50)

        if not self.issues:
            all_bk = self.ids_by_category.get('BK', set())
            all_non_bk = {i for i in self.unique_ids if not _is_context_id(i)}
            print("✓ 全てのチェックに合格しました")
            print(f"  - RQ-* 総数: {len(self.unique_ids)}")
            print(f"  - RQ-BK-*: {len(all_bk)}件")
            print(f"  - 非BK/BZ要件: {len(all_non_bk)}件")
            print(f"  - BKマッピング欠落: 0件")
            print(f"  - 孤立BK: 0件")
            print(f"  - フォーマット違反: 0件")
            print(f"  - 受け入れテスト欠落: 0件（シナリオ {len(self.ts_verifies)} 本）")
            self.print_warnings()
            self.print_shown_decided_items()
            self.print_moved_items()
            self.print_review_prompts()
            return 0
        else:
            print(f"✗ {len(self.issues)} 件の問題が検出されました:\n")
            for i, issue in enumerate(self.issues, 1):
                print(f"{i}. {issue}")
            return len(self.issues)


def main():
    if len(sys.argv) < 2:
        print("使用方法: python3 rq_integrity_checker.py <requirements.md>")
        sys.exit(1)

    rq_file = Path(sys.argv[1])
    checker = RQIntegrityChecker(rq_file)
    rest = sys.argv[2:]
    if '--base' in rest and rest.index('--base') + 1 < len(rest):
        checker.base_file = Path(rest[rest.index('--base') + 1])
    checker.require_confirmed = '--require-confirmed' in rest
    checker.reverse = '--reverse' in rest
    if '--review-prompts' in rest and rest.index('--review-prompts') + 1 < len(rest):
        checker.review_prompts_file = Path(rest[rest.index('--review-prompts') + 1])

    if not checker.run():
        for issue in checker.issues:
            print(issue)
        print("\nチェックに失敗しました")
        sys.exit(1)

    issue_count = checker.report()
    if issue_count > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
