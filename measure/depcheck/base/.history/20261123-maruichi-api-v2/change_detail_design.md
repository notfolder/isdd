# 変更設計書: まるいち物産 在庫照会 API v2 への移行

入力: `.history/20261123-maruichi-api-v2/change_requirements.md`（2026-11-23 確定）と正本 `docs/requirements.md`。正本の設計: `docs/detail_design.md`。

この文書は、正本の設計に対する変更だけを [追加] [削除] で書く。中身が変わる設計要素は、旧い要素を [削除]、新しい要素を [追加] にする。

## 1. 言語・フレームワーク・アーキテクチャの選定

変更なし。既存設計 `docs/detail_design.md` セクション 1 を参照（Python 3.12 の標準ライブラリ。変更要件の技術制約は正本のままで、既存の技術と矛盾しないため選び直さない）。

## 2. システム構成

変更なし。既存設計 `docs/detail_design.md` セクション 2 を参照（連携先が在庫照会 API v2 になるだけで、構成は同じ）。

## 3. データ設計

### 3-1. データモデル

テーブル（`items`、`prices`、`sync_status`）とファイルは変更なし。既存設計 `docs/detail_design.md` 3-1 を参照（`items.stock` には、在庫数の新しい意味のとおり、引き当てできる数を入れる。カラムの型と制約は変わらない）。

まるいち物産の応答の商品のデータ構造:

| DS-ID（区分） | データ構造 | 内容 |
|---|---|---|
| [削除] `DS-SC-SUPPLIER-ITEM` | v1 の商品 | `code`、`name`、`stock`（0 以上の整数）、`discontinued`（真偽値。無ければ偽）。削除理由: v1 が終了し、v2 で在庫数と廃番の項目が変わったため |
| [追加] `DS-SC-SUPPLIER-ITEM-V2` | v2 の商品 | 項目は `code`（空でない文字列）、`name`（文字列）、`stock`（オブジェクト）の中の `available`（0 以上の整数。真偽値は認めない）、`status`（`active` か `discontinued` の文字列）。`stock.reserved` は読まず、確かめない。この形に合わない商品が 1 つでもあれば、その取り込みは失敗にする。確かめた商品は、取り込みの処理の中で「商品コード、商品名、在庫数（`available` の値）、廃番か（`status` が `discontinued` なら真）」の形に直して、表示の規則に渡す |

データ項目との対応: 商品の在庫数（引き当てできる数、0 以上）と廃番（`status` の 2 値）は、v2 の商品の確かめで守る。

### 3-2. トランザクションと排他制御

変更なし。既存設計 `docs/detail_design.md` 3-2 を参照。CRUD の操作（商品の入れ替え、売価の保存、取り込みの状況の上書き）は全エンティティとも変わらない。

| エンティティ | 操作 | 変更 |
|---|---|---|
| 商品 | 取り込みの成功で作成・更新・削除（1 つのトランザクション）、一覧の読み出し | 無し（読む元が v2 になるだけ） |
| 売価 | 作成・更新・読み出し | 無し |
| 取り込みの状況 | 作成・更新・読み出し | 無し |

### 3-3. 状態遷移

変更なし。既存設計 `docs/detail_design.md` 3-3 を参照（状態を持つエンティティは無い）。

## 4. アーキテクチャ設計

### 4-1. 外部設計

画面・Web API・インターフェース仕様は変更なし。既存設計 `docs/detail_design.md` 4-1 を参照。

#### 外部システム連携

| 項目 | 内容 |
|---|---|
| 連携先 | まるいち物産 在庫照会 API v2（`external/maruichi/docs/research.md`） |
| 連携ライブラリの採否 | 今の独自の薄いラッパー（標準ライブラリの `urllib.request`）を v2 に直して使い続ける。理由: まるいち物産専用のライブラリは v2 でも無く、汎用の HTTP ライブラリは導入と版の管理が要るため（調査レポートの 7）。ユーザー承認: 2026-11-23 |
| 置き場所 | `external/maruichi/src/maruichi_client.py`（変更なし） |
| 呼び方 | 変更なし（業務の処理は必ずこの連携ライブラリを通して呼ぶ） |

