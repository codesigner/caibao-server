"""Exercise upstream hello, paginated discovery and MCP against a loopback device."""

import asyncio
import json
import secrets
import unittest
from types import SimpleNamespace

from config.logger import setup_logging
from core.handle.helloHandle import handleHelloMessage
from core.providers.tools.device_mcp import DeviceMCPExecutor, handle_mcp_message
from plugins_func.register import Action
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

HOST = "127.0.0.1"
AUDIO = {"format": "opus", "channels": 1, "sample_rate": 16000, "frame_duration": 60}
PLAN = {"minutes": (25, 90), "rounds": (4, 12), "short_break": (5, 30), "long_break": (15, 60)}
START = {
    "name": "self.focus.start",
    "description": "开始番茄钟",
    "inputSchema": {
        "type": "object",
        "properties": {
            key: {"type": "integer", "default": value, "minimum": 1, "maximum": limit}
            for key, (value, limit) in PLAN.items()
        },
    },
}
CONTROL = {
    "name": "self.focus.control",
    "description": "操作番茄钟",
    "inputSchema": {
        "type": "object",
        "properties": {"action": {"type": "string"}},
        "required": ["action"],
    },
}


async def device(url):
    timer = await asyncio.create_subprocess_exec(
        "./focus", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE
    )
    errors = iter(("legacy", "modern"))
    try:
        async with connect(url) as ws:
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
            if hello["type"] != "hello" or hello["transport"] != "websocket":
                raise ValueError("server hello must precede MCP")
            async for frame in ws:
                request = json.loads(frame)["payload"]
                params = request.get("params", {})
                reply = {"jsonrpc": "2.0", "id": request["id"]}
                if request["method"] == "initialize":
                    reply["result"] = {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                    }
                elif request["method"] == "tools/list":
                    reply["result"] = (
                        {"tools": [CONTROL]}
                        if params.get("cursor") == CONTROL["name"]
                        else {"tools": [START], "nextCursor": CONTROL["name"]}
                    )
                elif request["method"] == "tools/call":
                    args = params["arguments"]
                    if params["name"] == START["name"]:
                        cmd = "start " + " ".join(str(args.get(k, v[0])) for k, v in PLAN.items())
                    elif params["name"] == CONTROL["name"]:
                        cmd = args["action"]
                    else:
                        raise ValueError(params["name"])
                    timer.stdin.write((cmd + "\n").encode())
                    await timer.stdin.drain()
                    line = (await timer.stdout.readline()).decode().strip()
                    if not line:
                        raise RuntimeError("timer adapter stopped")
                    error = line.startswith("error ")
                    text = line.removeprefix("error ")
                    if error and next(errors) == "legacy":
                        reply["error"] = {"code": -32603, "message": text}
                    else:
                        reply["result"] = {
                            "isError": error,
                            "content": [{"type": "text", "text": text}],
                        }
                else:
                    raise ValueError(request["method"])
                await ws.send(json.dumps({"type": "mcp", "payload": reply}))
    finally:
        timer.stdin.close()
        await timer.wait()


class Session(unittest.IsolatedAsyncioTestCase):
    async def test_focus(self):
        async with asyncio.timeout(12):
            await self.run_session()

    async def run_session(self):
        ready = asyncio.get_running_loop().create_future()

        async def accept(ws):
            conn = SimpleNamespace(
                websocket=ws,
                logger=setup_logging(),
                headers={"device-id": "local-test"},
                config={"server": {"auth_key": secrets.token_hex(32)}},
                welcome_msg={
                    "type": "hello",
                    "session_id": "local",
                    "transport": "websocket",
                    "audio_params": AUDIO,
                },
            )
            await handleHelloMessage(conn, json.loads(await ws.recv()))
            async for msg in ws:
                await handle_mcp_message(conn, conn.mcp_client, json.loads(msg)["payload"])
                if not ready.done() and await conn.mcp_client.is_ready():
                    ready.set_result(conn)

        async with serve(accept, HOST, 0) as server:
            port = server.sockets[0].getsockname()[1]
            client = asyncio.create_task(device(f"ws://{HOST}:{port}/xiaozhi/v1/"))
            try:
                conn = await ready
                executor = DeviceMCPExecutor(conn)
                tools = conn.mcp_client.get_available_tools()
                self.assertEqual(
                    [t["function"]["name"] for t in tools],
                    ["self_focus_start", "self_focus_control"],
                )

                async def execute(name, **args):
                    return await executor.execute(conn, name, args)

                result = await execute("self_focus_start", minutes=25)
                self.assertEqual(result.action, Action.REQLLM)
                self.assertEqual(result.result, "专注 1/4 25:00")
                for minutes in (25, 30):
                    failed = await execute("self_focus_start", minutes=minutes)
                    self.assertEqual(failed.action, Action.ERROR)
                    self.assertIn("已有任务或参数无效", failed.response)
                for action, expected in (
                    ("status", "专注 1/4 25:00"),
                    ("pause", "已暂停 专注 1/4 25:00"),
                    ("resume", "专注 1/4 25:00"),
                    ("stop", "没有进行中的番茄钟"),
                ):
                    result = await execute("self_focus_control", action=action)
                    self.assertEqual(result.result, expected)
                self.assertFalse(conn.mcp_client.call_results)
            finally:
                server.close()
                await client


if __name__ == "__main__":
    unittest.main()
