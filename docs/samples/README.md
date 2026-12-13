# 手順書の見本（isdd-operations）

| ファイル | 中身 |
|---|---|
| `runbook-staging-1.xlsx` | 手順が入った手順書の見本（検証の 1 回目）。受注の数量を直す作業。題材のデータベースとコマンドは、見本のために置いた架空のもの |
| `runbook-template.xlsx` | 既定のテンプレート（`ops_runbook.py export-template` の出力） |
| `runbook.json` | 見本の手順書のもとになった手順のデータ |

2 つの xlsx は `ops_runbook.py` の出力で、手で編集しない。スクリプトを変えて `tests/test_ops_runbook.py` の `SampleFilesTest` が落ちたら、次のコマンドで作り直す。

```bash
cd docs/samples
rm runbook-staging-1.xlsx runbook-template.xlsx
python3 ../../shared/scripts/ops_runbook.py build --runbook runbook.json --out runbook-staging-1.xlsx
python3 ../../shared/scripts/ops_runbook.py export-template runbook-template.xlsx
```