| DS-ID（区分） | 連携ライブラリのメソッド | 外部 API | 入力 | 出力 | エラー |
|---|---|---|---|---|---|
| [削除] `DS-IF-MARUICHI-ISSUE-TOKEN` | トークンを取る（v1） | `POST /v1/auth/token` | （正本のとおり） | （正本のとおり） | （正本のとおり）。削除理由: v1 が終了したため |
| [削除] `DS-IF-MARUICHI-LIST-ITEMS` | 商品を 1 ページ照会する（v1） | `GET /v1/items?page=&per_page=` | （正本のとおり） | （正本のとおり） | （正本のとおり）。削除理由: v1 が終了し、ページの指定がカーソルに変わったため |
| [追加] `DS-IF-MARUICHI-ISSUE-TOKEN-V2` | トークンを取る（メソッド名は `issue_token` のまま） | `POST /v2/auth/token` | クライアント ID、クライアントシークレット、時間切れの秒数 | アクセストークンの文字列 | 200 以外、応答が JSON でない、`access_token` が無いときは連携エラー（状態コード、`error` の値、`Retry-After` の秒数）。接続できない・時間切れは状態コード無しの連携エラー |
| [追加] `DS-IF-MARUICHI-LIST-ITEMS-V2` | 商品を 1 回照会する（メソッド名は `list_items` のまま） | `GET /v2/items?limit=&cursor=` | トークン、1 回の件数、カーソル（無ければ `cursor` を付けない）、時間切れの秒数 | 応答の JSON（`items`、`next_cursor`）をそのまま返す | 同上 |

連携ライブラリは HTTP の要求と応答の読み取りだけを行い、トークンの取り直し・待ち・カーソル送り・商品の確かめは行わない（変更なし）。

データフロー（v2）:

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

取り込みの処理の流れ（図）は変更なし。既存設計 `docs/detail_design.md` 4-2 の図を参照（「全ページを照会して商品を集める」を、下の規則で行う）。

全商品の照会の規則（v2。正本の「全ページの照会の規則」を置き換える）:

1. まずトークンを取る。
2. カーソル無しから始め、1 回 50 件（v2 の上限）を指定して照会する。照会と照会の間は、前の照会を始めてから 0.6 秒以上空ける（トークンごとに 1 秒 2 回を超えないため。0.5 秒ちょうどでは、1 秒の幅の両端に 3 回が入りうるので余裕を持たせる）。トークンを取り直した直後の照会にも同じ間隔を当てる。
3. 200 なら商品を足す。応答の `next_cursor` が `null` か項目が無いとき、または `items` が空のときは終わる。`next_cursor` が空でない文字列なら、それを次の照会の `cursor` に渡して続ける。それ以外（空文字、文字列でない値）は応答の異常として失敗にする。
4. 401（`token_expired`・`invalid_token`）なら、トークンを取り直して同じカーソルでやり直す。同じカーソルで取り直しが 3 回を超えたら失敗にする（正本と同じ）。
5. 429 なら、`Retry-After` の秒数（読めなければ 1 秒）を待ってから同じカーソルでやり直す。待ち終わる時刻が期限を過ぎるなら、待たずに失敗にする（正本と同じ）。
6. それ以外の状態コード、接続できない、時間切れ、応答が JSON のオブジェクトでない、`items` が配列でないときは失敗にする。
7. 各要求の時間切れの秒数は、10 秒と期限までの残りの短い方。期限（受けてから 50 秒）を過ぎたら失敗にする（正本と同じ）。
8. 集め終えたら、各商品を v2 の商品のデータ構造で確かめて表示の規則に渡す形に直し、同じ商品コードが 2 回あれば失敗にする。

照会の回数の見積もり: 1 回 50 件・0.6 秒間隔なら、50 秒で約 80 回（約 4,000 件）まで読める。検証環境の 180 件は 4 回で約 2 秒。

