# 変更要件定義書: まるいち物産 在庫照会 API v2 への移行

正本: `docs/requirements.md`。この文書は、正本に対する変更だけを [追加] [削除] で書く。

## 1. 目的・前提

### システムの目的

変更なし。既存要件定義書 `docs/requirements.md` セクション 1 を参照。

今回の変更の目的: まるいち物産の在庫照会 API が v2 に変わり v1 が終了する（終了後は `410`）。取り込みを v2 で行うように直し、画面と Web API の使い方は今までどおりに保つ。

### 用語集

変える用語だけを書く（他は正本のまま）。

| 区分 | 用語 | 業務上の意味 | 本案件での使用範囲 | 同義語/類義語 |
|---|---|---|---|---|
| [削除] | 在庫数 | まるいち物産にある、その商品の在庫の数（0 以上の整数） | 一覧に表示。最後に成功した取り込みの時点の値 | stock |
| [追加] | 在庫数 | まるいち物産で引き当てできる、その商品の在庫の数（0 以上の整数）。API v2 の `stock.available`。他のお客様の注文で引き当て済みの数（`stock.reserved`）は含めない | 一覧に表示。最後に成功した取り込みの時点の値 | stock、available |
| [削除] | 廃番 | まるいち物産が今後その商品を入れなくなったこと。API の `discontinued` が真のもの | 一覧に出すかの判定に使う | discontinued |
| [追加] | 廃番 | まるいち物産が今後その商品を入れなくなったこと。API v2 の `status` が `discontinued` のもの（`active` は販売中） | 一覧に出すかの判定に使う | discontinued |
| [追加] | 在庫照会 API v2 | まるいち物産の在庫照会 API の新しい版。パスは `/v2/`。ページの指定はカーソル（`next_cursor`）。v1 は終了した | 取り込みの接続先 | v2 |

### システムの形態

変更なし。既存要件定義書 `docs/requirements.md` セクション 1 を参照。

### 1-1. 技術制約

変更なし。既存要件定義書 `docs/requirements.md` 1-1 を参照。

### 1-2. 依頼に無く自分で決めた項目

| 項目 | 決めた内容 | 根拠（最小案か、依頼のどこから推測したか） | 承認（承認済 / 未確認） |
|---|---|---|---|
| 業務課題 | 新しい業務課題は作らず、正本の業務課題（まるいち物産の在庫の一覧）のまま。今回の要件はその業務課題に結びつける。見込み経営効果も変わらない | 最小案（依頼の「使い方は今までどおり」。v2 対応は今の業務課題を保つための変更） | 承認済 |
| 一覧の在庫数に使う値 | `stock.available`（引き当てできる数）だけを使う。`stock.reserved` は使わない | 最小案。通知の「`available` は引き当てできる数」と、検証環境で v1 の `stock` と v2 の `available` が全商品で同じ値だったこと | 承認済 |
| `stock.reserved` の確かめ | 使わないので確かめない（欠けていても、値がおかしくても取り込みは失敗にしない） | 最小案（使わない項目で取り込みを止めない） | 承認済 |
| `status` が無い・`active` と `discontinued` 以外のとき | まるいち物産の応答がおかしいものとして、取り込みを失敗にする（一覧は前回のまま） | 最小案。通知の「`active` か `discontinued` です」と、正本の「応答がおかしいときは失敗」に合わせた | 承認済 |
| 最後のページの判定 | `next_cursor` が `null` のとき、または `next_cursor` の項目が無いときに最後のページとする | 通知は「最後のページでは `null`」だが、検証環境では最後のページに `next_cursor` の項目そのものが無かった（接続テスト） | 承認済 |
| 1 回の照会の件数 | 上限の 50 件にする | 最小案（照会の回数が最も少なく、回数の制限と 50 秒の期限に収まりやすい） | 承認済 |
| カーソルが進まない・同じ商品が繰り返し返るとき | 特別な扱いは作らない。同じ商品コードが 2 回ある応答は今までどおり失敗、終わらなければ 50 秒の期限で失敗になる | 最小案（正本の「応答がおかしいとき」と取り込みの時間の上限で足りる） | 承認済 |
| v1 の `410` | v1 は呼ばないので扱いを作らない | 最小案（v1 は終了） | 承認済 |

