# isdd を変えたときの手元の確認（独立した環境）

isdd のスキル（`skills/*/SKILL.md`、`shared/references/`、`shared/scripts/`）を変えたら、マージや公開の前に、ユーザーが自分で isdd を対話で動かして確かめる。確かめるのは、公開の準備（版の番号、変更履歴、マニュアル、単体テスト、全場面の評価）を済ませたあと。確かめる版を、公開する版と同じ中身にするため（順番は README の「公開までの順番」）。eval（Haiku の無人実行）は決まった答えで場面を通すだけなので、問いの答えやすさ、確認と承認の応答の読みやすさ、承認後に最終報告まで止まらずに進むかは、ここで見る。

確かめる環境には、isdd のスキルだけを入れる。次のものは読ませない。

- ユーザーの共通ルール（`~/.claude/CLAUDE.md`）、マシンのルール（`~/CLAUDE.md`）、このリポジトリの `CLAUDE.md`
- ホームに入れたスキル（古い版の isdd、`isdd-ext-github` など）、フック、プラグイン、MCP サーバー、許可の一覧

分担（2026-12-09、ユーザーの決定）: 手順 1（場所を作る）と手順 2（独立しているかを確かめる）は、準備をしたエージェントが実行し、結果を報告する。ユーザーが行うのは、手順 3（起こす）と手順 4（お題を頼んで問いに答える）だけ。エージェントは、報告に、手順 3 のコマンドと手順 4 の依頼文を、そのまま貼って送れる形で書く。手順 5 と 6 は、ユーザーが「試しを見て」と伝えたあとにエージェントが行う。

## 1. 場所を作る

ホームの外の `/Users/Shared/isdd-try/` の下に、お題ごとに新しいフォルダを作り、今のブランチの isdd のスキルを入れる。名前は `<お題>-<日付>`（例: `todo-tui-20261201`）にし、前の成果物を上書きしない。

```bash
W=/Users/Shared/isdd-try/<名前>
test -e "$W" && echo "もうある: $W"
mkdir -p "$W/.claude/skills"
for s in isdd-spec isdd-build isdd-setup isdd-reverse-engineering isdd-extension isdd-settings isdd-operations; do
  cp -R ~/Documents/isdd/skills/$s "$W/.claude/skills/"
done
rm -rf "$W"/.claude/skills/*/evals
git -C "$W" init -q
```

## 2. 独立しているかを確かめる

```bash
cd /Users/Shared/isdd-try/<名前>
ls /Users/Shared/isdd-try/CLAUDE.md /Users/Shared/CLAUDE.md /Users/CLAUDE.md /CLAUDE.md 2>/dev/null   # 何も出なければよい
ISDD_EXT_NO_USER=1 python3 .claude/skills/isdd-spec/scripts/isdd_ext_list.py                      # 「追加スキル: 無し」と出ればよい
```

## 3. 起こす

別のターミナルで起こす。

```bash
cd /Users/Shared/isdd-try/<名前>
ISDD_EXT_NO_USER=1 claude --setting-sources project
```

- ホームの外に置くのは、親フォルダをたどって `~/CLAUDE.md` が読み込まれないようにするため（ホームの下では `--setting-sources project` を付けても読み込まれる。2026-11-23）。
- `--setting-sources project` は、ホームの設定（`~/.claude/CLAUDE.md`、ホームのスキル、フック、プラグイン、許可の一覧）を読ませないため。許可の一覧も読まないので、ツールの許可を毎回聞かれる。
- `ISDD_EXT_NO_USER=1` は、isdd の追加スキルを探すスクリプト（`isdd_ext_list.py`、`isdd_settings.py`）に、ホームの `.agents/skills`・`.claude/skills`・`.copilot/skills` を探させないため。`--setting-sources project` が止めるのは Claude Code が読み込むものだけで、スクリプトはホームのフォルダを直接読む。付け忘れると、ホームに入れた `isdd-ext-github` が見つかり、作業の決まり（GitHub の issue とブランチ）が始まる（2026-12-01）。
- `--bare` と `--safe-mode` は使わない。`--bare` は API キーの認証が要り、`--safe-mode` は置いた isdd のスキルも止める。

