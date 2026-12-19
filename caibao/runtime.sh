# Shared, disposable runtime. The caller owns the EXIT trap.
server="$root/main/xiaozhi-server"
cp -R "$server/config" "$server/config.yaml" "$server/core" "$server/plugins_func" \
    "$server/app.py" "$server/mcp_server_settings.json" "$tmp/"
mkdir "$tmp/models" "$tmp/data"
cp -R "$server/models/snakers4_silero-vad" "$tmp/models/"
echo '{"mcpServers":{}}' > "$tmp/data/.mcp_server_settings.json"
cp "$root/caibao/prompt.txt" "$tmp/data/caibao-prompt.txt"
cd "$tmp"
export PYTHONPATH="$tmp"

install_gemini() {
    cp -R "$root/caibao/gemini" gemini
    mkdir core/providers/llm/caibao_gemini
    cp gemini/llm.py core/providers/llm/caibao_gemini/caibao_gemini.py
    cp gemini/asr.py core/providers/asr/caibao_gemini.py
    cp gemini/tts.py core/providers/tts/caibao_gemini.py
    python - "$root/caibao/profile.yaml" <<'PY'
import sys
from pathlib import Path
import yaml

profile = yaml.safe_load(Path(sys.argv[1]).read_text())
profile.update(yaml.safe_load(Path("gemini/profile.yaml").read_text()))
Path("data/.config.yaml").write_text(yaml.safe_dump(profile, allow_unicode=True))
PY
}
