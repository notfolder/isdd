# 対応表（docs/trace_map.md）のルール

設計 ID（`DS-*`）とソースコードの対応は、コードにコメントを書かず、対応表 `docs/trace_map.md` で管理する。
要件 ID（`RQ-*`）との対応は設計書の「要件と設計の対応表」の章で持つため、対応表には書かない。

---

## 書式

Markdown の表で、列は「DS-ID」「修飾名」「備考」の 3 列に固定する。

| DS-ID | 修飾名 | 備考 |
|---|---|---|
| `DS-MD-HELLO-MODULE` | `src/hello.py` | モジュール |
| `DS-CL-HELLO-WORLD-PRINTER` | `src/hello.py::HelloWorldPrinter` | クラス |
| `DS-FN-GET-HELLO-MESSAGE` | `src/hello.py::HelloWorldPrinter.get_hello_message` | メソッド |
| `DS-FN-PRINT-HELLO-WORLD` | `src/hello.py::HelloWorldPrinter.print_hello_world` | メソッド |

- 1 行に 1 対応。同じ DS-ID が複数行に現れてよい（1 つの設計要素を複数の関数で実現する場合）。
- 同じ修飾名が複数行に現れてよい（1 つの関数が複数の設計要素を実現する場合）。
- 備考は自由記述。空でもよい。

## 修飾名の文法

| 形 | 対象 | 例 |
|---|---|---|
| `<ファイルパス>` | モジュール（ファイル）単位。`DS-MD-*` にだけ使う | `src/app/order.py` |
| `<ファイルパス>::<名前>` | トップレベルのクラスまたは関数 | `src/app/order.py::OrderService` |
| `<ファイルパス>::<クラス名>.<名前>` | メソッド | `src/app/order.py::OrderService.create_order` |

- ファイルパスはプロジェクトルートからの相対パスで、区切りは `/`。
- `DS-MD-*` の行はファイルパスだけを書く。`DS-MD-*` 以外の行は `::` を含める。

## 載せる粒度

- ソースファイル（`DS-MD-*`）、クラス（`DS-CL-*`）、公開関数とメソッド（`DS-FN-*`。API の入口なら `DS-IF-*`、バッチの入口なら `DS-BT-*` でもよい）。ソースファイルはチェッカーが走査するプログラム言語のファイルだけで、起動スクリプト・HTML テンプレート・CSS・設定ファイルは対応表に載せない（設計書 7 章の規則）。
- 粒度は設計書第 7 章で決め、`isdd-setup` の `--granularity` で `check.sh` に渡す。
  - `function`（既定）: ファイル・クラス・公開関数・メソッドのすべてを載せる。
  - `class`: ファイルとクラスを載せる。公開関数とメソッドは、設計書に `DS-FN-*` があるものだけ載せる（設計書にある `DS-FN` は粒度にかかわらず対応表に要る）。クラスかファイルが登録済みなら、載せていない公開関数は未登録の警告にならない。
- E2E シナリオ（`DS-TS-*`）は、テストディレクトリ（`e2e`）のテスト関数に結ぶ。修飾名は `e2e/test_order.py::test_cancel_order` の形（テストファイルそのものでもよい）。テストファイルを指せるのは `DS-TS` の行だけで、`DS-TS` の行はテスト以外を指せない。モック（`external/[システム名]/mock/`）の `DS-TS` は載せない。
- 設計書第 7 章の「実現する設計 ID」列に書いた設計 ID（`DS-IF`・`DS-BT`・`DS-EV`、データクラスの `DS-SC` など）は、そのファイルのクラスや関数として載せる。チェッカーは、この列の ID が対応表に無ければ警告する。
- 次の設計 ID は、第 7 章の「実現する設計 ID」に書いていなければ、対応表に載せなくてよい（チェッカーも未登録の警告を出さない）。
  - `DS-SC-*`（データモデル）: DB のテーブル定義やファイル形式は修飾名で表せないため。データクラスとして実装した場合は、第 7 章に書いて載せる
  - `DS-OP-*`（運用）: compose ファイル、設定ファイル、運用手順などはソースコードではないため
  - `DS-EV-*`（イベント）: イベントを処理するクラスや関数を `DS-CL-*`・`DS-FN-*` で載せる
