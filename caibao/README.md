# 菜包服务端

[设备固件](https://github.com/codesigner/caibao)与后端分别维护。后端基于 [xinnan-tech/xiaozhi-esp32-server 的 96e31e25](https://github.com/xinnan-tech/xiaozhi-esp32-server/tree/96e31e25bedd52cb6a9bcbb16e1f1651d3bac660)，保留 MIT 许可。首轮使用单个 Python 服务，直接读取本地配置，不需要管理台、MySQL 或 Redis。

使用 Gemini 时直接参考[Gemini 启动说明](gemini/README.md)。下方的手工配置步骤适用于其他 OpenAI 兼容服务。

## 不刷机验证

在 Linux 安装 Python 3.12、C++17 编译器、libopus 和 FFmpeg。把两个仓库放在同一目录下，在本仓库根目录执行。已用固件 [15dacbd0](https://github.com/codesigner/caibao/tree/15dacbd0) 验证。若固件在别处，设置环境变量 `CAIBAO_FIRMWARE` 指向其 Git 根目录。

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r caibao/requirements.txt
./caibao/check.sh
```

检查脚本在临时目录运行，使用动态本机端口，不读取部署用的 data 目录。三组测试各输出一次 OK。故意重复启动时会出现一条预期的 MCP 错误日志。

| 测试 | 实际执行 | 模拟部分 |
|---|---|---|
| [会话](tests/session.py) | 上游 hello、分页发现、工具名称转换、调用和状态回传。重复启动被拒绝，随后查询、暂停、继续、停止 | WebSocket 两端由测试驱动，覆盖两种失败回复 |
| [音频往返](tests/voice.py) | 启动上游 app.py，获取 OTA 配置，通过带令牌的 WebSocket 发送 20 帧 16 kHz Opus。服务端解码、请求转写、处理流式工具调用、读取设备结果、请求合成。客户端解码下行 Opus | 输入和输出为测试音，ASR 返回固定中文，模型返回固定工具调用和回复，TTS 返回 WAV |

另用 [Gemini 配置](gemini/profile.yaml)重跑完整音频往返，覆盖 Google 音频接口和工具签名。

测试编译固件的 [FocusTimer](https://github.com/codesigner/caibao/blob/15dacbd0/caibao/focus/timer.h)。[主机适配器](tests/focus.cc)固定时间并模拟设备状态文本。工具声明按固件接口手工构造。尚未运行 ESP-IDF 调度、真实语音推理、唤醒或扬声器。音频测试使用手动停止录音，不衡量自动断句效果。

## 对接真实服务

[profile.yaml](profile.yaml) 是本机配置样例，三个模型地址均为占位值。启动测试时才有临时模型接口。日常运行前需要配置实际服务。先激活上面的环境，然后执行以下命令。已存在配置时请合并所需字段，保留原有设置。

```sh
cd main/xiaozhi-server
umask 077
mkdir -p data
cp -n ../../caibao/profile.yaml data/.config.yaml
cp -n ../../caibao/prompt.txt data/caibao-prompt.txt
```

在本地 `data/.config.yaml` 中设置以下三项的地址、模型名、密钥和适用的声音。仅在服务主机保存密钥。不要将私有配置、日志、录音或完整会话提交到 Git。

| 配置段 | 地址字段 | 服务要求 |
|---|---|---|
| ASR.OpenaiASR | base_url | 完整的音频转写路径，接受 WAV 文件并返回 text |
| LLM.CaibaoLLM | base_url | OpenAI 兼容 API 根路径，支持流式 Chat Completions 和工具调用 |
| TTS.OpenAITTS | api_url | 完整的语音合成路径，输出 WAV |

运行 `python app.py`。默认仅监听本机，OTA 路径为 `http://127.0.0.1:18003/xiaozhi/ota/`，WebSocket 为 `ws://127.0.0.1:18000/xiaozhi/v1/`。以配置为准，上游启动日志会展示自动探测的局域网地址。设备访问需要在受信网络配置可达的监听地址与 server.websocket，并将设备 OTA 地址切到自建服务。不要直接暴露到公网。OTA 会下发会话令牌，不能将其当作家庭成员身份验证。配置云端服务后，音频、文本和工具返回值会发往所选服务，实际费用取决于服务商。

## 架构审查与维护

- [连接处理](../main/xiaozhi-server/core/connection.py)把对话、取消和工具执行放在同一会话里。设备调用可与用户打断交错。已经在设备执行的操作不会随语音取消自动撤销。超时后应先查询设备状态，避免重复启动。
- [设备工具](../main/xiaozhi-server/core/providers/tools/device_mcp/mcp_handler.py)按连接发现。模型侧名称为 `self_focus_start`，发送到设备时还原为 `self.focus.start`。沿用上游注册表和执行器。当前唯一的上游运行时代码修改是保留新版 MCP 失败响应中首个有效的文本原因。旧版 JSON-RPC 错误和已有 error 字段继续生效。
- [转写](../main/xiaozhi-server/core/providers/asr/openai.py)与[合成](../main/xiaozhi-server/core/providers/tts/openai.py)的异步方法内部使用同步 HTTP，转写请求没有显式超时。接入真实供应商后先测慢请求、第二台设备同时说话和中途打断，再决定如何隔离阻塞。单会话本机结果不能推断并发能力。
- [配置](profile.yaml)、提示词和测试集中在本目录。后续先验证一个真实服务组合，再增加模型路由和家庭技能。升级时对照基线检查主程序差异，重跑上述测试及上游 tests/core/providers/tools。
