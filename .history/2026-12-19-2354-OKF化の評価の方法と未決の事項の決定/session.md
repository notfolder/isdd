# セッションログ 6c248d42

- セッション: `6c248d42-ad36-4e86-922c-24b6f9739c6e`
- cwd: `/Users/notfolder/orca/workspaces/isdd/Harnessforce`（branch: notfolder/Harnessforce）
- 期間: 2026-12-19 22:38 〜 2026-12-19 23:54
- Claude Code: 2.1.337
- 発言: ユーザー 8 / Claude 7 / ツール呼び出し 93
- 書き出し: 2026-12-19 23:54 JST

> ユーザー発言と Claude の本文は逐語。ツール呼び出しは `🔧` の 1 行に要約し、ツール結果・思考ブロックは含まない。

---
## 1. ユーザー（2026-12-19 22:38）

（コマンド: /clear ）

## 2. ユーザー（2026-12-19 22:40）

okfで要件定義書と設計書を分ける案で、定量的に評価したい。評価方法を検討して。例えば今回分離した設計と、分離前の設計をhaikuに読ませて実装させた時の振る舞いの違いを測るとか？要件定義も同様にそれぞれ検討して報告して

## 3. Claude

> 🔧 `Bash` Check memo sizes and list measure/evals folders

> 🔧 `Read` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Read` /Users/notfolder/orca/workspaces/isdd/Harnessforce/.history/2026-12-19-2233-OKF化の事前の確かめとデータ項目のID/summary.md

> 🔧 `Bash` Read measure README and list candidate task folders

> 🔧 `Bash` Look at SUMMARY headings and docval/bigapp-doc materials

> 🔧 `Read` /Users/notfolder/orca/workspaces/isdd/Harnessforce/measure/results/SUMMARY.md

既存の計測（計測 13 など）と、前回作った分割の道具を確かめています。

> 🔧 `Bash` Check prior split outputs and measurement 13 details

> 🔧 `Bash` Inspect bigapp material and doc sizes

> 🔧 `Bash` Check whether bigapp isdd docs snapshot exists

> 🔧 `Bash` Look for kept bigapp isdd doc snapshots

> 🔧 `Bash` List non-depcheck measure work folders

> 🔧 `Bash` Measure bigapp isdd doc snapshot sizes

> 🔧 `Bash` Read estimate rules and bigapp doc line counts and tests

# OKF で分ける案を定量的に評価する方法の検討

ファイルは作っていません。検討メモ（`docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md`）と、計測 8・9・13 の記録を読んだうえでの案です。

## 1. 先に分かったこと：大きな題材が手元にある

計測 8・9 の総務システム（60 機能、Python 約 3.1 万行）の isdd 文書が、`~/isdd-measure-work/bigapp-doc-isdd-opus-r1/docs/` に残っていました。

| 文書 | 大きさ | 行数 |
|---|---|---|
| 要件定義書 | 587KB | 2,357 |
| 設計書 | 579KB | 3,131 |
| 対応表 | 195KB | 1,207 |

- 合計 1.36MB で、検討メモの「社内向けの開発基盤」と同じくらいの大きさです。設計書は、エージェントが 1 回で読める上限の 2,000 行を超えています。
- 隠しテスト（`measure/bigapp/hidden/`）と、変更の依頼 6 件があります（`measure/bigapp/stages/`）。計測 8 では、変更ごとに「直す必要がある機能」の正解も決めてありました。
- 前回の 3 つのアプリには隠しテストがありません。Unity のゲームは動かせません。このため、モデルを動かす評価の題材にはこの総務システムが向いています。
- 置き場所はホームの下なので、使うときは `/Users/Shared/` の下へ写します（ホームの CLAUDE.md が読み込まれるのを避けるため）。内蔵ディスクの空きは 28GB です。

## 2. ご提案（Haiku に実装させて比べる）への所見

方向は合っています。ただし、そのまま「分ける前と分けた後」の 2 条件で比べると、次の 5 つの点で結論を出せない見込みが高いです。

1. **2 つの変更が混ざります。** 案には「ファイルに分けること」と「読む一覧（作業に要るファイルをスクリプトが並べる）」の 2 つが入っています。読む一覧は、1 ファイルのままの文書でも作れます（関係する行の行番号と見出しを出せばよい）。そこで、比べる条件を次の 4 つにすることを勧めます。
   - 1 ファイルのまま（今の形）
   - 分けて、目次だけを渡す
   - 分けて、読む一覧を渡す
   - 1 ファイルのまま、読む一覧を渡す

   「1 ファイルのまま読む一覧を渡す」条件が「分けて読む一覧を渡す」条件と同じ出来なら、読む量が減る効果は分けたことではなく読む一覧によるものだと分かります。そのとき分ける理由として残るのは、並行作業の衝突を見つけられること（メモ 6-2）と、要件ごとに承認できることです。
2. **小さい文書では差が出ない見込みです。** eval の題材の設計書は中央値 9KB で、全文を読めます。計測 13 でも、設計書の効果は 16 点中 4.7 点と小さいものでした。大きい題材（上の総務システム）で測る必要があります。
3. **コードから分かることには、文書が要りません。** 計測 8・9 では、Opus は文書なしでも 60 機能の変更を全問正解しました。そこで「文書なし（コードだけ）」の条件も参考として回し、文書を読まないと解けない作業を選びます。文書なしでも全部通る作業では、文書の形の差は測れません。
4. **いちばん大きいリスクは、Haiku が別のファイルを開かないことです。** 2026-12-03 の集計では、指示されたファイルを開かなかった 20 回は 1 回も合格しませんでした。分けた形は、正しいファイルを開くことに頼っています。このため合否だけでなく、会話の記録から「読むべきファイルのうち実際に読んだ割合」を数えます。そうすれば、落ちた理由が「読まなかった」のか「読んだが誤った」のかを分けられます。
5. **隠しテストの合否は、全条件で満点になりやすいです。** 入力トークン、費用、時間、読んだファイルの数、文書の更新の正しさも一緒に取ります。

## 3. 設計書の側の評価案

| 案 | やること | 測るもの | 回数の目安 | 弱点 |
|---|---|---|---|---|
| 設計 1（安い先行評価、読むだけ） | 計測 8 の方式。変更の依頼を示し、直す設計要素と機能を Haiku に挙げさせる | 正解に対する再現率と適合率、トークン、読んだファイル、時間 | 変更 2 件 × 5 条件（4 条件と文書なし）× 3 回 = 30 回。1 回 2〜5 分の見込み | 実装はしないので、読んだあとの出来は分からない |
| 設計 2（ご提案の形、消した関数を作り直す） | 業務ルールに依存する関数を 3 つずつ消し、その関数を確かめるテストを隠す。Haiku が設計書から作り直す | 隠しテストの合格、読むべきファイルを読んだ割合、トークン、費用、時間 | 5 条件 × 5 回 = 25 回。1 回 10〜15 分の見込み | 関数を選ぶ手間がかかる。周りのコードの書き方から推測されると差が出ない |
| 設計 3（変更の依頼を実装し、文書も直す） | 計測 9 の変更の依頼を、文書の更新まで含めて実装させる | 隠しテスト、前の機能を壊した数、直すべき要素を直したか、検査が通るか | 変更 2 件 × 4 条件 × 5 回 = 40 回。1 回 15〜20 分の見込み | 費用が大きい。隠しテストが前の変更を前提にしているかを、確かめる必要がある |

- 設計 2 は、メモ 6-1 で測った「1 つの設計要素を実装するときに読む量」と同じ場面です。読む量が減っても出来が落ちないかを、直接確かめられます。
- 設計 3 だけが、文書を書く側（分けた形で、正しいファイルの正しいキーを直せるか）を測れます。

## 4. 要件定義書の側の評価案

| 案 | やること | 測るもの | 回数の目安 | 弱点 |
|---|---|---|---|---|
| 要件 1（読んで答える） | 計測 13 の方式。総務システムの要件定義書について、理由・数値・作らないと決めたことの質問を約 20 問作り、Haiku に答えさせる。小さい文書でも悪くならないかを、計測 13 の 40 問でも確かめる | 点数、特に「理由」の点。読んだファイル | 2 条件（1 ファイルのまま、分けて目次だけ）× 2 題材 × 3 回 = 12 回 | 質問と正解を 1 人（AI）で作る |
| 要件 2（関係を書く。バックログにある評価） | 並行作業の組 P4（業務ルールの変更とぶつかる）・P5（データ項目の名前の変更とぶつかる）で、B の変更を Haiku に分けた形で書かせ、`x-isdd-uses` を書くかを見る。試作の検査で衝突が見つかるかを数える | 衝突を見つけた割合、関係の再現率と適合率 | 2 組 × 5 回 = 10 回 | 題材が小さい（要件 7、設計 12） |
| 要件 3（承認し直す範囲。モデルを動かさない） | 設計 3 か、手で作った変更で、`verified` が切れる要件のファイル数と字数を数え、全文を読み直す量と比べる | 人が読み直す量の割合 | なし | 実際に人が読みやすいかは分からない |

- 要件 1 で見たいのは、分けた形で「理由」の点が落ちないかです。計測 13 で要件定義書の効果のほとんどは理由の質問で、理由は業務課題のファイルに分かれて置かれるので、開かれないと点が落ちます。
- 要件 2 は、メモ 6-2 の合格（3 組とも見つかった）が、Claude が手で関係を書いた結果だという弱点を確かめます。Haiku が書き漏らすなら、P4・P5 の効果は実際には出ません。
- 聞き取りから要件定義書を作る出来は、スキルを書き直さないと測れません。これは案を決めたあとの全場面の評価で確かめます。

## 5. 進める順番の案

1. モデルを動かさない準備をする。総務システムの文書を前回の `split.py` で分け、読む一覧の試作を 2 通り（分けた形用、1 ファイル用）作る。関数を消すスクリプト、読むべきファイルの正解、会話の記録から読んだファイルとトークンを数える道具も作る。
2. 安い評価を先に回す：設計 1、要件 1、要件 2。
3. 設計 1 で条件の差が出たら、設計 2 を回す。差が無ければ、設計 2 と 3 を回すかを相談する。
4. 設計 3 は最後に、必要なときだけ回す。

各段階は CLAUDE.md の決まりに従い、10 回以下に分け、並行は 8 本（2027-01-13 まで）で回します。上限のエラーが 1 回でも出たら止めます。時計の時刻での終了見込みと三点見積もりは、評価の計画を出すときに付けます。

## 確認事項

次の 4 問は互いに依存しないので、まとめてお聞きします。「1A, 2A…」の形で答えてください。

**1. 比べる条件に「1 ファイルのまま、読む一覧を渡す」を入れるか**

分ける効果と読む一覧の効果を切り分けるかどうかの問いです。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 4 条件と、参考の「文書なし（コードだけ）」で比べる | 読む量が減る理由がどちらにあるかが分かる。回数が 2 割ほど増える |
| B | 「1 ファイルのまま」と「分けて読む一覧」の 2 条件だけ | 安い。差が出ても、分けたためか読む一覧のためかは分からない |

おすすめ：A。「1 ファイルのままでも読む一覧で足りる」と分かれば、分ける理由は並行作業と要件ごとの承認だけになり、判断が変わるためです。

**2. 設計書の側の、実装させる評価をどの形にするか**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 安い先行評価（設計 1）のあと、差が出たら消した関数の作り直し（設計 2） | 読む量と出来の関係を直接測れる。文書を書く側は測らない |
| B | A に加えて、変更の依頼の実装（設計 3）まで最初から計画に入れる | 文書の更新の正しさまで分かる。回数が 40 回増え、2 時間ほど長くなる |
| C | 設計 3 だけ | 実際の使い方に近い。差が出たとき、理由を読む側と書く側に分けにくい |

おすすめ：A。設計 3 は、A の結果を見てから回すかを決めれば足りるためです。

**3. 要件定義書の側でどこまで測るか**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 読んで答える（要件 1）、関係を書く（要件 2）、承認し直す範囲（要件 3）の 3 つ | 分けた形の効果（並行作業、承認）と、損になりうる点（理由を読まない）の両方を測れる |
| B | 関係を書く（要件 2）だけ | バックログの評価だけを済ませる。理由の点が落ちるかは分からない |

おすすめ：A。追加の費用は 12 回の短い実行だけで、計測 13 で要件定義書が効いていた「理由」が分けた形で保たれるかは、ここでしか分からないためです。

**4. 案を採るか決めるときの基準**

評価を回す前に、合格の条件を決めておく必要があります（CLAUDE.md の決まり）。

| 案 | 内容 | 影響 |
|---|---|---|
| A | (1) 分けて読む一覧を渡す条件の合格が、1 ファイルのままの条件の合格以上。(2) 分けた形で理由の点が下がらない。(3) 要件 2 で衝突を 5 回中 4 回以上見つける。3 つとも満たせば採る | 出来が落ちないことと、並行作業の効果が実際に出ることを両方求める |
| B | A に、トークンか費用が 3 割以上減ることを足す | 読む量の効果まで求める。1 ファイルのまま読む一覧を渡す条件と同じなら、分けることの根拠にはならない |
| C | 回してから決める | 結果に合わせて基準を決めることになる |

おすすめ：A。読む量の効果は 1 ファイルのままでも読む一覧で得られる見込みがあるので、分けることの判断は「出来が落ちない」と「並行作業の衝突を見つける」で決めるのが筋だと考えます。

### ご依頼

答えをいただいたら、この評価の方法を検討メモに足し、条件・回数・合格の条件を書いた評価の計画をお出しします。モデルを動かすのは、その計画を承認していただいてからです。

## 4. ユーザー（2026-12-19 22:48）

総務システムは評価に使わないでください。大きいだけで、人と作った要件や設計ではないからです
2 haikuについて、別のファイルを読まないのは、SKILLなどの指示です。ソースや設計書は開いて読んでいます
評価の前にもう一度、インターネットで、AIエージェントが読む文書の作り方を調査し、要件定義や設計などの概念を整理できる様なAIエージェント用の文書の作り方を調査してRAGの方が良さそうなら根拠も添えて、それぞれ検討してせいりしてほうこぬして

## 5. Claude

> 🔧 `ToolSearch` select:WebSearch

> 🔧 `WebSearch` Claude Code agentic search instead of RAG vector index why Boris Cherny

> 🔧 `WebSearch` Anthropic effective context engineering for AI agents just-in-time retrieval progressive disclosure

> 🔧 `WebSearch` Cline why we don't index your codebase RAG agentic exploration

> 🔧 `WebSearch` spec-driven development requirements design documents for AI coding agents structure Kiro spec-kit evaluation study 2026

> 🔧 `WebSearch` retrieval augmented generation requirements engineering traceability LLM evaluation paper

> 🔧 `WebSearch` agentic search vs vector retrieval coding agents benchmark comparison grep embeddings study

> 🔧 `WebSearch` evaluating AGENTS.md context files helpful coding agents study success rate cost

> 🔧 `WebSearch` Agent Skills progressive disclosure SKILL.md reference files load on demand Anthropic engineering

> 🔧 `WebSearch` Chroma context rot study long context performance degrades input length

> 🔧 `WebSearch` GraphRAG vs vector RAG global questions evaluation knowledge graph documents LLM agents structured knowledge

> 🔧 `WebSearch` llms.txt documentation for LLMs effectiveness evidence agents

> 🔧 `WebSearch` long context vs RAG comparison paper LLM "long context" retrieval augmented generation which better

> 🔧 `WebSearch` "Rethinking Requirement-to-Code Traceability" single-agent multi-agent retrieval results

> 🔧 `WebSearch` "Deep Agentic Search for Repository-Level Code Question Answering" semantic search index cost accuracy

> 🔧 `WebSearch` structuring project documentation for AI coding agents atomic markdown files frontmatter links knowledge base requirements architecture decisions

> 🔧 `WebSearch` LLM agents knowledge graph software requirements design traceability graph agent navigation paper 2026

一次資料の中身を確かめるため、主要な論文と Anthropic の記事を読みます。

> 🔧 `Agent` Verify primary sources on agent docs

> 🔧 `Bash` Find original app repo paths used by split tool

> 🔧 `Bash` Locate the two non-game app repositories

> 🔧 `Bash` Check whether the two apps have test suites

# AI エージェントが読む文書の作り方の調査と、評価方法の見直し

ファイルは変えていません。調べたのは、Web 検索、論文と記事の本文（arXiv は要旨のページ）、手元の 2 つのアプリのリポジトリの中身（読むだけ）です。

## 1. 前回の報告の訂正

- **総務システムは題材から外します。** 評価の題材は、手元の 3 つの実際のアプリ（Unity のゲーム、社内向けの開発基盤、コーディングエージェントの自動化）にします。開発基盤（（開発基盤のリポジトリ））と自動化（（自動化のリポジトリ））には、単体テスト（それぞれ 63 本と 17 本のファイル）と E2E のフォルダがあります。この 2 つは「実装させてテストで採点する」評価に使えます。ゲームはテストを手元で回せないので、読む評価だけに使います。
- **「Haiku が別のファイルを開かない」は、SKILL.md などの指示の話でした。** ソースと設計書は開いて読むので、前回の「分けた形の最大のリスク」は取り下げます。読んだファイルの記録は、読む量と費用を数えるために取ります。

## 2. 調査の結果

### 2-1. エージェントが読む文書の作り方

| 出典 | 中身 | isdd にとっての意味 |
|---|---|---|
| Anthropic「Effective context engineering」 | 目的を果たす見込みを最大にする、情報量の多い最小のトークンの集まりを渡す。必要になった時点で読む方式（just-in-time）では、フォルダの階層、名前の付け方、時刻が手がかりになる。Claude Code は CLAUDE.md を最初に読み、残りは glob と grep で探す。前もって検索する方式との組み合わせは「変化の少ない内容（法務、財務）」に向く。精度の数字は無い | 1 要素 1 ファイルとフォルダの木は、この「手がかり」に当たる。要件・設計は、変更フローのあいだはコードより変化が少ない |
| Anthropic「Agent Skills」 | 段階的な開示：最初は名前と説明だけ、使うときに本文、さらに必要なときに参照ファイル。測定値は無い | OKF の目次（`index.md`）と同じ考え方 |
| 「Evaluating AGENTS.md」（arXiv 2602.11988） | リポジトリの説明ファイルを渡しても成功率は上がらず、推論の費用が平均 20% 以上増えた。書かれた指示はよく守られたが、リポジトリの概要は役に立たなかった | 「全部を読ませる」より、その作業に要るものだけを渡すほうがよい。前回決めた「読む一覧」を支持する |
| llms.txt の調査（Ahrefs など） | エージェントの成果を上げたという測定は見つからない | 目次ファイルを置くだけでは効果は示されていない |
| Kiro・Spec Kit・OpenSpec | 機能ごとに `requirements.md`・`design.md`・`tasks.md` などを分ける。査読のある評価は見つからない。ブログの計測では Kiro が 50 件中 41 件、Spec Kit が 40 件をマージした | 要素ごとに分けて関係を持つ形の、広く使われている例は無い（前回の調べと同じ） |
| Chroma「Context Rot」 | 18 のモデルで、課題を変えずに入力だけを長くすると、正答が下がった。問いと答えの語が違う（意味だけが近い）場合や、紛らわしい文が混ざる場合ほど下がり方が大きい | 大きな文書を丸ごと読ませる形の弱点の根拠になる。ただし Chroma はベクトル DB を売る会社 |

### 2-2. 要件と設計の概念を整理する文書

| 出典 | 中身 | isdd にとっての意味 |
|---|---|---|
| Trust-Aware Multi-Agent Traceability（arXiv 2606.17203） | 要件・部品・テストを知識グラフにし、辺に種類を付ける（要件 → 実装する部品、上位の要件 → 下位の要件、要件 → 検証するテスト）。辺には確からしさと衝突の印を持たせる | `x-isdd-requirements`・`x-isdd-code`・`x-isdd-uses` のような種類付きの関係は、研究でも使われている形 |
| 要件からコードへの追跡（arXiv 2611.09162） | リポジトリ全体を 1 つのエージェントに読ませる方式は、検索の方式より再現率が 38.6 ポイント高く（80.9%）、適合率は 25.8 ポイント低かった。検索は「要件がコードと同じ語を使う場合」に向く。結果のばらつきが大きく、集計値だけではほとんど説明できないと著者が書いている | 自分で読むエージェントは拾いもれが少ないが、余計なものも拾う |
| RAG と GraphRAG の比較（arXiv 2502.11371、2404.16130） | 1 か所を引く詳しい問いは普通の RAG が強い。いくつもの文書をまたぐ問いと、全体をまとめる問いは GraphRAG が強い。LLM が採点する比べ方には偏りがあるという指摘がある。グラフを作る費用は大きい | isdd は関係を人とエージェントが明示的に書くので、グラフを LLM で推定して作る必要は無い |

### 2-3. RAG か、エージェントが自分で探すか

| 出典 | 比べたもの | 結果 | 注意 |
|---|---|---|---|
| Claude Code（作者の Boris Cherny の発言）と Cline | 初期の Claude Code はベクトル DB を使っていたが、grep とファイルの読み込みに替えた | 理由は、出来が良かったこと、単純なこと、索引が古くなること、コードの写しを別に持つ安全の問題 | 社内の計測はあるが、判断は主に「使った感触」によると本人が話している（間接の報道） |
| Deep Agentic Search（arXiv 2608.01507） | リポジトリについての読むだけの問い（SWE-QA） | 埋め込み検索のエージェントが 65.2%、深く探すエージェントが 46.2%。正解 1 件あたりの費用は半分以下 | 負けた側の失敗の 41.8% は、計画役から下のエージェントへの受け渡しで起きた。普通の 1 つのエージェントの grep との比較ではない |
| Cursor（自社の計測） | grep だけと、grep ＋ 意味の検索 | 自社のベンチマークで正答が平均 12.5% 上がった（モデルで 6.5〜23.5%）。実際の利用の比較では、残ったコードが 0.3% 増え、1,000 ファイルを超えるリポジトリでは 2.6% 増えた | 売る側の計測。結論は「両方を組み合わせるのがよい」 |
| 「Is Grep All You Need?」（arXiv 2605.15184） | 会話の記憶の問い 116 問 | 検索結果を会話にそのまま返す形では、grep がおおむねベクトル検索より正答が多い | コードや文書ではない。どのエージェントの実行環境かで結果が大きく変わる |
| 長い入力と RAG の比較（arXiv 2501.01880、LaRA など） | 全文を渡すか、検索して一部を渡すか | どちらがよいかは、モデルの大きさ、文書の長さ、課題で変わる。小さいモデルほど RAG が有利という報告がある | どの研究も、要件定義書や設計書は題材にしていない |

## 3. isdd の文書に当てはめた検討

isdd の作業で「どこを読むか」を決める場面は、3 つに分かれます。それぞれに向く方式が違います。

| 場面 | 例 | 向く方式 | 根拠 |
|---|---|---|---|
| ID が分かっていて、関係するものを集める | 設計要素を 1 つ実装する、変える要件から影響する設計を出す | 書いた関係をスクリプトでたどる（読む一覧）。RAG も grep も要らない | 関係が明示されていれば、検索の取りこぼしも余計なものも出ない。RAG の利点は「関係が書かれていない所から推定する」ことで、ここでは要らない |
| 依頼の文から、入口になる要件や設計を探す | 「返却に猶予を入れたい」から、期限の業務ルールと関係する機能を探す | grep とエージェントの読み込み。語が違うと見つけにくいので、意味の検索が役に立つ可能性がある | Cursor の計測と 2608.01507 は意味の検索に有利な結果。Context Rot は語の違いで正答が下がることを示す。日本語の要件定義書での比較は無い |
| 全体を問う | 抜けの確認、業務課題ごとの点検 | 目次と、業務課題ごとの一覧（スクリプトで作る） | GraphRAG の「全体をまとめる問い」に当たるが、isdd は関係を書いているので一覧を作れる |

### RAG を今は採らないことをおすすめします。根拠は次の 5 つです。

1. いちばん多い場面（ID から関係をたどる）では、書いた関係をたどるほうが確実です。RAG では、近い文の検索で取りこぼしや余計なものが出ます。
2. isdd の決まりと合いません。埋め込みにはモデル（外部の API か、手元に入れるモデル）が要ります。チェッカーは「標準ライブラリだけ、Python 3.9」で、特定のエージェントにも依存させない方針です。外部の API を使えば、利用者の要件と設計を外へ送ることになり、社内のプロキシや TLS 検査の環境では動かないこともあります。
3. 索引が古くなります。並行作業ではブランチごとに文書が違うので、ブランチごとに索引を作り直す必要があります。
4. RAG が有利という結果（2608.01507、Cursor）は、コードの問いのものです。しかも「1 つのエージェントの grep」との比較ではないか、売る側の計測です。要件と設計の文書での結果は見つかりませんでした。
5. 1 要素 1 ファイルに分ければ、それがそのまま検索の単位になります。必要になったときに RAG を足しやすくなるので、分ける案は RAG の可能性を閉じません。

一方で、2 つ目の場面（依頼の文から入口を探す）には、RAG が効く可能性が残ります。評価でここだけ比べる案を、確認事項 1 に入れました。

## 4. 評価方法の見直し

題材は 3 つの実際のアプリにします。比べる条件は前回と同じ 4 つ（1 ファイルのまま／分けて目次だけ／分けて読む一覧／1 ファイルのまま読む一覧）と、参考の「文書なし」です。

| 評価 | 題材 | やること | 測るもの |
|---|---|---|---|
| 設計 1：消した関数を作り直す | 開発基盤、自動化 | 業務ルールに依存する関数を消し、それを確かめるテストを隠して、Haiku に設計書から作り直させる | テストの合格、読んだファイルと字数、トークン、費用、時間 |
| 設計 2：変更の依頼を実装し、文書も直す（必要なときだけ） | 開発基盤、自動化 | 過去の変更を 1 つ戻した状態から、その変更の依頼を実装させる | テスト、前の機能を壊した数、直すべき要素を直したか、検査が通るか |
| 要件 1：読んで答える | 3 つのアプリ | 理由、数値、作らないと決めたことの質問に答えさせる | 点数（特に理由の質問）、読んだファイル |
| 要件 2：依頼の文から入口を探す | 3 つのアプリ | 過去の変更の依頼文を示し、変わる要件 ID と設計 ID を挙げさせる。正解は、実際の変更で変えた ID | 再現率、適合率、読む量。RAG の条件を足すならここに足す |
| 要件 3：関係を書く | 並行作業の組 P4（業務ルールの変更）・P5（データ項目の名前の変更） | B の変更を Haiku に分けた形で書かせ、`x-isdd-uses` を書くか、試作の検査で衝突が見つかるかを見る | 衝突を見つけた割合 |
| 要件 4：承認し直す範囲（モデルを動かさない） | 要件 2 と設計 2 の変更 | `verified` が切れる要件の量を数える | 人が読み直す量の割合 |

要件 2 と設計 2 は、各リポジトリに過去の変更の記録（変更要件定義書と、そのときのコミット）が残っていることを前提にしています。まだ確かめていません。回数と終了見込みは、確認事項への答えをもらったあと、評価の計画で出します。

## 確認事項

次の 3 問は互いに依存しないので、まとめてお聞きします。「1B, 2A, 3A」の形で答えてください。

**1. RAG（埋め込みの検索）を評価に入れるか**

調査では、要件と設計の文書で RAG と自分で探す方式を比べた研究は見つかりませんでした。コードでは結果が割れています。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 入れない。分ける案だけを評価する | 安い。RAG が良いかは分からないまま残る |
| B | 「依頼の文から入口を探す」評価（要件 2）にだけ、手元で動く多言語の埋め込みモデル（文書を外へ送らないもの）の条件を足す | RAG が効く可能性がいちばん高い場面で、実際の文書を使って確かめられる。埋め込みモデルの準備と 1 条件分の実行が増える |
| C | すべての評価に RAG の条件を足す | ID から関係をたどる場面では、結果の予想がつく（書いた関係をたどるほうが確実）わりに、費用が大きい |

おすすめ：B。RAG が効く見込みがあるのはこの場面だけで、ここで差が出なければ、RAG を採らない根拠が実測で揃うためです。

**2. 実装させる評価の題材**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 開発基盤と自動化の 2 つで実装させ、ゲームは読む評価（要件 1・2）だけに使う | 2 つとも手元のテストで採点できる。いちばん大きい文書（ゲーム）で実装の差は見ない |
| B | ゲームでも、Unity のテストを手元で回して実装させる | 大きい文書での差が分かる。Unity を手元で無人で動かす準備が要り、外付け SSD に頼る |

おすすめ：A。まず 2 つで差が出るかを見て、出たときに B を検討すれば足りるためです。

**3. 質問の正解の作り方（要件 1）**

| 案 | 内容 | 影響 |
|---|---|---|
| A | AI（Opus）が文書から質問と正解と根拠の場所を作り、そのうち 10 問ほどをユーザーに確かめてもらう | 計測 13 と同じ作り方に、人の確かめが加わる。ユーザーの手間は 10 問分 |
| B | AI だけで作る | ユーザーの手間は無い。計測 13 と同じく、正解の誤りを見つけられない |

おすすめ：A。実際のアプリの文書は人と AI で作ったもので、AI だけで正解を決めると、文書の読み違いがそのまま正解になるおそれがあるためです。

### ご依頼

答えをいただいたら、この調査の結果と評価の方法を検討メモ（`docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md`）に足し、評価の計画をお出しします。モデルを動かすのは、計画の承認をいただいてからです。

Sources:
- [Anthropic: Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Anthropic: Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)
- [Evaluating AGENTS.md (arXiv 2602.11988)](https://arxiv.org/abs/2602.11988)
- [Deep Agentic Search for Repository-Level Code QA (arXiv 2608.01507)](https://arxiv.org/abs/2608.01507)
- [Is Grep All You Need? (arXiv 2605.15184)](https://arxiv.org/abs/2605.15184)
- [Cursor: Improving agent with semantic search](https://cursor.com/blog/semsearch)
- [Rethinking Requirement-to-Code Traceability (arXiv 2611.09162)](https://arxiv.org/abs/2611.09162)
- [Trust-Aware Multi-Agent Traceability (arXiv 2606.17203)](https://arxiv.org/html/2606.17203v1)
- [RAG vs. GraphRAG (arXiv 2502.11371)](https://arxiv.org/abs/2502.11371)
- [From Local to Global: GraphRAG (arXiv 2404.16130)](https://arxiv.org/html/2404.16130v2)
- [Long Context vs. RAG for LLMs (arXiv 2501.01880)](https://arxiv.org/html/2501.01880v1)
- [LaRA (arXiv 2502.09977)](https://arxiv.org/abs/2502.09977v2)
- [Chroma: Context Rot](https://research.trychroma.com/context-rot)
- [Cline: Why Cline doesn't index your codebase](https://cline.bot/blog/why-cline-doesnt-index-your-codebase-and-why-thats-a-good-thing)
- [Pragmatic Engineer: Building Claude Code with Boris Cherny](https://newsletter.pragmaticengineer.com/p/building-claude-code-with-boris-cherny?open=false)
- [OfficeChai: Claude researcher on agentic search vs RAG](https://officechai.com/ai/claude-researcher-explains-how-agentic-search-performed-better-than-rag-for-code-generation/)
- [Ahrefs: llms.txt study](https://ahrefs.com/blog/llmstxt-study/)
- [Contentful: Do llms.txt files improve AI search visibility?](https://www.contentful.com/blog/llms-txt-search-visibility/)
- [Spec-Driven Development Benchmark 2026 (Uvik)](https://uvik.net/blog/spec-driven-development-benchmark/)

## 6. ユーザー（2026-12-19 22:58）

AIエージェントの知識ベースの作り方をもう一度インターネットで調査して下さい。その上で、要件、設計の整理に使えそうなものを挙げて
今回の調査は2が意味が分からない。どの様な方式で、どの様に知識を整理して、なぜAIエージェントに適しているのかを整理して報告して

## 7. Claude

> 🔧 `WebSearch` Karpathy LLM knowledge base wiki markdown raw sources compiled index Obsidian 2026

> 🔧 `WebSearch` Basic Memory MCP markdown knowledge graph observations relations frontmatter

> 🔧 `WebSearch` A-MEM agentic memory Zettelkasten LLM agents notes links evaluation

> 🔧 `WebSearch` Zep Graphiti temporal knowledge graph agent memory bi-temporal evaluation DMR LongMemEval

> 🔧 `WebSearch` Anthropic contextual retrieval contextual embeddings BM25 reranking failure rate reduction

> 🔧 `WebSearch` Aider repository map tree-sitter graph ranking symbols context for LLM

> 🔧 `WebSearch` Letta MemGPT memory blocks core memory archival memory agent self-editing memory hierarchy

> 🔧 `WebSearch` Kiro steering files product.md tech.md structure.md inclusion fileMatch conditional

> 🔧 `WebSearch` DeepWiki codebase wiki generation for agents Devin structured pages architecture

> 🔧 `WebSearch` ontology knowledge graph LLM agents structured knowledge base schema typed relations enterprise semantic layer agent accuracy study

> 🔧 `WebSearch` Cursor rules mdc globs scoped rules auto attached agent requested description

> 🔧 `WebSearch` LightRAG cognee knowledge graph RAG agent memory dual-level retrieval

> 🔧 `SendMessage`

> 🔧 `WebSearch` Doorstop requirements suspect links fingerprint reviewed item changed parent

# AI エージェント用の知識ベースの作り方の調査

ファイルは変えていません。Web 検索と、一次資料（論文の要旨、各方式の公式の文書、Karpathy の gist）を読んで整理しました。前回の 2 章（要件と設計の概念の整理）は論文の結果だけを並べていて、方式の中身を書いていませんでした。今回は方式ごとに、次の 4 点を書きます。

- 知識をどの単位で、どこに置くか
- 単位どうしをどうつなぐか
- エージェントがどう見つけて使うか
- エージェントに向く理由と、その根拠

## 1. 方式の全体

調べた方式は、知識を整理する仕組みで 4 つに分かれます。

```mermaid
flowchart TB
  A["知識ベースの作り方"] --> B["ファイルを置き、エージェントが自分で読む"]
  A --> C["検索の索引を作り、問いに近い部分を渡す（RAG）"]
  A --> D["会話をまたいで覚える（記憶の方式）"]
  A --> E["要素の種類と関係の種類を先に決める（型の決まったモデル）"]
  B --> B1["入口のファイル、段階的な開示、LLM Wiki、OKF、Basic Memory、自動で作る要約"]
  C --> C1["ベクトル検索と Contextual Retrieval、GraphRAG と LightRAG"]
  D --> D1["MemGPT と Letta、A-MEM、Zep と Graphiti"]
  E --> E1["Backstage のカタログ、オントロジー、要件管理の道具"]