- アンダースコア始まりの内部関数と、`__init__` などのダンダーメソッドは載せない。
- テストファイル（`test_*.py`、`*_test.py`、`*.spec.ts`、`*.test.ts`、`*_test.go`、`*Test.java`、`*Tests.cs` など）とテストディレクトリの中のファイルは、`DS-TS` の行でだけ載せる。

## チェッカー

`trace_map_checker.py` が、詳細設計書・対応表・コードの 3 者を突き合わせる。

```bash
python3 scripts/isdd/trace_map_checker.py docs/detail_design.md docs/trace_map.md src [--strict] [--active-change docs/active_change] [--tests e2e] [--granularity function|class]
```

`scripts/isdd/check.sh` は `--active-change docs/active_change`、`--tests`（E2E のディレクトリ）、`--granularity`（第 7 章の粒度）を付けて呼び、続けて依存チェック（下の「依存の規則」）と受け入れ判定（下の「受け入れ判定」）も実行する。

### 進行中の変更（変更フロー）

- `isdd-spec` は変更フローで正本を書き換えず、変更のディレクトリ（`.history/[YYYYMMDD]-[タスク名]/`）を `docs/active_change` の 1 行目に書く。
- `docs/active_change` があれば、チェッカーはそのディレクトリの `change_detail_design.md` を正本の詳細設計書に重ねて判定する。有効な設計 ID は「正本 ＋ 変更設計書の ID − 変更設計書で削除する ID」。削除する ID は「[削除] の行にだけ現れる ID」で、要件との対応だけを差し替える要素（第 11 章で同じ ID を [削除] と [追加] の 2 行に書くもの）や、「変更なし（既存）」の行にもある ID は削除とみなさない。[追加] と [削除] が同じ行にあると判定できないので警告になる（行を分ける）。出力の冒頭に「進行中の変更」の行が出る。
- 実装後に `isdd-build` の実装後レビューが変更を正本へ反映し、`docs/active_change` を消す。以後は正本だけで判定する。

| 区分 | 内容 | 扱い |
|---|---|---|
| エラー | 対応表の DS-ID が設計書に無い。対応表の修飾名がコードに無い（改名・削除の見落とし）。`DS-MD-*` と修飾名の形が合わない。テストファイルを `DS-TS` 以外の行が指している | 終了コード 1。pre-commit で止まる |
| 警告 | コードのファイル・クラス・公開関数が対応表に無い（粒度 `class` では公開関数を緩める）。設計書の `DS-MD-*` `DS-CL-*` `DS-FN-*` と、第 7 章の「実現する設計 ID」が対応表に無い（未実装の可能性）。テストディレクトリがあるのに 8-2 の `DS-TS-*` が対応表に無い（テストが無い可能性）。進行中の変更で [削除] にした DS-ID が対応表に残っている | 既定では終了コード 0。`--strict` で終了コード 1 |
| 確認対象外 | 記号を抽出しない言語のファイルを指す `::名前` の行で、名前がファイルの中にあるもの（無ければエラー） | 件数を表示するだけ。終了コードに影響しない |

### 言語ごとの確認の深さ

