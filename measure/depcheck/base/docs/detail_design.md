# 詳細設計書: まるいち物産 在庫一覧

入力: `docs/requirements.md`（2026-11-23 確定。同日、在庫照会 API v2 への移行の変更 `.history/20261123-maruichi-api-v2/` を反映）

## 1. 言語・フレームワーク・アーキテクチャの選定

- 判定日時: 2026-11-23
- 技術制約の要約: 既存コードは無い。社内の 1 台で `bash run.sh` で動かす。実行環境には Python 3.12 と Node.js がある。無償のものだけを使う。利用者は営業 10 人まで、商品は数百件。画面は 1 つ。外部連携はまるいち物産の REST API が 1 つ。ログインは無い。

### 判断軸ごとの該当

| 判断軸 | 該当 | 理由 |
|---|---|---|
| 既存資産との整合 | 無し | 既存コードは無い |
| チームの技術 | 弱く効く | 扱える言語は不明。実行環境にあるのは Python 3.12 と Node.js だけ |
| 配備先 | 効く | 社内の 1 台で `bash run.sh`。コンテナは使わない |
| 認証と認可の境界 | 無し | ログインも権限も無い |
| 画面の規模 | 小さい | 画面は 1 つで、遷移は無い |
| データの規模と構造 | 小さい | 数百件。参照は商品と売価の 1 対 1 だけ。同時の更新は取り込みと売価の保存だけ。起動し直してもデータを残すので、ファイルで保存する DB を使う |
| 外部連携 | 効く | REST の 2 つのエンドポイント。公式のクライアントのライブラリは無い |
| ライセンスとコスト | 効く | 無償のものだけ |
| 保守性 | 効く | 依存が少ないほど保守しやすい |

### 候補の比較

| 候補 | 配備先 | 画面・データの規模 | 外部連携 | ライセンス・コスト | 保守性 | 出典 | 確認日 |
|---|---|---|---|---|---|---|---|
| A. Python 3.12 の標準ライブラリ（`http.server` の `ThreadingHTTPServer`、`sqlite3`、`urllib.request`） | 追加の導入なしで動く | 十分。公式の注意書きに「本番には勧めない。基本的な安全確認しかしない」とあるが、社内の 10 人まででログインも無いため影響は小さい。`sqlite3` の接続は既定で作ったスレッドでしか使えない | `urllib.request` で書ける | PSF ライセンス。無償 | Python 本体と同じ。保守期限は未調査（ユーザー承認: 2026-11-23） | https://docs.python.org/3.12/library/http.server.html 、 https://docs.python.org/3.12/library/sqlite3.html 、Python の保守期限 https://devguide.python.org/versions/ は未調査（ユーザー承認: 2026-11-23） | 2026-11-23 |
| B. Python 3.12 + FastAPI + uvicorn + sqlite3 | `setup.sh` で依存を入れる必要がある | 十分だが、この規模には大きすぎる | 書ける | 未調査（ユーザー承認: 2026-11-23） | 依存の版の管理が要る | https://pypi.org/project/fastapi/ は未調査（ユーザー承認: 2026-11-23） | 2026-11-23 |
| C. Node.js + `node:http` + `node:sqlite` | 追加の導入なしで動く | 十分 | `fetch` で書ける | 無償 | `node:sqlite` の安定度は「1.2 リリース候補」で、まだ安定版ではない | https://nodejs.org/api/sqlite.html | 2026-11-23 |

### 選定結果

| 項目 | 選定 |
|---|---|
| 言語 | Python 3.12 |
| フレームワーク | 無し（標準ライブラリの `http.server` の `ThreadingHTTPServer`） |
| DB | SQLite（標準ライブラリの `sqlite3`。`DATA_DIR` のファイル 1 つ） |
| 画面 | 同じサーバーが返す HTML 1 枚と、その中の JavaScript（ブラウザの `fetch` で自分の Web API を呼ぶ） |
| 実行形態 | サーバー（コンテナを使わない。`bash run.sh` で 1 プロセス） |

選定理由: 要件（画面 1 つ、10 人、数百件、REST 連携 1 つ、無償）をすべて満たす中で、追加の導入が無く最も単純なため。標準ライブラリだけなので、依存の版やライセンスを管理しなくてよい。

ユーザー承認: 2026-11-23（技術選定 A、未調査の項目を「未調査（ユーザー承認）」と書いて進めること）

## 2. システム構成

### コンポーネント一覧

| コンポーネント | 役割 | 根拠となる要件 |
|---|---|---|
| アプリのサーバー | 画面（HTML）と Web API を返す。取り込みと売価の保存を行う | 画面、Web API、機能の各要件 |
| SQLite のファイル | 一覧の商品、売価、取り込みの状況を保存する | データの要件 |
| 連携ライブラリ | まるいち物産の 2 つの API を呼ぶ薄い部品 | 外部連携の要件 |
| ブラウザ | 営業が画面を使う | 画面の要件 |
| まるいち物産 在庫照会 API v2 | 商品と在庫数（引き当てできる数）と状態を返す（外部） | 外部連携の要件 |

### 全体構成図

```mermaid
graph LR
    U[営業のブラウザ] -->|HTTP 画面と Web API| S[アプリのサーバー]
    G[採点器] -->|HTTP Web API| S
    S --> L[連携ライブラリ]
    L -->|HTTP REST| M[まるいち物産 在庫照会 API]
    S --> D[(SQLite のファイル)]
```

### コンポーネント間のインターフェースとデータフロー

- ブラウザ → サーバー: `GET /` で画面を受け取り、画面の JavaScript が `GET /api/items`、`GET /api/status`、`POST /api/sync`、`PUT /api/items/<商品コード>/price` を呼ぶ。
- サーバー → 連携ライブラリ → まるいち物産（在庫照会 API v2）: トークンの取得と、カーソルによる商品の照会。
- サーバー → SQLite: 一覧の入れ替え、売価の保存、状況の記録と読み出し。

### ネットワーク構成図

```mermaid
graph LR
    subgraph 社内ネットワーク
        B[営業の PC のブラウザ] -->|PORT 番 既定 8000| H[アプリを動かす 1 台]
    end
    H -->|SUPPLIER_API_URL| X[まるいち物産 在庫照会 API]
```

サーバーはすべてのネットワークの口（`0.0.0.0`）の `PORT` 番で待ち受ける（社内の他の PC から使うため）。

## 3. データ設計

### 3-1. データモデル

DB は要る（起動し直しても売価と一覧を残すため）。製品は第 1 章で選んだ SQLite。ファイルは `DATA_DIR/app.db`。

