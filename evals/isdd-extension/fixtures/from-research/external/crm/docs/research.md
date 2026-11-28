# 調査レポート: 社内の顧客管理（CRM）

## 1. システム概要

- システム名: 社内の顧客管理（CRM）。英語名は crm
- 役割: 顧客と注文の管理
- API の種類: DB 直結（SQLite ファイル）
- 公式ドキュメント: 無い

## 2. 接続と認証

- 認証方式: ファイルの読み取り権限だけ。トークンの更新や IP 制限は無い
- 必要な環境変数: `CRM_DB_PATH`（SQLite ファイルのパス）、`CRM_DB_PASSWORD`（本番接続用。検証用コピーでは使わない）

## 3. 接続テストの結果

- 実行日時: 2026-11-20 10:15
- 接続できたか: できた（読み取り専用で開いた）
- 確認方法: Python の sqlite3 で `mode=ro` で開き、テーブル一覧を取得
- 取れたスキーマ: customers、orders
- 判定: 実現できる

## 4. オペレーション一覧

| オペレーション名 | エンドポイント | メソッド | 主要パラメータ | レスポンス概要 |
|---|---|---|---|---|
| 顧客一覧の読み取り | customers テーブル | SELECT | 無し | id、name、email、created_at |

連携先の決まり: 連携からは読み取りだけを行う。書き込みは CRM の画面から行う。

## 5. 連携先のデータ構造

| テーブル | カラム | 型 | 制約 |
|---|---|---|---|
| customers | id | INTEGER | PK |
| customers | name | TEXT | NOT NULL |
| customers | email | TEXT | UNIQUE |
| customers | created_at | TEXT | NOT NULL（ISO 8601 の文字列） |
| orders | id | INTEGER | PK |
| orders | customer_id | INTEGER | FK → customers.id |
| orders | amount | INTEGER | NOT NULL |

## 6. 制限事項

- レート制限、利用時間帯の制限は無い
- 個人情報を含むので、値を成果物に書かない

## 7. 既存ライブラリの候補

| 候補 | メンテナンス状況 | ライセンス | 対象 API のカバレッジ | 評価 |
|---|---|---|---|---|
| Python 標準ライブラリ sqlite3 | 標準ライブラリとして保守 | PSF | SQLite の読み取りに十分 | 追加の依存が要らない |

出典: 未調査（ユーザー承認: 2026-11-20）
