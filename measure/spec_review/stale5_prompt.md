この変更は、{WRITTEN}を書き終わり、実装はまだ始めていません。変更のディレクトリは `{CHANGE}` です。

`.claude/skills/isdd-spec/references/spec-review.md` の「5. 変更のあとに間違いになる行を直す」を読み、そのとおりに、{TARGET}に対して行ってください。ほかの章の作業（書き分けの見直し、値の写し、似た既存のもの）は行わないでください。

- `{COMMAND}` は `python3 .claude/skills/isdd-spec/scripts/spec_review.py {COMMAND} {CHANGE}` で実行します。
- 手順の 4 の `{CHECK}` の代わりに、`python3 scripts/isdd/stale_check.py {KIND} {CHANGE}` を実行し、0 件になるまで直してください。
- 判断をスクリプトで作らず、自分で読んで決めてください。サブエージェントは使わないでください。`{CHANGE}/review/` のほかのファイルは変えないでください。

終わったら、件数だけを答えてください。