| 言語 | 確認できること | 方法 |
|---|---|---|
| Python | ファイル、クラス、関数、メソッド | 構文木（ast）で抽出する |
| C#、Java、Kotlin、Swift、TypeScript / JavaScript、Go、Rust、PHP、C / C++、Dart、Scala | ファイル、クラス、関数、メソッド | コメントと文字列を除き、波かっこの入れ子を数えて抽出する。マクロや条件付きコンパイル、Scala 3 の波かっこを書かない書き方は読み違えることがある |
| Ruby | ファイル、クラス、関数、メソッド | 行の正規表現と字下げで抽出する |
| Vue、Svelte、シェル、Lua、Elixir など | ファイルと、名前がファイルの中にあるか | `::名前` の行は、名前がファイルの中に単語としてあれば「確認対象外」として数え、無ければエラー。未登録のクラス・関数の警告は出ない |
| `scripts/isdd/tree_sitter.json` に登録した拡張子 | ファイル、クラス、関数、メソッド | tree-sitter と、言語のパッケージに入っている定義の問い合わせ（`tags.scm`）で抽出する。登録できるのは、上の 3 行に無い言語だけ。依存チェックは、同じ言語のほかのファイルが定義する型・モジュールの名前がコードに出てくれば依存とみなす（Lua の `require` のように文字列でつなぐ依存は引けない） |
| 上記以外の拡張子 | 何も確認しない | 対応表の行は「ファイルが見つかりません」のエラーになる |

- 非公開の関数（`private` の修飾子、アンダースコア始まり、Rust の `pub` なし、C# の修飾子なし、C の `static`）は、未登録の警告を出さない。対応表に書いてあれば存在を確かめる。
- 1 つの言語を読む方法は 1 つ（`source_scanner.py`）。対応表チェックと依存チェックが同じ読み方を使う。
- tree-sitter は、設計の判断でユーザーが承認した言語にだけ使う（既存コードの逆引きでは、対応表を作る前に同じ案を聞く）。`scripts/isdd/tree_sitter.json` に `{"tree_sitter": "本体の版", "languages": {".lua": {"package": "tree-sitter-lua", "version": "版", "module": "tree_sitter_lua", "url": "配布元"}}}` の形で版を固定する。固定した版で入っていなければ、チェッカーが入れ方を出してエラーで止まる。
- pre-commit はエラーだけで止める。スキルを使わずにコードを変えた人が関数を足しても止まらない。その抜けは `isdd-build` の実装後レビューで対応表と設計書に取り込む。

## 受け入れ判定（acceptance_checker.py）

対応表は「テストがあるか」までしか見ない。「要件が実装されたか」は E2E の結果で見る。`check.sh` は `acceptance_checker.py` を次の形で呼ぶ。

```bash
python3 scripts/isdd/acceptance_checker.py docs/requirements.md docs/detail_design.md docs/trace_map.md --junit "e2e/results/*.xml" [--strict] [--active-change docs/active_change] [--tests e2e] [--src src]
```

- 読むもの: 要件定義書 第 7 章の「検証する要件ID」（`RQ-FT`・`RQ-UI`・`RQ-EX`・`RQ-NF`・`RQ-DT`・`RQ-OP` → `RQ-TS`）、設計書 第 11 章（`DS-TS` → `RQ-TS`、または `RQ-NF`・`RQ-DT`・`RQ-OP` へ直接）と 8-5（テスト以外で確かめる要件）、対応表の `DS-TS` 行、JUnit XML の testcase。`docs/active_change` があれば変更要件定義書と変更設計書の [追加] の行を重ね、[削除] の行は読まない。
- `DS-TS` ごとの判定: 対応表の `DS-TS` の行（テスト関数かテストファイル）ごとに判定してからまとめる。

  | 行の判定 | 条件 |
  |---|---|
  | 不合格 | 1 件以上失敗・エラー |
  | 未実行 | 結べる testcase が無い、または skipped が 1 件でもある |
  | 要再実行 | その testcase を出した XML の timestamp が `--src`・`--tests` の最新の更新時刻より古い |
  | 合格 | 結んだ testcase が全部通った |

  `DS-TS` は、1 行でも不合格なら不合格、次に 1 行でも未実行なら未実行、次に 1 行でも要再実行なら要再実行、全行が合格のときだけ合格（1 行の合格で、結果の無い行やスキップした行を隠さない）。同じ testcase が複数の XML にあれば timestamp の新しいほうだけを使う（古い結果に別の実行の XML を足しても、古い結果は要再実行のまま）。実行しないテストは skip にせず、実行するか、対応表の行から外す。
