---
name: isdd-reverse-engineering
description: >
  既存のコードベースから要件定義書と詳細設計書を逆引きで書き起こし、インタビューで補って正本
  （docs/requirements.md・docs/detail_design.md）を確定し、設計 ID とコードの対応表（docs/trace_map.md）を作る。既存コードは変更しない。
  「既存コードから要件定義書を作りたい」「既存 PJ を isdd 化したい」「コードから設計書を逆引きして」「既存システムの仕様を整理したい」
  といった、コードはあるが isdd の文書が無いプロジェクトへの初回導入で使う。導入後の新しい要求は isdd-spec（変更フロー）が扱う。
license: MIT
compatibility: Requires Python 3.9 or later (standard library only; tested on 3.9 to 3.15) and bash
metadata:
  version: "v2.10.0"
---

# isdd-reverse-engineering — 既存プロジェクト仕様駆動化スキル

既存コードを解析して設計書と要件定義書を書き起こし、インタビューで不足を補って正本を確定し、対応表を作る。完了するとプロジェクトは「isdd で運用している」状態になる。

## このスキルのファイル

参照ファイルはこのスキルの `references/`、チェッカーは `scripts/` にある。下のコマンドは `.agents/skills/` に入れた場合のパスで書いている。別の場所（`.claude/skills/`、`.github/skills/`、ホーム配下など）に入れた場合は、この SKILL.md があるディレクトリに読み替える。

| ファイル | 使う場面 |
|---|---|
| `references/subagent-delegation.md` | ステップ 1 のコード解析を委譲するとき |
| `references/hearing-rules.md` | ステップ 4 のインタビュー（読み手に合わせた説明を含む） |
| `references/requirements-hearing.md` | 要件定義書を書くときに決めること（聞かずに決めてよいこと、形態ごとの確認項目） |
| `references/extension-rules.md` | 追加スキル（`isdd-ext-*`）と設定値を使うとき |
| `references/requirements-chapters.md` | 要件定義書の章立て |
| `references/design-chapters.md` | 詳細設計書の章立て |
| `references/design-completeness.md` | 設計書の網羅性チェック |
| `references/id-definitions.md` | 要件 ID・設計 ID の採番 |
| `references/trace-map-rules.md` | 対応表の書式と粒度 |
| `references/document-rules.md` | 文書の書き方と、作成後のレビュー |
| `scripts/rq_integrity_checker.py` | 要件 ID の整合チェック |
| `scripts/rq_ds_link_checker.py` | 要件 ID と設計 ID の対応チェック |
| `scripts/isdd_ext_list.py` | 追加スキル（`isdd-ext-*`）を探して一覧にする |
| `scripts/isdd_settings.py` | 設定値を決めて、値と出どころを出す |
| `scripts/tree_sitter_probe.py` | 言語の tree-sitter のパッケージが対応表チェックで使えるかを、入れる前に確かめる |

## 守ること

- 既存コードは変更しない（ロジックもコメントも）。このスキルの目的は現状を文書にすることで、コードを変えると文書の根拠が動くため。
- 仕様とコードの対応は、コードではなく対応表 `docs/trace_map.md` に書く。
- 作業中の逆引き結果は `docs/proposals.md` にまとめ、インタビューと採番が終わったら、このスキルの中で正本を確定する。`isdd-build` の実装後レビューは実装が原因の差分を扱う段階なので、初回の正本確定には使わない。
- インタビューで分からない点が残る限り質問を続け、全ステップが終わるまで終了しない。

## 実施フロー

```mermaid
graph TD
    A[コード解析] --> S[isdd-setup（値なしで道具を置く）]
    S --> B[設計書の逆引き提案（ID 未採番）]
    B --> C[要件定義書の逆引き提案]
    C --> D[インタビューで補う]
    D --> E[要件定義書・設計書の提案を直す]
    E --> F[設計 ID の採番]
    F --> F2[正本の確定]
    F2 --> F3[要件・設計のチェッカー実行]
    F3 --> G0[isdd-setup（設計書の値を入れる）]
    G0 --> G[対応表の作成]
    G --> G2[対応表チェック]
    G2 --> H[セルフレビューと報告]
```

## 開始の確認

ほかの作業より先に、追加スキルと設定値を確かめる。2 つのスクリプトの出力は、最初の応答の先頭に見出し `### 追加スキルと設定値` を置き、その下にコードブロックで要約せずに貼る。

```bash
python3 .agents/skills/isdd-reverse-engineering/scripts/isdd_ext_list.py
python3 .agents/skills/isdd-reverse-engineering/scripts/isdd_settings.py
```

見つかったら、一覧の `SKILL.md` を読み、`references/extension-rules.md` に従う。逆引きでは次のように使う。

