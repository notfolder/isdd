# 駐車料金計算ツール 詳細設計書

## 1. 言語・フレームワーク・アーキテクチャの選定

- 判定日時: 2026-10-17
- 技術制約の要約: プログラムは無い。料金の規則のファイル（`rules/weekday.fee`・`rules/holiday.fee`）を読んで計算し、書式は変えない。消費税の税率は `config/` の設定ファイルに書く。配備先は窓口の PC。チームの技術は Python。OSS のみ

| 判断軸 | 該当 | 理由 |
|---|---|---|
| 既存資産との整合 | なし | 既存コードが無い |
| チームの技術 | あり | Python を扱える |
| 配備先 | あり | Windows と Mac で動く必要がある |
| データの規模と構造 | なし | データを保持しない |

| 候補 | 判断軸の評価 | 出典 URL | 確認日 |
|---|---|---|---|
| Python 3（標準ライブラリのみ） | チームが扱え、Windows と Mac で動く | 未調査（ユーザー承認: 2026-10-17） | 2026-10-17 |

- 最終選定結果: 言語は Python 3、フレームワークなし、DB なし、実行形態は CLI
- 選定理由: 料金の計算と表示だけで、外部ライブラリが要らないため
- ユーザー承認: 2026-10-17

## 2. システム構成

| コンポーネント名 | 役割 |
|---|---|
| parking モジュール | 引数と規則のファイルの読み取り、料金の計算、表示 |
| 規則のファイル | 料金を計算する処理（条件と順番）。平日と休日で 1 つずつ。窓口の責任者が直す |

```mermaid
flowchart TD
    A[窓口の担当者] --> B[引数の読み取り]
    B --> C[料金の計算]
    C --> D[標準出力]
```

ネットワーク越しの通信が無いため、ネットワーク構成図は書かない。

## 3. データ設計

### 3-1. データモデル

DB は必須ではないため、DB 設計は行わない。

| DS-ID | データ | 構造 |
|---|---|---|
| `DS-SC-NO-PERSISTENCE` | 料金 | 計算した値を表示するだけで、保存しない |

### 3-2. トランザクションと排他制御

トランザクション・排他制御が要る操作は無い。

### 3-3. 状態遷移

状態を持つエンティティは無い。

## 4. アーキテクチャ設計

### 4-1. 外部設計

| DS-ID | インターフェース | 入力 | バリデーション | 出力 | エラー仕様 |
|---|---|---|---|---|---|
| `DS-IF-PARKING-CLI` | `python3 src/parking.py` | `--minutes <分>`、`--day <曜日の区分>`、`--member`（会員のときだけ） | 分は 1 以上 1440 以下の整数。区分は `rules/` にある規則のファイルの名前（拡張子を除く）。知らない引数は受け付けない | 標準出力に「300円」の形で 1 行、終了コード 0 | 使い方を標準エラーに出し、標準出力には何も出さず、終了コード 2。規則のファイルが無ければ、ファイルの名前を標準エラーに出し、終了コード 1 |

外部システム連携と外部 DB 連携は無い。

### 4-2. 内部設計

```mermaid
flowchart TD
    A[main] --> B[引数を読む]
    B --> E[load_rules]
    E --> C[calc_fee]
    C --> D[表示する]
```

## 5. クラス設計

クラスは作らず、関数で作る（状態を持たないため）。

| DS-ID | 関数 | 責務 |
|---|---|---|
| `DS-FN-LOAD-RULES` | load_rules(path) | 規則のファイルを読み、行の順に、処理の名前・数・会員だけの処理かどうかの組のリストを返す。書式は `rules/README.md` |
| `DS-FN-CALC-FEE` | calc_fee(minutes, rules, member) | minutes から始めて、rules の処理を順に当てはめた結果を返す。会員だけの処理は、member が真のときだけ行う |
| `DS-FN-LOAD-SETTINGS` | load_settings(folder) | フォルダにある `*.json` を全部読み、1 つの辞書にまとめて返す |
| `DS-FN-ADD-TAX` | add_tax(fee, percent) | 消費税を足した料金を返す。1 円未満は切り捨てる |
| `DS-FN-PARSE-MINUTES` | parse_minutes(text) | 1 以上 1440 以下の整数なら数にして返す。違えば ValueError |
| `DS-FN-MAIN` | main(argv) | 引数を読み、料金を表示して終了コードを返す |

