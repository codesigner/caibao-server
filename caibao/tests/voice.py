"""Actual app.py with loopback ASR, streaming model and TTS fixtures."""

import asyncio
import io
import json
import math
import socket
import struct
import sys
import unittest
import wave
from pathlib import Path

import aiohttp
import opuslib_next as opus
import yaml
from aiohttp import web
from session import AUDIO, CONTROL, HOST, PLAN, START
from websockets.asyncio.client import connect

QUESTION = "帮我开始一个25分钟的番茄钟"
ANSWER = "好的，已经开始25分钟专注。"


def tone(rate, samples):
    return b"".join(
        struct.pack("<h", int(5000 * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(samples)
    )


def wav():
    data = io.BytesIO()
    with wave.open(data, "wb") as audio:
        audio.setparams((1, 2, 24000, 0, "NONE", ""))
        audio.writeframes(tone(24000, 12000))
    return data.getvalue()


class Voice(unittest.IsolatedAsyncioTestCase):
    async def test_voice(self):
        self.calls = []
        app = web.Application()
        app.router.add_post("/v1/audio/transcriptions", self.asr)
        app.router.add_post("/v1/chat/completions", self.chat)
        app.router.add_post("/v1/audio/speech", self.tts)
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, HOST, 0).start()
        # Only check.sh provides the disposable runtime and the compiled timer.
        self.assertTrue(Path("./focus").is_file() and Path(".caibao-test").is_file())
        config = Path("data/.config.yaml")
        with socket.socket() as a, socket.socket() as b:
            a.bind((HOST, 0))
            b.bind((HOST, 0))
            ws_port, ota_port = a.getsockname()[1], b.getsockname()[1]
            profile = yaml.safe_load(config.read_text())
            profile["server"].update(
                port=ws_port, http_port=ota_port, websocket=f"ws://{HOST}:{ws_port}/xiaozhi/v1/"
            )
            api = f"http://{HOST}:{runner.addresses[0][1]}/v1"
            profile["ASR"]["OpenaiASR"]["base_url"] = api + "/audio/transcriptions"
            profile["LLM"]["CaibaoLLM"]["base_url"] = api
            profile["TTS"]["OpenAITTS"]["api_url"] = api + "/audio/speech"
            config.write_text(yaml.safe_dump(profile))
        server = await asyncio.create_subprocess_exec(sys.executable, "-Bu", "app.py")
        try:
            async with asyncio.timeout(30):
                await self.converse(server, ota_port, ws_port)
        finally:
            if server.returncode is None:
                server.terminate()
                try:
                    await asyncio.wait_for(server.wait(), 4)
                except TimeoutError:
                    server.kill()
                    await server.wait()

    async def asr(self, request):
        form = await request.post()
        audio = form["file"].file.read()
        self.assertEqual(audio[:4], b"RIFF")
        self.assertGreater(len(audio), 1000)
        self.calls.append("asr")
        return web.json_response({"text": QUESTION})

    async def chat(self, request):
        body = await request.json()
        messages = body["messages"]
        if "chat" not in self.calls:
            self.assertIn(QUESTION, messages[-1]["content"])
            self.assertIn("菜包", messages[0]["content"])
            self.assertIn("self_focus_start", [t["function"]["name"] for t in body["tools"]])
            self.calls.append("chat")
            function = {"name": "self_focus_start", "arguments": '{"minutes":25}'}
            delta = {
                "tool_calls": [
                    {"index": 0, "id": "focus1", "type": "function", "function": function}
                ]
            }
        else:
            self.assertTrue(
                any(m.get("role") == "tool" and "25:00" in m["content"] for m in messages)
            )
            self.calls.append("confirm")
            delta = {"content": ANSWER}
        chunk = {"choices": [{"index": 0, "delta": delta, "finish_reason": "stop"}]}
        return web.Response(
            content_type="text/event-stream", text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n"
        )

    async def tts(self, request):
        body = await request.json()
        self.calls.append("tts")
        self.speech = getattr(self, "speech", "") + body["input"]
        return web.Response(body=wav(), content_type="audio/wav")

    async def converse(self, server, ota_port, ws_port):
        headers = {"device-id": "02:00:00:00:00:01", "client-id": "local-test"}
        async with aiohttp.ClientSession() as client:
            while server.returncode is None:
                try:
                    async with client.post(
                        f"http://{HOST}:{ota_port}/xiaozhi/ota/", headers=headers, json={}
                    ) as resp:
                        resp.raise_for_status()
                        settings = (await resp.json(content_type=None))["websocket"]
                    break
                except aiohttp.ClientConnectorError:
                    await asyncio.sleep(0.1)
            else:
                self.fail("app.py failed to start")
        self.assertEqual(settings["url"], f"ws://{HOST}:{ws_port}/xiaozhi/v1/")
        self.assertTrue(settings["token"])
        headers["authorization"] = "Bearer " + settings["token"]
        async with connect(settings["url"], additional_headers=headers) as ws:
            await ws.send(
                json.dumps(
                    {
                        "type": "hello",
                        "version": 1,
                        "transport": "websocket",
                        "features": {"mcp": True},
                        "audio_params": AUDIO,
                    }
                )
            )
            hello = json.loads(await ws.recv())
            self.assertEqual(hello["type"], "hello")
            decoder = opus.Decoder(hello["audio_params"]["sample_rate"], 1)
            samples = 0
            async for frame in ws:
                if isinstance(frame, bytes):
                    samples += len(decoder.decode(frame, 2880))
                    continue
                msg = json.loads(frame)
                if msg["type"] == "tts" and msg["state"] == "stop" and samples:
                    break
                if msg["type"] != "mcp":
                    continue
                req = msg["payload"]
                method = req["method"]
                if method == "initialize":
                    result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}}
                elif method == "tools/list":
                    result = {"tools": [START, CONTROL]}
                else:
                    self.assertEqual(method, "tools/call")
                    self.assertEqual(
                        req["params"], {"name": START["name"], "arguments": {"minutes": 25}}
                    )
                    self.calls.append("start")
                    timer = await asyncio.create_subprocess_exec(
                        "./focus", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE
                    )
                    args = req["params"]["arguments"]
                    command = "start " + " ".join(str(args.get(k, v[0])) for k, v in PLAN.items())
                    output, _ = await timer.communicate((command + "\n").encode())
                    self.assertEqual(output.decode().strip(), "专注 1/4 25:00")
                    result = {"content": [{"type": "text", "text": output.decode().strip()}]}
                payload = {"jsonrpc": "2.0", "id": req["id"], "result": result}
                await ws.send(json.dumps({"type": "mcp", "payload": payload}))
                if method == "tools/list":
                    await ws.send('{"type":"listen","mode":"manual","state":"start"}')
                    encoder = opus.Encoder(16000, 1, opus.APPLICATION_VOIP)
                    audio = tone(16000, 960)
                    for _ in range(20):
                        await ws.send(encoder.encode(audio, 960))
                        await asyncio.sleep(0.06)
                    await ws.send('{"type":"listen","mode":"manual","state":"stop"}')
            self.assertGreater(samples, 0)
            self.assertEqual(self.calls[:4], ["asr", "chat", "start", "confirm"])
            self.assertIn("25", self.speech)


if __name__ == "__main__":
    unittest.main()