- 照合: 対応表の `e2e/test_x.py::test_y` は、testcase の名前（pytest のパラメータ `[...]`、go のサブテスト `/...` を除いた部分）が `test_y` で、ファイルが分かる形式（pytest の classname、`file` 属性）ならファイルも一致するもの。`e2e/.../OrderTest.java::OrderTest.testCancel` は classname の末尾のクラス名とメソッド名（NUnit の引数 `(...)` は除く）。テストファイルだけを指す行は、そのファイルの testcase 全部（`file` 属性、classname のファイルのパス、ファイル名と同じクラス名のどれかで決める）。jest・vitest・Playwright はファイル単位の行で結ぶ。ファイルが分からない結果しか無いときは、チェッカーが出し方を案内する。
- 要件ごとの判定: `RQ-FT`・`RQ-UI`・`RQ-EX`・`RQ-NF`・`RQ-DT`・`RQ-OP` のすべてを表に出す。それを確かめる `RQ-TS` → `DS-TS`（か第 11 章の `DS-TS` への直接の対応）の結果をまとめ、全部合格なら「実装済み」、1 件でも不合格なら「不合格」、1 件でも実行されていなければ「未検証」。テストの経路が無い `RQ-NF`・`RQ-DT`・`RQ-OP` は、設計書 8-5 の表にあれば「確認済み（手動）」（確認結果が「確認済み」で確認日がある）か「未確認（手動）」、8-5 にも無ければ「検証方法なし」。除外要件（11-1）も対象に残す（設計を吸収先にまとめても、要件を確かめる義務は残るため。isdd-spec の requirement-exclusion.md）。Markdown の表で出す。`--strict` では、出力の末尾に「最終報告に貼る部分」（未マッピング一覧の表と、この表の合格以外の行）も出す。
- E2E の実行コマンド（8-4）は JUnit XML か NUnit 3 形式の XML を `e2e/results/` に出す。pytest が無い Python なら、`isdd-setup` が複製する `scripts/isdd/unittest_junit.py`（標準ライブラリだけで unittest を実行して XML を書く）を使う。テストディレクトリが無いときは判定を省く（E2E の有無は `implementation_completeness_checker.py` が確かめる）。
- 終了コード: 既定では警告だけで 0。`--strict` では、不合格・未実行・要再実行の `DS-TS` か、未検証・不合格の要件が 1 件でもあれば 1。「未確認（手動）」と「検証方法なし」は表と件数に出すだけで終了コードを変えない（人しかできない確認を、チェッカーを通すために「確認済み」と書かせないため。残っている件数はユーザーに示す）。XML が 1 つも無ければ「未実行」として扱う。pre-commit は `--strict` を付けないので止まらない。

## 依存の規則（dependency_checker.py）

設計書第 7 章の「依存の規則」を `scripts/isdd/dependencies.json` に書き写し、`check.sh` が `dependency_checker.py` で import を確かめる。対応表は「設計要素がコードにあるか」を見るが、設計の構造（層の越境、連携ライブラリを通さない外部呼び出し）は見ないので、その穴を埋める。

```json
{
  "rules": [
    {"from": "src", "deny": ["external/crm/src", "requests"], "reason": "外部 API は連携ライブラリを通して呼ぶ"},
    {"from": "external/crm/src", "deny": ["src"], "reason": "連携ライブラリに業務ロジックを入れない"},
    {"from": "src/ui", "allow": ["src/service"], "reason": "画面層は業務層だけに依存する"}
  ]
}
```

