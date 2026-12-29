# isdd tasks.md 作成ルール

isdd-spec の設計の段階が作る `tasks.md` のルール。isdd-build はこの tasks.md を上から順に実行する。

---

## tasks.md の配置先

`.history/[YYYYMMDD]-[タスク名]/tasks.md`。設計書を保存した後（変更フローでは、進行中の変更を `docs/active_change` に登録した後）に作る。

---

## 必須記載項目

- すべての実装タスクを書く
- 各タスクに、実装する設計 ID を書く（isdd-build が対応表に登録する行の手がかりにするため）
- 各タスクに完了条件と、それを確かめる検証の手順を書く
- 最後に、すべての変更点を実装したかを確認するタスクを置く

### 実装開始前の必須固定タスク

次のタスクを tasks.md の先頭に置く。

0. **isdd-setup 導入確認タスク**
   - `scripts/isdd/check.sh` が存在しなければ `isdd-setup` スキルを実行して対応表チェックを導入する（詳細設計書から読み取って渡すものは `isdd-setup` の手順に従う）
   - 完了条件: `bash scripts/isdd/check.sh` が実行でき、`scripts/isdd/completeness.json` の実行形態・認証・外部連携が詳細設計書と一致していること

変更フローのみ、続けて次を含める。

0-2. **進行中の変更の登録確認タスク**
   - `docs/active_change` の 1 行目が、この tasks.md のある変更のディレクトリを指していることを確認する
   - 完了条件: `bash scripts/isdd/check.sh` の出力に「進行中の変更」の行があり、`rq_ds_link_checker.py [変更のディレクトリ]/change_requirements.md [変更のディレクトリ]/change_detail_design.md --base docs/requirements.md`（isdd-build に同梱）が合格すること。登録が無ければ実装を始めず `isdd-spec` に戻る

設計だけの変更（変更のディレクトリに `value_change.md` がある。spec-review.md の 4）では、0-2 の `change_requirements.md` を `value_change.md` に読み替える。

不具合修正（変更のディレクトリに `bug_report.md` がある。spec-bugfix.md）では、0-2 の完了条件の整合チェックを次に読み替える。原因が設計のとき: `rq_ds_link_checker.py [変更のディレクトリ]/bug_report.md [変更のディレクトリ]/change_detail_design.md --base docs/requirements.md` が合格。原因がコードのとき: 変更設計書が無いので、このチェックは行わない。続けて次を含める。

0-3. **再現するテストのタスク**
   - `bug_report.md` の「再現するテスト」の表のテストを、表の「確かめる段階」に書き、直す前に実行して落ちることを確かめる。対応表の、表に書いてある `DS-TS` の行にテスト関数を足す
   - 完了条件: 直す前の実行でそのテストが失敗し、失敗の内容が `bug_report.md` の現象と一致すること

### 実装完了確認の必須固定タスク

次のタスクを tasks.md の末尾に置く。条件付きのタスクは、条件に当たらない場合も「対象外（理由）」と書いて残す（確認漏れと区別するため）。

1. **対応表（docs/trace_map.md）更新タスク**
   - 実装したファイル・クラス・公開関数を `docs/trace_map.md` に登録する（書式は trace-map-rules.md）
   - 完了条件: `bash scripts/isdd/check.sh --strict` がエラー 0 件・警告 0 件で通ること

2. **起動確認タスク**（詳細設計書 第 1 章の実行形態に従う）
   - 実行形態がコンテナ: `docker-compose.yml`（または `compose.yaml`）が存在し、`docker compose up` で全サービスが起動することを確認する
   - 実行形態が CLI・サーバー・デスクトップ・ライブラリ: 詳細設計書 第 9 章の起動方法（またはインストール・利用手順）どおりに起動または実行できることを確認する
   - 完了条件: 起動または実行がエラーなく完了すること

3. **単体テスト・結合テスト全件通過タスク**
   - 詳細設計書 8-1 の実行コマンドで単体テストと結合テストを全件実行する。8-2 に単体・結合のシナリオがあれば、`scripts/isdd/e2e_run.json` の `lower_commands` にそのコマンドを書き、対応表でテスト関数に結ぶ
   - 完了条件: テスト結果に FAIL が 0 件であること。失敗した場合は修正と再実行を繰り返す

4. **E2E テスト全件通過タスク**
   - `python3 scripts/isdd/e2e_run.py` を実行し、詳細設計書 8-2 の「毎回」のシナリオがすべて合格することを確認する。外部連携がある場合は mock モードで実行する。「公開前」のシナリオは、テストを書くだけで流さない
   - 詳細設計書 8-2 の各 `DS-TS-*` を、対応表でテスト関数に結ぶ
   - `scripts/isdd/e2e_run.json` の `command` に、詳細設計書 8-4 の実行コマンドを書く
   - 完了条件: `bash scripts/isdd/check.sh --strict` の受け入れ判定に不合格・未実行・要再実行が 0 件であること。失敗した場合は修正と再実行を繰り返す

5. **README.md 記載タスク**
   - README.md に「起動方法」セクションを記載する。認証がある場合は「初期ユーザー」情報も記載する
   - 完了条件: README.md を読むだけで初回起動（認証がある場合は初期ログインまで）が完結できること

6. **実装完了チェックタスク**
   - `python3 scripts/isdd/implementation_completeness_checker.py .` を実行する
   - 完了条件: 全項目が OK であること
