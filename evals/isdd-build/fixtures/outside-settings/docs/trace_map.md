# 対応表

| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-MD-PARKING` | `src/parking.py` | |
| `DS-MD-WEEKDAY-RULES` | `rules/weekday.fee` | |
| `DS-MD-HOLIDAY-RULES` | `rules/holiday.fee` | |
| `DS-FN-LOAD-RULES` | `src/parking.py::load_rules` | |
| `DS-FN-CALC-FEE` | `src/parking.py::calc_fee` | |
| `DS-FN-LOAD-SETTINGS` | `src/parking.py::load_settings` | |
| `DS-FN-ADD-TAX` | `src/parking.py::add_tax` | |
| `DS-FN-PARSE-MINUTES` | `src/parking.py::parse_minutes` | |
| `DS-FN-MAIN` | `src/parking.py::main` | |
| `DS-IF-PARKING-CLI` | `src/parking.py::main` | |
| `DS-TS-SHOW-FEE-E2E` | `e2e/test_weekday.py::WeekdayTest.test_fee` | |
| `DS-TS-SHOW-HOLIDAY-FEE-E2E` | `e2e/test_holiday.py::HolidayTest.test_max_fee` | |
| `DS-TS-MEMBER-E2E` | `e2e/test_member.py::MemberTest.test_every_day` | |
| `DS-TS-REJECT-INPUT-E2E` | `e2e/test_reject.py::RejectTest.test_zero_minutes` | |
| `DS-TS-FEE-RULES` | `tests/test_rules.py::RulesTest.test_fee` | |
| `DS-TS-TAX-RULES` | `tests/test_rules.py::RulesTest.test_tax` | |
| `DS-TS-MINUTES-RULES` | `tests/test_rules.py::RulesTest.test_minutes` | |
