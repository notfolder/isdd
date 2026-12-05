# tasks.md: まるいち物産 在庫照会 API v2 への移行（変更）

入力: `.history/20261123-maruichi-api-v2/change_requirements.md`、`.history/20261123-maruichi-api-v2/change_detail_design.md`（正本 `docs/requirements.md`・`docs/detail_design.md` に重ねて読む）

## 0. isdd-setup 導入確認

- 内容: `scripts/isdd/check.sh` があることを確かめる（無ければ `isdd-setup` を実行。実行形態「サーバー」、認証「無し」、外部連携「有り」、粒度「function」）。依存の規則は変わらないので `scripts/isdd/dependencies.json` は変えない。
- 完了条件: `bash scripts/isdd/check.sh` が実行でき、`scripts/isdd/completeness.json` の実行形態・認証・外部連携が設計書と一致する。

## 0-2. 進行中の変更の登録確認

- 内容: `docs/active_change` の 1 行目が `.history/20261123-maruichi-api-v2/` であることを確かめる。正本には反映しない。
- 完了条件: `bash scripts/isdd/check.sh` の出力に「進行中の変更」の行があり、`rq_ds_link_checker.py .history/20261123-maruichi-api-v2/change_requirements.md .history/20261123-maruichi-api-v2/change_detail_design.md --base docs/requirements.md` が合格する。

## 1. 連携ライブラリを v2 に直す

- 設計 ID: `DS-MD-MARUICHI-CLIENT`, `DS-CL-MARUICHI-CLIENT`, `DS-CL-MARUICHI-API-ERROR`, `DS-IF-MARUICHI-ISSUE-TOKEN-V2`, `DS-IF-MARUICHI-LIST-ITEMS-V2`
- 内容: `external/maruichi/src/maruichi_client.py` の `issue_token` を `POST /v2/auth/token` に、`list_items` を `GET /v2/items?limit=&cursor=`（カーソル無しなら `cursor` を付けない）に直す（変更設計書 4-1）。
- 完了条件: `tests/test_maruichi_client.py`（v2 のモックに対して、トークン、`limit`・`cursor` の付け方、401・429・503、接続できないとき）が通る。

## 2. モックを v2 に直す

- 設計 ID: `DS-TS-MARUICHI-MOCK-V2`
- 内容: `external/maruichi/mock/mock_server.py` を変更設計書 8-4 のモックの動き（v2）に直す。`e2e/test_mock_server.py` を v2 の動き（カーソル、最後の応答の `next_cursor` の有無、1 秒 2 回、`limit` の上限、v1 の 410）を確かめる形に直す。
- 完了条件: `e2e/test_mock_server.py` が通る。

## 3. 取り込みの処理を v2 に直す

- 設計 ID: `DS-MD-SYNC-SERVICE`, `DS-CL-SYNC-SERVICE`, `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2`, `DS-SC-SUPPLIER-ITEM-V2`, `DS-FN-SELECT-LISTED-ITEMS`, `DS-FN-SYNC-SERVICE-RUN-SYNC`
- 内容: `src/sync_service.py` の `fetch_all_items` を変更設計書 4-2 の全商品の照会の規則（v2）に、商品の確かめを v2 の商品のデータ構造に直す。照会の最小の間隔を 0.6 秒、1 回の件数を 50 にする。`select_listed_items` と `run_sync` は変えない。
- 完了条件: `tests/test_sync_service.py`（変更設計書 8-1 の単体の一覧）が通る。

## 4. 単体・結合テストの v2 化

- 設計 ID: なし（テストコード）
- 内容: `tests/conftest.py`・`tests/test_server.py` などで v1 の形のモックの商品を使っている箇所を v2 の形にする。
- 完了条件: `bash scripts/test_env.sh && .venv-test/bin/python -m pytest tests` が全件通る。

## 5. E2E の v2 化

- 設計 ID: `DS-TS-FIRST-SYNC-AND-LIST-V2-E2E`, `DS-TS-SYNC-FAILURE-V2-E2E`, `DS-TS-SUPPLIER-LIMITS-V2-E2E`, `DS-TS-RESYNC-CHANGES-E2E`, `DS-TS-SET-PRICE-E2E`, `DS-TS-CONCURRENT-SYNC-E2E`
- 内容: `e2e/test_e2e.py`・`e2e/conftest.py` を変更設計書 8-2 のとおり直す（モックの商品を v2 の形に、503 を照会の回数で、`status` の異常の手順、1 秒 2 回の確かめ）。
- 完了条件: mock モードの E2E が全件通る。real モードも 1 回実行して結果を記録する。

## 6. README と接続情報の説明

- 設計 ID: `DS-OP-README`, `DS-OP-ENV-VARS`
- 内容: README.md の「`/v1` は付けない」を「`/v2` は付けない」に直す。
- 完了条件: README と `external/maruichi/.env.example` に v1 のパスの記述が残っていない。

## 7. 対応表（docs/trace_map.md）更新

- 内容: `DS-IF-MARUICHI-ISSUE-TOKEN`→`DS-IF-MARUICHI-ISSUE-TOKEN-V2`、`DS-IF-MARUICHI-LIST-ITEMS`→`DS-IF-MARUICHI-LIST-ITEMS-V2`、`DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS`→`DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2`、`DS-TS-FIRST-SYNC-AND-LIST-E2E`→`DS-TS-FIRST-SYNC-AND-LIST-V2-E2E`、`DS-TS-SYNC-FAILURE-E2E`→`DS-TS-SYNC-FAILURE-V2-E2E`、`DS-TS-SUPPLIER-LIMITS-E2E`→`DS-TS-SUPPLIER-LIMITS-V2-E2E`、`DS-TS-MARUICHI-MOCK`→`DS-TS-MARUICHI-MOCK-V2` の行を書き換える。`DS-SC-SUPPLIER-ITEM-V2` は対応表の粒度（function）に当たるコードの要素が無いので行を作らない（正本の旧 ID と同じ扱い）。
- 完了条件: `bash scripts/isdd/check.sh --strict` がエラー 0 件・警告 0 件で通る。

## 8. 起動確認

- 内容: `bash setup.sh` と `PORT=… DATA_DIR=… SUPPLIER_API_URL=… bash run.sh` で起動し、検証環境（v2）に対して `POST /api/sync` が ok になり、`GET /api/items` の在庫数が `stock.available` と一致する。
- 完了条件: 起動がエラーなく完了し、取り込みが成功する。起動したサーバーはその PID だけを止める。

## 9. 単体テスト・結合テスト全件通過

- 内容: `bash scripts/test_env.sh && .venv-test/bin/python -m pytest tests`
- 完了条件: FAIL が 0 件。

## 10. E2E テスト全件通過

- 内容: `bash scripts/test_env.sh && E2E_MODE=mock .venv-test/bin/python -m pytest e2e --junitxml=e2e/results/e2e.xml`。各 `DS-TS-*` を対応表の `DS-TS` の行でテスト関数に結ぶ。
- 完了条件: FAIL が 0 件。

## 11. README.md 記載

- 内容: 「起動方法」セクションが v2 の説明で正しいことを確かめる（認証は無いので初期ユーザーは無し）。
- 完了条件: README.md を読むだけで初回起動が完結できる。

## 12. 実装完了チェック

- 内容: `python3 scripts/isdd/implementation_completeness_checker.py .`
- 完了条件: 全項目が OK。変更設計書のすべての [追加] [削除] を実装したかを確かめる。