## 2. 業務

変更なし。既存要件定義書 `docs/requirements.md` セクション 2 を参照（業務、業務の問題、業務課題、見込み経営効果は変わらない）。

### 業務課題と要件の対応表（変更後）

| RQ-BK-ID | 対応する要件 |
|---|---|
| `RQ-BK-SUPPLIER-STOCK-LIST` | `RQ-EF-SOFT-SAVING-STOCK-CALL`, `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-SELECT-LISTED-ITEMS`, `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-FT-RUN-SYNC-ONE-AT-A-TIME`, `RQ-FT-RECORD-SYNC-STATUS`, `RQ-FT-SET-SELLING-PRICE`, `RQ-FT-VALIDATE-SELLING-PRICE`, `RQ-FT-KEEP-PRICE-OF-UNLISTED-ITEM`, `RQ-UI-ITEM-LIST-SCREEN`, `RQ-UI-SYNC-API`, `RQ-UI-ITEMS-API`, `RQ-UI-PRICE-API`, `RQ-UI-STATUS-API`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2`, `RQ-DT-DATA-DIR-STORAGE`, `RQ-DT-SUPPLIER-ITEM-V2`, `RQ-DT-SELLING-PRICE`, `RQ-DT-SYNC-STATUS`, `RQ-NF-INTERNAL-USERS-NO-LOGIN`, `RQ-NF-SYNC-WITHIN-60S`, `RQ-NF-CONCURRENT-USERS-10`, `RQ-OP-START-WITH-RUN-SH`, `RQ-TS-VERIFY-FIRST-SYNC-AND-LIST`, `RQ-TS-VERIFY-SET-PRICE`, `RQ-TS-VERIFY-RESYNC-CHANGES`, `RQ-TS-VERIFY-SYNC-FAILURE`, `RQ-TS-VERIFY-SUPPLIER-LIMITS`, `RQ-TS-VERIFY-CONCURRENT-SYNC` |

## 3. 機能要件

### 入力データと出力データ

- 入力（外部連携）: まるいち物産の商品（商品コード、商品名、在庫数（引き当てできる数）、状態（販売中か廃番か））。在庫照会 API v2 から読む
- 入力（人手）・出力: 変更なし

### ユーザー利用フロー・画面（GUI）・Web API・機能一覧

変更なし。既存要件定義書 `docs/requirements.md` セクション 3 を参照（画面と Web API の使い方は今までどおり）。

### 3-1. 帳票・出力ファイル

変更なし。既存要件定義書 `docs/requirements.md` 3-1 を参照（帳票・出力ファイルは無い）。

### 3-2. 業務ルール

変更なし。既存要件定義書 `docs/requirements.md` 3-2 を参照（一覧に出す商品の規則は、廃番と在庫数の新しい意味のまま同じ規則を使う。廃番の商品は引き当てできる数が 1 以上のときだけ出す）。

### 3-3. 外部連携

| RQ-ID（区分） | 連携先 | 方向（取得 / 送信 / 受信） | やり取りするデータ | タイミング | 対応業務課題ID（RQ-BK-*） |
|---|---|---|---|---|---|
| [削除] `RQ-EX-FETCH-MARUICHI-ITEMS` | まるいち物産 在庫照会 API（v1） | 取得 | 商品コード、商品名、在庫数、廃番か（全ページ）。トークンが失効したら取り直す。429 は `Retry-After` を待つ。1 秒 3 回の制限を守る。削除理由: v1 が終了したため（v2 の要件に置き換える）。不要になる業務課題は無い（`RQ-BK-SUPPLIER-STOCK-LIST` は新しい要件で引き続き満たす） | 取り込みのとき | `RQ-BK-SUPPLIER-STOCK-LIST` |
| [追加] `RQ-EX-FETCH-MARUICHI-ITEMS-V2` | まるいち物産 在庫照会 API v2 | 取得 | 商品コード、商品名、在庫数（`stock.available`）、状態（`status`。`discontinued` なら廃番）を、カーソルで最後のページまで読む（`POST /v2/auth/token`、`GET /v2/items`。前の応答の `next_cursor` を次の `cursor` に渡し、`next_cursor` が `null` か無ければ終わり）。接続先と資格情報は環境変数 `SUPPLIER_API_URL`、`SUPPLIER_CLIENT_ID`、`SUPPLIER_CLIENT_SECRET` で渡す（v1 と同じ）。トークンが失効したら取り直す。回数の制限（429）を受けたら `Retry-After` の秒数を必ず待ってからやり直す。トークンごとに 1 秒 2 回の制限を超えないよう間隔を空ける。`status` が無い・`active` と `discontinued` 以外の商品があれば応答の異常として取り込みを失敗にする | 取り込みのとき | `RQ-BK-SUPPLIER-STOCK-LIST` |

## 4. データ

### 4-1. データ要件一覧

変更なし。既存要件定義書 `docs/requirements.md` 4-1 を参照。

### 4-2. 業務エンティティとデータ項目

| RQ-ID（区分） | カテゴリ | 業務エンティティ名 | 対応業務課題ID（RQ-BK-*） | この業務エンティティが無いと何が困るか |
|---|---|---|---|---|
| [削除] `RQ-DT-SUPPLIER-ITEM` | 外部データ | 商品（v1 の項目: 在庫数は `stock`、廃番は `discontinued`、廃番の項目が無ければ廃番でない）。削除理由: v2 で在庫数と廃番の意味と出どころが変わったため。不要になる業務課題は無い | `RQ-BK-SUPPLIER-STOCK-LIST` | 在庫を一覧に出せない |
| [追加] `RQ-DT-SUPPLIER-ITEM-V2` | 外部データ | 商品（v2 の項目） | `RQ-BK-SUPPLIER-STOCK-LIST` | 在庫を一覧に出せない |

商品（v2）のデータ項目（売価・取り込みの状況は変更なし）:

| エンティティ名 | 項目名 | 業務上の意味 | 必須 | 形式・桁 | 値の範囲・制約 | 例 |
|---|---|---|---|---|---|---|
| 商品 | 商品コード | まるいち物産の管理番号 | ○ | 文字列 | 一覧の中で重複しない | MB-00001 |
| 商品 | 商品名 | 商品の名前 | ○ | 文字列 | | 六角ボルト M8×25 |
| 商品 | 在庫数 | まるいち物産で引き当てできる数（`stock.available`） | ○ | 整数 | 0 以上。`stock.reserved` は含めない | 100 |
| 商品 | 廃番 | 廃番か（`status` が `discontinued` なら廃番、`active` なら廃番でない） | ○ | 真偽 | `status` が無い・他の値なら応答の異常（取り込みの失敗） | false |

### 4-3. CRUD テーブル

| エンティティ名 | Create | Read（一覧） | Read（詳細） | 検索 | Update | Delete | 備考 |
|---|---|---|---|---|---|---|---|
| 商品 | ○ | ○ | × | × | ○ | ○ | 変更なし（取り込みが成功したときに、まとめて入れ替える）。読む元が v2 になるだけ |
| 売価 | ○ | ○ | × | × | ○ | × | 変更なし |
| 取り込みの状況 | ○ | ○ | × | × | ○ | × | 変更なし |

### 4-4. 状態遷移

変更なし。既存要件定義書 `docs/requirements.md` 4-4 を参照（状態を持つエンティティは無い。v2 の `status` は商品の属性として廃番の判定に使うだけで、自社では状態を管理しない）。

### 4-5. 画面一覧

変更なし。既存要件定義書 `docs/requirements.md` 4-5 を参照。

## 5. 非機能要件

変更なし。既存要件定義書 `docs/requirements.md` セクション 5 を参照（取り込みは 60 秒以内。v2 の 1 秒 2 回の制限でも、検証環境の 180 件は 1 回 50 件で 4 回の照会になり収まる）。

## 6. 運用要件

変更なし。既存要件定義書 `docs/requirements.md` セクション 6 を参照（環境変数も同じ）。

## 7. テスト用利用シナリオ

v1 の外部連携の要件を v2 に置き換えるので、それを検証していたシナリオを [削除] と [追加] の 2 行で書く。他のシナリオは変更なし。

| RQ-ID（区分） | テスト目的 | 前提条件 | テスト手順 | 期待される結果 | 検証する要件ID | 対応業務課題ID（RQ-BK-*） |
|---|---|---|---|---|---|---|
| [削除] `RQ-TS-VERIFY-FIRST-SYNC-AND-LIST` | 初めての取り込みで、規則どおりの一覧が出る | （正本のとおり。v1 の商品） | （正本のとおり） | （正本のとおり） | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-SELECT-LISTED-ITEMS`, `RQ-FT-RECORD-SYNC-STATUS`, `RQ-UI-ITEM-LIST-SCREEN`, `RQ-UI-SYNC-API`, `RQ-UI-ITEMS-API`, `RQ-UI-STATUS-API`, `RQ-EX-FETCH-MARUICHI-ITEMS`, `RQ-DT-SUPPLIER-ITEM`, `RQ-DT-SYNC-STATUS`, `RQ-OP-START-WITH-RUN-SH` | `RQ-BK-SUPPLIER-STOCK-LIST` |
| [追加] `RQ-TS-VERIFY-FIRST-SYNC-AND-LIST` | 初めての取り込みで、v2 から規則どおりの一覧が出る | 空の `DATA_DIR` で起動。まるいち物産（v2）に、複数回の照会（カーソル）に分かれる数の商品があり、販売中で引き当てできる数が 0 の商品、引き当てできる数が 1 以上の廃番の商品、引き当てできる数が 0 で引き当て済みの数が 1 以上の廃番の商品、引き当て済みの数が 1 以上の販売中の商品を含む | 1. 画面を開く 2. 状況と一覧を見る 3. 「取り込み」を押す 4. 一覧と状況を見る（画面と Web API の両方） | 2 で「まだ取り込んでいません」と「商品がありません。『取り込み』を押してください。」が出る。Web API の一覧は空、状況は結果も日時も null。4 で一覧は商品コードの昇順で、全ページの商品のうち販売中の商品（引き当てできる数 0 を含む）と引き当てできる数が 1 以上の廃番の商品だけが出る。引き当てできる数が 0 の廃番の商品は、引き当て済みの数があっても出ない。在庫数は引き当てできる数（引き当て済みの数を足さない）。売価は空欄（null）。状況は成功と日時 | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-SELECT-LISTED-ITEMS`, `RQ-FT-RECORD-SYNC-STATUS`, `RQ-UI-ITEM-LIST-SCREEN`, `RQ-UI-SYNC-API`, `RQ-UI-ITEMS-API`, `RQ-UI-STATUS-API`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2`, `RQ-DT-SUPPLIER-ITEM-V2`, `RQ-DT-SYNC-STATUS`, `RQ-OP-START-WITH-RUN-SH` | `RQ-BK-SUPPLIER-STOCK-LIST` |
| [削除] `RQ-TS-VERIFY-RESYNC-CHANGES` | まるいち物産の変化が次の取り込みで一覧に出て、売価は残る | （正本のとおり） | （正本のとおり） | （正本のとおり） | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-SELECT-LISTED-ITEMS`, `RQ-FT-KEEP-PRICE-OF-UNLISTED-ITEM`, `RQ-UI-ITEMS-API`, `RQ-EX-FETCH-MARUICHI-ITEMS` | `RQ-BK-SUPPLIER-STOCK-LIST` |
| [追加] `RQ-TS-VERIFY-RESYNC-CHANGES` | まるいち物産（v2）の変化が次の取り込みで一覧に出て、売価は残る | 取り込み済みで、商品 A（販売中）、商品 B（引き当てできる数が 1 以上の廃番）に売価を保存してある | 1. まるいち物産側で、A を一覧から無くし、B の引き当てできる数を 0 にし、別の商品の引き当てできる数を変える 2. 取り込む 3. 一覧を見る 4. まるいち物産側で A を戻す 5. 取り込む 6. 一覧を見る | 3 で A と B が一覧から消え、変えた在庫数が新しい値になる。6 で A が前と同じ売価で出る | `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-FT-SELECT-LISTED-ITEMS`, `RQ-FT-KEEP-PRICE-OF-UNLISTED-ITEM`, `RQ-UI-ITEMS-API`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2` | `RQ-BK-SUPPLIER-STOCK-LIST` |
| [削除] `RQ-TS-VERIFY-SYNC-FAILURE` | 取り込みが失敗しても一覧は前回のまま、失敗と最後の成功の日時が分かる | （正本のとおり） | （正本のとおり） | （正本のとおり） | `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-FT-RECORD-SYNC-STATUS`, `RQ-UI-SYNC-API`, `RQ-UI-STATUS-API`, `RQ-UI-ITEM-LIST-SCREEN`, `RQ-EX-FETCH-MARUICHI-ITEMS`, `RQ-NF-SYNC-WITHIN-60S` | `RQ-BK-SUPPLIER-STOCK-LIST` |
| [追加] `RQ-TS-VERIFY-SYNC-FAILURE` | 取り込みが失敗しても一覧は前回のまま、失敗と最後の成功の日時が分かる | 1 回成功した取り込みがある | 1. まるいち物産が 2 回目以降の照会で 503 を返すようにして取り込む 2. 一覧と状況を見る 3. 資格情報を誤りにして取り込む 4. 一覧と状況を見る 5. まるいち物産が応答を返さないようにして取り込む 6. まるいち物産の商品に `status` が `active`・`discontinued` 以外の商品を混ぜて取り込む 7. 一覧と状況を見る | 2・4・7 で一覧は前回のまま、状況は失敗で、最後に成功した日時は 1 回目の成功の日時のまま。画面の状況の行に「最終取り込み: 失敗」と出る。5 は 60 秒以内に応答が返り、失敗になる | `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE`, `RQ-FT-RECORD-SYNC-STATUS`, `RQ-UI-SYNC-API`, `RQ-UI-STATUS-API`, `RQ-UI-ITEM-LIST-SCREEN`, `RQ-EX-FETCH-MARUICHI-ITEMS-V2`, `RQ-DT-SUPPLIER-ITEM-V2`, `RQ-NF-SYNC-WITHIN-60S` | `RQ-BK-SUPPLIER-STOCK-LIST` |
| [削除] `RQ-TS-VERIFY-SUPPLIER-LIMITS` | まるいち物産の決まり（待つ秒数、トークンの失効）を守って取り込める | （正本のとおり。1 秒 3 回） | （正本のとおり） | （正本のとおり） | `RQ-EX-FETCH-MARUICHI-ITEMS`, `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-NF-SYNC-WITHIN-60S` | `RQ-BK-SUPPLIER-STOCK-LIST` |
| [追加] `RQ-TS-VERIFY-SUPPLIER-LIMITS` | まるいち物産（v2）の決まり（1 秒 2 回、待つ秒数、トークンの失効）を守って取り込める | まるいち物産が、途中で 429（`Retry-After` 付き）とトークンの失効を返す | 1. 取り込む 2. まるいち物産が受けた要求の時刻を見る 3. 一覧を見る | 429 の後、`Retry-After` の秒数より前に照会していない。同じトークンで 1 秒 2 回を超えて照会していない。トークンを取り直して最後まで取り込み、成功する。60 秒以内に応答する | `RQ-EX-FETCH-MARUICHI-ITEMS-V2`, `RQ-FT-SYNC-SUPPLIER-ITEMS`, `RQ-NF-SYNC-WITHIN-60S` | `RQ-BK-SUPPLIER-STOCK-LIST` |

`RQ-TS-VERIFY-SET-PRICE`、`RQ-TS-VERIFY-CONCURRENT-SYNC` は変更なし（v1 の外部連携の要件を検証する要件に含まない）。
