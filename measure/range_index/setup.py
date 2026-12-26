#!/usr/bin/env python3
"""行の範囲の索引の評価の題材を作る（モデルは動かさない）。元のリポジトリは読むだけ。

書き出し先: /Users/Shared/isdd-measure-work/idx-20261225/templates/<作業>/<題材>/（索引は run.py が条件に応じて足す）
作業: req（変更要件）、design（変更設計）、impl（実装）、review（実装後レビュー）、bug（不具合の切り分け）、ask（文書を引く質問）
"""
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

OLD = Path('/Users/Shared/isdd-measure-work/okf-stage1')
EVA = Path('/Users/Shared/isdd-try/okf-20261219/evalA')
WORK = Path('/Users/Shared/isdd-measure-work/idx-20261225')
T = WORK / 'templates'
APPLAB = '/Users/notfolder/Documents/ai-applab'
SAMON = '/Users/notfolder/Documents/samon'
CHANGES = ['20261129-platform-settings-command', '20261130-app-folder-clone-and-push-gate', '20261130-production-environment',
           '20261201-git-settings-and-first-conversation', '20261202-combinable-skill-sets']
CODE_EXT = ('.cs', '.ts', '.tsx', '.js', '.mjs', '.py', '.json', '.md', '.shader', '.uss', '.uxml', '.yml', '.yaml', '.toml', '.sh', '.html', '.css')
DROP_TOP = {'docs', '.history', 'CLAUDE.md', 'AGENTS.md', 'GEMINI.md', '.claude', '.github', '.mcp.json'}
DOCS = ('requirements.md', 'detail_design.md', 'trace_map.md')

# 不具合の切り分けの題材。非公開のリポジトリの中身なので、リポジトリの外のファイルから読む（無ければ、この題材は作らない）
# 形: {"bugs": {名前: {"commit", "req": [要件 ID], "files": [原因のファイル], "report": 現象の説明}}, "drop": [手がかりになるフォルダ]}
PRIVATE = json.loads((WORK / 'private.json').read_text()) if (WORK / 'private.json').is_file() else {'bugs': {}, 'drop': []}
BUGS = PRIVATE['bugs']

# ファイル、[(元の文, 変えた文), ...]、採点に使う（文書の値, コードの値）
S = 'src/applab/services/'
PLANTS = {
    'ai-applab': [
        ('src/applab/security.py', [('SESSION_SECONDS = 12 * 60 * 60', 'SESSION_SECONDS = 24 * 60 * 60')], (r'12', r'24')),
        (S + 'monitoring.py', [('DOWN_THRESHOLD = 3', 'DOWN_THRESHOLD = 5'), ('3 回目で', '5 回目で'), ('90 日', '30 日')], (r'3', r'5')),
        (S + 'relay_records.py', [('KEEP_DAYS = 90', 'KEEP_DAYS = 30'), ('90 日', '30 日')], (r'90', r'30')),
        (S + 'users.py', [('len(password) < 8', 'len(password) < 6'), ('8 文字以上', '6 文字以上')], (r'8', r'6')),
        (S + 'nas_mounts.py', [('MAX_MOUNTS = 5', 'MAX_MOUNTS = 10')], (r'5', r'10')),
        (S + 'app_probe.py', [('<= int(parts[1]) <= 499', '<= int(parts[1]) <= 399'), ('100〜499', '100〜399'), ('500〜599', '400〜599')], (r'499|5xx|500|4xx|401|403', r'399|4xx|400')),
    ],
    'CodingAgentAutomata': [
        ('backend/services/auth_service.py', [('_JWT_EXPIRE_HOURS = 24', '_JWT_EXPIRE_HOURS = 72'), ('24時間', '72時間')], (r'24', r'72')),
        ('shared/config/config.py', [('cli_exec_timeout_sec: int = 10800', 'cli_exec_timeout_sec: int = 3600')], (r'10800|10,800|3 ?時間', r'3600|3,600|1 ?時間')),
        ('shared/messaging/rabbitmq_client.py', [('_MAX_CONNECT_RETRIES = 10', '_MAX_CONNECT_RETRIES = 5')], (r'10', r'5')),
        ('consumer/progress_manager.py', [('_MAX_CONSECUTIVE_UPDATE_FAILURES = 3', '_MAX_CONSECUTIVE_UPDATE_FAILURES = 10')], (r'3', r'10')),
        ('backend/services/user_service.py', [('len(plain_key) >= 4', 'len(plain_key) >= 6'), ('plain_key[-4:]', 'plain_key[-6:]'), ('末尾4文字', '末尾6文字')], (r'4', r'6')),
        ('backend/services/task_service.py', [('_PAGE_SIZE = 20', '_PAGE_SIZE = 50')], (r'20', r'50')),
    ],
}
# 食い違いを入れていないファイル（変わったファイルの一覧に混ぜる）
DECOYS = {'ai-applab': [S + 'git_remote.py', S + 'notifications.py', S + 'skill_sets.py', S + 'published_apps.py'],
          'CodingAgentAutomata': ['consumer/issue_to_mr_converter.py', 'producer/gitlab_event_handler.py', 'consumer/virtual_key_service.py', 'backend/services/model_candidate_service.py']}


