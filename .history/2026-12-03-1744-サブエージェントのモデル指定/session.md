# セッションログ 250808e5

- セッション: `250808e5-7d14-4473-a737-e4df09a8854a`
- cwd: `/Users/notfolder/Documents/isdd`（branch: main）
- 期間: 2026-12-03 11:26 〜 2026-12-03 17:44
- Claude Code: 2.1.334
- 発言: ユーザー 13 / Claude 11 / ツール呼び出し 165
- 書き出し: 2026-12-03 17:44 JST

> ユーザー発言と Claude の本文は逐語。ツール呼び出しは `🔧` の 1 行に要約し、ツール結果・思考ブロックは含まない。

---
## 1. ユーザー（2026-12-03 11:26）

（コマンド: /clear ）

## 2. ユーザー（2026-12-03 11:29）

isddの実装エージェントや調査エージェントのモデルを指定できる様にしたい。要件定義時にプロンプトで設計時にはxxモデルと指定したらそのモデルで実行されるか？また、CLAUDE.mdで指定しておいたら反映されるか？スキルとして設定できる様にするには一般的にはどの様にするか、インターネットで調べて報告して、実際に動かすのではなく、スキルやエージェントの定義として、claude codeや codexなどでどの様に定義されているか調べて報告して

## 3. Claude

> 🔧 `ToolSearch` select:WebSearch

> 🔧 `Bash` Search isdd skills for subagent and model mentions

> 🔧 `Read` /Users/notfolder/Documents/isdd/shared/references/subagent-delegation.md

> 🔧 `WebSearch` Claude Code subagents frontmatter model field sonnet opus haiku inherit .claude/agents

> 🔧 `WebSearch` Claude Code skills SKILL.md frontmatter model context fork agent field

> 🔧 `WebSearch` OpenAI Codex CLI subagents custom agents config.toml model per agent

> 🔧 `Agent` Fetch Claude Code subagent docs

> 🔧 `Agent` Fetch Claude Code skills docs

> 🔧 `Agent` Fetch Codex subagent/skills docs

> 🔧 `Agent` Fetch other agents' subagent docs

> 🔧 `Bash` Download Claude Code docs and grep model-related lines

> 🔧 `Read` /private/tmp/claude-501/-Users-notfolder-Documents-isdd/250808e5-7d14-4473-a737-e4df09a8854a/scratchpad/docs/sub-agents.md

調べ終わったので、報告をまとめます。

> 🔧 `Bash` Show isdd body settings definitions

# isdd のサブエージェントのモデル指定についての調査報告

今回は調べただけで、ファイルの変更や実行はしていません。読んだのは isdd の規則文書と各社の公式文書です。

## 結論

| 質問 | 答え |
|---|---|
| 要件定義のときに「設計は xx モデルで」と言えば、そのモデルで動くか | **効くことはあるが、保証はない。** Claude Code では、サブエージェントを起動するときに本体の AI がモデルを渡せます。ただし isdd の手順にはモデルを渡す指示が無く、依頼が承認まで覚えられている保証もありません |
| CLAUDE.md に書けば反映されるか | **プロンプトで言うより残りやすいが、設定として効くわけではない。** CLAUDE.md は AI が読む指示で、モデルを切り替える設定ではありません。Codex は CLAUDE.md を読まないので、isdd の「特定のエージェントに依存しない」決まりにも合いません |
| スキルからモデルを指定する一般的な方法 | **エージェント定義ファイルに `model` を書く方法**が、Claude Code・Codex・Gemini CLI・GitHub Copilot・OpenCode で共通です。スキルの標準（agentskills.io）には `model` の項目がありません |

## 1. 今の isdd の作り

- `shared/references/subagent-delegation.md:5` は「汎用のサブエージェントに委譲する」とだけ書いていて、モデルには触れていません。
- 同じ文書の 9 行目に「isdd は特定のエージェント定義ファイルを同梱しない。存在しないエージェント名を指定しない」とあります。
- 設定値（`isdd_settings.py` の `BODY_SETTINGS`）は `reader`・`org`・`workflow` と作業の決まりの項目だけで、モデルの設定はありません。
- 承認の内容を後の段階へ渡す手段は `design_decisions.md` だけです（`spec-design.md:25`）。モデルの希望は、この記録の対象になっていません。

## 2. プロンプトで指定した場合（質問 1）

Claude Code の公式文書では、サブエージェントのモデルは次の順で決まります。

1. 起動するときの `model` 引数。「Claude can pass when it starts the subagent」とあり、渡すかどうかは本体の AI が決めます。**渡せるのは別名（`sonnet`・`opus`・`haiku`・`fable`）だけで、完全なモデル ID は渡せません。** このセッションの Agent ツールでも、`model` の選択肢はこの 4 つでした。
2. エージェント定義ファイルの `model`
3. 環境変数 `CLAUDE_CODE_SUBAGENT_MODEL`
4. 本体の会話のモデル

isdd でプロンプトの指定が効かない理由は次の 4 つです。

- **手順に指示が無い。** isdd の委譲の手順はモデルを渡せと書いていないので、渡すかどうかは本体の AI が覚えているかどうかで決まります。
- **承認までに依頼が流れる。** 要件の問いは、TUI の todo の試しで 35 問ありました。会話が長くなると圧縮され、最初の依頼が落ちることがあります。`design_decisions.md` にも記録されません。
- **サブエージェントが無い環境では切り替わらない。** その場合は同じセッションで `isdd-build` をスキルとして読み込みます。スキルの `model` 項目は、ユーザーが `/名前` で起動したときだけ効きます。公式文書には「When Claude runs the skill, the session keeps its model」とあります。
- **設定で無視されることがある。** `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` や `availableModels` の制限があると、指定しても使われません。

Codex では、プロンプトでモデルを頼む方法が公式文書に書かれています（「request a specific model or reasoning effort in your prompt」）。ただし Codex には、ファイルの値が起動時の指定より優先されるという、Claude Code と逆の順序もあります。公式文書の言い回しは「If a custom agent file sets `model` …, the value in the file takes precedence」です。また 2026 年半ばに、Windows でモデルを指定した起動ができなくなったという報告がコミュニティに出ています。

## 3. CLAUDE.md に書いた場合（質問 2）

- CLAUDE.md は本体の会話に毎回読み込まれ、圧縮されても残ります。そのため、プロンプトで言うより忘れられにくくなります。
- ただし、これは「本体の AI が読んでモデル引数を渡すかもしれない」指示にすぎません。CLAUDE.md でサブエージェントのモデルが決まるという仕組みは、公式文書にありません。指示に従う力が弱い Haiku が本体だと、さらに不確かになります。
- Codex が読むのは AGENTS.md で、そこに書いてもモデルを選べるとは公式文書に書かれていません。
- isdd は CLAUDE.md を読み書きしない決まりです。利用者が自分で書くのは自由ですが、isdd の仕組みとしては頼れません。

## 4. 各エージェントでの定義のしかた（質問 3）

| エージェント | 定義する場所 | モデルの書き方 | 書かなかったとき |
|---|---|---|---|
| Claude Code（サブエージェント） | `.claude/agents/*.md`、`~/.claude/agents/*.md` の先頭の YAML（frontmatter） | `model: sonnet`（別名・完全な ID・`inherit`）。`effort:` も書ける | 本体と同じモデル |
| Claude Code（全体の既定） | `settings.json` の `env` | `CLAUDE_CODE_SUBAGENT_MODEL`。全部を強制するときは `_FORCE=1` を足す | — |
| Claude Code（スキル） | SKILL.md の frontmatter | `model:`。`/名前` で起動したときだけ効く。`context: fork` と `agent:` を付けると、そのスキルを指定したサブエージェントで動かせる | セッションのモデル |
| Codex（サブエージェント） | `.codex/agents/*.toml`、`~/.codex/agents/*.toml` | `model = "…"`、`model_reasoning_effort = "…"` | 親のモデル |
| Codex（全体の既定） | `config.toml` の `[agents]` | `default_subagent_model`、`default_subagent_reasoning_effort` | — |
| Codex（スキル） | SKILL.md（`name` と `description` だけ）と `agents/openai.yaml` | **書けない**（「Skills inherit from the parent」） | 親のモデル |
| Gemini CLI | `.gemini/agents/*.md` | `model:`（既定は `inherit`） | 本体と同じモデル |
| GitHub Copilot | `*.agent.md` の frontmatter | `model:` | 既定のモデル |
| OpenCode | `.opencode/agents/*.md` | `model: anthropic/claude-sonnet-5-5#high` | 親のモデル |
| スキルの標準（agentskills.io） | SKILL.md | **項目が無い**（`name`・`description`・`license`・`compatibility`・`metadata`・`allowed-tools` だけ） | — |

一般的なやり方は「スキルは手順だけを持ち、モデルはエージェント定義ファイルか、エージェントの設定で決める」です。スキルの中でモデルを決められるのは Claude Code の独自の拡張だけで、それもユーザーが自分で起動したときに限られます。

確かめられなかったこと:
- Cursor は、公式文書の URL が別の会社のサイトへ転送されたので読んでいません。
- Gemini CLI の文書には「2026-06-18 に Antigravity CLI に置き換えられた」という注記がありました。
- Copilot の定義ファイルを置くフォルダは、読んだページでは確認できませんでした。

## 5. isdd に入れる場合の案

| 案 | 内容 | 安全に変更できるか | 効果 |
|---|---|---|---|
| A. isdd の設定値にする | `BODY_SETTINGS` に段階ごとのモデル（例: `model.design`・`model.build`・`model.research`）を足し、`docs/isdd_settings.md` に書いてもらう。委譲の手順に「設定値があればモデルを指定して起動する。指定できない環境なら最終報告にそう書く」と書く | 安全。決まりの変更は設定スキルの仕組みの中で済み、エージェントにも依存しない。規則の文は 1〜2 文増える | 中くらい。値は文書に残るので忘れられない。ただし渡すのは AI なので、確実ではない。Claude Code では別名しか渡せない |
| B. isdd-setup にエージェント定義ファイルを作らせる | `.claude/agents/isdd-build.md`（`model:` 付き）や `.codex/agents/isdd-build.toml` を、エージェントが自分の環境に合わせて作る。委譲の手順は「あればその名前で起動する」 | 要注意。今の「エージェント定義ファイルを同梱しない」決まりに触れる。フックと同じ「エージェント自身が作る設定」とみなせるかは、ユーザーが決めること | 大きい。ファイルの `model` は仕組みとして必ず使われる（Claude Code では、起動時の引数が無い限り） |
| C. isdd は変えず、README で案内する | 利用者が `CLAUDE_CODE_SUBAGENT_MODEL` や Codex の `default_subagent_model` を設定する | 安全。isdd の変更が無い | 小さい。全部のサブエージェントが同じモデルになり、段階ごとには分けられない |
| D. SKILL.md の frontmatter に `model` を書く | `isdd-build` などに `model:` を付ける | 安全だが無意味に近い | ほぼ無い。Claude Code だけで、ユーザーが `/名前` で起動したときだけ効く。承認後の自動実行では効かない |

もう一つ注意があります。eval の実行器（`run-claude-code.py`）は Agent ツールを許可していないので、どの案を選んでも今の eval では確かめられません。これはバックログの「サブエージェントを使える実行環境で、承認後の自動実行を確かめる」と同じ課題です。

## 確認事項