## 4. お題を選んで頼む

変えた所に関わるお題を 1 つ以上選ぶ。起こしたら、依頼文をそのまま送り、問いには自分で答える。

ユーザーに案内する依頼文は、TUI の todo の行の依頼文にする（2026-12-10、ユーザーの決定）。スキルの名前を書かないので、`isdd-spec` が説明文から使われるかも見る。ほかのお題は、ユーザーが選んだときだけ案内する。

| お題 | 依頼文 | 見ること |
|---|---|---|
| CLI の todo | isdd-spec を実行して。やることを登録して、一覧で見て、終わったら完了にできる CLI を作りたい（自分 1 人で使う） | 問いの数と答えやすさ。要件定義書の確認を求める応答がひな形どおりか（要約、番号付きの 1-2 の表、お願い）。設計の判断の承認のあと、最終報告まで止まらずに進むか。最終報告が短いか、「動かして確かめること」で確かめるコマンドを書くか（CLI は起動したままにしない） |
| TUI の todo | やることを登録して、一覧で見て、終わったら完了にできる TUIアプリ を作りたい（自分 1 人で使う） | 依頼から `isdd-spec` が使われるか（使われずにエージェントが自分で質問を始めたら、そのことを記録する）。isdd のシステムの形態は GUI・CUI・Web API・バッチの 4 つで、TUI の決まりが無い（`requirements-chapters.md` の 1 章）。形態をどれとして扱うか（ユーザーに聞くか）。TUI の画面を 4-5 の画面一覧に載せて画面イメージ（文字の配置図）を書くか。キー操作の一覧を要件にするか。E2E で画面とキー操作をどう確かめるか（設計の判断の「E2E の実行手段」）。最終報告の「動かして確かめること」で起動のしかたを案内するか（TUI は起動したままにできない） |
| Web の todo | isdd-spec を実行して。やることを登録して、一覧で見て、終わったら完了にできる Web の画面を作りたい（自分 1 人で、手元の PC のブラウザから使う） | 要件定義書の 4-5 に画面ごとの画面イメージがあり、確認の応答で見てほしい画面を挙げるか。最終報告の前にアプリを起動し、開く場所と止め方を書くか |

## 5. 記録する

- `.history/trial-log.md` の記録の表に 1 行足す（日付、依頼文、スキルの版（ブランチとコミット）、問いの数、答えた回数、依頼から承認を求める応答までの時間、承認から最終報告までの時間、気づいたこと）。
- 時刻は、会話記録（`~/.claude/projects/-Users-Shared-isdd-try-<名前>/`）のタイムスタンプから取れる。Claude に「`/Users/Shared/isdd-try/<名前>` の試しを見て」と頼めば、会話記録と成果物を読んで表の行と直す所をまとめる。
- 直す所があれば、isdd のリポジトリで直し、直した指示に関わる場面の評価と単体テストをやり直してから、直した版で同じお題を新しいフォルダで試し直す。全場面の評価は回し直さない。

## 6. 片づける

試したフォルダは、記録を書き終えたら消してよい（成果物を見比べたいときは残す）。

```bash
rm -rf /Users/Shared/isdd-try/<名前>
```

## この方法で独立していることを確かめた結果（2026-12-01）

同じ起こし方で Haiku に、見えている規則・スキル・MCP サーバーを聞いた。CLAUDE.md・AGENTS.md は見えず、日本語で答える指示も無い。スキルは isdd の 6 本と Claude Code に組み込みのものだけで、ホームに入れたスキル（`isdd-ext-github`、Qiita、AWS など）は見えない。MCP サーバーは無し。自動メモリは置き場所の説明だけで中身は空。外せずに残るのは、アカウントから入るメールアドレスと git の状態の通知、組み込みのスキル。

最初は `ISDD_EXT_NO_USER=1` を付けずに起こし、ホームの `isdd-ext-github` が見つかった。Haiku に聞く確かめ方では、スクリプトが読むものは分からないので、手順 2 でスクリプトを直接動かして確かめる。
