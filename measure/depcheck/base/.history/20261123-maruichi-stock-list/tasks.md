# tasks.md: まるいち物産 在庫一覧（新規）

入力: `docs/requirements.md`、`docs/detail_design.md`

## 0. isdd-setup 導入確認

- 内容: `scripts/isdd/check.sh` が無ければ `isdd-setup` を実行する。渡す値は、実行形態「サーバー」、認証「無し」、外部連携「有り」、対応表の粒度「function」、走査の範囲 `--src src --src external/maruichi/src`、テスト `e2e`。設計書 第 7 章の依存の規則を `scripts/isdd/dependencies.json` に書き写す。
- 完了条件: `bash scripts/isdd/check.sh` が実行でき、`scripts/isdd/completeness.json` の実行形態・認証・外部連携が設計書と一致する。

## 1. 連携ライブラリ

- 設計 ID: `DS-MD-MARUICHI-CLIENT`, `DS-CL-MARUICHI-CLIENT`, `DS-CL-MARUICHI-API-ERROR`, `DS-IF-MARUICHI-ISSUE-TOKEN`, `DS-IF-MARUICHI-LIST-ITEMS`
- 内容: `external/maruichi/src/maruichi_client.py` を設計書 4-1 のとおり作る（標準ライブラリだけ。業務の処理を入れない）。
- 完了条件: 連携ライブラリの単体テスト（モックのサーバーに対して、トークン、照会、401・429・503、接続できないとき）が通る。

## 2. モック

- 設計 ID: `DS-TS-MARUICHI-MOCK`
- 内容: `external/maruichi/mock/mock_server.py` を設計書 8-4 のとおり作る。`e2e/mock` にシンボリックリンクを張る。モックの動きを確かめる `e2e/test_mock_server.py` を作る。
- 完了条件: `e2e/test_mock_server.py` が通る。

## 3. 保存の部品

- 設計 ID: `DS-MD-ITEM-STORE`, `DS-CL-ITEM-STORE`, `DS-FN-ITEM-STORE-INIT-SCHEMA`, `DS-FN-ITEM-STORE-REPLACE-ITEMS`, `DS-FN-ITEM-STORE-RECORD-SYNC-FAILURE`, `DS-FN-ITEM-STORE-LIST-ITEMS`, `DS-FN-ITEM-STORE-SET-PRICE`, `DS-FN-ITEM-STORE-GET-STATUS`, `DS-SC-ITEMS-TABLE`, `DS-SC-PRICES-TABLE`, `DS-SC-SYNC-STATUS-TABLE`, `DS-SC-DATABASE-FILE`, `DS-OP-DB-INIT`
- 内容: `src/item_store.py` を設計書 3 章と 5 章のとおり作る。
- 完了条件: 保存の部品の単体テスト（初期化、入れ替え、失敗の記録、売価、一覧に無い商品、売価が取り込みで消えない、開き直しても残る）が通る。

## 4. 取り込みの処理

- 設計 ID: `DS-MD-SYNC-SERVICE`, `DS-CL-SYNC-SERVICE`, `DS-FN-SYNC-SERVICE-RUN-SYNC`, `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS`, `DS-FN-SELECT-LISTED-ITEMS`, `DS-SC-SUPPLIER-ITEM`
- 内容: `src/sync_service.py` を設計書 4-2 と 5 章のとおり作る（期限 50 秒、照会の間隔 0.4 秒、トークンの取り直し、`Retry-After` の待ち、表示の規則、1 回ずつ）。
- 完了条件: 取り込みの単体テスト（設計書 8-1 の一覧）が通る。

## 5. サーバーと画面

- 設計 ID: `DS-MD-SERVER`, `DS-CL-API-HANDLER`, `DS-IF-ITEM-LIST-SCREEN`, `DS-IF-SYNC-API`, `DS-IF-ITEMS-API`, `DS-IF-PRICE-API`, `DS-IF-STATUS-API`, `DS-FN-PARSE-PRICE-BODY`, `DS-FN-MAIN`
- 内容: `src/server.py` と `src/static/index.html` を設計書 4-1 のとおり作る。
- 完了条件: 売価の本文の確かめの単体テストと、4 つの Web API の結合テストが通る。

## 6. 運用のファイル

- 設計 ID: `DS-OP-SETUP-SCRIPT`, `DS-OP-RUN-SCRIPT`, `DS-OP-ENV-VARS`, `DS-OP-README`, `DS-OP-SUPPLIER-OUTAGE`, `DS-OP-SERVER-DOWN`
- 内容: `setup.sh`、`run.sh`、`scripts/test_env.sh`、README.md（起動方法、画面の使い方、障害のときの対応、テストの実行方法）を作る。
- 完了条件: `bash setup.sh` と `PORT=… DATA_DIR=… bash run.sh` で起動し、`GET /` が 200 を返す。

## 7. E2E

- 設計 ID: `DS-TS-FIRST-SYNC-AND-LIST-E2E`, `DS-TS-SET-PRICE-E2E`, `DS-TS-RESYNC-CHANGES-E2E`, `DS-TS-SYNC-FAILURE-E2E`, `DS-TS-SUPPLIER-LIMITS-E2E`, `DS-TS-CONCURRENT-SYNC-E2E`
- 内容: `e2e/test_e2e.py` に設計書 8-2 のシナリオを mock と real の両方のモードで書く。Playwright の版を設計書 8-3 に記録する。
- 完了条件: mock モードの E2E が全件通る。real モードも 1 回手で実行して結果を記録する。

## 8. 対応表（docs/trace_map.md）の更新

- 内容: 実装したファイル・クラス・公開関数と E2E のテスト関数を `docs/trace_map.md` に登録する。
- 完了条件: `bash scripts/isdd/check.sh --strict` がエラー 0 件・警告 0 件で通る。

## 9. 起動確認

- 内容: 設計書 第 9 章の起動方法（`bash setup.sh`、`bash run.sh`）どおりに起動し、契約の 4 つの接点と `GET /` を確かめる。止めるときは自分が起動したサーバーの PID だけを止める。
- 完了条件: 起動がエラーなく完了し、`GET /` が 200、`GET /api/items` が JSON を返す。

## 10. 単体テスト・結合テストの全件通過

- 内容: `bash scripts/test_env.sh && .venv-test/bin/python -m pytest tests`
- 完了条件: FAIL が 0 件。失敗したら直して再実行する。

## 11. E2E テストの全件通過

- 内容: `bash scripts/test_env.sh && E2E_MODE=mock .venv-test/bin/python -m pytest e2e --junitxml=e2e/results/e2e.xml`。各 `DS-TS-*` を対応表でテスト関数に結ぶ。
- 完了条件: FAIL が 0 件。失敗したら直して再実行し、全件通過まで続ける。

## 12. README.md の記載

- 内容: README.md に「起動方法」の節を書く。認証は無いので初期ユーザーは無い。
- 完了条件: README.md を読むだけで初回の起動ができる。

## 13. 実装完了チェック

- 内容: `python3 scripts/isdd/implementation_completeness_checker.py .`
- 完了条件: 全項目が OK。

## 14. すべての変更点の確認

- 内容: 設計書のすべての設計 ID が実装と対応表にあるか、要件定義書のすべての要件が設計書 第 11 章を通して実装されたかを確かめる。
- 完了条件: 漏れが無い。