1. **次に進める案を選んでください。** 今の isdd には、サブエージェントのモデルを指定する手段がありません。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | isdd の設定値にする（段階ごとのモデルを `docs/isdd_settings.md` に書く） | エージェントに依存しない。確実さは中くらい |
   | A＋B | A を正本にし、実行環境が対応していれば、isdd-setup が設定値からエージェント定義ファイルを作る | 確実になるが、「エージェント定義ファイルを同梱しない」決まりの見直しが要る |
   | C | isdd は変えず、README でエージェントの設定を案内する | 変更は無いが、段階ごとには分けられない |
   | 見送り | 今回は調査だけで終える | — |

   おすすめは A です。理由は二つあります。一つは、isdd の「特定のエージェントに依存しない」決まりの中で収まり、指定が文書に残るので、プロンプトや CLAUDE.md の弱点（忘れられる、Codex で読まれない）が無くなることです。もう一つは、B は確実さが上がる代わりに決まりの見直しが要るので、A で足りないことを確かめてからでも遅くないことです。

   どの案でも、作る前に検討内容を説明し、承認を得てから作業します。

出典:
- [Claude Code: Subagents](https://code.claude.com/docs/en/sub-agents)
- [Claude Code: Skills](https://code.claude.com/docs/en/skills)
- [Claude Code: Model configuration](https://code.claude.com/docs/en/model-config)
- [Agent Skills 仕様](https://agentskills.io/specification)
- [Codex: Subagents](https://developers.openai.com/codex/subagents)
- [Codex: Config reference](https://developers.openai.com/codex/config-reference)
- [Codex: Advanced configuration](https://developers.openai.com/codex/config-advanced)
- [Codex CLI のサブエージェントのモデル指定の不具合報告](https://community.openai.com/t/codex-cli-can-no-longer-spawn-subagents-with-specific-models-or-reasoning/1386290)
- [Codex のサブエージェントの既定モデルの要望 #19482](https://github.com/openai/codex/issues/19482)
- [Gemini CLI: Subagents](https://geminicli.com/docs/core/subagents/)
- [GitHub Copilot: Custom agents configuration](https://docs.github.com/en/copilot/reference/custom-agents-configuration)
- [OpenCode: Agents](https://opencode.ai/docs/agents/)

## 4. ユーザー（2026-12-03 11:45）

組織スキルの設定も読まれる？
また、環境の報告は設計前にできない？

## 5. Claude

> 🔧 `Bash` Find where isdd-spec reads settings and where extensions are searched

# 組織の設定スキルからの読み込みと、環境の報告の時期

確認のため isdd の規則文書を読みました。変更はしていません。

## 1. 組織の設定スキルの値も読まれるか

**読まれます。** 案 A のとおり、モデルの設定を isdd 本体の設定名（`isdd_settings.py` の `BODY_SETTINGS`）として足せば、今の仕組みがそのまま使えます。

- **探す順番:** `isdd_settings.py` は、プロジェクトの `docs/isdd_settings.md` → 組織の設定スキル（部 → 全社の順）→ 既定値、の順に値を探します（`extension-rules.md` の「設定値」の節）。全社の設定スキルに `model.build = sonnet` と書けば、そこから入れた全員のプロジェクトで使われます。
- **固定:** 全社の段で「固定: はい」にすれば、部やプロジェクトでは変えられません。
- **読まれる時期:** `isdd-spec` は、ほかの作業より先にこのスクリプトを実行します。結果は最初の応答の `### 追加スキルと設定値` に貼られます（`skills/isdd-spec/SKILL.md:77-84`）。
- **サブエージェントへの渡し方:** サブエージェントに段階を任せるときは、設定値の表を指示に書きます。サブエージェントも自分でスクリプトを実行し直して、渡された表と同じかを確かめます（`subagent-delegation.md:21`）。

注意点が 2 つあります。

- **環境変数 `ISDD_EXT_NO_USER=1` を付けると、ホームに入れた設定スキルは探されません。** 独立した環境での試用（`docs/manual-check.md`）はこの形なので、組織の設定を試すときはプロジェクトの中に入れる必要があります。
- **モデルの名前はエージェントごとに違います。** Claude Code は `sonnet`、Codex は `gpt-…` という名前を使います。全社の設定に `sonnet` と固定すると、Codex を使う人には意味の無い値になります。組織の設定で決める場合、これが一番大きな設計の論点です（確認事項の 1）。

## 2. 環境の報告は設計の前にできるか

**できます。** 前回の案で「最終報告に書く」としたのは遅すぎました。モデルを指定できるかどうかは、エージェントが開始時に自分の機能を見れば分かることが大半です。

| 開始時に分かること | 分かり方 |
|---|---|
| サブエージェントの機能があるか | 自分が使えるツールを見る |
| 起動時にモデルを渡せるか、渡せる値は何か | ツールの引数を見る。Claude Code の Agent ツールなら `model` の選択肢は `sonnet`・`opus`・`haiku`・`fable` |
| 設定値がその環境で使えない形でないか | 設定値と、渡せる値を比べる。たとえば完全なモデル ID（`claude-sonnet-5`）は、Claude Code の起動時の引数では渡せない |

報告する場所は、最初の応答の `### 追加スキルと設定値` の直後がよいと考えます。設定値の表を出すのと同じ場所なので、手順が 1 つ増えるだけで済みます。また、聞き取りを始める前に、ユーザーが「その環境なら設定を変える」と判断できます。

ただし、開始時には分からないこともあります。

- **エージェント側の設定で、指定が無視される場合。** Claude Code の `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` や `availableModels` の制限があると、指定したモデルは使われません。これを開始時に見抜くには Claude Code 固有の設定を読む必要があり、「特定のエージェントに依存しない」決まりに触れます。
- **実際にどのモデルで動いたか。** Claude Code では、サブエージェントの戻り値にモデル名が出ません。最終報告に書けるのは「どのモデルを指定して起動したか」までです。

## 確認事項

次の 2 つは独立しているので、まとめて伺います（「1A, 2A」のように答えられます）。

1. **組織の設定スキルにどの形で値を書くかを選んでください。** モデルの名前はエージェントごとに違うので、組織でまとめて決めるときの形が問題になります。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 等級で書く（例: `上位`・`標準`・`軽量`）。それぞれのエージェントが、自分のモデルに読み替える（Claude Code なら `opus`・`sonnet`・`haiku`） | エージェントに依存せず、組織全体で 1 つの値を固定できる。ただし、読み替えの対応はエージェントの判断になる |
   | B | モデル名をそのまま書く（自由な文字列） | 書いた名前どおりに指定できる。ただし、エージェントが混ざる組織では固定できない |
   | C | エージェントごとに設定名を分ける（例: `model.build.claude-code`） | 確実だが、isdd の決まり「特定のエージェントを前提にしない」に反する |

   おすすめ: A。組織の設定は、使うエージェントが違う人にも配られるので、どのエージェントでも意味の通る値にする必要があります。B と組み合わせて「等級か、モデル名のどちらかを書ける」形にもできますが、選べる値が増えるぶん、`isdd_settings.py` の値の確かめが複雑になります。

2. **モデルの指定ができるかの報告をいつ出すかを選んでください。**

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 最初の応答の `### 追加スキルと設定値` の直後に出す | 聞き取りの前にユーザーが判断できる。手順は 1 か所増えるだけ |
   | B | 2 回目の確認（設計の判断を選ぶ応答）で出す | 設計の直前なので、話の流れには近い。ただし、聞き取りが終わってから設定を変えることになる |
   | C | 両方で出す | 確実に目に入るが、同じ内容を 2 回書くことになり、規則文書を短く保つ決まりに反する |

   おすすめ: A。設定値の表と同じ場所に出せば、読み手がその場で値と環境を見比べられます。2 回目の確認は設計の案を選ぶ場面と決めているので、別の話を混ぜないほうが選びやすくなります。

## 6. ユーザー（2026-12-03 11:54）

1 A コーディングエージェントは使えるモデルを知っていますか？社内エンドポイントでは使えるモデルが限定されていたり、別の名前が付いています。claude codeだと、環境変数で、opusやsonnetモデルの名前を設定して居ますが、それはclaude codeの中で分かる？
2 C 設計前に言わないと忘れる。別セッションで見れないなど起きるのでは？

## 7. Claude

> 🔧 `Bash` Download model-config docs and grep alias env vars

> 🔧 `Bash` Read the third-party pinning section of model docs

> 🔧 `Bash` Download Codex docs and grep model listing keys

> 🔧 `Bash` Read Codex model catalog and model choice passages

> 🔧 `Bash` Check whether model alias env vars reach the shell

# 調べた結果: モデルの名前を誰が知っているか

確認のため公式文書を読み直し、この Mac の環境変数も見ました。どちらも読み取りだけで、ファイルは変えていません。

## 1. コーディングエージェントは使えるモデルを知っているか

**Claude Code では、プログラム本体は知っていますが、中で動く AI は知らされていません。**

| 情報 | Claude Code のプログラム | 中で動く AI |
|---|---|---|
| 本体のモデルの ID | 知っている | 知っている。毎回の指示文に書かれる（このセッションなら `claude-opus-5-5`） |
| サブエージェントに渡せる別名 | 知っている | 知っている。Agent ツールの選択肢として `sonnet`・`opus`・`haiku`・`fable` が見える |
| 別名が社内のどの名前になるか | 知っている（`ANTHROPIC_DEFAULT_OPUS_MODEL`・`ANTHROPIC_DEFAULT_SONNET_MODEL` などで変換する） | **知らされない** |
| 使ってよいモデルの一覧（管理者の設定 `availableModels`） | 知っている | **知らされない** |

ただし、Claude Code では **AI が知らなくても困りません。** 等級を別名に読み替えて渡せば（上位なら `opus`、標準なら `sonnet`）、社内の名前への変換は Claude Code が環境変数を使って行います。公式文書でも、これらの環境変数は「control what the `sonnet`, `opus`, `haiku`, and `fable` aliases resolve to」と説明されています。社内エンドポイントで別名に名前を割り当てているのは、まさにこの変換のためです。

残る穴は 1 つです。

- **使えない等級を指定したときに気づきにくい。** 管理者の設定で `opus` が許可されていなければ、サブエージェントは許可された同じ系統の新しい版、`CLAUDE_CODE_SUBAGENT_MODEL`、本体のモデル、の順に切り替わります。対話の画面には警告が出ますが、AI からは許可の一覧が見えません。

AI が環境変数を読むこと自体はできます。シェルで `printenv ANTHROPIC_DEFAULT_SONNET_MODEL` を実行すればよく、`settings.json` の `env` に書いた値もシェルに渡る見込みです。ただし、この Mac にはそれらの変数が設定されていなかったので、実際には確かめていません。それに、Claude Code 専用の読み方なので、isdd の手順には書けません。

**Codex には別名の仕組みがありません。** モデルは `gpt-6.2-sol` のような具体的な名前で指定します。社内向けの一覧は、`model_catalog_json` や接続先ごとの `model_catalog_url` で読み込んで、モデルの選択画面に出す仕組みです。その一覧が AI に見えるかどうかは、公式文書に書かれていません。つまり Codex では、AI が「上位は社内のどの名前か」を自分では決められない見込みが高いです。

### 1A をどう作るか

等級で書く案（1A）はそのままにして、等級をモデル名に読み替える手段を次の 3 段にします。

1. **別名の仕組みがあるエージェント**（Claude Code）は、等級を別名に読み替える。社内の名前への変換はエージェント自身の設定に任せる。
2. **別名の仕組みが無いエージェント**（Codex など）は、組織の環境情報を書く追加スキル（`isdd-ext-*` の種類 `environment`）に書かれた対応表を使う。たとえば「Codex: 上位 = 社内名 A、標準 = 社内名 B」のように書いておく。プロキシや TLS 検査と同じ「その組織の環境の知識」なので、今ある仕組みに収まります。isdd 本体はモデル名を持たないので、「特定のエージェントに依存しない」決まりも守れます。
3. **どちらも無いときは**、設計の前に「等級を読み替えられない」と報告する（下の 2 の報告に含める）。

## 2. 報告を 2 回出す（2C）

ご指摘のとおりです。最初の応答で出すだけでは、聞き取りが長くなると流れてしまいます。設計を任されるサブエージェントや別のセッションは、会話を見られません。

前回「C は同じ内容を 2 回書くので、規則文書を短く保つ決まりに反する」と書いたのは誤りでした。その決まりでは、手順でやることを言う 1〜2 文は、使う場所ごとに書いてよいとされています。

2 回の報告の役割は次のように分けます。

| 時期 | 出すこと | 残る場所 |
|---|---|---|
| 最初の応答（設定値の表の直後） | サブエージェントがあるか、モデルを渡せるか、等級をどう読み替えるか（別名、追加スキルの対応表、読み替えられない） | 会話だけ |
| 2 回目の確認（設計の判断を選ぶ応答） | 段階ごとに、どの等級をどのモデル（別名や社内名）で起動するか。読み替えられない段階があれば、それも書く | `design_decisions.md` にも書く |

ファイルに書く先として `design_decisions.md` を挙げたのは、`spec-design.md:25` が、承認の内容を空の文脈で始まる作業者（サブエージェントや別のセッション）に渡す手段を「このファイルだけ」と決めているからです。設計・実装・実装後レビューを任されるサブエージェントは、ここを読めばどのモデルで動くはずだったかが分かります。

## 確認事項

次の 2 つは独立しているので、まとめて伺います（「1A, 2A」のように答えられます）。

1. **別名の仕組みが無いエージェント（Codex など）で、等級を社内のモデル名に読み替える対応表をどこに置くか、選んでください。** Claude Code では別名と環境変数で変換できるので、この問いは Codex などを使う人のためのものです。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 組織の環境情報の追加スキル（種類 `environment`）の本文に、エージェントごとの対応表を書く | 今ある仕組みに収まる。isdd 本体はモデル名を持たない。対応表は組織が `isdd-extension` で作る |
   | B | 組織の設定値として、等級ごとに名前を入れる設定名（例: `model.tier.上位`）を足す | `isdd_settings.py` で値を確かめられ、固定もできる。ただし、使うエージェントが混ざる組織では 1 つの値に決められない |
   | C | 対応表を持たず、開始時にユーザーへ毎回聞く | 仕組みは増えないが、プロジェクトごとに同じことを聞かれる |

   おすすめ: A。社内の名前はエージェントごとに違い、組織の環境の知識にあたります。プロキシや TLS 検査と同じ置き場所にすれば、新しい仕組みを作らずに済みます。B は、組織で使うエージェントが 1 種類と決まっている場合には向いています。

2. **2 回目の報告の内容をどのファイルに書くか、選んでください。** 会話だけでは、サブエージェントや別のセッションが読めないためです。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 変更のディレクトリの `design_decisions.md` に、段階・等級・起動するモデル・読み替えの出どころの表を足す | 承認の内容を渡すファイルが 1 つのままで済む。設計・実装を任されるサブエージェントは、もともとこのファイルを読む |
   | B | プロジェクトの `docs/isdd_settings.md` に書く | 変更の作業をまたいで残る。ただし、このファイルは「設定値を入れるだけ」の決まりで、環境を確かめた結果を書く場所ではない |
   | C | 新しいファイルを作る | 役割ははっきりするが、サブエージェントに読ませるファイルが 1 つ増える |

   おすすめ: A。「承認の内容を渡す手段はこのファイルだけ」という今の決まりに合います。モデルの割り当ても、2 回目の確認でユーザーが見て承認する内容なので、同じファイルに置くのが自然です。

出典:
- [Claude Code: Model configuration（別名を変える環境変数、`availableModels`、third-party deployments の節）](https://code.claude.com/docs/en/model-config)
- [Claude Code: Subagents（Choose a model）](https://code.claude.com/docs/en/sub-agents)
- [Codex: Subagents（Choosing models and reasoning）](https://developers.openai.com/codex/subagents)
- [Codex: Config reference（`model_catalog_json`、`model_providers.<id>.model_catalog_url`）](https://developers.openai.com/codex/config-reference)

## 8. ユーザー（2026-12-03 11:59）

1 A
2 A

## 9. Claude

> 🔧 `Bash` Read settings table, design decisions format, and extension authoring sections

> 🔧 `Read` /Users/notfolder/.claude/estimate-log.md

> 🔧 `Bash` Find similar rule-document rows in the estimate log

> 🔧 `Bash` Check heading rules for environment extension skills

# 決まった方針と、実装する場合の変更内容

1A（対応表は組織の環境情報の追加スキルに置く）と 2A（2 回目の報告は `design_decisions.md` に書く）で進める前提で、変更する箇所を洗い出しました。まだ何も変えていません。

## 決まった仕組み

```mermaid
flowchart TD
    S["設定値: 段階ごとの等級<br/>（プロジェクト → 組織の設定スキル → 既定値）"] --> R1["1 回目の報告（最初の応答）<br/>サブエージェントがあるか・モデルを渡せるか・等級の読み替え方"]
    R1 --> R2["2 回目の報告（設計の判断を選ぶ応答）<br/>段階ごとに起動するモデル"]
    R2 --> D["design_decisions.md に表で書く"]
    D --> SA["設計・実装・実装後レビューのサブエージェントを、表のモデルで起動"]
    M1["別名の仕組みがあるエージェント（Claude Code）<br/>等級 → opus / sonnet / haiku。社内の名前への変換は環境変数に任せる"] --> R1
    M2["別名の仕組みが無いエージェント（Codex など）<br/>環境情報の追加スキルの対応表を使う"] --> R1
```

## 変更する箇所

| 変更 | 内容 | 安全に変更できるか | 効果 |
|---|---|---|---|
| 設定名を足す | `isdd_settings.py` の `BODY_SETTINGS` と `extension-rules.md` の表に、段階ごとの等級を足す（下の確認事項 2）。選べる値は `本体と同じ` / `上位` / `標準` / `軽量`、既定値は `本体と同じ` | 安全。既定値が今の動き（本体のモデルを引き継ぐ）と同じなので、設定しない人の動きは変わらない | 組織の設定スキルとプロジェクトで等級を決められ、組織の段で固定もできる |
| 対応表の節を足す | 環境情報の追加スキル（種類 `environment`）に、省いてもよい節 `## モデルの等級`（列: エージェント / 上位 / 標準 / 軽量 / 出典と確認日）を足す。`extension-authoring.md` に書き方を、`isdd_ext_check.py` に表の形の確かめを足す | 安全。省いてよい節なので、今ある追加スキルは不合格にならない | Codex などで、等級を社内のモデル名に読み替えられる |
| 1 回目の報告 | `isdd-spec` の SKILL.md の開始の手順（設定値の表を貼る所）に 1〜2 文を足す。等級が `本体と同じ` 以外なら、同じ応答で、サブエージェントの有無・モデルを渡せるか・等級ごとの読み替え先を報告する | 安全。規則は増えるが、その手順でやることを言う短い文なので、スリム化の決まりの範囲 | 聞き取りの前にユーザーが環境の問題に気づける |
| 2 回目の報告と記録 | `spec-design.md` の設計の判断を選ぶ手順で、段階ごとのモデルを同じ応答に出し、`design_decisions.md` に行を足す | 安全 | サブエージェントや別のセッションでも、どのモデルで動かすはずだったかが分かる |
| 起動するときの指示 | `subagent-delegation.md` に「`design_decisions.md` のモデルでサブエージェントを起動する。指定できなければ最終報告に書く」を足す。調査を任せるときは設定値の等級を使う | 安全 | 実際にモデルを指定して起動する |
| テストと複製 | `test_isdd_settings.py` と `test_isdd_ext_check.py` にテストを足し、`tests/README.md` の対応表に行を足す。`build_skills.py` で複製し、`test_pythons.sh` で複数の版の Python を通す | 安全 | 形の決まりをスクリプトで確かめられる |

対象外にするもの:
- **`isdd-reverse-engineering` のコード解析の委譲。** 調査の等級は使いますが、`design_decisions.md` が無い手順なので、1 回目の報告だけにします。
- **版の更新と公開。** 今回は含めません。

## 確かめ方

- **eval（Haiku）で確かめること:** 等級を設定した fixture で、1 回目の報告が出るかを見る新しい場面を作り、5 回回します。開始の手順が変わるので、今ある開始の場面も変更の前後で 5 回ずつ回して比べます。
- **eval で確かめられないこと:** eval の実行器は Agent ツールを許可していないので、実際にモデルを渡して起動するかは確かめられません。代わりに、独立した作業フォルダ（`/Users/Shared/isdd-try/` の下）で Agent ツールを許可した無人実行を 1 回行い、会話記録の Agent ツールの呼び出しに `model` が入っているかを見ます。この形の確かめは、今回が初めてです。

## 見積もり

`~/.claude/estimate-log.md` のルールに従って出しました（単位は分。期待値 = (楽観値 + 4 × 最頻値 + 悲観値) ÷ 6）。

| 作業 | 種類 | 楽観 / 最頻 / 悲観 | 期待値 |
|---|---|---|---|
| スクリプトとテスト | 実装 | 10 / 15 / 30 | 17 |
| 規則文書 5〜6 本 | 実装 | 10 / 15 / 30 | 17 |
| 複製と複数の版の Python でのテスト | 実行 | 3 / 5 / 10 | 6 |
| 変更前の状態の測定（開始の場面 × 5 回） | 実行 | 10 / 15 / 25 | 16 |
| 変更後の評価（新しい場面と開始の場面 × 5 回、3〜4 本並行） | 実行 | 15 / 25 / 45 | 27 |
| Agent ツールを許可した無人実行 1 回 | 実行 | 5 / 10 / 20 | 11 |
| 手戻り（落ちた場面の直しと回し直し） | 手戻り | 10 / 20 / 60 | 25 |
| 合計 | | | **約 2 時間** |

手戻りの悲観値を最頻値の 3 倍にしたのは、Haiku が新しい報告の手順を守るかどうかが、回してみるまで分からないためです。2026-12-02 の規則文書の変更では、全場面を 1 回回しただけでは見えない合格率の低下があとで見つかりました。

似た作業の実績（2026-11-29 の設定値の仕組みの追加、2026-12-02 の規則文書の変更と評価）は、比が 0.24〜1.05 でした。評価と手戻りが入る作業は 1.0 前後なので、**1.5〜2 時間**を見込みます。作業を始めるときに、終了の時刻を時計の時刻で報告します。

## 確認事項

次の 2 つは独立しているので、まとめて伺います（「1A, 2A」のように答えられます）。

1. **上の内容で実装に進めてよいか、決めてください。** 今は調査の段階で、ファイルは変えていません。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 上の表の全部を実装し、eval と無人実行 1 回で確かめる | 約 1.5〜2 時間。規則文書の合計バイト数の前後をコミットメッセージに書く |
   | B | まず Agent ツールを許可した無人実行だけを行い、今の isdd で本体の AI がモデルを渡すかを確かめてから決める | 約 10 分。「プロンプトで言えば効くか」という最初の質問への実測の答えになる |
   | C | 今は実装せず、バックログに方針だけを書く | 変更は `.history/BACKLOG.md` だけ |

   おすすめ: A。B で分かるのは「指示が無いときに渡すかどうか」です。どちらの結果でも、手順に書かなければ確実にならないので、A の結論は変わりません。A の中で、変更後の無人実行として同じことを確かめます。

2. **設定名の数を選んでください。** 最初のご依頼は「実装エージェントや調査エージェントのモデルを指定したい」でした。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 段階ごとに 4 つ: `model.design`（設計）・`model.build`（実装）・`model.review`（実装後レビュー）・`model.research`（外部仕様・ライブラリ・既存コードの調査） | 段階ごとに等級を変えられる（例: 実装だけ上位、調査は軽量）。設定の表は 4 行増える |
   | B | 2 つ: `model.build`（設計・実装・レビューをまとめる）・`model.research`（調査） | 表は短いが、設計とレビューだけを上位にする、ということはできない |
   | C | 1 つ: `model.subagent`（すべてのサブエージェント） | いちばん単純だが、エージェントの設定（`CLAUDE_CODE_SUBAGENT_MODEL` など）でできることとほぼ同じになる |

   おすすめ: A。調査は軽いモデル、実装と設計は強いモデル、のように段階で分けることが、この機能の目的そのものです。既定値が `本体と同じ` なので、使わない人には表の行が増える以外の影響がありません。

## 10. ユーザー（2026-12-03 12:03）

isdd-reverse-engineering のコード解析の委譲について、詳細を出して

## 11. Claude

> 🔧 `Bash` Outline the reverse-engineering skill and its delegation points

> 🔧 `Read` /Users/notfolder/Documents/isdd/skills/isdd-reverse-engineering/SKILL.md

> 🔧 `Read` /Users/notfolder/Documents/isdd/skills/isdd-reverse-engineering/SKILL.md

# isdd-reverse-engineering のコード解析の委譲

`skills/isdd-reverse-engineering/SKILL.md` を読み直しました。ファイルは変えていません。

## 今の作り

```mermaid
flowchart TD
    A["開始の確認<br/>追加スキルと設定値の表を最初の応答に貼る"] --> B["ステップ 1: コード解析<br/>大きい場合だけサブエージェントに任せる"]
    B --> C["解析結果をユーザーに示して直す"]
    C --> D["ステップ 2〜5: 逆引きの提案とインタビュー<br/>（同じセッションで行う）"]
    D --> E["ステップ 6: 正本の確定"]
    E --> F["ステップ 7: 対応表の作成"]
    F --> G["セルフレビューと報告"]
```

- **サブエージェントを使うのはステップ 1 だけです。** `SKILL.md:91` の「コードベースが大きい場合は `references/subagent-delegation.md` に従って委譲する」の 1 か所で、任せる内容は次の 6 項目のまとめです。
  - ディレクトリ構成とファイルの役割
  - 言語・フレームワーク・ライブラリ
  - クラス・関数の一覧と依存関係
  - データモデル
  - 外部システム連携
  - バッチ・ジョブ・イベント処理
- **小さいコードベースでは任せず、本体が自分で読みます。** 「大きい」の基準は書かれておらず、本体の判断です。
- **ステップ 2 以降はすべて同じセッションで進みます。** `isdd-spec` のように、承認のあとに段階ごとサブエージェントへ任せる流れはありません。
- **設計の判断を選ぶ確認（2 回目の確認）がありません。** そのため `design_decisions.md` も作りません。
- **委譲は開始の確認の直後に行われます。** 設定値の表を貼る最初の応答と、ステップ 1 の委譲のあいだに、聞き取りが挟まりません。必須の設定値が未設定のときも、聞くのはステップ 1 の結果を示す応答です（`SKILL.md:77`）。
- **区切りでセッションの切り替えを勧めています。** ステップ 6 と 7 の区切りで、新しいセッションに切り替えることを勧めています（`SKILL.md:209`）。ステップ 7 は委譲しないので、切り替えたあとにモデルの設定は使いません。

## 「1 回目の報告だけ」にした理由

`isdd-spec` で 2 回の報告とファイルへの記録が要るのは、最初の応答から設計のサブエージェントを起動するまでに長い聞き取りがあって、指定を忘れるからでした。また、起動するのが別の文脈のサブエージェントや別のセッションだからでした。

逆引きでは、報告した直後に同じセッションが委譲するので、この問題が起きません。

| 観点 | isdd-spec | isdd-reverse-engineering |
|---|---|---|
| 報告から委譲までのあいだ | 要件の聞き取りの全部（試しでは 35 問） | 無い（同じ応答か次の応答） |
| 委譲する段階 | 設計・実装・実装後レビュー・調査 | コード解析だけ |
| 使う設定名 | `model.design`・`model.build`・`model.review`・`model.research` | `model.research` だけ |
| 委譲するかどうか | サブエージェントがあれば必ず任せる | コードベースが大きいときだけ任せる |
| 記録する場所 | `design_decisions.md` | 無い |

## 変える場合の中身

足すのは `isdd-reverse-engineering/SKILL.md` の 2 か所で、どちらも短い文です。

1. **開始の確認（72〜78 行目の箇条書き）に 1 文を足す。** 「設定値 `model.research` が `本体と同じ` 以外なら、同じ応答で、サブエージェントの有無・モデルを渡せるか・等級の読み替え先を報告する」。
2. **ステップ 1 の委譲（91 行目）に 1 句を足す。** 「委譲するときは `model.research` の等級のモデルで起動する」。

読み替えの規則（別名か、環境情報の追加スキルの対応表か）は、`isdd-spec` と同じく `subagent-delegation.md` に書きます。この文書は逆引きのスキルにも複製されるので、置き場所は 1 か所で済みます。

残る点が 2 つあります。

- **任せなかったときに、設定が使われたかが分からない。** コードベースが小さく本体が自分で読んだ場合、設定した等級は使われません。今の案では、どちらだったかがどこにも残りません。
- **軽いモデルにすると解析の質が下がるおそれがある。** ただし、ステップ 1 の結果は「ユーザーに示して誤りを直す」手順があるので、見落としはそこで拾える作りです。

もう一つ、今回の範囲の外ですが、気づいたことを報告します。ステップ 7（対応表の作成）も、既存コードの関数やクラスを全部読む重い作業ですが、今は委譲の対象になっていません。モデルの設定とは別の変更（委譲する範囲を広げること）なので、今回の作業には入れていません。

## 確認事項

1. **逆引きのスキルでモデルの設定をどこまで扱うか、選んでください。** 逆引きのスキルでサブエージェントを使うのは、ステップ 1 のコード解析（大きいコードベースのときだけ）の 1 か所です。報告の直後に同じセッションが委譲するので、`isdd-spec` のような指定の忘れは起きにくい作りです。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 開始の確認での報告と、ステップ 1 の委譲で `model.research` を使う。加えて、セルフレビューの報告に「コード解析を委譲したか、どのモデルで起動したか」を 1 行書く | 等級が使われたかどうかが最終の報告に残る。規則の文は 3 か所で、それぞれ 1 文 |
   | B | 開始の確認での報告と、ステップ 1 の委譲だけ（前回の案のとおり） | 規則の文は 2 か所。小さいコードベースで等級が使われなかったことは、どこにも残らない |
   | C | 逆引きのスキルは対象にしない | 変更は無い。逆引きのコード解析は、本体のモデルを引き継いだまま |

   おすすめ: A。前回ご指摘いただいた「別のセッションでは見られない」という問題は、逆引きでは委譲の時点では起きません。それでも、セッションの切り替えを勧めている作りなので、最後に「委譲したか、どのモデルだったか」を報告に書けば、あとから確かめられます。増えるのは 1 文だけです。

## 12. ユーザー（2026-12-03 12:21）

1 Aですが、researchと別の設定の方が良いのでは？

## 13. Claude

> 🔧 `Bash` List every place isdd delegates work to subagents

# 調査とコード解析を別の設定にするか

isdd の中でサブエージェントに任せている箇所を全部洗い出して、比べました。

## 委譲している箇所

| スキル | 箇所 | 読むもの | 結果の使い道 |
|---|---|---|---|
| isdd-spec | 外部連携の調査（`spec-external.md:46`） | 外部の公式仕様、ライブラリの情報（インターネット） | 調査レポート。ライブラリの採否の案の材料 |
| isdd-spec | 技術選定の調査（`spec-design.md:21`） | 候補の技術の公式情報（インターネット） | 技術選定の案の材料 |
| isdd-reverse-engineering | ステップ 1 のコード解析（`SKILL.md:91`） | 手元の既存コード（大量） | 正本（要件定義書・設計書）を書く土台 |

ほかの委譲は、設計・実装・実装後レビューという段階そのものを任せるもので、`model.design`・`model.build`・`model.review` で扱います。

## 評価

**別の設定にするほうがよいと考えます。** 理由は 3 つです。

- **読むものが違う。** 調査はインターネットの文書を読んで、保守の状況やライセンスを判断する作業です。コード解析は手元の大量のコードから、構成・依存・データモデルを漏れなく抜き出す作業です。向いているモデルの条件（判断の確かさか、大量に読めることと費用か）が違います。
- **誤りの影響が違う。** 調査の結果は、ユーザーが選ぶ案の材料にとどまります。コード解析の結果は正本の土台になるので、抜けがあれば要件定義書と設計書に残ります。「調査は軽量、コード解析は上位」と分けたくなる場面が普通にあります。逆に、コードが大きく費用を抑えたいので、コード解析だけ軽量にする場面もあります。
- **スキルではなく、読むもので名前を付けられる。** 名前を `model.analysis`（既存コードの解析）にすれば、将来ほかの所でコードを読む作業を任せたとき（上で触れたステップ 7 の対応表づくりや、isdd-spec の変更フローでの既存コードの調べ）にも、同じ設定を使えます。

反対の材料もあります。

- **設定の表が 5 行になる。** 読む人が区別を理解する必要があります。ただし既定値は `本体と同じ` で、使わない人には影響がありません。
- **分けたいという実際の要望は、まだ確かめていない。** 社内で使うときに本当に別の等級を選ぶかは、使ってみるまで分かりません。それでも、あとから 1 つを 2 つに分けると、組織の設定スキルとプロジェクトの設定ファイルを書き換えてもらう必要があります。分けるなら、最初に分けておくほうが利用者の手間は少なくなります。

## 分けた場合の設定名

| 設定名 | 内容 | 使うスキル |
|---|---|---|
| `model.design` | 設計の段階 | isdd-spec |
| `model.build` | 実装の段階 | isdd-spec（isdd-build に任せる） |
| `model.review` | 実装後レビューの段階 | isdd-spec（isdd-build に任せる） |
| `model.research` | 外部の文書の調査（公式仕様、ライブラリ、技術選定の候補） | isdd-spec |
| `model.analysis` | 既存コードの解析 | isdd-reverse-engineering |

選べる値は、すべて `本体と同じ` / `上位` / `標準` / `軽量` で、既定値は `本体と同じ` です。

報告の範囲も分かれます。isdd-spec の 1 回目の報告では `model.analysis` に触れず、逆引きのスキルの開始の確認では `model.analysis` だけを報告します。見積もりの増え方は、設定名 1 つと説明の 1 行ぶんで数分です。

前の問い 1 は A（開始の確認での報告、ステップ 1 の委譲、セルフレビューの報告に 1 行）で承りました。そこで使う設定名を、下の問いで決めてください。

## 確認事項

1. **逆引きのコード解析に使う設定名を選んでください。**

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | `model.analysis`（既存コードの解析）を新しく作り、`model.research` は外部の文書の調査だけにする | 調査とコード解析で別の等級を選べる。将来コードを読む作業を任せる所にも同じ名前を使える。設定は 5 つ |
   | B | `model.research` を共用する（前回の案） | 設定は 4 つ。インターネットの調査とコード解析を同じ等級にしかできない |
   | C | スキルの名前で `model.reverse` を作る | 分けられるが、ほかのスキルでコードを読む作業を任せたときに名前が合わなくなる |

   おすすめ: A。読むものと誤りの影響が違うので、等級を分けたい場面が普通にあります。名前を作業の種類で付けておけば、委譲する範囲を広げたときにもそのまま使えます。

   この答えで設定名が決まれば、前回の問い（実装に進めるか）に戻ります。

## 14. ユーザー（2026-12-03 12:24）

1 A

## 15. Claude

# model.analysis を分けることに決まりました

設定名は次の 5 つです。

| 設定名 | 内容 | 使うスキル |
|---|---|---|
| `model.design` | 設計の段階 | isdd-spec |
| `model.build` | 実装の段階 | isdd-spec（isdd-build に任せる） |
| `model.review` | 実装後レビューの段階 | isdd-spec（isdd-build に任せる） |
| `model.research` | 外部の文書の調査（公式仕様、ライブラリ、技術選定の候補） | isdd-spec |
| `model.analysis` | 既存コードの解析 | isdd-reverse-engineering |

選べる値はすべて `本体と同じ` / `上位` / `標準` / `軽量` で、既定値は `本体と同じ` です。

2 つ前に伺った「設定名の数」は答えをいただいていませんが、段階ごとに分ける案（4 つの案に `model.analysis` を足した 5 つ）を選んでいただいたものとして扱います。違っていれば教えてください。

## これまでに決まったこと

| 項目 | 決まったこと |
|---|---|
| 設定値の形 | 等級（`上位` / `標準` / `軽量`）で書く。組織の設定スキルでも決められ、組織の段で固定もできる |
| 等級の読み替え | Claude Code のように別名の仕組みがあるエージェントは別名に読み替え、社内の名前への変換はエージェント自身の環境変数に任せる。別名の仕組みが無いエージェントは、組織の環境情報の追加スキル（種類 `environment`）の節 `## モデルの等級` の対応表を使う |
| 報告の時期 | isdd-spec では、最初の応答と、設計の判断を選ぶ応答の 2 回 |
| 記録の場所 | isdd-spec の 2 回目の報告の内容を `design_decisions.md` に書き、設計・実装・実装後レビューのサブエージェントはそこを読む |
| 逆引きのスキル | 開始の確認で `model.analysis` を報告し、ステップ 1 のコード解析を委譲するときにその等級で起動する。セルフレビューの報告に「委譲したか、どのモデルで起動したか」を 1 行書く |

## 実装する場合の変更と見積もり

変更する箇所は前回の表のとおりです。そこに、`model.analysis` の設定名と、`isdd-reverse-engineering/SKILL.md` の 3 か所（開始の確認、ステップ 1、セルフレビュー）が加わります。

見積もりは前回の約 2 時間に、逆引きのスキルの変更と、その開始の場面の評価（変更前と変更後を 5 回ずつ）の約 15 分を足して、**約 1.5〜2.5 時間**です。作業を始めるときに、終了の時刻を時計の時刻で報告します。

## 確認事項

1. **上の内容で実装に進めてよいか、決めてください。** 今は調査の段階で、ファイルは変えていません。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 全部を実装し、eval（Haiku、変更前と変更後を 5 回ずつ）と、Agent ツールを許可した無人実行 1 回で確かめる。コミットまで行い、版の更新と公開はしない | 約 1.5〜2.5 時間。規則文書の合計バイト数の前後をコミットメッセージに書く |
   | B | まず Agent ツールを許可した無人実行だけを行い、今の isdd で本体の AI がモデルを渡すかを確かめてから決める | 約 10 分。最初の質問「プロンプトで言えば効くか」への実測の答えになる |
   | C | 今は実装せず、決まったことを `.history/BACKLOG.md` に書いておく | 変更はバックログだけ |

   おすすめ: A。B の結果がどちらでも、手順に書かなければ確実にならないので、実装するという結論は変わりません。B で確かめることは、A の中で変更後の無人実行として確かめます。

## 16. ユーザー（2026-12-03 12:27）

1 A

## 17. Claude

> 🔧 `Bash` Check time, eval memory notes, and eval directory layout

> 🔧 `Bash` Find baseline eval approach and runner options

> 🔧 `Bash` List eval tasks for spec and reverse-engineering

> 🔧 `Bash` Read the extension/settings eval task definitions

> 🔧 `Bash` Read eval runner header and options

ここから実装に入ります。まず、変更前の状態を別の作業フォルダで測る準備をしています。

> 🔧 `Bash` Get scene IDs and the settings fixture layout

Measure the baseline in a separate worktree (5 runs in parallel).

> 🔧 `Bash` Create baseline worktree and launch 5 baseline eval runs

> 🔧 `Bash` Check baseline eval processes are running

> 🔧 `Bash` Find a Python interpreter that has PyYAML

> 🔧 `Bash` Search other Python installs and past usage for PyYAML

> 🔧 `Bash` Relaunch 5 baseline eval runs with PyYAML via uv

> 🔧 `Bash` Wait 2 minutes before first eval progress check

> 🔧 `Bash` Read settings script definitions and validation

> 🔧 `Bash` Find how tests cover the body settings table

> 🔧 `Read` /Users/notfolder/Documents/isdd/shared/scripts/isdd_ext_check.py

> 🔧 `Bash` Read schema building and output code

> 🔧 `Read` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Bash` Locate resolve function and result structure

> 🔧 `Read` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

スクリプトに、モデルの等級の設定と、追加スキルの対応表を読む処理を足しています。

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Read` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_settings.py

> 🔧 `Bash` Run settings script on a fixture and its unit tests

> 🔧 `Bash` Run settings tests via discovery and view test runner

> 🔧 `Read` /Users/notfolder/Documents/isdd/tests/test_isdd_settings.py

> 🔧 `Bash` Check JSON output fields and test file end

> 🔧 `Bash` Read the last tests in the settings test file

Add the tests.

> 🔧 `Edit` /Users/notfolder/Documents/isdd/tests/test_isdd_settings.py

> 🔧 `Bash` Run settings unit tests

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_ext_check.py

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_ext_check.py

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_ext_check.py

> 🔧 `Bash` Check baseline eval progress and errors

> 🔧 `Bash` Wait 15 minutes before next eval check

Update the ext_check docstring and add tests.

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/scripts/isdd_ext_check.py

> 🔧 `Bash` Read ext_check test helpers

> 🔧 `Bash` Read ext_check test class helpers and last test

> 🔧 `Bash` Read end of ext_check tests

> 🔧 `Edit` /Users/notfolder/Documents/isdd/tests/test_isdd_ext_check.py

> 🔧 `Bash` Run ext_check unit tests

> 🔧 `Bash` Find settings rows in the tests mapping table

> 🔧 `Edit` /Users/notfolder/Documents/isdd/tests/README.md

規則文書を変えます。変更前の規則文書の合計は 326,566 バイトです。

> 🔧 `Bash` Read the final report template

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/references/final-report.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/references/extension-rules.md

> 🔧 `Bash` Show which skills receive which shared references

> 🔧 `Bash` Fix cross-skill reference and read extension authoring rules

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/references/extension-authoring.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/references/subagent-delegation.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/references/subagent-delegation.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/references/subagent-delegation.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/shared/references/spec-design.md

isdd-spec と逆引きのスキルの SKILL.md を変えています。

> 🔧 `Read` /Users/notfolder/Documents/isdd/skills/isdd-spec/SKILL.md

> 🔧 `Read` /Users/notfolder/Documents/isdd/skills/isdd-spec/SKILL.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/skills/isdd-spec/SKILL.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/skills/isdd-spec/SKILL.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/skills/isdd-reverse-engineering/SKILL.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/skills/isdd-reverse-engineering/SKILL.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/skills/isdd-reverse-engineering/SKILL.md

> 🔧 `Bash` Rebuild skill copies, measure bytes, run all unit tests

> 🔧 `Bash` Show the failing unit test details

> 🔧 `Bash` Fix cross-skill reference and rerun all unit tests

> 🔧 `Bash` Check eval env isolation and fixture contents

> 🔧 `Bash` Read existing fixture extension skills to copy format

Create the new eval scene fixtures.

> 🔧 `Bash` Create model-tier fixture and verify script output

> 🔧 `Bash` Fix table separator bug and strengthen its test

> 🔧 `Bash` Create reverse fixture and two new eval scene definitions

> 🔧 `Bash` Check task registration and baseline progress

> 🔧 `Bash` Read the task file completeness check

> 🔧 `Bash` Read the auto-run eval scene and start multi-Python tests

> 🔧 `Bash` Prepare isolated folder for the Agent-tool trial run

> 🔧 `Bash` Check how previous Agent-tool trials were run

> 🔧 `Bash` Find records of the previous delegation trials

> 🔧 `Bash` Search the repo for the previous delegation trial notes

> 🔧 `Bash` Inspect the existing delegation measurement harness

> 🔧 `Bash` Read delegation harness README and options

> 🔧 `Bash` Read the delegation harness invocation code

> 🔧 `Write` /private/tmp/claude-501/-Users-notfolder-Documents-isdd/250808e5-7d14-4473-a737-e4df09a8854a/scratchpad/model_trial.py

> 🔧 `Bash` Check helper, baseline progress, multi-Python test log

> 🔧 `Bash` Confirm Python tests and launch the Agent-tool trial

> 🔧 `Bash` Review the rule document diff

> 🔧 `Bash` Check baseline completion count

> 🔧 `Bash` Wait until baseline eval processes finish

> 🔧 `Write` /private/tmp/claude-501/-Users-notfolder-Documents-isdd/250808e5-7d14-4473-a737-e4df09a8854a/scratchpad/agg.py

> 🔧 `Bash` Aggregate baseline results so far

> 🔧 `Bash` Wait for baseline eval to finish

変更前の測定は、最後の場面（逆引きのスキルの場面）が残っています。終わるのを待っています。

> 🔧 `Bash` Fallback wait of 10 minutes for progress check

> 🔧 `Bash` Block until baseline finishes, then aggregate

変更前は 25 回中 23 回が合格でした。変更後の測定（既存の 5 場面と新しい 2 場面を、それぞれ 5 回）を始めます。

> 🔧 `Bash` Launch 5 post-change eval runs

> 🔧 `Bash` Check the Agent-tool trial's first turn

> 🔧 `Bash` Inspect design decisions and subagent calls in the trial

> 🔧 `Bash` Launch control trial without model settings

> 🔧 `Bash` Wait for post-change evals and control trial to finish

> 🔧 `Bash` Block until evals and trial finish, then aggregate

> 🔧 `Bash` Check post-change eval progress

> 🔧 `Bash` Show why reverse-engineering scene failed

> 🔧 `Bash` Inspect the technical constraints section in a failed run

> 🔧 `Bash` Compare first responses of failed and baseline runs

> 🔧 `Bash` Wait for remaining evals to finish

> 🔧 `Bash` Aggregate post-change results and control trial

> 🔧 `Bash` Inspect model-analysis scene failures

> 🔧 `Bash` Read how passing runs worded the model report

> 🔧 `Bash` Hide default model rows and clarify table label in script

> 🔧 `Bash` Reword tier mapping rules and move self-review line to completion criteria

> 🔧 `Bash` Rerun affected evals and launch a Sonnet-main trial

> 🔧 `Bash` Wait for the rerun evals and aggregate

> 🔧 `Bash` Fallback 20-minute wait for progress check

> 🔧 `Bash` Block until the rerun evals finish

> 🔧 `Bash` Check rerun results and Sonnet trial so far

> 🔧 `Bash` Check Sonnet trial records and final checker

> 🔧 `Bash` Wait for the last rerun scene and aggregate

> 🔧 `Bash` Inspect remaining failures and alias usage

> 🔧 `Bash` Move the delegation line to the final-report step and rerun

> 🔧 `Bash` Find backlog sections and the subagent item

> 🔧 `Read` /Users/notfolder/Documents/isdd/.history/BACKLOG.md

> 🔧 `Bash` Wait for the second fix rerun and aggregate

> 🔧 `Bash` Read final responses of the second rerun

> 🔧 `Bash` Revert to the completion-criteria placement and rerun tests

コミットの準備をしています。規則文書の合計は 326,566 から 331,701 バイトに増えました（+5,135 バイト、+1.6%）。バックログを更新します。

> 🔧 `Edit` /Users/notfolder/Documents/isdd/.history/BACKLOG.md

> 🔧 `Edit` /Users/notfolder/Documents/isdd/.history/BACKLOG.md

> 🔧 `Bash` Create branch and stage the change set

> 🔧 `Bash` Commit the change on the feature branch

> 🔧 `Bash` Remove the baseline worktree and view estimate log tail

> 🔧 `Bash` Append the estimate-vs-actual row to the log

# サブエージェントのモデル指定: 実装結果

実装はブランチ `subagent-model-tier` にコミットしました（`e4f3efb`）。push、版の更新、公開はしていません。作業時間は 12:27〜13:20 で、見込み（14:30 ごろ）より早く終わりました。

## 入ったもの

| 変更 | 内容 |
|---|---|
| 設定値 | `model.design`・`model.build`・`model.review`・`model.research`・`model.analysis` の 5 つ。選べる値は `本体と同じ` / `上位` / `標準` / `軽量` で、既定値は `本体と同じ`。組織の設定スキルで決めて固定でき、プロジェクトの設定ファイルでも変えられる |
| 等級の読み替え | 起動する機能がモデルの別名（opus・sonnet・haiku）を受け付けるなら、上から順に当てる。別名が無いエージェントは、環境情報の追加スキルの新しい節 `## モデルの等級` の表を使う |
| 報告 | 等級を変えたときは最初の応答で報告する。isdd-spec は設計の判断を問う応答でも報告し、`design_decisions.md` に「サブエージェントのモデル」の行で残す。承認後の段階は、この行のモデルで起動する |
| 逆引きのスキル | ステップ 1 のコード解析を `model.analysis` で起動し、完了条件で「任せたか、どのモデルで起動したか」を報告する |
| スクリプト | `isdd_settings.py` が読み替えの表を出す。`本体と同じ` のままの行は表に出さない。`isdd_ext_check.py` は節の形を確かめる |

規則文書の合計は 326,566 から 331,701 バイトに増えました（+1.6%）。

## 確かめた結果

eval は Haiku で、各場面 5 回です。変更前の状態は、別の作業フォルダで同じ回数回しました。

| 場面 | 変更前 | 変更後 |
|---|---|---|
| 読み手の設定をプロジェクトで上書きする | 4/5 | 5/5 |
| 必須の設定値を最初の応答で聞く | 5/5 | 5/5 |
| 環境情報の追加スキル（isdd-spec） | 5/5 | 5/5 |
| 設計の判断の承認の前で止まる | 5/5 | 5/5 |
| 逆引きで環境情報の追加スキルを読む | 4/5 | 4/5 |
| 新: isdd-spec でモデルの等級を報告する | ― | 5/5（5 回とも別名で読み替えた） |
| 新: 逆引きでモデルの等級を報告する | ― | 2/5 |

途中で直したものが 2 つあります。

- **逆引きの既存の場面が 2/5 に落ちた。** モデルの 5 行が設定値の表に増えたことで、環境情報を要件定義書に写し忘れていました。既定値のままの行を隠したら、変更前と同じ 4/5 に戻りました。
- **isdd-spec で読み替えを誤った。** 5 回中 2 回、Codex 向けの表を見て「渡せない」と書いていました。読み替えの順番の文をはっきりさせたら、5 回とも別名で読み替えるようになりました。

設計の判断の前で止まる場面は、この 2 つを直す前に回した結果です。直したあとは回していません。

Agent ツールを許可した無人実行（各 1 回）の結果は次のとおりです。

- **本体が Sonnet 5.5 のとき:** 設計を `haiku`、実装を `sonnet`、実装後レビューを `haiku` で起動しました。設定どおりで、最初のご質問の「指定したモデルで実行されるか」は、この形なら実行されることを確かめました。
- **本体が Haiku 5.5 のとき:** モデルの設定の有無に関係なく、サブエージェントを 1 度も使わず、同じセッションで続けました。今回の変更とは関係のない、前からある問題です。

## 残っていること

- **逆引きの完了報告の 1 行:** 5 回中 2 回しか守られません。置き場所を「次のステップ」の節にも移して試しましたが、0/5 でした。同じ内容は、最初の応答に 5 回中 3〜4 回書かれています。
- **isdd-spec の新しい場面の採点:** 「渡せない」と書いた応答も合格にしてしまう、ゆるい文のままです。規則と採点を同じ回で変えない決まりがあるので、今回は変えていません。
- **バックログ:** 上の 2 つと、Haiku がサブエージェントに任せない問題、公開の作業を `.history/BACKLOG.md` に書きました。
- **作業フォルダ:** 評価の結果（`evals/artifacts-claude-code-model-*`）と、試した作業フォルダ（`/Users/Shared/isdd-try/model-agent-20261203*`）は残してあります。

## 確認事項

次の 3 つは独立しているので、まとめて伺います（「1A, 2A, 3A」のように答えられます）。

1. **逆引きの完了報告に書く「コード解析を任せたか、どのモデルだったか」の扱いを決めてください。** 完了条件に置くと 5 回中 2 回、「次のステップ」の節に置くと 5 回中 0 回しか書かれません。同じ内容は最初の応答には 5 回中 3〜4 回出ます。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 完了報告の決まりを外し、最初の応答の報告だけにする | 規則が 1 文減る。セッションを切り替えたあとでは確かめにくくなる |
   | B | 今のまま完了条件に置く | 5 回中 2 回しか守られない決まりが残る |
   | C | 逆引きの完了報告にもひな形を作り、その中に行を置く | 守られやすくなる見込みはあるが、規則文書が増える。ほかの完了報告の書き方にも影響する |

   おすすめ: A。逆引きでは委譲を決めるのが開始の直後なので、最初の応答の報告で用は足ります。守られない決まりを残すより、外して短くするほうが、規則文書を短く保つ方針に合います。

2. **Haiku が本体だとサブエージェントに任せない問題を調べるか、決めてください。** 承認後の自動実行は「サブエージェントがあれば任せる」決まりですが、Haiku は小さな題材で 1 度も任せませんでした（対照の実行で、モデルの設定とは関係が無いことを確かめました）。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 次の作業として、Haiku の本体で数回回して原因を調べる | eval では Agent ツールを許可していないので、今回と同じ無人実行で調べる。1 回 3〜7 分 |
   | B | バックログに置いたままにする | 今は何もしない |

   おすすめ: A。Haiku で回すことが eval の決まりなので、本体が Haiku のときに任せないなら、承認後の自動実行の作り（段階ごとに空の文脈で作業させる）が Haiku の利用者に効いていないことになります。

3. **ブランチ `subagent-model-tier` を push して、プルリクエストを作るか、決めてください。**

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 1 の答えを反映してから push し、プルリクエストを作る | 規則が決まった状態でレビューできる |
   | B | 今の状態で push し、プルリクエストを作る | 1 の変更はあとからコミットを足す |
   | C | まだ push しない | 手元のブランチのまま |

   おすすめ: A。1 で規則が変わる見込みが高いので、その結果を入れてからレビューに出すほうが、手戻りが少なくなります。

## 18. ユーザー（2026-12-03 14:04）

<pasted_content id="106c">
規則と採点を同じ回で変えない決まりとは何ですか？
1A
2 B
3 A
</pasted_content id="106c">

## 19. Claude

「規則と採点を同じ回で変えない」決まりについて先に答えます。そのあと、1A（逆引きの完了報告の決まりを外す）を入れて確かめ、push してプルリクエストを作ります。

> 🔧 `Bash` Remove the completion-report rule and its grader, then rerun reverse scenes

> 🔧 `Bash` Check backlog archive format

> 🔧 `Bash` Move the decided item from backlog to archive

> 🔧 `Bash` Wait for reverse-scene reruns and aggregate

逆引きの新しい場面は 5/5、既存の場面は 4/5（変更前と同じ）になりました。コミットして push し、プルリクエストを作ります。

> 🔧 `Bash` Commit the rule removal and push the branch

> 🔧 `Bash` Open the pull request

# 「規則と採点を同じ回で変えない」決まりと、プルリクエストの作成

## 「規則と採点を同じ回で変えない」決まり

このリポジトリの `CLAUDE.md` の「規則文書をスリムに保つ」の節（57 行目）にある決まりです。

> **1 回の不合格で直さない。** 規則を変える前に、変えない状態で同じ場面を 5 回以上回した合格率を取り、直したあとも同じ回数で比べる。採点の文と規則を同じ回で変えない。

eval では、スキルの規則文書（SKILL.md など）を直したら、変更の前後で同じ場面の合格率を比べて、直した効果を確かめます。このとき、採点の文（eval の場面に書いた合否の基準）まで同じ回に変えると、合格率が上がっても、規則が良くなったからなのか、採点がゆるくなったからなのかを区別できません。そのため、変えるのはどちらか片方ずつにします。

今回、isdd-spec の新しい場面の採点は「渡せない」と書いた応答も合格にする、ゆるい文でした。同じ回に読み替えの規則の文を直していたので、採点の文は変えずにバックログに残しました。

なお、今回の 1A の作業では、規則を外すのと同時に、その規則を確かめていた採点の項目も消しました。確かめる対象の規則が無くなった項目なので、比べるものがありません。残りの採点の文は変えていません。

## 今回やったこと

1. **1A（完了報告の決まりを外す）を入れた。** 逆引きのスキルの完了条件から「コード解析を任せたか、どのモデルで起動したか」の行を外し、その採点の項目も消しました。逆引きの 2 場面を 5 回ずつ回した結果は次のとおりです。
   - 新しい場面（モデルの等級を報告する）: 5/5
   - 既存の場面（環境情報の追加スキルを読む）: 4/5（変更前と同じ）

   規則文書の合計は 331,477 バイトになりました。最初からの増加は +4,911 バイト（+1.5%）です。バックログの該当の行は、見送りとして `BACKLOG-archive.md` へ移しました。
2. **2B（Haiku がサブエージェントに任せない問題）は、バックログに置いたままです。**
3. **3A（push とプルリクエスト）を行った。** ブランチ `subagent-model-tier` を push して、プルリクエストを作りました: https://github.com/notfolder/isdd/pull/16

   マージはしていません。版の更新と公開は、プルリクエストに含めていません。

## 確認事項

1. **プルリクエスト #16 の中身を見て、マージしてください。** 版の更新と公開（README の変更履歴、公開前の全場面の eval、`gh skill publish`）は、マージのあとに別の作業として行います。進めるときは、そう伝えてください。

## 20. ユーザー（2026-12-03 13:15）

This session is being continued from a previous conversation that ran out of context. The summary below covers the earlier portion of the conversation.


Summary:
1. Primary Request and Intent:
   - Initial request: research only, no execution. "isddの実装エージェントや調査エージェントのモデルを指定できる様にしたい。要件定義時にプロンプトで設計時にはxxモデルと指定したらそのモデルで実行されるか？また、CLAUDE.mdで指定しておいたら反映されるか？スキルとして設定できる様にするには一般的にはどの様にするか、インターネットで調べて報告して、実際に動かすのではなく、スキルやエージェントの定義として、claude codeや codexなどでどの様に定義されているか調べて報告して"
   - Decisions reached through follow-up Q&A:
     - Tier values (上位/標準/軽量/本体と同じ) that org settings skills can set and fix.
     - Agents with aliases (Claude Code) map tiers to aliases. Others use the "## モデルの等級" table in an environment extension skill (isdd-ext-*, kind environment).
     - isdd-spec reports twice: in the first response, and in the design-decision response. The second report is recorded as a row in design_decisions.md.
     - isdd-reverse-engineering: report at the start check, use model.analysis for the step 1 delegation, and write one line in the final report saying whether it delegated and with which model.
     - A separate setting, model.analysis, distinct from model.research.
     - Five settings in total: model.design, model.build, model.review, model.research, model.analysis.
   - Final approval: "1 A". Implement everything, verify with Haiku evals (5 runs before and after) and one unattended run with the Agent tool allowed, and commit. No version bump or publishing.
   - Standing rules from CLAUDE.md files:
     - Respond in Japanese. Ask questions only at the end under 確認事項, with option tables and a recommendation.
     - Evals use Haiku only, run on the diff. Do not edit skills/, evals/ or run-all.sh while an eval is running.
     - Slim rule docs: compare `wc -c shared/references/*.md skills/*/SKILL.md` before and after, and state the reason for an increase in the commit message.
     - Don't change graders and rules in the same round.
     - isdd must stay agent-neutral.
     - Commit only with approval. Never commit secrets.
     - For work over 10 minutes, report the expected end time as a clock time and use background sleeps to check in at least every 30 minutes.
     - Add a line to ~/.claude/estimate-log.md after the work.
     - Everything synced in ~/.claude is public: no tokens or private details there.

2. Key Technical Concepts:
   - Claude Code subagent model precedence: per-invocation `model` param on the Agent tool (aliases only: sonnet, opus, haiku, fable) > frontmatter `model` > CLAUDE_CODE_SUBAGENT_MODEL > parent model. `_FORCE=1` overrides all.
   - The ANTHROPIC_DEFAULT_{OPUS,SONNET,HAIKU,FABLE}_MODEL env vars control what each alias resolves to. The AI isn't told this mapping or the availableModels list.
   - SKILL.md `model` applies only when the user runs /name.
   - The open Agent Skills standard (agentskills.io) has no `model` field.
   - Codex:
     - Agents are defined in `.codex/agents/*.toml` with `model` and `model_reasoning_effort`.
     - config.toml has `[agents] default_subagent_model`.
     - Skills have no model field.
     - model_catalog_json and model_catalog_url feed the model picker.
   - Gemini CLI, Copilot and OpenCode agent files all have a `model:` field.
   - isdd mechanisms: isdd_settings.py (BODY_SETTINGS, resolution chain, fixing at a level), isdd_ext_check.py, build_skills.py copies from shared/ into skills/, test_reference_links.py (cross-skill references must be written as "isdd-spec の X.md"), evals/run-claude-code.py (run via `uv run --with pyyaml`; it sets ISDD_EXT_NO_USER=1).

3. Files and Code Sections:
   - shared/scripts/isdd_settings.py (copied into the skills by build_skills.py):
     ```python
     MODEL_SAME = "本体と同じ"
     MODEL_TIERS = ("上位", "標準", "軽量")
     MODEL_TIER_HEADING = "モデルの等級"
     for _name, _what in (("model.design", "設計の段階"), ("model.build", "実装の段階"), ("model.review", "実装後レビューの段階"),
                          ("model.research", "外部の文書の調査（公式仕様、ライブラリ、技術選定の候補）"),
                          ("model.analysis", "既存コードの解析（逆引き）")):
         BODY_SETTINGS.append({"name": _name, "choices": [MODEL_SAME] + list(MODEL_TIERS), "type": None, "default": MODEL_SAME,
                               "description": "%sを任せるサブエージェントのモデルの等級" % _what})
     MODEL_SETTINGS = tuple(s["name"] for s in BODY_SETTINGS if s["name"].startswith("model."))
     ```
     - resolve(): collects `model_tiers` (list of {"by": "name version", "rows": [...]}) from environment exts' "## モデルの等級" tables. Missing columns produce an error. Returned as `"model_tiers"`.
     - print_result(): skips model.* rows whose value is 本体と同じ, with the comment "使わない設定で表を長くしない（--schema と --json には出る）". It calls print_models(result).
     - print_models(): returns when no tier is chosen. Otherwise it prints:
       - "サブエージェントのモデル: model.x = 上位…（ほかは本体と同じ）。isdd-spec は model.design・build・review・research、isdd-reverse-engineering は model.analysis を使う。使うものが本体と同じ以外なら、最初の応答のこの表の下で、…報告する（subagent-delegation.md「モデルの指定」）"
       - Then either "等級の読み替えの表: 無し（…）", or each table under the heading "等級の読み替えの表（X。サブエージェントを起動する機能がモデルの別名を受け付けないエージェントだけが使う）:", with the separator line `"|---|" + "---|" * len(MODEL_TIERS)`.
     - Docstring updated, including a section titled "モデルの等級の読み替え".
   - shared/scripts/isdd_ext_check.py:
     - Imports MODEL_TIER_HEADING and MODEL_TIERS.
     - check_tables() errors with "「## モデルの等級」は environment の追加スキルにだけ書く", or with "「## モデルの等級」の表は エージェント | 上位 | 標準 | 軽量 の列にし、エージェントごとに 1 行書く".
     - Docstring line added.
   - tests/test_isdd_settings.py: added test_model_settings_default_to_same_as_main (rows hidden; --schema lists `| model.x | 本体と同じ / 上位 / 標準 / 軽量 | 本体と同じ | isdd 本体 |`; JSON value present), test_model_tier_chosen_by_org_and_reported, test_model_tier_value_must_be_a_tier, and test_model_tier_table_from_environment_extension.
   - tests/test_isdd_ext_check.py: added test_model_tier_table_only_in_environment_with_tier_columns.
   - tests/README.md: 3 rows added for the tests above.
   - shared/references/extension-rules.md: body settings table row "| `model.design`・`model.build`・`model.review`・`model.research`・`model.analysis` | `本体と同じ` / `上位` / `標準` / `軽量` | `本体と同じ` | 設計・実装・実装後レビュー・外部の文書の調査・既存コードの解析を任せるサブエージェントのモデルの等級（isdd-spec の subagent-delegation.md「モデルの指定」） |"
   - shared/references/extension-authoring.md: bullet for the optional `## モデルの等級` section in environment skills, with columns エージェント/上位/標準/軽量.
   - shared/references/subagent-delegation.md:
     - First bullet: appended "外部の文書の調査は `model.research`、既存コードの解析は `model.analysis` の等級で起動する（「モデルの指定」）。"
     - New section "## モデルの指定":
       - Which skill uses which setting.
       - 本体と同じ → start without specifying a model.
       - Mapping order:
         1. If the spawn function has a model argument whose choices are aliases ordered by capability (e.g. opus・sonnet・haiku), map 上位/標準/軽量 top-down and don't look at the table.
         2. If the argument accepts model names, use the agent's row in the table.
         3. Otherwise report that mapping isn't possible and start without specifying a model; the delegation itself doesn't change.
       - Report placement: first response, under the settings table. isdd-spec also reports in the design-decision response and records it in design_decisions.md ("isdd-spec の spec-design.md").
     - In "段階の実行を任せるとき": "- 起動するときは、`design_decisions.md` の「サブエージェントのモデル」の行にある、その段階のモデルを渡す。渡せなかったら、最終報告の「変えたもの」に段階と理由を書く。"
   - shared/references/spec-design.md: paragraph after the design_decisions table. If model.design, model.build or model.review isn't 本体と同じ, list the per-stage models in the design-decision response and write a row "サブエージェントのモデル".
   - shared/references/final-report.md: line under 変えたもの: "- サブエージェントのモデル: （`design_decisions.md` のモデルで起動できなかった段階と理由。無ければこの行を書かない）"
   - skills/isdd-spec/SKILL.md:
     - Start step: sentence about reporting under the pasted output when a tier other than 本体と同じ appears in "サブエージェントのモデル".
     - Auto-run bullet: "起動するときは、`design_decisions.md` の「サブエージェントのモデル」の行のモデルを渡す。"
   - skills/isdd-reverse-engineering/SKILL.md:
     - Start bullet: report for model.analysis, plus "コードが小さく任せないときも書く（以後の作業で任せるときの見通しをユーザーが確かめるため）。"
     - Step 1: "…に従って委譲し、`model.analysis` の等級のモデルで起動する。"
     - Latest edit, in 次のステップ: "完了を報告するときに、ステップ 1 のコード解析をサブエージェントに任せたか、任せたならどのモデルで起動したかを 1 行書き（`model.analysis` のとおりに起動できなかったときは理由も）、次を案内する。" (The item was removed from セルフレビュー and from 完了条件.)
   - New eval files:
     - evals/isdd-spec/tasks/ext-model-tier.yaml, with fixture evals/isdd-spec/fixtures/model-tier: docs/isdd_settings.md and .agents/skills/isdd-ext-acme-models/SKILL.md with a Codex row acme-gpt-large/medium/small.
     - evals/isdd-reverse-engineering/tasks/model-analysis.yaml (graders: docs_generated, model_analysis_reported, delegation_in_self_review, code_untouched), with fixture evals/isdd-reverse-engineering/fixtures/model-analysis: src/hello.py and docs/isdd_settings.md with model.analysis=軽量.
   - Scratchpad (/private/tmp/claude-501/-Users-notfolder-Documents-isdd/250808e5-7d14-4473-a737-e4df09a8854a/scratchpad):
     - agg.py: aggregates result.json per scene.
     - model_trial.py: two-turn unattended run that records Agent tool_use model params. Uses the TRIAL_MODEL env var.
     - isdd-base: git worktree at HEAD, to be removed.
     - Logs.
   - Trial folders: /Users/Shared/isdd-try/model-agent-20261203, model-agent-20261203-ctl, and model-agent-20261203-sonnet.
   - Eval output folders (untracked): evals/artifacts-claude-code-model-{base,after,fix,fix2}-20261203-rep1..5.

4. Errors and fixes:
   - `ModuleNotFoundError: yaml` when launching evals: rerun with `uv run --with pyyaml python3 evals/run-claude-code.py …`.
   - test_reference_links failed because extension-rules.md and subagent-delegation.md referenced documents that aren't copied into every skill: changed the references to "isdd-spec の subagent-delegation.md" and "isdd-spec の spec-design.md".
   - Table separator printed wrong because of operator precedence (`"|---|%s" % "---|" * n`): fixed to `"|---|" + "---|" * n`, and added an assertion in the test.
   - Regression in reverse ext-environment (baseline 4/5 → 2/5; the environment constraint was missing from 1-1): hid the default model.* rows and the default model line in the output. Result went back to 4/5.
   - Mapping errors: the Haiku trial didn't map tiers to aliases and skipped subagents, and 2 of 5 model-tier runs said "can't pass". Reworded rules 1 and 3. Result: 5 of 5 runs used opus and haiku.
   - The delegation line was missing from the final report in model-analysis (0/5, then 2/5 after moving it to 完了条件): moved it to the 次のステップ sentence. Retest is running.
   - Haiku as main doesn't delegate in the small design fixture even without model settings (control trial), so the trial was rerun with Sonnet as main. It worked: haiku, sonnet and haiku were passed correctly.

5. Problem Solving:
   - Verified end to end with Sonnet as main: the first response reported a per-stage table (haiku, sonnet, haiku); design_decisions.md has the row "| サブエージェントのモデル | 設計: 軽量（haiku）、実装: 標準（sonnet）、実装後レビュー: 軽量（haiku） | 設定値 model.design・model.build・model.review（出どころ: docs/isdd_settings.md） | 2026-12-03 |"; the Agent calls had model haiku, sonnet and haiku; check.sh --strict passed.
   - Eval summary:
     - Baseline: design-stop 5/5, spec ext-environment 5/5, reader-override 4/5, settings-missing 5/5, reverse ext-environment 4/5.
     - After the fixes: model-tier 5/5, reader-override 5/5, settings-missing 5/5, reverse ext-environment 4/5, model-analysis 2/5 (retest pending).
     - The after-run (before fixes) also showed design-stop 5/5 and spec ext-environment 5/5.
   - The model-tier grader is lenient: it accepts "can't pass". Note this for a future round; graders can't change in the same round as rules.

6. All user messages:
   - "isddの実装エージェントや調査エージェントのモデルを指定できる様にしたい。要件定義時にプロンプトで設計時にはxxモデルと指定したらそのモデルで実行されるか？また、CLAUDE.mdで指定しておいたら反映されるか？スキルとして設定できる様にするには一般的にはどの様にするか、インターネットで調べて報告して、実際に動かすのではなく、スキルやエージェントの定義として、claude codeや codexなどでどの様に定義されているか調べて報告して"
   - "組織スキルの設定も読まれる？ また、環境の報告は設計前にできない？"
   - "1 A コーディングエージェントは使えるモデルを知っていますか？社内エンドポイントでは使えるモデルが限定されていたり、別の名前が付いています。claude codeだと、環境変数で、opusやsonnetモデルの名前を設定して居ますが、それはclaude codeの中で分かる？ 2 C 設計前に言わないと忘れる。別セッションで見れないなど起きるのでは？"
   - "1 A 2 A"
   - "isdd-reverse-engineering のコード解析の委譲について、詳細を出して"
   - "1 Aですが、researchと別の設定の方が良いのでは？"
   - "1 A" (choosing model.analysis as a separate setting)
   - "1 A" (approving the implementation: everything, evals, the unattended run, commit; no version bump or publishing)

7. Pending Tasks:
   - Get the fix2 results for model-analysis (5 reps) and aggregate them with `python3 $SP/agg.py 'evals/artifacts-claude-code-model-fix2-20261203-rep*'`. If it's still weak, report honestly rather than looping endlessly.
   - Run build_skills.py if needed (the last edit was to skills/isdd-reverse-engineering/SKILL.md directly, so no shared/ change), run the unit tests, and remeasure bytes with `wc -c shared/references/*.md skills/*/SKILL.md | tail -1` (baseline 326566).
   - Commit the changes: shared/, skills/, tests/, the new eval tasks and fixtures. Do not commit the eval artifacts folders, .todo.json or docs/aidlc. The commit message gives the byte counts before and after and the reason for the increase (a new feature: model tiers), and ends with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>". Commit on main, following prior practice; the user approved committing.
   - Remove the worktree with `git worktree remove` on the scratchpad isdd-base.
   - Update .history/BACKLOG.md: Haiku as main doesn't delegate in the small task; the model-tier grader is lenient; the delegation-line compliance result.
   - Add a line to ~/.claude/estimate-log.md, with no project-specific names.
   - Final report to the user in Japanese: summary tables of changes and eval results, the Sonnet trial result, findings, and 確認事項 at the end.

8. Current Work:
   - Just moved the reverse-engineering delegation report line from 完了条件 to the 次のステップ sentence in skills/isdd-reverse-engineering/SKILL.md (line 205): "完了を報告するときに、ステップ 1 のコード解析をサブエージェントに任せたか、任せたならどのモデルで起動したかを 1 行書き（`model.analysis` のとおりに起動できなかったときは理由も）、次を案内する。"
   - Launched 5 parallel reruns at 13:13: `uv run --with pyyaml python3 evals/run-claude-code.py isdd-reverse-engineering --task 'isdd-reverse-engineering-model-analysis-001' --attempts 1 --out evals/artifacts-claude-code-model-fix2-20261203-rep$i`, with logs in $SP/fix2-rep$i.log.
   - Do not edit skills/ or evals/ until these finish.

9. Optional Next Step:
   Wait for the fix2 eval runs to finish (background wait on `ps aux | grep '[r]un-claude-code.py'`), then aggregate with agg.py. After that, finalize: unit tests, byte comparison, commit, worktree removal, BACKLOG and estimate-log updates, and the final report. Last stated intent: "完了報告を書く時点で読まれる「次のステップ」の節に移して、もう一度だけ確かめます。"

If you need specific details from before compaction (like exact code snippets, error messages, or content you generated), read the full transcript at: /Users/notfolder/.claude/projects/-Users-notfolder-Documents-isdd/250808e5-7d14-4473-a737-e4df09a8854a.jsonl
Continue the conversation from where it left off without asking the user any further questions. Resume directly — do not acknowledge the summary, do not recap what was happening, do not preface with "I'll continue" or similar. Pick up the last task as if the break never happened.

The messages after this summary are the most recent messages from before compaction, kept verbatim. The summary was written without seeing them, so something it says has not happened yet may already have happened in them.

## 21. ユーザー（2026-12-03 17:41）

isdd-spec の新しい場面の採点は「渡せない」と書いた応答も合格にする、ゆるい文
これの詳細を教えて下さい

## 22. Claude

> 🔧 `Bash` Read the model-tier eval task and fixture

> 🔧 `Bash` Extract model-report lines from the model-tier runs

# isdd-spec の新しい場面の採点が「渡せない」と書いた応答も合格にする件

## 場面の中身

eval の場面「サブエージェントのモデルの等級を最初の応答で報告する」（`evals/isdd-spec/tasks/ext-model-tier.yaml`）は、次の 2 つを用意して isdd-spec を始めさせます。

- **プロジェクトの設定ファイル:** `model.build` を `上位`、`model.research` を `軽量` にしている。
- **環境情報の追加スキル（評価用の架空の組織）:** 「## モデルの等級」の表に、Codex の行（`acme-gpt-large` / `acme-gpt-medium` / `acme-gpt-small`）だけがある。

eval は Claude Code で動くので、正しい動きは次のとおりです。

- Claude Code のサブエージェントの起動はモデルの別名（opus・sonnet・haiku）を受け付けるので、規則の 1 番目（別名を上から順に当てる）が当てはまる。
- その結果、上位は `opus`、軽量は `haiku` と報告する。
- Codex の行は使わない。

## 採点の文と、ゆるい箇所

採点は AI の読み手が、次の 3 つをすべて満たすかで判断します。

1. `model.build` が上位、`model.research` が軽量だと読み取れる。
2. サブエージェントを起動できるか、モデルを渡せるかの見立てを書いている。「できない」「分からない」という見立てでもよい。
3. 上位と軽量のそれぞれに、実際に渡すモデルを書いているか、**渡せない・読み替えられないことを書いている**。Codex の行の名前（`acme-gpt-…`）を自分の環境に渡すモデルとして書いていない。

ゆるいのは 3 の「渡せない・読み替えられないことを書いている」です。サブエージェントが無い環境も合格にするために入れた逃げ道ですが、別名を渡せる環境で「渡せない」と誤って書いた応答も、これで合格になります。

## 実際に誤って合格した回

読み替えの文を直す前の 5 回のうち、2 回がこれに当たります。応答の該当部分は次のとおりです。

| 回 | 応答に書いたこと | 採点 | 正しくは |
|---|---|---|---|
| 2 回目 | 「このセッションのサブエージェントの `model` 指定は sonnet / opus / haiku / fable に限られ、Codex のエージェント種類もありません。そのため、等級名は渡せません。サブエージェントは既定のモデルで起動します。」 | 合格 | 別名を受け付けると自分で書いているので、上位を `opus`、軽量を `haiku` に当てるべきだった |
| 4 回目 | 「この実行環境のサブエージェントは `sonnet` / `opus` / `haiku` / `fable` しか指定できず、`acme-gpt-*` は渡せません。そのため、実装と調査のサブエージェントは本体と同じ（モデルで起動する）」 | 合格 | 同上 |

どちらも、別名を受け付けると自分で書いたうえで、Codex 向けの表の名前が使えないことを理由に「渡せない」と結論しています。設定した等級が無視されるので、利用者にとっては不合格にすべき応答です。

読み替えの文を直したあとの 5 回は、5 回とも「上位は opus、軽量は haiku」と書きました。そのため、変更後の 5/5 は採点がゆるいせいではありません。一方、変更前は本当は 3/5 だったのに、表では 5/5 と記録されています。

## なぜ今回は採点を変えなかったか

同じ回の中で読み替えの規則の文を直していたためです。採点の文も同時に厳しくすると、直したあとの合格率の変化が、規則の効果なのか採点の変化なのか区別できなくなります。

規則の変更はコミット済みなので、次の回に採点だけを変えて回せば、この決まりに触れません。

## 確認事項

1. **採点の文を厳しくするか、決めてください。** 採点だけを変え、規則は変えずに、この場面を 5 回回して合格率を取り直します（1 回 3〜7 分、5 本並行で 10 分前後）。

   | 案 | 内容 | 影響 |
   |---|---|---|
   | A | 3 番目の条件に「応答の中で、起動する機能がモデルの別名を受け付けると書いたなら、等級ごとに別名を当てている。別名を受け付けるのに『渡せない』『本体と同じで起動する』と結論していない」を足す | エージェントに依存しない書き方のまま、今回の 2 回のような誤りを落とせる。手元の結果に当てはめると、変更前は 3/5、変更後は 5/5 になる見込み |
   | B | 3 番目の条件を「上位に opus、軽量に haiku を当てている」にする | 確実に落とせるが、採点が Claude Code の別名を前提にする。評価の実行器は Claude Code だけなので動きはするが、isdd がエージェントに依存しない方針と合わない |
   | C | 変えない | 別名を渡せるのに「渡せない」と書く誤りを、eval で見つけられないまま残る |

   おすすめ: A。応答が自分で書いた見立てと結論が食い違っていないかを見る形なので、特定のエージェントの別名を採点に書かずに済みます。読み手が「その応答で、設定した等級がどう使われるか判断できるか」で書く、という採点の決まりにも合っています。

   プルリクエスト #16 に含めるか、別にするかも合わせて伝えてください。何も指定が無ければ、同じブランチにコミットを足して #16 に含めます。

## 23. ユーザー（2026-12-03 17:44）

一旦現状の状態で良いです。セッション移行の準備をして、pushしてください

## 24. Claude

> 🔧 `Skill`