- `from`: 規則を当てるディレクトリ。`deny`: 依存してはいけない先（プロジェクト内のパス、または外部の名前。外部の名前は、モジュール・パッケージ・名前空間（`requests`、`System.Net.Http`。先頭一致）か、型の名前（`HttpClient`、`URLSession`、`Faraday`）で書く）。`allow`: 依存してよいプロジェクト内のディレクトリ（書くと `from` 自身と `allow` 以外への依存は違反。外部は `deny` でだけ制限する）。
- 違反はエラー（終了コード 1、pre-commit で止まる）。規則が空なら合格。
- テストファイル（「テストファイル」の項の名前の形。どの言語も同じ一覧）は依存の規則の対象から外す。依存パッケージとビルドの出力のディレクトリは、対応表チェックも依存チェックも読まない: `node_modules`・`dist`・`build` などは名前で外し、`bin`・`obj`・`target`・`vendor` は同じ階層に `*.csproj`・`Cargo.toml`・`go.mod` などがあるときだけ外す（自分のコードの置き場所にも使われる名前のため）。
- 規則を書き換えたコミットは pre-commit が止める: `dependencies.json` の規則か、設計書第 7 章の依存の規則の表が最後のコミットから変わっていて、`docs/active_change` が無いとき（検査に止められた作業者が規則のほうを書き換えるのを防ぐため）。規則がまだ空のところへ書く初回と、実装後レビューが登録を消すコミットは通る。
- 依存の読み方は言語ごとに 1 つ。プロジェクト内のどのファイルへの依存かを次の方法で決め、決まらない名前は外部として `deny` の名前と照らす。

  | 言語 | プロジェクト内の依存の決め方 |
  |---|---|
  | Python、TypeScript / JavaScript、Java、Go、Rust、Dart、C / C++ | import（`use`、`#include`）をファイルのパスに解決する |
  | C#、Kotlin、Scala、PHP | import（`using`、`use`）とコード中の「名前空間.型名」を、各ファイルが宣言している名前空間・パッケージで引く |
  | Swift、Ruby | 各ファイルが定義している型の名前が、ほかのファイルのコードに出てくるかで引く（import を書かない言語のため） |

- Python、TypeScript / JavaScript、Go 以外では、`deny` の外部の名前がコード中に単語として出てきても違反にする（import を書かずに使える型を拾うため）。コメントと文字列の中は数えない。
- 警告（終了コードは変えない）: 依存先の名前空間や型名を、規則で扱いの違う複数のディレクトリが持っていて判定できない依存。層ごとに名前空間・型名を分けて解消する。規則の対象にある、依存を読めない言語（Vue、シェル、Lua など）のファイル。
- `isdd-setup` は雛形（規則なし）を無いときだけ作り、再実行でも上書きしない。設計を変えて規則が変わったら、`isdd-build` が第 7 章と同じ内容に書き直す。

## 外部連携ライブラリの扱い

- 走査の範囲は `isdd-setup` の `--src` で決める。`--src` にはディレクトリだけでなくファイルも書ける。大きな既存リポジトリの一部のファイルだけを isdd の対象にするときは、対象のファイルを `--src` に並べる（例: `--src mlflow/server/security.py --src mlflow/server/security_utils.py`）。走査から外すものは `trace_map_checker.py` の `--exclude <相対パスのグロブ>`（例: `--exclude src/vendor`）。範囲の外のファイルは未登録の警告にならず、対応表の行が範囲の外を指すと「見つからない」のエラーになる。
- `isdd-build` が作る外部連携ライブラリ `external/[システム名]/src/` はプロジェクトのコードなので、`isdd-setup` の `--src` に含めて対応表に載せる（例: `--src src --src external/foo/src`）。
- `external/[システム名]/mock/` は載せない。

## 更新のタイミング

- クラス・公開関数・ファイルを追加、改名、削除したら、同じ作業の中で対応表を更新する。
- 設計要素を増やす必要があれば、先に設計書（変更フローでは変更設計書）を更新して DS-ID を採番し、それから対応表に行を足す。実装中に ID を作らない。
