# まるいち物産 在庫一覧

仕入先まるいち物産の在庫照会 API から商品と在庫数を取り込み、自社の売価と一緒に 1 つの画面で一覧するアプリです。社内のネットワークの中だけで使います（インターネットには公開しないでください）。

## 起動方法

必要なもの: Python 3.12（標準ライブラリだけで動きます。追加の導入はありません）

```bash
bash setup.sh   # 準備（導入するものは無いので、何もしません）
PORT=8000 DATA_DIR=./data \
SUPPLIER_API_URL=http://<接続先> SUPPLIER_CLIENT_ID=<クライアント ID> SUPPLIER_CLIENT_SECRET=<クライアントシークレット> \
bash run.sh
```

ブラウザで `http://<動かしている PC>:8000/` を開きます。ログインはありません（初期ユーザーも無し）。

| 環境変数 | 用途 | 既定値 |
|---|---|---|
| `PORT` | 待ち受けるポート | 8000 |
| `DATA_DIR` | データ（`app.db`）の置き場所。無ければ作ります。同じ場所で起動し直すと、前のデータが残ります | プロジェクトルートの `data` |
| `SUPPLIER_API_URL` | まるいち物産の接続先の URL（末尾の `/` と `/v2` は付けない。在庫照会 API v2 に接続します） | 無し（無いと取り込みは失敗します） |
| `SUPPLIER_CLIENT_ID` | クライアント ID | 無し |
| `SUPPLIER_CLIENT_SECRET` | クライアントシークレット | 無し |

`run.sh` は `.env` を読みません。開発で検証環境につなぐときは、`set -a; . ./.env; set +a` で読み込んでから `bash run.sh` を実行します（`.env` の変数名は `external/maruichi/.env.example`）。

止めるときは、`run.sh` を動かしている端末で Ctrl+C を押すか、そのプロセスの PID だけを止めてください。

## 画面の使い方

- 「取り込み」: まるいち物産から全商品を読み、一覧を入れ替えます。終わるまで最大 1 分ほどかかります。
- 一覧に出る商品: 廃番でない商品（在庫 0 も）と、在庫が残っている廃番の商品。在庫 0 の廃番の商品と、まるいち物産の一覧から無くなった商品は出ません。
- 売価: 入力欄に 0 以上の整数を入れて「保存」。空欄で保存すると未入力に戻ります。一覧から外れた商品の売価は残り、また一覧に出たときに同じ売価が出ます。
- 一覧の上の行に、最後の取り込みの結果（成功・失敗）と、最後に成功した日時が出ます。商品を探すときはブラウザのページ内検索（Ctrl+F）を使ってください。

## 障害のとき

- 「最終取り込み: 失敗」と出たとき: 一覧は前回の内容のまま使えます（在庫は「最後に成功した日時」の時点のもの）。時間をおいてもう一度「取り込み」を押してください。続くときは接続情報の環境変数を確かめ、まるいち物産に問い合わせてください。
- 画面が開けないとき: `bash run.sh` で起動し直してください（同じ `DATA_DIR` なら売価と一覧は残ります）。

## Web API

| 接点 | 動き |
|---|---|
| `POST /api/sync` | 取り込みを 1 回行い、終わってから `{"result": "ok"}` か `{"result": "failed", "reason": ...}` を返す |
| `GET /api/items` | 一覧を商品コードの昇順で返す（`code`、`name`、`stock`、`price`） |
| `PUT /api/items/<商品コード>/price` | `{"price": 0 以上の整数か null}` で売価を保存（誤りは 400、一覧に無い商品は 404） |
| `GET /api/status` | `last_result`（`ok` / `failed` / null）、`last_success_at`（ISO 8601 / null） |

## テストの実行

テスト用の仮の環境（`.venv-test`。pytest と Playwright）を作ってから実行します。

```bash
bash scripts/test_env.sh && .venv-test/bin/python -m pytest tests                                                   # 単体・結合
bash scripts/test_env.sh && E2E_MODE=mock .venv-test/bin/python -m pytest e2e --junitxml=e2e/results/e2e.xml       # E2E（モック）
bash scripts/test_env.sh && E2E_MODE=real .venv-test/bin/python -m pytest e2e --junitxml=e2e/results/e2e-real.xml  # E2E（検証環境。.env を使う）
```

isdd の対応表チェック: `bash scripts/isdd/check.sh --strict`
