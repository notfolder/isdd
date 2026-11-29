# 拡張スキルの配布方法を変え、作業の決まりの見本を notfolder/isdd-extensions へ移した
更新: 2026-11-30 07:57 JST
セッション: e8d0849e-bb5f-42ee-9827-a8cb38ee046e
ログ: ./session.md

## 概要

`extensions/` に置いた見本は `gh skill update` で更新が届かないので、作業の決まりの見本 3 つを新しい公開リポジトリ `notfolder/isdd-extensions`（v0.1.0）へ移した。あわせて、isdd に更新が届かない入れ方の警告を足し、README と Qiita の v2.6.0 の記事を直し、プルリクエスト #12 を作った。

## やったこと

- 依頼: 「拡張スキルの配布方法を検討したい。今の配り方だと入れにくいのでは」「更新が届きにくい」。続けて、案 A（別のリポジトリで配る）を選び、README と公開済みの Qiita 記事も直すよう指示があった。
- 調べて分かったこと（gh 2.97.0）:
  - `gh skill install notfolder/isdd extensions/isdd-ext-github/SKILL.md` のように SKILL.md までのパスを書けば、GitHub から入る。frontmatter に `github-path: extensions/isdd-ext-github` が付く。
  - **ただし、そう入れたものは `gh skill update` で更新が届かない。** 記録上の版（`github-tree-sha`）を古い値に書き換えても「All skills are up to date」と出た。`gh` はリポジトリの全ファイルの一覧を取り、決まった置き場所（`skills/*/SKILL.md` など）のスキルだけを照合していた（`GH_DEBUG=api` で確かめた）。比べるために本体の `isdd-setup` で同じことをすると「1 update(s) available」と出た。
  - `--from-local` で入れたもの（このマシンの `isdd-ext-github` がそうだった）は、frontmatter に `local-path` しか無く、`gh skill update` が飛ばす。
  - 見本を同じリポジトリの `extensions/skills/` に移すと名前で入るが、`gh skill install notfolder/isdd --all` で見本まで入る（手元の配置で確かめた）。作業の決まりが全員に入り、GitHub のプロジェクトで issue とプルリクエストの作成が自動で始まるので、この案は取らなかった。
  - 前回の報告で「パスで入れれば更新が届く見込みが高い」と書いたのは誤りで、確かめてから訂正した。
- 新しいリポジトリ `notfolder/isdd-extensions`（手元は `~/Documents/isdd-extensions`）を作って公開した。`skills/` に作業の決まりの見本 3 つ（`isdd-ext-github`・`isdd-ext-gitlab`・`isdd-ext-redmine-git`）を置き、README と LICENSE を付けて、`gh skill publish --tag v0.1.0` で公開した。`agent-skills` の topic が付いた。3 つとも `isdd_ext_check.py --public` でエラー 0 件だった。
- 新しいリポジトリから入れたものは、記録上の版を古くすると `gh skill update --dry-run` が更新を検出した（作業用フォルダで確かめた）。名前を指定すると 1 本ずつ入る（ユーザーの質問への答え）。
- このマシンの `isdd-ext-github` を `gh skill install notfolder/isdd-extensions isdd-ext-github --agent claude-code --scope user --force` で入れ直した。`github-repo` と `github-path: skills/isdd-ext-github` が付いた。
- isdd 側（ブランチ `extensions-repo`、プルリクエスト #12、未マージ）:
  - `extensions/` から見本 3 つを消した。架空の会社の設定スキルの見本 2 つは残した。
  - `isdd_ext_list.py` が、更新が届かない入れ方を「警告」に出す（JSON では `stale`）。対象は、GitHub から決まった置き場所の外を入れたもの、`--from-local` で入れて元のフォルダの `metadata.version` と違うもの、元のフォルダが無いもの。警告しても使うのはやめない。
  - `extension-rules.md` に配り方を書いた（GitHub は `skills/` に置いて名前で入れる。GitHub 以外は clone したフォルダを `ISDD_EXT_PATH` で読み、`git pull` で更新）。「警告」の説明に「更新が届かない入れ方」を足した。`isdd-settings` の配り方の案内も同じ内容にした。
  - README に「追加スキルの入れ方と更新」の表と、変更履歴の「次の版（未公開）」を足した。CLAUDE.md の追加スキルの決まりを書き換えた。
  - 単体テスト 6 本を足し、3 本を直した。うち 2 本（`test_isdd_setup` の commit-msg の 2 本）は変更の前から落ちていた。テストが、このマシンのホームに入れた `isdd-ext-github` を拾っていたためで、`tests/helpers.py` の `run_script` に `ISDD_EXT_NO_USER=1` を付けて直した。179 本が Python 3.9〜3.15 の 6 つの版で通った。
  - 評価（Haiku、`uv run --with pyyaml python evals/run-claude-code.py`。結果は参考値）: 変えた指示に関わる 7 場面（isdd-spec の追加スキルの 3 場面、isdd-settings の 2 場面、isdd-extension の 2 場面）が 1 回目で通った。
- Qiita の v2.6.0 の記事（https://qiita.com/notfolder/items/e5cc481e257bbbc508f9）を公開のまま更新した。入れ方の表、`--all` で入れない注意、2026-11-30 の追記を足した。未公開の警告の機能には触れていない。
- 意図的に残したもの: isdd の版の公開（v2.6.1 など）はしていない。既存の未追跡ファイル（`docs/aidlc/`、`measure/results/CODEX-…` の 2 本、`tmp/`）はコミットしていない。

## 決定事項

- 作業の決まりの見本は、別のリポジトリ `notfolder/isdd-extensions` の `skills/` で配る（ユーザーの選択。更新が届くのはこの案だけだったため）。
- `isdd-extensions` の版は、見本の中身を変えたときだけ上げる。isdd の版と揃えない（ユーザーの選択。isdd の規則が変わらない限り見本を直す必要が無いため）。
- isdd 側の変更は、コミットして push し、プルリクエストにする。版の公開はまだしない（ユーザーの選択）。
- このマシンの `isdd-ext-github` は新しいリポジトリから入れ直す（ユーザーの許可）。

## 次にやること

- プルリクエスト #12 を見てマージする（ユーザー）。マージするまで、GitHub 上の isdd の README は古い入れ方のまま。
- 次の版（v2.6.1 など）を公開する前に、全場面の評価（48 場面、約 45 分）を 1 回回す。
- `isdd-extensions` の見本を直したら、版を上げて `gh skill publish --tag vX.Y.Z` で公開する（手元は `~/Documents/isdd-extensions`）。

## バックログ

- [ ] 次の版（v2.6.1 など）を公開する。プルリクエスト #12 をマージしてから、公開の前に全場面の eval を 1 回回す（追加 2026-11-30、重要 高）
- [ ] 作業の決まりの見本 3 つを実際のサービスで確かめる。見本は `notfolder/isdd-extensions`（v0.1.0）へ移し、GitHub の見本はそこからこのマシンに入れた（追加 2026-11-29、重要 高）
- [x] (2026-11-30) 追加スキルの見本の配り方を決めた（`BACKLOG-archive.md` の「v2.6.0（設定値と作業の決まり）」へ。IDEAS の案から）
