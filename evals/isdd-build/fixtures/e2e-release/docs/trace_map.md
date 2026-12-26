# 対応表（設計IDとコードの対応）

書式は isdd の対応表のルール（各スキルの `references/trace-map-rules.md`）に従う。コードには ID を書かない。

| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-MD-HELLO-MODULE-FT-PRINT-HELLO-WORLD` | `src/hello.py` | モジュール |
| `DS-CL-HELLO-WORLD-PRINTER-FT-PRINT-HELLO-WORLD` | `src/hello.py::HelloWorldPrinter` | クラス |
| `DS-FN-GET-HELLO-MESSAGE-FT-GET-HELLO-MESSAGE` | `src/hello.py::HelloWorldPrinter.get_hello_message` | メソッド |
| `DS-FN-PRINT-HELLO-WORLD-FT-PRINT-HELLO-WORLD` | `src/hello.py::HelloWorldPrinter.print_hello_world` | メソッド |
| `DS-TS-HELLO-OUTPUT-E2E-TS-VERIFY-HELLO-WORLD-OUTPUT` | `e2e/test_hello_output.py::HelloOutputTest.test_hello_output` | E2E |
| `DS-FN-GREET` | `src/hello.py::greet` | 関数 |
| `DS-TS-HELLO-NAME` | `e2e/test_hello_name.py::HelloNameTest.test_greet` | E2E |
| `DS-FN-REPEAT` | `src/hello.py::repeat` | 関数 |
| `DS-TS-HELLO-COUNT` | `e2e/test_hello_count.py::HelloCountTest.test_repeat` | E2E |
| `DS-FN-SOAK` | `src/hello.py::soak` | 関数 |
| `DS-TS-HELLO-SOAK` | `e2e/test_hello_soak.py::HelloSoakTest.test_soak` | E2E |
| `DS-FN-MAIN` | `src/hello.py::main` | 関数 |
