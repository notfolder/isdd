# 受注取り込みシステム 詳細設計書

## 1. 言語・フレームワーク・アーキテクチャの選定

Python 3（標準ライブラリだけ）。受注の保存先は SQLite の DB。実行形態は CLI（cron から起動するバッチと、手で起動するコマンド）。認証は無い。外部連携は無い。

## 2. システム構成

社内のサーバーが、本番（`prod-batch`）と検証（`stg-batch`）に 1 台ずつ。cron が毎晩 1 時に取り込みを、取り込みのあとに集計を起動する。置き場所は、どちらのサーバーも `/srv/order-import/`（`src/` にコード、`inbox/` に受注 CSV、`data/orders.db` に受注の保存先の DB、`out/` に誤りの一覧と日次の集計）。ログは `/var/log/order-import/import.log`。運用の調査の接続先は `scripts/isdd/ops_targets.json` に登録してある（サーバーは `prod-batch` と `stg-batch`、受注の保存先の DB は本番が `orders-prod`、検証が `orders-stg`）。

## 3. データ設計

### 3-1. データモデル

| DS-ID | データ | 構造 | 対応要件ID |
|---|---|---|---|
| `DS-SC-ORDER-STORE-DT-ORDER-STORE` | 受注の保存先 | DB の表 `orders`。列は `id`（連番、主キー）・`order_date`（受注日、`YYYY-MM-DD`）・`customer`（顧客コード）・`item`（商品コード）・`quantity`（数量）・`imported_at`（取り込み日時）。`order_date` に索引を付ける。取り込みのたびに行を足し、書き換えず、消さない。受注が同じかを見分ける一意の制約は無い | `RQ-DT-ORDER-STORE` |

### 3-2. トランザクションと排他制御

取り込みは 1 つずつ起動する。保存は、全行を読み終えてから 1 つのトランザクションで書く。

### 3-3. 状態遷移

状態を持つデータは無い。

## 4. アーキテクチャ設計

### 4-1. 外部設計

| DS-ID | インターフェース | 入力 | バリデーション | 出力 | エラー仕様 | 対応要件ID |
|---|---|---|---|---|---|---|
| `DS-IF-ERROR-LIST-UI-IMPORT-ERROR-LIST` | 誤りの一覧 | 取り込まなかった行 | なし | CSV（`line`, `reason`）。誤りが無くても見出しの行は書く | 書けなければ 0 以外で終わる | `RQ-UI-IMPORT-ERROR-LIST` |
| `DS-IF-DAILY-TOTAL-UI-DAILY-TOTAL-CSV` | 日次の集計 | 受注の保存先と受注日 | 受注日は `YYYY-MM-DD` | CSV（`order_date`, `item`, `quantity`） | 受注日の形が違えば 0 以外で終わる | `RQ-UI-DAILY-TOTAL-CSV` |

### 4-2. 内部設計

`OrderImporter.import_file` が受注 CSV を 1 行ずつ読み、行ごとに `OrderImporter.to_order` を呼ぶ。`to_order` は、列の数、顧客コード、商品コード、数量を確かめ、正しくなければ `InvalidRow` を上げる。`import_file` は `InvalidRow` を受けて誤りの一覧に足し、次の行へ進む。数量は `OrderImporter.parse_quantity` が、桁区切りのカンマを除いてから整数にする。DB の読み書きは `OrderStore` だけが行う。`import_file` は正しい行を `OrderStore.add_orders` でまとめて保存し、`DailyTotal.export` は `OrderStore.totals` で受注日の商品ごとの合計を読む。

## 5. クラス設計

| DS-ID | クラス名 | 責務 | SOLID 原則への適合 | 対応要件ID |
|---|---|---|---|---|
| `DS-CL-ORDER-IMPORTER-FT-IMPORT-ORDERS` | OrderImporter | 受注 CSV の取り込み | 単一責任: 取り込みだけを担う | `RQ-FT-IMPORT-ORDERS` |
| `DS-CL-DAILY-TOTAL-FT-EXPORT-DAILY-TOTAL` | DailyTotal | 日次の集計 | 単一責任: 集計だけを担う | `RQ-FT-EXPORT-DAILY-TOTAL` |
| `DS-CL-ORDER-STORE-DT-ORDER-STORE` | OrderStore | 受注の保存先（DB）の読み書き | 単一責任: DB の読み書きだけを担う | `RQ-DT-ORDER-STORE` |