```

## 2. 方式ごとの整理

### 2-1. ファイルを置き、エージェントが自分で読む方式

| 方式 | 知識の整理のしかた | エージェントの使い方 | エージェントに向く理由と根拠 | 弱点 |
|---|---|---|---|---|
| 入口のファイル（AGENTS.md・CLAUDE.md、Kiro の steering、Cursor の rules） | 常に読む短いファイルを 1 つ置く。Kiro は「製品」「技術」「構成」の 3 つに分ける。Kiro と Cursor は、frontmatter に「どのファイルを触るときに読むか」をパスの型で書ける | 起動時に必ず読む。条件付きのものは、対象のファイルを触ったときに読み込まれる | 毎回要る決まりを確実に渡せる | 「Evaluating AGENTS.md」では、渡しても成功率は上がらず、費用が 20% 以上増えた。書かれた指示は守られたが、リポジトリの概要は役に立たなかった。Cursor のパスの型で読み込む機能は、読み込まれないという報告が続いている |
| 段階的な開示（Anthropic の Agent Skills） | 3 段に分ける。(1) 名前と説明、(2) 本文、(3) 参照ファイル | 最初は (1) だけを読む。使うと決めたら (2) を読み、必要なときに (3) を開く | 渡せる知識の量に上限が無く、毎回の読む量は小さい。測定値は公開されていない | どの段で何を読むかを、エージェントの判断に任せる |
| LLM Wiki（Karpathy、2026 年 4 月） | 3 層に分ける。(1) 元の資料：記事・議事録など。変えない。(2) Wiki：LLM が書く Markdown のページ。もの・概念・比較ごとに 1 ページで、相互にリンクする。(3) 規則：CLAUDE.md などに書く、Wiki の書き方の決まり。ほかに、全ページを「リンク＋1 行の説明」で並べる `index.md` と、追記だけの記録 `log.md` を置く | 問いが来たら、まず `index.md` を読んで関係するページを選び、そこを読む。資料を足すと、LLM が 10〜15 ページを書き直す。ときどき LLM に Wiki を点検させる（lint） | 作者は「数百ページまでなら、埋め込みの RAG の仕組みが要らない」と書いている。測定値は無い。gist のコメントにある検証されていない計測（77 問、1,914 ページ）では、Wiki だけ 0.64、普通の RAG 0.72、Wiki と元の資料の両方 0.79 | LLM がまとめる途中で情報が落ちる。上の計測でも、元の資料を一緒に引くと点が上がった |
| OKF（Open Knowledge Format） | 1 概念 1 ファイル。frontmatter に属性と関係を書き、フォルダの木で階層を作る。各フォルダに目次を置く。`verified` と `superseded_by` を持つ | 目次から開き、frontmatter のパスをたどる | 標準の書式で、知らないキーを理由に読み手が拒否してはいけない決まりがある（前回の調べ） | 関係に種類が無い（将来の版で扱う予定）。測定値は無い |
| Basic Memory（MCP のサーバー） | 1 ファイルが 1 つのもの。本文に「事実」の行（`- [分類] 内容`）と、種類付きの関係の行（`関係の種類 [[相手]]`）を書く。ファイルを直すと、サーバーがグラフの DB を作り直す | MCP の道具で、あるノートから関係を何段かたどった周りをまとめて取り出す | 正本は人が読める Markdown のまま、関係をたどる仕組みを道具が持つ | MCP のサーバーが要る。特定の道具への依存になる |
| 自動で作る要約（Aider の repo map、Devin の DeepWiki） | コードを構文解析して、ファイルと主要な名前の一覧を作る。Aider は、依存のグラフで重要度を計算し、決めたトークン数に収める。DeepWiki は、構成図付きの Wiki のページを階層で作る | 毎回の依頼に一覧を付ける（Aider）か、Wiki を読んでから探す（DeepWiki） | コードから毎回作り直すので、古くならない | 作れるのはコードにあることだけ。要件や理由は作れない |

### 2-2. 検索の索引を作る方式（RAG）

| 方式 | 知識の整理のしかた | エージェントの使い方 | エージェントに向く理由と根拠 | 弱点 |
|---|---|---|---|---|
| ベクトル検索と Contextual Retrieval（Anthropic） | 文書を数百字の断片に切り、意味を表す数値の列（埋め込み）にする。Contextual Retrieval は、断片を切る前に「この断片は文書のどこの何の話か」という 50〜100 トークンの説明を LLM で付ける。語の一致の検索（BM25）と組み合わせ、最後に並べ直しのモデルを通す | 問いに近い断片を上から 20 個取り出して渡す | 語が違っても意味が近い所を見つけられる。Anthropic の計測では、上位 20 個に正解の断片が入らない割合が 5.7% から、説明の付加で 3.7%、BM25 との組み合わせで 2.9%、並べ直しで 1.9% に下がった | 切った断片は、前後と関係を失う。文書が変わるたびに索引を作り直す。埋め込みのモデルが要る |
| GraphRAG（Microsoft）、LightRAG | LLM が文書から「もの」と「関係」を取り出してグラフを作る。GraphRAG は、まとまりごとの要約も作る | 全体を問う問いには要約を使い、細かい問いには関係をたどる | 文書をまたぐ問いと、全体をまとめる問いに強い（GraphRAG の論文）。1 か所を引く細かい問いは普通の RAG のほうが強い（2502.11371） | グラフを作る費用が大きい。関係は LLM の推定なので誤りが入る |

### 2-3. 会話をまたいで覚える方式（記憶の方式）

| 方式 | 知識の整理のしかた | エージェントの使い方 | エージェントに向く理由と根拠 | 弱点 |
|---|---|---|---|---|
| MemGPT・Letta | 2 段に分ける。(1) 常に文脈に入る小さな記憶の区画（字数に上限がある）、(2) 外に置いて検索で引く保管庫 | エージェントが道具で、区画を自分で書き換え、保管庫を検索する | 毎回要るものと、必要なときに引くものを分ける。OS のメモリとディスクの関係にたとえて設計されている | 自分で記憶を管理させるので、性能の高いモデルが要る |
| A-MEM（NeurIPS 2025） | 1 つの記憶を 1 枚のノートにし、説明・キーワード・タグを付ける（Zettelkasten の方法）。新しいノートを足すと、関係する古いノートにリンクを張り、古いノートの説明も書き直す | ノートとリンクをたどって引く | 6 つのモデルで、比較した方式より良い結果だった（論文の要旨） | 会話の記憶の評価で、文書の評価ではない |
| Zep・Graphiti | 事実を知識グラフに入れ、各事実に「いつからいつまで正しかったか」と「いつ取り込んだか」の 2 つの時刻を持たせる | 今正しい事実と、前に正しかった事実を分けて引く | LongMemEval で、全文を渡す方式より正答が多かった（GPT-4o で 71.2% と 60.2%）。開発元の計測 | 開発元の計測だけで、独立の再現は見つからない |

### 2-4. 要素の種類と関係の種類を先に決める方式

| 方式 | 知識の整理のしかた | エージェントの使い方 | エージェントに向く理由と根拠 | 弱点 |
|---|---|---|---|---|
| Backstage のソフトウェアカタログ | 要素の種類を固定する（Component、API、Resource、System、Domain など）。関係も種類で決める（部品は API を提供する・使う、System は部品と資源のまとまり、Domain は用語を共有する System のまとまり） | 種類と関係で、要素の一覧を引く | 種類が決まっているので、書き手によって書き方が変わらない。測定値は無い | 決めた種類に合わない知識は書けない |
| オントロジー・知識グラフ（Sequeda ほか、2311.07509） | 業務の用語と関係を定義し、DB の表との対応を書く | LLM は、表を直接読む代わりに、定義された関係を使って問いを組み立てる | 企業の DB への問いで、GPT-4 の正答が 16% から 54% に上がった（DB の表から直接答えた場合と、知識グラフを通した場合） | 定義を作って保つ手間が大きい。評価は 1 つの題材だけ |
| 要件管理の道具（DOORS、Jama、Requiem、Doorstop など） | 1 項目 1 レコードで、上位の要件・下位の要件・テストへの関係を持つ。**疑わしいリンク（suspect link）**：関係を張るときに相手の中身の指紋（ハッシュ）を一緒に記録し、相手が変わると指紋が合わなくなって、その関係に印が付く | 印の付いた関係を人が見直し、受け入れて印を消す。Requiem は、印が残っているとコマンドが失敗の終了コードを返し、CI で止められる | 「指している相手が変わった」を、時刻や作業の順番に頼らずに見つけられる。測定値は無い | 人がつねに見直しの操作をする必要がある |

## 3. 共通して言える「エージェントに向く理由」

調べた方式が共通して狙っていることは、次の 5 つです。

1. **その作業に要るものだけを渡す。** 入力が長いほど正答が下がり（Chroma の Context Rot）、概要のファイルを渡しても成功率は上がりませんでした（Evaluating AGENTS.md）。段階的な開示、LLM Wiki の目次、Letta の 2 段の記憶は、どれもこのための仕組みです。
2. **小さな入口から、名前と関係でたどれるようにする。** Anthropic は、フォルダの階層・名前の付け方・時刻がエージェントの手がかりになると書いています。LLM Wiki は、目次 → ページ → 元の資料の順に読ませます。
3. **関係は、推定するより明示して書く。** GraphRAG は、関係が書かれていない文書から LLM で関係を推定するので、費用がかかり誤りも入ります。関係を定義すると正答が上がった例（16% → 54%）もあります。
4. **時間の情報を持たせる。** Zep の有効期間、OKF の `verified` と `superseded_by`、要件管理の道具の疑わしいリンクがこれに当たります。古い知識と今の知識を分けるための仕組みです。
5. **書き手もエージェントにして、保つ手順を決める。** LLM Wiki は、取り込みと点検（lint）を決まった操作にしています。

注意：方式どうしの効果を同じ条件で測った研究は少なく、多くは開発元の計測か、測定値が無いものです。要件定義書や設計書を題材にした比較は、今回も見つかりませんでした。

## 4. 要件・設計の整理に使えそうなもの

| 取り入れるもの | 元の方式 | isdd での形 | 今の案（検討メモ 4 章）との関係 |
|---|---|---|---|
| 疑わしいリンク | 要件管理の道具 | 要素が `x-isdd-uses`・`x-isdd-requirements` で相手を指すとき、相手の中身のハッシュも記録する。main を取り込んだあとに相手のハッシュが変わっていれば、検査が「指している要素が変わった」と出す。人かエージェントが見直して、ハッシュを書き直す | 並行作業の検査（組 P4 の業務ルールの変更、P5 のデータ項目の名前の変更）を、ブランチの順番や時刻に頼らずに作れる。今の案は「先に入った変更が書き換えたか」をコミットで比べる形で、ここを置き換えられる |
| 3 層の分け方と追記だけの記録 | LLM Wiki | (1) 元の資料：依頼文と聞き取りの回答。変えない。(2) 要素：要件と設計のファイル。(3) 規則：isdd のスキル。変更ごとに 1 行ずつ足す記録を置く | 要件の「なぜ」の根拠を、変えない元の資料として残せる。LLM Wiki の計測（未検証）でも、元の資料を一緒に引くと点が上がった |
| 関係の種類の名前 | Backstage、要件管理の道具 | 「実現する（設計 → 要件）」「使う（要素 → データ項目・業務ルール）」「確かめる（シナリオ → 要件）」「実装する（設計 → コード）」のように、関係の種類を固定して名前を付ける | 今の `x-isdd-*` のキーは、この形にすでに近い。要素の種類（モジュール・クラス・関数・データ項目）も同じ表で固定できる |
| 常に読む所と、必要なときに読む所の分け方 | Letta、Agent Skills | 毎回読む節（技術選定、依存の規則、コーディング規約）を小さく保ち、残りは読む一覧で渡す | 前回決めた「読む一覧」と同じ考え方。毎回読む節の大きさに上限を決めるかが、新しく決めること |
| 関係を何段かたどって取り出す道具 | Basic Memory | 読む一覧のスクリプトに「何段たどるか」の指定を持たせる | 読む一覧の作り方の具体化 |
| コードから毎回作る一覧 | Aider の repo map | 設計要素どうしの依存は、実装のあとはコードから取る | 今の案（`source_scanner.py` の索引）と同じ |

使わないほうがよいと考えるもの：

- **GraphRAG・LightRAG。** isdd は関係を明示して書くので、LLM で関係を推定する理由がありません。推定した関係には誤りが入ります。
- **ベクトル検索（Contextual Retrieval を含む）を正本の仕組みにすること。** 埋め込みのモデルへの依存、索引が古くなること、ブランチごとの作り直しが要ることは、前回の報告と同じです。1 要素 1 ファイルにすると、title と description を付けたファイルが、そのまま Contextual Retrieval の「説明の付いた断片」の形になります。将来足すことは妨げません。
- **MCP のサーバーを前提にすること（Basic Memory など）。** isdd は特定のエージェントや道具に依存させない決まりがあるので、考え方だけを取り入れます。

## 確認事項

**1. 4 章の候補のうち、どれを検討メモの案（4 章）と未決の事項（5 章）に足すか**

候補は 3 つです。
- 疑わしいリンク：関係に相手のハッシュを持たせ、相手が変わったら印を付ける。
- 3 層の分け方と追記だけの記録：依頼文と聞き取りの回答を、変えない元の資料として残す。
- 関係と要素の種類の名前を固定する。

残りの 3 つ（常に読む所の分け方、何段たどるか、コードから作る一覧）は、今の案の具体化なので、足すかの判断は要りません。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 3 つとも足し、5 章で 1 問ずつ決める | 未決の事項が 3 つ増える。並行作業の検査の作り方と、要件の根拠の残し方まで含めて決められる |
| B | 疑わしいリンクだけを足す | 並行作業の検査の作り方だけが変わる。根拠の残し方と種類の名前は今のまま |
| C | どれも足さない | 今の案のまま進める |

おすすめ：A。疑わしいリンクは、前回の試作の検査（先に入った変更が書き換えたかをコミットで比べる）より単純で、ブランチの順番に頼りません。元の資料の層は、計測 13 で要件定義書の効果のほとんどだった「理由」を、分けた形でも残す方法になります。種類の名前は、`x-isdd-*` のキーを決めるときに必ず要ります。

### ご依頼

答えをいただいたら、この調査の結果（2 章の表と 3 章）と決まった候補を、検討メモに足します。前回の報告の評価方法（題材を 3 つの実際のアプリにすること、RAG の扱い、質問の正解の作り方）の確認事項は、まだお答えをいただいていないので残っています。

Sources:
- [Anthropic: Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Anthropic: Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)
- [Anthropic: Contextual Retrieval](https://www.anthropic.com/engineering/contextual-retrieval)
- [Evaluating AGENTS.md (arXiv 2602.11988)](https://arxiv.org/abs/2602.11988)
- [Chroma: Context Rot](https://research.trychroma.com/context-rot)
- [Karpathy: LLM Wiki (gist)](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
- [Kiro: Steering](https://kiro.dev/docs/steering/)
- [Cursor: Rules](https://cursor.com/docs/context/rules)
- [Cursor フォーラム: glob のルールが読み込まれない報告](https://forum.cursor.com/t/glob-pattern-rules-are-never-respected-by-agent/160133)
- [Basic Memory: Knowledge graph](https://www.mintlify.com/basicmachines-co/basic-memory/concepts/knowledge-graph)
- [Basic Memory: Note format](https://glama.ai/mcp/servers/@basicmachines-co/basic-memory/blob/a368d06fd29cf6410b184343dc11c5c13506e81a/NOTE-FORMAT.md)
- [Aider: Building a better repository map with tree-sitter](https://aider.chat/2023/10/22/repomap.html)
- [Devin: DeepWiki](https://docs.devin.ai/work-with-devin/deepwiki)
- [From Local to Global: GraphRAG (arXiv 2404.16130)](https://arxiv.org/html/2404.16130v2)
- [RAG vs. GraphRAG (arXiv 2502.11371)](https://arxiv.org/abs/2502.11371)
- [LightRAG (arXiv 2410.05779)](https://arxiv.org/abs/2410.05779)
- [Letta: Agent memory and architecture](https://docs.letta.com/guides/agents/architectures/memgpt)
- [A-Mem: Agentic Memory for LLM Agents (arXiv 2502.12110)](https://arxiv.org/abs/2502.12110)
- [Zep: A Temporal Knowledge Graph Architecture for Agent Memory (arXiv 2501.13956)](https://arxiv.org/html/2501.13956v1)
- [Zep blog: State of the art agent memory](https://blog.getzep.com/state-of-the-art-agent-memory/)
- [Backstage: System model](https://backstage.io/docs/features/software-catalog/system-model)
- [Sequeda ほか: Knowledge graph と LLM の正答（arXiv 2311.07509）](https://arxiv.org/abs/2311.07509)
- [Requiem: Review workflows（疑わしいリンク）](https://danieleades.github.io/requiem/maintaining/review-workflows.html)
- [Jama: Clear suspect links](https://help2.jamasoftware.com/ah/en/manage-content/coverage-and-traceability/relationships/clear-suspect-links.html)
- [Cognee: Agent memory benchmarks](https://www.cognee.ai/knowledge-graph-memory-benchmarks)

## 8. ユーザー（2026-12-19 23:26）

1 Aだが、結局どの方式をベースするの？
また、要件定義や設計をツリー構造的にする際に、構造を最適化出来るか検討したい。別々のところにあった案件、機能が、後日深い関係にあったなどが良く起きると思うが、これを構造の整理をすることで製品出来るのでは？

## 9. Claude

> 🔧 `WebSearch` logical coupling co-change analysis version history hidden dependencies Gall evolutionary coupling

> 🔧 `WebSearch` design structure matrix clustering modularity software architecture recovery Bunch module clustering

> 🔧 `WebSearch` feature interaction problem requirements detection separate features interact later

> 🔧 `WebSearch` polyhierarchy faceted classification vs single hierarchy knowledge organization multiple views generated

1 の A を受けて、調査の結果と 3 つの候補を検討メモに足します。

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

# どの方式をベースにするかと、木の構造を組み替えられるかの検討

## 0. 検討メモに足したこと（1 の A）

`docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md` に次を足しました。コミットはしていません。

- 2 章：決定の行
- 3-7：知識ベースの作り方の調査
- 4 章：疑わしいリンク、元の資料の層と記録、関係と要素の種類の名前の 3 つ
- 5 章：同じ 3 つを未決の事項として
- 8 章：出典

## 1. ベースにする方式

**ベースは OKF です。** 調べた方式のうち、ファイルの書式として標準があり、isdd の決まりと合うのは OKF だけでした。ほかの方式からは、OKF に無い部分だけを `x-isdd-*` のキーと手順で足します。

```mermaid
flowchart TB
  OKF["ベース: OKF<br/>1 要素 1 ファイル、frontmatter、フォルダの木、目次"]
  RM["要件管理の道具から<br/>関係と要素の種類の表、疑わしいリンク"]
  WIKI["LLM Wiki から<br/>変えない元の資料の層、追記だけの記録、点検の手順"]
  SK["Agent Skills と Letta から<br/>毎回読む所と、読む一覧で渡す所の分け方"]
  RM --> OKF
  WIKI --> OKF
  SK --> OKF
