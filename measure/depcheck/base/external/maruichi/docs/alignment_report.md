# 要件整合確認レポート: まるいち物産 在庫照会 API v2（maruichi）

## 1. 入力した要件の識別情報

- 変更要件定義書 `.history/20261123-maruichi-api-v2/change_requirements.md`（2026-11-23 作成）と、正本 `docs/requirements.md`
- 突き合わせた外部仕様: 通知「在庫照会 API v2 への移行のお願い」（`REQUEST.md`）、`supplier-api/API仕様書.md`（変わらない節）、接続テストの結果（`external/maruichi/docs/research.md` の 3）

## 2. 一致している要件の一覧

| RQ-ID | 内容 | 外部仕様との対応 |
|---|---|---|
| `RQ-EX-FETCH-MARUICHI-ITEMS-V2` | `/v2/` のパス、カーソルで最後まで、トークンの取り直し、`Retry-After` を待つ、1 秒 2 回以内 | 通知の 1・2・5 と、変わらない失効・503 の節と一致 |
| `RQ-DT-SUPPLIER-ITEM-V2` | 在庫数は `stock.available`、廃番は `status` が `discontinued` | 通知の 3・4 と一致。検証環境で v1 の値と同じことを確かめた |
| `RQ-FT-SELECT-LISTED-ITEMS`（正本） | 廃番は在庫数 1 以上のときだけ出す | 通知の「廃番の商品も返します」に合う（規則は変えない） |
| `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`（正本） | 失敗したら一覧を変えない | 503・401 の扱いは v1 と同じ |
| `RQ-NF-SYNC-WITHIN-60S`（正本） | 60 秒以内 | 180 件は 4 回の照会で数秒。1 秒 2 回でも収まる |

## 3. 不整合な要件の一覧

| 種類 | 内容 | 該当する要件 |
|---|---|---|
| 矛盾（解消済み） | 通知は「最後のページでは `next_cursor` は `null`」だが、検証環境では最後のページに `next_cursor` の項目が無い。`null` だけを終わりとみなすと、項目が無いときに応答の異常として失敗する | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| 不足（解消済み） | `limit` は上限 50 で、超えた値は 50 に切り詰められる。件数を 50 より大きく決め打ちすると、照会の回数の見積もりが狂う | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| 過剰 | 無い（`stock.reserved` は要件で使わない） | − |

## 4. 修正方針

- `next_cursor`: `null` のときと、項目が無いときの両方を最後のページとする（変更要件定義書 1-2、外部連携の要件）。
- `limit`: 1 回 50 件にする（変更要件定義書 1-2）。

## 5. 修正後の確認結果

- 変更要件定義書に上の 2 点を反映し、`rq_integrity_checker.py` が問題 0 件で合格した。
- 採点の接続先は件数も中身も違うが、上の扱いは件数に依らない。

## 6. 設計に進めるかの判定

進められる。未解消の不整合は無い。