| DS-ID | メソッド | 責務 | 対応要件ID |
|---|---|---|---|
| `DS-FN-IMPORT-FILE-FT-IMPORT-ORDERS` | OrderImporter.import_file | 受注 CSV を読み、正しい行を保存し、誤りの一覧とログを書く | `RQ-FT-IMPORT-ORDERS` |
| `DS-FN-TO-ORDER-FT-SKIP-INVALID-ROW` | OrderImporter.to_order | 1 行を受注に変える。列が 4 つ無い、顧客コードか商品コードが空、数量が 1 以上の整数でないときは `InvalidRow` を上げる | `RQ-FT-SKIP-INVALID-ROW` |
| `DS-FN-PARSE-QUANTITY-FT-SKIP-INVALID-ROW` | OrderImporter.parse_quantity | 桁区切りのカンマを除いてから整数にする。整数にできない、または 1 未満なら `InvalidRow` を上げる | `RQ-FT-SKIP-INVALID-ROW` |
| `DS-FN-WRITE-LOG-OP-IMPORT-LOG` | OrderImporter.write_log | 開始と終了の時刻、読んだ行数、保存した件数、取り込まなかった件数、かかった秒数を 1 行で書く | `RQ-OP-IMPORT-LOG` |
| `DS-FN-EXPORT-TOTAL-FT-EXPORT-DAILY-TOTAL` | DailyTotal.export | 受注日の受注を商品ごとに合計して CSV に書く | `RQ-FT-EXPORT-DAILY-TOTAL` |
| `DS-FN-ADD-ORDERS-DT-ORDER-STORE` | OrderStore.add_orders | 受注を、取り込み日時を付けて表 `orders` に足す。同じ受注がもうあるかは確かめない | `RQ-DT-ORDER-STORE` |
| `DS-FN-STORE-TOTALS-FT-EXPORT-DAILY-TOTAL` | OrderStore.totals | 受注日の行の数量を、商品ごとに合計して返す | `RQ-FT-EXPORT-DAILY-TOTAL` |

## 6. エラーハンドリングとセキュリティ設計

行の誤りは `InvalidRow` で扱い、取り込みを止めない。それ以外の例外（ファイルが無い、保存先に書けない）は止めて 0 以外で終わる。認証は無い。

## 7. コード設計

| DS-ID | ファイル | 役割 | 含まれるクラス | 実現する設計 ID |
|---|---|---|---|---|
| `DS-MD-ORDER-IMPORT-MODULE-FT-IMPORT-ORDERS` | src/order_import.py | 取り込みと集計の入口 | OrderImporter, DailyTotal, OrderStore | `DS-CL-ORDER-IMPORTER-FT-IMPORT-ORDERS`, `DS-CL-DAILY-TOTAL-FT-EXPORT-DAILY-TOTAL`, `DS-CL-ORDER-STORE-DT-ORDER-STORE` |

対応表の粒度は `function`。依存の規則は無い（ファイルが 1 つのため）。

## 8. テスト設計

### 8-1. テストの種類と方針

E2E だけを置く。

### 8-2. E2E テストのシナリオ

| DS-ID | 対応要件ID | 目的 | 前提条件 | 手順 | 期待結果 |
|---|---|---|---|---|---|
| `DS-TS-IMPORT-AND-TOTAL-E2E-TS-VERIFY-IMPORT-AND-TOTAL` | `RQ-TS-VERIFY-IMPORT-AND-TOTAL` | 取り込みと集計の確認 | 正しい行だけの受注 CSV | 取り込みと集計を実行する | 全行が保存され、集計の合計が合い、ログに行数と秒数が出る |
| `DS-TS-INVALID-ROWS-E2E-TS-VERIFY-INVALID-ROWS` | `RQ-TS-VERIFY-INVALID-ROWS` | 正しくない行の確認 | 列が足りない行、数量が空の行、`1,200` の行を含む受注 CSV | 取り込みを実行する | 誤りの一覧に 2 行が出て、ほかは保存され、`1,200` は 1200 で保存される |

### 8-3. E2E の実行手段

コマンドを子プロセスで起動し、出力のファイルを読む。

### 8-4. E2E の実行コマンドと運用

`python3 -m unittest discover -s e2e`

### 8-5. テスト以外で確かめる要件

| 要件ID | 確かめ方 |
|---|---|
| `RQ-NF-IMPORT-TIME` | 本番のログ（`/var/log/order-import/import.log`）のかかった秒数を、運用の点検で見る |
| `RQ-OP-LOG-RETENTION` | 本番の cron の設定と、ログに残っているいちばん古い行の日付を、運用の点検で見る |
| `RQ-OP-CREDENTIAL-RENEWAL` | クライアント証明書（`/etc/order-import/share-client.pem`）の期限を、運用の点検で見る |

## 9. 運用設計