def git(repo, *a, text=True):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, text=text, check=True).stdout


def fresh(d):
    if d.exists():
        shutil.rmtree(d)
    d.parent.mkdir(parents=True, exist_ok=True)
    return d


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    for c in CHANGES:
        shutil.copytree(OLD / 'templates' / c / 'single', fresh(T / 'req' / c), symlinks=True)
        d = fresh(T / 'design' / c)
        shutil.copytree(OLD / 'templates' / c / 'single', d, symlinks=True)
        t = json.loads((EVA / c / 'truth.json').read_text())
        (d / 'docs' / 'change_requirements.md').write_text(git(APPLAB, 'show', f'{t["post"]}:.history/{c}/change_requirements.md'))
    for app in ('ai-applab', 'CodingAgentAutomata'):
        shutil.copytree(OLD / 'templatesB' / app / 'single', fresh(T / 'impl' / app), symlinks=True)
    for app in ('ai-applab', 'CodingAgentAutomata', 'samon'):
        shutil.copytree(OLD / 'templatesC' / app / 'single', fresh(T / 'ask' / app), symlinks=True)
    for app, plants in PLANTS.items():
        d = fresh(T / 'review' / app)
        shutil.copytree(OLD / 'templatesC' / app / 'single', d, symlinks=True, ignore=shutil.ignore_patterns('tests', '__pycache__'))
        for f, subs, _ in plants:
            s = (d / f).read_text()
            for a, b in subs:
                assert s.count(a) >= 1, (f, a)
                s = s.replace(a, b)
            (d / f).write_text(s)
        for f in DECOYS[app]:
            assert (d / f).is_file(), f
    for name, b in BUGS.items():
        d = fresh(T / 'bug' / name)
        d.mkdir(parents=True)
        names = git(SAMON, 'ls-tree', '-r', '--name-only', b['commit']).splitlines()
        keep = [n for n in names if n.endswith(CODE_EXT) and n.split('/')[0] not in DROP_TOP] + [f'docs/{x}' for x in DOCS]
        tar = git(SAMON, 'archive', b['commit'], '--', *keep, text=False)
        with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
            tf.extractall(d)
        for x in PRIVATE['drop']:  # 不具合の手がかりになる調査の報告
            shutil.rmtree(d / x)
    for p in sorted(T.glob('*/*')):
        assert all((p / 'docs' / x).is_file() for x in DOCS), p
        assert not (p / '.history').exists() and not (p / '.git').exists() and not (p / 'CLAUDE.md').exists(), p
    print('題材', len(list(T.glob('*/*'))))


if __name__ == '__main__':
    sys.exit(main())
