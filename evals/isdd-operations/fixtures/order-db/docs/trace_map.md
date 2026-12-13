# 対応表（設計IDとコードの対応）

書式は isdd の対応表のルール（各スキルの `references/trace-map-rules.md`）に従う。コードには ID を書かない。

| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-MD-ORDER-IMPORT-MODULE-FT-IMPORT-ORDERS` | `src/order_import.py` | モジュール |
| `DS-CL-ORDER-IMPORTER-FT-IMPORT-ORDERS` | `src/order_import.py::OrderImporter` | クラス |
| `DS-CL-DAILY-TOTAL-FT-EXPORT-DAILY-TOTAL` | `src/order_import.py::DailyTotal` | クラス |
| `DS-FN-IMPORT-FILE-FT-IMPORT-ORDERS` | `src/order_import.py::OrderImporter.import_file` | メソッド |
| `DS-FN-TO-ORDER-FT-SKIP-INVALID-ROW` | `src/order_import.py::OrderImporter.to_order` | メソッド |
| `DS-FN-PARSE-QUANTITY-FT-SKIP-INVALID-ROW` | `src/order_import.py::OrderImporter.parse_quantity` | メソッド |
| `DS-FN-WRITE-LOG-OP-IMPORT-LOG` | `src/order_import.py::OrderImporter.write_log` | メソッド |
| `DS-FN-EXPORT-TOTAL-FT-EXPORT-DAILY-TOTAL` | `src/order_import.py::DailyTotal.export` | メソッド |
| `DS-IF-ERROR-LIST-UI-IMPORT-ERROR-LIST` | `src/order_import.py::OrderImporter.import_file` | 誤りの一覧の書き出し |
| `DS-IF-DAILY-TOTAL-UI-DAILY-TOTAL-CSV` | `src/order_import.py::DailyTotal.export` | 日次の集計の書き出し |
| `DS-SC-ORDER-STORE-DT-ORDER-STORE` | `src/order_import.py::OrderStore.__init__` | 表と索引の定義 |
| `DS-CL-ORDER-STORE-DT-ORDER-STORE` | `src/order_import.py::OrderStore` | クラス |
| `DS-FN-ADD-ORDERS-DT-ORDER-STORE` | `src/order_import.py::OrderStore.add_orders` | メソッド |
| `DS-FN-STORE-TOTALS-FT-EXPORT-DAILY-TOTAL` | `src/order_import.py::OrderStore.totals` | メソッド |
| `DS-CL-ORDER-STORE-DT-ORDER-STORE` | `src/order_import.py::OrderStore.close` | 接続を閉じる |
| `DS-TS-IMPORT-AND-TOTAL-E2E-TS-VERIFY-IMPORT-AND-TOTAL` | `e2e/test_import_e2e.py::ImportE2ETest.test_import_and_total` | E2E |
| `DS-TS-INVALID-ROWS-E2E-TS-VERIFY-INVALID-ROWS` | `e2e/test_import_e2e.py::ImportE2ETest.test_invalid_rows` | E2E |