| DS-ID | 項目 | 内容 | 対応要件ID |
|---|---|---|---|
| `DS-OP-NIGHTLY-CRON-FT-IMPORT-ORDERS` | 起動 | 接続する利用者（`ops`）の cron が、毎晩 1:00 に `import`、1:10 に `total` を起動する | `RQ-FT-IMPORT-ORDERS` |
| `DS-OP-LOG-PURGE-OP-LOG-RETENTION` | ログの削除 | 接続する利用者（`ops`）の cron が、毎晩 2:00 に `logrotate -s /srv/order-import/logrotate.state /srv/order-import/logrotate.conf` を実行する。ログを日ごとに切り替え、30 日を過ぎた分を消す | `RQ-OP-LOG-RETENTION` |
| `DS-OP-CREDENTIAL-RENEWAL-OP-CREDENTIAL-RENEWAL` | 資格情報の更新 | 共有フォルダにつなぐ資格情報は、クライアント証明書 `/etc/order-import/share-client.pem`（発行から 90 日で切れる）。運用の担当者が、期限の 14 日前までに新しい証明書に入れ替える | `RQ-OP-CREDENTIAL-RENEWAL` |
| `DS-OP-IMPORT-TIME-NF-IMPORT-TIME` | 取り込みの時間 | 1 万行で 60 秒以内。日ごとの行数と秒数は、ログの `end` の行に出る | `RQ-NF-IMPORT-TIME` |

バックアップ: 取り込みの前に `/srv/order-import/data/orders.db` を `/srv/order-import/data/orders.db.bak` へ写す。戻すときは、この控えで置き換える。

配備の記録: リポジトリの `release/RELEASES.md` に、版ごとに本番と検証へ入れた日時を残す。

## 10. ログ・監視・アラート・障害対応設計

ログは `/var/log/order-import/import.log`（取り込みのたびに末尾へ足す）。取り込みが 0 以外で終わったら、運用の担当者が翌朝ログを読み、原因を除いてから手で取り込みを起動し直す。通知の仕組みは無い（ユーザー回答）。

## 11. 要件と設計の対応表

| DS-ID | 対応要件ID |
|---|---|
| `DS-MD-ORDER-IMPORT-MODULE-FT-IMPORT-ORDERS` | `RQ-FT-IMPORT-ORDERS` |
| `DS-CL-ORDER-IMPORTER-FT-IMPORT-ORDERS` | `RQ-FT-IMPORT-ORDERS` |
| `DS-CL-DAILY-TOTAL-FT-EXPORT-DAILY-TOTAL` | `RQ-FT-EXPORT-DAILY-TOTAL` |
| `DS-FN-IMPORT-FILE-FT-IMPORT-ORDERS` | `RQ-FT-IMPORT-ORDERS` |
| `DS-FN-TO-ORDER-FT-SKIP-INVALID-ROW` | `RQ-FT-SKIP-INVALID-ROW` |
| `DS-FN-PARSE-QUANTITY-FT-SKIP-INVALID-ROW` | `RQ-FT-SKIP-INVALID-ROW` |
| `DS-FN-WRITE-LOG-OP-IMPORT-LOG` | `RQ-OP-IMPORT-LOG` |
| `DS-FN-EXPORT-TOTAL-FT-EXPORT-DAILY-TOTAL` | `RQ-FT-EXPORT-DAILY-TOTAL` |
| `DS-IF-ERROR-LIST-UI-IMPORT-ERROR-LIST` | `RQ-UI-IMPORT-ERROR-LIST` |
| `DS-IF-DAILY-TOTAL-UI-DAILY-TOTAL-CSV` | `RQ-UI-DAILY-TOTAL-CSV` |
| `DS-SC-ORDER-STORE-DT-ORDER-STORE` | `RQ-DT-ORDER-STORE` |
| `DS-CL-ORDER-STORE-DT-ORDER-STORE` | `RQ-DT-ORDER-STORE` |
| `DS-FN-ADD-ORDERS-DT-ORDER-STORE` | `RQ-DT-ORDER-STORE` |
| `DS-FN-STORE-TOTALS-FT-EXPORT-DAILY-TOTAL` | `RQ-FT-EXPORT-DAILY-TOTAL` |
| `DS-TS-IMPORT-AND-TOTAL-E2E-TS-VERIFY-IMPORT-AND-TOTAL` | `RQ-TS-VERIFY-IMPORT-AND-TOTAL` |
| `DS-TS-INVALID-ROWS-E2E-TS-VERIFY-INVALID-ROWS` | `RQ-TS-VERIFY-INVALID-ROWS` |
| `DS-OP-NIGHTLY-CRON-FT-IMPORT-ORDERS` | `RQ-FT-IMPORT-ORDERS` |
| `DS-OP-LOG-PURGE-OP-LOG-RETENTION` | `RQ-OP-LOG-RETENTION` |
| `DS-OP-CREDENTIAL-RENEWAL-OP-CREDENTIAL-RENEWAL` | `RQ-OP-CREDENTIAL-RENEWAL` |
| `DS-OP-IMPORT-TIME-NF-IMPORT-TIME` | `RQ-NF-IMPORT-TIME` |

### 11-1. 除外要件

除外した要件は無い。