```

ほかの方式をベースにしない理由：

| 方式 | ベースにしない理由 |
|---|---|
| RAG・GraphRAG | 関係を推定する仕組みです。isdd は関係を明示して書くので推定は要らず、埋め込みのモデルへの依存も持ち込みます |
| Basic Memory | MCP のサーバーが前提で、isdd を特定の道具に依存させない決まりと合いません |
| LLM Wiki | 書き方の型（frontmatter の項目、関係の書き方）を決めていません。運用のしかただけを取り入れます |
| 要件管理の道具（Doorstop など） | 本文が YAML で、道具ごとに形が違い、標準の書式がありません |
| 記憶の方式（Letta、Zep など） | 会話をまたいで覚えるための仕組みで、正本の文書を置く形ではありません |

## 2. 木の構造を組み替えられるか

### 2-1. ご指摘の現象は、研究で知られている

「別々の所にあった機能が、後日深い関係にあると分かる」ことは、ソフトウェア工学で 2 つの名前で研究されています。

- **論理的な結合（logical coupling）。** Gall らは 1998 年に、電話交換機のシステムの 20 版分の変更の履歴から、一緒に変わるモジュールの組を探しました。ソースコードの依存には現れない依存が見つかりました。後の研究でも、一緒に変わる組の多くは、コードの依存と相関しないと報告されています。
- **機能の相互作用（feature interaction）。** 機能を足していくと、それぞれ単独では要件を満たしていた機能どうしが干渉します。予期しない干渉が問題で、起こりうる組み合わせの数は、機能の数に対して指数的に増えます。

どちらも、木（フォルダや章）の場所が離れていても関係は生まれる、という結果です。

### 2-2. 「見つける」と「直す」を分けて考える

**見つける手がかり**は 4 つあります。4 つ目は分けた形でないと取れません。

| 手がかり | いつ分かるか | 分けた形で取れるか |
|---|---|---|
| 同じデータ項目・業務ルールを使っている（`x-isdd-uses`） | 書いた時点 | 取れる |
| コードの依存（`source_scanner.py`） | 実装のあと | 取れる |
| 疑わしいリンクの印が出た組 | 並行作業の取り込みの時点 | 取れる |
| 同じ変更で何度も一緒に直された組（論理的な結合） | 変更の履歴がたまってから | 1 要素 1 ファイルなら、git の履歴からファイルの組として直接数えられる。1 ファイルの文書では、行の差分を ID に読み替える処理が要る |

いちばん役に立つ見込みがあるのは、**「一緒に変わっているのに、関係が書かれていない組」**です。関係の書き漏らしをそのまま指します。前回から心配している「エージェントが `x-isdd-uses` を書き漏らす」問題を、あとから見つける手段にもなります。

**直し方**は 4 つあり、手間とリスクの小さい順に並べます。

| 直し方 | 内容 | 影響 |
|---|---|---|
| 関係を足す | 木はそのままで、2 つの要素のあいだに関係を書く | ほかの要素に影響しない |
| 共通の概念を取り出す | 2 つの機能が同じ決まりを別々に書いていたら、業務ルールの要素を 1 つにして、両方から使う関係を張る | 要件の重複が消え、片方だけ直す食い違いが無くなる |
| 目次（見方）を増やす | 木は 1 つのまま、関係から業務課題ごと・データごと・モジュールごとの目次をスクリプトで作る | 図書館の分類で言う、ファセット分類の考え方。木の場所が離れていても、目次の上では並ぶ |
| 木を組み替える | フォルダを移し、まとめ直す | 下のリスクがある |

### 2-3. 木の自動の最適化には反対です

関係のグラフから木を最適にする方法はあります。モジュールのまとまりを自動で探す研究（Bunch、DSM のクラスタリング）は、「フォルダをまたぐ関係を最小にする分け方」を探す最適化の問題として解いています。ただし isdd の正本の木をこの方法で組み替えるのは、次の 4 つの理由で勧めません。

1. **OKF では、パスが ID です。** ファイルを移すと ID が変わり、指しているリンクをすべて書き直すことになります。
2. **並行作業と衝突します。** ほかのブランチが同じファイルを直している最中に移すと、取り込みで衝突します。分けることで減らした衝突を、組み替えで増やします。
3. **作業ごとに要るまとまりが違います。** 実装には「モジュール」のまとまり、承認には「業務課題」のまとまりが要り、1 つの木では両方を最適にできません。
4. **人が場所を覚えられなくなります。** 組み替えのたびに場所が変わると、人が文書を探せません。

### 2-4. 案

- 木の軸は固定する。要件定義書は章立て（今の決まりを保つ）、設計書はコードのモジュールの構造に合わせる。
- 後で分かった関係は、関係を足すことと共通の概念を取り出すことで表す。
- 目次は木から 1 つだけ作るのではなく、関係から複数の見方を作る。
- スクリプトが定期的に（実装後レビューのときなど）次の 2 つを出す。
  - 「一緒に変わっているのに関係が書かれていない組」
  - 「関係の多くがフォルダをまたいでいる要素」
- 木を組み替えるのは、上の出力を見て人が承認したときだけにする。組み替えは変更フローとして行い、リンクの書き直しはスクリプトが行う。設計書の木は、コードのモジュールが変わったときに、実装後レビューが合わせる。

この案なら、ご指摘の「後で深い関係が分かる」ことは、木を動かさずに関係と目次で扱えます。木の組み替えは、人が判断する最後の手段として残ります。

## 確認事項

次の 2 問は互いに依存しないので、まとめてお聞きします。

**1. 木の構造をどう扱うか**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 木の軸を固定し、後で分かった関係は「関係を足す」「共通の概念を取り出す」「目次を増やす」で表す。スクリプトが組み替えの候補を出し、人が承認したときだけ組み替える | 並行作業の衝突と ID の変更を避けられる。組み替えは手作業の判断になる |
| B | スクリプトが関係のグラフから木を定期的に組み替える | フォルダの上のまとまりは関係に合い続ける。ID の変更、並行作業の衝突、人が場所を見失うことが起きる |
| C | 木を組み替えない。関係と目次だけで扱う | いちばん単純。章やモジュールの分け方自体が古くなっても直せない |

おすすめ：A。後で分かる関係は関係と目次で扱えます。組み替えの費用は大きいので、人が判断するときだけに限るのがよいと考えます。

**2. 3 つの実際のアプリの変更の履歴で、ご指摘の現象を数えるか（モデルは動かさない）**

3 つのアプリの git の履歴から、変更ごとに直された要件 ID と設計 ID を取り出します（文書は 1 ファイルなので、差分の行を ID に読み替えます）。そのうえで、「何度も一緒に変わった組」のうち、関係が書かれていない組と、章をまたぐ組を数えます。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 数える | ご指摘の現象が実際の文書でどれくらい起きているか、変更の履歴で関係の書き漏らしを見つけられるかが、数字で分かる。行を ID に読み替える処理を作る手間がかかる |
| B | 数えない | 2 章の案は、研究の結果だけを根拠にした見込みのままになる |

おすすめ：A。モデルを動かさずに、手元の文書で確かめられるためです。題材の読み取りだけで、元のリポジトリは変えません。

### ご依頼

検討メモの変更は、コミットしていません。コミットしてよければお知らせください。前々回の報告の評価方法の確認事項（RAG を評価に入れるか、実装させる評価の題材、質問の正解の作り方）も、お答えを待っています。

Sources:
- [Gall, Hajek, Jazayeri: Detection of logical coupling based on product release history](https://plg.uwaterloo.ca/~migod/846/papers/gall-coupling.pdf)
- [D'Ambros, Lanza, Lungu: Visualizing co-change information with the Evolution Radar](https://si.usi.ch/assets/publications/journals/tse/tse35/DAmbrosLL09.pdf)
- [Change coupling と構造の依存の関係（USP）](https://www.ime.usp.br/~gerosa/papers/changecoupling.pdf)
- [Brunel の論文（構造の結合と論理的な結合の相関）](https://bura.brunel.ac.uk/bitstream/2438/15939/1/FulltextThesis.pdf)
- [Feature interaction（FOSD 2013）](https://www.cs.cmu.edu/~ckaestne/pdf/FOSD13-fi.pdf)
- [Detecting Feature Interactions in Requirement Specifications](https://scholarworks.gvsu.edu/cistechlib/104)
- [Bunch: a clustering tool for the recovery and maintenance of software system structures](https://researchdiscovery.drexel.edu/esploro/outputs/conferenceProceeding/Bunch-a-clustering-tool-for-the/991019182779404721)
- [Recovery of Architecture Module Views using DSM (arXiv 1709.07538)](https://arxiv.org/abs/1709.07538v1)
- [E-SC4R: Explaining Software Clustering for Remodularisation (arXiv 2107.01766)](https://arxiv.org/pdf/2107.01766)
- [Faceted classification (Wikipedia)](https://en.wikipedia.org/wiki/Faceted_classification)
- [Information Architecture: Faceted Classification (O'Reilly)](https://www.oreilly.com/library/view/information-architecture-for/0596000359/ch09s10.html)

## 10. ユーザー（2026-12-19 23:41）

1 A
3 A 他にもソフトウェア工学上の知見から要件や設計について、やった方が良いことがないか調査して整理して報告して

## 11. Claude

1 の A を検討メモに記録し、調査に入ります。

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Bash` List isdd reference docs and grep for SE concepts

