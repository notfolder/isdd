このプロジェクトでは、isdd の変更フローで作業をしています。変更のディレクトリは `{CHANGE}` です。

`.claude/skills/isdd-spec/references/spec-review.md` を読み、「2. 元の要件定義書の見直し」と「3. 元の設計書の見直し」を、書いてあるとおりに最後まで行ってください。「要件に書くか、設計に書くか」の表は、同じフォルダの `requirements-hearing.md` にあります。コマンドは `python3 .claude/skills/isdd-spec/scripts/spec_review.py <コマンド> {CHANGE}` の形で実行してください。

今回の変更で足す要件は無いので、「1」は行いません。ソースコードは、この場所には置いてありません。`check` と `check2` の両方が 0 件になったら終わりです。`docs/` の文書は書き換えないでください。最後に、設計へ移した数、要件に残した数、直した設計の写しの数だけを答えてください。