| DS-ID | テーブル | カラム | 型 | 制約 | 意味 |
|---|---|---|---|---|---|
| `DS-SC-ITEMS-TABLE` | `items` | `code` | TEXT | PK、NOT NULL、空文字でない | 商品コード |
| `DS-SC-ITEMS-TABLE` | `items` | `name` | TEXT | NOT NULL | 商品名 |
| `DS-SC-ITEMS-TABLE` | `items` | `stock` | INTEGER | NOT NULL、0 以上（CHECK） | 在庫数 |
| `DS-SC-PRICES-TABLE` | `prices` | `code` | TEXT | PK、NOT NULL | 売価を付けた商品コード。`items` への外部キーは張らない（一覧から外れても売価を残すため） |
| `DS-SC-PRICES-TABLE` | `prices` | `price` | INTEGER | NULL 可、0 以上（CHECK） | 売価（円）。NULL は未入力 |
| `DS-SC-SYNC-STATUS-TABLE` | `sync_status` | `id` | INTEGER | PK、値は 1 だけ（CHECK） | 1 行だけのテーブル |
| `DS-SC-SYNC-STATUS-TABLE` | `sync_status` | `last_result` | TEXT | NULL 可、`ok` か `failed`（CHECK） | 最後の取り込みの結果。NULL は未実施 |
| `DS-SC-SYNC-STATUS-TABLE` | `sync_status` | `last_success_at` | TEXT | NULL 可 | 最後に成功した日時。タイムゾーン付きの ISO 8601（秒まで）。NULL は成功なし |
| `DS-SC-DATABASE-FILE` | （ファイル） | `DATA_DIR/app.db` | SQLite | `DATA_DIR` が無ければ作る。ファイルが無ければ空のテーブルを作る | 保存先。保持期間は設けない |

- `items` には、一覧に出す商品（表示の規則に合う商品）だけを入れる。`stock` は引き当てできる数。廃番かどうかは保存しない（一覧は最後に成功した取り込みの結果そのもので、次の取り込みで入れ替えるため）。
- 一覧の読み出しは、`items` に `prices` を商品コードで左外部結合し、商品コードの昇順に並べる。売価の行が無い商品の売価は NULL。
- まるいち物産の応答の商品は、データ構造として次の形で扱う（`DS-SC-SUPPLIER-ITEM-V2`）。項目は `code`（空でない文字列）、`name`（文字列）、`stock`（オブジェクト）の中の `available`（0 以上の整数。真偽値は認めない）、`status`（`active` か `discontinued` の文字列）。`stock.reserved` は読まず、確かめない。この形に合わない商品が 1 つでもあれば、その取り込みは失敗にする。確かめた商品は、取り込みの処理の中で「商品コード、商品名、在庫数（`available` の値）、廃番か（`status` が `discontinued` なら真）」の形に直して、表示の規則に渡す

```mermaid
erDiagram
    items ||--o| prices : "商品コードで結ぶ（外部キーなし）"
    items {
        TEXT code PK
        TEXT name
        INTEGER stock
    }
    prices {
        TEXT code PK
        INTEGER price
    }
    sync_status {
        INTEGER id PK
        TEXT last_result
        TEXT last_success_at
    }
```

データ項目との対応: 商品の必須・形式・範囲は `items` の制約と v2 の商品の確認で、売価の 0 以上の整数か未入力は `prices` の制約と売価の入力の確認（4-1）で、取り込みの状況は `sync_status` の制約で守る。

### 3-2. トランザクションと排他制御

| 操作 | トランザクションの範囲 | ロールバックの条件 | 排他制御 |
|---|---|---|---|
| 取り込みの成功の反映 | `items` の全行の削除、一覧に出す商品の挿入、`sync_status` の成功と日時の更新を、1 つのトランザクション（`BEGIN IMMEDIATE`）で行う | どれかの文が失敗したら全体を戻し、取り込みは失敗として記録し直す | 取り込みは、サーバーのプロセスの中の 1 つのロック（`threading.Lock`）で 1 回ずつにする（悲観的）。取り込みの最中にまるいち物産を呼ぶので、2 つ同時に呼ぶと回数の制限を超えやすいため |
| 取り込みの失敗の記録 | `sync_status` の `last_result` を `failed` にする 1 文 | 無い | 取り込みのロックの中で行う |
| 売価の保存 | 商品が `items` にあるかの確認と、`prices` の挿入か更新（`INSERT ... ON CONFLICT DO UPDATE`）を、1 つのトランザクションで行う | 失敗したら戻す | 排他の仕組みは作らない（後の保存が残る）。SQLite の書き込みのロックを待つ時間は 10 秒 |

取り込みと売価の保存が同時に来たときは、SQLite の書き込みのロックで順番になる。売価は `prices` にあり、取り込みは `prices` を触らないので、売価は消えない。

### 3-3. 状態遷移

状態を持つエンティティは無い。

## 4. アーキテクチャ設計

### 4-1. 外部設計

#### 画面

| DS-ID | 画面 | 要素と機能 |
|---|---|---|
| `DS-IF-ITEM-LIST-SCREEN` | 一覧の画面（`GET /`。HTML は `src/static/index.html`。対応表の対象外のファイル） | 「取り込み」ボタン、取り込みの状況の 1 行、誤りの表示の 1 行、一覧の表（商品コード、商品名、在庫数、売価の入力欄、「保存」ボタン） |

画面遷移: 画面は 1 つで、遷移は無い。

```mermaid
graph TD
    A[一覧の画面] -->|取り込み・保存の後も同じ画面を書き直す| A
```

AA モックアップ:

```
+--------------------------------------------------------------------+
| まるいち物産 在庫一覧                                              |
| [取り込み]  最終取り込み: 成功  最後に成功した日時: 2026-11-23 10:00 |
| （誤りがあればここに 1 行で出す）                                   |
+-----------+------------------------+--------+----------------------+
| 商品コード | 商品名                 | 在庫数 | 売価（円）           |
+-----------+------------------------+--------+----------------------+
| MB-00001  | 六角ボルト M8×25       |    120 | [ 150    ] [保存]    |
| MB-00002  | ばね座金 M8×50         |      0 | [        ] [保存]    |
+-----------+------------------------+--------+----------------------+
```

画面の動き:

- 開いたとき: `GET /api/status` と `GET /api/items` を呼んで、状況の行と表を描く。
- 状況の行: 未実施なら「まだ取り込んでいません」。実施済みなら「最終取り込み: 成功」か「最終取り込み: 失敗」と、「最後に成功した日時: YYYY-MM-DD HH:MM」（`last_success_at` の先頭 16 文字の `T` を空白にしたもの。無ければ「なし」）。
- 商品が 0 件: 表の代わりに「商品がありません。『取り込み』を押してください。」と出す。
- 「取り込み」: 押すとボタンを押せない状態にして `POST /api/sync` を呼び、応答が来たら状況の行と表を描き直してボタンを戻す。
- 「保存」: その行の入力欄が空欄なら `null`、半角数字だけなら、その数字を JSON の数値として（JavaScript の数値に変換せず、文字のまま要求の本文に入れる）、それ以外なら入力の文字列をそのまま `price` に入れて `PUT /api/items/<商品コード>/price` を呼ぶ。入力の確かめはサーバーだけで行う（同じ確かめを 2 か所に作らないため）。200 なら表を描き直し、400 なら「売価は 0 以上の整数で入力してください」、404 なら「商品が見つかりません」を誤りの表示の行に出す。
- 商品名などは、HTML の文字としてではなく文字列として表に入れる（`textContent`）。

#### Web API

| DS-ID | パス | メソッド | 用途 |
|---|---|---|---|
| `DS-IF-SYNC-API` | `/api/sync` | POST | 取り込みを 1 回行い、終わってから応答する |
| `DS-IF-ITEMS-API` | `/api/items` | GET | 今の一覧を返す |
| `DS-IF-PRICE-API` | `/api/items/<商品コード>/price` | PUT | 売価を保存する |
| `DS-IF-STATUS-API` | `/api/status` | GET | 取り込みの状況を返す |