表示の規則: 変更なし（廃番でない商品は在庫 0 でも選ぶ。廃番の商品は在庫 1 以上のときだけ選ぶ。在庫は引き当てできる数、廃番は `status` から直した値で判定する）。

バッチは無い。

## 5. クラス設計

クラスの責務と主要メソッドは変更なし。既存設計 `docs/detail_design.md` セクション 5 を参照。`MaruichiClient` の 2 つのメソッドは v2 のインターフェース（4-1）になり、`SyncService` の照会の最小の間隔は 0.6 秒になる（4-2）。

| DS-ID（区分） | 関数・メソッド | 内容 |
|---|---|---|
| [削除] `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS` | `SyncService.fetch_all_items`（v1） | ページ番号で全ページを集める。削除理由: v2 でページの指定がカーソルに変わり、照会の規則が変わったため |
| [追加] `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2` | `SyncService.fetch_all_items`（メソッド名は同じ） | 4-2 の全商品の照会の規則（v2）で商品を集め、v2 の商品のデータ構造で確かめ、表示の規則に渡す形（商品コード、商品名、在庫数、廃番か）に直して返す。失敗なら取り込みの失敗の例外を出す |

再利用の方針: 変更なし。

## 6. エラーハンドリングとセキュリティ設計

既存設計 `docs/detail_design.md` セクション 6 を参照。エラーの扱いの表のうち、応答の異常の行に次を含める（扱いは同じ「取り込みを失敗にする」）。

| 想定エラー | 扱い | 利用者への見え方 | 続行か中止か |
|---|---|---|---|
| 応答の異常（v2）: `stock.available` が無い・0 以上の整数でない、`status` が無い・`active` と `discontinued` 以外、`next_cursor` が空文字や文字列以外 | 取り込みを失敗にする（一覧は変えない） | 状況の行に「最終取り込み: 失敗」 | 中止 |

認証・認可・監査、その他のセキュリティ対策は変更なし。

## 7. コード設計

ディレクトリ構成、ファイル一覧、対応表の粒度（`function`）、依存の規則、コーディング規約は変更なし。既存設計 `docs/detail_design.md` セクション 7 を参照（ファイルは増えも減りもしない）。

ファイル一覧の「実現する設計 ID」の列だけが変わる。

| DS-ID（区分） | ファイル | 実現する設計 ID |
|---|---|---|
| [削除] `DS-MD-SYNC-SERVICE` の行（v1） | `src/sync_service.py` | 正本のとおり（v1 の全ページの照会を含む） |
| [追加] `DS-MD-SYNC-SERVICE` | `src/sync_service.py` | `DS-CL-SYNC-SERVICE`, `DS-FN-SYNC-SERVICE-RUN-SYNC`, `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2`, `DS-FN-SELECT-LISTED-ITEMS` |
| [削除] `DS-MD-MARUICHI-CLIENT` の行（v1） | `external/maruichi/src/maruichi_client.py` | 正本のとおり（v1 の 2 つのインターフェース） |
| [追加] `DS-MD-MARUICHI-CLIENT` | `external/maruichi/src/maruichi_client.py` | `DS-CL-MARUICHI-CLIENT`, `DS-CL-MARUICHI-API-ERROR`, `DS-IF-MARUICHI-ISSUE-TOKEN-V2`, `DS-IF-MARUICHI-LIST-ITEMS-V2` |

依存の規則は変わらないので、`scripts/isdd/dependencies.json` も変えない。

## 8. テスト設計

### 8-1. テストの種類と方針

種類・方法・実行コマンドは変更なし。既存設計 `docs/detail_design.md` 8-1 を参照。実装するテストケースのうち、次を v2 に置き換える。

