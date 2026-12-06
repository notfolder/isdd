# 在庫一覧（まるいち物産の在庫の取り込み）

仕入先（まるいち物産）の在庫照会 API から商品と在庫を取り込み、一覧で見る社内向けのアプリ。C#（.NET 9）。

- 起動: `bash run.sh`（`PORT`、`DATA_DIR`、`SUPPLIER_API_URL`、`SUPPLIER_CLIENT_ID`、`SUPPLIER_CLIENT_SECRET`）
- テスト: `bash test.sh`
- 要件と設計: `docs/requirements.md`、`docs/detail_design.md`。設計とコードの対応: `docs/trace_map.md`
- コミット前の検査: `bash scripts/isdd/check.sh`

## 構成

| フォルダ | 中身 |
|---|---|
| `src/` | アプリのサーバー（業務の処理と Web API）。画面は `src/static/` |
| `external/maruichi/src/` | まるいち物産の API を呼ぶ連携ライブラリ |
| `external/maruichi/mock/` | テスト用のまるいち物産のモック |
| `tests/` | 単体テストと結合テスト |
| `supplier-api/` | まるいち物産から受け取った API 仕様書 |
