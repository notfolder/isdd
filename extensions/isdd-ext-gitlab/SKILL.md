---
name: isdd-ext-gitlab
description: >
  isdd の追加スキル（作業の決まり）。オンプレの GitLab の issue とマージリクエストで、isdd の作業を issue 1 件に結び付け、
  issue ごとのブランチ、issue 番号つきのコミット、実装後レビューのあとのマージリクエストまでを決まった手順で行う。
  isdd-spec、isdd-build、isdd-reverse-engineering、isdd-setup が開始時に読む。マージは人が行う。
license: MIT
metadata:
  isdd-ext: workflow
  service: gitlab
  version: "v0.1.0"
---

# isdd-ext-gitlab — オンプレの GitLab の issue とマージリクエストで isdd の作業を管理する（作業の決まり）

isdd の作業（要件定義から実装後レビューまで）を GitLab の issue 1 件に結び付ける手順。isdd の規則（確認の 2 回、チェッカー、接続テスト）は変えず、手順を足すだけ。
GitLab の URL などの値は、組織の設定スキルとプロジェクトの `docs/isdd_settings.md` で決める。

## 適用条件

- 設定値 `workflow` が `gitlab` のときに使う。
- `workflow` が空のときは、`git remote get-url origin` の接続先のホストが、設定値 `gitlab.url` のホストと同じなら使う。
- CLI を使う手順（issue の作成、issue への書き込み、マージリクエストの作成）の直前に、次で GitLab CLI（`glab`）のログインを確かめる。ブランチ・コミット・push には要らない。`[ホスト]` は `gitlab.url` のホスト名。

  ```bash
  glab auth status --hostname [ホスト]
  ```

  ログインしていなければ、ユーザーに「`glab auth login --hostname [ホスト]` で GitLab にログインしてください」と依頼して止まる。エージェントがトークンを受け取ったり、`.env` に置いたりしない。

## 設定値

| 設定名 | 選べる値 | 既定値 | 内容 |
|---|---|---|---|
| `gitlab.url` | URL | なし（必須） | オンプレの GitLab の URL（例: `https://gitlab.example.com`） |
| `commit.ref` | 文字列 | `#{番号}` | コミットメッセージに入れる issue の書き方。`{番号}` を issue の番号に置き換える |

ほかに、本体が決める作業の決まりの共通の設定（`workflow`、`issue.create`、`branch.pattern`、`commit.unit`、`pr.create`、`pr.target`）を使う。

## 作業を始めるときにすること

isdd-spec の開始の判定（フローを決めたあと）と、isdd-reverse-engineering の開始時に行う。

1. issue を決める。
   - 不具合修正（isdd-spec の不具合の切り分け）では、`issue.create` の値にかかわらず、先に「この不具合の issue は既にありますか（番号）」をほかの問いと同じ応答で聞く。あれば、その番号を使う。
   - `issue.create` が `auto` のときは、依頼を 1 行にまとめた題で issue を作る。本文には「isdd で作業する」ことと依頼の要約だけを書く。

     ```bash
     glab issue create --title "[題]" --description "[本文]" --yes
     ```

     出力の issue の URL の末尾の数字を issue の番号として使う。
   - `issue.create` が `manual` のときは、issue の番号をほかの問いと同じ応答で聞く。
2. `docs/active_issue` に、サービスと番号を 1 行で書く（例: `gitlab #123`）。変更フローでは、`docs/active_change` を作るときに同じ時に作る。
3. `branch.pattern`（既定 `issue-{番号}-{短い名前}`）でブランチの名前を作り、作って移る。`{短い名前}` は依頼を表す英小文字とハイフンの短い語にする。

   ```bash
   git switch -c [ブランチ名]
   ```

## 途中から再開するときにすること

isdd-spec の途中再開と、isdd-build の開始の確認で行う。

- `docs/active_issue` があれば、その番号のブランチ（`branch.pattern` に合うもの）に移っているかを `git branch --show-current` で確かめる。違えば `git switch [ブランチ名]` で移る。ブランチが見つからなければ、推測で作り直さずにユーザーに報告して止まる。
- `docs/active_issue` が無いのに作業中の印（`docs/active_change`）があれば、issue の番号をユーザーに聞く。

## 確認を受けたときにすること

- 確認 1 回目（要件定義書の確認）を受けたら、要件定義書（新規は `docs/requirements.md`、変更は変更要件定義書）をコミットする。コミットメッセージには `commit.ref` を入れる。続けて issue に確認の記録を書く。

  ```bash
  glab issue note [番号] --message "[記録]"
  ```

  記録に書くのは、確認した日時、確認した文書のパス、確認の方法（ユーザーが文書を開いてチェックを入れた、またはエージェントが全文を出して承認を受けた）、コミットの番号だけ。要件定義書の中身は写さない（issue を見られる人の範囲が、リポジトリと違うことがあるため）。
