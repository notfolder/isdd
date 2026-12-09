---
name: isdd-setup
description: >
  isdd の対応表チェック（設計 ID とコードの対応を docs/trace_map.md で管理する仕組み）をプロジェクトに導入する。
  コード用チェッカーの複製、scripts/isdd/check.sh と pre-commit の生成、
  エージェント自身によるフックの設定までを行う。AGENTS.md・CLAUDE.md などの指示ファイルには書かない。何度実行しても同じ状態になる。
  「isdd をセットアップして」「対応表チェックを導入して」「isdd-setup を実行して」という依頼や、
  他の isdd スキルが「scripts/isdd/check.sh が無い」「scripts/isdd/VERSION がスキルの版と違う」と判断したときに使う。
license: MIT
compatibility: Requires Python 3.9 or later (standard library only; tested on 3.9 to 3.15) and bash
metadata:
  version: "v2.10.0"
---

# isdd-setup — 対応表チェック導入スキル

プロジェクトに対応表チェックを組み込み、スキルを使わない人の変更でも対応表のずれに気づけるようにする。

isdd は特定のエージェントに依存しない。`AGENTS.md`・`CLAUDE.md` などのエージェントの指示ファイルには書き込まない（書くと、エージェントによっては利用者が書いた別の指示ファイルを読まなくなるため）。規則は、リポジトリに入るチェッカーの出力（エラーと警告ごとの直し方）、git のフック、エージェント自身が自分の環境に合わせて作るフックで伝える。

## このスキルのファイル

スクリプトはこのスキルの `scripts/` にある。下のコマンドは `.agents/skills/` に入れた場合のパスで書いている。別の場所（`.claude/skills/`、`.github/skills/`、ホーム配下など）に入れた場合は、この SKILL.md があるディレクトリに読み替える。

| ファイル | 役割 |
|---|---|
| `scripts/isdd_setup.py` | 導入を行うスクリプト |
| `scripts/trace_map_checker.py`、`scripts/source_scanner.py` | 対応表チェッカーと、ソースを読む共通の処理（プロジェクトの `scripts/isdd/` に複製する） |
| `scripts/dependency_checker.py` | 依存チェッカー（同上。設計書第 7 章の依存の規則で import を確かめる） |
| `scripts/acceptance_checker.py` | 受け入れ判定のチェッカー（同上。E2E の結果を読む） |
| `scripts/implementation_completeness_checker.py` | 実装完了チェッカー（同上） |
| `scripts/isdd_settings.py`、`scripts/isdd_ext_list.py` | 設定値を決める（作業の決まりを使うかと、コミットメッセージに入れる issue の書き方 `commit.ref` を、`isdd_setup.py` が読む） |

## 何を入れるか

| 成果物 | 役割 |
|---|---|
| `scripts/isdd/trace_map_checker.py`、`dependency_checker.py`、`acceptance_checker.py`、`implementation_completeness_checker.py` | コード用チェッカーの複製。スキルを持たない人や CI でも動くよう git 管理対象にする |
| `scripts/isdd/VERSION` | 複製したチェッカーの isdd の版。各スキルはこれと自分の版を比べ、違えばこのスキルの再実行を案内する |
| `scripts/isdd/check.sh` | 対応表チェック、依存チェック、受け入れ判定の入口。エージェントのフックも pre-commit もこれを呼ぶ。`docs/active_change`（変更の実装中だけある）があれば、変更設計書を正本に重ねて判定する。対応表の粒度、E2E のディレクトリ、E2E の結果の置き場所（`<E2E ディレクトリ>/results/*.xml`）もここに固定する。受け入れ判定は既定では警告だけで、`--strict` のときに不合格・未実行・要再実行を失敗扱いにする |
| `.gitignore` の `<E2E ディレクトリ>/results/` | E2E の結果（JUnit XML）は git 管理外。スクリプトが無いときだけ足す |
| `scripts/isdd/dependencies.json` | 依存の規則（設計書第 7 章の書き写し）。スクリプトは規則が空の雛形を無いときだけ作り、このスキルが第 7 章の内容を書き写す。再実行でも上書きしない |
| `scripts/isdd/pre-commit` と、git がフックを探す場所（通常は `.git/hooks/`）の `pre-commit` | 対応表のエラー、依存の規則の違反、`docs/active_change` の無い依存の規則の書き換えでコミットを止め、止めた検査の名前を出す。未登録（警告）は表示だけ |
| `scripts/isdd/commit-msg` と、同じ場所の `commit-msg` | 作業の決まり（`isdd-ext-*` の workflow）を使うときだけ作る。コミットメッセージに issue の番号（設定値 `commit.ref` の形）が無いコミットを拒否する。マージと取り消しのコミットは通す |
| `scripts/isdd/e2e_isolated.py` | 外部連携があるときだけ複製する。git に入るファイルだけを一時フォルダへ複製し、`.env` の無い状態で `mock` モードの E2E を実行して、実物の外部システムを呼ぶテストを失敗させる |
| `scripts/isdd/completeness.json` | 実装完了チェックの設定。実行形態・認証の有無・外部連携の有無を記録し、docker compose や「初期ユーザー」を要求するかを決める |
| エージェントのフック設定 | 応答終了時に `bash scripts/isdd/check.sh` を実行し、エラーの結果をエージェント自身に渡す。作れる環境でだけ作る |