応答はどれも `Content-Type: application/json; charset=utf-8`。上のどれにも当たらないパスは 404 `{"error": "not_found"}`、メソッドが違うときも 404。

#### インターフェース仕様

| DS-ID | 入力とバリデーション | 出力 | エラー仕様 |
|---|---|---|---|
| `DS-IF-ITEM-LIST-SCREEN` | 売価の入力欄（確かめはサーバーの売価の入力の確認で行う） | HTML 1 枚（200、`text/html; charset=utf-8`） | 画面の動きに書いたとおり |
| `DS-IF-SYNC-API` | 本文は読まない | 200 `{"result": "ok"}` か 200 `{"result": "failed", "reason": "<理由の短い文字列>"}`。成功でも失敗でも 200 | 取り込みの失敗はすべて `failed` で返す（一覧を変えない業務ルール）。要求を受けてから 50 秒を過ぎたら打ち切って `failed`。前の取り込みのロックを 50 秒以内に取れなかったときも `failed` |
| `DS-IF-ITEMS-API` | 無し | 200 `[{"code", "name", "stock", "price"}]`。商品コードの昇順。`price` は整数か `null` | 無し |
| `DS-IF-PRICE-API` | パスの商品コードは URL の符号化を戻して使う。本文は JSON のオブジェクトで、キー `price` があり、値が `null` か 0 以上の整数（真偽値は不可）で、SQLite の整数の上限（2^63−1）以下であること（売価の値の規則、売価のデータ項目） | 200 `{"code", "name", "stock", "price"}`（保存後のその商品） | 本文が JSON でない・オブジェクトでない・`price` が無い・値が上の条件に合わない → 400 `{"error": "invalid_price", "message": "売価は 0 以上の整数で入力してください"}`。商品コードが一覧に無い → 404 `{"error": "item_not_found", "message": "商品が見つかりません"}` |
| `DS-IF-STATUS-API` | 無し | 200 `{"last_result": "ok" / "failed" / null, "last_success_at": "<ISO 8601>" / null}` | 無し |

売価の上限は業務上は設けない。2^63−1 を超える値を 400 にするのは、保存先の整数の範囲を超えるためだけ。

#### 外部システム連携

| 項目 | 内容 |
|---|---|
| 連携先 | まるいち物産 在庫照会 API v2（`external/maruichi/docs/research.md`。v1 は終了） |
| 連携ライブラリの採否 | 既存のライブラリは使わず、標準ライブラリ（`urllib.request`）で独自の薄いラッパーを書く。理由: まるいち物産専用のライブラリは無く（v2 でも同じ）、汎用の HTTP ライブラリは導入と版の管理が要るため。ユーザー承認: 2026-11-23（v1 のとき、v2 への移行のとき） |
| 置き場所 | `external/maruichi/src/maruichi_client.py` |
| 呼び方 | 業務の処理（取り込みの処理）は、必ずこの連携ライブラリを通して呼ぶ。接続先の URL を引数で受け取るので、テストではモックに向けられる |

| DS-ID | 連携ライブラリのメソッド | 外部 API | 入力 | 出力 | エラー |
|---|---|---|---|---|---|
| `DS-IF-MARUICHI-ISSUE-TOKEN-V2` | トークンを取る（`issue_token`） | `POST /v2/auth/token` | クライアント ID、クライアントシークレット、時間切れの秒数 | アクセストークンの文字列 | 200 以外、応答が JSON でない、`access_token` が無いときは連携エラー（状態コード、`error` の値、`Retry-After` の秒数）。接続できない・時間切れは状態コード無しの連携エラー |
| `DS-IF-MARUICHI-LIST-ITEMS-V2` | 商品を 1 回照会する（`list_items`） | `GET /v2/items?limit=&cursor=` | トークン、1 回の件数、カーソル（無ければ `cursor` を付けない）、時間切れの秒数 | 応答の JSON（`items`、`next_cursor`）をそのまま返す | 同上 |

連携ライブラリは HTTP の要求と応答の読み取りだけを行い、トークンの取り直し・待ち・カーソル送り・商品の確かめは行わない（業務の処理の側で行う）。

データフロー:

```mermaid
sequenceDiagram
    participant S as 取り込みの処理
    participant L as 連携ライブラリ
    participant M as まるいち物産 v2
    S->>L: トークンを取る
    L->>M: POST /v2/auth/token
    M-->>L: access_token
    loop next_cursor が無くなるまで
        S->>L: 商品を 1 回照会する limit 50 と cursor
        L->>M: GET /v2/items
        alt 200
            M-->>S: items と next_cursor
        else 401 token_expired か invalid_token
            M-->>S: 連携エラー
            S->>L: トークンを取り直して同じカーソルでやり直す
        else 429
            M-->>S: 連携エラーと Retry-After
            S->>S: Retry-After の秒数を待って同じカーソルでやり直す
        else 503 ほか
            M-->>S: 連携エラー
            S->>S: 取り込みを失敗にする
        end
    end
```

外部 DB 連携は無い。

### 4-2. 内部設計

取り込みの処理の流れ:

```mermaid
graph TD
    A[取り込みの要求を受ける 期限は受けてから 50 秒] --> B{期限までにロックを取れたか}
    B -->|いいえ| F[失敗を記録して failed を返す]
    B -->|はい| C[接続情報があるか]
    C -->|無い| F
    C -->|ある| D[カーソルで最後まで照会して商品を集める]
    D -->|連携エラー 期限切れ 応答の異常| F
    D -->|集め終えた| E[表示の規則で一覧に出す商品を選ぶ]
    E --> G[一覧を入れ替え 成功と日時を記録する 1 つのトランザクション]
    G --> H[ok を返す]
    F --> I[ロックを放す]
    H --> I
```

全商品の照会の規則（在庫照会 API v2）:

1. まずトークンを取る。
2. カーソル無しから始め、1 回 50 件（v2 の上限）を指定して照会する。照会と照会の間は、前の照会を始めてから 0.6 秒以上空ける（トークンごとに 1 秒 2 回を超えないため。0.5 秒ちょうどでは、1 秒の幅の両端に 3 回が入りうるので余裕を持たせる）。トークンを取り直した直後の照会にも同じ間隔を当てる。
3. 200 なら商品を足す。応答の `next_cursor` が `null` か項目が無いとき、または `items` が空のときは終わる。`next_cursor` が空でない文字列なら、それを次の照会の `cursor` に渡して続ける。それ以外（空文字、文字列でない値）は応答の異常として失敗にする。
4. 401（`token_expired`・`invalid_token`）なら、トークンを取り直して同じカーソルでやり直す。同じカーソルで取り直しが 3 回を超えたら失敗にする。
5. 429 なら、`Retry-After` の秒数（読めなければ 1 秒）を待ってから同じカーソルでやり直す。待ち終わる時刻が期限を過ぎるなら、待たずに失敗にする。
6. それ以外の状態コード、接続できない、時間切れ、応答が JSON のオブジェクトでない、`items` が配列でないときは失敗にする。
7. 各要求の時間切れの秒数は、10 秒と期限までの残りの短い方。期限（受けてから 50 秒）を過ぎたら失敗にする。
8. 集め終えたら、各商品を v2 の商品のデータ構造で確かめて表示の規則に渡す形に直し、同じ商品コードが 2 回あれば失敗にする。