- 環境情報の「技術制約」は、要件定義書の「1-1. 技術制約」に出どころ（追加スキルの名前と版）つきで書く。追加スキルに書いてある環境変数名・設定名・コマンド名（`` ` `` で囲んである語）は、省いたり「環境変数で指定する」のように言い換えたりせず、そのままの名前で写す（設計と実装は要件定義書だけを読むので、名前が消えると設定できなくなるため）。コードから読み取った事実と食い違えば、コードの事実を書き、食い違いを報告する。
- 連携先の知識は、ステップ 1 で見つけた外部システム連携と照らし合わせる（同じ連携先なら、追加スキルの節をコードの読み取りの確かめに使う）。追加スキルに書いてある項目は、ステップ 4 で聞き直さない。
- 作業の決まり（workflow）を使うときは、ステップ 1 の前に「作業を始めるときにすること」（issue とブランチ）を行い、ステップ 7 の対応表チェックが合格したあとに、「確認を受けたときにすること」に従って文書をまとめてコミットする（ステップ 6 ではコミットしない。下の「検査の道具を置く」で置く pre-commit は、ソースディレクトリの一覧と対応表が揃うまでコミットを止めるため）。既存コードは変えないので、コードのコミットは無い。そのコミットのあと、最終報告の前に「実装後レビューのあとにすること」を行う（`docs/active_issue` を消してその削除をコミットし、push し、設定値 `pr.create` が `yes` ならプルリクエストを作る）。逆引きは実装後レビューを通らずに終わり、ここで行わないと `docs/active_issue` が残ったままマージされるため。
- `isdd_settings.py` がエラーを出したら、エラーの文を報告して止まる。「未設定（必須）」の行があれば、ステップ 1 の結果を示す応答で聞き、答えを `isdd_settings.py --set` で書く（`references/extension-rules.md` の「未設定の必須の設定値」）。
- 設定値 `reader` が `非IT技術者` なら、ステップ 4 のインタビューと報告に `references/hearing-rules.md` の「読み手に合わせた説明」を当てる。
- 設定値 `model.analysis` が `本体と同じ` 以外なら、同じ応答の貼った出力の下に、サブエージェントを起動できるか、起動するときにモデルを渡せるか、その等級で渡すモデルを書く（`references/subagent-delegation.md` の「モデルの指定」）。コードが小さく任せないときも書く（以後の作業で任せるときの見通しをユーザーが確かめるため）。

## ステップ 1: コード解析

既存コードベースを読み、次をまとめる。

- ディレクトリ構成とファイルの役割
- 使用言語・フレームワーク・ライブラリ
- クラス・関数・モジュールの一覧と依存関係
- データモデル・スキーマ（DB スキーマ、データクラスなど）
- 外部システム連携の有無と内容
- バッチ・ジョブ・イベント処理の有無

コードベースが大きい場合は `references/subagent-delegation.md` に従って委譲し、`model.analysis` の等級のモデルで起動する。指示文の例:

> 対象ディレクトリ [パス] のコードを読み、ディレクトリ構成とファイルの役割、使用言語・フレームワーク・ライブラリ、クラス・関数・モジュールの一覧と依存関係、データモデル、外部システム連携、バッチ・ジョブ・イベント処理を Markdown でまとめて返す。コードは変更しない。

まとめた構造をユーザーに示し、誤りや追加の指摘を反映する。同じ応答で、実行環境に応答終了時のフックの機能があり、自分のフックの設定に `scripts/isdd/check.sh` を呼ぶものがまだ無ければ、作るかを問いに入れる（エージェントの設定を変えるので、本人の同意が要るため）。案は「作る（推奨）」「作らない」「その他」で、影響に「作ると、応答の終わりごとに検査が動き、対応表とコードのずれをエージェントが自分で直す」と書く。答えが無いまま次の依頼が来たら、作らずに聞き直さない（同意が無いため。最終報告に「まだ答えをもらっていない」と書く）。

## 検査の道具を置く

ステップ 1 の結果にユーザーが答えたあと、ステップ 2 の前に次を bash で確かめる（最初の応答には入れない。最初の応答の作業を増やすと、開始の確認で読んだ追加スキルの扱いが抜けやすいため）。

```bash
ls scripts/isdd/check.sh scripts/isdd/trace_map_checker.py
cat scripts/isdd/VERSION
```

ファイルが無いか、`cat scripts/isdd/VERSION` の出力がこの SKILL.md の先頭（frontmatter）の `metadata.version` と違えば、`isdd-setup` を値なしで実行する（道具だけを置き、値はステップ 7 で入れる。古いチェッカーで対応表を作ると、規則の変更を見落とすため）。比べた結果は最終報告に書く。

## ステップ 2: 設計書の逆引き提案

解析結果から、詳細設計の逆引き提案を `docs/proposals.md` に書く。

- 章立ては `references/design-chapters.md` に従い、コードから読み取れる範囲ですべての章を埋める。
- 読み取れない・判断できない箇所は「要インタビュー」と書く。
- 設計 ID はまだ付けない。要件が確定した後のステップ 6 で採番する（要件が確定しないと、要件と設計の対応表を書けないため）。

## ステップ 3: 要件定義書の逆引き提案

設計の提案から、要件の逆引き提案を `docs/proposals.md` に追記する。

- 章立ては `references/requirements-chapters.md` に従う。CRUD テーブルも書く。
- 設計から読み取れる業務機能・データ・非機能要件を書く。
- 業務上の背景（なぜその機能が要るか）がコードから読み取れない場合は「要インタビュー」と書く。
- 業務の問題（2-1）の KPI のギャップと見込み経営効果（2-3）は、インタビューで聞いても分からなければ「不明（理由）」と書き、数値を作らない（後で本当の数値と区別できなくなるため）。業務課題（`RQ-BK-*`）は「現状の機能を維持する」のような形でも必ず書く（要件を結びつける先が要るため）。
- `references/id-definitions.md` に従って要件 ID を採番する。
- 第 7 章のテスト用利用シナリオは、既存の E2E テストがあればそれを手掛かりに書く（「検証する要件ID」列の決まりは `references/requirements-chapters.md` の第 7 章にあり、`rq_integrity_checker.py` が確かめる）。

## ステップ 4: インタビューで補う

「要インタビュー」とした箇所を確認する。どの問いにも、最初に出すときから案・内容・影響の表を付け、推奨を先頭の案にして「（推奨）」と付け、最後の案は「その他」にする。依存のある問いは 1 問ずつ、独立した問いは番号を付けて 1 回の応答にまとめる（`references/hearing-rules.md` の「質問の出し方」。依存のある問いの例: 機能の背景が分からないと状態遷移の意味を聞けない）。案には、コードから読み取った内容を使う。主に確認すること:

- 各機能の業務上の背景と、解決している課題
- 状態遷移の業務上の意味
- エラー処理の業務上の判断基準
- 外部システム連携の目的と仕様
- データ保持期間と運用の方針
- 非機能要件（性能目標値、同時接続数など）
- 既存コードの言語を対応表チェックが定義まで読めないとき（シェル、Lua、Elixir など。`references/trace-map-rules.md`「言語ごとの確認の深さ」の表）は、先に `python3 .agents/skills/isdd-reverse-engineering/scripts/tree_sitter_probe.py <その言語の tree-sitter のパッケージ名>` を実行する（選んでも使えない案を承認させないため）。「使える」なら、出力の名前・版・配布元の URL を書いて、対応表チェックに tree-sitter を使うかを次の表で聞く。「使えない」なら問いを出さず、使わないと決めたことと理由を伝える。確かめられなければ「未確認」と書いて次の表で聞く。決まった内容（使う・使わない）は、ステップ 7 で `scripts/isdd/tree_sitter.json` に書く

  | 案 | 内容 | 影響 |
  |---|---|---|
  | A（推奨） | tree-sitter を使う | その言語の tree-sitter のパッケージ（名前・版・配布元の URL）と Python 3.10 以上を開発環境に入れる。対応表に無いクラスと関数を検査できる |
  | B | 使わない | 入れるものは無い。対応表に無いクラスと関数を検査できない（名前がファイルの中にあるかだけを確かめる） |

## ステップ 5: 提案を直す

インタビューで得た情報を `docs/proposals.md` に反映し、修正内容をユーザーに説明する。そのうえで次を確認する。

- 要件: すべての要件に `RQ-*` があり、`RQ-BK` 以外の要件に対応する `RQ-BK-*` があるか。業務エンティティと CRUD テーブルが揃っているか。
- 設計: `references/design-completeness.md` の項目を満たしているか。

## ステップ 6: 設計 ID の採番と正本の確定

確定した要件をもとに、設計提案の各設計要素に `references/id-definitions.md` に従って設計 ID（`DS-[種類]-[要素名]`）を付け、対応する要件 ID を設計書の「要件と設計の対応表」の章に書く。

ソースファイルにも `DS-MD-*` を付ける（対応表はファイル単位の行を `DS-MD-*` で持つので、省くと対応表を作れないため）。

採番が終わったら正本を確定する。

1. `docs/proposals.md` の要件提案を `docs/requirements.md` に、設計提案を `docs/detail_design.md` に書き出す。「要インタビュー」の印は解消済みなので残さない。
2. 詳細設計書の第 1 章（技術選定）には、既存コードの言語・フレームワーク・DB・実行形態をそのまま記録する。既存資産との整合が最優先の判断軸なので、インターネット調査と選び直しは行わない。
3. `docs/proposals.md` を削除する。
4. 次を bash で実行し、両方が合格するまで正本を直す。実行ログは応答に載せる。

   ```bash
   python3 .agents/skills/isdd-reverse-engineering/scripts/rq_integrity_checker.py docs/requirements.md --reverse
   python3 .agents/skills/isdd-reverse-engineering/scripts/rq_ds_link_checker.py docs/requirements.md docs/detail_design.md
   ```

## ステップ 7: 対応表の作成

`python3 scripts/isdd/isdd_targets.py show` を bash で実行する。「ソースディレクトリの一覧が空」のエラーが出たら、先に `isdd-setup` を実行する。そのとき、確定した詳細設計書から読み取ったソースディレクトリ（ステップ 1 で調べた範囲）・実行形態・認証の有無・外部連携の有無・対応表の粒度・第 7 章の依存の規則を渡す。ステップ 1 でフックを作ると答えをもらっていたら、ここで isdd-setup の SKILL.md の手順 5 で作る（対応表ができる前に作ると、応答のたびに対応表が無いことを指摘されるため）。

確定した設計 ID と既存コードのファイル・クラス・公開関数の対応を `docs/trace_map.md` に書く。

- 書式と粒度は `references/trace-map-rules.md` に従う。
- 対応がわからない要素はユーザーに確認する。

対応表ができたら次を bash で実行し、エラーも警告も 0 件になるまで対応表か設計書を直す。

```bash
bash scripts/isdd/check.sh --strict
```

エラーと警告の意味は `references/trace-map-rules.md` と、チェッカーが出す「直し方」にある。既存コードに依存の規則への違反があれば、コードは変えず、第 7 章の依存の規則を現状に合わせて直す（このスキルは現状を文書にするため）。

## 保存先

| 成果物 | 保存先 |
|---|---|
| 要件・設計の逆引き提案（作業中だけ。正本の確定後に削除） | `docs/proposals.md` |
| 要件定義書（正本） | `docs/requirements.md` |
| 詳細設計書（正本） | `docs/detail_design.md` |
| 設計 ID とコードの対応表 | `docs/trace_map.md` |

文書の書き方は `references/document-rules.md` に従う。

## セルフレビュー

`references/document-rules.md` のレビュー項目に加えて、次を確認してユーザーに報告する。

1. 要件定義書と設計書が章立てに沿っているか（CRUD テーブルを含む）
2. 既存コードが変更されていないか（コメントも足していないか）

## 完了条件

- `docs/requirements.md` と `docs/detail_design.md` があり、`docs/proposals.md` が無い
- `rq_integrity_checker.py` と `rq_ds_link_checker.py` が問題 0 件で、実行ログを応答に載せた
- `docs/trace_map.md` があり、`bash scripts/isdd/check.sh --strict` がエラー 0 件・警告 0 件
- `scripts/isdd/VERSION` と `metadata.version` を比べた結果を報告した

## 次のステップ

完了を報告するときに、次を案内する。正本と対応表が揃ったので、プロジェクトは「isdd で運用している」状態になった。報告では、`docs/requirements.md`・`docs/detail_design.md`・`docs/trace_map.md` を、ユーザーが押して開けるように `[docs/requirements.md](/絶対パス/docs/requirements.md)` の形の Markdown のリンクで示す（絶対パスは `pwd` の出力につなげ、空白は `%20` にする）。

- 要件定義書を点検して確認する場合: 報告に `### 点検のプロンプト` の見出しを置き、ステップ 6 の `rq_integrity_checker.py` の出力の「点検のプロンプト」の行の次から「点検のプロンプトはここまで」の前までを、省略も言い換えもせずに写す（ユーザーが新しいセッションに貼る文）。点検が済んだら末尾の「確認の記録」にチェックを入れるよう案内する。ユーザーがチェックを入れたと答えたら、`rq_integrity_checker.py docs/requirements.md --require-confirmed` を実行し、出力の直し方に従う
- 既存コードに機能を追加・変更したい場合: `isdd-spec` で始める（要件定義書があるので変更フローになる）
- 既存コードの仕様化だけが目的の場合: ここで完了。以後コードを変えたら `isdd-build` の実装後レビューで整合を確かめる

正本の確定（ステップ 6）と対応表の作成（ステップ 7）の区切りでは、新しいセッションに切り替えて成果物から再開することを勧める。長いセッションでは初期の制約を忘れやすいため。再開に要るものは `docs/requirements.md`・`docs/detail_design.md`（と `docs/proposals.md` が残っていればそれ）だけで、途中の会話は要らない。
