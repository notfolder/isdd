# やることリスト 詳細設計書

## 1. 言語・フレームワーク・アーキテクチャの選定

- 判定日時: 2026-11-01
- 技術制約の要約: 既存コードなし。配備先は手元の PC。チームの技術は Python。OSS のみ

| 判断軸 | 該当 | 理由 |
|---|---|---|
| 既存資産との整合 | なし | 既存コードが無い |
| チームの技術 | あり | Python を扱える |
| 配備先 | あり | 手元の PC のブラウザから使う |
| データの規模と構造 | あり | やることは多くて 200 件。表 1 つ |

| 候補 | 判断軸の評価 | 出典 URL | 確認日 |
|---|---|---|---|
| Python 3 の標準ライブラリ（http.server と sqlite3） | 追加の導入が要らず、1 人で使う規模に足りる | 未調査（ユーザー承認: 2026-11-01） | 2026-11-01 |

- 最終選定結果: 言語は Python 3、フレームワークなし（標準ライブラリの http.server）、DB は SQLite（sqlite3）、実行形態はローカルの Web サーバー（ポート 8765）
- 選定理由: 画面が 1 つで、外部ライブラリが要らないため
- ユーザー承認: 2026-11-01

## 2. システム構成

| コンポーネント名 | 役割 |
|---|---|
| app モジュール | HTTP の受け口、画面の HTML の組み立て、SQLite への保存 |

```mermaid
flowchart TD
    A[ブラウザ] -->|HTTP| B[TodoHandler]
    B --> C[保存処理]
    C --> D[(SQLite ファイル)]
    B --> E[画面の組み立て]
```

手元の PC の中だけで動くので、ネットワーク構成図は書かない。

## 3. データ設計

### 3-1. データモデル

| DS-ID | データ | 構造 | 対応要件ID |
|---|---|---|---|
| `DS-SC-TODO-TABLE` | todo テーブル | id（整数・主キー・自動採番）、title（文字列 100 文字まで、必須）、status（`open` / `done`、必須）、created_at（日時、必須） | `RQ-DT-TODO-PERSISTED`, `RQ-DT-TODO-COMPLETE-TRANSITION` |

DB ファイルの場所は環境変数 `TODO_DB`（既定は `todo.db`）。起動時にテーブルが無ければ作る。

### 3-2. トランザクションと排他制御

利用者は 1 人なので、排他制御は行わない。登録と完了は 1 件ずつコミットする。

### 3-3. 状態遷移

`open`（未完了）から `done`（完了）へだけ遷移する。完了の操作は `open` の行にだけ効く。

## 4. アーキテクチャ設計

### 4-1. 外部設計

要件定義書 4-5 の画面イメージと要素をそのまま使う。

| DS-ID | インターフェース | 入力 | バリデーション | 出力 | エラー仕様 | 対応要件ID |
|---|---|---|---|---|---|---|
| `DS-IF-TODO-LIST-SCREEN` | 一覧画面（`GET /`） | なし | なし | 一覧画面の HTML（状態 200） | なし | `RQ-UI-TODO-LIST-SCREEN`, `RQ-FT-TODO-LIST` |
| `DS-IF-TODO-CREATE` | 登録（`POST /todos`、フォームの `title`） | title | 1〜100 文字 | `/` へ転送（状態 303） | 空か 101 文字以上なら、登録せずに一覧画面を「件名を入れてください」付きで返す（状態 400） | `RQ-FT-TODO-CREATE`, `RQ-FT-TODO-TITLE-REQUIRED` |
| `DS-IF-TODO-COMPLETE` | 完了（`POST /todos/<id>/complete`） | id | 存在する id | `/` へ転送（状態 303） | 無い id は状態 404 | `RQ-FT-TODO-COMPLETE` |

外部システム連携は無い。

### 4-2. 内部設計

```mermaid
flowchart TD
    A[リクエスト] --> B{パスとメソッド}
    B -->|GET /| C[一覧を読む] --> D[画面を組み立てる]
    B -->|POST /todos| E{件名は 1〜100 文字か}
    E -->|はい| F[登録する] --> G[/ へ転送]
    E -->|いいえ| H[エラー付きで画面を返す]
    B -->|POST /todos/id/complete| I[完了にする] --> G
```

## 5. クラス設計

| DS-ID | クラス名 | 責務 | SOLID 原則への適合 | 対応要件ID |
|---|---|---|---|---|
| `DS-CL-TODO-HANDLER` | TodoHandler（`http.server.BaseHTTPRequestHandler` を継承） | パスとメソッドで処理を振り分け、応答を返す | 単一責任: HTTP の受け渡しだけを担い、保存と画面の組み立ては関数に任せる | `RQ-UI-TODO-LIST-SCREEN` |

| DS-ID | 関数 | 責務 | 対応要件ID |
|---|---|---|---|
| `DS-FN-LIST-TODOS` | list_todos(conn) | 全件を登録順に返す | `RQ-FT-TODO-LIST` |
| `DS-FN-CREATE-TODO` | create_todo(conn, title) | 件名を確かめて保存する。不正ならエラー文を返す | `RQ-FT-TODO-CREATE`, `RQ-FT-TODO-TITLE-REQUIRED` |
| `DS-FN-COMPLETE-TODO` | complete_todo(conn, todo_id) | `open` の行を `done` にする。無ければ False | `RQ-FT-TODO-COMPLETE`, `RQ-DT-TODO-COMPLETE-TRANSITION` |
| `DS-FN-RENDER-LIST` | render_list(todos, error) | 一覧画面の HTML を組み立てる | `RQ-UI-TODO-LIST-SCREEN` |

