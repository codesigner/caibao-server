#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
firmware=${CAIBAO_FIRMWARE:-"$root/../caibao"}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-c++}" -std=c++17 -Wall -Wextra -Werror -I"$firmware/caibao" \
    "$root/caibao/tests/focus.cc" -o "$tmp/focus"
. "$root/caibao/runtime.sh"
touch .caibao-test
echo '{}' > data/.config.yaml
export NO_PROXY=127.0.0.1 no_proxy=127.0.0.1
unset GEMINI_API_KEY GOOGLE_API_KEY
python -B "$root/caibao/tests/session.py"
cp "$root/caibao/profile.yaml" data/.config.yaml
python -B "$root/caibao/tests/voice.py"
install_gemini
GEMINI_API_KEY=local-test-only python -B "$root/caibao/tests/voice.py"
