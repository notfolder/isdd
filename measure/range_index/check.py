#!/usr/bin/env python3
"""段階ごとの確かめ（モデルは動かさない）: エラーの付いた回、作業フォルダの外を読んだ跡。使い方: check.py <作業>..."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'okf_stage1'), str(HERE)]
import leakcheck  # noqa: E402

RES = Path('/Users/Shared/isdd-measure-work/idx-20261225/results')
leakcheck.OUTSIDE = leakcheck.re.compile(leakcheck.OUTSIDE.pattern + r'|/Users/Shared/isdd-measure-work/idx-20261225/(?:sealed/[0-9a-f]{32}|templates|results)')
bad = 0
for task in sys.argv[1:]:
    rows = [json.loads(x) for x in (RES / task / 'runs.jsonl').read_text().splitlines()]
    err = [r for r in rows if r.get('error')]
    for r in rows:
        leaks, wide, outside = leakcheck.scan(RES / task / 'raw' / f'{r["item"]}__{r["cond"]}-r{r["rep"]}.jsonl', r['workdir'])
        if leaks or wide or outside:
            print(task, r['item'], r['cond'], r['rep'], '外の中身', leaks[:2], '広い検索', wide[:2], '外のパス', sorted(set(outside))[:3])
        bad += bool(leaks)
    print(f'{task}: {len(rows)} 回、エラー {len(err)}、索引ありで索引を使わなかった回 {sum(1 for r in rows if r["cond"] == "index" and not r["index_runs"])}')
print('外の中身が結果に出た回:', bad)
sys.exit(1 if bad else 0)