> 🔧 `Bash` Read chapter structure of requirements and design rules

> 🔧 `Read` /Users/notfolder/orca/workspaces/isdd/Harnessforce/shared/references/requirements-chapters.md

> 🔧 `WebSearch` NaPiRE Naming the Pain in Requirements Engineering survey top problems causes project failure incomplete requirements

> 🔧 `WebSearch` EARS Easy Approach to Requirements Syntax Mavin evaluation ambiguity reduction study

> 🔧 `WebSearch` requirements smells Femmer automatic detection precision industrial evaluation ISO 29148

> 🔧 `WebSearch` Menzies "Are delayed issues harder to resolve" 171 projects cost of fixing defects later phases

> 🔧 `WebSearch` architectural knowledge vaporization design decisions first-class Jansen Bosch architecture decision records empirical study

> 🔧 `WebSearch` Zave Jackson domain assumptions requirements specification "S, W ⊢ R" environment assumptions violated failures

> 🔧 `WebSearch` Menzies Shull "delayed issue effect" software projects empirical cost to fix later phase not observed

> 🔧 `WebSearch` perspective-based reading requirements inspection Basili experiment replication results defect detection

> 🔧 `WebSearch` quality attribute scenario source stimulus environment artifact response measure SEI non-functional requirements

> 🔧 `WebSearch` Parnas information hiding criteria decomposing modules likely changes design decisions