要件・設計のチェッカー（`rq_*.py`）は各スキルが同梱版を直接実行するので、`scripts/isdd/` には複製しない。以前の版が複製したものがあれば、スクリプトが削除する。

## 手順

1. `docs/detail_design.md` から次を読み取る。設計書が無い、または記載が無い項目は、ユーザーに確認する。
   - ソースディレクトリ: コード設計章のディレクトリ構成。無ければ `src`。外部連携ライブラリ `external/[システム名]/src` があれば含める
   - 実行形態（`--runtime`）: 第 1 章の選定結果。`container`（docker compose で動かす）、`cli`、`server`（コンテナを使わないサーバー）、`desktop`、`library` のいずれか。読み取れなければ `unspecified`
   - 認証の有無（`--auth` / `--no-auth`）: セキュリティ設計にログインや利用者認証があるか
   - 外部連携の有無（`--external` / `--no-external`）: 外部システム連携の章に連携先があるか
   - 対応表の粒度（`--granularity function|class`）: 第 7 章の「対応表の粒度」。書いていなければ `function`
   - 依存の規則: 第 7 章の「依存の規則」の表（無ければ「無い」）
2. 次を bash で実行する（ソースディレクトリが複数なら `--src` を繰り返す。`--src` にはファイルも書け、大きな既存リポジトリの一部のファイルだけを対象にするときに使う。例は CLI・認証なし・外部連携なし・粒度 function の場合）。

   ```bash
   python3 .agents/skills/isdd-setup/scripts/isdd_setup.py --src src --runtime cli --no-auth --no-external --granularity function
   ```

   作業の決まりを使うかと `commit.ref` は、スクリプトが設定値（`isdd_settings.py`）から読む。設定値にエラーや未設定の必須の値があるときは、スクリプトは `commit-msg` フックを作らずに「注意」を出すので、isdd-spec か isdd-settings で設定値を直すよう報告する。

   以前の版が `AGENTS.md`・`CLAUDE.md` に追記した規則（`<!-- isdd-setup:begin -->` から `<!-- isdd-setup:end -->` まで）があれば、スクリプトがその部分だけを消す。消したあとに以前の版が作った見出しだけが残るファイルは、ファイルごと消す。指示ファイルの残りの部分は利用者のものなので、手で直さない。

   出力の「省略」「削除」「注意」「保持」の行は、そのまま報告に写す（`.git` が無い、`core.hooksPath` でフックの場所が変えられている、既存の pre-commit がある、実行形態が未指定、`dependencies.json` が既にある、など）。
3. 第 7 章の依存の規則を `scripts/isdd/dependencies.json` に書き写す。表の 1 行を `{"from": 依存元, "allow": [依存してよい先], "deny": [依存してはいけない先], "reason": 理由}` の 1 要素にする（`allow` か `deny` の片方だけでよい）。規則が無ければ、雛形の `"rules": []` のままにする。既にファイルがあれば、第 7 章と合っているか見て、違えば第 7 章に合わせる。書き方は `dependency_checker.py` の先頭に書いてある。
4. チェッカーが動くことを確かめる。実装前で `docs/trace_map.md` が無いプロジェクトでは「対応表が見つかりません」のエラーで終わるが、スクリプトが動いたことを確認できればよい。依存チェックの結果（規則なし、合格、違反）も見る。

   ```bash
   bash scripts/isdd/check.sh
   ```

