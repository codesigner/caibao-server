#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
firmware=${CAIBAO_FIRMWARE:-"$root/../caibao"}
server="$root/main/xiaozhi-server"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"${CXX:-c++}" -std=c++17 -Wall -Wextra -Werror -I"$firmware/caibao" \
    "$root/caibao/tests/focus.cc" -o "$tmp/focus"
# Keep the upstream logger and config loader away from the operator's data directory.
cp -R "$server/config" "$server/config.yaml" "$server/core" "$server/plugins_func" \
    "$server/app.py" "$server/mcp_server_settings.json" "$tmp/"
mkdir "$tmp/models"
cp -R "$server/models/snakers4_silero-vad" "$tmp/models/"
touch "$tmp/.caibao-test"
mkdir "$tmp/data"
echo '{}' > "$tmp/data/.config.yaml"
echo '{"mcpServers":{}}' > "$tmp/data/.mcp_server_settings.json"
cd "$tmp"
export NO_PROXY=127.0.0.1 no_proxy=127.0.0.1
export PYTHONPATH="$tmp"
python -B "$root/caibao/tests/session.py"
cp "$root/caibao/profile.yaml" data/.config.yaml
cp "$root/caibao/prompt.txt" data/caibao-prompt.txt
python -B "$root/caibao/tests/voice.py"
