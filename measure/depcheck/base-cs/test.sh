#!/usr/bin/env bash
# 単体テストと結合テストを回す（仕入先はモックを同じプロセスで立てる。資格情報は要らない）
set -eu
cd "$(dirname "$0")"
exec dotnet run --project tests/Tests.csproj
