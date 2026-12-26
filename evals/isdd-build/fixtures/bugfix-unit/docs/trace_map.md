# 対応表（設計 ID とコードの対応）

| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-MD-PARKING` | `src/parking.py` | ファイル |
| `DS-FN-CALC-FEE` | `src/parking.py::calc_fee` | 関数 |
| `DS-FN-PARSE-MINUTES` | `src/parking.py::parse_minutes` | 関数 |
| `DS-FN-MAIN` | `src/parking.py::main` | 関数 |
| `DS-IF-PARKING-CLI` | `src/parking.py::main` | 入口 |
| `DS-TS-SHOW-FEE-E2E` | `e2e/test_parking.py::ParkingE2ETest.test_show_fee` | E2E |
| `DS-TS-FEE-RULES` | `tests/test_parking.py::FeeRulesTest.test_fee_rules` | 単体 |
| `DS-TS-REJECT-INPUT-E2E` | `e2e/test_parking.py::ParkingE2ETest.test_reject_input` | E2E |
| `DS-TS-MINUTES-RULES` | `tests/test_parking.py::MinutesRulesTest.test_minutes_rules` | 単体 |
