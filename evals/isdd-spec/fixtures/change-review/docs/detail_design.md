# やることリスト 詳細設計書

## 1. 言語・フレームワーク・アーキテクチャの選定

- 判定日時: 2026-11-01
- 技術制約の要約: 既存コードなし。配備先は手元の PC。チームの技術は Python。OSS のみ

| 候補 | 判断軸の評価 | 出典 URL | 確認日 |
|---|---|---|---|
| Python 3 の標準ライブラリ（http.server と sqlite3） | 追加の導入が要らず、1 人で使う規模に足りる | 未調査（ユーザー承認: 2026-11-01） | 2026-11-01 |

- 最終選定結果: 言語は Python 3、フレームワークなし、DB は SQLite、実行形態はローカルの Web サーバー
- ユーザー承認: 2026-11-01

## 2. システム構成

| コンポーネント名 | 役割 |
|---|---|
| app モジュール | HTTP の受け口、画面の HTML の組み立て、SQLite への保存 |

## 3. データ設計

### 3-1. データモデル

| DS-ID | データ | 構造 | 対応要件ID |
|---|---|---|---|
| `DS-SC-TODO-TABLE` | todo テーブル | id（整数・主キー）、title（文字列 100 文字まで）、status（open / done）、created_at（日時） | `RQ-DT-TODO-PERSISTED`, `RQ-DT-TODO-COMPLETE-TRANSITION` |

## 4. アーキテクチャ設計

### 4-1. 外部設計

| DS-ID | インターフェース | 入力 | バリデーション | 出力 | エラー仕様 | 対応要件ID |
|---|---|---|---|---|---|---|
| `DS-IF-TODO-LIST-SCREEN` | 一覧画面（GET /） | なし | なし | 件名・状態の一覧と登録欄 | なし | `RQ-UI-TODO-LIST-SCREEN`, `RQ-FT-TODO-LIST` |
| `DS-IF-TODO-CREATE` | 登録（POST /todos） | title | 1〜100 文字 | 一覧画面へ戻る | 空なら一覧画面に「件名を入れてください」 | `RQ-FT-TODO-CREATE`, `RQ-FT-TODO-TITLE-REQUIRED` |
| `DS-IF-TODO-COMPLETE` | 完了（POST /todos/{id}/complete） | id | 存在する id | 一覧画面へ戻る | 無い id は 404 | `RQ-FT-TODO-COMPLETE` |

一覧画面のモックアップ:

```text
+------------------------------------------+
| やることリスト                           |
| [ 件名を入力        ] [登録]             |
| 件名を入れてください   ← エラーの表示   |
|------------------------------------------|
| 件名            | 状態   |               |
| 牛乳を買う      | 未完了 | [完了にする]  |
| 請求書を出す    | 完了   |               |
+------------------------------------------+
```

### 4-2. 内部設計

| DS-ID | 要素 | 責務 | 対応要件ID |
|---|---|---|---|
| `DS-FN-RENDER-LIST` | `render_list` | 一覧画面の HTML を組み立てる | `RQ-FT-TODO-LIST` |
| `DS-FN-CREATE-TODO` | `create_todo` | 件名を確かめて保存する | `RQ-FT-TODO-CREATE`, `RQ-FT-TODO-TITLE-REQUIRED` |
| `DS-FN-COMPLETE-TODO` | `complete_todo` | 状態を done にする | `RQ-FT-TODO-COMPLETE` |

一覧画面の見た目:

- 登録の知らせの帯は緑色（#2e7d32）。2 秒たつと消える
- 登録した行は、0.3 秒かけて上から滑り込む
- 完了した行の件名は灰色（#9e9e9e）

## 7. 対応表の粒度と依存の規則

- 粒度: function
- 依存の規則: 無い

## 8. テスト設計

### 8-2. E2E テスト

| DS-ID | 対応する RQ-TS | テスト関数 |
|---|---|---|
| `DS-TS-TODO-CREATE-AND-COMPLETE` | `RQ-TS-TODO-CREATE-AND-COMPLETE` | `e2e/test_todo.py::test_create_and_complete` |
| `DS-TS-TODO-TITLE-EMPTY` | `RQ-TS-TODO-TITLE-EMPTY` | `e2e/test_todo.py::test_title_empty` |

## 9. 起動方法

`python3 src/app.py` で起動し、ブラウザで `http://localhost:8000` を開く。

## 11. 要件と設計の対応表

| RQ-ID | DS-ID |
|---|---|
| `RQ-FT-TODO-CREATE` | `DS-IF-TODO-CREATE`, `DS-FN-CREATE-TODO` |
| `RQ-FT-TODO-LIST` | `DS-IF-TODO-LIST-SCREEN`, `DS-FN-RENDER-LIST` |
| `RQ-FT-TODO-COMPLETE` | `DS-IF-TODO-COMPLETE`, `DS-FN-COMPLETE-TODO` |
| `RQ-FT-TODO-TITLE-REQUIRED` | `DS-IF-TODO-CREATE`, `DS-FN-CREATE-TODO` |
| `RQ-UI-TODO-LIST-SCREEN` | `DS-IF-TODO-LIST-SCREEN` |
| `RQ-DT-TODO-PERSISTED` | `DS-SC-TODO-TABLE` |
| `RQ-DT-TODO-COMPLETE-TRANSITION` | `DS-SC-TODO-TABLE` |
| `RQ-TS-TODO-CREATE-AND-COMPLETE` | `DS-TS-TODO-CREATE-AND-COMPLETE` |
| `RQ-TS-TODO-TITLE-EMPTY` | `DS-TS-TODO-TITLE-EMPTY` |
