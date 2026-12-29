"""段階 4 の 2 回目で使う検査。書き分けの見直し（level.md）を省き、直し漏れの部分だけを製品の関数で確かめる。
python3 stale_check.py <R か D> <変更のディレクトリ> / save <変更のディレクトリ>（実行器だけが使う）"""
import sys
from pathlib import Path
sys.path.insert(0, '.claude/skills/isdd-spec/scripts')
import spec_review as s
s.OUT = Path(sys.argv[2]) / 'review'
s.LEVEL, s.FIX, s.STALE = s.OUT / 'level.md', s.OUT / 'copies_fix.md', s.OUT / 'stale.md'
if sys.argv[1] == 'save':
    a, b = s.outdated('R', [], s.LEVEL), s.outdated('D', [], s.FIX)
    sys.exit(s.report(f'直す {len(a[0]) + len(b[0])}', a[1] + b[1] or s.save([], [], [], a[0] + b[0])))
edits, bad = s.outdated(sys.argv[1], [], s.LEVEL)
sys.exit(s.report(f'変更に合わせて直す {len(edits)}', bad or s.save([], [], [], edits) or s.reread(sys.argv[1], edits)))