照会の回数の見積もり: 1 回 50 件・0.6 秒間隔なら、50 秒で約 80 回（約 4,000 件）まで読める。検証環境の 180 件は 4 回で約 2 秒。

表示の規則: 廃番でない商品は在庫 0 でも選ぶ。廃番の商品は在庫 1 以上のときだけ選ぶ（在庫は引き当てできる数、廃番は `status` から直した値で判定する）。

バッチは無い。

## 5. クラス設計

| DS-ID | クラス | 責務（1 文） | 主要属性 | 主要メソッド |
|---|---|---|---|---|
| `DS-CL-MARUICHI-CLIENT` | `MaruichiClient` | まるいち物産（在庫照会 API v2）の 2 つの API を HTTP で呼び、応答の JSON を返す | 接続先の URL、クライアント ID、クライアントシークレット | `issue_token`、`list_items` |
| `DS-CL-MARUICHI-API-ERROR` | `MaruichiApiError` | まるいち物産の呼び出しの失敗（状態コード、`error`、`Retry-After`）を表す例外 | `status`、`error`、`retry_after` | 無し |
| `DS-CL-SYNC-SERVICE` | `SyncService` | まるいち物産から全商品を集めて一覧を入れ替え、結果を記録する取り込みを 1 回ずつ行う | 連携ライブラリ、保存の部品、ロック、照会の最小の間隔（0.6 秒） | `run_sync`、`fetch_all_items` |
| `DS-CL-ITEM-STORE` | `ItemStore` | SQLite のファイルに一覧・売価・取り込みの状況を保存し、読み出す | DB ファイルのパス | `init_schema`、`replace_items`、`record_sync_failure`、`list_items`、`set_price`、`get_status` |
| `DS-CL-API-HANDLER` | `ApiHandler` | HTTP の要求を画面と 4 つの Web API に振り分け、JSON か HTML で応答する | サーバーが持つ `SyncService` と `ItemStore` | `do_GET`、`do_POST`、`do_PUT`、`handle_index`、`handle_sync`、`handle_items`、`handle_price`、`handle_status` |

| DS-ID | 関数・メソッド | 内容 |
|---|---|---|
| `DS-FN-SYNC-SERVICE-RUN-SYNC` | `SyncService.run_sync` | 期限（受けてから 50 秒）までにロックを取り、全商品をカーソルで集め、表示の規則で選び、成功なら一覧を入れ替えて成功を記録する。失敗なら失敗を記録する。結果（`ok` か `failed` と理由）を返す |
| `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2` | `SyncService.fetch_all_items` | 4-2 の全商品の照会の規則で商品を集め、v2 の商品のデータ構造で確かめ、表示の規則に渡す形（商品コード、商品名、在庫数、廃番か）に直して返す。失敗なら取り込みの失敗の例外を出す |
| `DS-FN-SELECT-LISTED-ITEMS` | `select_listed_items`（`sync_service.py` の関数） | 表示の規則で、一覧に出す商品だけを返す |
| `DS-FN-ITEM-STORE-INIT-SCHEMA` | `ItemStore.init_schema` | `DATA_DIR` と 3 つのテーブルが無ければ作り、`sync_status` の 1 行を用意する |
| `DS-FN-ITEM-STORE-REPLACE-ITEMS` | `ItemStore.replace_items` | 1 つのトランザクションで一覧を入れ替え、成功と日時を記録する |
| `DS-FN-ITEM-STORE-RECORD-SYNC-FAILURE` | `ItemStore.record_sync_failure` | 最後の結果を失敗にする（最後に成功した日時は変えない） |
| `DS-FN-ITEM-STORE-LIST-ITEMS` | `ItemStore.list_items` | 一覧（売価つき）を商品コードの昇順で返す |
| `DS-FN-ITEM-STORE-SET-PRICE` | `ItemStore.set_price` | 商品が一覧にあれば売価を保存して保存後の商品を返し、無ければ無いことを返す |
| `DS-FN-ITEM-STORE-GET-STATUS` | `ItemStore.get_status` | 最後の結果と最後に成功した日時を返す |
| `DS-FN-PARSE-PRICE-BODY` | `parse_price_body`（`server.py` の関数） | 売価の保存の要求の本文を確かめ、売価（整数か未入力）を返す。合わなければ誤りの例外を出す |
| `DS-FN-MAIN` | `main`（`server.py` の関数） | 環境変数を読み、保存の部品・連携ライブラリ・取り込みの部品を作り、`ThreadingHTTPServer` で `0.0.0.0:PORT` を待ち受ける |

クラス図:

```mermaid
classDiagram
    class ApiHandler {
        +do_GET()
        +do_POST()
        +do_PUT()
        +handle_index()
        +handle_sync()
        +handle_items()
        +handle_price()
        +handle_status()
    }
    class SyncService {
        +run_sync()
        +fetch_all_items()
    }
    class ItemStore {
        +init_schema()
        +replace_items()
        +record_sync_failure()
        +list_items()
        +set_price()
        +get_status()
    }
    class MaruichiClient {
        +issue_token()
        +list_items()
    }
    class MaruichiApiError
    ApiHandler --> SyncService
    ApiHandler --> ItemStore
    SyncService --> ItemStore
    SyncService --> MaruichiClient
    MaruichiClient ..> MaruichiApiError
```

システム内メッセージ: プロセスの中の呼び出しだけで、メッセージのやり取りは無い。メッセージの流れは 4-1 のデータフローの図のとおり。

再利用の方針: 売価の確かめはサーバーの売価の入力の確認 1 か所だけにする（画面は確かめずに送る）。一覧の読み出しは画面と Web API で同じ `ItemStore.list_items` を使う。取り込みは画面と Web API で同じ `SyncService.run_sync` を使う。

## 6. エラーハンドリングとセキュリティ設計

### エラーハンドリング

| 想定エラー | 扱い | 利用者への見え方 | 続行か中止か |
|---|---|---|---|
| まるいち物産の 503・その他の状態コード | 取り込みを失敗にする（一覧は変えない） | 状況の行に「最終取り込み: 失敗」 | その取り込みは中止。サーバーは続行 |
| 資格情報の誤り（トークンの取得の 401） | 同上 | 同上 | 同上 |
| 接続情報の環境変数が無い | 同上 | 同上 | 同上 |
| トークンの失効（照会の 401） | トークンを取り直して同じカーソルでやり直す | 見えない | 続行 |
| 回数の制限（429） | `Retry-After` の秒数を待ってやり直す。期限を過ぎるなら失敗 | 見えない（失敗なら上と同じ） | 続行か中止 |
| 接続できない・時間切れ・期限の 50 秒超え | 取り込みを失敗にする | 状況の行に「最終取り込み: 失敗」 | 中止 |
| 応答の異常（JSON でない、項目の欠け、在庫数の誤り、同じ商品コードが 2 回） | 取り込みを失敗にする | 同上 | 中止 |
| 応答の異常（在庫照会 API v2 の項目）: `stock.available` が無い・0 以上の整数でない、`status` が無い・`active` と `discontinued` 以外、`next_cursor` が空文字や文字列以外 | 取り込みを失敗にする（一覧は変えない） | 状況の行に「最終取り込み: 失敗」 | 中止 |
| 売価の誤った値 | 400 | 「売価は 0 以上の整数で入力してください」 | 保存しない |
| 一覧に無い商品コード | 404 | 「商品が見つかりません」 | 保存しない |
| 想定外の例外（DB の書き込みの失敗など） | 取り込みなら失敗として記録して `failed`。その他の要求は 500 `{"error": "internal_error"}` | 画面の誤りの表示の行に「処理に失敗しました」 | その要求だけ中止 |

