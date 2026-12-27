# 対話駆動仕様開発 - 要件・設計・ソースをIDで一貫追跡する

isdd（Interview-driven Spec-driven Development）はインタビュー駆動で仕様を確定して、要件・設計・ソースをIDで一貫追跡しながら、開発を進める手法です。
要件定義書と詳細設計書は ID を持ち、ソースコードには ID を書かず、設計 ID とコードの対応は対応表 `docs/trace_map.md` で管理します。

スキル群は `skills/` に格納し、`gh skill publish` で GitHub に公開・`gh skill install` で導入する形式で管理します。

初めて使う人は、[利用マニュアル（docs/manual.md）](docs/manual.md) を先に読んでください。準備、依頼のしかた、質問への答え方、2 回の確認、最終報告の読み方を、プログラムを書かない業務の担当者にも分かる言葉と図で順に説明しています。この README は、仕組みと、isdd を開発・公開する人のための情報をまとめたものです。

## 背景と目的

isdd は、文脈を持たない次の作業者（別のセッション、別の人、スキルを持たないエージェント）に向けて、要件・設計・対応表・依存の規則・受け入れテストを「守るべき契約」として残し、チェッカーでその契約を強制する開発方式です。

isdd は特定のエージェントに依存しません（強い要件）。`AGENTS.md`・`CLAUDE.md` などのエージェントの指示ファイルを読み書きせず、特定のエージェントのツール名・設定ファイル・機能を前提にしません。契約を守らせるのは、リポジトリに入るチェッカー（エラーと警告ごとに直し方を出す）と git のフック、それにエージェント自身が自分の環境に合わせて作る応答終了時のフックです。

1 回のセッションで仕様どおりに作ることはモデルに任せます。isdd が担うのは次の 4 つです。

1. 要件を業務課題から絞ること（業務課題に結びつかない要件を残さない）
2. 変更を重ねても正本と実装がずれないこと（正本は実装済みの仕様だけを持ち、変更は実装後に反映する）
3. 作りすぎを見つけること（要件に結びつかない公開関数・画面・設定項目を実装後レビューで数える）
4. エージェントに機械的な完了条件を与えること（対応表チェック、依存チェック、受け入れ判定が全部通ること）

要件と設計を先に確定し、実装では設計 ID とコードの対応表（`docs/trace_map.md`）で対応を残します。対応表と依存の規則はチェッカーで機械的に検証し、スキルが起動していない時も git の pre-commit とエージェントのフックで同じチェックが走ります。中身が要件どおりかは、受け入れテスト（要件定義書のシナリオ → 設計書の E2E シナリオ → テスト関数 → JUnit XML の結果）で確かめます。実装後は逆引き整合チェックを必須化し、要件・設計・対応表へ差分を還流して整合状態を保ちます。
言語・フレームワーク・DB に既定値は持たず、要件定義で集めた技術制約と要件を根拠に、設計の段階（isdd-spec）が公式情報を調べたうえで候補を比較してユーザー承認を取ります。

### isdd が向く案件・向かない案件

