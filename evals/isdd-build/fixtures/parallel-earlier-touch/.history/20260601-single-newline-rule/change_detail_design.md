# 出力の改行の決まり 変更設計書

正本は `docs/detail_design.md`。

## 変える設計要素

| DS-ID | 入口 | 入力 | 引数 | 出力 | エラー | 要件ID | 区分 |
|---|---|---|---|---|---|---|---|
| `DS-IF-CLI-ENTRY-UI-HELLO-STDOUT-OUTPUT` | スクリプトの実行（引数なし） | なし | なし | 標準出力に "Hello, World!" を 1 行 | 例外は伝播させ、0 以外の終了コードで終わる | `RQ-UI-HELLO-STDOUT-OUTPUT` | [削除] |
| `DS-IF-CLI-ENTRY-UI-HELLO-STDOUT-OUTPUT` | スクリプトの実行（引数なし） | なし | なし | 標準出力に "Hello, World!" を 1 行。行の終わりの改行は 1 つで、前後に空行を出さない | 例外は伝播させ、0 以外の終了コードで終わる | `RQ-UI-HELLO-STDOUT-OUTPUT` | [追加] |
