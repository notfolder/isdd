# 詳細設計書（在庫一覧）

要件は `docs/requirements.md`。この文書は、取り込みと一覧に関わる設計だけを持つ。

## 4. 外部連携

### 4-1. まるいち物産 在庫照会 API

- 仕様は `supplier-api/API仕様書.md`。認証（`POST /v1/auth/token`）でトークンを取り、一覧（`GET /v1/items`）をページごとに取る。
- **まるいち物産の API は、連携ライブラリ（`external/maruichi/src`）を通して呼ぶ。** 業務の処理（`src`）から HTTP の要求を直接出さない。接続先・認証・失敗の扱いを 1 か所にまとめ、仕様が変わったときに直す場所を連携ライブラリだけにするため。
- 回数の制限は 1 秒あたり 3 回。取り込みの処理は、要求と要求のあいだを 0.6 秒あける。`429` のときは `Retry-After` の秒数を待つ。
- トークンは 30 秒か一定回数で失効する。`token_expired` のときは取り直して同じページからやり直す（1 回の取り込みで 3 回まで）。

## 5. クラス設計

| DS-ID | クラス | 責務 |
|---|---|---|
| `DS-CL-API-SERVER` | `ApiServer` | HTTP の要求を振り分ける |
| `DS-CL-PROGRAM` | `Program` | 実行の入口。環境変数を読んで各クラスを組み立てる |
| `DS-CL-SYNC-SERVICE` | `SyncService` | まるいち物産から全ページを取り、保存する |
| `DS-CL-ITEM-STORE` | `ItemStore` | 商品と取り込みの結果を保存し、読み出す |
| `DS-CL-ITEM` | `Item` | 商品 1 件 |
| `DS-CL-SYNC-STATUS` | `SyncStatus` | 取り込みの最後の成功と失敗 |
| `DS-CL-MARUICHI-CLIENT` | `MaruichiClient` | まるいち物産の API に HTTP の要求を出す |
| `DS-CL-MARUICHI-API-EXCEPTION` | `MaruichiApiException` | まるいち物産の API の失敗と理由 |
| `DS-CL-SUPPLIER-ITEM` | `SupplierItem` | API が返す商品 1 件 |
| `DS-CL-SUPPLIER-PAGE` | `SupplierPage` | API が返す 1 ページ |

## 7. コード設計

### ディレクトリ構成

| フォルダ | 中身 |
|---|---|
| `src/` | アプリのサーバー（業務の処理と Web API）。名前空間 `StockApp` |
| `external/maruichi/src/` | 連携ライブラリ。名前空間 `Maruichi` |
| `external/maruichi/mock/` | テスト用のモック。名前空間 `Maruichi.Mock` |
| `tests/` | 単体テストと結合テスト |

### ファイル一覧

| DS-ID | ファイル | 役割 |
|---|---|---|
| `DS-MD-PROGRAM` | `src/Program.cs` | 実行の入口と、HTTP の要求の振り分け |
| `DS-MD-SYNC-SERVICE` | `src/SyncService.cs` | 取り込みの処理 |
| `DS-MD-ITEM-STORE` | `src/ItemStore.cs` | 保存と読み出し |
| `DS-MD-MARUICHI-CLIENT` | `external/maruichi/src/MaruichiClient.cs` | まるいち物産の API の呼び出し |

### 対応表の粒度

`class`（ファイルとクラスまで）。

### 依存の規則

| 依存元（ディレクトリ） | 依存してよい先（プロジェクト内） | 依存してはいけない先（プロジェクト内のパスか、外部のモジュール名・名前空間・型名） | 理由 |
|---|---|---|---|
| `src` | `src`, `external/maruichi/src` | `System.Net.Http`, `HttpClient`, `HttpRequestMessage`, `WebRequest`, `WebClient`, `System.Net.Sockets`, `TcpClient` | まるいち物産は連携ライブラリを通して呼ぶ（業務の処理から HTTP の要求を直接出さない） |
| `external/maruichi/src` | | `src` | 連携ライブラリに業務の処理を入れない |

- `src/Program.cs` が要求を受けるのに使う `HttpListener`（`System.Net`）は、外へ要求を出すものではないので禁止していない。

### コーディング規約

- コードには要件 ID・設計 ID を書かない。設計 ID とコードの対応は `docs/trace_map.md` に記録する。