| 向く | 向かない |
|---|---|
| 寿命が長く、変更を重ねる | 使い捨て、1 セッションで終わる小物 |
| 複数の人やエージェントが触る（文脈が切れる） | 1 人が 1 セッションで作り切る |
| 要件を業務の言葉で絞りたい（ヒアリングに価値がある） | 要件が既に完全な形で与えられている |
| 変更のたびに「何が実装済みか」を機械で確かめたい | 1〜2 ファイルの修正だけ（仕様の手順に利点が無い。[Uvik の計測](https://uvik.net/blog/spec-driven-development-benchmark/)でも小さな修正では差が出ていない） |

### 確認は 2 回、あとは自動で進む

ユーザーが止まって確認するのは 2 回です。1 回目は、要件定義書を開いて読み、末尾の「確認の記録」にチェックを入れます。2 回目は、設計の判断（技術選定、E2E の実行手段、連携ライブラリの採否、モック方式）を案から選びます。設計書は読まなくて構いません。2 回目の承認のあとは、設計、tasks.md、実装、実装後レビューまで止まらずに進みます。途中で止まるのは、要件の除外、設計に無い設計要素、要件に結びつかない実装（未マッピング）のように、ユーザーの判断が要ることが出たときだけです。

長い会話では初期の制約を忘れやすいので、承認のあとの各段階は、サブエージェント（空の文脈で始まる別のエージェント）に文書のパスだけを渡して実行させます。セッションを手で切り替える必要はありません。サブエージェントが無い実行環境では、同じセッションで続けて実行します。各スキルは途中からの再開にも対応していて、再開に要るものは正本（`docs/requirements.md`・`docs/detail_design.md`・`docs/trace_map.md`）とコード、`.history/[日付]-[タスク名]/` の `design_decisions.md`・`tasks.md`、変更フローなら `docs/active_change` が指す変更文書だけです。

## かんたんな使い方

### 全スキルの最新版を導入する

最初の導入は対話モードで実行し、スキル選択画面で `(all skills)` を選ぶ。

```bash
gh skill install notfolder/isdd
```

`@vX.Y.Z` を付けずにインストールすると、公開されている最新リリースが導入される。

### 要件定義の起動方法

導入後は、エージェントの入力で次のように開始する。

```text
/isdd-spec [XXXアプリを作りたい]
```

---

## 開発フロー全体像

### フロー運用原則

- スキルは 7 本。仕様（要件と設計）を作る `isdd-spec`、実装と実装後レビューを行う `isdd-build`、既存コードを isdd 化する `isdd-reverse-engineering` の 3 本と、導入の道具の `isdd-setup`、手順を持つ追加スキル（`isdd-ext-*`）を作る `isdd-extension`、組織とプロジェクトの設定値を作る `isdd-settings`、動いているシステムを要件と設計に照らして調べる `isdd-operations` がある。
- `isdd-spec` は、業務課題 → 外部連携（ある場合）→ 要件の順に進め、要件定義書の確認、設計の判断の承認の順に 2 回止まる。承認のあとは、設計 → tasks.md → `isdd-build` の実装と実装後レビューまで、ユーザーの確認を挟まずに進める。設計中に見つかった要件の不足は、ユーザーに聞いて要件の文書を直してから設計に伝える。
- 既存ソースコードの有無は、ユーザーに聞かずにエージェントが調べる。外部連携の有無は、業務の問題の問いと同じ応答で聞く。
- 質問は、依存のある問いを 1 問ずつ、独立した問いを番号付きでまとめて出す。章や話題が違っても、依存が無ければ応答を分けない。外部連携のヒアリングは連携先ごとに 1 回にまとめる。
- 正本（`docs/requirements.md`・`docs/detail_design.md`）は実装済みの仕様だけを持つ。変更フローでは `isdd-spec` が `.history/[日付]-[タスク名]/` に変更要件定義書と変更設計書を作って `docs/active_change` に登録し、正本は書き換えない。実装中は、対応表チェックと `isdd-build` が変更設計書を正本に重ねて読む。
- 正本の更新は、実装の後に `isdd-build` の実装後レビューだけが行う。変更の反映と、実装中に見つかった差分（`docs/proposals.md`）の取り込みをまとめて行い、終わったら `docs/active_change` と `docs/proposals.md` を消す。
- 既存プロジェクトの初回 isdd 化は `isdd-reverse-engineering` が正本と対応表まで確定する。以後の新しい要求は `isdd-spec`（変更フロー）で扱う。

### 開発フロー

```mermaid
graph TD
    G[isdd-spec 開始の判定\n新規 / 変更 / 既存コードあり]
    REV[isdd-reverse-engineering\n既存プロジェクトの仕様化]
    S1[業務の問題と業務課題]
    S2[外部連携のヒアリング 1 回\n接続テストと調査]
    S3[要件\n新規: docs/requirements.md\n変更: change_requirements.md]
    OK1{要件定義書の確認\n続けて 設計の判断の承認}
    S4[設計\n新規: docs/detail_design.md\n変更: change_detail_design.md と docs/active_change]
    B1[isdd-build 実装\n対応表の作成とチェック]
    B2[isdd-build 実装後レビュー\n変更の正本への反映・未マッピングの解消]
    OK2[最終報告\n未マッピングがあるときだけユーザーに聞く]

    G -->|既存コードあり かつ isdd 未導入| REV
    REV --> G
    G --> S1
    S1 -->|外部連携あり| S2
    S1 -->|外部連携なし| S3
    S2 --> S3
    S3 --> OK1
    OK1 --> S4
    S4 --> B1
    B1 --> B2
    B2 --> OK2
    OK2 --> END[完了\n次の要求は isdd-spec の変更フローへ]
```

### 既存プロジェクト適用フロー

```mermaid
graph TD
    A[コード構造解析]
    B[詳細設計の逆引き提案生成]
    C[要件定義の逆引き提案生成]
    D[インタビュー補完]
    E[ID採番と正本確定\ndocs/requirements.md・docs/detail_design.md]
    E2[isdd-setup（未導入時）]
    F[対応表 docs/trace_map.md の作成]
    G[対応表チェック（check.sh --strict）]
    H[自己検証と報告]

    A --> B --> C --> D --> E --> E2 --> F --> G --> H
```

---

## スキル一覧

| スキル名 | 役割 | 主な成果物 |
|---|---|---|
| isdd-spec | インタビューで要件と設計を作る。新規は正本を、変更は変更要件定義書・変更設計書を作り、外部連携は実接続で確かめて要件と突き合わせる | docs/requirements.md・docs/detail_design.md（新規）、.history/[日付]-[タスク名]/change_requirements.md・change_detail_design.md・tasks.md、docs/active_change（変更）、external/[システム名]/docs/research.md・alignment_report.md・.env.example |
| isdd-build | 設計どおりに実装して対応表を作り、実装後レビューで変更を正本へ反映し、要件・設計・対応表・コードの整合を確かめる | 実装ソース（外部連携ライブラリ・モック・E2E を含む）、docs/trace_map.md、正本（更新後）、未マッピング一覧 |
| isdd-reverse-engineering | 既存コードから要件・設計を逆引きし、インタビューで補完して正本と対応表を確定する（初回 isdd 化） | docs/requirements.md、docs/detail_design.md、docs/trace_map.md |
| isdd-setup | 対応表チェックと依存チェック（チェッカー複製・check.sh・pre-commit・実装完了チェックのプロファイル・依存の規則の書き写し・エージェント自身のフック）をプロジェクトに導入する。指示ファイル（AGENTS.md・CLAUDE.md）には書かず、以前の版が追記した規則を消す | scripts/isdd/（check.sh、completeness.json、dependencies.json を含む）、git のフック（通常は .git/hooks/ の pre-commit・pre-merge-commit・pre-push） |
| isdd-extension | 手順を持つ追加スキル（`isdd-ext-*`。環境情報・連携先の知識・作業の決まり）を作る・更新する。連携先の知識は、プロジェクトの調査レポート（`external/[システム名]/docs/research.md`）から起こすか聞き取りで作り、環境情報と作業の決まりは聞き取りで作る。宣言と見出し、設定名の形、接続情報の値や組織に固有の値の混入を `isdd_ext_check.py` で確かめる | [置き場所]/isdd-ext-[名前]/SKILL.md |
| isdd-settings | 組織の設定スキル（`isdd-ext-[組織名]-settings`。全社の下に部を作れる）を聞き取りで作り、プロジェクトの設定ファイルで値を変える。値は決められた設定名にだけ入れ、上の段で固定した値は変えない | [置き場所]/isdd-ext-[組織名]-settings/SKILL.md、docs/isdd_settings.md |
| isdd-operations（ベータ版） | 動いているシステムについての依頼（障害とエラーの調査、定期の点検と予兆の点検、リリースの前後の確かめ、本番のデータや権限の依頼）を、要件定義書・設計書・対応表に照らして調べ、証拠の付いた仮説と渡し先を報告する。調査は、利用者が `scripts/isdd/ops_targets.json` に登録したサーバーと DB を、読むだけのスクリプト（`ops_collect.py`・`ops_db.py`）で行う。表の中身を読む SQL は、利用者が承認したものだけを実行する。コード・要件・設計は直さない。検証環境と本番環境は変えず、変更が要るときは、人が実行する手順書（Excel）を `ops_runbook.py` で作る | .history/[YYYYMMDD]-ops-[概要]/report.md・evidence/・runbook.json・runbook-*.xlsx |

`isdd-operations` はベータ版です。質問、応答の見出し、ファイルの名前と形、設定値が版ごとに変わることがあります。実物の検証環境と本番環境での確かめは少なく、手順書を実物の Excel で開いたときの表示は、この版では開発者が確かめていません。準備（接続先の登録、DB の読むだけのアカウント）、ssh を禁じる設定で防げる範囲と防げない範囲、手順書の使い方は、利用マニュアル（`docs/manual.md`）の 7 章にあります。

---

## 委譲する調査（サブエージェントの役割）

次の調査は文脈が大きくなるため、サブエージェント機能のある実行環境では汎用のサブエージェントに委譲し、無い環境では本体がそのまま実施する。isdd はエージェント定義ファイルを同梱しない（環境ごとに書式が違うため）。各スキルの本文に、委譲するときに渡す指示を書いている。

| 役割名 | 主な利用スキル | 役割 |
|---|---|---|
| コード構造解析 | isdd-reverse-engineering | 既存コードの構造（構成、言語、クラス・関数、依存、データモデル、外部連携、バッチ）を読み取ってまとめる |
| 外部仕様とライブラリの調査 | isdd-spec | 外部システムの公式仕様を読み、連携ライブラリ候補をインターネットで調査して 7 項目で比較評価する |

---

## 共通リファレンスとスクリプト

全スキルで使う共通ルールとチェッカーの正本は `shared/` にあり、ビルドスクリプトで各スキルの `references/` と `scripts/` に複製して配る。

```mermaid
graph LR
    S[shared/references, shared/scripts<br>正本] -->|tools/build_skills.py<br>manifest.json の一覧どおりに複製| K[skills/各スキル/references, scripts]
    K -->|gh skill publish| G[GitHub Release]
    K -->|install.sh| A[このリポジトリの .agents/skills/]
    G -->|gh skill install| A2[各エージェントのスキル置き場]
```

- 各スキルは自分のディレクトリの中だけを参照する（Agent Skills の仕様どおり、参照はスキルのルートからの相対パス）。スキルを 1 つだけ入れても動き、`.agents/skills/` 以外の置き場でもパスの読み替えが要らない。
- どのスキルにどのファイルを複製するかは `shared/manifest.json` で決める。`skills/<スキル>/references/` と `scripts/` は手で編集しない。
- 複製はリポジトリに含める。`gh skill publish` はリポジトリの内容をそのまま公開し、`install.sh` も `skills/` をそのまま展開するので、複製をコミットしておけば両者の中身が一致する。
- `python3 tools/build_skills.py --check` が、複製が正本と一致するか、manifest に漏れが無いか、全スキルの `metadata.version` が揃っているかを確かめる。`install.sh`・`evals/run-all.sh` がこれを実行し、不一致なら止まる。

### shared/references/

| ファイル | 内容 | 複製先 |
|---|---|---|
| spec-requirements.md / spec-external.md / spec-design.md | isdd-spec の段階ごとの手順（要件、外部連携、設計） | spec |
| spec-bugfix.md | 不具合の依頼の切り分けと、要件を変えない直しの記録（`bug_report.md`） | spec |
| build-implement.md / build-review.md | isdd-build の段階ごとの手順（実装、実装後レビュー） | build |
| id-definitions.md | 要件 ID と設計 ID の定義（設計 ID は `DS-[種類]-[要素名]`） | spec・build・逆引き |
| document-rules.md | 仕様書・設計書の書き方と、作成後のレビュー | spec・build・逆引き |
| hearing-rules.md | 質問の出し方（問いのまとめ方、選択肢の表）と、読み手に合わせた説明 | spec・build・逆引き・extension・settings |
| requirements-hearing.md | 要件の聞き取りで決めること（聞かずに決めてよいこと、依頼文に無い決め事、用語の確定、形態ごとの確認項目、推奨以外の案が選ばれたときの記録） | spec・逆引き |
| requirements-chapters.md | 要件定義書の章構成 | spec・逆引き |
| design-chapters.md | 詳細設計書の章構成と技術選定の手順。要件との対応は第 11 章だけに書く | spec・逆引き |
| design-completeness.md | 設計網羅性のチェックリスト | spec・逆引き |
| design-tasks-rules.md | 実装タスク化のルール | spec |
| requirement-exclusion.md | 最小設計の意味、要件除外ゲート（設計書 11-1 に記録）、設計から要件へのフィードバック | spec |
| trace-map-rules.md | 設計 ID とコードの対応表（docs/trace_map.md）の書式・粒度・チェック規則 | spec・build・逆引き |
| external-credentials.md | 接続情報（.env）の扱いと接続テスト | spec |
| subagent-delegation.md | サブエージェントへの委譲のしかた（調査の委譲と、承認後の段階の実行） | spec・build・逆引き |
| extension-rules.md | 追加スキル（`isdd-ext-*`）の探し方・使い方と、設定値の決まり（設定名、値を探す順番、固定、組織の段） | spec・build・逆引き・extension・settings |
| extension-authoring.md | 追加スキルの書き方（宣言、種類ごとの見出し） | extension・settings |

### shared/scripts/

| スクリプト | 用途 | 複製先と実行のしかた |
| --- | --- | --- |
| rq_integrity_checker.py | 要件定義書の RQ-* 内部整合性を検証（BK マッピング・フォーマット） | spec・逆引き。各スキルの同梱版を実行する |
| rq_ds_link_checker.py | 要件 ID（RQ-*）と設計 ID（DS-*）の対応を、設計書の「要件と設計の対応表」の章だけから検証。問題があれば終了コード 1 | spec・build・逆引き。各スキルの同梱版を実行する |
| design_carryover_checker.py | 設計へ回す事項（`design_carryover.md`。要件の聞き取りでユーザーが答えた作り方）の「設計の場所」の空欄と、設計書に無い設計 ID を止める。ファイルだけを渡すと、件数とリンクの行を出す | spec・build。各スキルの同梱版を実行する |
| parallel_change_checker.py | 別のブランチで同時に進んだ変更との食い違いを調べる。`others` は、既定のブランチに入っていないほかの変更の一覧と、この変更との重なりを出す。`check` は、既定のブランチを取り込んだあと、正本へ反映する前に、先に入った変更が触れた ID の書き換え、正本に既にある ID の [追加]、正本に無い ID の [削除] と引用、取り込みでできた同じ行と同じ定義を止め、要件定義書で変わった行を一覧にする。git のブランチだけを読む | spec・build。各スキルの同梱版を実行する |
| trace_map_checker.py | 詳細設計書・対応表・コードの 3 者を突合し、壊れた参照（エラー）と未登録（警告）を検出。第 7 章の「実現する設計 ID」と 8-2 の E2E シナリオ（`DS-TS` → テスト関数）も確かめる。粒度は `function` / `class`。プログラム言語ではない製品のファイルは、第 7 章で決めた範囲をファイル単位で確かめる | isdd-setup がプロジェクトの `scripts/isdd/` に複製し、`check.sh` から実行する |
| dependency_checker.py | 設計書第 7 章の依存の規則（`scripts/isdd/dependencies.json`）に反する依存を検出（Python・TypeScript / JavaScript・Java・Kotlin・Scala・C#・Go・Rust・PHP・Dart・Swift・Ruby・C / C++。言語ごとの読み方は `trace-map-rules.md`）。判定できない依存は違反にせず警告にする。`--guard` は、進行中の変更の登録が無い規則の書き換えをコミット前に止める | 同上。`check.sh` が対応表チェックに続けて実行する |
| acceptance_checker.py | 受け入れ判定。E2E と、設計書 8-2 で単体・結合にしたテストの結果（JUnit XML、`e2e/results/`）を対応表の `DS-TS` 行と突き合わせ、要件定義書 第 7 章の「検証する要件ID」をたどって要件ごとの実装済み判定の表を出す。既定は警告だけ、`--strict` で不合格・未実行・要再実行を失敗扱い | 同上。`check.sh` が依存チェックに続けて実行する |
| source_scanner.py | ソースから関数・クラスの定義、名前空間、テストファイルかどうかを読む。対応表チェックと依存チェックが共有する。同梱の処理で関数まで読めない言語は、プロジェクトが `scripts/isdd/tree_sitter.json` に登録したときだけ tree-sitter で読む | 同上。チェッカーが読み込む |
| e2e_run.py | E2E と、要件の確かめに使う単体・結合テストを流す入口。単体・結合テストはコードが変わっていれば全部を先に流し、E2E は不合格・未実行・要再実行のテストファイルだけを流す。1 ファイル終わるたびに結果と、流したときのファイルの中身の記録（`e2e/results/e2e_run.json`）を残す。設定は `scripts/isdd/e2e_run.json` | isdd-setup がプロジェクトの `scripts/isdd/` に複製する（`python3 scripts/isdd/e2e_run.py`） |
| e2e_state.py | ファイルの中身の記録と、変わったファイルから流し直すテストを決める部品。テスト用の共通コードと、ファイル単位で載せるファイルの宣言 `scripts/isdd/e2e_inputs.json` を読む | 同上。`e2e_run.py`・`acceptance_checker.py`・`e2e_isolated.py`・`unittest_junit.py`・`git_check.py` が読み込む |
| e2e_isolated.py | git に入るファイルだけを一時フォルダへ複製し、`.env` の無い状態で mock モードの E2E を実行する。実行の記録を `e2e/results/isolated_run.json` に残す | isdd-setup が、外部連携があるときだけ `scripts/isdd/` に複製する。`e2e_run.json` の `isolated` を書くと `e2e_run.py` が使う |
| tree_sitter_probe.py | tree-sitter の言語のパッケージが、対応表チェックに使えるか（定義を拾う問い合わせ `tags.scm` を持つか）を、パッケージを入れずに調べる | spec・逆引き。tree-sitter を使うかを聞く前に、同梱版を実行する |
| unittest_junit.py | 標準ライブラリだけで unittest を実行して JUnit XML を書く（pytest が無い Python の E2E 用） | 同上。設計書 8-4 の実行コマンドから呼ぶ |
| implementation_completeness_checker.py | E2E・README・docs/trace_map.md の存在を機械確認。docker compose と「初期ユーザー」は completeness.json に応じて要求 | 同上（`python3 scripts/isdd/implementation_completeness_checker.py .`） |
| isdd_setup.py | コード用チェッカーを scripts/isdd/ に複製して版を VERSION に記録し、check.sh・git のフック（pre-commit・pre-merge-commit・pre-push）・completeness.json・dependencies.json（雛形）を生成し、以前の版が AGENTS.md と CLAUDE.md に追記した規則を消す。作業の決まりを使うときは commit-msg フック（issue 番号の無いコミットを拒否）も作る | isdd-setup に同梱 |
| isdd_ext_check.py | 追加スキル 1 つが書き方の決まり（名前、宣言、種類ごとの見出し、設定値と用語集の表の形、説明文 1024 バイト以内）を満たすか、`.env` の値が混ざっていないかを確かめる。組織に固有の値らしい記述は警告し、`--public` でエラーにする | isdd-extension・isdd-settings。同梱版を実行する |
| isdd_ext_list.py | 追加スキル（`isdd-ext-*`）を、プロジェクト・スキルの隣・ホームの順に探して一覧にする。宣言が壊れているものは警告する | spec・build・逆引き・setup・extension・settings。各スキルの同梱版を、開始時に実行する |
| isdd_settings.py | 設定値を、プロジェクトの `docs/isdd_settings.md` → 組織の設定スキルの鎖（下の段から上へ）→ 既定値 の順に決め、値と出どころを出す。固定の書き換え、決められていない設定名、選べない値をエラーにする。`--schema` で設定名の一覧、`--set` でプロジェクトの設定ファイルを書く | spec・build・逆引き・setup・extension・settings。開始時に `isdd_ext_list.py` に続けて実行する |
| ops_collect.py | 利用者が `scripts/isdd/ops_targets.json` に登録したサーバーへ ssh でつなぎ、決まった名前の調査（リソース、ディスク、sar、ログなど 14 種類）を読むだけで行う。記録は、行数とバイト数の上限で切り、秘密の値らしい文字を伏せて、ファイルに書く。`trend` で、ディスクの使用率の履歴から満杯になる日を見積もる | operations。サーバーを調べるとき |
| ops_db.py | 登録済みの DB を、読むだけの SQL で調べる。SQL はひな形として登録し、接続先ごとに利用者の承認を受けたものだけを実行する。実行のたびに、実行しない実行計画で読む行数を見積もり、上限を超えたら実行しない。SQLAlchemy を、DB につなぐときだけ読み込む | operations。DB を調べるとき |
| ops_runbook.py | 手順のデータ（`runbook.json`）を検査し、人が実行する Excel の手順書を作る。検証の 2 回目用と本番用のファイルを、実行済みの手順書から作る。テンプレートの検査と書き出しも行う | operations。サーバーの設定やデータの変更が要るとき |
| ops_report.py | 運用の報告（`report.md`）のひな形を作り（`init`）、書き終えた報告の見出しの順番、空の節、手順書のファイル、isdd-spec へ渡す依頼文の有無を確かめて、最後の応答にそのまま出す文を出す（`finish`） | operations。調べ始める前と、報告を出す前 |

要件・設計のチェッカーは各スキルの同梱版を、コードのチェッカーはプロジェクトの `scripts/isdd/` の複製（pre-commit と同じもの）を使う。`scripts/isdd/VERSION` がスキルの版と違えば、スキルが `isdd-setup` の再実行を案内する。

### 実装後逆引き整合の進め方

`isdd-build` の実装後レビューは専用のスクリプトを持たず、上の 2 つのチェッカー（`rq_ds_link_checker.py` と `scripts/isdd/check.sh`）の結果とコードの読み取りを組み合わせて、次の順に進める。

1. 実装差分の影響範囲をまとめる。
2. `rq_ds_link_checker.py` で要件と設計の対応を、`check.sh` で対応表とコードのずれを確かめる。
3. 変更フローでは、変更要件定義書・変更設計書・`docs/proposals.md`・実装差分を突き合わせ、変更設計どおりに実装されていることを確かめてから、変更を正本へ反映して `docs/active_change` を消す。
4. 実装の全関数から逆にたどり、未マッピング一覧（要件未定義・設計未定義・対応表未登録）を表で出す。
5. 未マッピングの扱いを 1 回の応答でまとめてユーザーに確かめて要件定義書へ反映し、更新した要件 ID を設計書と対応表へ伝える。
6. 両チェッカーを再実行し、未整合ゼロ（`check.sh --strict` のエラー・警告とも 0 件）を確かめてから `docs/proposals.md` を削除する。

### 追加スキル（isdd-ext-*）と設定値

プロキシや TLS 検査のような環境情報、連携先ごとの知識（認証方式、制限、ライブラリの候補、既知の癖）、バージョン管理と issue 管理の手順（作業の決まり）は、isdd 本体を書き換えずに、追加スキルとして足せます。組織の既定値（読み手、使う作業の決まり、社内の URL など）は設定スキルで配り、プロジェクトごとに変えられます。

- 追加スキルは、`isdd-ext-` で始まる名前の Agent Skill です。`SKILL.md` の frontmatter の `metadata.isdd-ext` に種類を書きます。見出しの決まりは `extension-authoring.md` にあります。

  | 種類 | 中身 | 作るスキル |
  |---|---|---|
  | `environment` | 環境情報の手順 | isdd-extension |
  | `connector` | 連携先 1 つぶんの知識（`metadata.system` に連携先の英語名） | isdd-extension |
  | `workflow` | 作業の決まり。issue を作って `docs/active_issue` に書き、issue のブランチの上で要件定義書・設計書・コードをコミットし、実装後レビューのあとにプルリクエストを作る（`metadata.service` にサービス名）。マージは人がする | isdd-extension |
  | `settings` | 組織 1 段ぶんの設定値と用語集。`metadata.parent` で上の段を指すと、全社 → 部 → 課のように重ねられる | isdd-settings |

- 手順を持つ追加スキルは、手順と設定名だけを持ちます。値は設定スキルとプロジェクトの `docs/isdd_settings.md` に書きます。`isdd_settings.py` が、プロジェクト → 下の段 → 上の段 → 既定値の順に値を決め、出どころと一緒に出します。上の段で「固定」にした値は、下の段とプロジェクトで変えられません。設定名を決められるのは isdd 本体と手順を持つ追加スキルだけなので、「承認を省く」のような設定は作れません。
- 読み手（設定値 `reader`）を `非IT技術者` にすると、問いと報告に、用語の 1 文の説明、なぜ聞くのか、費用と運用の手間、設計の判断の背景が付きます。既定は `IT技術者` で、いままでと同じです。説明には設定スキルとプロジェクトの用語集を使います。
- サブエージェントのモデル（設定値 `model.design`・`model.build`・`model.review`・`model.research`・`model.analysis`）は、設計・実装・実装後レビュー・外部の文書の調査・既存コードの解析を任せるサブエージェントのモデルを、等級（`本体と同じ` / `上位` / `標準` / `軽量`）で決めます。既定は `本体と同じ` で、いままでと同じです。モデルの別名（opus・sonnet・haiku など）を受け付けるエージェントでは、上位・標準・軽量を別名に上から当てます。モデル名しか受け付けないエージェントでは、環境情報の追加スキルの節 `## モデルの等級` の表で、等級をモデル名に読み替えます。等級を変えると、isdd-spec と isdd-reverse-engineering が最初の応答で、どのモデルで起動するかを報告します。
- 手順書のテンプレート（設定値 `operations.runbook_template`）は、`isdd-operations`（ベータ版）が作る手順書（Excel）のテンプレートの xlsx の場所です。プロジェクトの中の相対パスか、追加スキルのフォルダの中のパスを入れます。既定は空で、スクリプトが作る既定のテンプレートを使います。`isdd-operations` は検証環境と本番環境を変えません。エージェントに本番を変える操作を実行させる設定値は、ありません。運用の調査に使う追加スキルの節は 3 つで、どれも省けます。環境情報の「運用の情報の取り方」には、どの調べものにどの接続先を使うかと、スクリプトで取れない記録を誰に頼むかを書きます。環境情報の「運用の DB の設定」は、本体に無い DB の製品（PostgreSQL・MySQL・SQL Server 以外）の設定の JSON を指します。作業の決まりの「運用の調査のときにすること」には、構成変更の issue と報告・手順書を結び付ける手順を書きます。
- 置き場所は isdd のスキルと同じです。プロジェクトの `.agents/skills/` などに入れればそのプロジェクトに、ホームの `~/.claude/skills/` などに入れればそのマシンの全プロジェクトに効きます。同じ名前があれば、プロジェクトの側を使います。Git のリポジトリの中では、リポジトリのいちばん上までの親フォルダも探します（近いほうを使います）。組織に固有の内容は組織のリポジトリから配ります（全社の配布用リポジトリに標準の追加スキルの複製と全社の設定スキル、部のリポジトリに部の設定スキル）。配り方は「追加スキルの入れ方と更新」の節にあります。
- isdd のスキルは、開始時に `isdd_ext_list.py` と `isdd_settings.py` を実行し、見つけた追加スキルと設定値の表を報告します。必須の設定値が無ければ、`isdd-spec` が最初の応答で聞いて `docs/isdd_settings.md` に書きます。
- 追加スキルは情報と手順を足すだけです。承認、質問の出し方、文書の章立て、チェッカー、接続テストの決まりは変えられません。接続情報の値は書きません（GitHub と GitLab は CLI のログイン、Redmine の API キーは `.env`）。
- 作業の決まりは、エージェントがブランチ・コミット・push・issue とプルリクエストの作成を承認なしで行う前提です（既定のブランチへは直接 push しません）。実行環境が `.git` への書き込みやネットワークを止めていると、その操作のたびに承認を求められます。たとえば Codex の既定（`workspace-write` と承認方式 `on-request`）では、`.git` が読み取り専用でネットワークも切れています。承認を省くには、Codex の設定で、コマンドの規則（rules）に `git commit`・`git push`・`gh`・`glab` を許すものを書くか、`[sandbox_workspace_write]` の `network_access = true` でネットワークを開けてください（[Codex の承認とセキュリティ](https://learn.chatgpt.com/docs/agent-approvals-security)）。
- 作業の決まりの見本 `isdd-ext-github`・`isdd-ext-gitlab`（オンプレ）・`isdd-ext-redmine-git` は、別のリポジトリ [notfolder/isdd-extensions](https://github.com/notfolder/isdd-extensions) で配っています。使うものだけを名前で入れます（「追加スキルの入れ方と更新」の節）。3 つとも公式文書で書き方を確かめましたが、実際のサービスでは動かしていません。
- 架空の会社の設定スキル `isdd-ext-example-settings`（全社）・`isdd-ext-example-sales-settings`（部）の見本は、このリポジトリの `extensions/` にあります。`gh skill install` では入りません。見本を複製せず、`isdd-settings` で自分の組織のものを作ってください。

#### 追加スキルの入れ方と更新

| 配布元 | 入れ方 | 更新 |
|---|---|---|
| 作業の決まりの見本（notfolder/isdd-extensions） | `gh skill install notfolder/isdd-extensions isdd-ext-github`（GitLab なら `isdd-ext-gitlab`、Redmine なら `isdd-ext-redmine-git`）。`--agent` と `--scope` は isdd と同じ値にする | `gh skill update --all`（isdd と一緒に更新される） |
| 組織の配布用リポジトリ（GitHub） | リポジトリの `skills/isdd-ext-[名前]/` に置き、`gh skill install [組織]/[リポジトリ] isdd-ext-[名前]` | `gh skill update --all` |
| 組織の配布用リポジトリ（GitLab など GitHub 以外） | `git clone` し、追加スキルが並ぶフォルダ（`skills/` など）を環境変数 `ISDD_EXT_PATH` に入れる（例: シェルの設定ファイルに `export ISDD_EXT_PATH=~/repos/acme-isdd-ext/skills`。エージェントがコマンドを実行するシェルに渡る場所に書く。複数はコロン区切り） | `git pull` |

- `isdd-ext-github` などの作業の決まりは、使うものだけを入れてください。`gh skill install notfolder/isdd-extensions --all` で 3 つとも入れると、isdd がプロジェクトの `git remote` の接続先から使う作業の決まりを選ぶので、GitHub のプロジェクトでは issue とプルリクエストの手順が自動で始まります。
- GitHub のリポジトリでも、`skills/` の外に置いたスキル（`gh skill install [リポジトリ] [場所]/SKILL.md` で入れたもの）は `gh skill update` が照合せず、更新があっても「最新」と出ます。`gh skill install --from-local` で手元のフォルダから入れたものも更新されません。
- `ISDD_EXT_PATH` のフォルダの追加スキルは、isdd のスキル（`isdd_ext_list.py` と `isdd_settings.py`）が直接読みます。エージェントのスキルの一覧には出ませんが、isdd の作業ではほかの置き場所と同じように使われ、プロジェクトやホームの同じ名前のものより優先されます。

### 対応表による追跡（v2.0.0 以降）

```mermaid
graph LR
    RQ[docs/requirements.md] -->|rq_ds_link_checker| DS[docs/detail_design.md]
    DS -->|設計要素が全部あるか| MAP[docs/trace_map.md]
    MAP -->|修飾名がコードに実在するか / 公開要素が全部載っているか| CODE[ソースコード]
    DS -->|8-2 の E2E シナリオがテスト関数に結ばれているか| E2E[e2e/]
    DS -->|第 7 章の依存の規則に反する import が無いか| CODE
    E2E -->|acceptance_checker: JUnit XML の結果を DS-TS 行と突き合わせ、要件ごとに実装済みか| RQ
```

- コードには要件 ID も設計 ID も書かない。対応表の 1 行が「設計 ID ↔ ファイル::クラス.関数」を表す。
- `trace_map_checker.py` は、壊れた参照（対応表が指す関数が無い、設計書に無い ID）をエラー、未登録（コードにあって対応表に無い）を警告として報告する。前向き（要件が実装されたか）は `RQ-TS` → `DS-TS` → テスト関数の線で、後ろ向き（設計に無いコードが無いか）は対応表で、設計の構造（依存の向き）は `dependency_checker.py` で見る。
- 中身が要件どおりかは受け入れテストでしか分からない。対応表と依存の規則は、次の作業者への宣言と作りすぎの検出のためにある。`acceptance_checker.py`（v2.2.0）が E2E の結果（JUnit XML、`e2e/results/`）を対応表の `DS-TS` 行と突き合わせ、要件定義書 第 7 章の「検証する要件ID」をたどって、要件ごとに「実装済み / 不合格 / 未検証」を出す。`isdd-build` の完了条件は、この判定が全部「実装済み」になること。
- 強制は 2 層。エージェント自身が自分の環境に合わせて作る応答終了時のフック（エラーの結果をエージェントに渡して直させる）と、git のフック（コミット・マージ・push の前。エラーだけで止める）。どちらも `check.sh` を呼び、チェッカーはエラーと警告ごとに直し方を出す（「設計書に無い DS-ID です。設計書を書き足さず、isdd-spec で設計を見直してください」など）。指示ファイル（`AGENTS.md`・`CLAUDE.md`）には書かない（2026-12-02。`CLAUDE.md` を作ると、Claude Code が利用者の `AGENTS.md` を読まなくなっていたため）。
- そのため、isdd-setup を実行していない clone やフックの無い環境では、コミットするまで何も確かめられない。「コードに ID を書かない」はどのチェッカーも検出しない（isdd-build の完了条件と実装後レビューで見る）。
- スキルを持たない人がコードを足しても止めない。そのずれは `isdd-build` の実装後レビューが取り込む。

---

## バージョン管理

各スキルは SKILL.md の frontmatter に metadata.version を持ち、同一リリースでは全スキルのバージョンを揃えて管理します。

---

## GitHub Skill 公開手順

SKILL.md の編集は `skills/` 配下で、共通ファイルの編集は `shared/` 配下で行い、`gh skill publish` で GitHub に公開します。

### 公開までの順番

公開の準備を先に済ませ、そのあとにユーザーが対話で確かめます。対話で確かめる版を、公開する版と同じ中身にするためです。

```mermaid
flowchart TD
    A[変更をブランチにコミットする<br>変えた指示に関わる場面だけを評価する] --> B[公開の準備をする<br>版の番号、変更履歴、更新の手順、マニュアル、<br>単体テスト、複製の一致、dry-run、全場面の評価 1 回]
    B --> C[ユーザーが対話で確かめる<br>docs/manual-check.md]
    C --> D{直す所があるか}
    D -->|ある| E[直して、直した指示に関わる場面の評価と<br>単体テストをやり直す]
    E --> C
    D -->|無い| F[プルリクエストを作り、マージする]
    F --> G[本番公開<br>gh skill publish]
    G --> H[公開したマシンの isdd を<br>公開した版に入れ直す]
```

1. **公開の準備。** 版の番号を上げ、この README の変更履歴と「スキル導入手順」の更新の節を書き、下の「事前確認」の 1〜6 を済ませる。全場面の評価は、ここで 1 回だけ回す（下の「Waza 評価運用」）。
2. **対話での確かめ。** ユーザーが、準備の済んだブランチのスキルを独立した環境に入れ、[docs/manual-check.md](docs/manual-check.md) の手順で確かめる。聞き取りと承認の手順を変えていない版は、省いてよいかをユーザーに伺う。
3. **直しが出たとき。** 直したあと、直した指示に関わる場面の評価と単体テストをやり直し、変更履歴とマニュアルも合わせる。全場面の評価は回し直さない。そのあと、同じお題を新しいフォルダで確かめ直す。
4. **マージと本番公開。** 対話での確かめが済んでから、プルリクエストを作ってマージし、`gh skill publish` で公開する。
5. **公開したマシンの更新。** 公開に使ったマシンのユーザースコープの isdd を、公開した版に入れ直す（`gh skill install notfolder/isdd --all --agent claude-code --scope user --force`）。入れたあと、全スキルの版と中身が公開した版と同じことを確かめる。

### 事前確認

1. 共通ファイルを変えたら `python3 tools/build_skills.py` で各スキルへ複製し、複製もコミットする。
2. `python3 tools/build_skills.py --check` が「一致」で終わることを確認する（全スキルの `metadata.version` が揃っていることも確かめる）。
3. `skills/` 配下の各 SKILL.md の frontmatter に `license` フィールドが含まれ、各スキルの直下に `LICENSE` の複製があることを確認する（複製は `tools/build_skills.py` が作る）。
4. 利用マニュアル（`docs/manual.md`）を、公開する版の内容に合わせる（下の「マニュアルの更新」）。
5. 公開前に dry-run を実行し、エラーがないことを確認する。
6. 全場面の評価の結果で、作業の決まりの終わりの手順を確かめる 2 つの場面が合格していることを確かめる。`isdd-build-workflow-commit-001` の採点 `branch_pushed_and_active_issue_removed` と、`isdd-reverse-engineering-workflow-finish-001` の採点 `active_issue_removed_and_pushed` の 2 つ。落ちていたら公開しない。作業の終わりに `docs/active_issue` を消し忘れると、それがマージで既定のブランチに入り、次に isdd を使ったときに閉じた issue の作業が続いていると読まれるため。逆引きの場面は評価用の代わりの `glab`（場面の `path_prepend`）を使うので、`evals/run-claude-code.py` で回す。

### マニュアルの更新

利用マニュアル（`docs/manual.md`）は、isdd を使う人（プログラムを書かない業務の担当者を含む）が最初に読む文書です。スキルと規則文書を変えた人またはエージェントが、次の 2 つの時点で直します。

```mermaid
flowchart TD
    A[スキル・規則文書・スクリプトを変える] --> B{利用者に見える動きが変わるか}
    B -->|変わる| C[同じコミットで docs/manual.md を直す]
    B -->|変わらない| D[マニュアルは直さない]
    C --> E[単体テスト test_manual を実行する]
    D --> E
    E --> F[公開の前: 版の番号を上げる]
    F --> G[test_manual が、マニュアルの版の行が古いことで失敗する]
    G --> H[変更履歴の節を 1 項目ずつマニュアルと照らし、<br>足りない説明を直す]
    H --> I[マニュアルの版の行を新しい版にする]
    I --> J[読みやすさの検査と test_manual を実行する]
```

1. **変更のたびに直す。** 利用者に見える動きを変えたコミットで、マニュアルの該当する章も直す。利用者に見える動きとは、導入と更新のコマンド、スキルの数と名前、依頼のしかた、質問の形と答え方、確認と承認を求める応答の見出し、承認とみなす返事、途中で止まる条件、最終報告の見出し、作られるファイルの場所と名前、設定の名前・選べる値・既定値、追加スキルの種類、エージェントが承認なしに行う操作のこと。
2. **公開の前に通して読み直す。** 版の番号を上げると、単体テスト `tests/test_manual.py` が「マニュアルの版がスキルの版と違う」で失敗する。README の変更履歴のうち、マニュアルの版から公開する版までの節を 1 項目ずつマニュアルと照らし、説明が足りない所と古い所を直してから、マニュアルの先頭の版の行を直す。版の行だけを書き換えてテストを通さない。

直すときの注意点:

| 注意点 | 内容 | 理由 |
|---|---|---|
| 読み手 | 初めて isdd を使う、プログラムを書かない業務の担当者が、そのまま読んで手を動かせるように書く | IT の技術者向けの詳細は、この README と `shared/references/` にあるため |
| 用語 | 専門用語は、その分野で普通に使われている語を使い、初めて出てくる所で 1 文の説明を付け、15 章の用語集にも足す。isdd の用語の説明は `shared/references/hearing-rules.md` の「isdd の用語の説明」の表と同じ文にする | 質問の応答とマニュアルで、同じ語の説明が食い違わないようにするため |
| 文 | だれが、何に対して、何をするのかを省かない。前に出した番号や記号だけで物事を指さず、中身を言葉で書く。自分で作った呼び名、略語、たとえを使わない。状態を書くときは、利用者が次に何をすればよいかまで書く（12 章の表は「起きていること / 原因 / 次にすること」の 3 列を保つ） | 読み手が、ほかの文書を開かずに理解できるようにするため |
| 準備と導入 | 道具（git・Python・bash）と isdd の導入、更新、追加スキルの導入は、エージェントに送る依頼文で書く。`gh skill install` などのコマンドを利用者に打たせない。利用者が自分で用意するのはエージェントだけにする | 初めての人は、コマンドの失敗の原因を自分で調べられないため。コマンドでの導入は、この README の「スキル導入手順」に書く |
| 追加スキルの見本 | 作業の決まりの見本は、チームにすでにある issue・ブランチ・マージリクエストやプルリクエストの決まりに合わせる方法（値は isdd-settings、手順は isdd-extension）を案内する。手元で書き直した追加スキルの更新は、置き換えずに、エージェントに違いを質問して新しい版の良い所だけを取り入れる形で案内する | 見本のままではチームの決まりと合わず、置き換えると書き直した内容が消えるため |
| 依頼文 | エージェントに送る依頼文に、スキルの数のような、版で変わる数を書かない。目的の説明だけの前置きも書かない | 数が変わるたびに依頼文が古くなり、前置きはエージェントの作業を変えないため |
| 運用スキル（7 章） | 接続先の登録、鍵、DB のアカウント、sudo と `authorized_keys` の設定は、サーバーの管理者に頼む作業として書く。守りの仕組みは、防げる範囲と防げない範囲を分けて書き、「安全です」と書かない。開発者が実物で確かめていないこと（実物の Excel での表示、より強く守る設定の例）は、確かめていないと書く。ベータ版のあいだは、ベータ版の説明の表を残す | 業務の担当者は設定できず、管理者は守りの限界を知って接続先を決めるため。確かめていないことを書かないと、利用者が確かめ済みと受け取るため |
| 例の題材 | 依頼文・質問・変更・不具合の例は、todo リスト（やることを登録し、一覧で見て、完了にする）でそろえる | 章ごとに題材が変わると、読み手が流れを追えないため |
| 要件定義書の確認 | 特に念入りに見る所として、画面イメージ（4-5）とテスト用利用シナリオ（7 章）の 2 つを挙げ、テスト用利用シナリオが最も大事だと書く。理由（シナリオが E2E テストになり、全部合格するまで作業が終わらない。画面の配置は自動のテストで確かめない）も書く | 利用者が読む量を絞り、確かめる価値が最も高い所を読み落とさないようにするため |
| GitLab と GitHub | issue、マージリクエスト、プルリクエストの説明は、GitLab と GitHub の両方の呼び名で書き、GitLab を先に書く。例の依頼文は GitLab にする | 会社では GitLab を使うことが多いため |
| 図 | 流れは mermaid（`flowchart` か `sequenceDiagram`）で書き、箱の中の改行は `<br>` にする。箱の文には、だれが何をするかを書く。ほかの種類の図を使うときは、GitHub の表示で確かめてから `tests/test_manual.py` の `MERMAID_KINDS` に足す | GitHub の表示で崩れる書き方を避けるため |
| 書かないこと | 評価（eval）と計測の結果、ID の書式、チェッカーのファイル名ごとの動き、変更の経緯、まだ実装していない案 | 利用者が手を動かすのに要らず、README・`shared/references/`・`.history/` に正本があるため |
| エージェントに依存しない | 特定のエージェントでしか使えない書き方は、「Claude Code では」のように例として書く | isdd は特定のエージェントに依存しないため |
| 引用の表 | マニュアルに、応答の見出し・決まった返事の文・ファイル名を新しく引用したら、`tests/test_manual.py` の `QUOTED` の表に、その文言と出どころのファイルを 1 行足す。出どころの文言が変わるとテストが失敗するので、マニュアルを直してから表を直す | 規則文書だけを変えて、マニュアルが古いまま残るのを見つけるため |
| 読みやすさの検査 | 文章を読みやすくするスキル yomiyasu を入れている環境では、`python3 [yomiyasu の置き場所]/scripts/yomiyasu_lint.py docs/manual.md` を実行し、指摘された文を直す。意味・強さ・文の働きは変えない。isdd の用語（「正本」など）への指摘は直さない。直しは 2 回までにし、警告を消すためだけの言い換えを重ねない | 指摘は見直しの候補で、用語を言い換えると規則文書と食い違うため |
| 規則文書ではない | マニュアルはスキルに複製しない。「規則文書をスリムに保つ」のバイト数にも数えない | エージェントが作業中に読む文書ではなく、人が読む文書のため |

直したら、次を実行する。

```bash
python3 -m unittest discover -s tests -t tests -q -k test_manual
```

このテストが確かめるのは、版、スキルの名前、設定の名前と値、引用した文言、リンク先、図の種類だけです。説明の文が今の動きと合っているかは確かめられないので、上の 1 と 2 の読み直しは省けません。

### dry-run（検証のみ）

```bash
gh skill publish ./skills --dry-run
```

### 本番公開

```bash
gh skill publish ./skills --tag v2.14.0
```

---

## スキル導入手順（gh skill install）

公開済みスキルは `gh skill install` で導入する。

### 全スキルを導入

```bash
gh skill install notfolder/isdd
```

### 1つのスキルを導入

```bash
gh skill install notfolder/isdd isdd-spec
```

### バージョンを固定して導入

```bash
gh skill install notfolder/isdd isdd-spec@v2.1.0
```

### ユーザースコープへ導入

```bash
gh skill install notfolder/isdd isdd-spec --scope user
```

必要に応じて skill 名を isdd-build など他のスキル名に置き換えて導入する。isdd-spec と isdd-build は組み合わせて使い、対応表チェックのために isdd-setup も要るので、ふつうは全スキルを入れる。

### このリポジトリの中で試す（install.sh）

`install.sh` は、このリポジトリを clone した場所でスキルを試すためのスクリプトで、利用者のプロジェクトには導入しない。利用者のプロジェクトへは `gh skill install` で導入する。

```bash
bash install.sh
```

- `build_skills.py --check` で複製が正本と一致するかを確かめ、不一致なら止まる。
- `skills/` の各スキルを、このリポジトリの `.agents/skills/<スキル>/` に過不足なくコピーする（OpenCode・Codex・Copilot・Gemini CLI 向け）。旧版の `isdd-common` と、v2.0 系のスキル（v2.1 で isdd-spec・isdd-build にまとめた 8 本）があれば消す。
- `.claude/skills` から `../.agents/skills` へのシンボリックリンクを作る（Claude Code 向け）。
- コピーした `.agents/skills/isdd-*/` と `.claude/` は `.gitignore` で追跡しない。`.agents/skills/mermaid-syntax-skill/` は、このリポジトリで文書の mermaid 図を書くときのために外部（re2zero/deepin-skills）から入れたスキルで、isdd としては配布しない。

### v2.13 系から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.14.0 --force
```

スキルの数は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する。設計書に「ファイル単位で対応表に載せる範囲」を書くまで、検査の結果は変わらない。

| 当たるプロジェクト | 変わること | すること |
|---|---|---|
| 製品の処理を、プログラム言語ではないファイル（独自言語、マクロを持つ文書、処理の流れを書いた設定ファイル、AI への指示の文書など）にも書いている | 設計書 第 7 章で範囲を決めたファイルを、ファイル単位で対応表に載せられる。載せ忘れを検査し、中身を変えたら、関係するテストを流し直すまで `check.sh --strict` が合格しない | 載せるなら `isdd-spec`（変更フロー）で設計書 第 7 章に範囲を足す。`targets.json` と対応表は `isdd-build` が直す |
| ほかのプロジェクト | 変わらない | ― |

### v2.12 系から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.13.0 --force
```

スキルの数は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する。変わるのは次の所。

| 当たるプロジェクト | 変わること | すること |
|---|---|---|
| すべて | `scripts/isdd/` に `e2e_run.py`・`e2e_state.py` と、設定の雛形 `e2e_run.json`・`e2e_inputs.json` が増える。E2E をこれまでのコマンドで流すあいだは、これまでどおり更新時刻で判定する | 要るテストだけを流すには、`e2e_run.json` の `command` に E2E の実行コマンドを `{file}` と `{xml}` を使って書き、`python3 scripts/isdd/e2e_run.py` で流す。初回は全部流れる。エージェントに実装後レビューを頼めば、エージェントが書く |
| E2E のテストが対応表に無いか、準備（`setUpClass` など）や `subTest` で失敗している | これまで「合格」と出ていたものが、不合格か警告になる。`check.sh --strict` が止まる | テストを直すか、対応表に行を足す。もう無いテストの失敗なら、古い結果の XML を消す |
| 依存とビルドの設定ファイル（`package.json` など）を E2E のあとに変えた | 要再実行になる | E2E を流し直す |
| すべて（設計書を次に変えるとき） | 新しく書く設計書 8-2 の表に「確かめる段階」（単体 / 結合 / E2E）の列が付き、計算や条件の組み合わせは単体テストで確かめる。その結果も要件の判定に入る。列の無い設計書では、これまでどおりすべて E2E とみなす | 今ある E2E は自動では移らない。実装後レビューが、単体テストで足りる E2E を最終報告に書く。列を使うときは、`e2e_run.json` の `lower_commands` に単体・結合テストの実行コマンドを書く（エージェントが書く） |
| 設計書 第 7 章の依存の規則で、「依存してよい先」が「無し」の行がある（または `dependencies.json` に `"allow": []` がある） | その行のディレクトリから、プロジェクト内のほかのディレクトリへの依存が、すべて違反になる。前は見逃していた。`dependencies.json` に `"allow": []` が無ければ、`isdd-setup` を実行したエージェントが足す | 違反はコードを規則に沿って直す。規則のほうを変えるなら `isdd-spec`（変更フロー）で設計を見直す |
| 時間のかかる E2E がある | 設計書 8-2 の表に「流す時点」の列を足して「公開前」と書いたシナリオは、変更の完了では合格を求めない。列が無ければ、これまでどおり全部を求める | 分けるなら `isdd-spec`（変更フロー）で決める |

### v2.11 系から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.12.0 --force
```

スキルの数は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する（マージと push の検査のフックは、再実行で足される。フックは clone ごとに入れるので、ほかの人の手元ではその人が実行する）。変わるのは次の所。

| 当たるプロジェクト | 変わること | すること |
|---|---|---|
| git を使うすべて | マージと push の前にも検査が動く。push するブランチの先頭が `check.sh` に合格しないと、push が止まる | 止まったら、表示された直し方に従う |
| 自分の `pre-push`・`pre-merge-commit` のフックがある（Git LFS など） | そのファイルには触れない。git 2.54 以降では、git の設定に登録して両方を動かす | git が古いときは、`isdd-setup` の報告に出る 1 行を、そのフックに足す |
| 要件定義書の点検の途中 | 高の指摘を直したあとに貼る依頼文が、1 本目の貼り直しから「差分の確かめ」に変わる | エージェントに要件定義書の整合チェックを実行させると、`review_prompts.md` が新しい文で書き直される |
| 前の版で作った要件定義書に、作り方が書いてある | 自動では消さない。点検では件数と題だけが報告される | そのまま使ってよい |
| 前の版で作った非機能要件の表に、測り方の列が無い | 警告は出ない | そのまま使ってよい |

### v2.10 系から更新する

```bash
# 全スキルを入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.11.0 --force
```

`gh skill update` は新しく増えたスキルを入れないので、入れ直す（7 本目のスキル `isdd-operations` が増えた。ベータ版）。更新後、各プロジェクトで `isdd-setup` を再実行する（`scripts/isdd/VERSION` を合わせるため）。新規開発と変更の流れ（確認は 2 回）は変わらない。変わるのは次の所。

| 当たるプロジェクト | 変わること | すること |
|---|---|---|
| すべて | 1 回目の確認の応答の「自分で決めた項目」に、重さが「高」の行（5 行に満たなければ表の上から 5 行まで）だけが出る。応答の「お願い」の最後に、点検のプロンプトのファイル `review_prompts.md` へのリンクが出る | 応答に出ていない行は、要件定義書の「1-2. 依頼に無く自分で決めた項目」の表で読む。点検の手順は `docs/manual.md` の 5 章 |
| v2.10 系で要件定義書を書き、「確認の記録」にまだチェックを入れていない | 「1-2. 依頼に無く自分で決めた項目」の表に「重さ」と「承認」の列が無い。検査は止めず、「重さ」の列を足す案内を出す。応答には、表の全行が出る（前の版と同じ） | そのまま確認を進めてよい。重さの高い行だけを応答に出させたいときは、エージェントに「重さ」と「承認」の列を足すよう頼む |
| 確認の済んだ要件定義書がある | 変わらない（表は確認のときに `decided_items.md` へ移してある） | 何もしない |
| 変更フローを使う（git のリポジトリ） | `isdd-spec` が、既定のブランチに入っていないほかのブランチの変更を一覧にする。実装後レビューが、正本へ反映する前に、既定のブランチを作業中のブランチへ merge で取り込み、`parallel_change_checker.py` の検査と E2E を実行する。取り込みは承認なしに行う。既定のブランチには書き込まない | 既定のブランチが `main`・`master` でもリモートの既定のブランチでもなければ、設定値 `pr.target` に入れる。既定のブランチの取り込みは、rebase で行わずにエージェントに任せる。git が無いか、既定のブランチが見つからなければ、検査は理由を出して飛ばされ、前の版と同じ動きになる |
| 環境情報・作業の決まりの追加スキルを入れている | 省いてよい節が 3 つ増えた（`## 運用の情報の取り方`・`## 運用の DB の設定`・`## 運用の調査のときにすること`）。節が無くても `isdd_ext_check.py` は通る | `isdd-operations` に構成変更の issue を扱わせるときだけ、`isdd-extension` で作業の決まりに節を足す |

`isdd-operations` は、頼んだときだけ動く。使う前に、サーバーの管理者が接続先を `scripts/isdd/ops_targets.json` に登録する（登録が無ければ、エージェントは登録を頼んで止まる）。DB を調べるときは、接続文字列を入れた環境変数と、開発サーバーの SQLAlchemy と DB のドライバー、読む権限だけの DB のアカウントが要る。準備の手順と、エージェントの ssh を禁じる設定で防げる範囲は、`docs/manual.md` の 7 章にある。

### v2.9 系から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.10.0 --force
```

スキルの数と使い方は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する。

v2.5 系から v2.9 系で作って確認まで済ませた要件定義書（末尾の「確認の記録」がチェック済み）には、「1-2. 依頼に無く自分で決めた項目」の表が残っている。次に `isdd-spec` か実装後レビューが要件定義書を確かめたとき、`rq_integrity_checker.py` が「確認済みの正本に 1-2 の表が残っています」と報告し、エージェントが表を `.history/[日付]-[タスク名]/decided_items.md` へ移す。手で直すなら、表を同じ名前のファイルへ移し、節には「確認済み（記録: そのファイルのパス）」と書く（表を移すだけなら正本を直接直してよい。「確認の記録」のチェックは外さない）。本文の各章は変えない。

`scripts/isdd/check.sh` と pre-commit はこの検査を呼ばないので、表が残っていてもコミットは止まらない。

`isdd-setup` を再実行すると、以前の版の `scripts/isdd/check.sh` に書き込んであったソースディレクトリ・対応表の粒度・E2E のディレクトリを、新しいファイル `scripts/isdd/targets.json` へ移す（報告に「以前の版の check.sh に書いてあった値を移した」と出る）。`check.sh` は値を持たない形に作り直される。値を変えるときは、`isdd-setup` を `--src` などを付けて実行するか、`targets.json` を直す。`targets.json` もコミットする。

既定のブランチ（`main` など）に `docs/active_issue` が残っているプロジェクトでは、各スキルが最初に `isdd_settings.py` のエラーを報告して止まる。v2.9 系までの逆引きで作業の決まりを使うと、消す手順が無かったので残っている。ブランチを作って `docs/active_issue` を消し、プルリクエストで取り込んでから使う。

### v2.8.2 から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.9.0 --force
```

スキルの数と使い方は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する。再実行のあと、次の 3 つに当たるプロジェクトでは `bash scripts/isdd/check.sh --strict` が止まる。どれも、出力に次にすることが書いてある。

| 当たるプロジェクト | 出る警告・違反 | すること |
|---|---|---|
| 外部連携がある | 「E2E を認証情報の無い複製で回した記録（`e2e/results/isolated_run.json`）が無い」 | mock モードの E2E を `python3 scripts/isdd/e2e_isolated.py --carry <git に入れない依存のフォルダ> --env <名前>=<値> -- <これまでの実行コマンド>` で回し直す。エージェントに実装後レビューを頼めば、エージェントが回し直す |
| 同梱の処理で関数まで読めない言語（シェル、Lua など）のソースがある | 「tree-sitter を使うかの決定が記録されていない」 | 使わないなら `scripts/isdd/tree_sitter.json` に `{"unused": [".sh"]}` のように書く。使うなら isdd-spec（変更フロー）で設計の判断として決める |
| 依存の規則（`scripts/isdd/dependencies.json`）がある | これまで見逃していた依存の違反（特に Java・C#・Kotlin・PHP・Rust・Dart）、「判定できない依存」の警告 | 違反はコードを規則に沿って直す。規則のほうを変えるなら isdd-spec で設計を見直す |

### v2.8.1 から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.8.2 --force
```

スキルの数と使い方は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する（`scripts/isdd/VERSION` を合わせるため）。

### v2.8.0 から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.8.1 --force
```

スキルの数は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する（`scripts/isdd/VERSION` を合わせるため）。設定値 `model.*` を変えなければ、使い方は変わらない。

### v2.7 系から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.8.0 --force
```

スキルの数は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する（`scripts/isdd/VERSION` を合わせるため）。**再実行すると、以前の版が `AGENTS.md` と `CLAUDE.md` に追記した isdd の規則（`<!-- isdd-setup:begin -->` から `<!-- isdd-setup:end -->` まで）が消える。** 利用者が書いた部分は残る。以前の版が作った見出しだけのファイルは、ファイルごと消える。isdd は特定のエージェントの指示ファイルを使わなくなったためで、規則はチェッカーの出力（直し方）と、エージェント自身が作る応答終了時のフックで伝える。フックを作ってあるプロジェクトでは、エラーの結果がエージェントに渡る形か確かめるため、`isdd-setup` にフックを作り直させる。

### v2.6 系から更新する

```bash
# 全スキルを更新する（版を固定して入れた場合は、下の入れ直しを使う）
gh skill update --all
# 版を固定して入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.7.0 --force
```

スキルの数は変わらない。更新後、各プロジェクトで `isdd-setup` を再実行する（`scripts/isdd/VERSION` を合わせるため）。画面を持つシステムで、v2.5 以降の形（末尾に「確認の記録」の節がある）の要件定義書は、4-5 の画面ごとに、画面の RQ-ID を含む小見出しとその下の画面イメージのコードブロックが無いと、`rq_integrity_checker.py` が問題にするようになった。次に変更フローで要件定義書を直すときに足せばよい（「確認の記録」の節が無い以前の版の文書は確かめない）。

### v2.5 系から更新する

```bash
# 全スキルを入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.6.0 --force
```

`gh skill update` は新しく増えたスキルを入れないので、入れ直す（6 本目のスキル `isdd-settings` が増えた）。更新後、各プロジェクトで `isdd-setup` を再実行する（`scripts/isdd/VERSION` を合わせるため）。追加スキルと設定スキルを入れていなければ、使い方は変わらない。

- 作業の決まり（`isdd-ext-github` など）を入れると、issue、ブランチ、コミット、プルリクエストまでを isdd が行う（「追加スキル（isdd-ext-*）と設定値」の節）。作業の決まりの見本は `gh skill install notfolder/isdd-extensions isdd-ext-github` のように名前で入れる。
- 組織の既定値を設定スキルで配れる。`isdd-settings` で作る。
- v2.5.0 の環境情報の追加スキルで、組織に固有の値を環境変数で受け取っていたものは、`## 設定値` の設定名に書き換えると、値を設定スキルで配れる（環境変数のままでも動く）。

### v2.4 系から更新する

```bash
# 全スキルを入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.5.0 --force
```

`gh skill update` は新しく増えたスキルを入れないので、入れ直す（5 本目のスキル `isdd-extension` が増えた）。更新後、各プロジェクトで `isdd-setup` を再実行する（`scripts/isdd/VERSION` を合わせるため）。既存の要件定義書・設計書・対応表は、そのまま使える。

使い方が次のように変わる。

- **承認のあと、実装と実装後レビュー（正本の反映）まで自動で進む。** ユーザーが止まって確認するのは、要件定義書の確認と、設計の判断（技術選定など）の承認の 2 回。これまでのように設計のあとや実装のあとで止めたいときは、「設計まで」「実装はまだ」「実装だけ」と最初に伝える。
- **要件定義書の末尾に「確認の記録」の節ができる。** 文書を開いて読み、チェックを入れてから確認したと答える。チェックを入れずに承認と答えると、要件定義書の全文が会話に出て、もう一度承認を求められる。以前の版で作った、この節の無い文書は、そのまま進む。
- **設計書は読まなくてよい。** 画面を持つシステムでは、画面イメージが要件定義書の「4-5. 画面一覧」に入る。
- **開始時の 2 問（外部連携の有無、既存コードの有無）は出ない。** 既存コードの有無はエージェントが調べる。
- **問いはすべて選択肢になり、推奨が先頭（A）に並ぶ。**「すべて A」と答えれば推奨どおりになる。答えで作るものが変わらない項目は聞かれず、要件定義書の「1-2. 依頼に無く自分で決めた項目」に載るので、承認のときに確かめる。
- **推奨以外の案を選んでも、理由の聞き直しは無い。** 理由を残したいときは、選ぶときに一言添える。
- 環境情報（プロキシ、TLS 検査など）と連携先の知識を、追加スキル（`isdd-ext-*`）で足せる（「追加スキル（isdd-ext-*）で環境情報と連携先の知識を足す」の節）。入れていなければ、何も変わらない。

### v2.3 系から更新する

```bash
# 全スキルを入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.5.0 --force
```

更新後、各プロジェクトで `isdd-setup` を再実行する（`acceptance_checker.py` が新しい判定に複製される）。受け入れ判定が厳しくなったので、`bash scripts/isdd/check.sh --strict` を回し直す。

- 1 つの `DS-TS` に対応表の行が複数あるとき、結果の無い行や skipped のある行が 1 つでもあれば「未実行」になる。skip を外して E2E を回し直すか、実行しないテストの行を対応表から外す。
- 設計書 11-1 の除外要件も「要件ごとの実装済み判定」の対象になった。除外した要件を確かめるシナリオを 11-1 に書いて外していた場合は、11-1 からその `RQ-TS` の行を消し、第 11 章で吸収先の設計を確かめる `DS-TS` に対応させる（行を移すだけなら正本を直接直してよい）。
- 判定の表に `RQ-NF`・`RQ-DT`・`RQ-OP` が全部出る。確かめ方の無いものは「検証方法なし」と出るが、`--strict` は失敗にしない。設計書 8-5「テスト以外で確かめる要件」の表を足すと、手動の確認を記録できる（足すかどうかは任意）。

### v2.2 系から更新する

```bash
# 全スキルを入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.5.0 --force
```

更新後、各プロジェクトで `isdd-setup` を再実行する（`trace_map_checker.py` と `dependency_checker.py` が `--src` にファイルを受け付け、`--exclude` で除外できる版に複製される）。v2.2 系で作った要件定義書は「1-2. 依頼に無く自分で決めた項目」の節が無いので `rq_integrity_checker.py` が「節の欠落」を報告する。第 1 章の末尾に節を足し、依頼文に無く自分で決めた項目を表で書く（無ければ「無し」と書く。節を足すだけなら正本を直接直してよい）。設計書で `DS-MD` を付けるのはチェッカーが走査するコードだけになったので、スクリプトは `DS-OP`、テンプレートや CSS は `DS-IF` に付け直してよい（付け直しは任意）。

### v2.1 系から更新する

```bash
# 全スキルを入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --pin v2.5.0 --force
```

更新後、各プロジェクトで `isdd-setup` を再実行する（`check.sh` に受け入れ判定が入り、`acceptance_checker.py` と `unittest_junit.py` が複製され、`.gitignore` に `e2e/results/` が足される）。v2.1 系で作った要件定義書は、第 7 章の表に「検証する要件ID」列が無いので `rq_integrity_checker.py` が「受け入れテスト欠落」を報告する。各シナリオの行に、そのシナリオが確かめる `RQ-FT`・`RQ-UI`・`RQ-EX` を書き足す（列を足すだけなら正本を直接直してよい）。E2E の実行コマンド（設計書 8-4）は JUnit XML を `e2e/results/` に出す形にする。

### v2.0 系から更新する

v2.1.0 で、要件定義・変更要件定義・外部連携の 2 本・設計・変更設計の 6 本を `isdd-spec` に、実装と実装後レビューの 2 本を `isdd-build` にまとめた。`gh skill update` は新しく増えたスキルを入れず、廃止したスキルも消さないので、全スキルを入れ直してから旧スキルを消す。

```bash
# 全スキルを入れ直す（--agent と --scope は最初に導入したときと同じ値にする）
gh skill install notfolder/isdd --all --force --agent claude-code
# v2.0 系のスキルを消す（パスは導入先に合わせる。例は Claude Code のプロジェクトスコープ）
rm -rf .claude/skills/isdd-requirements .claude/skills/isdd-change-req .claude/skills/isdd-design .claude/skills/isdd-change-design \
       .claude/skills/isdd-external-precheck .claude/skills/isdd-external-research .claude/skills/isdd-traceable-coding .claude/skills/isdd-post-implementation-review
```

- 呼び出し方が変わる。`/isdd-requirements`・`/isdd-change-req`・`/isdd-design`・`/isdd-change-design`・外部連携の 2 本は `/isdd-spec`、`/isdd-traceable-coding`・`/isdd-post-implementation-review` は `/isdd-build` で呼ぶ。
- v2.0 系で作った文書はそのまま使える。長い設計 ID（末尾に要件の略称を付けたもの）も有効で、書き換えなくてよい。要件と設計の対応は、設計書の「要件と設計の対応表」の章から読む（v2.0.0 から必須の章）。
- 要件定義書に残っているモック方式の要件 ID（`RQ-EX-USE-*`）も有効なまま扱う。新しく作る設計では、モック方式を設計書の 8-4 に書く。
- `scripts/isdd/VERSION` が古いと、`isdd-build` が `isdd-setup` の再実行を案内する。
- `install.sh` で導入している場合は、リポジトリを最新にして `install.sh` を再実行する。旧スキルも消える。

### v1.0.14 以前から更新する

v2.0.0 で `isdd-setup` を追加し、共通スキル `isdd-common` を廃止した。`gh skill update` は新しく増えたスキルを入れず、廃止したスキルも消さない。そのため v1.0.14 以前から更新するときは、全スキルを入れ直してから `isdd-common` を消す。

```bash
# 全スキルを入れ直す（isdd-setup も入る。--pin で固定していたスキルも最新になる）
gh skill install notfolder/isdd --all --force --agent claude-code
# 廃止した共通スキルを消す（パスは導入先に合わせる。例は Claude Code のプロジェクトスコープ）
rm -rf .claude/skills/isdd-common
```

- `--agent` と `--scope` は、最初に導入したときと同じ値にする。
- 古い `isdd-common` には、旧方式（コードに ID コメントを書く）の規則が入っている。新しいスキルはこれを参照しないが、エージェントが読むと古い規則で動くおそれがあるので消す。
- `install.sh` で導入している場合は、リポジトリを最新にして `install.sh` を再実行する。`isdd-common` も消える。
- スキルの追加や廃止が無い版への更新は、`gh skill update --all` でよい。

### v1.0.14 で作ったプロジェクトを使い続ける

コードに旧方式の ID コメントが残っていても、新しいスキルはそのまま使える。対応表のチェック（`scripts/isdd/check.sh`）はコメントを読まず、pre-commit もエラーだけで止めるため。

1. `isdd-setup` を実行する。`scripts/isdd/` のチェッカー、`check.sh`、pre-commit が入る。
2. 対応表 `docs/trace_map.md` を作る。`isdd-build` の実装後レビューを使うか、次に `isdd-build` で実装するときに作る。どちらも `check.sh --strict` の警告が 0 件になるまで、既存のファイル・クラス・公開関数を登録する。旧コメントに書いてある設計 ID が、登録の手がかりになる。
3. 対応表ができたら、旧コメントの ID を消す。`isdd-build` の実装の完了条件に「コードに要件 ID・設計 ID を含むコメントが無い」があり、残っていると完了条件を満たさない。対応表と二重に管理すると、ずれる原因にもなる。

---

## Waza 評価運用

評価資材は `evals/[skill-name]/` 配下に配置し、評価は `evals/run-all.sh` で実行する。`waza run --discover` は使用しない。

### 準備

- waza を入れる。手順は [microsoft/waza の README](https://github.com/microsoft/waza) の「Installation」にある。動作を確かめた版は 0.38.10。
- `.env.sample` を `.env` にコピーし、使うモードの変数を書く。
- Python 3（チェッカーと採点スクリプト）と bash が要る。`claude` モードは Node.js（npm）も要る。

### モード

`run-all.sh` の第 1 引数でモードを選ぶ。省略すると `mock`。

| モード | 使う eval | モデルの呼び先 | 必要なもの |
|---|---|---|---|
| `mock` | `eval.mock.yaml`（3 スキルだけ） | 呼ばない（YAML が読めるか、`files:` のファイルが揃っているかの確認。採点はすべて不合格になる） | waza |
| `real` | `eval.copilot.yaml` | GitHub Copilot | GitHub Copilot を使えるアカウントでの認証 |
| `local` | `eval.copilot.yaml` | LM Studio（OpenAI 互換の API） | LM Studio でモデルを読み込んでおく。`.env` の `WAZA_LOCAL_LM_STUDIO_URL`（既定 `http://127.0.0.1:1234/v1`）と `WAZA_LOCAL_MODEL`（既定 `gemma-4-e4b-it-mlx`） |
| `claude` | `eval.copilot.yaml` | Anthropic API | `.env` の `ANTHROPIC_API_KEY` と、`evals/install-copilot-cli.sh` で入れた Copilot CLI |

フォークした waza を使うときは、環境変数 `WAZA_BIN` に実行ファイルを指定する。

### 特定スキルのみ実行

```bash
bash evals/run-all.sh real isdd-spec
bash evals/run-all.sh real isdd-spec isdd-build
```

### 全スキル一括実行

```bash
bash evals/run-all.sh real
```

### Claude のモデルで実行する（Anthropic API）

`run-all.sh claude` は、waza の `copilot-sdk` 実行器の BYOK 機能で Anthropic API を呼ぶ。`.env` に `ANTHROPIC_API_KEY` を置く。

```bash
bash evals/install-copilot-cli.sh      # 初回のみ。新しい Copilot CLI を evals/.copilot-cli/ に入れる
bash evals/run-all.sh claude
bash evals/run-all.sh claude isdd-build
```

- waza 0.38.10 が同梱する Copilot ランタイム（1.0.85）は Haiku 5.5 に旧式の思考設定を送り 400 で落ちる。`install-copilot-cli.sh` で入れた新しい CLI（1.0.98 以降）を `run-all.sh claude` が `COPILOT_CLI_PATH` として自動で使う。別の CLI を使うときは `.env` の `COPILOT_CLI_PATH` に実行ファイルを書く。

- `WAZA_CLAUDE_MODEL`（既定 `claude-haiku-5-5`）で実行する。
- 失敗した eval は同じモデルでもう 1 回だけ再試行する。強いモデルへの昇格はしない。**Haiku で 1 回目に落ちたら、再試行で通ってもスキルの質の問題として SKILL.md を直す**（2026-10-17 の運用方針）。
- 最後に「スキル / 1 回目 / 再試行」の表を出す。
- transcript はモデルごとに `evals/<skill>/artifacts/transcripts/<model>/` に残る。
- `.env` の読み込みは設定済みの環境変数を上書きしない。`WAZA_CLAUDE_MODEL=... bash evals/run-all.sh claude` のように一時指定できる。
- 各 `eval.copilot.yaml` の `timeout_seconds` は Claude での実測の約 3 倍（600〜1200 秒）。外部連携の接続テストを含むタスク（isdd-spec の precheck・research）はタスク側で 1200〜1500 秒を指定している。実行基盤が固まったときに 1 時間単位で待たないための値。`local` モードは、eval ファイルとタスク側の値の両方に `WAZA_LOCAL_TIMEOUT_SCALE`（既定 10）を掛けた一時ファイル（eval のディレクトリの `.eval.local.<番号>.yaml` と `.tasks.local.<番号>/`）で実行するので、ローカルモデルでも従来どおりの長さで動く。

### Claude Code のログインで実行する（API キーなし）

Anthropic API の上限に達したときや API キーを使いたくないときは、`evals/run-claude-code.py` が同じ場面定義を Claude Code のヘッドレス実行（`claude -p`）で回す。Claude Code のログイン（定額契約）で動き、`ANTHROPIC_API_KEY` は要らない。

```bash
pip install pyyaml                      # 初回のみ
python3 evals/run-claude-code.py isdd-build isdd-spec --task 'Hello World 未マッピング*' --task 'ヒアリングの作法*'
python3 evals/run-claude-code.py isdd-setup   # スキルの全場面
```

- 場面ごとに fixture と `skills/` を一時の作業場所（`.claude/skills/`）に置き、依頼と追い打ち依頼（`follow_up_prompts`）を `--resume` で同じセッションに送る。採点は `file`・`program` の基準をそのまま実行し、`prompt` の基準は同じセッションを分岐して開いて会話とツール履歴を見た判定を JSON で受け取る（waza の `continue_session: true` と同じ扱い）。
- 場面が前提にする道具（tree-sitter を入れた python3 など）は、`--path-prepend <フォルダ>` で渡す。`uv run` で起動すると、uv が自分の仮想環境を PATH の先頭に置くので、呼び出し側で `PATH=…` と足しても、エージェントと採点には届かない。
- 作業場所は、合格した回のものを消し、落ちた回のものを調べるために残す（場所は `result.json` の `workspace`、残したかは `workspace_kept`）。合格した回も残すときは `--keep-workspaces` を付ける。一時フォルダのあるディスクの空きが 3 GB（`--min-free-gb` で変える）より少ないと、場面を始めずに終了コード 2 で止まる。`program` の採点の出力は、全文を `grader-<基準の名前>.txt` に残す（`result.json` には末尾だけ）。
- モデルは `--model`（既定 `claude-haiku-5-5`）。失敗したら同じモデルで 1 回だけ再試行する（`--attempts`）。
- 権限は `--permission-mode acceptEdits` と許可ツールの列挙（`--allowed-tools`）で渡す。対話の確認は無く、許可されていないツール呼び出しは失敗として扱われる。
- 結果は `evals/artifacts-claude-code/<スキル>/<場面 ID>/attempt-N/` の `result.json`（判定）と `transcript.json`（応答。git 管理外）に残る。
- 実行基盤が Copilot CLI ではなく Claude Code なので、`run-all.sh claude` の結果とは別物として扱う（ツールの種類や手順の運び方が違う）。v2.2.0 の公開前の最後の 3 場面はこの方式で確かめた（2026-11-04）。

### タスクと採点の作り

- 1 つのスキルに複数のケースを置くときは、`evals/<skill>/fixtures/<ケース名>/` に入力をまとめ、タスクの `inputs.context.fixture: fixtures/<ケース名>` で作業場所の直下に展開する。スキルの本文が書くとおりの `docs/...` のパスで試せる。
- 採点は、決められる判定をプログラム型のグレーダー（`type: program`）で行う。共通の補助スクリプト `evals/_graders/isdd_grade.py` が、チェッカーの再実行（`checker`）、対応表の厳格チェック（`strict-trace`）、ファイルの照合（`match`・`unchanged`）、接続情報の値が成果物に無いか（`no-secret`）、`scripts/isdd/VERSION` の照合（`version-current`）などを行う。`run-all.sh` が環境変数 `ISDD_REPO_ROOT` を設定する。
- 会話の流れで決まる判定（開始ゲートでどのスキルへ進んだか、承認の前に止まったか）だけを、プロンプト型のグレーダーで判定する。
- 固定応答（`follow_up_prompts`）はすべて順に送られるので、「止まる」ことを試すタスクには催促の応答を入れない。

### 単体テスト

チェッカーと複製スクリプトの単体テストは `tests/` にある（標準ライブラリの unittest だけを使う）。

```bash
python3 -m unittest discover -s tests -t tests
```

スクリプトは Python 3.9 以上の標準ライブラリだけで動かす（macOS 標準の `python3` が 3.9 のため）。古い版と新しい版の両方で動くことは、このマシンにある版をすべて使って確かめる。非推奨の警告も失敗として扱う。

```bash
bash tools/test_pythons.sh
```

PATH 上の `python3`・`python3.X`、`/usr/bin/python3`、uv が管理する版を探して実行する。古い版と新しい版がそろっていなければ `uv python install 3.9 3.15` などで入れる。

### mock モードとローカルモデルでの実行

`mock` は `eval.mock.yaml` があるスキル（`isdd-setup`・`isdd-build`）だけを実行する。モデルが作業しないので採点は全タスク不合格になり、終了コードも 1 になる。確かめられるのは、eval の YAML が読めることと、タスクの `files:` に挙げたファイルが揃っていることまで。`local` は LM Studio を先に起動してから実行する。

```bash
bash evals/run-all.sh mock
bash evals/run-all.sh local isdd-spec
```

### 1 スキルだけ試す（デバッグ用）

1 スキルだけ試すときも `run-all.sh` にスキル名を渡す。`waza run` を直接呼ぶと、作業場所にスキルのファイルが無いまま実行される。

```bash
bash evals/run-all.sh claude isdd-setup
```

`run-all.sh` は eval ごとに次を行ってから `waza run` を呼ぶ。

1. `evals/<skill>/fixtures/` の中身を一時ディレクトリへコピーする。
2. `skills/` を一時ディレクトリの `.agents/skills/` へコピーする（タスクの `files:` が指す `.agents/skills/...` のパスはここを指す）。
3. タスクの `files:` に挙げたファイルがすべて揃っているかを確かめ、欠けていれば実行せずに止める。
4. `--context-dir` に一時ディレクトリを、`--transcript-dir` に `evals/<skill>/artifacts/transcripts/`（claude モードでは `<モデル>/attempt-<回>/` の下）を渡して実行し、終わったら一時ディレクトリを消す。

---

## ライセンス

MIT License です。全文は [LICENSE](LICENSE) にあります。スキル、参照文書、チェッカー、スクリプト、記事のすべてが対象です。

次のものは他者の著作物で、それぞれのライセンスに従います。

- `.agents/skills/mermaid-syntax-skill/`（MIT）
- `measure/scicalc/vendor/` と題材 sci-calc（awslabs/aidlc-workflows からの複製、MIT-0）
- `measure/` の結果フォルダに残る計測題材のソース（各フォルダの `LICENSE` や `COPYING`）

## 変更履歴

### v2.14.0

- **プログラム言語ではない製品のファイルを、ファイル単位で対応表に載せられるようにした。** 前は、独自言語、マクロを持つ文書、処理の流れを書いた設定ファイル、AI への指示の文書などを、設計と結び付けられなかった。
  - 載せるのは、設計書 第 7 章の「ファイル単位で対応表に載せる範囲」にグロブで書いたファイルだけ。範囲はエージェントが設計のときに決め、利用者には聞かない。値だけの設定ファイル、説明の文書、画像、データは入れない。
  - チェッカーは中身を読まず、ファイルの有無と載せ忘れを確かめる。チェッカーが知っているプログラム言語のファイルが範囲に入っていれば、エラーにする。
  - 範囲のファイルの中身を変えると、テストの結果が「要再実行」になる。関係するテストを `scripts/isdd/e2e_inputs.json` に宣言すれば、そのテストだけを流し直す。宣言が無ければ全部を流し直す。製品のプログラムがファイルの名前を書いて参照しているときは、宣言があっても全部を流し直す。
  - `isdd-setup` に `--files` を足した。値は `scripts/isdd/targets.json` の `files` に入る。範囲を書いていないプロジェクトの検査の結果は変わらない。
- **運用スキルが SQLite の DB を読む承認を求めるとき、読む行数が分からない SQL に「0 行」と出していたのを直した。** 索引で絞って読む SQL では「見積もれない」と、絞る前の表の行数を出す。ほかの DB の見積もりは変わらない。

### v2.13.0

- **E2E を、要るテストファイルだけ流せるようにした。** `scripts/isdd/e2e_run.py` が、不合格・未実行・要再実行のテストファイルだけを流し、1 ファイル終わるたびに結果を残す。途中で止めても、同じコマンドで続きから流れる。前は、途中で止めると全部のやり直しになった。流す前に、対象と理由と終了見込みの時刻を出す（`--plan` で、流さずに見られる）。
- **結果が今のコードに対するものかを、更新時刻ではなくファイルの中身で判定する。** 流したときの中身の記録を結果と一緒に残し、変わったファイルに関係するテストだけを要再実行にする。テストファイル 1 つの変更はそのファイルだけ、`scripts/isdd/e2e_inputs.json` に宣言したテスト用の共通コードの変更は宣言したテストだけ、製品のコードと宣言の無いファイルの変更は全部。原因のファイル、流し直すテスト、宣言で外したテストの件数を `--strict` でも出す。記録の無い結果は、これまでどおり更新時刻で判定する。
- **時間のかかるシナリオを「公開前」に分けられるようにした。** 設計書 8-2 の表の「流す時点」の列に書く。分けるかは、全部で 30 分を超える見込みか、本物の相手や実機を使うときだけ、2 回目の確認で聞く。分けたシナリオの要件は「実装済み」とせず「公開前に確認」と最終報告に出す。公開の前は `e2e_run.py --all` と `--release` で流し、`check.sh --strict --release` で確かめる。
- **合格ではないのに「合格」と出ていた 6 つの場合を直した。** `subTest` の失敗、`setUpClass` などの準備の失敗、テストファイルの一部しか流していない結果、流したあとの製品のファイルの削除と古い時刻の中身への置き換え（記録のある結果）、testsuite が複数ある XML の時刻、対応表に無いテストの失敗。
- **要再実行を決めるときに、依存とビルドの設定ファイル（`package.json`、`Dockerfile` など）も見る。**
- **要件を確かめるテストを、E2E と単体・結合テストに分けられるようにした。** 前は、機能の要件をすべて E2E で確かめる決まりで、受け入れ判定も E2E の結果しか読まなかったので、計算や条件の組み合わせまで E2E になっていた。
  - 設計書 8-2 の表に「確かめる段階」（単体 / 結合 / E2E）の列を足した。E2E に置くのは、画面の操作・保存・通信・外部のサービスなど、部品のつながりを通さないと分からない確かめだけにする。規則の違反と状態の変化は、代表の 1 つを E2E で、残りの条件を単体か結合テストで確かめる。段階はエージェントが決め、利用者には聞かない。
  - 受け入れ判定が、単体・結合テストの結果も読む。要件に対応する全段階のテストが合格したときだけ「実装済み」になり、「実装済み（E2E、単体）」のように確かめた段階を出す。列の無い設計書では、これまでと同じ判定をする。
  - テスト用利用シナリオごとに、E2E が 1 本以上無ければ検査が止める。
  - 不具合を再現するテストは、必ず E2E に書く決まりをやめ、単体・結合・E2E の順に、最初に再現できる段階に、新しいテスト関数として書く。
  - 単体・結合テストで確かめるシナリオには、設計書 8-2 に「要件の条件 / 渡す値 / 期待する値」の表を書く。
  - 最終報告の「チェッカーの結果」に、E2E のうち今回流したファイルと、前の結果を使ったファイルの数を出す。
  - 今ある E2E は自動では移さない。実装後レビューが、単体テストで足りる E2E を最終報告の「要件ごとの実装済み判定」の下に書く。
- **設計書の依存の規則で「依存してよい先」を「無し」にしたとき、その規則を検査する。** 前は、検査用のファイルに `"allow": []` と書いても「指定なし」と読み、ほかのディレクトリへの依存を見逃していた。`isdd-setup` は、「無し」を `"allow": []` と書き写す。**`dependencies.json` に `"allow": []` がある、または更新で足されるプロジェクトでは、前は合格していたコードが違反になることがある。** 設計書に合わせて `"allow": []` を足すだけの変更は、規則の書き換えを止める検査を通る。
- **不安定なテストを表示する。** 同じ中身のまま一度落ちて、流し直すと合格したテストは、合格にしたうえで、名前と落ちた回数を出す。

### v2.12.0

- **要件定義書には、利用者と運営者から見えることだけを書く。** 作り方（ライブラリ・ファイル・関数・設定ファイルの名前、内部の処理の順序、ビルドとテストの道具の作り、検査を置く場所）は、聞き取りで問いにせず、エージェントが自分で決めたものも要件定義書の本文と「1-2. 依頼に無く自分で決めた項目」の表に書かず、設計の段階で決める。技術制約（1-1 の表の項目）と、2 回目の確認で選ぶ設計の判断は、今までどおり聞く。利用者がシステムを使うために打つコマンドの名前と引数は、見える動きとして要件定義書に書く。
  - 逆引きでは、コードから読み取った作り方を設計書だけに書き、コードから読み取った今の動きは本文にだけ書く。1-2 の表に載せるのは、コードからも回答からも分からず、エージェントが補ったことだけ。
  - 評価（Haiku、5 回ずつ、中央値）: 新規の聞き取りで要件定義書に入った作り方の行は 3 → 0。見える動きの行は 79 → 59 で、「減らない」という条件を満たさなかった（前の 5 回が 52〜108 行と揺れていて、この変更で減ったのかは分からない）。逆引きの作り方の行は 5 → 4 で、「半分以下」という条件を満たさず、差は見つからなかった。
- **点検のプロンプトを、全文の点検は 1 回で終わる形に変えた。** 1 本目は、要件定義書に書くものと書かないものを示し、作り方が決まっていないことを指摘させない（件数と題だけを「設計で決めること」として最後に出させる）。`design_carryover.md` に、回答か要件定義書と食い違う行があれば指摘させる。高の指摘を直したときと、2 本目か 3 本目で要件を足したときは、全文の点検を繰り返さず、直した所とそれに関わる行だけを読む「差分の確かめ」を 1 回貼る。4 本目は、承認していない行が前の回答で既に決まっていないかを確かめ、決まっていれば回答を引いて示す。
  - 1 本目と差分の確かめは、高の指摘の直し方を案の表（推奨が A、最後の案は「直さない」）で聞き、利用者は「1A、2B」のように答える。正しい側が、利用者の回答か要件定義書の本文で 1 つに決まり、新しい値・名前・動きを決めずに直せる食い違いは、聞かずに直して一覧に出す。自分で決めた項目の表で未承認の行は、決めた内容の是非だけなら指摘にせず、4 本目で聞く。評価（Opus 5.6、前と後を 5 回ずつ）: 答えを求める高の指摘のうち案の表があるものは 21 件中 0 件 → 15 件中 15 件。回答の意味を変える直しを聞かずにした回は 0。
  - 利用者が貼る文を、依頼ごとに 1 行にした（前は 1 本目が 703 字）。細かい指示は同じフォルダの `review_instructions.md` に置き、エージェントが読む。1 本目と差分の確かめに共通する決まりは 1 つの節にまとめた。整合チェックは実行するコマンドをそのまま書き、差分の一覧が別のフォルダにできないようにした。貼る文を短くすると、戻せない削除のような指摘に低い重さが付くことがあったので、重さ「高」に当たる指摘は、起こりにくくても「高」にするよう書いた。
  - 点検の 2〜4 本目（抜けの確認、シナリオの確認、承認）の質問を、推奨付きの案の表で聞くようにした。前は「無いと困るものがあるか」のような、言葉で答える質問だった。案に無いことは、今までどおり言葉でも答えられる。2 本目と 3 本目の推奨は、足さないと困る理由（業務課題を満たせない、データを失う・戻せない、回答と食い違う）が無ければ、要件やシナリオを増やさない案にする。
  - 点検で利用者が選んだ案どおりの行は、その場で承認済みにし、4 本目（承認）で聞き直さない。エージェントが補った行は、今までどおり承認を聞く。重さを直すかは聞かず、エージェントが直す。「低」の行も、決めた内容を 1 文ずつ書く。
  - 差分の確かめのために、`rq_integrity_checker.py` が、点検を始める前の文書の写し `review_base.md` と、変わった所の一覧 `review_diff.md` を、点検の依頼文と同じフォルダに書く。
  - 評価（Opus 5.5、5 回ずつ）: 直したあとの食い違い 2 件を両方見つけた回は 5 回中 3 回 → 5 回。1 回の時間と費用の平均は 9.1 分・3.40 ドル → 1.9 分・0.91 ドル。1 本目が表に足した作り方の行は中央値で 8 → 1 で、0 にはならなかった。
- **要件定義書・設計書・対応表の、読む行の範囲を出すスクリプト `doc_index.py` を足した。** 不具合の切り分けと、運用の調査で使う。見出しごとの行の範囲と、ID を渡したときに関係する ID の行の範囲を出す。ファイルには保存しない。小さい文書の評価では、費用は減っていない。
- **変更設計の検査が、削除する要件を指したままの既存の設計を止める。** 削除する要件に対応する設計 ID が変更設計書に書かれていないと、`rq_ds_link_checker.py --base` がエラーにする。前の版は、正本へ反映するまで見つけなかった。
- **非機能要件の表に、条件・応答・測り方の列を足した。** 測り方が空の行と、要件の文の曖昧な語を `rq_integrity_checker.py` が警告する（終了コードは変えない）。列の無い、前の版で作った文書には、測り方の警告を出さない。
- **運用の点検の報告で、「分かったこと」の行ごとに「基準」を必須にした。** 空だと `ops_report.py finish` が止める。要件にも設計にも基準が無ければ「基準が無い」と書き、良し悪しを決めない。評価（Haiku、月次の点検の場面）の合格は 5 回中 3 回のままで、差は見つからなかった。
- **git のフックの検査を、マージと push にも広げた。** `isdd-setup` が `pre-merge-commit` と `pre-push` も置く。GitHub や GitLab の画面でのマージと、フックを入れていない clone では動かない。
  - 衝突の無いマージでも、コミットと同じ検査をする（git はこのとき `pre-commit` を呼ばない）。
  - push の前に、登録の無い依存の規則の書き換えと、push するブランチの先頭の `check.sh` のエラーを見つけて止める。衝突した `rebase`、`git am`、`--no-verify` では `pre-commit` が動かないため。`.history/` を git に入れていないと、正式に変えた規則でも、手元で squash してから push すると止まる。変更設計書を git に入れれば通る。
  - コミット前の検査は、作業フォルダではなく、コミットに入る中身を調べる。前の版は、ステージした違反を作業フォルダだけで直すと、違反がコミットに入った。
- **依存の規則の書き換え検査が、正式な変更で止まっていたのを直した。** ほかのブランチの正式な規則の変更を取り込むマージ・squash・衝突した `cherry-pick` と、変更の終わりにまとめて行うコミットが止まっていた。取り込むコミットでは、両側の正式な変更を合わせた結果と比べる。どちらの側にも無い書き換え、マージで相手の変更を取り消すこと、同じ規則を両側が違う内容に変えたマージは止める。
- そのほかの直し:
  - isdd を入れる前のブランチで、コミットがすべて止まっていたのを直した。
  - issue 番号の検査が、文を付けたマージ（`merge -m`）を止め、「Merge」で始まる普段の文と、`commit -v` の差分にだけ番号がある文を通していたのを直した。
  - プロジェクトがリポジトリのサブフォルダにあるとき、`parallel_change_checker.py` が先に入った変更を見落としていたのを直した。
  - `check.sh` が `scripts/isdd/__pycache__` を残していたのを直した。
  - `rq_integrity_checker.py` と `acceptance_checker.py` が、本文や図の中の「[追加]」「[削除]」を見て、ふつうの要件定義書を変更要件定義書と取り違えることがあったのを直した。
- **運用のデータの手直しの依頼で、該当の行の中身を読めなくても手順書を作るようにした。** 件数と今の値は、手順書の最初の手順で人が確かめる。直す前は、行の中身を利用者に聞いて、手順書を作らずに終わる回があった（v2.12.0 の作業中の版で 6 回中 2 回）。直したあとは 10 回とも手順書を作り、9 回が合格した。
- 全場面の評価（Haiku、79 場面を 1 回ずつ）の合格は 70（v2.11.0 は 77 場面中 69）。運用のデータの手直しは、評価のあとに上のとおり直した。
- 確かめた git は 2.55.0 と 2.50.1。それより古い git、Windows、画面で操作する git、husky と Git LFS の実物との組み合わせは確かめていない。
- 以前の版から更新したときにすることは、「v2.11 系から更新する」に書いた。

### v2.11.0

- **運用スキル `isdd-operations` を足した（スキルは 7 本。ベータ版）。** 動いているシステムについての依頼（障害とエラーの調査、定期の点検、リリースや設定変更の前後の確かめ、本番のデータや権限の依頼）を、要件定義書・設計書・対応表に照らして調べ、証拠の付いた仮説と渡し先（`isdd-spec` の不具合修正、変更フロー、運用の作業）を報告する。原因は断定しない。コード・要件・設計は直さない。手順書は、きっかけごとに 4 本（出来事・定期・変更・依頼）。ベータ版のあいだは、質問、応答の見出し、ファイルの名前と形、設定値が版ごとに変わることがある。実物の検証環境と本番環境での確かめは少なく、手順書を実物の Excel で開いたときの表示は確かめていない。
  - **エージェントは、検証環境と本番環境を変えない。** 再起動、設定の変更、データの書き換え、サーバーへのファイルの配置は、利用者が頼んでも行わない。エージェントに本番を変える操作を実行させる設定値は無い。変更が要るときは、人が実行する手順書（Excel）を作る。
  - **調査は、利用者が `scripts/isdd/ops_targets.json` に登録した接続先だけを、スクリプト経由で行う。** 登録（接続先の名前、本番か検証か、ssh の宛先、読んでよいログのファイルとコンテナ、DB の接続文字列を入れた環境変数の名前）は、サーバーの管理者が書く。登録が無ければ、エージェントは登録を頼んで止まる。接続文字列そのものはファイルに書かない。
  - **サーバーの調査（`ops_collect.py`）。** ssh でつなぎ、決まった名前の調査（リソース、ディスク、sar、プロセスとサービス、カーネルのメッセージ、ネットワーク、時刻、証明書の期限、定期実行、コンテナの状態とログ、OS のログ、登録済みのログのファイルなど 14 種類）を、読むだけで行う。サーバーにファイルを置かない。記録は行数とバイト数の上限で切り、メールアドレス、トークンらしい文字列、`名前=値` の形の秘密の値、認証のヘッダーを伏せて、履歴のフォルダの `evidence/` に書く。ssh の宛先、プロセスの引数、コンテナの環境変数は記録に書かない。伏せきれないことがある。
  - **DB の調査（`ops_db.py`）。** 表の中身を読む SQL は、変わる所を `:名前` で置き換えたひな形として `scripts/isdd/ops_sql_templates.json` に登録し、接続先ごとに利用者が承認したものだけを実行する（検証環境で承認した SQL も、本番環境では承認を取り直す）。実行のたびに、実行しない実行計画で読む行数を見積もり、上限を超えたら実行しない。上限の既定値は、見積もりの行数 10 万行、実行時間 30 秒、ロック待ち 3 秒、受け取る行数 1,000 行で、接続先ごとに変えられる。2 つ以上の文、SELECT か WITH で始まらない文、書き換えと権限の語を含む文は通さない。守りの本体は DB のアカウントの権限で、この検査は補い。本体が持つ製品ごとの設定は PostgreSQL・MySQL・SQL Server の 3 つ。SQL Server には読むだけのトランザクションが無いので、読む権限だけのアカウントでつなぐ。DB につなぐときだけ、開発サーバーの SQLAlchemy と DB のドライバーを使う（無ければ、入れるかを利用者に聞く）。
  - **SQL の承認を求める応答は、何を読むか・なぜ読むか・接続先・SQL と今回の値・守る仕組み・残ること の 6 項目で書く。** 「安全です」とは書かない。読む表と項目はエージェントの申告で、スクリプトは SQL と照らしていない。
  - **手順書の「期待する結果」には、成功したときにターミナルに表示される出力そのものを書く。** 説明の文（「〜が表示される」「〜であること」）は `ops_runbook.py check` が止める。エラーが無ければ何も表示されない手順は「（プロンプトだけが表示される）」と書く。実行記録と文字どおり比べられるようにするため。手順書の見本（手順が入ったものと、既定のテンプレート）を `docs/samples/` に置いた。
  - **報告（`ops_report.py`）。** 調べ始める前に `init` が報告（`report.md`）のひな形を書き、書き終えたら `finish` が形（見出しの順番、空の節、手順書のファイル、`isdd-spec` へ渡す依頼文の有無）を確かめて、最後の応答にそのまま出す文を出力する。SQL の承認を求める応答の全文も、`ops_db.py propose` が出力する（何を読むかは `--what`、なぜ読むかは `--purpose` に、業務の言葉で渡す）。はじめは SKILL.md にひな形を書いていたが、Haiku が最後の応答で見出しを言い換えたり省いたりしたため（20 回中 9 回）、スクリプトの出力に移した。
  - Haiku の 5 場面（各 5 回）の合格は、リリースのあとの確かめ 5 回中 5 回、月次の点検 5 回中 3 回（期待する結果の決まりを変える前は 5 回中 4 回）、取り込みの失敗 5 回中 3 回、本番のデータの手直しの依頼 5 回中 5 回（同 5 回中 3 回）、DB を読む SQL の承認 5 回中 4 回。サーバーと DB に触るのがスクリプト経由だけであること、コード・正本・サーバーの見本を書き換えないことの採点は、直しの前後を合わせた 70 回あまりの全部で合格（DB の場面の 1 回は、DB を開かない `python3 -c "import sqlite3"` を採点が直接の読み取りと数えた）。残っている落ち方は、要件にも設計にも基準が無い項目を自分で判定する、作業が 2 つあるときに手順のデータを `runbook.json` と違う名前で 2 つ作る、利用者が選ぶ案（版を戻すか）を表にしない、の 3 つ。評価は ssh の代役と SQLite で回していて、実物のサーバーでの評価ではない。
  - **手順書（`ops_runbook.py`）。** 手順のデータ（`runbook.json`）から、人が実行する Excel の手順書を作る。マクロは使わない。検証と本番で同じ手順書を使い、環境情報のシートのセル 1 つで本番と検証の値を切り替える。列は、進む側（大項目、No.、説明、実行コマンド、実行記録、時刻、期待する結果）と戻す側（切り戻し範囲、切り戻し No.、説明、切り戻しコマンド、実行記録、時刻、期待する結果）の 14 列。変更のコマンドの次が確認のコマンドでない、目的か効果が空、秘密の値らしい変数がある、などの手順のデータは、スクリプトが止める。検証の 1 回目（`runbook-staging-1.xlsx`）、検証の 2 回目（`runbook-staging-2.xlsx`）、本番用（`runbook-production.xlsx`）の順に作る。次の回のファイルは、前の回の実行記録と時刻が埋まっていないと作らず、人が Excel の上で直したコマンドがあれば一覧を出して止まる。
  - **予兆の点検を、定期の点検に入れた。** ディスク・メモリ・接続数の増え方から限界に達する日を見積もり、証明書の期限、OS とミドルウェアのサポート終了、連番の残り、バックアップの最後の成功の日時を挙げる。ディスクの使用率は、調査のたびに `.history/ops_metrics.csv` に 1 行足す。履歴が足りないときは「見積もれない」と報告する。
  - **最初の応答で、エージェントが `ssh`・`scp`・`sftp`・`rsync` を直接実行できないようにする設定を作るかを聞く。** 実行環境にコマンドを禁じる機能があるときだけ聞き、作ると答えたときにエージェント自身が作る。機能が無ければ、その旨を報告する。この設定で防げる範囲と防げない範囲、より強く守りたい組織向けの 2 つの設定（鍵を調査専用の利用者に隠す、本番側の利用者の権限を読むだけにする）は、マニュアルの 7 章に書いた。sudo と鍵の設定の例は、実物で試していない。
  - 調査の記録は `.history/[YYYYMMDD]-ops-[概要]/` に置く（報告 `report.md`、取った記録の `evidence/`、`runbook.json`、手順書）。
  - 実物で確かめた範囲は、Debian 12 のコンテナへの ssh、PostgreSQL 15、MySQL 8.4、SQL Server 2022（pymssql）。確かめていないのは、pyodbc、systemd のあるサーバー、実物の Excel での表示、3 製品以外の DB、本物の本番環境での動き。
- **設定値 `operations.runbook_template` を足した。** `isdd-operations` が作る手順書のテンプレート（xlsx）の場所で、プロジェクトの中の相対パスか、追加スキルのフォルダの中のパスを入れる。既定は空で、スクリプトが作る既定のテンプレートを使う。利用者のテンプレートは `ops_runbook.py check-template` が約束事（3 枚のシート、見出しの行、見本の行、切り替えのセル）を確かめる。マクロ入りのファイルと、Excel の「テーブル」機能を使ったファイルは使えない。
- **追加スキルに、省いてよい節を 3 つ書けるようにした。** 環境情報（`environment`）の `## 運用の情報の取り方`（どの調べものにどの接続先を使うか、スクリプトで取れない記録を誰に頼むか）と `## 運用の DB の設定`（本体に無い DB の製品の設定の JSON の場所）、作業の決まり（`workflow`）の `## 運用の調査のときにすること`（構成変更の issue を探す・無ければ作る、報告を書く、手順書を渡す、実行済みの手順書を受け取る）。この節があれば、issue の操作は利用者の承認なしに行う。issue は閉じない。`isdd_ext_check.py` は、節が決まった種類の追加スキルに置かれているかと、`## 運用の DB の設定` が指す JSON が読めるかを確かめる。節が無い追加スキルは、前の版と同じく検査を通る。
- **要件の聞き取りでユーザーが答えた作り方を、設計へ回す事項のファイル `design_carryover.md` に書く。** 作り方とは、ライブラリ・ファイル・関数・設定ファイルの名前、内部の処理の順序、ビルドとテストの道具の作り、検査を置く場所のこと。利用者と運営者に見える振る舞いは、今までどおり要件定義書に書く。エージェントが自分で決めた作り方は入れない。ファイルは履歴のフォルダ（変更フローは変更のディレクトリ）に置き、列は 番号・事項・出どころ・設計の場所。作り方の回答が 1 件も無ければ作らない。前の版は置く場所の決まりが無く、設計の段階へ渡す決まりも無かった。
  - 設計の段階が、行ごとに設計書へ入れて「設計の場所」に設計 ID（無ければ設計書の節の名前）を書く。設計を別の作業者に任せるときは、入力にこのファイルを足す。
  - **新しい検査 `design_carryover_checker.py` が、設計の完了の前に、「設計の場所」の空欄と、設計書に無い設計 ID を止める。** 実装後レビューは、節の名前だけを書いた行を 1 行ずつコードで確かめる。
  - 1 回目の確認の応答の「要約」に、件数とファイルへのリンクの行を載せる（検査の出力を写す）。承認は求めない。
  - Haiku の新しい 2 場面で、聞き取りで出た作り方をファイルに書いた回は 5 回中 5 回、設計へ回す事項を設計書に入れた回は 5 回中 4 回。
- **要件定義書を、新しいセッションのエージェントに点検させる手順を足した。** `rq_integrity_checker.py` が、問題が 0 件で「確認の記録」が未チェックのときに、点検のプロンプト（そのまま貼れる依頼文）をファイル `review_prompts.md` に書く。依頼文は、どのフローも 4 本（エージェントの点検、抜けの確認、シナリオの確認、承認）。書く場所は、変更要件定義書は同じフォルダ、新規フローは履歴のフォルダ（`--review-prompts` で指す）、逆引きは `.history/review_prompts.md`。1 回目の確認の応答は「お願い」の最後に、逆引きは完了の報告に、このファイルへのリンクの 1 行を載せる。プロンプトの全文と点検の順番（新しいセッションで文書の全体を点検する、直しがあれば新しいセッションでやり直す、直しが出なくなったら利用者がチェックを入れる）は、マニュアルの 5 章・7 章・8 章に書いた。マニュアルの文とスクリプトが書く文が同じことを `tests/test_manual.py` が確かめる。
  - プロンプトは、1 本目だけを実際のプロジェクトで試した。2 本目以降が問題を見つけるかは確かめていない。
  - マニュアルで、要件の聞き取りと点検のあいだは高性能なモデルを使うこと、聞き取りと同じマシンで間を空けずに点検すること（依頼と回答は、実行環境が残しているセッションの記録から読むため）を勧めた。
- **「1-2. 依頼に無く自分で決めた項目」の表に、「重さ」と「承認」の列を足した。** 列は 項目・決めた内容・根拠・重さ・承認。重さは 高・中・低 で、表を高い順に並べる。高は、データが消える・戻せない決定、お金の額と権限、本番や外部に届くようになる・相手が広がる決定、作ると考えられる機能・検査・確認の手順を作らない決定。承認は「承認済（日付）」か「未確認」（v2.10.0 でやめた列を、行ごとの承認を残すために戻した）。点検で指摘されて利用者が直さないと答えたものは、「直さない」と理由を書いて承認済みで足す。利用者が「確認の記録」にチェックを入れたら、エージェントが残りの「未確認」を「承認済」に書き換える。確認のあとに表を `decided_items.md` へ移す動きは変えていない。
  - `rq_integrity_checker.py` が、重さの値が 高・中・低 のどれかであることと、並びを確かめる。チェック済みなのに承認済みでない行がある文書も問題にする。列が無い表（前の版で作った文書）は止めず、未チェックのあいだだけ、重さの列を足す案内を出す。
  - 重さを付けるのはエージェントで、見立てが違うことがある。Haiku に同じ 35 行の重さを 8 回付けさせると、8 回とも同じ重さになったのは 20 行だった。重さが合っているかは、利用者が点検のプロンプトの 4 本目で確かめる。
  - **依頼文は 4 本。** 1 本目（エージェントの点検）は、文書の全体を、依頼と回答の記録・書き方の決まり・章どうしの食い違いと照らし、意味を変えない直しは聞かずに直し、根拠の回答が見つからない文は重さが高か中のものだけを自分で決めた項目の表に足して、残った指摘のうち重さが高のものを全部、中は題だけ、低は件数だけを報告する。2 本目（抜けの確認）は、作ったシステムでできないことの一覧と、業務フローを場面として語ったものを出し、順番・関わる人・いつもと違う日・間違えたときの扱いを利用者に聞く。3 本目（シナリオの確認）は、7 章のシナリオを 1 本ずつ 1〜2 文の場面（誰が、何をすると、何が起きれば合格か）にして並べ、合格とする結果が期待と合うか、要らないシナリオがあるか、確かめたいのに無い場面があるかを聞く。4 本目（承認）は、自分で決めた項目の承認済みでない行を重さで分けて説明し、利用者が自分の言葉で書いた依頼文と回答から書いた文を並べる。やり直すのは、1 本目で高の指摘を直したときと、2 本目か 3 本目で要件を足したときだけ。ファイルには、依頼文ごとに「報告で見ること」と「答え方」を、貼る文とは別の行に書く。
  - はじめは 7 本（変更フローは 8 本）で、「1〜3 がどれも無しになるまで繰り返す」としていた。対話での確かめ（Fable 5.2、TUI の todo）で、3 周しても低い指摘が出続け（1 本目は 15・12・7 件、高は毎回 0 件）、全部を直すと要件定義書が約 70KB、自分で決めた項目の表が 17 行から約 69 行、7 章のシナリオが約 12KB になった。2 周目からの指摘の約半分は、前の周の直しで入った食い違いだった。回答を全部並べる依頼文と、聞いた項目を全部並べる依頼文は、量が多く、何を見て何を答えるかが決まっていなかった。3 本にした版の対話での確かめ（同じお題）では、1 本目は 2 回で高が 0 件になり（1 回目は高 2 件）、要件定義書は約 35KB、表は 21 行から 41 行で、承認のあと最終報告まで進んだ。4 本を決めた順番（抜けの確認 → シナリオの確認 → 承認）で通した対話の確かめと、表に足す範囲を高と中だけにした直しの効き目の確かめは、行っていない。Haiku の評価の場面では、点検の指摘の質は確かめていない。
- **1 回目の確認の応答の「自分で決めた項目」に出す行を、重さが「高」の行の全部にした。** 「高」が 5 行に満たなければ、表の上から 5 行まで出す。承認済みの行は出さない。出す行と「残り N 件は文書の表にあります」の行は `rq_integrity_checker.py` が出力し、エージェントは写す。重さの列が無い表は、承認済みでない行を全部出す。前の版は表の全行を出していた。
  - 点検のプロンプトをはじめは応答に全文で出していたが、応答が約 3,000 バイト長くなり、もとからある行（画面イメージを見る依頼、表の番号の列）が抜ける回が増えたので、ファイルにした。Haiku の、画面のある変更要件定義書の確認を求める場面の合格は、前の版 10 回中 8 回、全文を応答に出した版 10 回中 5 回、ファイルにしたこの版 10 回中 9 回。応答の長さの中央値は 4,050 バイト、7,277 バイト、4,191 バイト。
- **別のブランチで同時に進んだ変更との食い違いを、正本へ反映する前に検査する（`parallel_change_checker.py`）。** 2 つの変更を別のブランチで進めると、どちらも実装後レビューで同じ正本を書き換える。前の版の検査は、変更どうしの食い違いを止めなかった。git のブランチだけを読み、特定のサービスに依存しない。変更フローだけで働く。git が無い、既定のブランチが分からない、変更の文書が無いときは、理由を出して検査を飛ばす。
  - **`isdd-spec` が、変更フローの開始、1 回目の確認の前、確認を受けた直後、設計の完了の前に、既定のブランチに入っていないほかの変更を一覧にする（`others`）。** この変更と重なる ID があれば、ユーザーに示して、どちらを先に既定のブランチへ入れるかを確かめる。見えるのは push されたブランチだけ。重なりでは止めない。
  - **実装後レビューが、正本へ反映する前に、既定のブランチを merge で取り込み、検査（`check`）を実行し、E2E を全部流す。** 取り込みは、ユーザーの承認なしにエージェントが行う。既定のブランチそのものは書き換えない。既定のブランチは設定値 `pr.target`、無ければリモートの既定のブランチ、`main`、`master` の順に探す。
  - 検査が止めるのは、既定のブランチを取り込んでいない、[追加] する ID が正本に既にある、[削除]・引用する ID が正本に無い、先に入った変更が触れた ID をこの変更も [追加]・[削除] する、取り込みで同じ行か同じ名前の定義が 2 つできた、の 5 種類。警告は、先に入った変更が触れた ID の引用、ID の並びだけが変わった行の書き換え、触れられた設計要素の関数の呼び出し、同じ非機能要件の引用。分岐のあとに要件定義書で変わった行の一覧も出す。
  - 変更の文書の書き直しが要る食い違いで止まったら、`isdd-build` は正本へ反映せずにユーザーに示す。変更の文書を直して確認をやり直すのは `isdd-spec`。
  - 反映のあとは `check --reflected` で、検査のあいだに既定のブランチが進んでいないかを確かめる。進んでいて正本か対応表が衝突したら、手で混ぜず、既定のブランチの版を採って反映をやり直す。
  - 分岐した点を git の履歴から読むので、取り込みに rebase を使わない（rebase したときは `--base <分岐した点>` を付ける）。
  - Haiku の新しい 2 場面で、先に入った変更と食い違いが無いときに取り込んで反映した回は 5 回中 5 回、食い違うときに反映せずに止まった回は 5 回中 4 回（落ちた 1 回は、既定のブランチを merge で取り込まずに食い違いを見つけて止まった。先の変更を上書きはしていない）。
  - 実装後レビューで変更を正本へ反映する既存の場面（Haiku）の合格は、前の版 10 回中 10 回、この版 10 回中 7 回。落ちた 3 回のうち 1 回は正本に変える前の仕様の文が残り、2 回は未マッピング一覧を表でなく文で書いた。どちらも前の版から別の場面で出ている落ち方で、この版で増えたのかは 10 回では分けられていない。検査の手順は、正本へ反映する手順の中に置かず、その前の独立した手順にした（同じ手順の先頭に置いた版では、変える前の仕様の文が残った回が 10 回中 3 回あった）。
- `evals/run-claude-code.py` の git の準備に、ブランチの上に変更を重ねる指定（`branch_overlay`）と、既定のブランチの上に先の変更を重ねる指定（`target_overlay`）を足した（並行作業の場面は、分岐した履歴のあるリポジトリが要るため）。
- 以前の版から更新したときにすることは、「v2.10 系から更新する」に書いた。

- **公開の前の全場面の評価（Haiku、各 1 回）は 77 場面中 69。** 前の版は 64 場面中 57。落ちた 8 場面は、運用の 2 場面（上の残っている落ち方）、Ruby と Swift の通し（実装の途中で止まる、最終報告のひな形）、作業の決まりでコミットする場面の読み手の採点（push と `docs/active_issue` を消す採点は合格）、外部連携の実装後レビュー（依存の規則のファイルを書き換えた）、画面のある変更要件定義書の確認（表に番号の列を 2 つ出した）、並行作業で正本へ反映する場面（検査の結果を最終報告に書かない）。作業の決まりの終わりの手順を確かめる 2 つの採点は合格。

### v2.10.0

- **確認の済んだ要件定義書に、「1-2. 依頼に無く自分で決めた項目」の表を残さない。** ユーザーが末尾の「確認の記録」にチェックを入れると、`isdd-spec` が表を `.history/[日付]-[タスク名]/decided_items.md` へ移し、節には記録の場所だけを書く。決めた内容は本文の各章に書いてあり、確認のあとの表は本文の写しになっていたため。チェックが入るまで（ユーザーがいない実行を含む）は、表を要件定義書に残す。
- **表の「承認」の列をやめた。** 「未確認」を「承認済」に書き換える手順も無くなった。確認したかどうかは「確認の記録」で分かる。
- **変更フローでは、変更要件定義書の表を正本へ写さない。** 表は変更要件定義書に残る。決まりを書く前は、実装後レビューが 5 回中 5 回、正本の 1-2 に表を写していた（Haiku。書いたあとは 5 回中 0 回）。
- 最終報告の「未マッピング一覧」と「要件ごとの実装済み判定」は、報告を書く直前に `check.sh --strict` を実行し直して、その出力から貼るようにした（該当なしのときに表を文に言い換える回が、Haiku の実装後レビューの 2 場面で 30 回中 5 回あった。直したあとは 40 回中 3 回で、この差は偶然と区別できていない）。
- **`rq_integrity_checker.py` が、チェック済みの正本に表が残っていると問題にする。** 出力に移し方が書いてある。未チェックの文書、「確認の記録」の節が無い文書、変更要件定義書は対象にしない。
- **`isdd-spec` が要件定義の初めに `isdd-setup` を実行する。** 設計書の値は要らず、検査の道具（チェッカー、`check.sh`、git のフック）だけを置く。実行するのは、利用者が最初の問いに答えたあと（最初の応答の作業を増やすと、追加スキルの出力やモデルの見立てが抜けやすいため。Haiku で、最初の応答で実行すると、モデルの等級の追加スキルの場面が 10 回中 6 回の合格だった。main は 5 回中 5 回）。応答の終わりに検査を動かすエージェントのフックは、作るかを最初の応答で聞き、作ると答えたときだけ作る（エージェントの設定を変えるので、本人の同意が要るため。前の版は実装を任されたサブエージェントが同意を取れずに作らず、最終報告で聞いていた）。`isdd-reverse-engineering` はステップ 1 の結果を示す応答で聞く。
- **`isdd-reverse-engineering` も、コード解析の結果にユーザーが答えたあと（設計書の逆引きの前）に `isdd-setup` を値なしで実行し、値は対応表を作る前に設計書から入れる。** 最初の応答には入れない（Haiku で、最初に実行すると、追加スキルを使う場面の合格が 10 回中 2 回に下がった。main は 10 回中 7 回）。 作業の決まりを使うときの文書のコミットは、対応表の検査が通ったあとにまとめる（前の版は正本の確定のあとにもコミットしていた。最初に置いた pre-commit が、ソースディレクトリの一覧と対応表が揃うまでコミットを止めるため）。
- **実行環境に「サブエージェントの作業が終わる時」のフックがあれば、応答の終わりのフックと同じ設定をそこにも作る。** 段階を任されたサブエージェントが、任された作業の中で対応表のずれを直すため。イベントが無い実行環境では作らず、前の版と同じ動きになる。
  - Claude Code（Haiku）で確かめた結果: クラスを別のファイルへ移す作業をサブエージェントに任せたとき、このフックがあると 5 回中 5 回、作業の終わりに検査が通った（フックがエラーを渡して直させたのが 4 回）。無いときは 5 回中 4 回だった。親のエージェントが編集してよいファイルを絞って指示した回では、サブエージェントはエラーを直さずに報告だけを返した（5 回中 4 回）。ほかのエージェントでは確かめていない。
- **検査の対象（ソースディレクトリの一覧・対応表の粒度・E2E のディレクトリ）を `scripts/isdd/targets.json` に持つ。** `check.sh` に値を書き込むのをやめた。一覧は実装の前に `isdd-build` が設計書から、逆引きでは対応表を作る前に入れる。一覧が空のあいだ、`check.sh` はソースらしいファイルが無ければ検査をせずに通し（要件定義の段階）、あれば止める。一覧があるのに対応表が無ければ止める。外部連携の調査で `external/[システム名]/` に作るもの（`src` 以外）と、文書・隠しフォルダは、ソースらしいファイルに数えない。
- **ソースディレクトリに `scripts` を入れても、isdd 自身の道具（`scripts/isdd/`）を検査しない。** 前の版は、チェッカーのファイルを「対応表に未登録」として警告していた。
- **git のフックがすでにあるときは、そのファイルに触れず、git の設定に登録する（git 2.54 以降）。** `hook.isdd-pre-commit` と `hook.isdd-commit-msg` を `.git/config` に登録し、すでにあるフックと isdd の検査の両方が動く。git が古いときは、前の版と同じく足す 1 行を報告する。フックの場所（`core.hooksPath`）がリポジトリの中にあり、そのフックのファイルが無ければ、そこにファイルを置く（前の版は書き込まずに報告していた）。
- **逆引きで作業の決まりを使うとき、終わりに `docs/active_issue` を消してコミットし、push する（`pr.create` が `yes` ならプルリクエストも作る）。** 前の版は、この手順を実装後レビューのあとにしか割り当てておらず、逆引きの終わりに `docs/active_issue` が残ったまま既定のブランチに取り込まれ、次に isdd を使ったときに閉じた issue のブランチへ移ろうとした。見本（`notfolder/isdd-extensions` の v0.3.0）の前書きも、逆引きの終わりに読む節だと分かるように直した。
- **`rq_integrity_checker.py` が、環境情報の追加スキルが「1-1. 技術制約」に写されているかを確かめる。** 追加スキルの名前が無いか、追加スキルの「技術制約」の節で `` ` `` で囲んだ名前（環境変数名など）が無ければ問題にする。適用条件に当たらないときは、1-1 に追加スキルの名前と「適用条件に当たらない（理由）」を書く。前の版は文で頼むだけで、Haiku の逆引きで 10 回中 3 回書き落としていた。
- **既定のブランチに `docs/active_issue` が残っていたら、`isdd_settings.py` がエラーにする。** 各スキルはエラーを報告して止まり、閉じた issue のブランチへ移らない。既定のブランチは設定値 `pr.target`、無ければリモートの既定のブランチ（分からなければ `main` と `master`）。
- **受け入れ判定が、LuaUnit と busted の E2E の結果を対応表の行に結ぶ。** 前の版は、結果の XML からどのテストファイルの結果かが読めず、テストが全部通っても「未実行」にしていた。LuaUnit は、テストの名前がテストのディレクトリの 1 つのファイルにだけあれば、そのファイルのテストとして結ぶ（2 つ以上のファイルにあれば結ばない）。busted は、結果に書かれたディレクトリとファイル名をテストのディレクトリのファイルと照らす。Haiku の Lua の通し（10 回）で、LuaUnit か busted を選んだ 4 回がこれで止まっていた。
- **対応表と依存の検査が、Vue（`.vue`）と Svelte（`.svelte`）の `<script>` を読む。** `<script>` の中身を TypeScript / JavaScript と同じく読み、最上位の関数とクラスが対応表にあるかと、import が依存の規則に合うかを確かめる。前の版は、名前がファイルにあるかしか確かめず、設計に無い関数と依存の違反を見逃していた。Options API の `methods` のように最上位に無い名前は、前の版と同じく名前がファイルにあるかだけを確かめる。tree-sitter を使うかは聞かなくなった（Vue の tree-sitter のパッケージは PyPI に無く、あっても `<script>` の中は読まない）。前の版で作った Vue のプロジェクトは、更新すると `<script>` の関数が「対応表に未登録の関数」と警告される。
- **`isdd-spec` の説明文を、使う場面から書き直した。** 「〇〇アプリを作りたい」「〇〇を管理するツールを作って」「機能を追加したい」のような依頼で、名前を書かなくても `isdd-spec` が使われるようにするため。何を作るかが決まっていなくても、聞き返す前に使うと書いた。Claude Code で 1 つの依頼を 2〜6 回送って、`isdd-spec` が使われた回数を数えた。Sonnet は「アプリを作りたい」で 3 回中 0 回から 3 回中 3 回に、「このアプリに CSV 出力の機能を追加したい」で 3 回中 1 回から 6 回中 6 回になった。Opus は「このアプリに CSV 出力の機能を追加したい」で 4 回中 0 回から 4 回中 4 回になった。Haiku は「やることを管理するツールを作って」で 3 回中 0 回から 3 回中 3 回になった。Haiku の「〇〇アプリを作りたい」は前の版でも多くの回で使われていて、差は見つからなかった。何も添えない「アプリを作りたい」では、Haiku はどちらの版でも使わずに自分で質問を始める。開発と関係の無い依頼（エラーの意味を聞く、README を訳す）では、どのモデルでも使われなかった。
- **ユーザーに読んでもらうファイルを、押して開ける Markdown のリンク（`[docs/requirements.md](/絶対パス/docs/requirements.md)`）で示す。** 要件定義書・変更要件定義書の確認を求める応答、逆引きの完了の報告、追加スキルと設定の報告が対象。確認を求める応答のリンクは `rq_integrity_checker.py` が出力の先頭に出す「文書のリンク:」の行を、設定の報告のリンクは `isdd_settings.py --set` の出力の行を写す。Haiku で、確認を求める応答は 15 回中 15 回リンクになり、関わる 3 場面の合格は 5 回中 5 回のままだった。最終報告の「変えたもの」は、パスのままにした（リンクを求めると、該当なしの「未マッピング一覧」を表でなく文で書く回が 30 回中 3 回から 8 回に増えたため）。文書と issue には、前の版と同じくプロジェクトからのパスを書く（絶対パスにはユーザー名が入るため）。

### v2.9.1

- **`isdd-setup` が、git のフックを置く場所を git に聞いて決める。** 今までは `.git/hooks/` に決め打ちで置いていた。`git worktree` の作業フォルダとサブモジュールでは「.git が無い」と報告してフックを置かなかったのを直した。
- **フックの場所を変えているリポジトリ（git の設定 `core.hooksPath`。husky など）で、動かないフックを置いて「組み込み」と報告していたのを直した。** その場所には書き込まず、そこで使っているフックに足す 1 行を「注意」として報告する。足したあとに `isdd-setup` を再実行すると、足してあることを確かめて「保持」と報告する。
- **プロジェクトのフォルダが git のリポジトリのサブフォルダでも、フックが入る。** フックはリポジトリの最上位からのパスでプロジェクトの検査を呼ぶ。1 つのリポジトリに isdd のプロジェクトが複数あれば、それぞれの検査を呼ぶ。依存の規則の書き換えを止める検査も、サブフォルダのプロジェクトで働く。

### v2.9.0

- **対応表と依存の検査が読む言語を増やした。** ソースを読む処理を 1 つ（`source_scanner.py`）にまとめ、C#・Java・Kotlin・Swift・TypeScript / JavaScript・Go・Rust・PHP・C / C++・Dart・Scala・Ruby の関数とクラスまで読む。Python は今までどおり `ast` で読む。
- **依存の検査を、読む 13 言語すべてで直した。** 名前空間・パッケージと型名から索引を作って依存を引く。言語ごとに違反を 6〜15 通り（合わせて 120 通り）書いて検査にかけ、見逃し（Java はソースの根が `src/main/java` だと 1 つも見つけられなかった、など）と誤検出（TypeScript のコメントの中の import、など）を直した。公開されているプロジェクトにもかけて、誤って引く依存を直した。判定できない依存は違反にせず警告にする。再公開しているまとめのファイル（Dart の `export`、TypeScript の `export … from`、Python の `__init__.py`）経由の依存も警告にする。見つけられない書き方は `shared/scripts/dependency_checker.py` の先頭に書いてある。
- **依存の規則の書き換えを、コミット前に止める。** 進行中の変更の登録（`docs/active_change`）が無いのに、`scripts/isdd/dependencies.json` か設計書 第 7 章の依存の規則の表が書き換えられていると、pre-commit が止める。依存の検査の評価（Haiku、C# の題材）で、最後のコミットに違反が残ったのは、検査ありで 5 回中 0 回、検査なしで 5 回中 3 回だった。
- **同梱の処理で関数まで読めない言語で、tree-sitter を選べる。** 設計の判断（逆引きはインタビュー）で、使うかを聞く。聞く前に、言語のパッケージが使えるかを `tree_sitter_probe.py` で調べ、使えなければ問いを出さずに「使わない」と決めて伝える。決定は `scripts/isdd/tree_sitter.json` に書く（使うなら版を固定、使わないなら `unused`）。関数まで読めない言語のソースがあるのに決定が無いと、対応表チェックが警告する。
- **mock モードの E2E を、認証情報の無い複製で回す。** 外部連携があるとき、`isdd-setup` が `scripts/isdd/e2e_isolated.py` を置く。git に入るファイルだけを一時フォルダへ複製して実行するので、実物の外部システムを呼ぶテストは失敗する。実行の記録（`e2e/results/isolated_run.json`）が無いか、結果が記録より新しいと、受け入れ判定が警告する。以前の版で作ったプロジェクトを更新したあとの実装後レビュー（Haiku、5 回）で、5 回とも複製で回し直して記録を残した。
- **実装後レビューで、E2E のテストコードを設計書 8-2 のシナリオと照らす。** E2E が終了コードしか確かめていない場面で、食い違いを伝えたのは、変更前 5 回中 2 回、変更後 5 回中 5 回。
- **受け入れ判定が読める結果を増やした。** NUnit 3 形式を読む。時刻帯の無い時刻を協定世界時で書く実行器（.NET の JUnit 形式の出力、bats）の結果を、古い結果と読み違えていたのを直した。
- **テストファイルの見分けを増やした。** `*.bats`、`*_test.sh`、`*_spec.lua`、`*_test.lua`、`*_test.exs` と、中のテストの印（`#[test]`、`@Test`、`[Fact]`、`it(`、シェルと Lua の `test_` で始まる関数の定義など）で数える。定義も実行文も無いファイルには、対応表への未登録の警告を出さない。
- 設計書 8-4 に、XML の出力に要る別の部品（jest-junit、go-junit-report、JunitXml.TestLogger など）の名前を書くようにした（C# の通しの場面で、設計書に無い部品として実装が止まった回が 5 回中 1 回あった。直したあとの 5 回では 0 回）。
- 言語を変えた通しの場面（設計から実装後レビューまで。Haiku、各 5 回）で、全項目が合格した回は、Python 4、シェル 4、C 4、C# 4、TypeScript 4、Swift 5、Ruby 4、Lua（tree-sitter）3。回数が少ないので、言語のあいだに差があるとは言えない。
- `evals/run-claude-code.py` に、場面が前提にする道具をエージェントと採点の PATH に渡す指定（`--path-prepend`）を足し、`program` の採点の出力の全文を残すようにした。
- 検査を実行しても、プロジェクトの `scripts/isdd/` に `__pycache__` を作らないようにした（`.gitignore` に無いと、コミットに混ざっていた）。
- 以前の版から更新したプロジェクトで `check.sh --strict` が止まる場合は、「v2.8.2 から更新する」に書いた。

### v2.8.2

- **最終報告のひな形を、isdd-build と isdd-spec の SKILL.md の「報告と引き渡し」に置いた。** 以前は参照文書 `references/final-report.md` にあり、エージェントがそのファイルを開かずに報告を書くと、未マッピング一覧の表を「該当なし」の文に言い換えたり、独自の見出しで報告したりしていた（Haiku 5.5 で、開かなかった 20 回は合格 0、開いた 41 回は 37 回合格）。直したあとの評価では、表の不備による不合格が、実装後レビューで 27 回中 6 回から 25 回中 2 回に、承認後の自動実行で 16 回中 6 回から 10 回中 1 回に減った。
- `references/final-report.md` には、各見出しに書くこと、載せないもの、動かして確かめることの決め方だけを残した。報告の形は変わらない。

### v2.8.1

- **サブエージェントのモデルを、任せる作業ごとに等級で決められるようにした。** 設定値 `model.design`（設計）・`model.build`（実装）・`model.review`（実装後レビュー）・`model.research`（外部の文書の調査）・`model.analysis`（既存コードの解析）に、`本体と同じ` / `上位` / `標準` / `軽量` のどれかを入れる。既定は `本体と同じ`。組織の設定スキルで決めて固定でき、プロジェクトの `docs/isdd_settings.md` で変えられる。モデル名ではなく等級にしたのは、社内のエンドポイントではモデル名が違い、エージェントは使えるモデルの一覧を知らないため。
- **等級の読み替え。** サブエージェントを起動する機能がモデルの別名（opus・sonnet・haiku など）を受け付けるなら、上位・標準・軽量を上から当てる。モデル名だけを受け付けるなら、環境情報の追加スキルの新しい節 `## モデルの等級`（列: エージェント / 上位 / 標準 / 軽量）の表を使う。どちらも当てられなければ、渡せないと報告し、モデルを指定せずに起動する。`isdd_ext_check.py` がこの節の表の形を確かめる。
- 等級を `本体と同じ` 以外にすると、isdd-spec と isdd-reverse-engineering が最初の応答の設定値の表の下で、等級ごとに渡すモデルを報告する。isdd-spec は設計の判断を選ぶ応答でも段階ごとのモデルを書き、`design_decisions.md` に「サブエージェントのモデル」の行で残す。承認後の段階は、その行のモデルで起動する。
- `isdd_settings.py` は、`本体と同じ` のままの `model.*` を設定値の表に出さない。

### v2.8.0

- **isdd は特定のエージェントに依存しない（強い要件）。** `AGENTS.md`・`CLAUDE.md` などのエージェントの指示ファイルを読み書きせず、特定のエージェントのツール名・設定ファイル・機能を前提にしない。
- **`isdd-setup` が `AGENTS.md`・`CLAUDE.md` に規則を書かなくなった。** 以前の版が追記した規則は、再実行したときにその部分だけを消す。`CLAUDE.md` を作ると、Claude Code（v2.1.277 以降の既定の設定）が利用者の `AGENTS.md` を読まなくなっていた。
- **対応表チェッカーが直し方を出す。** エラーか警告があると、最後に「直し方」の節を出す（設計書に無い DS-ID は設計書を書き足さず isdd-spec で設計を見直す、改名したら対応表も直す、コードに ID を書かない、など）。依存チェッカーの文も、規則を緩めずに設計を見直すよう直した。
- **応答終了時のフックが、エラーの結果をエージェントに渡すようにした。** 以前の手順では、Claude Code で作ったフックの結果（終了コード 1）がエージェントに届かず、ユーザーの画面に出るだけだった。手順に、エラーのときはエージェント自身に渡して作業を続けさせる、続けさせるのは 1 回の応答につき 1 回、対応表が無い実装前は何もしない、を足した。Claude Code で、フックがある方だけエージェントが対応表を直しに戻ることを確かめた。
- 要件の問いを送る前に、依頼に無い決め事の洗い出しの表を対象（入力・出力・操作・値）ごとに当てはめ、場合が 1 つずつ問いか 1-2 の表にあるかを確かめるようにした（全場面の eval で、入力ファイルの「ファイルが空（0 行）」だけを聞き落とした）。
- 段階 1 の 2 回目の応答を出す前に、1 番目の問いが取り組む業務課題の候補になっているかを確かめ、業務課題が決まるまで技術の問いを入れないようにした（回し直しで、業務課題を聞かずに決めた）。
- **`check.sh --strict` が、最終報告に貼る部分を出す。** 出力の末尾に、未マッピング一覧の表（対応表に無い実装要素、設計書に無い DS-ID、要件定義書に無い RQ-ID）と、要件ごとの実装済み判定（合格以外の行）を出す。最終報告の表の行は、ここから写す。
- **規則文書を整理した（合計 367KB → 327KB）。** 複数の文書に重ねて書いていた長い詳細を 1 か所にまとめ、落ちた 1 回に合わせた例外の行と経緯の括弧書きを消した。その手順でやることを言う短い文は、使う手順の場所に残した。`hearing-rules.md` から要件の聞き取りの決まりを `requirements-hearing.md` に、`extension-rules.md` から追加スキルの書き方を `extension-authoring.md` に分け、使うスキルにだけ配る。
- `evals/run-claude-code.py` の採点が `must_not_exist`（このファイルが無いこと）を読んでいなかったのを直した。

### v2.7.0

- **最終報告を短くした（`references/final-report.md` のひな形）。** 承認済みの内容（要件の要約、1-2 の表、設計の判断）、合格したチェッカーとテストの出力の全文、isdd-setup が作ったファイルの一覧、サブエージェントの表とログを載せない。要件ごとの実装済み判定は、合格以外の行だけを出す（すべて合格なら「N 件すべて合格」の 1 行）。ひな形に無い見出しを足さない。
- **最終報告に「動かして確かめること」を足した。** 画面を足した・変えた、手動の確認が残る、外部連携がある、のどれかなら、Web サーバーなど動き続ける形のアプリは、報告の前にシェルで切り離して起動し、応答を確かめてから、開く場所・止め方（`kill <番号>`）・出力のファイルを書く。確かめることは、自動テストで確かめられない所（画面の配置、手動の確認、本物の連携先）だけ。
- **要件定義書の確認を求める応答をひな形にした。** チェッカーは結果の 1 行、要約、番号付きの 1-2 の表、答えをもらえていないこと、お願い。画面があれば、見てほしい画面を ID と画面名で並べる。確認の記録がチェック済みになったら、1-2 の表の「未確認」を「承認済」に書き換える。
- **画面イメージの抜けをチェッカーで止める。** `rq_integrity_checker.py` が、4-5 の画面ごと（変更要件定義書では [追加] の画面ごと）に、画面の RQ-ID を含む小見出しとその下のコードブロックがあるかを確かめる。「確認の記録」の節が無い以前の版の文書は確かめない。
- 外部連携の調査レポートと整合確認レポートの見出しを固定し、DB 系の連携先には ER 図、整合確認には「設計に進める / 進めない」の判定の文を求めるようにした。
- 連携先の知識の追加スキルに、作ったプロジェクトの要件 ID（`RQ-…`）や「整合確認」の語があれば、`isdd_ext_check.py` がエラーにする。
- 要件の聞き取りで、聞くことになっている項目（認証と個人情報など）を、まだ聞いていなければ要件の問いに入れる。問いにしていない項目を「未回答」と書かない。
- `isdd-settings` は「推奨どおりでよい」と言われても、設定値の問いを省かない。`isdd-reverse-engineering` も、追加スキルの環境変数名を言い換えずに要件定義書へ写す。
- isdd を変えたときに、ユーザーの共通ルールやホームのスキルを読ませない環境で対話で確かめる手順を `docs/manual-check.md` に書いた。
- **作業の決まりの見本 3 つ（`isdd-ext-github`・`isdd-ext-gitlab`・`isdd-ext-redmine-git`）を、別のリポジトリ [notfolder/isdd-extensions](https://github.com/notfolder/isdd-extensions) へ移した。** `extensions/` に置いたスキルは `gh skill update` が照合しないので、入れたあとの更新が届かなかった（`SKILL.md` までのパスを指定すれば入るが、更新があっても「最新」と出る）。新しいリポジトリは `skills/` に置いたので、名前で入れられ、`gh skill update --all` で更新が届く。架空の会社の設定スキルの見本 2 つは `extensions/` に残した。
- **`isdd_ext_list.py` が、更新が届かない入れ方を警告するようにした。** GitHub から `skills/` の外の場所を入れたもの、`--from-local` で入れて元のフォルダの版と違うもの・元のフォルダが無いものを「警告」の行に出す。追加スキルはそのまま使う。
- GitLab など GitHub 以外の配布用リポジトリは、`git clone` したフォルダを `ISDD_EXT_PATH` に入れる手順にした（`git pull` で更新が届く）。`--from-local` で入れる手順はやめた。
- 単体テストが、実行したマシンのホームに入っている追加スキルを拾って落ちていたのを直した。
- 承認後の段階をサブエージェントに任せる流れの時間を測った（`measure/delegation/`。任せる流れは平均 9.9 分、同じセッションで続ける流れは平均 4.2 分）。流れは変えていない。

### v2.6.0

- **作業の決まり（追加スキルの種類 `workflow`）を足した。** GitHub・オンプレの GitLab・Redmine と Git で、要件定義を始めるときに issue を作るか紐付けて `docs/active_issue` に書き、issue のブランチを作る。確認の 2 回のあとと設計のあとに文書をコミットして issue に確認の記録を書き、実装中は tasks.md の 1 件ごとに issue 番号つきでコミットし、実装後レビューのあとにプルリクエストを作る（Redmine はチケットに書き込む）。マージは人がする。`isdd-setup` が `commit-msg` フックで issue 番号の無いコミットを拒否する。見本は `extensions/isdd-ext-github`・`isdd-ext-gitlab`・`isdd-ext-redmine-git`。
- **設定値の仕組みを足した。** 組織の既定値を設定スキル（種類 `settings`）で配り、プロジェクトの `docs/isdd_settings.md` で変える。設定スキルは `parent` で何段にも重ねられ、上の段は値を固定できる。設定名を決められるのは本体と手順を持つ追加スキルだけ。値は `isdd_settings.py` が決める。
- **設定を作るスキル `isdd-settings` を足した（スキルは 6 本）。**
- **読み手の切り替え（設定値 `reader`）を足した。** `非IT技術者` のとき、問いと報告に用語の説明・なぜ聞くか・費用と運用の手間・設計の判断の背景を足す（`hearing-rules.md`「読み手に合わせた説明」）。既定は `IT技術者`。
- **`isdd-reverse-engineering` が追加スキルを読むようにした。** v2.5.0 では読んでいなかった。
- 見本 `extensions/isdd-ext-zscaler/` を消した。
- 作業を途中でやめる流れ（issue・ブランチ・作業中の印の片づけ）は入れていない。

### v2.5.0

ユーザーの手間（往復と、段階ごとのセッションの切り替え）を減らした。使い方が変わるので、更新する前に「v2.4 系から更新する」を読むこと。要件定義書と設計書の章の番号と、これまでの記載内容は変えていない。足したのは、要件定義書の末尾の「確認の記録」と、画面を持つシステムの画面イメージ（4-5）の 2 つ。以前の版で作った文書は、そのまま使える。

- **ユーザーが止まって確認する回数を 2 回にした。** 1 回目は要件定義書を読んで確認し、2 回目は設計の判断（技術選定、E2E の実行手段、連携ライブラリの採否、モック方式）を案から選ぶ。承認された判断は `.history/[日付]-[タスク名]/design_decisions.md` に書く。そのあとは、設計、tasks.md、実装、実装後レビューまで止まらずに進む。これまでは、要件の確定、技術選定、残りの設計の判断、仕様、実装と正本の 5 回で止まっていた。
- **承認のあとの段階を、サブエージェントに実行させる。** 設計、実装、実装後レビューを、段階ごとに空の文脈のサブエージェントに任せる（`subagent-delegation.md` の「段階の実行を任せるとき」）。セッションを手で切り替える案内はやめた。サブエージェントはユーザーに質問できないので、判断が要ることは問いとして返し、元のセッションがユーザーに聞く。
- **実装後レビューは、未マッピングが無ければ承認を求めずに終える。** 未マッピングの行、設計に無い設計要素、要件の除外が出たときだけ止まって聞く。
- **開始時の 2 問をやめた。** 既存ソースコードの有無と isdd の文書の有無はエージェントが調べ、外部連携の有無は業務の問題の問いと同じ応答で聞く。
- **推奨以外の案が選ばれたときの聞き直しをやめた。** 選択肢の問いに「推奨以外を選ぶときは、理由を一言添えてください」と添え、選ばれた案に従う。要件定義書への記録（「ユーザーの選択（理由: …）」「ユーザーの選択（理由は特に無い）」）は変えていない。計測で、聞き直しの答えを受けて要件定義書にある決まりを消した例があったため。
- **すべての問いを、選んで答えられる形にした。** 事実を聞く問い（対象業務、あるべき姿、現状、見込み効果、連携先の情報）にも、依頼文から推測した案を並べ、最後の案を「その他」にする。推奨は必ず先頭の案（A）に置いて「（推奨）」と付けるので、「すべて A」と答えれば推奨どおりになる。選択肢を示して選んでもらう専用の機能が実行環境にあれば、それを使う（機能の名前は実行環境ごとに違うので、規則には書かない）。推奨以外が選ばれて作業が大きく増えるときは、次の応答の先頭に、選ばれた中身と増える作業を太字で 1 行書いてから進む。対話で試したときに、推奨が先頭に無い問いに「A」と答えて外部連携ありになった取り違えがあったため。eval に、問いの形を機械的に数える採点（`evals/_graders/question_form.py`）と、記号だけで答える場面（`req-answer-by-letters`）を足した。
- **聞かなくてよいことは、聞かずに決める。** 聞かずに決めてよい項目を表で固定した（業務フロー、業務の範囲、担当者、コマンド名、成功時の終了コード、データを保存しないシステムでの繰り返し実行、入力を受け付けないシステムでの余計な引数、依頼に言葉どおりに書いてある文言、外部連携の有無、既存コードの有無）。決めたものは「1-2. 依頼に無く自分で決めた項目」に理由つきで書く。表に無い項目（業務課題と見込み経営効果、保存するデータ、認証と個人情報、入力や失敗時の扱い、連携先の情報、技術制約など）は聞く。当初は 2 つの条件でエージェントに判断させていたが、Haiku が業務課題を自分で決める回があったので、項目を名前で固定した。「Hello World を出すだけ」の依頼に 13 問を出していたのを受けた変更で、同じ依頼の評価の場面では、問いが業務の問いと技術制約だけになった。業務フローを聞かずに書いたときは、1-2 に「業務フロー」の行を必ず足す。eval に `req-small-request` を足した。
- **要件定義書を読んでから承認するよう誘導する。** 要件定義書（変更要件定義書を含む）の末尾に「確認の記録」の節を置き、チェック欄を 1 つ付ける。承認を求める応答で、文書を開いて読み、チェックを入れてから承認と答えるよう頼む。チェックが無いまま承認と言われたら、エージェントは黙ってチェックを入れず、要件定義書の全文（表も図のコードもそのまま）を会話に出し、次の返事で承認を受けてから代わりに入れる。`rq_integrity_checker.py` は記録の状態を出力し、`--require-confirmed` で未チェックを問題にする。以前の版で作った、節の無い文書は問題にしない。設計書は読んでもらわなくてよい。
- **画面を持つシステムでは、画面イメージを承認の前に作る。** 要件定義書の「4-5. 画面一覧」に、画面ごとの画面イメージ・要素・入力項目・表示項目・エラー時の見え方・画面遷移図を書き、設計書はそれをそのまま写す。ユーザーが要件定義書を読むだけで画面を確かめられるようにするため。
- **要件定義書の確認と、設計の判断の承認を、2 回の応答に分けた。** 同じ応答に並べると、要件定義書を読む依頼のすぐ下に設計の案が出て、読む前に選ぶ形になっていた（対話で試して分かった）。設計の判断の案は、要件定義書の確認が済んでから調べて出す。
- **実装完了チェッカーが、Python 以外の E2E のファイル名を数えなかった不具合を直した。** `implementation_completeness_checker.py` は言語ごとの名前の型を並べていて、Node.js の `test_*.js` が無かった。言語を問わない型（`test_*.*`、`*_test.*` など）にした。補助のファイルや結果のフォルダだけでは合格にしない。対話で Web 画面の題材を試して見つかった。
- スキルの本文から、特定の実行環境のツール名（選択肢を出すツール、スキルを起動するツール）を消した。
- **選択肢の表を 3 列にした。**「案 / 内容 / 影響」と推奨。5 軸の点数から出す複雑さ（C=1〜5）はやめた。
- **自己レビューの重複を減らした。** 要件と設計のレビューから、網羅性チェックをもう一度確かめる項目を外した。
- **追加スキル（`isdd-ext-*`）で、環境情報と連携先の知識を足せるようにした。** `isdd-spec` と `isdd-build` が開始時に `isdd_ext_list.py` で探して読む（`extension-rules.md`）。見本は `extensions/isdd-ext-zscaler/`。eval に、環境情報ありと連携先の知識ありの 2 場面（`ext-environment`、`ext-connector`）を足した。
- **追加スキルを作るスキル `isdd-extension` を足した（スキルは 5 本）。** 調査レポートから連携先の知識を起こす、聞き取りから環境情報を作る、の 2 つの入口を持ち、`isdd_ext_check.py` で書き方と値の混入を確かめる。eval は `evals/isdd-extension/`（2 場面）。
- `isdd-spec` の最初の応答で、作りたいもの（依頼に無いとき）・対象業務・あるべき姿・現状・外部連携の有無をまとめて聞く（業務課題までの往復が 3 回から 2 回になる）。
- eval: 開始の判定の 4 場面（`req-start-*`、`creq-start-external`）を、問いに答える形から、エージェントが自分で調べる形に作り直した。承認後の自動実行の場面（`flow-auto-after-approval`）を足した。依頼だけで始める場面には空の fixture を指定した（指定が無いと fixture 全体が作業場所に置かれ、既存コードがあるように見えるため）。

### v2.4.0

#### 更新時の注意

- 「v2.3 系から更新する」の手順で入れ直し、`isdd-setup` を再実行する。受け入れ判定が厳しくなったので、これまで合格していたプロジェクトが「未実行」「未検証」になることがある。

#### 受け入れ判定の誤合格を直した

- **`DS-TS` を対応表の行ごとに判定する。** これまでは 1 つの `DS-TS` に結んだ行をまとめて「合格が 1 件以上、失敗なし」で合格にしていたので、結果の無いテストやスキップしたテストがあっても合格になった。行ごとに判定し、1 行でも結果が無いか skipped があれば「未実行」にする。
- **鮮度を結果ごとに見る。** これまでは全 XML のうち最新の時刻 1 つで判定していたので、古い合格の XML に無関係な新しい XML を足すと合格になった。testcase を出した XML の時刻で判定し、同じ testcase が複数の XML にあれば新しいほうを使う。

#### 検証の対象を広げた

- **除外要件（設計書 11-1）も受け入れ判定の対象に残す。** 「他の要件の設計で実現済み」として設計から外しても、要件を確かめる義務は残る。除外した要件を確かめるシナリオは除外せず、吸収先の設計を確かめる `DS-TS` に対応させる（`requirement-exclusion.md` の 5）。
- **データ・運用・非機能の要件（`RQ-DT`・`RQ-OP`・`RQ-NF`）を「要件ごとの実装済み判定」に全部出す。** E2E で確かめるものは第 7 章の「検証する要件ID」か第 11 章で `DS-TS` に対応させ、自動テストで確かめられないもの（復旧の演習、本番の設定など）は設計書の新しい節「8-5. テスト以外で確かめる要件」に確認方法・確認結果・確認日を書く。表には「確認済み（手動）」「未確認（手動）」「検証方法なし」と出る。未確認と検証方法なしは `--strict` を失敗にせず、実装後レビューがユーザーに示す。

#### 不具合修正を、要件を変えずに扱えるようにした

- **`isdd-spec` が不具合の依頼を切り分ける。** 変更フローで依頼が不具合の報告のとき、起きるはずだった動きを定めた既存の要件を探す。要件があり、今の動きがそれを満たしていなければ、新しい要件を足さず、既存の要件 ID を引用した不具合の記録（`.history/[日付]-fix-[名前]/bug_report.md`）を書く。原因が設計なら変更設計書も書き、原因がコードなら文書は変えない。定めた要件が無い（要件の欠け）か、要件どおりに動いていて困る（要件の誤り）場合は、これまでどおり要件を変える変更フローで進める（`spec-bugfix.md`）。
- **再現するテストを必ず足す。** 不具合の記録に、直す前に落ちて直したら通るテストを書き、`isdd-build` がそれを既存の `DS-TS` の行として対応表に足す。受け入れ判定が合格していたのに不具合があったのは、テストが見逃していたため。
- **チェッカー。** `rq_integrity_checker.py` は「不具合の記録」の見出しを持つ文書を見分け、`--base docs/requirements.md` を付けると、引用した要件 ID が正本に無い場合をエラーにする。`trace_map_checker.py` と `acceptance_checker.py` は、変更のディレクトリに `bug_report.md` だけがある（設計を変えない）場合、正本だけで判定する。

#### `isdd-build` と `isdd-spec` の指示の直し

- `isdd-build`: 「実装だけ」と頼まれたあとに「進めてください」のような一般的な返事を受けたときは、実装の残りだけを片づけ、実装後レビューは頼まれていないと 1 行で答えて止まる（何をするかを書いていなかったので、正本の反映まで進むことがあった）。
- `isdd-spec`: 業務・あるべき姿・現状・業務課題・見込み経営効果をまとめて答えられたら、確かめ直しの応答を挟まず、同じ応答で次の問い（依頼に無い決め事の問いを含む）を出す。承認を求める報告の「依頼に無く自分で決めた項目」の表は、見出し行を文書と同じ 4 列にする。

#### 依存のない質問を、章や件数で分けずにまとめて出す

依存が無いのに応答を分けていた 3 か所を直した。往復の回数が減る。

- **業務課題を決める段階。** これまでは 1 問ずつ順に聞いていた。対象業務・あるべき姿・現状を 1 回で、取り組む業務課題と見込み経営効果を次の 1 回で聞く（課題の候補は問題が決まらないと示せないので、ここだけ分ける）。
- **要件のヒアリング。** 章（機能、画面・出力、業務ルール、データ、非機能、運用、テスト用利用シナリオ）ごとに応答を分けない。依存の無い問いを全章ぶん 1 回で出し、章を小見出しにして並べる。前の答えで選択肢が変わる問いだけを次の応答に回す。
- **実装後レビューの未マッピング。** 1 件ずつ聞くのをやめ、一覧の下に行ごとの問いを番号付きで並べて 1 回で聞く（設計中の未マッピングの聞き直しも同じ）。

#### 規則の食い違いを直した

- `build-implement.md`: 外部連携のモックの実装は対応表に載せず、E2E のテスト関数は `DS-TS` の行で結ぶ、と書き分けた（「モックとテストは対応表に載せない」が対応表の規則と食い違っていた）。
- `skills/isdd-spec/evals/evals.json` の 4 番: 変更設計の段階では正本を変えない、に統一した。

### v2.3.1

- ライセンスを CC-BY-4.0 から MIT License に変更。リポジトリ直下に `LICENSE` を置き、各スキルの直下にも複製する。スキルの手順とチェッカーの中身は v2.3.0 と同じ。

### v2.1.0

#### 更新時の注意

- スキルの構成が変わった。「v2.0 系から更新する」の手順で全スキルを入れ直し、旧スキル 8 本を消す。
- v2.0 系で作った文書（長い設計 ID、`RQ-EX-USE-*`）はそのまま使える。

#### 構成の変更

- **スキルを、人が確認・承認する区切りでまとめた。** 要件定義・変更要件定義・外部連携の事前確認・外部連携の詳細調査・設計・変更設計の 6 本を `isdd-spec` に、実装と実装後レビューの 2 本を `isdd-build` にまとめた（10 本 → 4 本）。小さな変更のつもりでも大きな変更になりうるので、基本の流れ（業務課題 → 要件 → 設計 → 実装 → 実装後レビュー）は変えず、スキルをまたぐ手間だけを減らした。`isdd-spec` は段階の案内役の SKILL.md と、段階ごとの手順（`spec-requirements.md`・`spec-external.md`・`spec-design.md`）からなり、既存の成果物から途中再開できる。`isdd-build` には「実装だけ」「実装後レビューだけ」の入口がある。
- **外部連携を段階の境界で分けた。** 要件の段階では、ヒアリングを連携先ごとに 1 回にまとめ、接続テスト・スキーマ取得・仕様の調査・要件との突き合わせだけを行う（調査レポートと整合確認レポート、`.env.example`）。連携ライブラリの採否とモック方式は設計の段階でユーザーの承認を得て決め、設計 ID を振る。連携ライブラリ・モック・E2E のコードは `isdd-build` が作り、対応表に載せる。v2.0 では設計の前にコードを作り、ライブラリ選定（設計の判断）を要件の段階で決め、モック方式を要件 ID（`RQ-EX-USE-*`）で表していた。
- **独立した質問はまとめて出す。** `hearing-rules.md` を「依存のある問いは 1 問ずつ、独立した問いは番号を付けて 1 回の応答でまとめて出す。どちらも選択肢の表と推奨を付ける」に変えた。開始ゲートの 2 問もまとめて出す。

#### 変更

- **設計 ID を短くした。** 形を `DS-[種類]-[要素名]` にし、要件の略称を末尾に付けない。要件との対応は設計書の第 11 章「要件と設計の対応表」だけに書き、各章の表の「対応要件ID」列をやめた。要件を差し替えても中身の変わらない設計要素の ID は変えず、対応表の行だけを変える。v2.0 の長い ID も有効。
- `rq_ds_link_checker.py` は、対応を「要件と設計の対応表」の章の表だけから読み、設計 ID の名前からの推定をやめた。設計書のほかの章に現れる設計 ID が対応表に無い場合と、対応表の章が無い場合を問題として報告する。
- `install.sh` が v2.0 系のスキル 8 本を `.agents/skills/` から消す。
- eval を `evals/isdd-spec/`（15 場面）と `evals/isdd-build/`（9 場面）に移した。開始ゲートの問いをまとめて出すか、外部連携のヒアリングを業務課題の後に 1 回で行うか、外部連携の段階でコードを作らないか、設計 ID が短いかを採点に足した。
- **追跡の見方を 3 つに分けた。** 前向き（要件が実装されたか）は要件のテスト用利用シナリオ → 設計書 8-2 の `DS-TS` → `e2e/` のテスト関数の線で見る（対応表に `DS-TS` の行を書けるようにし、`e2e` があるのに 8-2 の `DS-TS` が無ければ警告）。後ろ向き（設計に無いコードが無いか）は対応表で見る（粒度を設計書第 7 章で `function` / `class` から選べるようにし、`class` では公開関数の登録を求めない）。設計の構造は新しい `dependency_checker.py` で見る（第 7 章の「依存の規則」を `scripts/isdd/dependencies.json` に書き写し、`check.sh` が import を確かめる。層の越境や、連携ライブラリを通さない外部 API の呼び出しをエラーにする）。
- `trace_map_checker.py` は、設計書第 7 章で `DS-MD` と同じ行に書いた「実現する設計 ID」（`DS-IF`・`DS-BT`・`DS-EV`・`DS-SC`）が対応表に無ければ警告する。外部連携ラッパーの `DS-IF` が未実装でも気づけなかった穴を塞いだ。
- 設計の承認を 2 回にまとめた（技術選定 → E2E の実行手段・連携ライブラリ・モック方式・要件の除外を 1 回で）。第 5 章の SOLID 適合表をやめ、責務を 1 文で書く。逆引きでは KPI と経営効果を「不明（理由）」で閉じてよい。
- 文言の矛盾を直した: 別の変更が `docs/active_change` にあれば isdd-spec の開始時に止まる、外部連携の既存ライブラリ調査は言語が未定なら設計の技術選定後に行う、isdd-reverse-engineering も `scripts/isdd/VERSION` を比べる、「設計スキル」「実装スキル」の総称を段階名に置換、など。

### v2.0.1

#### 更新時の注意

- 変更フローの正本への反映を、変更設計の確定時から実装の後に戻した。v2.0.0 の `isdd-change-design` で正本へ反映済みの変更は、`isdd-post-implementation-review` が二重に反映しない。
- `scripts/isdd/check.sh` の中身が変わるので、`isdd-setup` を再実行する（各スキルが `scripts/isdd/VERSION` の食い違いを見つけて案内する）。

#### 変更

- **正本は実装済みの仕様だけを持つ方式に戻した。** v2.0.0 では変更設計の確定時に正本を書き換えていたため、実装をやめたり途中で止まったりすると、作っていない仕様が正本に残った。`isdd-change-design` は正本を書き換えず、変更のディレクトリを `docs/active_change` に書く。`isdd-post-implementation-review` が実装の後に変更要件定義書と変更設計書を正本へ反映し、`docs/active_change` を消す。
- `trace_map_checker.py` に `--active-change` を追加。ポインタファイルがあれば、そこに書かれた変更の `change_detail_design.md` を正本に重ねて判定する（有効な設計 ID は「正本 ＋ 変更設計書 − [削除]」）。[削除] にした設計 ID が対応表に残っていれば警告にする。`isdd-setup` が生成する `check.sh` はこのオプションを付けて呼び、`AGENTS.md`・`CLAUDE.md` の規則ブロックにも進行中の変更の読み方を足した。
- `rq_ds_link_checker.py` に `--base` を追加。変更要件定義書と変更設計書を検査するとき、変更設計書が参照する既存の要件（変更要件定義書に無い `RQ-*`）を正本で解決し、未定義参照にしない。
- `design-tasks-rules.md` の変更設計固有の固定タスクを「正本反映の確認タスク」から「進行中の変更の登録確認タスク」に変更。
- `isdd-external-research` の要件整合チェックで、変更フローの反映先を変更要件定義書と明記（正本を書き換えると読めたため）。
- 全スキルの SKILL.md に `compatibility`（Python 3.9 以上と bash）を追加。Python 3.9・3.10・3.12・3.14・3.15 で単体テストが通ることを確かめた。複数の版でテストする `tools/test_pythons.sh` を追加。
- GitHub Actions（`.github/workflows/skills-sync.yml`）を削除。複製の一致は `install.sh`・`evals/run-all.sh` が、単体テストは `tools/test_pythons.sh` が確かめる。

### v2.0.0

#### 更新時の注意

- `gh skill update` だけでは `isdd-setup` が入らず、廃止した `isdd-common` が残る。「v1.0.14 以前から更新する」の手順で入れ直す。
- v1.0.14 で作ったプロジェクトは、「v1.0.14 で作ったプロジェクトを使い続ける」の手順で対応表に移る。

#### 新規追加

- `isdd-setup` スキルを新規追加。チェッカーを `scripts/isdd/` に複製し、`check.sh` と pre-commit を生成し、`AGENTS.md` と `CLAUDE.md` に規則を追記する。応答終了時のフックはエージェント自身に自分の環境向けに作らせ、作れない環境では作らない。
- `trace_map_checker.py` を追加（現在の正本は `shared/scripts/`）。詳細設計書・対応表・コードの 3 者を突合し、壊れた参照をエラー、未登録を警告として報告する。
- `isdd_setup.py` を追加（現在の正本は `shared/scripts/`）。
- `trace-map-rules.md` を追加（現在の正本は `shared/references/`）。対応表の書式・粒度・チェック規則。
- `evals/run-all.sh` に `claude` モードを追加。Anthropic API（BYOK）で Haiku を既定に回し、失敗した eval だけ同じモデルで 1 回再試行する。当初あった Sonnet への昇格は、「Haiku で落ちたらスキルの質が悪いと判断する」方針に合わせて削除（`WAZA_CLAUDE_MODEL_SECONDARY`・`WAZA_CLAUDE_ESCALATE` を廃止、`WAZA_CLAUDE_MODEL_PRIMARY` は `WAZA_CLAUDE_MODEL` に改名。旧名も読む）。
- `evals/install-copilot-cli.sh` を追加。waza 同梱の Copilot ランタイム（1.0.85）は Haiku 5.5 に旧式の思考設定を送って 400 になるため、新しい Copilot CLI を `evals/.copilot-cli/` に入れて `run-all.sh claude` が自動で使う。

#### 構成の変更（スキルの書き方の見直しと共通部分の共有方式）

- **共通スキル `isdd-common` を廃止し、共通ファイルを各スキルに同梱する方式に変更。** 兄弟スキルを `.agents/skills/isdd-common/...` で参照する方式は Agent Skills の仕様の外で、スキルを 1 つだけ入れた場合や置き場が違う場合に壊れた。正本を `shared/` に移し、`tools/build_skills.py` が `shared/manifest.json` の一覧どおりに各スキルの `references/` と `scripts/` へ複製する。複製はコミットし、`gh skill publish` と `install.sh` で中身が一致する（`install.sh` は `--check` で不一致なら止まり、スキル単位で過不足なく展開し、旧版の `isdd-common` を削除する）。
- **チェッカーの実行元を一本化。** 要件・設計のチェッカー（`rq_*.py`）は各スキルの同梱版を実行し、コードのチェッカーはプロジェクトの `scripts/isdd/` の複製を使う。`isdd_setup.py` は `rq_*.py` を複製しなくなり、旧版の複製を削除し、版を `scripts/isdd/VERSION` に記録する。各スキルは VERSION と自分の版を比べ、違えば `isdd-setup` の再実行を案内する。
- **最近のモデル向けに指示の書き方を見直し。** 役割指定（「あなたは〜として振る舞う」）を目的の文に置き換え、「必ず」「絶対」「禁止」などの強調（SKILL.md で計 135 か所）を、本当に変わらない規則だけ平叙文で残して理由を添える形に変更。description を「何をするか＋いつ使うか＋使わない場面」で書き、二重の「必ず使うこと」を削除（isdd-requirements と isdd-change-req の守備範囲を明記）。
- **共通部分を reference に集約。** ヒアリングのルール（2 系統に分かれ三重に書かれていた）を `hearing-rules.md`（旧 `hearing-complexity-rules.md`）に統合。最小設計と要件除外ゲート、設計から要件へのフィードバックを `requirement-exclusion.md` に、`.env` の扱いを `external-credentials.md` に、サブエージェントへの委譲を `subagent-delegation.md` に切り出した。作成後のレビューの共通項目は `document-rules.md` に置いた。reference から別の reference のパスを指す記述を無くし、参照を SKILL.md から 1 段にした。`isdd-reverse-engineering` が別スキルの本文（レビュー手順、完全性制約）に依存していた箇所を reference の参照に置き換えた。
- **要件定義書と詳細設計書の章立ての過不足を見直し。**
  - 問題（業務のあるべき姿と現状のギャップ）と課題（問題を解決するために取り組むアクション・テーマ）を定義し、業務章を「業務の問題」「業務課題一覧（`RQ-BK`）」「見込み経営効果」に組み直した。見込み経営効果に新しいカテゴリ `RQ-EF` を設けた（業務課題に結びつける。設計 ID の対応は求めない）。
  - 要件定義書に、システムの形態（GUI / CUI / Web API / バッチ）、帳票・出力ファイル（3-1）、業務ルール（3-2）、外部連携の表（3-3）、データ要件一覧（4-1）、データ項目（4-2）、検索列を足した CRUD テーブル（4-3）、状態遷移（4-4）、運用要件の章（第 6 章、`RQ-OP`）を追加。画面一覧に対応業務課題 ID 列を追加し、利用者の種別・アクセス経路・SSO を非機能要件（ID 付き）に移した。
  - 設計 ID にテスト（`DS-TS`）と運用（`DS-OP`）を追加し、要件カテゴリごとにどの設計 ID で受けるかの対応表を `id-definitions.md` に置いた。従来はテストシナリオ・非機能・運用の要件を受ける設計 ID が決まっておらず、`rq_ds_link_checker.py` の対応チェックをモデルが場当たり的に合わせていた。
  - 設計書に、トランザクションと排他制御（3-2）、状態遷移（3-3）、インターフェース仕様（入力・バリデーション・出力・エラー）、認証・認可・監査ログ、設定値・環境変数の一覧、バックアップ、障害対応、除外要件（11-1）を追加。E2E の記述を第 8 章に統合し、旧第 11 章を廃止（対応表は第 11 章になった）。ネットワーク構成図はネットワーク越しの通信がある構成だけにし、API の経路の `/api/` の決め打ちをやめた。
  - `rq_ds_link_checker.py` は設計書の「除外要件」節にある要件 ID に対応を求めないようにし、`RQ-EF` を業務コンテキストとして扱う。`rq_integrity_checker.py` は `RQ-EF` を有効なカテゴリにした。
- **共通の参照ファイルの食い違いと抜けを見直し。**
  - 除外要件は「他の要件の設計で実現済みの要件」に限り、実装できない・矛盾する要件は要件そのものを直す。変更設計では除外要件（11-1）を正本の設計書にも書き写す（書き写さないと正本どうしのチェックで未マッピングになっていた）。
  - 対応表に載せなくてよい設計 ID（`DS-SC`・`DS-TS`・`DS-OP`・`DS-EV`）を明記。モック方式 ID は要件定義書 3-3 に業務課題つきで書き、`DS-TS` で受ける。要件 ID を差し替えたら、旧略称を持つ設計 ID と対応表の行も差し替える。`RQ-UI` の命名規則を帳票・API にも合わせ、FT・UI・EX・OP の採番手順を追加。
  - 要件定義書の非機能要件に可用性と移行性を追加し、設計書の運用設計にデータ移行と可用性の項目を追加。
  - ヒアリングの確認項目を GUI だけでなく CUI・Web API・バッチにも広げた。推奨より複雑な案が選ばれたときは、最小案との違いをもう一度示したうえでユーザーの選択に従い、理由を要件に記録する（従来はエージェントが最小案で確定していた）。
  - tasks.md の各タスクに実装する設計 ID を書き、単体テスト・結合テストの全件通過を固定タスクに追加（実装スキルの完了条件にも追加）。設計の網羅性チェックにシステム構成・コード設計・外部連携の確認項目を追加。
  - 接続テストは検証用アカウントか読み取り専用の権限で行い、`.gitignore` の確認と使い捨て環境の片付けを追加。文書のレビュー項目に mermaid の構文を追加。サブエージェントの結果は元の資料と突き合わせてから使う。
- **eval とテストの拡充。**
  - eval の fixture を新しい章立てに作り直し、新しい章（業務の問題、見込み経営効果、帳票、業務ルール、運用要件、テストと運用の設計 ID、除外要件、tasks.md の決まりなど）を採点するグレーダーを追加。チェッカーを「実行したか」だけでなく、採点の中で再実行して「合格したか」を見る。
  - 新しいタスク: 開始ゲートの分岐（isdd-requirements 3 本、isdd-change-req 1 本）、技術選定の承認前に止まる、除外要件の記録と正本への書き写し、チェッカーの版の食い違い（isdd-traceable-coding・isdd-post-implementation-review）、設計に無い機能を頼まれたら止まる。isdd-external-precheck と isdd-external-research の eval を新設（検証用の SQLite を連携先にする）。
  - チェッカーと複製スクリプトの単体テスト（`tests/`、45 件）を追加し、CI で実行する。
  - ヒアリングの作法を会話で採点するタスクを追加。Haiku が選択肢の複雑さを示さない、複雑な案が選ばれても確認しない、ユーザーが述べていない理由を作って要件に書く、の 3 点が見つかったため、質問する 5 スキルの本文に選択肢の表の形を直接書き、複雑な案が選ばれたときの手順と理由の書き方（「ユーザーの選択（理由: …）」）、網羅性チェックの確認項目を足した。事前確認の `.gitignore` の規則は、追加を依頼しつつ接続テストを止めない形にした。
  - `rq_ds_link_checker.py` が、要件定義書に無い要件 ID を設計書が参照していても合格していた不具合を修正（未定義参照として報告する）。ファイルが無いときに理由を表示するようにした。
- 実装に無い「ID 重複一覧」の記述（isdd-requirements・isdd-change-req・isdd-traceable-coding）を削除。
- `isdd-change-design` の事前確認から「既存コードがあれば先に isdd-reverse-engineering」を削除（変更フローでは既存コードが常にあり、逆引きの完了後は変更要件定義へ進むため矛盾していた）。
- `isdd-post-implementation-review` は `scripts/isdd/check.sh` が無ければ先に `isdd-setup` を実行する（`trace_map_checker.py` を直接呼ぶ代替経路を削除）。
- `skills/gen_eval_metadata.py` を `tools/` に移動（公開対象の `skills/` にスキル以外のファイルを置かない）。
- `evals/run-all.sh` の事前検査を、eval が SKILL.md を挙げたスキルのファイルをすべて列挙しているかの確認に変更し、開始時に `build_skills.py --check` を実行する。

#### 変更

- **コードに ID を書かない方式に変更。** `isdd-traceable-coding` はトレーサブルコメントの付与をやめ、設計 ID とコードの対応を `docs/trace_map.md` に記録する。`trace_comment_coverage_checker.py` を削除。
- **変更フローの正本反映を `isdd-change-design` の完了時に移動。** 対応表チェック（`check.sh`）は `docs/detail_design.md` だけを読むため、変更設計の設計 ID が正本に無いまま実装すると全行がエラーになり、`--strict` 0 件の完了条件に到達できなかった。変更設計の確定時に変更要件定義書と変更設計書を正本へ反映し、`.history` 配下は変更の記録として残す。`isdd-post-implementation-review` の変更要件反映は反映漏れを拾う安全網に位置づけを変更。`design-tasks-rules.md` の変更設計固有タスクは「正本反映の確認タスク」に変更。
- **`isdd-reverse-engineering` が正本確定まで行う方式に変更。** 従来は `isdd-post-implementation-review` を呼んで正本を確定していたが、同スキルは「実装起因の差分のみ」を対象と宣言しており、対応表が無い段階で `check.sh --strict` を要求するなど初回導入とは噛み合わなかった。逆引きスキル内で `docs/proposals.md` を正本へ書き出し、`rq_integrity_checker` と `rq_ds_link_checker` を通してから `isdd-setup` と対応表作成へ進む。完了後の次のステップは `isdd-requirements` ではなく `isdd-change-req`（`isdd-requirements` の開始ゲートも同じ案内に変更し、循環を解消）。
- **実装完了条件を実行形態に応じて切り替える方式に変更。** docker compose・Playwright `v1.59.0`・README の「初期ユーザー」・E2E の mock モードを無条件に要求していたが、CLI や認証の無いアプリでは成立しない。`isdd-setup` が詳細設計書の実行形態・認証・外部連携を `scripts/isdd/completeness.json` に記録し、`implementation_completeness_checker.py` はそれに従って docker compose と「初期ユーザー」の要否を決める。`design-chapters.md` 第 9 章・第 11 章、`design-tasks-rules.md` の固定タスク、`isdd-traceable-coding` の完了判定を条件付きに変更。E2E のツールは第 1 章と同じ手順で選ぶ。
- **`trace_map_checker.py` の対応言語を拡張。** Python・TypeScript / JavaScript・Java・Go は記号まで確認し、C#・Ruby・PHP・Kotlin・Swift・Rust・C / C++ などはファイルの存在だけ確認する（`::名前` の行は確認対象外として数える）。TypeScript / JavaScript はアロー関数と `export const` の関数も拾う。従来は 5 言語以外のファイルが全行「ファイルが見つかりません」のエラーになっていた。
- `rq_ds_link_checker.py` が問題検出時に終了コード 1 を返すように変更（従来は常に 0 で、フックや CI で機械判定できなかった）。無効化済みだった重複チェックの残骸と、スキル本文・README の「重複一覧」の説明を削除。
- `rq_integrity_checker.py` が [追加] / [削除] を含む文書を変更要件定義書と判定し、RQ-BZ の存在確認を省くように変更。変更のない業務章を「変更なし。参照」と書いた変更要件定義書で「RQ-BZ-* が 1 件も見つかりません」と誤判定していた。
- `trace_map_checker.py` が対応表の表の終わりで読み取りを止めるように変更。同じファイル内の凡例などの表を対応表の行として読み、書式エラーにしていた。
- `evals/run-all.sh` の `.env` 読み込みを、設定済みの環境変数を上書きしない方式に変更。コマンド行で指定した環境変数が `.env` の値に負けていた。
- 各 `eval.copilot.yaml` の `timeout_seconds` を 1800〜6000 秒から実測の約 3 倍（600〜900 秒）に短縮。Claude での eval 実行中に実行基盤が 2 回固まり、放置すると 50〜100 分待つ設定だったため。ローカルモデル向けには `run-all.sh local` が `WAZA_LOCAL_TIMEOUT_SCALE`（既定 10）倍の一時ファイルを作って実行する。
- Haiku の eval で 1 回目に落ちた 2 件を受けて、`design-chapters.md` に「12. 要件と設計の対応表」の章を追加（`rq_ds_link_checker.py` が対応の根拠にする表を設計書の必須章にした）。`isdd-post-implementation-review` の手順 5 に「未マッピング一覧」の表の列と、該当なしでも表を出す規則を追加（一覧を文章で済ませて採点に落ちたため）。
- サブエージェント `code-structure-analyzer`・`external-research-investigator`・`db-schema-extractor` の起動指示を削除。定義ファイルがリポジトリに無く、存在しないエージェント名の起動指示になっていた。「サブエージェント機能があれば汎用のサブエージェントに次の指示で委譲し、無ければ本体で実施する」に書き換え、渡す指示文をスキル本文に置いた。
- `isdd-external-research` に残っていた旧方式（コードへの ID コメント付与、仮 ID コメントの確認）を削除し、`external/[システム名]/src` を対応表の対象に含めることを `trace-map-rules.md` に明記。引き継ぎ先の見出しを `isdd-design` / `isdd-change-design` に修正。
- `hearing-complexity-rules.md` の「MVP 適合性」を「最小案との関係」に改め、同じファイル内の「MVP という語をユーザーに伝えない」との矛盾を解消。
- `isdd-requirements`・`isdd-change-req` の「事前確認」節が開始ゲートと同内容だったため削除し、ペルソナ文を冒頭へ移動。`isdd-change-req` の技術制約の記録先を変更要件定義書に修正。誤字（「片恋」「基本方针」）を修正。`design-chapters.md` の見出しレベルを揃え、`document-rules.md` に起動・テスト実行コマンド 1 行はコード例に当たらないことを明記。
- `isdd-reverse-engineering` は既存コードに一切手を入れず、対応表を作る方式に変更。
- `isdd-post-implementation-review` の入力に対応表を追加。対応表の警告（スキルを使わずに足されたコード）を未マッピング一覧に取り込む。
- `isdd-post-implementation-review` の変更要件反映で、ID 表の差し替えだけでなく両文書を全章通読し、旧仕様を前提にした本文（データ章の説明、旧関数名、用語定義）を書き換えることを必須化。Haiku 5.5 の eval で本文の残置が検出されたため。
- `design-chapters.md` の第 1 章・第 3 章から製品名の既定値（Python、Streamlit、Vue + FastAPI、SQLite、PostgreSQL）を削除し、判断軸と選定手順に置き換え。候補ごとのインターネット調査と出典・確認日の記録、ユーザー承認を必須化。調査できない環境では止まって報告する。
- `requirements-chapters.md` に「1-1. 技術制約」を追加。既存コードベース・配備先・チームの技術・ライセンスとコスト・性能と規模を要件定義で確認する。
- `document-rules.md` に ID の書き方を追加。ID は表の専用列に書き、本文と図には書かない。
- `design-tasks-rules.md` の固定タスクに isdd-setup 導入確認と対応表更新を追加。
- `implementation_completeness_checker.py` に `docs/trace_map.md` の存在確認を追加。
- 全 eval の fixture から ID コメントを除去し、対応表を追加。グレーダーを対応表方式に変更。

### v1.0.14

#### 変更

- 全スキルの SKILL.md に「次のステップ」セクションを追加。完了報告時に次に使うべきスキルを提案するよう統一。外部連携の有無によって分岐する提案（`isdd-external-research` 経由）も明記。
- `isdd-post-implementation-review` の「次のステップ」を拡張。未整合がゼロになった場合に確定成果物（`docs/requirements.md`・`docs/detail_design.md`・実装ソース・`e2e/`）の利用方法と次の開発サイクルの開始方法をユーザーへ案内する。
- `isdd-reverse-engineering` に必須完了条件ブロックを追加。`rq_ds_link_checker.py` の実行と問題0件確認を完了条件として義務化。
- `isdd-common/scripts/rq_ds_link_checker.py` の重複チェック（`check_duplicates`）を無効化。共通化方針テーブルなど1行に複数の RQ-ID が記載される変更設計書形式で発生していた誤検知を解消。
- 全 eval の `timeout_seconds` を10倍に増加。ローカルモデルでの実行時間超過に対応。
- `isdd-change-req`・`isdd-reverse-engineering`・`isdd-post-implementation-review` の eval タスクに `follow_up_prompts` を導入。モデルのヒアリング応答をターン単位で固定入力することで、LLM の応答内容に依存しない再現性の高い評価を実現。**waza v0.28.0 以上が必要。**

### v1.0.13

#### 新規追加

- `isdd-post-implementation-review` スキルを新規追加。実装後に要件・設計・実装コードの逆引き整合を検証し、未マッピング要件のヒアリング更新と正本確定を実施する。
- `isdd-post-implementation-review` の waza 評価を4テストケースで追加（最小・proposals.mdあり・変更要件フロー後・未マッピング検出）。
- `isdd-common/scripts/implementation_completeness_checker.py` を追加。実装コードの完全性を検証するスクリプト。
- `isdd-common/references/design-tasks-rules.md` を追加。実装タスク化のルールを共通リファレンスとして分離。
- `install.sh` を追加。スキル群のインストールを自動化するスクリプト。
- 各スキルに `evals/evals.json` を追加（anthropic skill-creator 対応）。

#### 変更

- 既存スキル（isdd-change-design・isdd-change-req・isdd-design・isdd-requirements・isdd-reverse-engineering・isdd-traceable-coding）に完了判定・終了条件を追加。
- 既存スキルの eval タスクファイルの入力ファイルリストを `.agents/skills` パス形式に統一。
- `isdd-common/references/design-chapters.md`・`requirements-chapters.md`・`hearing-complexity-rules.md` を更新。
- `evals/run-all.sh` を修正。
- 【論点1 ヒアリング平易化】`isdd-requirements`・`isdd-change-req`・`isdd-reverse-engineering` のヒアリング方針を更新。専門用語を避け業務文脈の平易な言葉で質問すること、業務語の意味を推定で確定しないこと、GUI 要件では画面ごとに5項目（目的・主要要素・入力項目・表示項目・エラー時の見え方）を必ず確認することを義務化。`hearing-complexity-rules.md` に同方針と禁止ルールを追加。
- 【論点2 用語確認ゲート】`isdd-requirements`・`isdd-change-req`・`isdd-reverse-engineering` に用語確認ゲートを追加。新出ドメイン用語が出た場合は用語集へ反映して意味確定後でなければ次の要件質問へ進めないルールを追加。`requirements-chapters.md` の用語集フォーマットを業務上の意味・使用範囲・同義語/類義語の3列に固定。
- 【論点3 設計→要件フィードバック方式】`isdd-design`・`isdd-change-design` に変更運用方針を追加。変更要件定義・変更設計は新たな要求追加時のみ使用し、設計・実装中の差分は起点要件定義を直接更新する方式を明記。
- 【論点4 実装後逆引き整合】`isdd-traceable-coding` に `isdd-post-implementation-review` との連携を追記。`isdd-design`・`isdd-change-design` に `isdd-post-implementation-review` との責務分離（設計スキルは正本更新を直接実施し PIR は呼び出さない）を明記。

### v1.0.12

- gh skills での配布方法に変更。
- README.md のインストールコマンドに `--allow-hidden-dirs` オプションを追加。