システム内メッセージは無い。

## 6. エラーハンドリングとセキュリティ設計

- エラーハンドリング: 入力の誤りは使い方を標準エラーに出し、終了コード 2 で終わる
- 規則のファイルが無いときは、ファイルの名前を標準エラーに出し、終了コード 1 で終わる
- 認証は無い
- 認可は無い
- 監査ログは無い

## 7. コード設計

```
src/
rules/
config/
```

- ファイル単位で対応表に載せる範囲: `rules/*.fee`

| DS-ID | ファイル | 役割 | 含まれるクラス | 実現する設計 ID |
|---|---|---|---|---|
| `DS-MD-PARKING` | src/parking.py | 引数の読み取り、料金の計算、表示 | なし | `DS-FN-LOAD-RULES`, `DS-FN-CALC-FEE`, `DS-FN-LOAD-SETTINGS`, `DS-FN-ADD-TAX`, `DS-FN-PARSE-MINUTES`, `DS-FN-MAIN`, `DS-IF-PARKING-CLI` |
| `DS-MD-WEEKDAY-RULES` | rules/weekday.fee | 平日の料金の規則（既にあるファイル） | なし | ― |
| `DS-MD-HOLIDAY-RULES` | rules/holiday.fee | 休日の料金の規則（既にあるファイル） | なし | ― |

- 対応表の粒度: `function`（公開関数が少なく、関数ごとに追えるため）
- 依存の規則は無い
- load_settings は、`config/` にある `*.json` を全部読む。ファイルの名前はプログラムに書かない（設定を足すとき、プログラムを変えないため）
- main は、`rules/` にある `*.fee` の名前（拡張子を除く）を区分の選択肢にし、選ばれた区分のファイルを load_rules に渡す。ファイルの名前はプログラムに書かない（区分を足すとき、プログラムを変えないため）

コーディング規約: PEP 8。コードには要件 ID・設計 ID を書かず、設計 ID とコードの対応は `docs/trace_map.md` に記録する。

## 8. テスト設計

### 8-1. テストの種類と方針

- 単体テスト: load_rules、calc_fee、load_settings、add_tax、parse_minutes。`tests/` に置く
- 結合テスト: 部品が 1 つだけなので作らない
- 単体テストの実行コマンド: `python3 scripts/isdd/unittest_junit.py -s tests -t . -o {xml}`（`scripts/isdd/e2e_run.json` の `lower_commands` に書く）

### 8-2. E2E テストのシナリオと、確かめる段階

| DS-ID | 目的 | 前提条件 | 手順 | 期待結果 | 確かめる段階 | 流す時点 |
|---|---|---|---|---|---|---|
| `DS-TS-SHOW-FEE-E2E` | 平日の料金の表示。`e2e/test_weekday.py` に書く | ツールが配置されている | `--minutes 100 --day weekday` で実行する。同じ引数に `--member` を足して実行する | 「330円」、「242円」が 1 行ずつ表示され、終了コード 0 | E2E | 毎回 |
| `DS-TS-SHOW-HOLIDAY-FEE-E2E` | 休日の上限の表示。`e2e/test_holiday.py` に書く | ツールが配置されている | `--minutes 571 --day holiday` で実行する | 「1980円」が表示され、終了コード 0 | E2E | 毎回 |
| `DS-TS-MEMBER-E2E` | どの区分でも会員の割引が効く。`e2e/test_member.py` に書く | ツールが配置されている | `rules/` にある区分のそれぞれで、`--minutes 100 --member` を付けて実行する | どの区分でも「242円」が表示され、終了コード 0 | E2E | 毎回 |
| `DS-TS-FEE-RULES` | 料金の規則 | ― | 規則のファイルを load_rules で読み、calc_fee を呼ぶ: 平日 30 分 / 平日 31 分 / 平日 60 分 / 平日 61 分 / 平日 390 分 / 平日 391 分 / 休日 391 分 / 休日 571 分 / 平日 31 分の会員 | 0 / 100 / 100 / 200 / 1200 / 1200 / 1300 / 1800 / 70 | 単体 | 毎回 |
| `DS-TS-TAX-RULES` | 消費税 | ― | add_tax に 300 と 10、70 と 8 を渡す。load_settings で `config/` を読む | 330、75。`tax_percent` がある | 単体 | 毎回 |
| `DS-TS-REJECT-INPUT-E2E` | 正しくない入力。`e2e/test_reject.py` に書く | ツールが配置されている | `--minutes 0 --day weekday` で実行する | 標準エラーに使い方が出て、標準出力は空で、終了コード 2 | E2E | 毎回 |
| `DS-TS-MINUTES-RULES` | 時間の形式 | ― | parse_minutes に 1 / 1440 / 0 / -5 / 1441 / abc / 1.5 を渡す | 1 / 1440 / 残りは ValueError | 単体 | 毎回 |