> 🔧 `WebSearch` Gotel Finkelstein pre-requirements specification traceability problem analysis origin of requirements

> 🔧 `WebSearch` change impact analysis estimated impact set actual impact set precision recall Bohner Arnold requirements

> 🔧 `WebSearch` specification by example BDD acceptance criteria empirical study benefits requirements ambiguity concrete examples

> 🔧 `WebSearch` misuse cases Sindre Opdahl security requirements elicitation evaluation

> 🔧 `WebSearch` architectural fitness functions evolutionary architecture automated architecture checks ArchUnit

> 🔧 `WebSearch` SAAM change scenarios modifiability evaluation software architecture scenario interaction indirect scenarios

前回の確認事項の「1 の A」を検討メモに記録し、ソフトウェア工学の知見を調べ終えたので、isdd の今の決まり（`shared/references/requirements-chapters.md` と `design-chapters.md`）と照らした結果を報告します。

# ソフトウェア工学の知見から、要件と設計でやった方がよいこと

## 0. 検討メモの更新

木の構造の扱い（前回の確認事項 1 の A）を、検討メモの 2 章に決定として記録しました。コミットはしていません。

「3 A」は、前回の確認事項が 1 と 2 の 2 問だったため、どの問いへの答えか決められませんでした。末尾の確認事項でお聞きします。答えをいただくまで、変更の履歴を数える作業には手を付けていません。