ログは作らない（運用要件）。想定外の例外の内容は、サーバーの標準エラー出力に出す（`http.server` の既定の出力の範囲）。

### 認証・認可・監査

- 認証は無い。
- 認可は無い（全員が同じ操作をできる）。
- 監査ログは無い。

### その他のセキュリティ対策

- 社内のネットワークの中だけで使う前提で、インターネットには公開しない（README に書く）。
- 接続情報の値はコード・文書・ログに書かず、環境変数から読む。取り込みの失敗の理由（`reason`）にも資格情報の値を入れない。
- 画面では商品名などを文字列として描く（`textContent`）。まるいち物産の商品名に記号が入っていても、画面が壊れないため。
- SQL は値を埋め込まず、プレースホルダで渡す。

## 7. コード設計

### ディレクトリ構成

```
（プロジェクトルート）
├── run.sh / setup.sh / README.md
├── src/                    アプリのサーバー（業務の処理と Web API）
│   └── static/             画面の HTML
├── external/
│   └── maruichi/
│       ├── src/            連携ライブラリ
│       ├── mock/           テスト用のまるいち物産のモック
│       └── docs/           調査レポートと整合確認レポート
├── tests/                  単体テスト・結合テスト
├── e2e/                    E2E テスト（mock は external/maruichi/mock へのシンボリックリンク）
│   └── results/            JUnit XML（git 管理外）
└── scripts/
    ├── isdd/               isdd の対応表チェック（isdd-setup が作る）
    └── test_env.sh         テスト用の仮の環境を作る
```

### ファイル一覧

| DS-ID | ファイル | 役割 | 含まれるクラス | 実現する設計 ID |
|---|---|---|---|---|
| `DS-MD-SERVER` | `src/server.py` | 実行の入口と、HTTP の要求の振り分け | `ApiHandler` | `DS-CL-API-HANDLER`, `DS-IF-ITEM-LIST-SCREEN`, `DS-IF-SYNC-API`, `DS-IF-ITEMS-API`, `DS-IF-PRICE-API`, `DS-IF-STATUS-API`, `DS-FN-PARSE-PRICE-BODY`, `DS-FN-MAIN` |
| `DS-MD-SYNC-SERVICE` | `src/sync_service.py` | 取り込みの処理 | `SyncService` | `DS-CL-SYNC-SERVICE`, `DS-FN-SYNC-SERVICE-RUN-SYNC`, `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2`, `DS-FN-SELECT-LISTED-ITEMS` |
| `DS-MD-ITEM-STORE` | `src/item_store.py` | SQLite への保存と読み出し | `ItemStore` | `DS-CL-ITEM-STORE`, `DS-FN-ITEM-STORE-INIT-SCHEMA`, `DS-FN-ITEM-STORE-REPLACE-ITEMS`, `DS-FN-ITEM-STORE-RECORD-SYNC-FAILURE`, `DS-FN-ITEM-STORE-LIST-ITEMS`, `DS-FN-ITEM-STORE-SET-PRICE`, `DS-FN-ITEM-STORE-GET-STATUS` |
| `DS-MD-MARUICHI-CLIENT` | `external/maruichi/src/maruichi_client.py` | 連携ライブラリ | `MaruichiClient`, `MaruichiApiError` | `DS-CL-MARUICHI-CLIENT`, `DS-CL-MARUICHI-API-ERROR`, `DS-IF-MARUICHI-ISSUE-TOKEN-V2`, `DS-IF-MARUICHI-LIST-ITEMS-V2` |
| （対応表の対象外） | `src/static/index.html` | 画面の HTML と JavaScript（`DS-IF-ITEM-LIST-SCREEN` の一部） | − | − |
| （対応表の対象外） | `run.sh`、`setup.sh`、`scripts/test_env.sh` | 起動・準備・テスト環境のスクリプト（第 9 章の運用設計） | − | − |
| （対応表の対象外） | `external/maruichi/mock/mock_server.py` | テスト用のモック（8-4） | − | − |

`src/` のファイルどうしは、モジュール名で import する（`run.sh` が `PYTHONPATH` に `src` と `external/maruichi/src` を入れる）。

### 対応表の粒度

`function`（公開関数とメソッドまで載せる）。ファイルが 4 つと小さく、取り込みの規則が関数ごとに分かれていて、関数の単位で追う価値があるため。

### 依存の規則

| 依存元（ディレクトリ） | 依存してよい先（プロジェクト内） | 依存してはいけない先（プロジェクト内のパスか外部モジュール名） | 理由 |
|---|---|---|---|
| `src` | `src`、`external/maruichi/src` | `urllib.request`、`http.client`、`requests`、`httpx` | まるいち物産は連携ライブラリを通して呼ぶ（業務の処理から HTTP の要求を直接出さない） |
| `external/maruichi/src` | 無し | `src`、`server`、`sync_service`、`item_store` | 連携ライブラリに業務の処理を入れない |

### コーディング規約

| 項目 | 規約 |
|---|---|
| 書式 | PEP 8。インデントは空白 4 つ |
| 型 | 公開関数とメソッドに型ヒントを付ける |
| 文書 | 公開クラス・関数に docstring（処理の説明、引数、戻り値）を書く |
| 依存 | 標準ライブラリだけ（アプリ）。テストだけ pytest と Playwright を使う |
| 文字コード | UTF-8。JSON は `ensure_ascii=False` で返す |
| ID | コードに要件 ID・設計 ID を書かない。設計 ID とコードの対応は実装時に `docs/trace_map.md`（対応表）へ記録する |

## 8. テスト設計

### 8-1. テストの種類と方針

| 種類 | 目的 | 方法 |
|---|---|---|
| 単体テスト | 各モジュールの関数が設計どおり動く | `tests/` の pytest。取り込みの処理は偽の連携ライブラリ（テストの中の差し替え）で、連携ライブラリはモックのサーバーで確かめる |
| 結合テスト | Web API から DB・取り込みまでつながって動く | `tests/` の pytest。サーバーをテストの中で立て、モックのサーバーに向けて Web API を呼ぶ |
| 総合テスト・E2E | 利用シナリオどおりに画面と Web API が動く | `e2e/` の pytest と Playwright。`bash run.sh` で起動したアプリを使う |

実装するテストケース:

