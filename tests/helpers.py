"""テストの共通部品。チェッカーを外からコマンドとして実行し、終了コードと出力を返す。"""

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path
from typing import List, Optional, Tuple

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "shared" / "scripts"

# テストが作るリポジトリに、実行したマシンの git の設定（core.hooksPath など）を効かせない
os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
os.environ["GIT_CONFIG_SYSTEM"] = os.devnull


def run_script(name: str, args: List[str], cwd: Optional[Path] = None, scripts_dir: Path = SCRIPTS,
               extra_env: Optional[dict] = None) -> Tuple[int, str]:
    """scripts_dir/<name>（既定は shared/scripts）を実行し、(終了コード, 標準出力と標準エラー) を返す"""
    # 実行したマシンのホームに入っている追加スキル（isdd-ext-*）を拾わないようにする
    env = dict(os.environ, ISDD_EXT_NO_USER="1", **(extra_env or {}))
    proc = subprocess.run(
        [sys.executable, str(scripts_dir / name), *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        env=env,
    )
    return proc.returncode, proc.stdout + proc.stderr


def write(root: Path, rel: str, content: str) -> Path:
    """root/rel に、先頭の共通インデントを外した content を書く"""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
    return path


class TempDirMixin:
    """各テストに一時ディレクトリ self.tmp を用意する"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()