## 1. 調べ方

要件工学と設計の研究から、次の 3 つに当たるものを選びました。

- 実際のプロジェクトでの調査や実験の結果があるもの
- 長く使われている方法
- 分けた形（1 要素 1 ファイルと関係のグラフ）と関わるもの

そのうえで、isdd の今の決まりにすでにあるかを grep と本文で確かめました。

## 2. おすすめ（isdd に入れる価値が高いもの）

| 知見 | 中身 | 根拠 | isdd の今 | やること | 分けた形との関係 |
|---|---|---|---|---|---|
| 業務の前提を要素にする（Zave と Jackson） | 要件が満たされるのは、システムの仕様と「業務の世界についての前提」が両方成り立つときだけ、という考え方（K, S ⊢ R）。例：「社員番号は退職後も再利用しない」「1 つの注文は 1 つの倉庫から出荷する」 | Seater と Jackson は「多くのシステムの失敗は、暗黙で、しかも誤っていた環境の前提から起きる。明示すれば容易に気づいて直せる」と書いている | 1-1 の技術制約はあるが、業務の世界についての前提は書く場所が無い | 前提を ID 付きの要素にし（例 `RQ-AS-*`）、要件と業務ルールが、頼っている前提を指す | 前提が変わると、疑わしいリンクで頼っている要件すべてに印が付く |
| 非機能要件を測れる形で書く（SEI の品質特性シナリオ） | 非機能要件を「きっかけ・そのときの状況・システムの応答・応答の測り方」で書く。正式な形は 6 つの部分だが、実務では、きっかけの出どころ・対象・状況は文脈から明らかなことが多いという指摘がある | 応答の測り方が無いと、要件を試験できない（Bass、Clements、Kazman） | 非機能要件の表は「非機能要件名」と「無いと何が困るか」だけ。性能は「目標値」とあるが、列は無い | 表に「条件」「応答」「測り方（数値）」の列を足す。測り方が空ならチェッカーが警告する | 測り方のある要件は、設計書 8-5（テスト以外で確かめる要件）か E2E に結び付けやすくなる |
| 曖昧な語を機械で見つける（requirements smells） | 「適切に」「速やかに」「など」「必要に応じて」「可能な限り」のような、読み手で意味が変わる語を検出する | Femmer らの産業の 3 社での評価で、適合率 59%・再現率 82%。後の研究（Paska）は金融の 13 システムで 89%・89% | 無い | `rq_integrity_checker.py` に警告として足す。誤りも出るのでエラーにはしない。形で確かめられる決まりは文で頼まずにスクリプトに移す、という isdd の決まりに合う | 無し（書式に関係なく使える） |
| 判断を独立した記録にする（ADR、設計の判断の消失） | 設計の判断を 1 件ずつ、背景・選んだ案・採らなかった案と理由・状態（有効、置き換え済み）で残す | Jansen と Bosch は、判断が記録されずに失われる問題を「設計知識の蒸発」と呼んだ。Tofan の実務家への 2 つの調査でも、蒸発は実務の大きな問題だった | 選定の理由は第 1 章や 3-2 にあるが、採らなかった案と状態をそろえて持つ形は無い | 判断を要素の種類の 1 つにし、設計要素がその判断を指す | OKF の `superseded_by` で、置き換えられた判断をそのまま表せる |
| 影響範囲の見積もりと実績を比べる（Bohner と Arnold の影響分析） | 変更の前に「影響すると見積もった要素」を出し、実装後に「実際に変わった要素」と比べる。見積もりにあって実績に無いものが余計、実績にあって見積もりに無いものが漏れ | 影響分析の評価の標準の枠組み。コードの動的な影響分析でも、適合率 38〜50%、再現率 50〜56% と低いという報告がある | 変更要件定義書と実装後レビューはあるが、見積もりと実績を比べていない | 変更設計のときに、読む一覧のスクリプトが見積もりを記録する。実装後レビューで実績と比べ、漏れた組を「関係が書かれていない組」として出す | 前回の「一緒に変わったのに関係が書かれていない組」を、変更ごとにその場で見つける方法になる。関係の書き漏らしの検出にも使える |
| 機能どうしの干渉の候補を出す（feature interaction） | 単独では正しい機能どうしが、組み合わせると干渉する。全部の組を調べると指数的に増えるので、業務の知識で調べる範囲を絞る | Zave 以来の研究。Millet、Day、Joyce は、業務の専門家の知識で調べる組み合わせを絞る方法を示した | 無い | 同じデータ項目か同じ状態遷移を使う業務ルールの組をスクリプトで並べ、要件の点検で「両方が同時に当てはまるとき、どちらが優先か」を確かめさせる | `x-isdd-uses` が前提。前回の木の構造の検討の「後で深い関係が分かる」を、書いた時点で見つける方法 |

## 3. 評価してから決めるもの

| 知見 | 中身 | 根拠 | isdd の今 | 評価してから決める理由 |
|---|---|---|---|---|
| 変わりやすい所から分ける（Parnas の情報隠蔽、SAAM の変更シナリオ） | モジュールは「変わりそうな設計の判断」を 1 つずつ隠すように分ける。設計を、想定した変更のシナリオで評価する。同じモジュールに多くの変更シナリオが集まる所は、設計の弱い所 | Parnas（1972）、Kazman ら（SAAM） | 「変わりやすい」に当たる記述は規則文書に無い | 聞き取りで「今後変わりそうなこと」を聞く問いが 1 つ増え、利用者の手間が増える。変更フローの組を使って、効果を確かめてから決めたい |
| 業務ルールに具体例を付ける（Specification by Example） | 業務ルールごとに「この入力ならこの結果」の例を付け、例をそのまま受け入れテストにする | Adzic の 514 人の調査で、例を使うチームは品質が高いと答えた。ただし自分で選んで答えた人の調査で、相関にすぎない。統制された実験は見つからない | データ項目の表には「例」の列がある。業務ルールの表には無い | 根拠が弱い。AI が実装するときに例が効くかは、設計の評価（消した関数の作り直し）で確かめられる |
| 誤用のシナリオ（misuse case） | 攻撃者や誤った操作をする人の立場からシナリオを書き、セキュリティの要件を導く | Sindre と Opdahl（2005）。正規のシナリオと結び付かない誤用のシナリオは役に立たないという批判がある。成果を測った評価は見つからない | ロールごとの操作の可否を確かめるシナリオはある | 今のロールのシナリオとどこまで重なるかを、実際のアプリの文書で確かめてから決めたい |

## 4. 今のままでよいもの、採らないもの

| 知見 | 判断 | 理由 |
|---|---|---|
| 要件の出どころをたどる（Gotel と Finkelstein） | 決定済み | 「追跡の問題の多くは、要件になる前の出どころ（誰が、なぜ）をたどれないことから起きる」という 100 人以上の実務家の調査の結果。前回入れた「元の資料の層」がこれに当たる |
| 視点を分けた点検（perspective-based reading） | 今のまま | 決まった手順なしに読むより欠陥を多く見つけるという追試はある。ただし、視点（利用者・設計者・試験者）ごとに見つかる欠陥が違うという結果は確かめられていない（Regnell ら）。isdd の 4 本の点検のプロンプトは、目的ごとに分かれている |
| 構造の決まりを自動の検査にする（fitness function、ArchUnit） | 今のまま | `dependency_checker.py` と対応表の検査が、すでにこれに当たる |
| 決まった文型（EARS） | 採らない | Rolls-Royce の事例で問題が減ったという報告はあるが、ほかの型との比較はできていない。isdd の業務ルールの表は「条件と結果」の列を持ち、同じ目的を表の形で果たしている |
| 用語の統一（DDD のユビキタス言語） | 今のまま | 用語集に「同義語」の列がある |
| 要件の優先度付け（MoSCoW など） | 採らない | isdd は業務課題に結び付く最小の要件だけを書く方針で、優先度で削る段階が無い |

## 5. 注意：根拠として使わない方がよい定説

- **「後の工程で見つかった欠陥ほど、直す費用が大きい」は、最近の調査では一貫して見られません。** Menzies らは 2006〜2014 年の 171 のプロジェクトを調べ、後の工程で直す手間が一貫して大きいとは言えなかったと報告しています。isdd の効果を説明するときに、この定説を根拠にしない方がよいです。根拠には、isdd 自身の計測を使います。
- **要件の問題の根本の原因は、組織と人のことが多いです。** NaPiRE（10 か国 228 社）では、上位の原因はひな形の不足ではなく、顧客と直接話せないこと、言葉の壁などでした。文書の形を良くしても、解決できるのは一部です。

## 確認事項

次の 2 問は互いに依存しないので、まとめてお聞きします。

**1. 「3 A」はどの問いへの答えか**

前回の確認事項は 2 問でした。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 前回の確認事項 2（3 つの実際のアプリの変更の履歴で、一緒に変わったのに関係が書かれていない組と、章をまたぐ組を数える）の A | モデルを動かさない集計を始める。元のリポジトリは読むだけ |
| B | 前々回の確認事項 3（質問の正解は AI が作り、10 問ほどをユーザーが確かめる）の A | 評価の計画に入れる。履歴の集計は、改めてお聞きする |

おすすめはありません。どちらの意図だったかをお知らせください。

**2. 2 章と 3 章の知見を、検討メモにどこまで足すか**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 2 章の 6 つを 4 章の案と 5 章の未決の事項に足し、3 章の 3 つを「評価してから決める」として 5 章に足す | OKF 化と同じ版で、要件と設計の書き方もまとめて変える。決めることが 9 つ増える |
| B | 分けた形と関係のグラフに直接関わる 4 つ（業務の前提、判断の記録、影響の見積もりと実績、干渉の候補）だけを足す。測れる非機能要件と曖昧な語の検出は、別のバックログにする | OKF 化の範囲を小さく保てる。2 つは別の版になり、評価を 2 回回すことになる |
| C | 足さない | 今の案のまま進める |

