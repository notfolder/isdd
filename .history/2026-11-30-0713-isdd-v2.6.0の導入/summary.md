# このマシンの isdd を v2.6.0 にし、GitHub の作業の決まりを入れた
更新: 2026-11-30 07:13 JST
セッション: 227d3257-960e-41bb-96d6-698a08e54e69
ログ: ./session.md

## 概要
このマシン（Mac mini）の `~/.claude/skills/` の isdd を v2.5.0（版の固定つき）から v2.6.0（固定なし）に上げ、`isdd-settings` と拡張スキル `isdd-ext-github` を新しく入れた。

## やったこと

- 依頼: 「このマシンの isdd は最新版か」。調べた結果、5 本（`isdd-spec`・`isdd-build`・`isdd-reverse-engineering`・`isdd-setup`・`isdd-extension`）が v2.5.0 で `--pin v2.5.0` の固定つき、`isdd-settings` は入っていなかった。最新は v2.6.0（2026-11-29 公開）。固定つきなので `gh skill update --all` では飛ばされる。
- ユーザーが「固定を外して最新に追いつかせる」を選んだ。`gh skill update --unpin --all` で 5 本を v2.6.0 に上げ、`gh skill install notfolder/isdd isdd-settings --agent claude-code --scope user` で `isdd-settings` を入れた。6 本とも v2.6.0 で固定なしになったことを SKILL.md の `metadata.version` で確かめた。
- ユーザーが拡張スキルは入るかを聞いた。`extensions/` の見本は `skills/` の外にあるので入らない（README の決まりどおり）。ユーザーが `isdd-ext-github` だけ入れることを選んだ。
  - `gh skill install notfolder/isdd extensions/isdd-ext-github` と `gh skill install notfolder/isdd isdd-ext-github` は「not found」。v2.6.0 のタグに `extensions/isdd-ext-github/SKILL.md` はあるが、`gh skill` は `extensions/` を探さない。
  - 手元のリポジトリから `gh skill install --from-local extensions isdd-ext-github --agent claude-code --scope user` で入れた（1 回目の実行は Claude Code の自動許可の判定で止められ、ユーザーの許可のあとに実行した）。
  - 入れたものと `extensions/isdd-ext-github/SKILL.md` の差は先頭の設定欄（front matter）の書式と `gh` が足した `local-path` の行だけで、本文は同じ。`isdd_ext_list.py` を実行し、この拡張が 1 件見つかることを確かめた。
- 意図的に残したもの: `extensions/` のほかの見本 4 本（`isdd-ext-gitlab`・`isdd-ext-redmine-git`・`isdd-ext-example-settings`・`isdd-ext-example-sales-settings`）は入れていない。関係ないプロジェクトにまで効くため。

## 決定事項

- このマシンの isdd は版を固定せず、`gh skill update --all` で最新に追いつかせる（ユーザーの選択）。
- 拡張スキルは `isdd-ext-github` だけをこのマシン全体（`~/.claude/skills/`）に入れる（ユーザーの選択）。isdd を使うすべてのプロジェクトで、issue・ブランチ・プルリクエストの手順が加わる。

## 次にやること

- `isdd-ext-github` は手元のフォルダから入れたので、`gh skill update --all` では更新されない。`extensions/isdd-ext-github` を直したら、リポジトリのフォルダで `gh skill install --from-local extensions isdd-ext-github --agent claude-code --scope user --force` で入れ直す。
- GitHub を使わないプロジェクトでこの手順を止めたいときは、そのプロジェクトの `docs/isdd_settings.md` で使う作業の決まりを変える。
- バックログの「作業の決まりの見本 3 つを実際のサービスで確かめる」は、このマシンで isdd を GitHub のプロジェクトに使うときに `isdd-ext-github` から確かめられる。

## バックログ

- [x] (2026-11-30) このマシンの isdd を v2.6.0 にし、`isdd-settings` と `isdd-ext-github` を入れた（`BACKLOG-archive.md` の「v2.6.0（設定値と作業の決まり）」へ移した）
- [ ] 作業の決まりの見本 3 つ（GitHub・GitLab・Redmine）を実際のサービスで確かめる（変更なし。GitHub はこのマシンに入れたので確かめやすくなった）
