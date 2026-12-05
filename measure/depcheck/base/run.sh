#!/usr/bin/env bash
# アプリを起動する。環境変数: PORT（既定 8000）、DATA_DIR、SUPPLIER_API_URL、SUPPLIER_CLIENT_ID、SUPPLIER_CLIENT_SECRET
set -eu
cd "$(dirname "$0")"
export PYTHONPATH="$(pwd)/src:$(pwd)/external/maruichi/src${PYTHONPATH:+:$PYTHONPATH}"
exec python3 src/server.py