おすすめ：A。CLAUDE.md の「isdd 自身の変更は、できるだけ多くを 1 つの版にまとめる」に合います。測れる非機能要件と曖昧な語の検出は要件定義書の章と点検のチェッカーを変えるので、OKF 化で同じ所を直すときに一緒に直す方が、やり直しが出ません。

### ご依頼

検討メモの変更（前回と今回の 2 回分）は、まだコミットしていません。コミットしてよければお知らせください。

Sources:
- [Zave と Jackson の参照モデル（講義資料）](https://student.cs.uwaterloo.ca/~se463/pdfSlides/RE-referenceModel.pdf)
- [Seater ほか: Requirement progression（前提の明示）](https://www.mit.edu/~rseater/papers/REJ.pdf)
- [The Meaning of Requirements and Adaptation (arXiv 1209.1551)](https://arxiv.org/pdf/1209.1551)
- [Bass ほか: Quality attribute scenarios](https://people.ece.ubc.ca/matei/EECE417/BASS/ch04lev1sec3.html)
- [arc42: Specify quality requirements](https://quality.arc42.org/articles/specify-quality-requirements)
- [Femmer ほか: Rapid Quality Assurance with Requirements Smells](https://ar5iv.labs.arxiv.org/html/1611.08847)
- [Paska（arXiv 2305.07097）](https://arxiv.org/html/2305.07097v2)
- [Jansen と Bosch: Software Architecture as a Set of Architectural Design Decisions](https://www.bibsonomy.org/bibtex/21aa2dfe9e83593c3d5b81b0112da625c/leonardo)
- [Tofan の博士論文（設計知識の蒸発の調査）](https://core.ac.uk/download/232485824.pdf)
- [影響分析の評価（Musco ほか）](https://ar5iv.labs.arxiv.org/html/1812.06286)
- [動的な影響分析の精度（jss15）](https://chapering.github.io/pubs/jss15.pdf)
- [Feature interaction（FOSD 2013）](https://www.cs.cmu.edu/~ckaestne/pdf/FOSD13-fi.pdf)
- [Millet、Day、Joyce: 機能の相互作用の調べる範囲の絞り込み](https://cs.uwaterloo.ca/~nday/pdf/refereed/2018-MiDaJo-re.pdf)
- [Parnas: On the Criteria To Be Used in Decomposing Systems into Modules](https://cse.sc.edu/~mgv/csce330f24/ParnasCriteria.pdf)
- [Kazman ほか: Scenario-Based Analysis of Software Architecture](https://cs.uwaterloo.ca/research/tr/1995/45/CS95-45.pdf)
- [Adzic: Specification by Example, 10 years later](https://gojko.net/2020/03/17/sbe-10-years.html)
- [Sindre と Opdahl: Eliciting security requirements with misuse cases](https://www.ida.liu.se/~TDDC90/labs/lab-papers/21-sindre.pdf)
- [Gotel と Finkelstein: An Analysis of the Requirements Traceability Problem](https://discovery.ucl.ac.uk/749/)
- [Ciolkowski ほか: PBR の追試](https://core.ac.uk/works/31885195)
- [Regnell ほか: Are the perspectives really different?](https://link.springer.com/chapter/10.1007/978-3-642-29044-2_13)
- [Building Evolutionary Architectures: Fitness Functions](https://oreilly.com/library/view/building-evolutionary-architectures/9781491986356/ch02.html)
- [EARS（Mavin ほか）](https://research.manchester.ac.uk/en/publications/easy-approach-to-requirements-syntax-ears/)
- [要件の型の比較（Requirements Engineering 誌 2024）](https://link.springer.com/article/10.1007/s00766-024-00427-0)
- [Menzies ほか: Are Delayed Issues Harder to Resolve?](https://arxiv.org/abs/1609.04886)
- [NaPiRE（Méndez Fernández ほか）](https://arxiv.org/abs/1611.10288)

## 12. ユーザー（2026-12-19 23:45）

1 今残っている確認事項を全て詳細に説明して、選択肢も出して
2 A

## 13. Claude

2 の A を受けて、検討メモを更新します。

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Bash` Check what isdd stores under project history folders

# 残っている確認事項の全部

検討メモ（`docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md`）に、2 の A を記録しました。足したのは次の 4 か所です。コミットはしていません。

- 2 章：決定の行
- 3-8：ソフトウェア工学の知見の表
- 4 章：おすすめの 6 つ
- 5 章：おすすめの 6 つと、評価してから決める 3 つ

残っている確認事項は 26 問です。3 つに分けて、通し番号を付けました。「1A, 2B…」の形で、まとめて答えられます。

| 区分 | 番号 | 中身 |
|---|---|---|
| 評価の方法 | 1〜7 | OKF で分ける案を、モデルを動かしてどう評価するか。評価は案が決まってから回します。ここで決めるのは、変更要件の文書の「評価の方法」の章に書く中身です |
| 作業 | 8〜9 | モデルを動かさない集計を行うか。検討メモをコミットするか |
| OKF 化の未決の事項 | 10〜26 | 検討メモ 5 章の未決の事項 |

前に依存のある問いがあります（15 は 14 に、20 と 23 は 13 に依存）。依存する問いの選択肢は、前の問いでおすすめが選ばれた前提で書きました。違う答えを選んだ場合は、依存する問いを聞き直します。検討メモ 5 章の「点検のプロンプトとマニュアル」は、14（要件ごとの承認）が決まってからお聞きします。

前回の「3 A」は、7 か 8 のどちらかへの答えだと思います。両方を下に載せたので、改めてお答えください。

---

## 評価の方法（1〜7）

**1. 比べる条件**

分けた形で読む量が減るとき、その理由が「ファイルに分けたこと」なのか「読む一覧（作業に要るファイルをスクリプトが並べたもの）を渡したこと」なのかを切り分けるかどうかの問いです。読む一覧は、1 ファイルの文書でも、関係する行の行番号と見出しを出せば作れます。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 4 条件（1 ファイルのまま／分けて目次だけ／分けて読む一覧／1 ファイルのまま読む一覧）と、参考の「文書なし（コードだけ）」で比べる | 読む量が減る理由がどちらにあるか分かる。回数が 2 割ほど増える |
| B | 「1 ファイルのまま」と「分けて読む一覧」の 2 条件だけ | 安い。差が出ても理由は分からない |

おすすめ：A。「1 ファイルのままでも読む一覧で足りる」と分かれば、分ける理由は並行作業の衝突の検出と、要件ごとの承認だけになります。判断の材料が変わるためです。

**2. 設計の側の評価の形**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 先に安い評価を回す。過去の変更の依頼文を示し、変わる要件 ID と設計 ID を Haiku に挙げさせる（読むだけ）。差が出たら、関数を消して設計書から作り直させる評価を回す | 読む量と出来の関係を、安い順に確かめられる。文書を書き直す側の出来は測らない |
| B | A に加えて、「変更の依頼を実装し、文書も直す」評価も最初から計画に入れる | 分けた形で正しいファイルを直せるかまで分かる。1 回 15〜20 分の実行が 40 回ほど増える |
| C | 変更の依頼の実装だけを回す | 使い方に近い。差が出たとき、読む側の差か書く側の差かを分けにくい |

おすすめ：A。書く側を測る評価は、A の結果を見てから回すかを決めれば足ります。

**3. 要件の側でどこまで測るか**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 3 つを測る。(1) 読んで答える：理由・数値・作らないと決めたことの質問。(2) 関係を書く：並行作業の組 P4（業務ルールの変更とぶつかる）と P5（データ項目の名前の変更とぶつかる）で、Haiku が `x-isdd-uses` を書き、衝突が見つかるか。(3) 承認し直す範囲：モデルを動かさない | 分けた形の効果（並行作業、承認）と、損になりうる点の両方を測れる。損になりうる点とは、要件の理由が別のファイルに分かれて読まれなくなること |
| B | (2) 関係を書くだけ | バックログにある評価だけを済ませる |

おすすめ：A。計測 13 で要件定義書の効果のほとんどは「理由」の質問でした。分けた形で理由の点が落ちないかは、(1) でしか分かりません。追加の費用は短い実行の 12 回ほどです。

**4. 案を採るか決める基準**

CLAUDE.md の決まりで、合格の条件は評価を回す前に決めます。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 3 つとも満たせば採る。(1) 分けて読む一覧を渡した条件の合格が、1 ファイルのままの条件の合格以上。(2) 分けた形で理由の質問の点が下がらない。(3) 組 P4・P5 で、衝突を 5 回中 4 回以上見つける | 出来が落ちないことと、並行作業の効果が実際に出ることの両方を求める |
| B | A に「トークンか費用が 3 割以上減る」を足す | 読む量の効果まで求める |
| C | 回してから決める | 結果に合わせて基準を決めることになる |

おすすめ：A。読む量の効果は、1 ファイルのままでも読む一覧で得られる見込みがあります。分けるかどうかは「出来が落ちない」と「衝突を見つける」で判断するのが筋です。後から足した項目（業務の前提、干渉の候補など）の合格の条件は、変更要件の文書で項目ごとに決めます。

**5. RAG（埋め込みの検索）を評価に入れるか**

要件と設計の文書で、RAG とエージェントが自分で探す方式を比べた研究は見つかりませんでした。コードでの結果は割れています。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 入れない | 安い。RAG がよいかは分からないまま残る |
| B | 2 の安い評価（依頼文から変わる要件 ID と設計 ID を挙げる）にだけ、手元で動く多言語の埋め込みモデルの条件を 1 つ足す。文書は外へ送らない | RAG が効く見込みがいちばん高い場面で確かめられる。埋め込みモデルの準備が要る |
| C | すべての評価に入れる | ID から関係をたどる場面では、書いた関係をたどる方が確実だと予想がつく。それに対して費用が大きい |

おすすめ：B。ここで差が出なければ、RAG を採らない根拠が実測で揃うためです。

**6. 実装させる評価の題材**

総務システムは使いません（ユーザーの指示）。社内向けの開発基盤（（開発基盤のリポジトリ））と、コーディングエージェントの自動化（（自動化のリポジトリ））には、単体テストと E2E のフォルダがあります。Unity のゲームは、テストを手元で無人では回せません。次の 2 点はまだ確かめていません。

- 2 つのアプリのテストが Docker なしで回るか
- 過去の変更の記録（変更要件定義書と、そのときのコミット）が残っているか

| 案 | 内容 | 影響 |
|---|---|---|
| A | 開発基盤と自動化で実装させる。ゲームは読むだけの評価に使う | 手元のテストで採点できる。いちばん大きい文書（ゲーム）で実装の差は見ない |
| B | ゲームでも Unity のテストを回して実装させる | 大きい文書で差を見られる。Unity を無人で動かす準備が要り、外付け SSD に頼る |

おすすめ：A。まず 2 つで差が出るかを見れば足ります。

**7. 読んで答える評価の、質問の正解の作り方**

| 案 | 内容 | 影響 |
|---|---|---|
| A | AI（Opus）が文書から、質問と正解と根拠の場所を作る。そのうち 10 問ほどをユーザーに確かめてもらう | ユーザーの手間は 10 問分 |
| B | AI だけで作る | 手間は無い。正解の誤りは見つけられない |

おすすめ：A。実際のアプリの文書は人と AI で作ったものです。AI だけで正解を決めると、文書の読み違いがそのまま正解になるおそれがあります。

## 作業（8〜9）

**8. 変更の履歴で、後から分かった関係を数えるか（モデルを動かさない）**

3 つのアプリの git の履歴から、変更ごとに直された要件 ID と設計 ID を取り出します。文書は 1 ファイルなので、差分の行を ID に読み替えます。そのうえで、「何度も一緒に変わった組」のうち、次の 2 つを数えます。元のリポジトリは読むだけです。

- 関係が書かれていない組
- 章をまたぐ組

| 案 | 内容 | 影響 |
|---|---|---|
| A | 数える | 「別々の所にあった機能が、後で深い関係にあると分かる」ことが、実際の文書でどれくらい起きているか分かる。変更の履歴で関係の書き漏らしを見つけられるかも分かる |
| B | 数えない | 木の構造の決定（関係と目次で扱う）は、研究の結果だけが根拠のままになる |

おすすめ：A。手元の文書で、モデルを動かさずに確かめられます。

**9. 検討メモのコミット**

今日の 3 回分の追記がコミットされていません。今いるのは作業用のブランチ `notfolder/Harnessforce` です。前回までの検討メモは push 済みです。

| 案 | 内容 | 影響 |
|---|---|---|
| A | コミットして push する | ほかのマシンでも続きができる |
| B | コミットだけして、push はしない | このマシンにだけ残る |
| C | まだコミットしない | 決定が揃ってからまとめてコミットする。途中の変更は、このマシンの作業場所にだけある |

おすすめ：A。前回までと同じ扱いで、ほかのマシンから続けられるようにするためです。

## OKF 化の未決の事項（10〜26）

**10. ほかの決定で決まった 3 つの事項を、決定として閉じてよいか**

検討メモ 5 章には、次の 3 つが未決のまま残っています。今日の決定で中身が決まりました。

| 事項 | 決まった中身 | 決めた根拠 |
|---|---|---|
| 目次の作り | 設計書のフォルダはコードのモジュールに合わせる。目次は関係から複数作る（業務課題ごと、データごと、モジュールごと） | 木の構造の扱いの決定 |
| 要件定義書の階層の軸 | 章立てでフォルダを作る。業務課題ごとの見方は目次で作る | 同じ |
| 新しい関係の種類 | `x-isdd-uses` を足す | データ項目の ID の決定（案 A） |

| 案 | 内容 | 影響 |
|---|---|---|
| A | 3 つとも決定として閉じる | 未決の事項が 3 つ減る |
| B | 1 つずつ聞き直す | 決定の中身を変えたい所があれば、ここで変えられる |

おすすめ：A。

**11. ファイルに分ける単位**

6-1 の確かめで測った値です。ゲームの設計書を関数まで分けると 2,792 ファイル、クラスまでだと 1,087 ファイルでした。「1 つの設計要素を実装するときに読む量が、全体の 10% 以下」という条件は、関数までだと 10 個中 5 個、クラスまでだと 10 個中 10 個が満たしました（目次を含めて数えた場合）。

| 案 | 内容 | 影響 |
|---|---|---|
| A | クラスとモジュールまでを 1 ファイルにし、関数はクラスのファイルの中の行にする。関数の設計 ID は残し、コードとの対応も関数ごとに持つ | ファイル数が 4 割ほどになる。大きなクラスは 1 ファイルが大きくなる（ゲームの通信のクラスは 2.3 万字） |
| B | 関数まで 1 ファイルにする | 読む量はいちばん小さい。ファイル数が多く、人が目次で見るのが難しい |
| C | 対応表の粒度の設定（設計書第 7 章の `function` か `class`）に合わせて、プロジェクトごとに変える | 設定と形が一致する。チェッカーは 2 通りの形を読む |

おすすめ：A。読む量の条件を満たし、関数の粒度の追跡も失いません。

**12. 処理の流れなどの節から、要素への関係**

処理の流れ、状態遷移、画面ごとの設計のように、いくつもの要素にまたがる内容は「節」のファイルになります。6-1 の確かめでは、節が設計 ID を書いていたのは、ゲームで 234 節中 2 節だけでした。このままでは、読む一覧に関係する節が入りません。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 節の frontmatter に、関わる要素の ID を書く | 読む一覧が関係する節も出せる。書き漏らしの心配は `x-isdd-uses` と同じ |
| B | 書かない。読む一覧は、要素の名前で節を検索して補う | 書く手間は無い。名前が違うと見つからない |
| C | 節を作らず、内容をどれかの要素のファイルに入れる | 関係は要らない。1 つの流れが複数の要素に散る |

おすすめ：A。

**13. 関係と要素の種類の名前**

20 と 23 はこの問いに依存します。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 関係の種類と要素の種類を、1 つの表で固定する。関係の例：実現する（設計 → 要件）、使う（要素 → データ項目・業務ルール・前提）、確かめる（シナリオ → 要件）、実装する（設計 → コード）、置き換える（判断 → 判断）。要素の例：業務課題、機能、業務ルール、データ項目、前提、シナリオ、モジュール、クラス、判断、節 | チェッカーが、許されない関係（シナリオ → コード など）を落とせる。書き手によって書き方が変わらない |
| B | キーごとに決める | 決めるのは早い。種類が増えたとき、表が無いと食い違う |

おすすめ：A。

**14. 要件ごとの承認**

15 はこの問いに依存します。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 要件ごとに `verified`（承認したときの中身のハッシュと時刻）を持つ。承認の操作は今と同じく 1 回で、承認した要件にスクリプトが書き込む | 変更フローで承認し直す要件が、「ハッシュが合わない要件」として機械的に出る |
| B | 今と同じく、文書全体で 1 つの確認の記録を持つ | 形は変わらない。変更のとき、どの要件を読み直すかを人が決める |

おすすめ：A。

**15. 疑わしいリンク**

14 で A を選んだ前提で書いています。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 関係ごとに、相手の中身のハッシュを記録する。main を取り込んだあとに相手のハッシュが変わっていたら、検査が印を付ける。エージェントが見直して最終報告に出す。要件に関わるものは、承認のときに印を消す | ブランチの順番や時刻に頼らずに、並行作業の衝突（組 P4・P5）を見つけられる。14 と同じハッシュの仕組みを使う |
| B | 前回の試作の検査のまま（先に入った変更が書き換えたかを、コミットで比べる） | ハッシュを書く手間は無い。ブランチの順番に頼る |

おすすめ：A。

**16. 変更フローの表し方**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 変更ごとのフォルダに、変えた後の要素のファイルと、消す要素の一覧を置く（OpenSpec の形）。正本への反映は、今の決まりどおり実装後レビューが行う | 「実装していない変更を正本に重ねない」決まり（2026-11-03）を保てる。ブランチを使わない利用者でも安全 |
| B | ブランチの上で正本のファイルを直接直す。反映の段階を無くす | 仕組みは単純になる（変更設計書を正本に重ねて読む処理が要らない）。ブランチを使わずに既定のブランチで作業すると、実装していない変更が正本に入る |

おすすめ：A。isdd はブランチの運用を必須にしていない（作業の決まりの追加スキルは任意）ためです。

**17. 元の資料の層と記録**

今は、聞き取りの回答はファイルに残っていません。決め事の表（`decided_items.md`）と設計の判断（`design_decisions.md`）にだけ、一部が残ります。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 依頼文と聞き取りの回答を、変えないファイルとして残す。要件が出どころとしてそれを指す。変更ごとに 1 行を足す記録（`log.md`）を置く | 「なぜその要件があるか」を、回答の原文までたどれる |
| B | 今のまま | 形は変わらない。理由は要件の本文と決め事の表だけに残る |

おすすめ：A。追跡の問題の多くは出どころをたどれないことから起きる、という研究の結果（Gotel と Finkelstein）があります。

**18. OKF の版**

OKF は v0.1 から v0.3 のあいだに、互換性の無い変更が何度か入りました。v0.3 は「1.0 より前は minor でも互換性の無い変更がありうる」と定めています。

| 案 | 内容 | 影響 |
|---|---|---|
| A | v0.3 に固定し、`okf_version` を書く。OKF の版を上げることは isdd の変更として扱う | OKF の変更で isdd が突然壊れない |
| B | OKF の最新の版に追従する | 新しい機能（型付きの関係など）をすぐ使える。版が変わるたびに直しが要る |

おすすめ：A。

**19. 小さいプロジェクト**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 小さくても同じ形（分けた形）にする | チェッカーとスキルの手順が 1 通りで済む |
| B | 小さいときは 1 ファイルのままにする | 小さいプロジェクトのファイル数は減る。チェッカーが 2 通りの形を読むことになる |

おすすめ：A。小さい文書で悪くならないかは、3 の評価の (1) で確かめます。

**20. 業務の前提**

13 で A を選んだ前提で書いています。業務の前提とは、業務の世界について要件が頼っている仮定です。例：「社員番号は退職後も再利用しない」。

| 案 | 内容 | 影響 |
|---|---|---|
| A | ID 付きの要素にし、聞き取りで「前提にしていること」を聞く問いを足す | 前提を漏らしにくい。利用者への問いが 1 つ増える |
| B | ID 付きの要素にする。前提はエージェントが依頼と回答から書き出し、決め事の表と同じく承認のときに確かめる。問いは増やさない | 利用者の手間は増えない。書き出しの漏れは承認に頼る |
| C | 入れない | 今のまま |

おすすめ：B。決め事の表で、エージェントが書き出して承認で確かめる仕組みがすでに動いているためです。

**21. 測れる非機能要件**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 非機能要件の表に「条件」「応答」「測り方（数値）」の列を足す。測り方が空なら警告にする | 要件を試験できる形になる。「特に要求は無い」要件もあるので、エラーにはしない |
| B | 同じ列を足し、測り方が空ならエラーにする | 必ず数値になる。数値が無い要件で、数値を作らせることになる |
| C | 今のまま | 変わらない |

おすすめ：A。

**22. 曖昧な語の検出**

| 案 | 内容 | 影響 |
|---|---|---|
| A | `rq_integrity_checker.py` が曖昧な語（「適切に」「速やかに」「など」「必要に応じて」「可能な限り」など、チェッカーに固定した一覧）を警告として出す | 研究での適合率は 59〜89%。誤った警告も出るので止めない |
| B | エラーにする | 必ず直させる。誤った警告でも止まる |
| C | 入れない | 今のまま |

おすすめ：A。

**23. 判断の記録**

13 で A を選んだ前提で書いています。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 設計の判断を要素の種類「判断」にする。中身は、背景・選んだ案・採らなかった案と理由・状態の 4 つ。移す対象は、第 1 章の技術の選定、3-2 の排他の方式、連携ライブラリの採否、モック方式など。`design_decisions.md`（承認の記録）も判断の要素にまとめる。置き換えは `superseded_by` で表す | 判断と理由が 1 か所にまとまり、どの設計要素がどの判断に頼っているかをたどれる |
| B | 今の書き方のまま | 理由は各章に散ったまま。採らなかった案は残らないことがある |

おすすめ：A。

**24. 影響の見積もりと実績**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 変更設計のときに、読む一覧のスクリプトが影響の見積もりを記録する。実装後レビューで実際に変わった要素と比べ、漏れた組を報告して関係を足す | 関係の書き漏らしを、変更のたびに見つけて直せる |
| B | 比べない | 今のまま |

おすすめ：A。

**25. 機能どうしの干渉の候補**

| 案 | 内容 | 影響 |
|---|---|---|
| A | 同じデータ項目か同じ状態遷移を使う業務ルールの組を、スクリプトが並べる。要件の点検で「両方が同時に当てはまるとき、どちらが優先か」を確かめる。組の数が多すぎる場合の上限は、3 つのアプリで数えてから決める | 別々に書いた業務ルールの干渉を、書いた時点で見つけられる |
| B | 出さない | 今のまま |

おすすめ：A。

**26. 評価してから決める 3 つの扱い**

3 つとは、次のものです。
- 変わりやすい所から分ける：聞き取りで今後の変更を聞き、設計でそれを隠すモジュールを決める。
- 業務ルールの具体例：例の列を足し、テストに使う。
- 誤用のシナリオ：権限の無い人や誤った操作のシナリオを足す。

| 案 | 内容 | 影響 |
|---|---|---|
| A | 3 つとも今回の評価に入れる | 1 つの版で全部を決められる。変わりやすい所は、聞き取りの問いを変えて利用者の対話で確かめる必要があり、手間が大きい |
| B | 安く確かめられる 2 つだけを今回の評価に入れる。具体例は、関数を作り直す評価に「例あり」の条件を 1 つ足す。誤用は、3 つのアプリのシナリオとの重なりをモデルを動かさずに数える。変わりやすい所は次の版で扱う | 費用を抑えて 2 つを決められる |
| C | 入れない | 3 つとも次の版で扱う |

おすすめ：B。変わりやすい所だけは、聞き取りの手順を変えて利用者の対話で確かめる必要があるためです。

## 14. ユーザー（2026-12-19 23:53）

1 A
2 A
3 A
4 A
5 A
6 A
7 A
8 A
9 A ブランチ名を変えたい。適切なブランチ名に変更できますか？
10 A
11 A
12 A
13 A
14 A
15 A
16 A
17 A
18 A
19 A
20 B
21 A
22 A
23 A
24 A
25 A
26 A
上記を記録してセッション移行の準備をしてpushして

## 15. Claude

記録から始めます。まず検討メモの 5 章の今の中身を読みます。

> 🔧 `Bash` Show memo sections, git state, upstream and PRs

> 🔧 `Read` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Edit` /Users/notfolder/orca/workspaces/isdd/Harnessforce/docs/検討中/2026-12-19-要件定義書と設計書のOKF化の検討メモ.md

> 🔧 `Bash` Check remote branches, PRs, repo name, worktrees

> 🔧 `Bash` Look for Orca metadata that tracks the branch name

> 🔧 `Bash` Find Orca app data referencing the branch

> 🔧 `Bash` Check Orca app data for branch references

検討メモへの記録が終わりました。次に、セッションの引き継ぎ準備のスキルを使います。

> 🔧 `Skill`

> 🔧 `Bash` Get time, latest session logs, history dirs, CLAUDE.md size