システム内メッセージは「件名を入れてください」の 1 つだけ。

## 6. エラーハンドリングとセキュリティ設計

- エラーハンドリング: 入力の誤りは 400、無い id は 404。それ以外の例外は 500 を返す
- 件名は HTML に出す前にエスケープする
- 認証・認可は無い（手元の PC で 127.0.0.1 にだけ待ち受ける）
- 監査ログは無い

## 7. コード設計

```
src/
```

| DS-ID | ファイル | 役割 | 含まれるクラス | 実現する設計 ID |
|---|---|---|---|---|
| `DS-MD-APP` | src/app.py | 起動、HTTP の受け口、保存、画面の組み立て | TodoHandler | `DS-CL-TODO-HANDLER`, `DS-FN-LIST-TODOS`, `DS-FN-CREATE-TODO`, `DS-FN-COMPLETE-TODO`, `DS-FN-RENDER-LIST` |

- 対応表の粒度: class
- 依存の規則: 無い
- コーディング規約: PEP 8。コードには要件 ID・設計 ID を書かず、設計 ID とコードの対応は `docs/trace_map.md` に記録する。

## 8. テスト設計

### 8-1. テストの種類と方針

- 単体テスト: 4 つの関数（一時ファイルの SQLite を使う）
- 単体テストの実行コマンド: `python3 -m unittest discover -s tests`

### 8-2. E2E テストのシナリオ

| DS-ID | 対応要件ID | 目的 | 前提条件 | 手順 | 期待結果 |
|---|---|---|---|---|---|
| `DS-TS-TODO-CREATE-AND-COMPLETE` | `RQ-TS-TODO-CREATE-AND-COMPLETE` | 登録して完了にできる | 一時の DB でサーバーを起動 | `POST /todos` で件名を送り、`POST /todos/1/complete` を送る | `GET /` の HTML に件名と「完了」が出る |
| `DS-TS-TODO-TITLE-EMPTY` | `RQ-TS-TODO-TITLE-EMPTY` | 空の件名を登録できない | 一時の DB でサーバーを起動 | 空の `title` で `POST /todos` を送る | 状態 400 で「件名を入れてください」が出て、一覧は 0 件 |

### 8-3. E2E の実行手段

テストの中でサーバーを子プロセスとして起動し（`TODO_DB` に一時ファイル、`TODO_PORT` に空いているポート）、標準ライブラリの urllib で HTTP を送って確かめる。

### 8-4. E2E の実行コマンドと運用

- 実行コマンド: `python3 scripts/isdd/unittest_junit.py -s e2e -o e2e/results/e2e.xml`
- テスト資産は `e2e/` に置く。全件通過をゴールにする

### 8-5. テスト以外で確かめる要件

テスト以外で確かめる要件は無い。

## 9. 運用設計

| DS-ID | 項目 | 内容 | 対応要件ID |
|---|---|---|---|
| `DS-OP-APP-START` | 起動 | `python3 src/app.py` で起動し、ブラウザで `http://127.0.0.1:8765/` を開く。ポートは環境変数 `TODO_PORT`（既定 8765）、DB は `TODO_DB`（既定 `todo.db`） | `RQ-DT-TODO-PERSISTED` |

- 初期化は不要（起動時にテーブルを作る）。認証が無いため、初期ユーザーは無い
- 起動方法を README.md に書く

## 10. ログ・監視・アラート・障害対応設計

- ログの設計は必須ではないため、ログの種類と内容の記述は行わない
- 監視・アラートの設計は必須ではないため、監視・アラートの内容と対応方法の記述は行わない
- 障害対応: 起動できなければ、利用者がポートの重なりを確かめて `TODO_PORT` を変える

## 11. 要件と設計の対応表

| RQ-ID | DS-ID |
|---|---|
| `RQ-FT-TODO-CREATE` | `DS-IF-TODO-CREATE`, `DS-FN-CREATE-TODO` |
| `RQ-FT-TODO-LIST` | `DS-IF-TODO-LIST-SCREEN`, `DS-FN-LIST-TODOS` |
| `RQ-FT-TODO-COMPLETE` | `DS-IF-TODO-COMPLETE`, `DS-FN-COMPLETE-TODO` |
| `RQ-FT-TODO-TITLE-REQUIRED` | `DS-IF-TODO-CREATE`, `DS-FN-CREATE-TODO` |
| `RQ-UI-TODO-LIST-SCREEN` | `DS-IF-TODO-LIST-SCREEN`, `DS-CL-TODO-HANDLER`, `DS-FN-RENDER-LIST`, `DS-MD-APP` |
| `RQ-DT-TODO-PERSISTED` | `DS-SC-TODO-TABLE`, `DS-OP-APP-START` |
| `RQ-DT-TODO-COMPLETE-TRANSITION` | `DS-SC-TODO-TABLE`, `DS-FN-COMPLETE-TODO` |
| `RQ-TS-TODO-CREATE-AND-COMPLETE` | `DS-TS-TODO-CREATE-AND-COMPLETE` |
| `RQ-TS-TODO-TITLE-EMPTY` | `DS-TS-TODO-TITLE-EMPTY` |

### 11-1. 除外要件

除外要件は無い。
