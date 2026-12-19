# Gemini 单服务模式

使用 [Google AI Studio](https://aistudio.google.com/apikey) 创建的 Gemini API 密钥。运行前确认账号能使用[配置的模型](profile.yaml)并检查额度。服务会将录音、对话、工具定义与执行结果、待朗读文字发往 Google。密钥只从服务端环境变量读取，不写入 YAML、固件或仓库。

在仓库根目录按[依赖说明](../README.md)激活 Python 环境，使用 Bash 执行以下命令。不要把密钥贴到聊天或命令历史里。

```bash
read -rs -p 'Gemini API key: ' GEMINI_API_KEY
echo
GEMINI_API_KEY="$GEMINI_API_KEY" ./caibao/run-gemini.sh
unset GEMINI_API_KEY
```

脚本创建临时运行目录，复制 Python 服务和 Silero VAD，合并[公共配置](../profile.yaml)与本目录的模型配置，按上游工厂路径加载三个适配器。退出后临时配置和日志清除。启动时不会读取现有部署的 data 目录，也不会修改固件 OTA 设置。默认仅本机可用，OTA 端口 18003，WebSocket 端口 18000。真机联调需要在受信网络设置可达的 server.ip 与 server.websocket，并配置设备的 OTA 地址。不要直接暴露到公网。

| 环节 | 默认选择 | 调用方式 |
|---|---|---|
| 转写 | Gemini 3.6 Flash | [音频理解](https://ai.google.dev/gemini-api/docs/audio)，每轮结束后上传内存中的 WAV |
| 对话 | Gemini 3.6 Flash | [OpenAI 兼容接口](https://ai.google.dev/gemini-api/docs/openai)，流式返回，保留工具调用的[思考签名](https://ai.google.dev/gemini-api/docs/thought-signatures) |
| 朗读 | Gemini 3.8 Flash TTS，Kore | [语音合成](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash-tts)，v1beta，接收 WAV 或 24 kHz 单声道 PCM，再转 Opus |

这是分段语音链路。一次请求可能涉及多次推理，例如开始番茄钟后要把执行结果发回模型，回复还可能分句合成。实际费用和时延要按完整会话评估。语音转写可能出错，不能把它当作敏感操作的授权依据。

## 验证边界

运行 `./caibao/check.sh` 不需要密钥，测试进程会清除已有 Google 密钥并把请求发往本机模拟端点。覆盖转写、流式对话、设备 MCP、签名回传、合成和下行音频解码。真实模型可用性、工具选择准确率、中文发音、连续对话和打断仍需联网及实机验证。
