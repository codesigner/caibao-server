"""Google Gemini audio transport. Never put the API key in a URL or a YAML file."""

import os

import httpx

ROOT = "https://generativelanguage.googleapis.com/v1beta"


def key():
    value = os.getenv("GEMINI_API_KEY", "").strip()
    if not value:
        raise RuntimeError("请在服务端设置 GEMINI_API_KEY")
    return value


async def generate(config, body):
    url = f"{ROOT}/models/{config['model_name']}:generateContent"
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=5)) as client:
        response = await client.post(url, headers={"x-goog-api-key": key()}, json=body)
        response.raise_for_status()
        candidates = response.json().get("candidates", [])
    if not candidates or candidates[0].get("finishReason") not in (None, "STOP"):
        raise ValueError("Gemini did not return a complete answer")
    return candidates[0]["content"]["parts"]
