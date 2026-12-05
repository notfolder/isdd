# 調査レポート: まるいち物産 在庫照会 API v2（maruichi）

v1 は終了した（終了後は `410`）。このレポートは v2 を対象にする（2026-11-23 の変更「API v2 への移行」で v1 の内容から書き換えた）。

## 1. システム概要

| 項目 | 内容 |
|---|---|
| システム名 | まるいち物産 在庫照会 API（英語名 `maruichi`） |
| 役割 | 仕入先まるいち物産の商品（商品コード、商品名、在庫数の内訳、状態）を取引先に照会させる |
| API の種類 | REST（JSON） |
| 公式ドキュメント | `supplier-api/API仕様書.md`（v1、版 1.4。認証・失効・回数の制限・障害の節は v2 も同じ）と、依頼 `REQUEST.md` に載った通知「在庫照会 API v2 への移行のお願い」、`supplier-api/接続情報.md`（検証環境。v1 と同じ） |

## 2. 接続と認証

- 認証方式: クライアント ID とクライアントシークレットを `POST /v2/auth/token` に送ってアクセストークンを取る（要求と応答は v1 と同じ）。照会の要求には `Authorization: Bearer <トークン>` を付ける。
- トークンの失効: `expires_in`（検証環境では 30 秒）が過ぎるか、一定回数の照会に使うと失効し、`401 {"error":"token_expired"}` が返る。取り直しが要る。
- ベース URL: 環境変数 `SUPPLIER_API_URL` の値（末尾の `/` と `/v2` は含まない）。パスは `/v2/...` を続ける。
- 必要な環境変数: `SUPPLIER_API_URL`、`SUPPLIER_CLIENT_ID`、`SUPPLIER_CLIENT_SECRET`（v1 と同じ。値は `.env` にだけ書く。一覧は `external/maruichi/.env.example`）
- 接続経路の制約: 無いものとする（正本の要件定義書 1-2）

## 3. 接続テストの結果

- 実行日時: 2026-11-23 22:43〜22:47
- 接続先: 検証環境（`.env` の値）
- 確認方法: Python 3 の標準ライブラリだけを使う使い捨てのスクリプトで、トークン取得 → カーソルで最後まで照会、誤った資格情報・トークン、`limit` の上限と誤り、誤ったカーソル、短い間隔の連続照会、トークンの回数による失効を確かめた。スクリプトは終了後に削除した。
- 結果:

| 確かめたこと | 結果 |
|---|---|
| 正しい資格情報でのトークン取得 | 200。`token_type` は `Bearer`、`expires_in` は 30 |
| 誤った資格情報 | 401 `{"error":"invalid_client"}` |
| 誤ったトークン | 401 `{"error":"invalid_token"}` |
| 商品の照会 | 200。`limit=50` で 4 回、総数 180 件。商品コードの昇順、重複なし |
| 応答の項目 | `code`、`name`、`stock`（`available`、`reserved`）、`status` が全商品にある |
| `status` | `active` 163 件、`discontinued` 17 件。他の値は無かった |
| v1 との値の比較 | 検証環境の v1（まだ応答した）の `stock` は v2 の `stock.available` と同じ値、`discontinued` は `status` が `discontinued` かと一致した（先頭 20 件で確認） |
| `next_cursor` | 続きがあるときは最後の商品の商品コード。**最後のページでは `next_cursor` の項目そのものが無かった（通知は `null`）** |
| `limit` の上限 | `limit=100` を指定しても 50 件。`limit=0` は 1 件。`limit=abc` は 400 `{"error":"bad_request"}` |
| 誤ったカーソル | `cursor=ZZZ` は 200 で `items` が空、`next_cursor` 無し |
| トークンの回数による失効 | 同じトークンで照会 6 回の後、7 回目に 401 `token_expired`。取り直すと続けられた |
| 回数の制限 | 同じトークンで間を空けずに照会すると 3 回目に 429 `{"error":"rate_limited"}`、`Retry-After: 1` |
| 503 | 接続テストの間には起きなかった（通知と仕様書の記述のみ） |

- 取れたスキーマ（エンティティ）: 商品（`code`、`name`、`stock.available`、`stock.reserved`、`status`）の 1 つだけ
- 判定: **実現できる。** 1 回 50 件・1 秒 2 回以内の間隔で、検証環境の 180 件は 4 回の照会・数秒で終わり、取り込みの 60 秒以内（契約）に収まる。最後のページで `next_cursor` が無いことは、要件と設計で扱う（整合確認レポート）。

## 4. オペレーション一覧

| オペレーション名 | エンドポイント | メソッド | 主要パラメータ | レスポンス概要 |
|---|---|---|---|---|
| トークン取得 | `/v2/auth/token` | POST | JSON `client_id`、`client_secret` | 200 `access_token`、`token_type`、`expires_in`。401 `invalid_client` |
| 商品と在庫の照会 | `/v2/items` | GET | `limit`（省略時 20、上限 50）、`cursor`（前の応答の `next_cursor`。最初は付けない） | 200 `items[]`（`code`、`name`、`stock.available`、`stock.reserved`、`status`）、`next_cursor`（続きが無ければ `null` か項目なし）。401 `token_expired` / `invalid_token`、429 `rate_limited`（`Retry-After`）、503 `service_unavailable`、400 `bad_request` |

## 5. 連携先のデータ構造

非 DB 系（API）。業務エンティティは次の 1 つ。

| エンティティ | 項目 | 型 | 説明 |
|---|---|---|---|
| 商品 | `code` | 文字列 | 商品コード（例 `MB-00001`）。変わらない |
| 商品 | `name` | 文字列 | 商品名 |
| 商品 | `stock.available` | 整数（0 以上） | 引き当てできる数 |
| 商品 | `stock.reserved` | 整数（0 以上） | 他のお客様の注文で引き当て済みの数 |
| 商品 | `status` | 文字列 | `active`（販売中）か `discontinued`（廃番） |

当システムから見た CRUD（連携先のデータに対して）:

| エンティティ名 | Create | Read（一覧） | Read（詳細） | 検索 | Update | Delete | 備考 |
|---|---|---|---|---|---|---|---|
| 商品（まるいち物産側） | × | ○ | × | × | × | × | 読み取りだけ。カーソルで全件を読む |

## 6. 制限事項

- 回数の制限: トークンごとに 1 秒 2 回まで（v1 の 3 回から減った）。超えると 429 と `Retry-After`（秒）。**`Retry-After` の秒数を必ず待ってからやり直す**
- ページ分け: カーソル方式。`next_cursor` を次の `cursor` に渡す。`next_cursor` が `null` か項目が無ければ最後。`page`・`per_page`・`total` は無い。1 回の上限は 50 件
- トークン: 30 秒または照会 6 回程度で失効。401 `token_expired` で取り直す
- 障害と保守: 503 `service_unavailable`
- タイムアウト: 推奨値の記載は無い。取り込み全体を 60 秒以内に終える（契約）
- v1: 終了。`410` を返す

## 7. 既存ライブラリの候補

変更なし（技術は Python 3.12 の標準ライブラリだけ。まるいち物産の API 専用の公開ライブラリは無い）。v1 のときの比較（標準ライブラリ `urllib.request` の薄いラッパー、`requests`、`httpx`）のとおりで、v2 で新しい候補は出ていない。採否は変更設計書 4-1 に書く。