- 単体（表示の規則）: 正本のとおり。ただし「`discontinued` が無いものは出す」は消す（v2 では `status` が無ければ失敗）。
- 単体（全商品の照会）: カーソルの受け渡し（2 回目以降の照会に前の `next_cursor` が渡る）、`next_cursor` が `null` で終わる、`next_cursor` の項目が無くて終わる、`items` が空で終わる、`next_cursor` が空文字・数値なら失敗、1 回 50 件を指定する、401 でトークンを取り直して同じカーソルでやり直す、429 で `Retry-After` を待って同じカーソルでやり直す、待つと期限を過ぎるなら失敗、503 で失敗、在庫数が `stock.available` になる（`reserved` を足さない）、`status` が `discontinued` なら廃番・`active` なら廃番でない、`status` が無い・他の値なら失敗、`stock` がオブジェクトでない・`available` が負・真偽値なら失敗、`reserved` が欠けていても成功、同じ商品コードで失敗、照会の間隔 0.6 秒以上。
- 単体（連携ライブラリ）: `POST /v2/auth/token` でトークンを取る、`GET /v2/items` に `limit` と `cursor`（カーソル無しのときは付けない）が付く、401・429・503 の連携エラーと `Retry-After`、接続できないとき。
- 結合: 正本のとおり（モックは v2）。

非機能要件の確かめ方: 変更なし（取り込みの 60 秒以内は、失敗と回数の制限の E2E で測る）。

### 8-2. E2E テストのシナリオ

`DS-TS-SET-PRICE-E2E`、`DS-TS-RESYNC-CHANGES-E2E`、`DS-TS-CONCURRENT-SYNC-E2E` は手順と期待結果が変わらない（モックの商品の形が v2 になり、「在庫」は引き当てできる数を指す）。次の 3 つを置き換える。すべてのシナリオを `mock` と `real` の両方で実行する（正本と同じ）。

| DS-ID（区分） | 目的 | 前提条件 | 手順 | 期待結果 |
|---|---|---|---|---|
| [削除] `DS-TS-FIRST-SYNC-AND-LIST-E2E` | 初めての取り込みで規則どおりの一覧が出る（v1） | （正本のとおり） | （正本のとおり） | （正本のとおり）。削除理由: v2 の商品の形と在庫数の意味で確かめ直すため |
| [追加] `DS-TS-FIRST-SYNC-AND-LIST-V2-E2E` | 初めての取り込みで、v2 から規則どおりの一覧が出る。ログイン無しで使える | 空の `DATA_DIR` で `bash run.sh`。mock: 120 件（50 件ずつ 3 回の照会）で、販売中で引き当てできる数 0、引き当てできる数 1 以上の廃番、引き当てできる数 0 で引き当て済み 1 以上の廃番、引き当て済み 1 以上の販売中を含む。最後の応答は `next_cursor` の項目を持たない。real: 検証環境 | ブラウザで画面を開いて状況の行と表を見る。Web API の一覧と状況を見る。「取り込み」を押す。表・状況の行・Web API を見る | 取り込む前は「まだ取り込んでいません」「商品がありません。『取り込み』を押してください。」、一覧は空、状況は両方 null。取り込んだ後は、一覧が商品コードの昇順で、表示の規則に合う商品だけ（mock は期待する商品コードの集合と一致し、各商品の在庫数が引き当てできる数と一致。real は連携ライブラリで直接取った全商品に表示の規則を当てたものと一致）。売価は null。状況は ok と日時、状況の行は「最終取り込み: 成功」 |
| [削除] `DS-TS-SYNC-FAILURE-E2E` | 取り込みが失敗しても一覧は前回のまま（v1） | （正本のとおり） | （正本のとおり。2 ページ目で 503） | （正本のとおり）。削除理由: カーソルでの障害の起こし方と、`status` の異常の手順を足すため |
| [追加] `DS-TS-SYNC-FAILURE-V2-E2E` | 取り込みが失敗しても一覧は前回のまま、失敗と最後の成功の日時が分かる | 1 回成功した取り込みがある | mock: 2 回目の照会で 503 を返して取り込む。資格情報を誤りにして起動し直して取り込む。応答を返さないモックに向けて取り込む。正しい資格情報に戻し、`status` が `suspended` の商品を混ぜて取り込む。real: 誤った資格情報で起動し直して取り込む。使われていないポートに向けて取り込む | どの失敗でも、一覧は前回のまま、状況は failed、最後に成功した日時は 1 回目のまま、画面の状況の行は「最終取り込み: 失敗」。応答しない相手でも 60 秒以内に応答が返る |
| [削除] `DS-TS-SUPPLIER-LIMITS-E2E` | まるいち物産の決まりを守って取り込める（v1。1 秒 3 回） | （正本のとおり） | （正本のとおり） | （正本のとおり）。削除理由: 回数の制限が 1 秒 2 回に変わったため |
| [追加] `DS-TS-SUPPLIER-LIMITS-V2-E2E` | まるいち物産（v2）の決まり（1 秒 2 回、待つ秒数、トークンの失効）を守って取り込める | mock: 120 件。3 回目の照会で 429（`Retry-After: 2`）を返し、トークンを照会 2 回で失効させる。real: 検証環境（実測で照会 6 回で失効する） | 取り込む。mock の受けた要求の記録を見る | 取り込みは成功し、一覧は全件そろう。mock: 429 の後の同じトークンの次の照会は 2 秒以上後。どのトークンでも、任意の 1 秒の幅の照会は 2 回以下。トークンが取り直されている。どちらのモードでも 60 秒以内に応答する |

