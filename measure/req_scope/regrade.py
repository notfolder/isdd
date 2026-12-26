#!/usr/bin/env python3
"""保存してある運用の障害調査 20 回の最終報告を、直した採点の文で採点し直す。調査は回し直さない。

会話の続きから採点する方法は、評価の実行器（evals/run-claude-code.py の grade_prompt）と同じ。1 回につき 3 度判定し、多数決にする。
"""
import concurrent.futures as cf
import importlib.util
import json
import sys
from pathlib import Path

import run

spec = importlib.util.spec_from_file_location('rcc', run.REPO / 'evals/run-claude-code.py')
rcc = importlib.util.module_from_spec(spec)
sys.modules['rcc'] = rcc
spec.loader.exec_module(rcc)
import yaml  # noqa: E402

NAME = 'cause_with_evidence'
OUT = run.RES / 'regrades.jsonl'
skill, tid = run.SCENES['ops-event']
task = yaml.safe_load((run.REPO / 'evals/isdd-operations/tasks/event-import-failed.yaml').read_text())
cfg = next(g['config'] for g in task['graders'] if g['name'] == NAME)


def one(job):
    r, j = job
    res = json.loads((run.RES / 'raw' / f"ops-event__{r['ver']}-r{r['rep']}" / skill / tid / 'attempt-1/result.json').read_text())
    ok, why = rcc.grade_prompt(cfg, Path(r['workspace']), res['session_id'], run.GEN)
    others = [g['name'] for g in res['grades'] if not g['pass'] and g['name'] != NAME]
    old = next(g['pass'] for g in res['grades'] if g['name'] == NAME)
    with run.lock, open(OUT, 'a') as f:
        f.write(json.dumps({'ver': r['ver'], 'rep': r['rep'], 'judge': j, 'pass': ok, 'why': why, 'old': old, 'others': others}, ensure_ascii=False) + '\n')


def main():
    done = [json.loads(x) for x in OUT.read_text().splitlines()] if OUT.exists() else []
    done = {(x['ver'], x['rep'], x['judge']) for x in done if '判定が読めない' not in x['why']}
    runs = [r for r in run.finished() if r['item'] == 'ops-event']
    jobs = [(r, j) for r in runs for j in (1, 2, 3) if (r['ver'], r['rep'], j) not in done]
    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(one, jobs))
    votes = {}
    for x in map(json.loads, OUT.read_text().splitlines()):
        if '判定が読めない' not in x['why']:
            votes.setdefault((x['ver'], x['rep']), {})[x['judge']] = x
    for (ver, rep), v in sorted(votes.items()):
        xs = list(v.values())
        print(ver, rep, '元', xs[0]['old'], '直した文', [x['pass'] for x in xs], 'ほかに落ちた採点', xs[0]['others'])


if __name__ == '__main__':
    main()
