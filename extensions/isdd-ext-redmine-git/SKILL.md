---
name: isdd-ext-redmine-git
description: >
  isdd の追加スキル（作業の決まり）。Redmine のチケットと Git で、isdd の作業をチケット 1 件に結び付け、
  チケットごとのブランチ、チケット番号つきのコミット、実装後レビューのあとの push とチケットへの記録までを決まった手順で行う。
  isdd-spec、isdd-build、isdd-reverse-engineering、isdd-setup が開始時に読む。チケットの状態は人が変える。
license: MIT
metadata:
  isdd-ext: workflow
  service: redmine-git
  version: "v0.1.0"
---

# isdd-ext-redmine-git — Redmine のチケットと Git で isdd の作業を管理する（作業の決まり）

isdd の作業（要件定義から実装後レビューまで）を Redmine のチケット 1 件に結び付ける手順。isdd の規則（確認の 2 回、チェッカー、接続テスト）は変えず、手順を足すだけ。
Redmine にはプルリクエストが無いので、実装後レビューのあとはブランチを push し、チケットに結果を書き込む。チケットの状態（ステータス）は変えない。
Redmine の URL とプロジェクトは、組織の設定スキルとプロジェクトの `docs/isdd_settings.md` で決める。

## 適用条件

- 設定値 `workflow` が `redmine-git` のときに使う（Redmine は Git の接続先のホストから判定できないので、`workflow` で選ぶ）。
- Redmine の REST API を使う。API キーはプロジェクトの `.env` の `REDMINE_API_KEY` に置く（`.env` が無い、または変数が無ければ、ユーザーに「Redmine の個人設定の API アクセスキーを、プロジェクトの `.env` に `REDMINE_API_KEY=` の形で書いてください」と依頼して止まる）。エージェントは `.env` を開いて値を読まない。シェルに読み込んで、そのまま送るだけにする。
- Redmine の API を使う手順（チケットの作成、チケットへの書き込み）の直前に、次で API キーが使えるかを確かめる。ブランチ・コミット・push には要らない（`[URL]` は `redmine-git.url`）。HTTP の状態が 200 なら使える。

  ```bash
  ( set -a; . ./.env; set +a
    curl -s -o /dev/null -w '%{http_code}\n' -H "X-Redmine-API-Key: $REDMINE_API_KEY" "[URL]/users/current.json" )
  ```

## 設定値

| 設定名 | 選べる値 | 既定値 | 内容 |
|---|---|---|---|
| `redmine-git.url` | URL | なし（必須） | Redmine の URL（例: `https://redmine.example.com`） |
| `redmine-git.project` | 識別子 | なし（必須） | チケットを作る Redmine のプロジェクトの ID |
| `commit.ref` | 文字列 | `refs #{番号}` | コミットメッセージに入れるチケットの書き方。Redmine の参照キーワード（既定は `refs`、`references`、`IssueID`）に合わせる |
| `pr.create` | `yes` / `no` | `no` | Redmine にはプルリクエストが無いので `no` にする |

ほかに、本体が決める作業の決まりの共通の設定（`workflow`、`issue.create`、`branch.pattern`、`commit.unit`、`pr.target`）を使う。`pr.target` は使わない。

## 作業を始めるときにすること

isdd-spec の開始の判定（フローを決めたあと）と、isdd-reverse-engineering の開始時に行う。

1. チケットを決める。
   - 不具合修正（isdd-spec の不具合の切り分け）では、`issue.create` の値にかかわらず、先に「この不具合のチケットは既にありますか（番号）」をほかの問いと同じ応答で聞く。あれば、その番号を使う。
   - `issue.create` が `auto` のときは、依頼を 1 行にまとめた題でチケットを作る。本文には「isdd で作業する」ことと依頼の要約だけを書く。JSON は `python3 -c 'import json,sys; …'` などで作り、手で引用符を組み立てない。

     ```bash
     ( set -a; . ./.env; set +a
       curl -s -X POST -H "Content-Type: application/json" -H "X-Redmine-API-Key: $REDMINE_API_KEY" \
         --data-binary @issue.json "[URL]/issues.json" )
     ```

     `issue.json` の形: `{"issue": {"project_id": "[redmine-git.project]", "subject": "[題]", "description": "[本文]"}}`。応答の `issue.id` をチケットの番号として使う。作った `issue.json` は送ったあと消す。
     Redmine の版や設定によっては、プロジェクトを数値の ID でしか受け付けない、トラッカー（`tracker_id`）が無いと作れない、ということがある。エラーが返ったら、推測で項目を足さず、応答の文をユーザーに報告して止まる。
   - `issue.create` が `manual` のときは、チケットの番号をほかの問いと同じ応答で聞く。
2. `docs/active_issue` に、サービスと番号を 1 行で書く（例: `redmine-git #123`）。変更フローでは、`docs/active_change` を作るときに同じ時に作る。
3. `branch.pattern`（既定 `issue-{番号}-{短い名前}`）でブランチの名前を作り、作って移る。`{短い名前}` は依頼を表す英小文字とハイフンの短い語にする。

   ```bash
   git switch -c [ブランチ名]
   ```

## 途中から再開するときにすること

isdd-spec の途中再開と、isdd-build の開始の確認で行う。

- `docs/active_issue` があれば、その番号のブランチ（`branch.pattern` に合うもの）に移っているかを `git branch --show-current` で確かめる。違えば `git switch [ブランチ名]` で移る。ブランチが見つからなければ、推測で作り直さずにユーザーに報告して止まる。
- `docs/active_issue` が無いのに作業中の印（`docs/active_change`）があれば、チケットの番号をユーザーに聞く。

