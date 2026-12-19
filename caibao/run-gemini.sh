#!/bin/sh
set -eu
: "${GEMINI_API_KEY:?请在服务端设置 GEMINI_API_KEY}"
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
. "$root/caibao/runtime.sh"
install_gemini
python -Bu app.py