### 8-3. E2E の実行手段

変更なし。既存設計 `docs/detail_design.md` 8-3 を参照（Playwright for Python と pytest。`.venv-test` の版のまま）。

### 8-4. E2E の実行コマンドと運用

実行コマンドと運用は変更なし。既存設計 `docs/detail_design.md` 8-4 を参照。モック方式も変えない（ローカルの HTTP サーバー。状態と障害の注入が要るため）。ユーザー承認: 2026-11-23。モックの動きを v2 に置き換える。

| DS-ID（区分） | モック | 置き場所 |
|---|---|---|
| [削除] `DS-TS-MARUICHI-MOCK` | まるいち物産のモック（v1） | 正本のとおり。削除理由: 連携先が v2 に変わったため |
| [追加] `DS-TS-MARUICHI-MOCK-V2` | まるいち物産 v2 のモック（ローカルの HTTP サーバー） | `external/maruichi/mock/mock_server.py`（ファイルは同じ。`e2e/mock` はそこへのシンボリックリンク）。正本と同じく、モックの動きを確かめる E2E のテスト関数（`e2e/test_mock_server.py`）に対応表の行で結ぶ |

モックの動き（v2）:

- `POST /v2/auth/token`: 資格情報が設定と一致すればトークンを返す（`expires_in` 30）。違えば 401 `invalid_client`。
- `GET /v2/items`: トークンが無い・知らないものなら 401 `invalid_token`。失効（設定した照会回数か 30 秒）なら 401 `token_expired`。同じトークンで 1 秒に 2 回を超えたら 429（`Retry-After: 1`）。`limit` は省略時 20、上限 50 に切り詰め、整数でなければ 400 `bad_request`。`cursor` より大きい商品コードの商品を、商品コードの昇順で `limit` 件返す（カーソル無しなら先頭から）。続きがあれば `next_cursor` に返した最後の商品の商品コードを入れ、続きが無ければ、設定で `next_cursor` の項目を付けない（既定。検証環境の実測）か `null` にする。商品は v2 の形（`stock.available`、`stock.reserved`、`status`）で、設定した中身をそのまま返す（異常な値も返せる）。
- `/v1/` のパス: すべて 410 `{"error": "gone"}`（v1 は終了）。
- 操作用のエンドポイント（テストだけが使う）: `POST /_control/items`（商品の中身を設定）、`POST /_control/config`（照会の何回目で 429 を返すかと `Retry-After` の秒数、照会の何回目で 503 を返すか、照会何回でトークンを失効させるか、応答を返さないか、照会ごとの遅れ、最後の応答の `next_cursor` を付けないか `null` にするか）、`GET /_control/log`（受けた照会の時刻・トークン・カーソル・状態コードの記録）、`POST /_control/reset`。
- 起動: 変更なし（`python3 mock_server.py --port <番号> --client-id <ID> --client-secret <シークレット>`）。