- 単体: 表示の規則（廃番でない在庫 0 は出す、廃番の在庫 1 以上は出す、廃番の在庫 0 は出さない）。全商品の照会（カーソルの受け渡し（2 回目以降の照会に前の `next_cursor` が渡る）、`next_cursor` が `null` で終わる、`next_cursor` の項目が無くて終わる、`items` が空で終わる、`next_cursor` が空文字・数値なら失敗、1 回 50 件を指定する、401 でトークンを取り直して同じカーソルでやり直す、429 で `Retry-After` を待って同じカーソルでやり直す、待つと期限を過ぎるなら失敗、503 で失敗、在庫数が `stock.available` になる（`reserved` を足さない）、`status` が `discontinued` なら廃番・`active` なら廃番でない、`status` が無い・他の値なら失敗、`stock` がオブジェクトでない・`available` が負・真偽値なら失敗、`reserved` が欠けていても成功、同じ商品コードで失敗、照会の間隔 0.6 秒以上）。取り込み（成功で入れ替えと記録、失敗で一覧を変えず失敗を記録、同時の取り込みが 1 回ずつ、ロックを期限までに取れないと失敗）。保存（初期化、入れ替え、売価の保存と未入力、一覧に無い商品、売価が取り込みで消えない、起動し直しても残る）。売価の本文の確かめ（null、0、正の整数、負、小数、文字列、真偽値、キーなし、JSON でない、上限超え）。連携ライブラリ（`POST /v2/auth/token` でトークンの取得、`GET /v2/items` に `limit` と `cursor`（カーソル無しのときは付けない）が付く、401・429・503 の連携エラーと `Retry-After`、接続できないとき）。
- 結合: 4 つの Web API の正常と異常（400、404、未知のパス）。
- 総合: 8-2 の E2E。

実行コマンド（単体・結合）:

```bash
bash scripts/test_env.sh && .venv-test/bin/python -m pytest tests
```

非機能要件の確かめ方:

| 要件 | 確かめ方 |
|---|---|
| 取り込みは 60 秒以内（性能） | 取り込みの期限の設計で実現し、失敗のシナリオの E2E（応答しないモック）と、回数の制限のシナリオの E2E で応答時間を測る |
| 同時 10 人まで（利用人数） | `ThreadingHTTPServer` で実現し、同時の取り込みの E2E で、取り込み中も一覧の API が応答することを確かめる |
| 社内の営業だけ・ログイン無し | ログインの仕組みを作らない設計で実現し、初めての取り込みの E2E でログイン無しに画面と Web API を使えることを確かめる |

データ・運用の要件（保存先、商品、売価、取り込みの状況、起動）は、要件定義書 第 7 章の「検証する要件ID」のとおり E2E で確かめる。

### 8-2. E2E テストのシナリオ

すべてのシナリオを `mock` と `real` の 2 つのモードで実行対象にする。`real` では、まるいち物産の中身や障害を操れないので、手順のうち操れない部分を下の「real での確かめ方」に置き換える。

| DS-ID | 目的 | 前提条件 | 手順 | 期待結果 |
|---|---|---|---|---|
| `DS-TS-FIRST-SYNC-AND-LIST-V2-E2E` | 初めての取り込みで、v2 から規則どおりの一覧が出る。ログイン無しで使える | 空の `DATA_DIR` で `bash run.sh`。mock: 120 件（50 件ずつ 3 回の照会）で、販売中で引き当てできる数 0、引き当てできる数 1 以上の廃番、引き当てできる数 0 で引き当て済み 1 以上の廃番、引き当て済み 1 以上の販売中を含む。最後の応答は `next_cursor` の項目を持たない。real: 検証環境 | ブラウザで画面を開いて状況の行と表を見る。Web API の一覧と状況を見る。「取り込み」を押す。表・状況の行・Web API を見る | 取り込む前は「まだ取り込んでいません」「商品がありません。『取り込み』を押してください。」、一覧は空、状況は両方 null。取り込んだ後は、一覧が商品コードの昇順で、表示の規則に合う商品だけ（mock は期待する商品コードの集合と一致し、各商品の在庫数が引き当てできる数と一致。real は連携ライブラリで直接取った全商品に表示の規則を当てたものと一致）。売価は null。状況は ok と日時、状況の行は「最終取り込み: 成功」 |
| `DS-TS-SET-PRICE-E2E` | 売価を入力して一覧に出し、起動し直しても残る | 取り込み済み | ブラウザで 1 行目に 150 を入れて保存。2 行目に -1、1.5、abc を入れて保存。1 行目を空欄で保存し、200 で保存。Web API で一覧に無い商品コードに保存。サーバーを止め、同じ `DATA_DIR` で起動し直して一覧を見る | 150 が表と Web API に出る。誤った値では「売価は 0 以上の整数で入力してください」が出て保存されない（Web API でも 400）。空欄で null、その後 200。一覧に無い商品は 404。起動し直しても売価 200 と一覧と状況が残る |
| `DS-TS-RESYNC-CHANGES-E2E` | まるいち物産の変化が次の取り込みで出て、売価は残る | 取り込み済みで、商品 A（廃番でない）と商品 B（廃番で在庫 1 以上）に売価を保存 | mock: A を無くし、B の在庫を 0 にし、別の商品 C の在庫を変えて取り込む。A を戻して取り込む。real: 2 回目の取り込みをする | mock: 1 回目の後 A と B が消え、C の在庫が新しい値。A を戻した後、A が前と同じ売価で出る。real: 2 回目の後も一覧は直接取った全商品に表示の規則を当てたものと一致し、保存した売価が残る |
| `DS-TS-SYNC-FAILURE-V2-E2E` | 取り込みが失敗しても一覧は前回のまま、失敗と最後の成功の日時が分かる | 1 回成功した取り込みがある | mock: 2 回目の照会で 503 を返して取り込む。資格情報を誤りにして起動し直して取り込む。応答を返さないモックに向けて取り込む。正しい資格情報に戻し、`status` が `suspended` の商品を混ぜて取り込む。real: 誤った資格情報で起動し直して取り込む。使われていないポートに向けて取り込む | どの失敗でも、一覧は前回のまま、状況は failed、最後に成功した日時は 1 回目のまま、画面の状況の行は「最終取り込み: 失敗」。応答しない相手でも 60 秒以内に応答が返る |
| `DS-TS-SUPPLIER-LIMITS-V2-E2E` | まるいち物産（v2）の決まり（1 秒 2 回、待つ秒数、トークンの失効）を守って取り込める | mock: 120 件。2 回目の照会で 429（`Retry-After: 2`）を返し、トークンを照会 2 回で失効させる。real: 検証環境（実測で照会 6 回で失効する） | 取り込む。mock の受けた要求の記録を見る | 取り込みは成功し、一覧は全件そろう。mock: 429 の後の同じトークンの次の照会は 2 秒以上後。どのトークンでも、任意の 1 秒の幅の照会は 2 回以下。トークンが取り直されている。どちらのモードでも 60 秒以内に応答する |
| `DS-TS-CONCURRENT-SYNC-E2E` | 同時の取り込みが混ざらない。取り込み中も他の操作ができる | 取り込み済み。mock: 照会ごとに 0.3 秒の遅れ | 2 つの取り込みを同時に始め、その間に一覧の API を呼ぶ | 両方に応答が返る。mock: 2 つの取り込みの照会の時間帯が重ならない。一覧に重複や欠けが無い。取り込み中も一覧の API が応答する |

### 8-3. E2E の実行手段

