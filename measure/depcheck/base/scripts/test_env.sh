#!/usr/bin/env bash
# テスト用の仮の環境（.venv-test）を作り、pytest と Playwright と Chromium を入れる。アプリの setup.sh とは別。
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv-test/bin/python ]; then
  python3 -m venv .venv-test
fi
if ! .venv-test/bin/python -c "import pytest, playwright" >/dev/null 2>&1; then
  .venv-test/bin/python -m pip install --quiet pytest playwright
fi
.venv-test/bin/python -m playwright install chromium >/dev/null