## 確認を受けたときにすること

- 確認 1 回目（要件定義書の確認）を受けたら、要件定義書（新規は `docs/requirements.md`、変更は変更要件定義書）をコミットする。コミットメッセージには `commit.ref` を入れる。続けてチケットに確認の記録を書く（チケットの更新で、注記 `notes` だけを送る）。

  ```bash
  ( set -a; . ./.env; set +a
    curl -s -X PUT -H "Content-Type: application/json" -H "X-Redmine-API-Key: $REDMINE_API_KEY" \
      --data-binary @note.json "[URL]/issues/[番号].json" )
  ```

  `note.json` の形: `{"issue": {"notes": "[記録]"}}`。記録に書くのは、確認した日時、確認した文書のパス、確認の方法（ユーザーが文書を開いてチェックを入れた、またはエージェントが全文を出して承認を受けた）、コミットの番号だけ。要件定義書の中身は写さない（チケットを見られる人の範囲が、リポジトリと違うことがあるため）。
- 確認 2 回目（設計の判断の承認）を受けたら、`design_decisions.md` をコミットし、同じ形でチケットに記録を書く。
- isdd-spec の段階 4〜5 で設計書と `tasks.md` を書き終えたら、コミットする。

## 実装のときにすること

- `commit.unit` が `task` のときは、`tasks.md` の 1 件を終えるごとにコミットする。`change` のときは、実装後レビューの終わりに 1 回だけコミットする。
- コミットメッセージには、必ず `commit.ref`（既定 `refs #{番号}`）でチケットの番号を入れる。`fixes` や `closes`（Redmine の修正キーワード）は使わない（設定によってはチケットの状態が変わるため。状態は人が変える）。
- isdd-setup が入れた `scripts/isdd/commit-msg` フックが、チケットの番号の無いコミットを拒否する。拒否されたら、メッセージに番号を足してコミットし直す。フックを外したり、`--no-verify` で飛ばしたりしない。

## 実装後レビューのあとにすること

実装後レビューで正本への反映と未整合ゼロを確かめたあとに行う。

1. `docs/active_issue` を消し、その削除もコミットする。
2. ブランチを push する。

   ```bash
   git push -u origin [ブランチ名]
   ```

3. チケットに、ブランチ名、コミットの一覧（`git log --oneline [取り込み先]..[ブランチ名]` の出力）、実装後レビューの結果の要約（反映した ID、未整合ゼロ、要件ごとの実装済み判定）を、上の「確認を受けたときにすること」と同じ方法で注記として書き込む。チケットの状態（`status_id`）は送らない。
4. push したブランチ名とチケットの URL（`[URL]/issues/[番号]`）を最終報告に書く。取り込み（マージ）とチケットの状態の変更は人が行う。

## してはいけないこと

- 既定のブランチ（`main` など。`pr.target` があればそのブランチ）へ直接 push しない。push するのは issue のブランチだけ。
- CLI のログイン（または API キー）の確かめは、それを使う手順（issue の作成、issue への書き込み、プルリクエストの作成）の直前にだけ行う。`docs/active_issue`、ブランチ、コミット、push は `git` だけで行い、CLI が無いことを理由に止めない。
- 作業の決まりを使うと決まっていること（設定値 `workflow`）が、この手順の指示にあたる。issue の作成、ブランチ、コミット、push、プルリクエストの作成のたびにユーザーの許可を求めて止まらない（組織とプロジェクトが設定で決めた手順のため）。止まるのは、失敗したときと、ここに無い操作を求められたときだけ。
- ブランチを取り込み先にマージしない。チケットの状態を変えない。コミットメッセージに修正キーワード（`fixes`、`closes`）を書かない。
- `commit-msg` フックを外さない。`--no-verify` を使わない。
- 強制 push（`git push --force`）をしない。
- `.env` を開いて `REDMINE_API_KEY` の値を読んだり、会話・ファイル・チケットに書いたりしない。
- チケットに、要件定義書・設計書の中身を写さない。
- API キーの確認が 200 にならない、push が拒否される、チケットが作れない・書き込めない、のどれかが起きたら、別の方法で回避せず、起きたエラーの文をユーザーに報告して止まる。TLS の検証を切って回避しない（`curl -k` を使わない）。
- isdd の規則（確認の 2 回、チェッカー、接続テスト）を省く理由にしない。

## 出典と確認日

確認日: 2026-11-29（公式文書の検索結果で確かめた。実際の Redmine では動かしていない。最初に使うプロジェクトで確かめる）

- REST API の認証（`X-Redmine-API-Key` ヘッダ）と Content-Type: https://www.redmine.org/projects/redmine/wiki/rest_api 、https://www.redmine.org/projects/redmine/wiki/Rest_api_with_curl
- チケットの作成（`POST /issues.json`、`project_id`・`subject`・`description`）と更新（`PUT /issues/[番号].json`、`notes`）: https://www.redmine.org/projects/redmine/wiki/rest_issues
- プロジェクトを識別子で指定できない版がある: https://www.redmine.org/issues/23766
- コミットメッセージの参照キーワード（既定は `refs`・`references`・`IssueID`、修正キーワードは `fixes`・`closes`。管理 → 設定 → リポジトリで変えられる）: https://www.redmine.org/projects/redmine/wiki/redminesettings
- 未確認: `GET /users/current.json` で API キーを確かめる方法（検索では確かめられなかった）。チケットの作成で `tracker_id` が要るかは、組織の Redmine の設定による。組織の Redmine で参照キーワードが変えられていないか