5. エージェント自身のフックを設定する。いま動いている実行環境のフック機能で、「1 回の応答（ターン）が終わる時」に `bash scripts/isdd/check.sh` を実行する設定を作る。設定ファイルの置き場所と書式、エラーの結果をエージェントに渡す方法（返す終了コード、出力の向き先、返す書式）は、自分の実行環境のフックの文書で確かめる。
   - エラーの結果をエージェント自身に渡す。`check.sh` が終了コード 0 以外で終わったとき、その出力がエージェント自身に渡り、エージェントが作業を続けて直す形にする（終了コードをそのまま返すだけでは、出力がユーザーの画面に出るだけの実行環境があるため）。
   - 作業を続けさせるのは、1 回の応答につき 1 回だけにする。続けたあとにもう一度エラーなら、止まってよい（ユーザーに聞くために止まる場面があるため）。実行環境が「フックで続けている最中か」を渡すなら、それを使う。
   - フックが呼ぶコマンドは、最初に `docs/trace_map.md` があるかを確かめ、無ければ `check.sh` を実行せずに何もしないで終わる（対応表が無い実装の前は `check.sh` が必ずエラーになり、要件定義の聞き取りのたびに作業を続けさせてしまうため）。
   - フック機能が無い、または応答終了時のイベントが無い場合は、設定を作らず「この環境では応答終了時のフックを設定できない」と報告する。ファイル保存時のイベントには付け替えない（保存のたびに未完成のコードを検査し、警告が出続けるため）。
   - 他のエージェント向けの設定を推測で作らない（isdd はエージェントごとの設定書式を持たないため）。
   - 作った場合は、そのフックが呼ぶコマンドを手で 1 回実行し、動くことを確かめる。初回に信頼の承認を求める実行環境では、ユーザーに承認を依頼する。
6. 導入結果を報告する。

## 報告に含めること

- 複製・生成・組み込み・削除したファイルの一覧と、`scripts/isdd/VERSION` に記録した版
- `completeness.json` に記録した実行形態・認証・外部連携と、`check.sh` に固定した対応表の粒度、その根拠（設計書のどこから読んだか、またはユーザーの回答）
- `dependencies.json` に書いた規則の件数（無ければ「規則なし」）と、第 7 章のどの表から写したか
- 省略した項目とその理由（`.git` が無い、既存のフックがある、応答終了時のイベントが無い、作業の決まりが無いので `commit-msg` を作らなかった）
- エージェントのフックを作ったか。作った場合はその場所と呼び出すコマンドと、エラーの結果をエージェントに渡す方法。作らなかった場合はその理由（応答終了時のイベントが無い環境だった、ユーザーが不要と言った、など）
- チェッカーを 1 回実行した結果

## 完了条件

- `isdd_setup.py` を実行し、出力を応答に載せた
- `bash scripts/isdd/check.sh` を実行し、結果を応答に載せた
- `AGENTS.md`・`CLAUDE.md` に `<!-- isdd-setup:begin -->` の規則が無い
- `scripts/isdd/completeness.json` の実行形態・認証・外部連携が詳細設計書（またはユーザーの回答）と一致している
- `scripts/isdd/dependencies.json` があり、詳細設計書 第 7 章の依存の規則と一致している（規則が無ければ `"rules": []`）
- エージェントのフックについて、最終報告に「作った（場所とコマンド）」か「作らなかった（理由）」のどちらかを書いた

## 次のステップ

他のスキル（`isdd-build`・`isdd-reverse-engineering`）の途中で呼ばれた場合は、ここで応答を終えない。導入結果は呼び出し元の最終報告にまとめ、同じ応答の中で呼び出し元の作業（実装、実装後レビュー、対応表の作成）に戻る。ユーザーが頼んだのはその作業で、導入はその準備にすぎないため。

単独で呼ばれて完了を報告するときは、次のスキルを提案する。

- これから実装する場合: `isdd-build` で設計書にもとづく実装と対応表の作成を行う
- 既存コードを isdd 化している途中の場合: `isdd-reverse-engineering` の残りの手順に戻る