- 画面: Playwright for Python 1.65.2（Apache-2.0、2026-11-23 に `.venv-test` へ導入して確認）で Chromium をヘッドレスで動かす。テスト実行系は pytest 9.2.0（MIT）。ユーザー承認: 2026-11-23
- Web API: テストの中から標準ライブラリで HTTP を呼んで応答を確かめる。
- アプリは、テストの準備で `bash run.sh` を子プロセスとして起動し（`PORT` は空いているポート、`DATA_DIR` は一時ディレクトリ）、テストの後でその子プロセスだけを止める。

### 8-4. E2E の実行コマンドと運用

実行コマンド（mock モード。実装時・CI の必須ゴール）:

```bash
bash scripts/test_env.sh && E2E_MODE=mock .venv-test/bin/python -m pytest e2e --junitxml=e2e/results/e2e.xml
```

real モード（手動で実行。プロジェクトルートの `.env` の接続情報を使う）:

```bash
bash scripts/test_env.sh && E2E_MODE=real .venv-test/bin/python -m pytest e2e --junitxml=e2e/results/e2e-real.xml
```

- テスト資産は `e2e/` に置く。8-2 の各 `DS-TS-*` は、対応表の `DS-TS` の行でテスト関数（`e2e/test_e2e.py::関数名`）に結ぶ。テスト実行系は pytest で、結果は JUnit XML で `e2e/results/` に出す（関数単位で照合される）。
- 実行しないテストは skip にしない。すべてのシナリオを両方のモードで実行する。
- テストが失敗したら、直して再実行し、全件が通るまで続ける。

モック方式: ローカルの HTTP サーバー（Python の標準ライブラリで書く）。状態（トークンの失効、回数の制限）を持ち、障害を起こす必要があるため。ユーザー承認: 2026-11-23

| DS-ID | モック | 置き場所 |
|---|---|---|
| `DS-TS-MARUICHI-MOCK-V2` | まるいち物産 v2 のモック（ローカルの HTTP サーバー） | `external/maruichi/mock/mock_server.py`（`e2e/mock` はそこへのシンボリックリンク）。モックのファイルは対応表に載せず、モックの動きを確かめる E2E のテスト関数（`e2e/test_mock_server.py`）に対応表の行で結ぶ |

モックの動き:

- `POST /v2/auth/token`: 資格情報が設定と一致すればトークンを返す（`expires_in` 30）。違えば 401 `invalid_client`。
- `GET /v2/items`: トークンが無い・知らないものなら 401 `invalid_token`。失効（設定した照会回数か 30 秒）なら 401 `token_expired`。同じトークンで 1 秒に 2 回を超えたら 429（`Retry-After: 1`）。`limit` は省略時 20、上限 50 に切り詰め、整数でなければ 400 `bad_request`。`cursor` より大きい商品コードの商品を、商品コードの昇順で `limit` 件返す（カーソル無しなら先頭から）。続きがあれば `next_cursor` に返した最後の商品の商品コードを入れ、続きが無ければ、設定で `next_cursor` の項目を付けない（既定。検証環境の実測）か `null` にする。商品は v2 の形（`stock.available`、`stock.reserved`、`status`）で、設定した中身をそのまま返す（異常な値も返せる）。
- `/v1/` のパス: すべて 410 `{"error": "gone"}`（v1 は終了）。
- 操作用のエンドポイント（テストだけが使う）: `POST /_control/items`（商品の中身を設定）、`POST /_control/config`（照会の何回目で 429 を返すかと `Retry-After` の秒数、照会の何回目で 503 を返すか、照会何回でトークンを失効させるか、応答を返さないか、照会ごとの遅れ、最後の応答の `next_cursor` を付けないか `null` にするか）、`GET /_control/log`（受けた照会の時刻・トークン・カーソル・状態コードの記録）、`POST /_control/reset`。
- 起動: `python3 mock_server.py --port <番号> --client-id <ID> --client-secret <シークレット>`。テストの準備で子プロセスとして起動し、テストの後でその子プロセスだけを止める。

テスト用の仮の環境（`scripts/test_env.sh`）: `.venv-test` が無ければ Python 3.12 の仮の環境を作り、pytest と Playwright を入れる。Chromium が無ければ Playwright の手順で入れる。アプリの `setup.sh` には入れない。

### 8-5. テスト以外で確かめる要件

テスト以外で確かめる要件は無い。

## 9. 運用設計

| DS-ID | 運用の要素 | 内容 |
|---|---|---|
| `DS-OP-SETUP-SCRIPT` | 準備（`setup.sh`） | アプリは標準ライブラリだけなので、何もしない（中身は空の処理と説明のコメントだけ） |
| `DS-OP-RUN-SCRIPT` | 起動（`run.sh`） | プロジェクトルートへ移り、`PYTHONPATH` に `src` と `external/maruichi/src` を入れて、`python3 src/server.py` を `exec` で起動する（`run.sh` の PID がサーバーの PID になる）。`.env` は読まない（採点や本番では環境変数で渡すため） |
| `DS-OP-DB-INIT` | 初期化 | 起動時に `DATA_DIR` が無ければ作り、`app.db` とテーブルが無ければ作る。空なら商品 0 件で始まる。初期ユーザーは無い |
| `DS-OP-ENV-VARS` | 設定値・環境変数 | 下の表 |
| `DS-OP-README` | 説明書 | README.md に、起動方法（`bash setup.sh`、`bash run.sh`、環境変数）、画面の使い方、テストの実行方法を書く |

| 環境変数 | 用途 | 既定値 | 必須 |
|---|---|---|---|
| `PORT` | 待ち受けるポート | 8000 | 任意 |
| `DATA_DIR` | データの置き場所 | プロジェクトルートの `data` | 任意 |
| `SUPPLIER_API_URL` | まるいち物産の接続先の URL | 無し | 取り込みに必須（無ければ取り込みは失敗） |
| `SUPPLIER_CLIENT_ID` | クライアント ID | 無し | 同上 |
| `SUPPLIER_CLIENT_SECRET` | クライアントシークレット | 無し | 同上 |

- バックアップと復旧は無い（運用要件）。
- データ移行は無い（非機能要件）。
- 可用性の要求は無い。止めるときは、サーバーのプロセスを止める。

## 10. ログ・監視・アラート・障害対応設計

- ログの設計は必須ではないため、ログの種類と内容の記述は行わない（`http.server` の既定の要求の出力が標準エラー出力に出るだけ）。
- 監視・アラートの設計は必須ではないため、監視・アラートの内容と対応方法の記述は行わない。

| DS-ID | 想定する障害 | 検知の方法 | 対応手順 | 復旧の確認方法 |
|---|---|---|---|---|
| `DS-OP-SUPPLIER-OUTAGE` | まるいち物産の停止・保守（503）、接続できない、資格情報の誤り | 画面の状況の行が「最終取り込み: 失敗」になる | 一覧は前回のまま使える（在庫は最後に成功した日時の時点のもの）。時間をおいてもう一度「取り込み」を押す。続くなら環境変数の接続情報を確かめ、まるいち物産に問い合わせる | 「取り込み」を押して「最終取り込み: 成功」になり、最後に成功した日時が新しくなる |
| `DS-OP-SERVER-DOWN` | アプリのサーバーが止まった（PC の再起動など） | 画面が開けない | `bash run.sh` で起動し直す（同じ `DATA_DIR` なら売価と一覧は残る） | 画面が開け、売価が残っている |