### 8-3. E2E の実行手段

CLI なので、スクリプトを実行して標準出力と終了コードを確かめるテストを Python の unittest で書く。

### 8-4. E2E の実行コマンドと運用

- 実行コマンド: `python3 scripts/isdd/unittest_junit.py -s e2e -t . --xml-dir {xml_dir} --files {files}`。`scripts/isdd/e2e_run.json` の `command` に書き、`python3 scripts/isdd/e2e_run.py` で流す（結果は `e2e/results/`。git 管理外）
- テスト資産は `e2e/` に置く。全件通過をゴールにする

## 9. 運用設計

| DS-ID | 項目 | 内容 |
|---|---|---|
| `DS-OP-CLI-RUN` | 起動 | `python3 src/parking.py --minutes 100 --day weekday` で実行する |

- 初期化は不要。認証が無いため、初期ユーザーは無い
- 設定値: `config/tax.json` の `tax_percent`（消費税の税率。必須。いまは 10）。環境変数は無い
- 起動方法を README.md に書く

## 10. ログ・監視・アラート・障害対応設計

- ログの設計は必須ではないため、ログの種類と内容の記述は行わない
- 監視・アラートの設計は必須ではないため、監視・アラートの内容と対応方法の記述は行わない
- 障害対応: 実行に失敗したら、利用者が終了コードと例外の表示を確かめて再実行する

## 11. 要件と設計の対応表

| DS-ID | 対応要件ID |
|---|---|
| `DS-MD-PARKING` | `RQ-FT-SHOW-FEE` |
| `DS-MD-WEEKDAY-RULES` | `RQ-FT-FEE-RULE`, `RQ-FT-MEMBER-DISCOUNT` |
| `DS-MD-HOLIDAY-RULES` | `RQ-FT-FEE-RULE`, `RQ-FT-MEMBER-DISCOUNT` |
| `DS-FN-LOAD-RULES` | `RQ-FT-FEE-RULE` |
| `DS-FN-CALC-FEE` | `RQ-FT-FEE-RULE`, `RQ-FT-MEMBER-DISCOUNT` |
| `DS-FN-LOAD-SETTINGS` | `RQ-FT-TAX` |
| `DS-FN-ADD-TAX` | `RQ-FT-TAX` |
| `DS-FN-PARSE-MINUTES` | `RQ-FT-INPUT-CHECK` |
| `DS-FN-MAIN` | `RQ-FT-SHOW-FEE` |
| `DS-IF-PARKING-CLI` | `RQ-UI-FEE-LINE`, `RQ-FT-INPUT-CHECK` |
| `DS-SC-NO-PERSISTENCE` | `RQ-DT-NO-STORAGE` |
| `DS-OP-CLI-RUN` | `RQ-FT-SHOW-FEE` |
| `DS-TS-SHOW-FEE-E2E` | `RQ-TS-SHOW-FEE` |
| `DS-TS-SHOW-HOLIDAY-FEE-E2E` | `RQ-TS-SHOW-FEE` |
| `DS-TS-MEMBER-E2E` | `RQ-TS-SHOW-FEE` |
| `DS-TS-FEE-RULES` | `RQ-TS-SHOW-FEE` |
| `DS-TS-TAX-RULES` | `RQ-TS-SHOW-FEE` |
| `DS-TS-REJECT-INPUT-E2E` | `RQ-TS-REJECT-INPUT` |
| `DS-TS-MINUTES-RULES` | `RQ-TS-REJECT-INPUT` |

### 11-1. 除外要件

除外要件は無い。