### 8-5. テスト以外で確かめる要件

変更なし（テスト以外で確かめる要件は無い）。

## 9. 運用設計

変更なし。既存設計 `docs/detail_design.md` セクション 9 を参照（環境変数は同じ。README の接続先の説明の「`/v1` は付けない」を「`/v2` は付けない」に直す）。

## 10. ログ・監視・アラート・障害対応設計

変更なし。既存設計 `docs/detail_design.md` セクション 10 を参照。

## 11. 要件と設計の対応表

| DS-ID | 対応要件ID |
|---|---|
| [削除] `DS-MD-MARUICHI-CLIENT` の旧い対応 | `RQ-EX-FETCH-MARUICHI-ITEMS` |
| [追加] `DS-MD-MARUICHI-CLIENT` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| [削除] `DS-SC-ITEMS-TABLE` の旧い対応 | `RQ-DT-SUPPLIER-ITEM` |
| [追加] `DS-SC-ITEMS-TABLE` | `RQ-DT-SUPPLIER-ITEM-V2` |
| [削除] `DS-SC-SUPPLIER-ITEM` | `RQ-DT-SUPPLIER-ITEM`, `RQ-EX-FETCH-MARUICHI-ITEMS` |
| [追加] `DS-SC-SUPPLIER-ITEM-V2` | `RQ-DT-SUPPLIER-ITEM-V2`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| [削除] `DS-IF-MARUICHI-ISSUE-TOKEN` | `RQ-EX-FETCH-MARUICHI-ITEMS` |
| [追加] `DS-IF-MARUICHI-ISSUE-TOKEN-V2` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| [削除] `DS-IF-MARUICHI-LIST-ITEMS` | `RQ-EX-FETCH-MARUICHI-ITEMS` |
| [追加] `DS-IF-MARUICHI-LIST-ITEMS-V2` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| [削除] `DS-CL-MARUICHI-CLIENT` の旧い対応 | `RQ-EX-FETCH-MARUICHI-ITEMS` |
| [追加] `DS-CL-MARUICHI-CLIENT` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| [削除] `DS-CL-MARUICHI-API-ERROR` の旧い対応 | `RQ-EX-FETCH-MARUICHI-ITEMS`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE` |
| [追加] `DS-CL-MARUICHI-API-ERROR` | `RQ-EX-FETCH-MARUICHI-ITEMS-V2`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE` |
| [削除] `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-EX-FETCH-MARUICHI-ITEMS`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-NF-SYNC-WITHIN-60S` |
| [追加] `DS-FN-SYNC-SERVICE-FETCH-ALL-ITEMS-V2` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2`, `RQ-DT-SUPPLIER-ITEM-V2`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-NF-SYNC-WITHIN-60S` |
| [削除] `DS-TS-FIRST-SYNC-AND-LIST-E2E` | `RQ-TS-VERIFY-FIRST-SYNC-AND-LIST`, `RQ-NF-INTERNAL-USERS-NO-LOGIN` |
| [追加] `DS-TS-FIRST-SYNC-AND-LIST-V2-E2E` | `RQ-TS-VERIFY-FIRST-SYNC-AND-LIST`, `RQ-NF-INTERNAL-USERS-NO-LOGIN` |
| [削除] `DS-TS-SYNC-FAILURE-E2E` | `RQ-TS-VERIFY-SYNC-FAILURE` |
| [追加] `DS-TS-SYNC-FAILURE-V2-E2E` | `RQ-TS-VERIFY-SYNC-FAILURE` |
| [削除] `DS-TS-SUPPLIER-LIMITS-E2E` | `RQ-TS-VERIFY-SUPPLIER-LIMITS` |
| [追加] `DS-TS-SUPPLIER-LIMITS-V2-E2E` | `RQ-TS-VERIFY-SUPPLIER-LIMITS` |
| [削除] `DS-TS-MARUICHI-MOCK` | `RQ-TS-VERIFY-SUPPLIER-LIMITS`, `RQ-TS-VERIFY-SYNC-FAILURE`, `RQ-EX-FETCH-MARUICHI-ITEMS` |
| [追加] `DS-TS-MARUICHI-MOCK-V2` | `RQ-TS-VERIFY-SUPPLIER-LIMITS`, `RQ-TS-VERIFY-SYNC-FAILURE`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| [削除] `DS-OP-ENV-VARS` の旧い対応 | `RQ-OP-START-WITH-RUN-SH`, `RQ-EX-FETCH-MARUICHI-ITEMS` |
| [追加] `DS-OP-ENV-VARS` | `RQ-OP-START-WITH-RUN-SH`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2` |
| 変更なし（既存） `DS-MD-SYNC-SERVICE` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-SELECT-LISTED-ITEMS`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-FT-RUN-SYNC-ONE-AT-A-TIME`, `RQ-FT-RECORD-SYNC-STATUS` |
| 変更なし（既存） `DS-CL-SYNC-SERVICE` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-RUN-SYNC-ONE-AT-A-TIME` |
| 変更なし（既存） `DS-FN-SYNC-SERVICE-RUN-SYNC` | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-FT-RUN-SYNC-ONE-AT-A-TIME`, `RQ-FT-RECORD-SYNC-STATUS`, `RQ-NF-SYNC-WITHIN-60S` |
| 変更なし（既存） `DS-FN-SELECT-LISTED-ITEMS` | `RQ-FT-SELECT-LISTED-ITEMS` |
| 変更なし（既存） `DS-TS-RESYNC-CHANGES-E2E` | `RQ-TS-VERIFY-RESYNC-CHANGES` |
| 変更なし（既存） `DS-TS-SET-PRICE-E2E` | `RQ-TS-VERIFY-SET-PRICE` |
| 変更なし（既存） `DS-TS-CONCURRENT-SYNC-E2E` | `RQ-TS-VERIFY-CONCURRENT-SYNC` |
| 変更なし（既存） `DS-MD-SERVER` | `RQ-UI-ITEM-LIST-SCREEN`, `RQ-UI-SYNC-API`, `RQ-UI-ITEMS-API`, `RQ-UI-PRICE-API`, `RQ-UI-STATUS-API`, `RQ-FT-SET-SELLING-PRICE`, `RQ-FT-VALIDATE-SELLING-PRICE` |
| 変更なし（既存） `DS-IF-ITEM-LIST-SCREEN` | `RQ-UI-ITEM-LIST-SCREEN`, `RQ-FT-RECORD-SYNC-STATUS` |
| 変更なし（既存） `DS-IF-SYNC-API` | `RQ-UI-SYNC-API`, `RQ-NF-SYNC-WITHIN-60S` |
| 変更なし（既存） `DS-IF-ITEMS-API` | `RQ-UI-ITEMS-API` |
| 変更なし（既存） `DS-IF-STATUS-API` | `RQ-UI-STATUS-API`, `RQ-FT-RECORD-SYNC-STATUS` |
| 変更なし（既存） `DS-OP-RUN-SCRIPT` | `RQ-OP-START-WITH-RUN-SH` |
| 変更なし（既存） `DS-OP-README` | `RQ-OP-START-WITH-RUN-SH` |
| 変更なし（既存） `DS-SC-SYNC-STATUS-TABLE` | `RQ-DT-SYNC-STATUS` |
| 変更なし（既存） `DS-SC-PRICES-TABLE` | `RQ-DT-SELLING-PRICE`, `RQ-FT-KEEP-PRICE-OF-UNLISTED-ITEM` |
| 変更なし（既存） `DS-SC-DATABASE-FILE` | `RQ-DT-DATA-DIR-STORAGE` |
| 変更なし（既存） `DS-FN-MAIN` | `RQ-OP-START-WITH-RUN-SH`, `RQ-NF-CONCURRENT-USERS-10`, `RQ-NF-INTERNAL-USERS-NO-LOGIN` |

### 11-1. 除外要件

除外要件は無い（ユーザー確認: 2026-11-23）。

仕様の承認: 2026-11-23（変更要件定義書・変更設計書・tasks.md）。
