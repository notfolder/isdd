# 対応表（設計 ID とコード）

| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-MD-SERVER` | `src/server.py` | モジュール |
| `DS-CL-API-HANDLER` | `src/server.py::ApiHandler` | クラス |
| `DS-CL-API-HANDLER` | `src/server.py::ApiHandler.do_GET` | メソッド |
| `DS-CL-API-HANDLER` | `src/server.py::ApiHandler.do_POST` | メソッド |
| `DS-CL-API-HANDLER` | `src/server.py::ApiHandler.do_PUT` | メソッド |
| `DS-IF-ITEM-LIST-SCREEN` | `src/server.py::ApiHandler.handle_index` | 画面（HTML は src/static/index.html） |
| `DS-IF-SYNC-API` | `src/server.py::ApiHandler.handle_sync` | POST /api/sync |
| `DS-IF-ITEMS-API` | `src/server.py::ApiHandler.handle_items` | GET /api/items |
| `DS-IF-PRICE-API` | `src/server.py::ApiHandler.handle_price` | PUT /api/items/<商品コード>/price |
| `DS-IF-STATUS-API` | `src/server.py::ApiHandler.handle_status` | GET /api/status |
| `DS-FN-PARSE-PRICE-BODY` | `src/server.py::parse_price_body` | 関数 |
| `DS-FN-MAIN` | `src/server.py::main` | 関数 |
| `DS-MD-SYNC-SERVICE` | `src/sync_service.py` | モジュール |
| `DS-CL-SYNC-SERVICE` | `src/sync_service.py::SyncService` | クラス |
| `DS-FN-SYNC-SERVICE-RUN-SYNC` | `src/sync_service.py::SyncService.run_sync` | メソッド |
| `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2` | `src/sync_service.py::SyncService.fetch_all_items` | メソッド |
| `DS-FN-SELECT-LISTED-ITEMS` | `src/sync_service.py::select_listed_items` | 関数 |
| `DS-MD-ITEM-STORE` | `src/item_store.py` | モジュール |
| `DS-CL-ITEM-STORE` | `src/item_store.py::ItemStore` | クラス |
| `DS-FN-ITEM-STORE-INIT-SCHEMA` | `src/item_store.py::ItemStore.init_schema` | メソッド |
| `DS-FN-ITEM-STORE-REPLACE-ITEMS` | `src/item_store.py::ItemStore.replace_items` | メソッド |
| `DS-FN-ITEM-STORE-RECORD-SYNC-FAILURE` | `src/item_store.py::ItemStore.record_sync_failure` | メソッド |
| `DS-FN-ITEM-STORE-LIST-ITEMS` | `src/item_store.py::ItemStore.list_items` | メソッド |
| `DS-FN-ITEM-STORE-SET-PRICE` | `src/item_store.py::ItemStore.set_price` | メソッド |
| `DS-FN-ITEM-STORE-GET-STATUS` | `src/item_store.py::ItemStore.get_status` | メソッド |
| `DS-MD-MARUICHI-CLIENT` | `external/maruichi/src/maruichi_client.py` | 連携ライブラリ |
| `DS-CL-MARUICHI-CLIENT` | `external/maruichi/src/maruichi_client.py::MaruichiClient` | クラス |
| `DS-IF-MARUICHI-ISSUE-TOKEN-V2` | `external/maruichi/src/maruichi_client.py::MaruichiClient.issue_token` | POST /v2/auth/token |
| `DS-IF-MARUICHI-LIST-ITEMS-V2` | `external/maruichi/src/maruichi_client.py::MaruichiClient.list_items` | GET /v2/items |
| `DS-CL-MARUICHI-API-ERROR` | `external/maruichi/src/maruichi_client.py::MaruichiApiError` | 例外クラス |
| `DS-TS-FIRST-SYNC-AND-LIST-V2-E2E` | `e2e/test_e2e.py::test_first_sync_and_list` | E2E |
| `DS-TS-SET-PRICE-E2E` | `e2e/test_e2e.py::test_set_price` | E2E |
| `DS-TS-RESYNC-CHANGES-E2E` | `e2e/test_e2e.py::test_resync_changes` | E2E |
| `DS-TS-SYNC-FAILURE-V2-E2E` | `e2e/test_e2e.py::test_sync_failure` | E2E |
| `DS-TS-SUPPLIER-LIMITS-V2-E2E` | `e2e/test_e2e.py::test_supplier_limits` | E2E |
| `DS-TS-CONCURRENT-SYNC-E2E` | `e2e/test_e2e.py::test_concurrent_sync` | E2E |
| `DS-TS-MARUICHI-MOCK-V2` | `e2e/test_mock_server.py::test_mock_server_behaves_like_spec` | モックの動きを確かめる E2E |
