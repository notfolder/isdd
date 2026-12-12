# 一時ファイルを作らない決まり 変更設計書

正本は `docs/detail_design.md`。

## 変える設計要素

| DS-ID | データ | 保存 | 要件ID | 区分 |
|---|---|---|---|---|
| `DS-SC-NO-PERSISTENCE-DT-DB-NOT-REQUIRED` | 表示文字列 | プログラム内の固定値。永続化しない | `RQ-DT-DB-NOT-REQUIRED` | [削除] |
| `DS-SC-NO-PERSISTENCE-DT-DB-NOT-REQUIRED` | 表示文字列 | プログラム内の固定値。永続化せず、一時ファイルも作らない | `RQ-DT-DB-NOT-REQUIRED` | [追加] |
