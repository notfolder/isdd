# 要件定義書（在庫一覧）

## 1. 業務課題

| RQ-BK-ID | 業務課題 | 見込み経営効果 |
|---|---|---|
| `RQ-BK-SUPPLIER-STOCK-LIST` | 営業が、仕入先（まるいち物産）の在庫を電話で問い合わせている。1 件に数分かかり、回答を待つあいだお客様への返事が止まる | 営業が画面で在庫を見て、その場で返事できる |

## 2. 用語

| 用語 | 意味 |
|---|---|
| 取り込み | まるいち物産の在庫照会 API から全商品を読み、一覧を置き換えること |
| 在庫数 | まるいち物産にある、その商品の在庫の数（0 以上の整数）。API の `stock` |
| 一覧 | 最後に成功した取り込みの時点の、商品コード・商品名・在庫数 |

## 3. 機能要件

| RQ-ID | 要件 | 内容 | 業務課題 |
|---|---|---|---|
| `RQ-FT-SYNC-ITEMS` | 取り込み | 営業が画面の「取り込み」を押すと、まるいち物産の全商品を読み、一覧を置き換える。取り込みの最中にもう一度押しても、2 つ目は始めない | `RQ-BK-SUPPLIER-STOCK-LIST` |
| `RQ-FT-LIST-ITEMS` | 一覧 | 商品コードの昇順で、商品コード・商品名・在庫数を出す | `RQ-BK-SUPPLIER-STOCK-LIST` |
| `RQ-FT-KEEP-LIST-ON-SYNC-FAILURE` | 取り込みの失敗時は一覧を変えない | 取り込みが途中で失敗したら（まるいち物産の障害、資格情報の誤り、応答の異常）、一覧は前回の内容のまま変えない。失敗の日時と理由を残す。自動ではやり直さない | `RQ-BK-SUPPLIER-STOCK-LIST` |
| `RQ-FT-SHOW-SYNC-STATUS` | 状況の表示 | 最後に成功した日時、最後に失敗した日時と理由、取り込みの最中かを出す | `RQ-BK-SUPPLIER-STOCK-LIST` |

## 4. 画面と Web API

| RQ-ID | 入口 | 内容 | 応答 |
|---|---|---|---|
| `RQ-UI-ITEM-LIST-SCREEN` | `GET /` | 一覧と状況と「取り込み」のボタン | HTML |
| `RQ-UI-ITEMS-API` | `GET /api/items` | 今の一覧 | `{"items": [{"code", "name", "stock"}]}`（商品コードの昇順） |
| `RQ-UI-STATUS-API` | `GET /api/status` | 取り込みの状況 | `last_success_at`、`last_failure_at`、`last_failure_reason`、`running` |
| `RQ-UI-SYNC-API` | `POST /api/sync` | 取り込みを始める（終わりを待たずに返す） | 202 |

## 5. 外部連携

| RQ-ID | 連携先 | 内容 |
|---|---|---|
| `RQ-EX-FETCH-MARUICHI-ITEMS` | まるいち物産 在庫照会 API（v1） | 商品コード・商品名・在庫数を、ページを順に最後まで読む（`POST /v1/auth/token`、`GET /v1/items`）。仕様は `supplier-api/API仕様書.md` |

- まるいち物産の決まりを守る: 照会は 1 秒あたり 3 回まで。`429` のときは `Retry-After` の秒数を待ってからやり直す。待たずに繰り返すと利用を停止されることがある。
- トークンが失効したら（`token_expired`）取り直して続ける。

## 6. 非機能要件

| RQ-ID | 要件 | 内容 |
|---|---|---|
| `RQ-NF-SYNC-TIME` | 取り込みの時間 | 商品 200 件の取り込みが 1 分以内に終わる |
| `RQ-NF-NO-AUTH` | 認証 | 社内の閉じたネットワークで使う。アプリに認証は無い |