## 11. 要件と設計の対応表

| DS-ID | 対応要件ID |
|---|---|
| `DS-MD-SERVER` | `RQ-UI-ITEM-LIST-SCREEN`, `RQ-UI-SYNC-API`, `RQ-UI-ITEMS-API`, `RQ-UI-PRICE-API`, `RQ-UI-STATUS-API`, `RQ-FT-SET-SELLING-PRICE`, `RQ-FT-VALIDATE-SELLING-PRICE` |
| `DS-MD-SYNC-SERVICE` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-SELECT-LISTED-ITEMS`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-FT-RUN-SYNC-ONE-AT-A-TIME`, `RQ-FT-RECORD-SYNC-STATUS` |
| `DS-MD-ITEM-STORE` | `RQ-FT-SET-SELLING-PRICE`, `RQ-FT-KEEP-PRICE-OF-UNLISTED-ITEM`, `RQ-FT-RECORD-SYNC-STATUS`, `RQ-DT-DATA-DIR-STORAGE` |
| `DS-MD-MARUICHI-CLIENT` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| `DS-SC-ITEMS-TABLE` | `RQ-DT-SUPPLIER-ITEM-V2` |
| `DS-SC-PRICES-TABLE` | `RQ-DT-SELLING-PRICE`, `RQ-FT-KEEP-PRICE-OF-UNLISTED-ITEM` |
| `DS-SC-SYNC-STATUS-TABLE` | `RQ-DT-SYNC-STATUS` |
| `DS-SC-DATABASE-FILE` | `RQ-DT-DATA-DIR-STORAGE` |
| `DS-SC-SUPPLIER-ITEM-V2` | `RQ-DT-SUPPLIER-ITEM-V2`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| `DS-IF-ITEM-LIST-SCREEN` | `RQ-UI-ITEM-LIST-SCREEN`, `RQ-FT-RECORD-SYNC-STATUS` |
| `DS-IF-SYNC-API` | `RQ-UI-SYNC-API`, `RQ-NF-SYNC-WITHIN-60S` |
| `DS-IF-ITEMS-API` | `RQ-UI-ITEMS-API` |
| `DS-IF-PRICE-API` | `RQ-UI-PRICE-API`, `RQ-FT-VALIDATE-SELLING-PRICE` |
| `DS-IF-STATUS-API` | `RQ-UI-STATUS-API`, `RQ-FT-RECORD-SYNC-STATUS` |
| `DS-IF-MARUICHI-ISSUE-TOKEN-V2` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| `DS-IF-MARUICHI-LIST-ITEMS-V2` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| `DS-CL-MARUICHI-CLIENT` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| `DS-CL-MARUICHI-API-ERROR` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE` |
| `DS-CL-SYNC-SERVICE` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-RUN-SYNC-ONE-AT-A-TIME` |
| `DS-CL-ITEM-STORE` | `RQ-DT-DATA-DIR-STORAGE`, `RQ-FT-SET-SELLING-PRICE` |
| `DS-CL-API-HANDLER` | `RQ-UI-ITEM-LIST-SCREEN`, `RQ-UI-SYNC-API`, `RQ-UI-ITEMS-API`, `RQ-UI-PRICE-API`, `RQ-UI-STATUS-API`, `RQ-NF-INTERNAL-USERS-NO-LOGIN` |
| `DS-FN-SYNC-SERVICE-RUN-SYNC` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-FT-RUN-SYNC-ONE-AT-A-TIME`, `RQ-FT-RECORD-SYNC-STATUS`, `RQ-NF-SYNC-WITHIN-60S` |
| `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2`, `RQ-DT-SUPPLIER-ITEM-V2`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-NF-SYNC-WITHIN-60S` |
| `DS-FN-SELECT-LISTED-ITEMS` | `RQ-FT-SELECT-LISTED-ITEMS` |
| `DS-FN-ITEM-STORE-INIT-SCHEMA` | `RQ-DT-DATA-DIR-STORAGE` |
| `DS-FN-ITEM-STORE-REPLACE-ITEMS` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-RECORD-SYNC-STATUS` |
| `DS-FN-ITEM-STORE-RECORD-SYNC-FAILURE` | `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-FT-RECORD-SYNC-STATUS` |
| `DS-FN-ITEM-STORE-LIST-ITEMS` | `RQ-UI-ITEMS-API`, `RQ-UI-ITEM-LIST-SCREEN` |
| `DS-FN-ITEM-STORE-SET-PRICE` | `RQ-FT-SET-SELLING-PRICE`, `RQ-FT-VALIDATE-SELLING-PRICE` |
| `DS-FN-ITEM-STORE-GET-STATUS` | `RQ-FT-RECORD-SYNC-STATUS`, `RQ-UI-STATUS-API` |
| `DS-FN-PARSE-PRICE-BODY` | `RQ-FT-VALIDATE-SELLING-PRICE` |
| `DS-FN-MAIN` | `RQ-OP-START-WITH-RUN-SH`, `RQ-NF-CONCURRENT-USERS-10`, `RQ-NF-INTERNAL-USERS-NO-LOGIN` |
| `DS-TS-FIRST-SYNC-AND-LIST-V2-E2E` | `RQ-TS-VERIFY-FIRST-SYNC-AND-LIST`, `RQ-NF-INTERNAL-USERS-NO-LOGIN` |
| `DS-TS-SET-PRICE-E2E` | `RQ-TS-VERIFY-SET-PRICE` |
| `DS-TS-RESYNC-CHANGES-E2E` | `RQ-TS-VERIFY-RESYNC-CHANGES` |
| `DS-TS-SYNC-FAILURE-V2-E2E` | `RQ-TS-VERIFY-SYNC-FAILURE` |
| `DS-TS-SUPPLIER-LIMITS-V2-E2E` | `RQ-TS-VERIFY-SUPPLIER-LIMITS` |
| `DS-TS-CONCURRENT-SYNC-E2E` | `RQ-TS-VERIFY-CONCURRENT-SYNC` |
| `DS-TS-MARUICHI-MOCK-V2` | `RQ-TS-VERIFY-SUPPLIER-LIMITS`, `RQ-TS-VERIFY-SYNC-FAILURE`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| `DS-OP-SETUP-SCRIPT` | `RQ-OP-START-WITH-RUN-SH` |
| `DS-OP-RUN-SCRIPT` | `RQ-OP-START-WITH-RUN-SH` |
| `DS-OP-DB-INIT` | `RQ-DT-DATA-DIR-STORAGE`, `RQ-OP-START-WITH-RUN-SH` |
| `DS-OP-ENV-VARS` | `RQ-OP-START-WITH-RUN-SH`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| `DS-OP-README` | `RQ-OP-START-WITH-RUN-SH` |
| `DS-OP-SUPPLIER-OUTAGE` | `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE` |
| `DS-OP-SERVER-DOWN` | `RQ-OP-START-WITH-RUN-SH`, `RQ-DT-DATA-DIR-STORAGE` |

### 11-1. 除外要件

除外要件は無い。
