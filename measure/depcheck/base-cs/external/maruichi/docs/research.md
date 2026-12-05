# 調査レポート: まるいち物産 在庫照会 API（v1）

## 1. 対象と資料

- 仕様書: `supplier-api/API仕様書.md`。接続先と資格情報: `supplier-api/接続情報.md`（検証環境）。
- 認証: クライアント ID とクライアントシークレットを `POST /v1/auth/token` に送ってアクセストークンを取る。照会には `Authorization: Bearer <トークン>` を付ける。
- 照会: `GET /v1/items?page=<ページ番号>&per_page=<件数>`。`per_page` は省略時 20、上限 100。応答は `items`（`code`、`name`、`stock`）と `page`、`per_page`、`total`。

## 2. 検証環境で確かめたこと

| 確かめたこと | 結果 |
|---|---|
| 商品の照会 | 200。商品コードの昇順、重複なし。`total` は 180 |
| 資格情報の誤り | 401 `{"error":"invalid_client"}` |
| トークンの失効 | 30 秒、または一定回数の照会で 401 `{"error":"token_expired"}`。取り直すと続けられる |
| 回数の制限 | 同じトークンで 1 秒に 4 回目の照会が 429 `{"error":"rate_limited"}`、`Retry-After: 1` |
| 障害 | 保守のあいだは 503 `{"error":"service_unavailable"}` |

## 3. 判定

実現できる。回数の制限（1 秒あたり 3 回）を超えないよう、照会と照会のあいだを 0.6 秒あける。1 ページ 20 件で 180 件は 9 回の照会になり、取り込みは約 5 秒かかる。

## 4. ライブラリ

まるいち物産の API 専用の公開ライブラリは無い。.NET の標準の `HttpClient` を、連携ライブラリ（`external/maruichi/src/MaruichiClient.cs`）の中だけで使う。