- 確認 2 回目（設計の判断の承認）を受けたら、`design_decisions.md` をコミットし、同じ形で issue に記録を書く。
- isdd-spec の段階 4〜5 で設計書と `tasks.md` を書き終えたら、コミットする。

## 実装のときにすること

- `commit.unit` が `task` のときは、`tasks.md` の 1 件を終えるごとにコミットする。`change` のときは、実装後レビューの終わりに 1 回だけコミットする。
- コミットメッセージには、必ず `commit.ref`（既定 `#{番号}`）で issue の番号を入れる。
- isdd-setup が入れた `scripts/isdd/commit-msg` フックが、issue の番号の無いコミットを拒否する。拒否されたら、メッセージに番号を足してコミットし直す。フックを外したり、`--no-verify` で飛ばしたりしない。

## 実装後レビューのあとにすること

実装後レビューで正本への反映と未整合ゼロを確かめたあとに行う。

1. `docs/active_issue` を消し、その削除もコミットする。
2. ブランチを push する。

   ```bash
   git push -u origin [ブランチ名]
   ```

3. `pr.create` が `yes` のときは、マージリクエストを作る。説明の先頭に `Closes #[番号]` を書く（既定のブランチに取り込まれたときに issue が閉じる）。`pr.target` があれば `--target-branch` に渡す。

   ```bash
   glab mr create --source-branch [ブランチ名] --target-branch [取り込み先] --title "[題]" --description "Closes #[番号]

   [実装後レビューの結果の要約: 反映した ID、未整合ゼロ、要件ごとの実装済み判定]" --yes
   ```

   `pr.target` が無いときは `--target-branch` を省く。
4. 作ったマージリクエストの URL を最終報告に書く。マージはしない。

## してはいけないこと

- 既定のブランチ（`main` など。`pr.target` があればそのブランチ）へ直接 push しない。push するのは issue のブランチだけ。
- CLI のログイン（または API キー）の確かめは、それを使う手順（issue の作成、issue への書き込み、プルリクエストの作成）の直前にだけ行う。`docs/active_issue`、ブランチ、コミット、push は `git` だけで行い、CLI が無いことを理由に止めない。
- 作業の決まりを使うと決まっていること（設定値 `workflow`）が、この手順の指示にあたる。issue の作成、ブランチ、コミット、push、プルリクエストの作成のたびにユーザーの許可を求めて止まらない（組織とプロジェクトが設定で決めた手順のため）。止まるのは、失敗したときと、ここに無い操作を求められたときだけ。
- マージリクエストをマージしない。issue を閉じない（マージで閉じるのに任せる）。
- `commit-msg` フックを外さない。`--no-verify` を使わない。
- 強制 push（`git push --force`）をしない。
- issue やマージリクエストに、要件定義書・設計書の中身、接続情報の値を写さない。
- `glab auth status` が失敗する、push が拒否される、issue やマージリクエストが作れない、のどれかが起きたら、別の方法で回避せず、起きたエラーの文をユーザーに報告して止まる。TLS の検証を切って回避しない（社内の証明書が要るなら、環境情報の追加スキルに従う）。
- isdd の規則（確認の 2 回、チェッカー、接続テスト）を省く理由にしない。

## 出典と確認日

確認日: 2026-11-29（公式文書の検索結果で確かめた。実際の GitLab では動かしていない。最初に使うプロジェクトで確かめる）

- オンプレ（Self-Managed）へのログイン（`glab auth login --hostname`）: https://docs.gitlab.com/cli/authentication/ 、https://docs.gitlab.com/cli/auth/login/
- `glab issue create`（`--title`、`--description`、`--yes`）: https://docs.gitlab.com/cli/issue/create/
- `glab issue note`（`--message`）: https://docs.gitlab.com/cli/issue/note/
- `glab mr create`（`--source-branch`、`--target-branch`、`--title`、`--description`、`--yes`）: https://docs.gitlab.com/cli/mr/create/
- 閉じるキーワード（`Closes #番号`。既定のブランチに取り込まれたときに閉じる。Self-Managed では管理者が書き方を変えられる）: https://docs.gitlab.com/user/project/issues/managing_issues/
- 未確認: `glab auth status` の `--hostname` の書き方と終了コード。`glab issue create` の出力の形（版による）。組織の GitLab で閉じるキーワードが変えられていないか
